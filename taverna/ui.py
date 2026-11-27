"""Native Tk interface for voice control, presets and device routing."""
import base64
from pathlib import Path
import sys
import time
import tkinter as tk
from tkinter import filedialog, messagebox, ttk
import webbrowser

import numpy as np

from .audio import Audio, Take, devices
from .profiles import BUILTINS, FUNCTION_KEYS, LIMITS, Store, profile
from .strings import TEXT


BG, PANEL, FIELD, FG, MUTED, GOLD = "#1b1d20", "#24272c", "#30343b", "#f3eee7", "#bcb6ad", "#e0b578"
ROUTES = ("input", "output", "monitor")
LANGUAGES = {"Català": "ca", "Español": "es", "English": "en"}


class Studio:
    def __init__(self, root, store=None, self_test=False):
        self.root = root
        self.store = store or Store()
        self.audio = Audio()
        self.want_live = False
        self.route_signature = None
        self.retry_at = 0
        self.available = []
        self.scan_error = ""
        self.dirty = None
        self.avatar_images = []
        self.page = "voice"
        self.key = self.store.settings["last"]
        if self.key not in self.store.ids():
            self.key = "morca"
        self.bypass = tk.BooleanVar(value=False)
        self.mute = tk.BooleanVar(value=False)
        self.bypass.trace_add("write", self.send)
        self.mute.trace_add("write", self.send)
        root.title("Taverna · D&D Voice Studio")
        root.geometry("960x720")
        root.minsize(650, 480)
        root.configure(bg=BG)
        root.option_add("*Font", ("TkDefaultFont", 11))
        root.option_add("*TCombobox*Listbox.background", FIELD)
        root.option_add("*TCombobox*Listbox.foreground", FG)
        self.theme()
        if not self_test:
            self.scan(initial=True)
        self.shell()
        self.select(self.key)
        self.show("setup" if not self.store.settings["setup"] else "voice")
        self.bind_shortcuts()
        self.root.after(100, self.tick)
        self.root.protocol("WM_DELETE_WINDOW", self.close)
        for sequence in ("<MouseWheel>", "<Button-4>", "<Button-5>"):
            self.root.bind(sequence, self.wheel)
        if self.store.error:
            self.root.after_idle(lambda: self.notice(self.t("save_error"), self.store.error))

    def t(self, key):
        column = {"es": 1, "en": 2}.get(self.store.settings["language"], 0)
        return TEXT[key][column]

    def theme(self):
        style = ttk.Style(self.root)
        style.theme_use("clam")
        style.configure(".", background=BG, foreground=FG, fieldbackground=FIELD, bordercolor=PANEL,
                        lightcolor=PANEL, darkcolor=PANEL, troughcolor=FIELD, arrowcolor=FG, insertcolor=FG)
        style.configure("TButton", background=FIELD, padding=(11, 7))
        style.map("TButton", background=[("active", "#40464f")], foreground=[("disabled", MUTED)])
        style.configure("Accent.TButton", background=GOLD, foreground=BG)
        style.map("Accent.TButton", background=[("active", "#f4ca93")])
        style.configure("Card.TButton", anchor="w", padding=(12, 8))
        style.configure("Selected.Card.TButton", foreground=GOLD, anchor="w", padding=(12, 8))
        style.configure("TCheckbutton", padding=(0, 5), indicatorbackground=FIELD, indicatorforeground=FG)
        style.map("TCheckbutton", background=[("active", BG)], indicatorbackground=[("selected", GOLD)])
        style.configure("TCombobox", padding=5, foreground=FG, selectbackground=FIELD, selectforeground=FG)
        style.map("TCombobox", fieldbackground=[("readonly", FIELD)], selectforeground=[("readonly", FG)])
        style.configure("TEntry", padding=4)
        style.configure("Horizontal.TProgressbar", background=GOLD, borderwidth=0)
        style.configure("Horizontal.TScale", background=BG, sliderlength=15)
        style.configure("Title.TLabel", font=("TkDefaultFont", 23, "bold"))
        style.configure("Brand.TLabel", foreground=GOLD, font=("TkDefaultFont", 19, "bold"))
        style.configure("Quiet.TLabel", foreground=MUTED)
        style.configure("Section.TLabel", foreground=GOLD, font=("TkDefaultFont", 11, "bold"))

    def button(self, parent, name, command, **kw):
        return ttk.Button(parent, text=self.t(name), command=command, **kw)

    def check(self, parent, name, variable, command=None):
        return ttk.Checkbutton(parent, text=self.t(name), variable=variable, command=command)

    def title(self, parent, text):
        ttk.Label(parent, text=text, style="Title.TLabel").pack(anchor="w", pady=(0, 10))

    def note(self, parent, text):
        label = ttk.Label(parent, text=text, style="Quiet.TLabel", justify="left")
        label.pack(fill="x", anchor="w", pady=(0, 8))
        label.bind("<Configure>", lambda event: label.configure(wraplength=max(50, event.width - 4)))
        return label

    def scroll_frame(self, parent, width=1):
        frame = ttk.Frame(parent)
        canvas = tk.Canvas(frame, bg=BG, highlightthickness=0, width=width)
        bar = ttk.Scrollbar(frame, command=canvas.yview)
        contents = ttk.Frame(canvas)
        item = canvas.create_window(0, 0, window=contents, anchor="nw")
        canvas.configure(yscrollcommand=bar.set)
        bar.pack(side="right", fill="y")
        canvas.pack(side="left", fill="both", expand=True)
        canvas.bind("<Configure>", lambda e: canvas.itemconfigure(item, width=e.width))

        contents.bind("<Configure>", lambda _: canvas.configure(scrollregion=canvas.bbox("all")))
        return frame, contents

    def wheel(self, event):
        widget = event.widget
        while widget is not None and not isinstance(widget, tk.Canvas):
            widget = getattr(widget, "master", None)
        if widget is None:
            return
        steps = max(1, abs(event.delta) // 120) if event.num not in (4, 5) else 2
        if event.num == 4 or event.delta > 0:
            steps = -steps
        widget.yview_scroll(steps, "units")

    def shell(self):
        for child in self.root.winfo_children():
            child.destroy()
        top = ttk.Frame(self.root, padding=(18, 12))
        top.pack(fill="x")
        ttk.Label(top, text="TAVERNA", style="Brand.TLabel").pack(side="left", padx=(0, 14))
        for key in ("voice", "profiles", "audio", "setup"):
            self.button(top, key, lambda value=key: self.show(value)).pack(side="left", padx=2)
        self.status = ttk.Label(top, style="Quiet.TLabel")
        self.status.pack(side="right")
        ttk.Separator(self.root).pack(fill="x")
        workspace = ttk.Frame(self.root, padding=(14, 12))
        workspace.pack(fill="both", expand=True)
        sidebar, self.cards = self.scroll_frame(workspace, width=195)
        sidebar.pack(side="left", fill="y", padx=(0, 10))
        ttk.Separator(workspace, orient="vertical").pack(side="left", fill="y", padx=(0, 15))
        self.scroll, self.body = self.scroll_frame(workspace)
        self.body_canvas = self.scroll.winfo_children()[0]
        self.scroll.pack(side="left", fill="both", expand=True)

    def display_name(self, key):
        original = BUILTINS.get(key)
        data = self.store.get(key)
        if key in ("natural", "custom") and original["name"] == data["name"]:
            return self.t(f"{key}_name")
        return data["name"]

    def avatar(self, data):
        encoded = data["avatar"]
        if not encoded or len(encoded) > 700000:
            return None
        try:
            blob = base64.b64decode(encoded, validate=True)
            if blob.startswith(b"\x89PNG\r\n\x1a\n") and len(blob) >= 24:
                size = [int.from_bytes(blob[i:i+4], "big") for i in (16, 20)]
            elif blob.startswith((b"GIF87a", b"GIF89a")) and len(blob) >= 10:
                size = [int.from_bytes(blob[i:i+2], "little") for i in (6, 8)]
            else:
                return None
            if not all(0 < n <= 512 for n in size):
                return None
            image = tk.PhotoImage(master=self.root, data=encoded)
            return image.subsample(max(1, (max(size) + 39) // 40))
        except (ValueError, tk.TclError):
            return None

    def render_cards(self):
        self.avatar_images.clear()
        for child in self.cards.winfo_children():
            child.destroy()
        for section, keys in (("builtin", list(BUILTINS)), ("personal", [k for k in self.store.ids() if k not in BUILTINS])):
            ttk.Label(self.cards, text=self.t(section), style="Section.TLabel").pack(anchor="w", pady=(8, 5))
            for key in keys:
                data = self.store.get(key)
                image = self.avatar(data)
                if image is not None:
                    self.avatar_images.append(image)
                text = self.display_name(key)
                if key in BUILTINS and key in self.store.profiles:
                    text += "  •"
                style = "Selected.Card.TButton" if key == self.key else "Card.TButton"
                ttk.Button(self.cards, text=text, image=image or "", compound="left", style=style,
                           command=lambda value=key: self.change(value)).pack(fill="x", pady=2)
        self.button(self.cards, "new", self.create).pack(fill="x", pady=(8, 0))

    def select(self, key):
        self.key = key
        self.data = self.store.get(key)
        self.store.settings["last"] = key
        self.send()

    def change(self, key):
        self.flush()
        self.select(key)
        self.show(self.page)
        self.save_soon()

    def send(self, *_):
        if hasattr(self, "data"):
            s = self.store.settings
            self.audio.packet = (self.data["params"].copy(), self.data["legacy"], self.bypass.get(),
                                 self.mute.get(), s["listen"], s["volume"])

    def save_soon(self):
        if self.dirty is not None:
            self.root.after_cancel(self.dirty)
        self.dirty = self.root.after(400, self.flush)

    def flush(self):
        if self.dirty is not None:
            self.root.after_cancel(self.dirty)
            self.dirty = None
            try:
                self.store.save()
            except OSError as error:
                self.notice(self.t("save_error"), str(error))

    def edit(self, key, value):
        self.data[key] = value
        self.store.profiles[self.key] = self.data
        self.send()
        self.save_soon()

    def show(self, page):
        self.page = page
        for child in self.body.winfo_children():
            child.destroy()
        self.render_cards()
        self.body_canvas.yview_moveto(0)
        {"voice": self.voice_page, "profiles": self.profile_page,
         "audio": self.audio_page, "setup": self.setup_page}[page]()

    def display_description(self):
        source = BUILTINS.get(self.key, {}).get("description")
        if source and source == self.data["description"]:
            return self.t(f"{self.key}_desc")
        return self.data["description"]

    def voice_page(self):
        parent = self.body
        self.title(parent, self.display_name(self.key))
        if self.display_description():
            self.note(parent, self.display_description())
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(0, 10))
        for name, fn, style in (("start", self.start, "Accent.TButton"), ("stop", self.stop, "TButton")):
            self.button(row, name, fn, style=style).pack(side="left", padx=(0, 5))
        self.check(row, "bypass", self.bypass).pack(side="left", padx=6)
        self.check(row, "mute", self.mute).pack(side="left")
        self.meters = []
        for name in ("input_meter", "output_meter"):
            line = ttk.Frame(parent)
            line.pack(fill="x", pady=2)
            ttk.Label(line, text=self.t(name), width=10).pack(side="left")
            bar = ttk.Progressbar(line, maximum=60)
            bar.pack(side="left", fill="x", expand=True)
            self.meters.append(bar)
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=(8, 5))
        ttk.Label(row, text=self.t("test"), style="Section.TLabel").pack(side="left", padx=(0, 7))
        self.record_button = self.button(row, "record", self.record)
        self.record_button.pack(side="left", padx=2)
        self.button(row, "dry", lambda: self.play(False)).pack(side="left", padx=2)
        self.button(row, "wet", lambda: self.play(True)).pack(side="left", padx=2)
        legacy = tk.BooleanVar(value=self.data["legacy"])
        def change_engine():
            self.edit("legacy", legacy.get())
            self.show("voice")

        self.check(parent, "legacy", legacy, change_engine).pack(anchor="w", pady=(3, 2))
        if legacy.get():
            self.note(parent, self.t("legacy_hint"))
        for key in LIMITS:
            if legacy.get() and key in ("formants", "gate"):
                continue
            lo, hi, _ = LIMITS[key]
            self.slider(parent, key, lo, hi, self.data["params"][key],
                        lambda value, key=key: self.edit("params", self.data["params"] | {key: value}))

    def slider(self, parent, name, low, high, value, command):
        row = ttk.Frame(parent)
        row.pack(fill="x", pady=2)
        ttk.Label(row, text=self.t(name), width=21).pack(side="left")
        var = tk.DoubleVar(value=value)
        display = tk.StringVar(value=f"{value:.1f}")
        field = ttk.Entry(row, width=6, textvariable=display)
        field.pack(side="right", padx=(8, 0))
        scale = ttk.Scale(row, from_=low, to=high, variable=var)
        scale.pack(side="left", fill="x", expand=True)

        def changed(*_):
            val = round(var.get(), 1)
            display.set(f"{val:.1f}")
            command(val)

        def commit(_):
            try:
                val = min(high, max(low, float(display.get().replace(",", "."))))
                var.set(round(val, 1))
            except ValueError:
                display.set(f"{var.get():.1f}")

        var.trace_add("write", changed)
        field.bind("<Return>", commit)
        field.bind("<FocusOut>", commit)

    def profile_page(self):
        self.title(self.body, self.display_name(self.key))
        self.note(self.body, self.t("edited" if self.key in self.store.profiles else "builtin"))
        for field in ("name", "description"):
            ttk.Label(self.body, text=self.t(field)).pack(anchor="w", pady=(6, 3))
            var = tk.StringVar(value=self.display_name(self.key) if field == "name" else self.data[field])
            item = ttk.Entry(self.body, textvariable=var)
            item.pack(fill="x")

            def update(*_, field=field, var=var):
                value = var.get()[:100 if field == "name" else 2000]
                if field == "description" or value.strip():
                    self.edit(field, value)

            item.bind("<FocusOut>", lambda _: self.render_cards())
            var.trace_add("write", update)
        for items in (
            (("avatar", self.choose_avatar), ("clear_avatar", lambda: self.set_avatar(""))),
            (("duplicate", lambda: self.create(True)), ("reset", self.reset), ("delete", self.delete)),
            (("import", self.import_profile), ("export", self.export_profile)),
        ):
            row = ttk.Frame(self.body)
            row.pack(fill="x", pady=7)
            for name, fn in items:
                btn = self.button(row, name, fn)
                btn.pack(side="left", padx=(0, 4))
                if name == "delete" and self.key in BUILTINS:
                    btn.state(["disabled"])

    def create(self, duplicate=False):
        data = self.store.get(self.key) if duplicate else profile(self.t("new"))
        if duplicate:
            names = {self.store.get(key)["name"] for key in self.store.ids()}
            i = 2
            while f"{data['name']} ({i})" in names:
                i += 1
            data["name"] = f"{data['name']} ({i})"
        self.change(self.store.create(data))
        self.show("profiles")

    def reset(self):
        self.store.profiles.pop(self.key, None)
        if self.key not in BUILTINS:
            self.store.profiles[self.key] = profile(self.data["name"], self.data["description"])
            self.store.profiles[self.key]["avatar"] = self.data["avatar"]
        self.change(self.key)

    def delete(self):
        if self.key not in BUILTINS and messagebox.askyesno("Taverna", self.t("confirm"), parent=self.root):
            del self.store.profiles[self.key]
            self.change("morca")

    def set_avatar(self, value):
        self.edit("avatar", value)
        self.render_cards()

    def choose_avatar(self):
        name = filedialog.askopenfilename(filetypes=[("PNG / GIF", "*.png *.gif")], parent=self.root)
        if name:
            try:
                with open(name, "rb") as f:
                    blob = f.read(500001)
                encoded = base64.b64encode(blob).decode("ascii")
                if len(blob) > 500000 or self.avatar({"avatar": encoded}) is None:
                    raise ValueError
                self.set_avatar(encoded)
            except (OSError, ValueError):
                self.notice(self.t("invalid_avatar"))

    def import_profile(self):
        path = filedialog.askopenfilename(filetypes=[("JSON", "*.json")], parent=self.root)
        if path:
            try:
                self.change(self.store.import_file(Path(path)))
            except (OSError, ValueError) as error:
                self.notice(self.t("invalid_profile"), str(error))

    def export_profile(self):
        path = filedialog.asksaveasfilename(defaultextension=".json", filetypes=[("JSON", "*.json")], parent=self.root)
        if path:
            try:
                self.store.export_file(self.key, Path(path))
            except OSError as error:
                self.notice(self.t("save_error"), str(error))

    def scan(self, initial=False):
        try:
            self.available = devices(refresh=not initial)
            self.scan_error = ""
        except Exception as error:
            self.available = []
            self.scan_error = str(error)
        s = self.store.settings
        if initial and not s["setup"]:
            if not s["input"]:
                s["input"] = next((d.key for d in self.available if d.inputs and not d.virtual), "")
            if not s["output"]:
                s["output"] = next((d.key for d in self.available if d.outputs and d.virtual), "")

    def audio_page(self):
        self.title(self.body, self.t("audio"))
        self.note(self.body, self.t("clocks"))
        if self.scan_error:
            self.note(self.body, self.t("live_error"))
        for kind, label in zip(ROUTES, ("mic", "output", "monitor")):
            ttk.Label(self.body, text=self.t(label)).pack(anchor="w", pady=(5, 2))
            saved = self.store.settings[kind]
            choices = self.choices(kind)
            labels = {f"{d.key} · {d.rate / 1000:g} kHz · #{d.index}": d.key for d in choices}
            lookup = {value: text for text, value in reversed(tuple(labels.items()))}
            if saved and saved not in lookup:
                lookup[saved] = f"{self.t('missing')} · {saved}"
            box = ttk.Combobox(self.body, values=["", *labels], state="readonly")
            box.set(lookup.get(saved, ""))
            box.pack(fill="x")
            box.bind("<<ComboboxSelected>>", lambda _, key=kind, menu=box, mapping=labels:
                     self.audio_setting(key, mapping.get(menu.get(), "")))
        row = ttk.Frame(self.body)
        row.pack(fill="x", pady=8)
        self.button(row, "refresh", self.refresh).pack(side="left", padx=(0, 4))
        self.button(row, "apply", self.apply_audio).pack(side="left")
        listen = tk.BooleanVar(value=self.store.settings["listen"])
        self.check(self.body, "listen", listen,
                   lambda: self.audio_setting("listen", listen.get())).pack(anchor="w")
        self.slider(self.body, "volume", 0, 100, self.store.settings["volume"] * 100,
                    lambda value: self.audio_setting("volume", value / 100))
        self.slider(self.body, "buffer", 10, 80, self.store.settings["buffer"],
                    lambda value: self.audio_setting("buffer", round(value)))
        ttk.Label(self.body, text=self.t("language"), style="Section.TLabel").pack(anchor="w", pady=(10, 3))
        langs = ttk.Combobox(self.body, values=list(LANGUAGES), state="readonly")
        langs.set(next((key for key, value in LANGUAGES.items() if value == self.store.settings["language"]), "Català"))
        langs.pack(anchor="w")
        langs.bind("<<ComboboxSelected>>", lambda _: self.language(LANGUAGES[langs.get()]))
        ttk.Label(self.body, text=self.t("shortcuts"), style="Section.TLabel").pack(anchor="w", pady=(10, 3))
        for key in ("effect", "natural", "mute"):
            row = ttk.Frame(self.body)
            row.pack(fill="x", pady=2)
            ttk.Label(row, text=self.t("bypass" if key == "natural" else key), width=22).pack(side="left")
            box = ttk.Combobox(row, values=FUNCTION_KEYS, width=5, state="readonly")
            box.set(self.store.shortcuts[key])
            box.pack(side="left")
            box.bind("<<ComboboxSelected>>", lambda _, key=key, box=box: self.set_shortcut(key, box))
        self.diagnostics = self.note(self.body, "")

    def choices(self, kind):
        if kind == "input":
            return [d for d in self.available if d.inputs and not d.virtual]
        return [d for d in self.available if d.outputs and (kind != "monitor" or not d.virtual)]

    def language(self, value):
        self.audio_setting("language", value)
        self.shell()
        self.show("audio")

    def set_shortcut(self, key, box):
        updated = self.store.shortcuts | {key: box.get()}
        if len(set(updated.values())) != 3:
            box.set(self.store.shortcuts[key])
            self.notice(self.t("shortcut_error"))
            return
        self.store.shortcuts = updated
        self.bind_shortcuts()
        self.save_soon()

    def bind_shortcuts(self):
        for name in FUNCTION_KEYS:
            self.root.unbind(f"<{name}>")
        for key, fn in (("effect", lambda: self.bypass.set(False)), ("natural", lambda: self.bypass.set(True)),
                        ("mute", lambda: self.mute.set(not self.mute.get()))):
            self.root.bind(f"<{self.store.shortcuts[key]}>", lambda _, fn=fn: fn())

    def audio_setting(self, key, value):
        self.store.settings[key] = value
        self.send()
        self.save_soon()

    def setup_page(self):
        self.title(self.body, self.t("setup_title"))
        found = any(d.outputs and d.virtual for d in self.available)
        ttk.Label(self.body, text=self.t("driver_found" if found else "driver_missing"),
                  style="Section.TLabel").pack(anchor="w", pady=(0, 10))
        mac = sys.platform == "darwin"
        self.note(self.body, self.t("setup_mac" if mac else "setup_windows"))
        self.note(self.body, self.t("setup_end"))
        url = "https://existential.audio/blackhole/" if mac else "https://vb-audio.com/Cable/"
        self.button(self.body, "downloads", lambda: webbrowser.open(url)).pack(anchor="w", pady=5)
        self.button(self.body, "continue", self.finish_setup, style="Accent.TButton").pack(anchor="w", pady=5)

    def finish_setup(self):
        self.audio_setting("setup", True)
        self.show("audio")

    def start(self, automatic=False, routing=None):
        s = self.store.settings
        routing = routing if routing is not None else tuple(s[key] for key in ROUTES) + (s["buffer"],)
        selected = []
        try:
            for kind, key in zip(ROUTES, routing):
                device = next((d for d in self.choices(kind) if d.key == key), None)
                if key and device is None:
                    raise ValueError("missing")
                selected.append(device)
            mic, output, monitor = selected
            if mic is None or not (output or monitor):
                raise ValueError("routing")
            self.audio.start(mic, output, monitor, routing[-1])
            self.route_signature = routing
            self.want_live = True
        except Exception as error:
            if not automatic:
                self.stop()
                key = str(error)
                self.notice(self.t(key) if key in ("routing", "feedback", "missing") else self.t("live_error"),
                            "" if key in ("routing", "feedback", "missing") else key)
                if key in ("routing", "missing"):
                    self.show("audio")

    def stop(self):
        self.want_live = False
        self.audio.stop()

    def refresh(self):
        running = self.want_live
        self.audio.stop()
        self.scan()
        if running:
            self.retry_at = time.monotonic() + 2
            self.start(automatic=True, routing=self.route_signature)
        self.show("audio")

    def apply_audio(self):
        if self.want_live:
            self.start()

    def record(self):
        if not self.audio.healthy:
            self.notice(self.t("record_first"))
        elif self.audio.take and self.audio.take.active:
            self.audio.take.active = False
        else:
            self.audio.playback = None
            self.audio.take = Take(self.audio.rate)

    def play(self, wet):
        try:
            if self.audio.take:
                self.audio.take.active = False
            self.audio.playing(wet)
        except ValueError as error:
            self.notice(self.t(str(error)))

    def tick(self):
        if self.want_live and not self.audio.healthy and time.monotonic() >= self.retry_at:
            self.audio.stop()
            self.retry_at = time.monotonic() + 2
            self.scan()
            self.start(automatic=True, routing=self.route_signature)
        if self.want_live and not self.audio.healthy:
            status = "recover"
        elif self.audio.healthy:
            status = "local" if self.route_signature and not self.route_signature[1] else "live"
            if self.mute.get():
                status = "muted"
        else:
            status = "idle"
        self.status.configure(text=self.t(status), foreground=GOLD if status in ("live", "local") else MUTED)
        if self.page == "voice":
            for bar, level in zip(self.meters, self.audio.meter):
                value = max(0., 60. + 20 * np.log10(max(1e-6, level)))
                bar["value"] = .65 * value + .35 * float(bar["value"])
            recording = self.audio.take and self.audio.take.active
            self.record_button.configure(text=self.t("end_take" if recording else "record"))
        elif self.page == "audio":
            count = self.audio.flags + sum(bridge.dropouts for bridge, _ in self.audio.bridges)
            self.diagnostics.configure(text=f"{self.t('faults')} · {count}")
        self.root.after(100, self.tick)

    def notice(self, text, detail=""):
        messagebox.showwarning("Taverna", text, detail=detail, parent=self.root)

    def close(self):
        self.stop()
        self.flush()
        self.root.destroy()
