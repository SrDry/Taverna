"""Create and smoke-test the native application before preparing its release files."""
from hashlib import sha256
from importlib.metadata import distribution
from pathlib import Path
from tempfile import TemporaryDirectory
import os
import platform
import shutil
import subprocess
import sys

ROOT = Path(__file__).resolve().parents[1]


def run(*args, **kwargs):
    subprocess.run(args, check=True, cwd=ROOT, **kwargs)


def notices():
    folder = ROOT / "build/notices"
    folder.mkdir(parents=True, exist_ok=True)
    for file in (*ROOT.glob("docs/licenses/*.txt"), *ROOT.glob("native/vendor/LICENSE*.txt")):
        shutil.copy2(file, folder / file.name)
    for package in ("numpy", "scipy", "sounddevice", "cffi", "pycparser"):
        metadata = distribution(package)
        matches = [path for path in metadata.files or ()
                   if any(part.lower().startswith(("license", "copying", "notice")) for part in path.parts)
                   and ".dist-info" in str(path)]
        if not matches:
            raise RuntimeError(f"Missing license notices in installed wheel: {package}")
        content = "\n\n".join(f"{path}\n\n{metadata.locate_file(path).read_text(encoding='utf-8', errors='replace')}"
                              for path in matches if metadata.locate_file(path).is_file())
        (folder / f"{package}.txt").write_text(content, encoding="utf-8")
    return folder


def smoke(binary, ui=True):
    with TemporaryDirectory() as tmp:
        marker = Path(tmp) / "result.txt"
        # Let the frozen runtime locate all of its libraries. Do not inherit a developer's
        # custom Python installation or site-packages configuration.
        env = {key: value for key, value in os.environ.items()
               if key not in ("PYTHONPATH", "PYTHONHOME", "VIRTUAL_ENV", "SD_ENABLE_ASIO")}
        env["PYTHONNOUSERSITE"] = "1"
        if sys.platform == "win32":
            env["PATH"] = os.pathsep.join(str(Path(os.environ["SystemRoot"]) / sub) for sub in ("System32", "."))
        elif sys.platform == "darwin":
            env["PATH"] = "/usr/bin:/bin:/usr/sbin:/sbin"
        run(str(binary), "--self-test" if ui else "--check-runtime", str(marker), env=env, timeout=90)
        if not marker.is_file() or marker.read_text(encoding="ascii").strip() != "OK":
            raise RuntimeError(f"Frozen app did not finish its smoke test: {binary}")


def main():
    dist = ROOT / "dist"
    release = ROOT / "release"
    release.mkdir(exist_ok=True)
    folder = notices()
    run(sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "Taverna.spec")
    if sys.platform == "win32":
        if platform.machine().lower() not in ("amd64", "x86_64"):
            raise RuntimeError("The Windows build must run on x64")
        source = dist / "Taverna-Windows-x64.exe"
        smoke(source)
        artifact = release / source.name
        shutil.copy2(source, artifact)
    elif sys.platform == "darwin":
        arch = platform.machine()
        app = dist / "Taverna.app"
        binary = app / "Contents/MacOS/Taverna"
        run("lipo", "-verify_arch", arch, str(binary))
        smoke(binary)
        name = {"arm64": "AppleSilicon", "x86_64": "Intel"}[arch]
        artifact = release / f"Taverna-macOS-{name}.dmg"
        with TemporaryDirectory() as tmp:
            stage = Path(tmp)
            run("ditto", str(app), str(stage / app.name))
            (stage / "Applications").symlink_to("/Applications")
            run("hdiutil", "create", "-ov", "-format", "UDZO", "-volname", "Taverna",
                "-srcfolder", str(stage), str(artifact), timeout=180)
            run("hdiutil", "verify", str(artifact), timeout=90)
    else:
        smoke(dist / "Taverna/Taverna", ui=bool(os.environ.get("DISPLAY")))
        return
    with artifact.open("rb") as stream:
        checksum = sha256()
        for block in iter(lambda: stream.read(1024 * 1024), b""):
            checksum.update(block)
    artifact.with_name(artifact.name + ".sha256").write_text(
        f"{checksum.hexdigest()}  {artifact.name}\n", encoding="ascii", newline="\n")
    shutil.copytree(folder, release / "licenses", dirs_exist_ok=True)
    shutil.copy2(ROOT / "docs/INSTALLACIO.md", release)


if __name__ == "__main__":
    main()
