from pathlib import Path
import platform
import sys

project = Path(SPECPATH)
mac = sys.platform == "darwin"
windows = sys.platform == "win32"
arch = platform.machine() if mac else None
use_gui = mac or windows
data = [(str(path), "licenses") for path in (project / "build/notices").glob("*.txt")]

a = Analysis(
    [str(project / "Taverna.py")],
    pathex=[str(project)],
    binaries=[],
    datas=data,
    hiddenimports=["taverna._stretch"],
    hookspath=[],
    excludes=["pytest", "matplotlib", "IPython", "pandas", "sympy"],
    noarchive=False,
)
# Windows wheels also contain a different DLL built with the ASIO SDK.
a.binaries = [entry for entry in a.binaries if not entry[0].lower().endswith("-asio.dll")]
if windows or mac:
    portaudio = "libportaudio64bit.dll" if windows else "libportaudio.dylib"
    if not any(Path(entry[0]).name == portaudio for entry in a.binaries):
        raise RuntimeError(f"PortAudio is missing from the package: {portaudio}")
pyz = PYZ(a.pure)
if windows:
    exe = EXE(pyz, a.scripts, a.binaries, a.datas, [],
              name="Taverna-Windows-x64", console=False, upx=False)
else:
    exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name="Taverna",
              console=not use_gui, upx=False, target_arch=arch)
    coll = COLLECT(exe, a.binaries, a.datas, name="Taverna", upx=False)
    if mac:
        app = BUNDLE(
            coll, name="Taverna.app", bundle_identifier="studio.taverna.voice",
            version="2.0.0",
            info_plist={
                "NSHighResolutionCapable": True,
                "NSMicrophoneUsageDescription": "Taverna uses your microphone for live voice effects. Audio is processed on this Mac.",
            },
        )
