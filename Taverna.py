"""Taverna desktop entry point and frozen application smoke test."""
import os
import sys
import tempfile
import tkinter as tk
from pathlib import Path

os.environ.setdefault("OPENBLAS_NUM_THREADS", "1")

import numpy as np

from taverna.audio import devices
from taverna.profiles import Store
from taverna.ui import Studio


def check_runtime():
    from taverna.dsp import Voice
    from taverna.profiles import DEFAULTS

    voice = Voice(48000)
    voice.configure(DEFAULTS | {"pitch": -3}, False)
    source = np.zeros(4096, np.float32)
    if voice.process(source).shape != source.shape:
        raise RuntimeError("Unexpected DSP output shape")
    devices()


def main():
    if len(sys.argv) == 3 and sys.argv[1] == "--check-runtime":
        check_runtime()
        Path(sys.argv[2]).write_text("OK\n", encoding="ascii")
        return
    if sys.platform == "win32":
        from ctypes import c_void_p, windll
        dpi = getattr(windll.user32, "SetProcessDpiAwarenessContext", None)
        if dpi is None or not dpi(c_void_p(-4)):
            windll.user32.SetProcessDPIAware()
    root = tk.Tk()
    if len(sys.argv) == 3 and sys.argv[1] == "--self-test":
        root.withdraw()
        with tempfile.TemporaryDirectory() as directory:
            app = Studio(root, Store(Path(directory) / "config.json"), self_test=True)
            root.deiconify()
            for language in ("ca", "es", "en"):
                app.language(language)
                for page in ("voice", "profiles", "audio", "setup"):
                    app.show(page)
                    root.update()
            app.change("ruwvin")
            app.edit("params", app.data["params"] | {"grit": 22.3})
            app.change("morca")
            app.change("ruwvin")
            if app.data["params"]["grit"] != 22.3:
                raise RuntimeError("Profile overrides did not survive switching profiles")
            check_runtime()
            app.close()
        Path(sys.argv[2]).write_text("OK\n", encoding="ascii")
        return
    Studio(root)
    root.mainloop()


if __name__ == "__main__":
    main()
