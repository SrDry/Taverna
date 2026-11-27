"""Validated profile interchange and atomic user configuration."""
import json
import math
import os
import sys
import tempfile
from pathlib import Path
from uuid import uuid4

# Bounds, defaults. Percent controls use the same scale as the prototype.
LIMITS = {
    "pitch": (-12, 12, 0), "formants": (-6, 6, 0), "bass": (-12, 12, 0), "mid": (-12, 12, 0),
    "treble": (-12, 12, 0), "grit": (0, 100, 0), "resonance": (0, 100, 0),
    "comp": (0, 100, 0), "verb": (0, 100, 0), "gate": (-80, -20, -80),
    "input_gain": (-24, 18, 0), "output_gain": (-24, 12, 0),
}
LEGACY_KEYS = ("pitch", "bass", "treble", "grit", "comp", "verb")
DEFAULTS = {key: bounds[2] for key, bounds in LIMITS.items()}


def profile(name, description="", legacy=False, **params):
    return {"name": name, "description": description, "avatar": "", "legacy": legacy,
            "params": DEFAULTS | params}


BUILTINS = {
    "morca": profile("Morca Bronn", "Nan guerrer. Veu profunda, madura i lleugerament rasgada.",
                     True, pitch=-3.5, bass=5.5, treble=-5.3, grit=17.3, comp=30),
    "ruwvin": profile("Ruwvin «Hijo de Nadie»", "Bàrbar de 50 anys. Veu seca, aspra i pausada.",
                      pitch=-2, bass=3, treble=-2, grit=24, comp=25),
    "chukrut": profile("Chukrut-Hai Celi’Bato", "Fetiller orc. Veu jove, profunda i elegant.",
                       pitch=-4, bass=6, treble=-1, grit=9, comp=35),
    "natural": profile("Veu natural"),
    "custom": profile("Perfil genèric"),
}
SHORTCUTS = {"effect": "F8", "natural": "F9", "mute": "F10"}
SETTINGS = {"language": "ca", "last": "morca", "volume": .35, "listen": False,
            "buffer": 20, "input": "", "output": "", "monitor": "", "setup": False}


def clean(data):
    if type(data) is list and len(data) == len(LEGACY_KEYS):
        data = profile("Perfil Taverna 1.x", legacy=True, **dict(zip(LEGACY_KEYS, data)))
    if type(data) is not dict or type(data.get("params")) is not dict:
        raise ValueError("JSON de perfil invàlid.")
    name = data.get("name")
    if not isinstance(name, str) or not name.strip():
        raise ValueError("El perfil necessita un nom.")
    result = profile(name.strip()[:100], legacy=data.get("legacy") is True)
    for key, limit in (("description", 2000), ("avatar", 1000000)):
        value = data.get(key, "")
        if isinstance(value, str) and len(value) <= limit:
            result[key] = value
    for key, (low, high, default) in LIMITS.items():
        value = data["params"].get(key, default)
        if type(value) not in (float, int) or not low <= value <= high:
            raise ValueError(f"Paràmetre invàlid: {key}")
        result["params"][key] = value
    return result


def directory():
    if sys.platform == "win32":
        return Path(os.environ.get("APPDATA", Path.home() / "AppData/Roaming")) / "Taverna"
    if sys.platform == "darwin":
        return Path.home() / "Library/Application Support/Taverna"
    return Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config")) / "Taverna"


def write_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=path.parent, delete=False) as f:
        temp = Path(f.name)
        try:
            json.dump(value, f, indent=2, ensure_ascii=False, allow_nan=False)
            f.flush()
            os.fsync(f.fileno())
        except BaseException:
            f.close()
            temp.unlink(missing_ok=True)
            raise
    try:
        os.replace(temp, path)
    finally:
        temp.unlink(missing_ok=True)


class Store:
    def __init__(self, path=None):
        self.path = path if path is not None else directory() / "config.json"
        self.settings = SETTINGS.copy()
        self.shortcuts = SHORTCUTS.copy()
        self.profiles = {}
        self.error = ""
        try:
            raw = json.loads(self.path.read_text(encoding="utf-8"))
        except FileNotFoundError:
            return
        except (ValueError, OSError) as error:
            self.error = str(error)
            return
        try:
            for key, default in SETTINGS.items():
                value = raw.get("settings", {}).get(key, default)
                if type(value) is type(default):
                    self.settings[key] = value
            self.settings["buffer"] = max(10, min(80, self.settings["buffer"]))
            v = self.settings["volume"]
            self.settings["volume"] = min(1., max(0., v)) if math.isfinite(v) else .35
            shortcuts = raw.get("shortcuts", {})
            proposed = {key: shortcuts.get(key, default) for key, default in SHORTCUTS.items()}
            if all(value in FUNCTION_KEYS for value in proposed.values()) and len(set(proposed.values())) == 3:
                self.shortcuts = proposed
            for key, data in raw.get("profiles", {}).items():
                try:
                    self.profiles[key] = clean(data)
                except ValueError as error:
                    self.error = str(error)
        except (AttributeError, TypeError) as error:
            self.error = str(error)

    def ids(self):
        return list(BUILTINS) + [key for key in self.profiles if key not in BUILTINS]

    def get(self, key):
        return clean(self.profiles[key] if key in self.profiles else BUILTINS[key])

    def create(self, data):
        key = uuid4().hex
        self.profiles[key] = clean(data)
        return key

    def import_file(self, path):
        with path.open(encoding="utf-8-sig") as f:
            return self.create(json.loads(f.read(2_000_001)))

    def export_file(self, key, path):
        write_json(path, {"schema": 1, **self.get(key)})

    def save(self):
        write_json(self.path, {"schema": 1, "settings": self.settings,
                               "shortcuts": self.shortcuts, "profiles": self.profiles})


FUNCTION_KEYS = tuple(f"F{i}" for i in range(1, 13))
