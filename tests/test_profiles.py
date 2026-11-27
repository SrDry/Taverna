from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from taverna.profiles import BUILTINS, LEGACY_KEYS, Store, clean


class Profiles(unittest.TestCase):
    def test_factory_morca(self):
        morca = BUILTINS["morca"]
        self.assertTrue(morca["legacy"])
        self.assertEqual(tuple(morca["params"][key] for key in LEGACY_KEYS),
                         (-3.5, 5.5, -5.3, 17.3, 30, 0))

    def test_round_trip_and_personal_override(self):
        with TemporaryDirectory() as directory:
            path = Path(directory) / "config.json"
            store = Store(path)
            morca = store.get("morca")
            morca["params"]["pitch"] = -3.6
            store.profiles["morca"] = morca
            store.settings.update(last="morca", input="Microphone [WASAPI]", volume=.27)
            store.shortcuts["effect"] = "F6"
            store.save()
            restored = Store(path)
            self.assertEqual(restored.get("morca"), morca)
            self.assertEqual(restored.settings, store.settings)
            self.assertEqual(restored.shortcuts, store.shortcuts)
            exported = path.with_name("voice.json")
            restored.export_file("morca", exported)
            imported = restored.import_file(exported)
            self.assertEqual(restored.get(imported), morca)
            del restored.profiles["morca"]
            self.assertEqual(restored.get("morca"), BUILTINS["morca"])

    def test_prototype_profile_import(self):
        data = clean([-3.5, 5.5, -5.3, 17.3, 30, 0])
        self.assertTrue(data["legacy"])
        self.assertEqual(data["params"]["pitch"], -3.5)

    def test_reject_invalid_parameters(self):
        for value in (float("nan"), True, "three", 99):
            with self.subTest(value=value), self.assertRaises(ValueError):
                clean({"name": "Bad", "params": {"pitch": value}})
