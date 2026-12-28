"""Universal RPC — window + tray."""
import os
import sys
import threading
import time
import tkinter as tk
import webbrowser
import winreg

from PIL import Image, ImageDraw, ImageTk

import config as cfgmod
import icons
from main import LOG_FILE, Presence, log

APP = "Universal RPC"
RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"

BG, CARD, CARD2 = "#1e1f22", "#2b2d31", "#313338"
TEXT, MUTED, ACCENT = "#f2f3f5", "#949ba4", "#5865f2"
GREEN, YELLOW, RED = "#23a55a", "#f0b232", "#f23f43"
FONT = "Segoe UI"


def resource(name):
    base = getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__)))
    return os.path.join(base, name)


def logo_image(size=64):
    img = Image.new("RGBA", (size, size), (0, 0, 0, 0))
    d = ImageDraw.Draw(img)
    s = size / 64
    d.rounded_rectangle((2 * s, 2 * s, 62 * s, 62 * s), 14 * s, fill=(88, 101, 242, 255))
    d.ellipse((16 * s, 16 * s, 48 * s, 48 * s), outline=(255, 255, 255, 255), width=max(1, int(6 * s)))
    d.ellipse((28 * s, 28 * s, 36 * s, 36 * s), fill=(255, 255, 255, 255))
    return img


# ------------------------------------------------------------ start with Windows
def launch_command():
    if getattr(sys, "frozen", False):
        return f'"{sys.executable}" --minimized'
    pyw = os.path.join(os.path.dirname(sys.executable), "pythonw.exe")
    return f'"{pyw}" "{os.path.abspath(os.path.join(os.path.dirname(__file__), "main.py"))}" --minimized'


def autostart_enabled():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY) as k:
            winreg.QueryValueEx(k, APP)
            return True
    except OSError:
        return False


def set_autostart(on):
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, RUN_KEY, 0, winreg.KEY_SET_VALUE) as k:
        if on:
            winreg.SetValueEx(k, APP, 0, winreg.REG_SZ, launch_command())
        else:
            try:
                winreg.DeleteValue(k, APP)
            except OSError:
                pass


# ------------------------------------------------------------ widgets
class Toggle(tk.Canvas):
    """Discord-style switch."""

    def __init__(self, parent, value, command, bg=CARD):
        super().__init__(parent, width=40, height=24, bg=bg, highlightthickness=0, cursor="hand2")
        self.value, self.command = value, command
        self.bind("<Button-1>", self._click)
        self.draw()

    def draw(self):
        self.delete("all")
        c = GREEN if self.value else "#80848e"
        self.create_oval(0, 0, 24, 24, fill=c, outline=c)
        self.create_oval(16, 0, 40, 24, fill=c, outline=c)
        self.create_rectangle(12, 0, 28, 24, fill=c, outline=c)
        x = 19 if self.value else 3
        self.create_oval(x, 3, x + 18, 21, fill="white", outline="white")

    def set(self, v):
        self.value = v
        self.draw()

    def _click(self, _):
        self.set(not self.value)
        self.command(self.value)


class FlatButton(tk.Label):
    def __init__(self, parent, text, command, bg=ACCENT, fg="white", hover="#4752c4", **kw):
        super().__init__(parent, text=text, bg=bg, fg=fg, font=(FONT, 10, "bold"),
                         padx=14, pady=7, cursor="hand2", **kw)
        self._bg, self._hover = bg, hover
        self.bind("<Button-1>", lambda e: command())
        self.bind("<Enter>", lambda e: self.config(bg=self._hover))
        self.bind("<Leave>", lambda e: self.config(bg=self._bg))


# ------------------------------------------------------------ main window
class App:
    def __init__(self, p: Presence, start_hidden=False):
        self.p = p
        self.root = tk.Tk()
        self.root.title(APP)
        self.root.configure(bg=BG)
        self.root.resizable(False, False)
        self.root.geometry("440x760")
        self._logo = ImageTk.PhotoImage(logo_image(32))
        self._logo64 = ImageTk.PhotoImage(logo_image(64))
        self._logo_big = ImageTk.PhotoImage(logo_image(80))
        self.root.iconphoto(True, self._logo64)
        self.root.protocol("WM_DELETE_WINDOW", self.hide)
        self._icon_cache = {}
        self._build()
        self.tray = None
        self._start_tray()
        if start_hidden and p.cfg.get("client_id"):
            self.root.withdraw()
        self.root.after(300, self.refresh)

    # ---------- layout
    def _build(self):
        r = self.root
        head = tk.Frame(r, bg=BG)
        head.pack(fill="x", padx=20, pady=(18, 10))
        tk.Label(head, image=self._logo, bg=BG).pack(side="left")
        tk.Label(head, text=APP, bg=BG, fg=TEXT, font=(FONT, 15, "bold")).pack(side="left", padx=10)

        st = tk.Frame(r, bg=BG)
        st.pack(fill="x", padx=20)
        self.dot = tk.Canvas(st, width=10, height=10, bg=BG, highlightthickness=0)
        self.dot.pack(side="left", pady=2)
        self.status = tk.Label(st, text="", bg=BG, fg=MUTED, font=(FONT, 9), anchor="w")
        self.status.pack(side="left", padx=6, fill="x")

        # what to show
        tk.Label(r, text="SHOW ON MY STATUS", bg=BG, fg=MUTED, font=(FONT, 8, "bold"),
                 anchor="w").pack(fill="x", padx=20, pady=(16, 4))
        self.picker = tk.Label(r, text="", bg=CARD2, fg=TEXT, font=(FONT, 10, "bold"), anchor="w",
                               padx=12, pady=9, cursor="hand2", compound="left")
        self.picker.pack(fill="x", padx=20)
        self.picker.bind("<Button-1>", self.open_picker)
        self._menu_imgs = []

        # preview card (looks like the Discord profile card)
        tk.Label(r, text="WHAT YOUR FRIENDS SEE", bg=BG, fg=MUTED, font=(FONT, 8, "bold"),
                 anchor="w").pack(fill="x", padx=20, pady=(16, 4))
        card = tk.Frame(r, bg=CARD, padx=14, pady=14)
        card.pack(fill="x", padx=20)
        holder = tk.Frame(card, bg=CARD2, width=80, height=80)
        holder.pack(side="left")
        holder.pack_propagate(False)
        self.pv_icon = tk.Label(holder, bg=CARD2, bd=0)
        self.pv_icon.pack(fill="both", expand=True)
        txt = tk.Frame(card, bg=CARD)
        txt.pack(side="left", padx=12, fill="both", expand=True)
        self.pv_app = tk.Label(txt, text="", bg=CARD, fg=TEXT, font=(FONT, 11, "bold"), anchor="w")
        self.pv_app.pack(fill="x")
        self.pv_state = tk.Label(txt, text="", bg=CARD, fg=TEXT, font=(FONT, 9), anchor="w",
                                 justify="left", wraplength=250)
        self.pv_state.pack(fill="x")
        self.pv_time = tk.Label(txt, text="", bg=CARD, fg=GREEN, font=(FONT, 9), anchor="w")
        self.pv_time.pack(fill="x", pady=(2, 0))
        self.pv_iconstat = tk.Label(r, text="", bg=BG, fg=MUTED, font=(FONT, 8), anchor="w",
                                    justify="left", wraplength=400)
        self.pv_iconstat.pack(fill="x", padx=20, pady=(4, 0))

        # app id
        tk.Label(r, text="DISCORD APPLICATION ID", bg=BG, fg=MUTED, font=(FONT, 8, "bold"),
                 anchor="w").pack(fill="x", padx=20, pady=(16, 4))
        idrow = tk.Frame(r, bg=BG)
        idrow.pack(fill="x", padx=20)
        self.id_var = tk.StringVar(value=self.p.cfg.get("client_id", ""))
        e = tk.Entry(idrow, textvariable=self.id_var, bg=CARD2, fg=TEXT, insertbackground=TEXT,
                     relief="flat", font=(FONT, 10))
        e.pack(side="left", fill="x", expand=True, ipady=7, padx=(0, 8))
        e.bind("<Return>", lambda _: self.save_id())
        FlatButton(idrow, "Save", self.save_id).pack(side="left")
        link = tk.Label(r, text="Get one: discord.com/developers → New Application → copy Application ID",
                        bg=BG, fg="#00a8fc", font=(FONT, 8), cursor="hand2", anchor="w")
        link.pack(fill="x", padx=20, pady=(4, 0))
        link.bind("<Button-1>", lambda _: webbrowser.open("https://discord.com/developers/applications"))

        # settings
        tk.Label(r, text="SETTINGS", bg=BG, fg=MUTED, font=(FONT, 8, "bold"),
                 anchor="w").pack(fill="x", padx=20, pady=(16, 4))
        box = tk.Frame(r, bg=CARD, padx=14, pady=6)
        box.pack(fill="x", padx=20)
        c = self.p.cfg
        self.toggles = {}
        for key, label, val, fn in [
            ("pause", "Pause presence", self.p.paused, self.set_pause),
            ("show_file", "Show file / page", c["show_file"], lambda v: self.set_cfg("show_file", v)),
            ("show_folder", "Show folder / project", c["show_folder"], lambda v: self.set_cfg("show_folder", v)),
            ("private_mode", "Private mode (app name only)", c["private_mode"], lambda v: self.set_cfg("private_mode", v)),
            ("autostart", "Start with Windows", autostart_enabled(), self.set_auto),
        ]:
            row = tk.Frame(box, bg=CARD)
            row.pack(fill="x", pady=5)
            tk.Label(row, text=label, bg=CARD, fg=TEXT, font=(FONT, 10), anchor="w").pack(side="left")
            t = Toggle(row, val, fn)
            t.pack(side="right")
            self.toggles[key] = t

        hrow = tk.Frame(box, bg=CARD)
        hrow.pack(fill="x", pady=5)
        tk.Label(hrow, text="Logo image host", bg=CARD, fg=TEXT, font=(FONT, 10), anchor="w").pack(side="left")
        self.host_btn = tk.Label(hrow, text="", bg=CARD2, fg=TEXT, font=(FONT, 9, "bold"),
                                 padx=10, pady=3, cursor="hand2")
        self.host_btn.pack(side="right")
        self.host_btn.bind("<Button-1>", self.cycle_host)

        foot = tk.Frame(r, bg=BG)
        foot.pack(fill="x", padx=20, pady=16)
        self.hide_btn = FlatButton(foot, "Hide current app", self.hide_current, bg=CARD2, hover="#404249")
        self.hide_btn.pack(side="left")
        FlatButton(foot, "Advanced", lambda: os.startfile(cfgmod.CONFIG_FILE),
                   bg=CARD2, hover="#404249").pack(side="left", padx=8)
        FlatButton(foot, "Quit", self.quit, bg=CARD2, fg="#fa777c", hover="#404249").pack(side="right")

    # ---------- actions
    def save_id(self):
        v = "".join(ch for ch in self.id_var.get() if ch.isdigit())
        self.id_var.set(v)
        self.p.cfg["client_id"] = v
        cfgmod.save(self.p.cfg)
        self.p.reload()

    def set_cfg(self, k, v):
        self.p.cfg[k] = v
        cfgmod.save(self.p.cfg)
        self.p.last_sent = "force"

    def set_pause(self, v):
        self.p.paused = v
        self.p.last_sent = "force"

    def set_auto(self, v):
        try:
            set_autostart(v)
        except OSError as e:
            log(f"autostart: {e}")
            self.toggles["autostart"].set(autostart_enabled())

    def hide_current(self):
        exe = self.p.current_exe
        if exe and not self.p._in(exe, "blacklist"):
            self.p.cfg["blacklist"].append(exe)
            cfgmod.save(self.p.cfg)
            self.p.last_sent = "force"
            log(f"hidden: {exe}")

    HOSTS = ["freeimage", "catbox"]

    def cycle_host(self, _=None):
        c = self.p.cfg
        cur = c.get("icon_uploader", "freeimage")
        hs = self.HOSTS + ([cur] if cur not in self.HOSTS else [])
        c["icon_uploader"] = hs[(hs.index(cur) + 1) % len(hs)]
        cfgmod.save(c)
        self.p.last_sent = "force"

    # ---------- app picker
    def _small_icon(self, path, size=20):
        if not path:
            return None
        key = (path, size)
        if key not in self._icon_cache:
            png = icons.local_icon(path)
            try:
                self._icon_cache[key] = ImageTk.PhotoImage(Image.open(png).resize((size, size), Image.LANCZOS)) if png else None
            except Exception:
                self._icon_cache[key] = None
        return self._icon_cache[key]

    def open_picker(self, _=None):
        import winapi
        m = tk.Menu(self.root, tearoff=0, bg=CARD, fg=TEXT, activebackground=ACCENT,
                    activeforeground="white", font=(FONT, 10), bd=0)
        m.add_command(label="  Whatever app I'm using (follow focus)", command=self.pick_auto)
        m.add_separator()
        try:
            apps = winapi.running_apps()
        except Exception as e:
            log(f"picker: {e}")
            apps = []
        apps.sort(key=lambda a: winapi.app_display_name(a["exe_path"]).lower())
        for a in apps:
            name = self.p._override(a["exe_name"]).get("name") or winapi.app_display_name(a["exe_path"])
            img = self._small_icon(a["exe_path"])
            m.add_command(label=f"  {name}", image=img or "", compound="left",
                          command=lambda a=a, n=name: self.pick_app(a, n))
        if not apps:
            m.add_command(label="  (no apps with open windows)", state="disabled")
        x = self.picker.winfo_rootx()
        y = self.picker.winfo_rooty() + self.picker.winfo_height()
        try:
            m.tk_popup(x, y)
        finally:
            m.grab_release()

    def pick_auto(self):
        self.p.cfg["mode"] = "auto"
        cfgmod.save(self.p.cfg)
        self.p.last_sent = "force"

    def pick_app(self, a, name):
        c = self.p.cfg
        c.update(mode="pinned", pinned_exe=a["exe_name"], pinned_name=name, pinned_path=a["exe_path"])
        cfgmod.save(c)
        self.p.last_sent = "force"
        self.p.last_push = 0

    # ---------- refresh loop
    def _icon_for(self, path):
        if not path:
            return None
        if path not in self._icon_cache:
            png = icons.local_icon(path)
            img = None
            if png:
                try:
                    img = ImageTk.PhotoImage(Image.open(png).resize((80, 80), Image.LANCZOS))
                except Exception:
                    img = None
            self._icon_cache[path] = img
        return self._icon_cache[path]

    def refresh(self):
        p = self.p
        col = GREEN if p.connected else (YELLOW if p.cfg.get("client_id") else RED)
        self.dot.delete("all")
        self.dot.create_oval(1, 1, 9, 9, fill=col, outline=col)
        self.status.config(text=p.status)
        if self.toggles["pause"].value != p.paused:
            self.toggles["pause"].set(p.paused)
        if self.toggles["private_mode"].value != p.cfg["private_mode"]:
            self.toggles["private_mode"].set(p.cfg["private_mode"])

        pv = p.preview or {"app": "Nothing yet", "state": "Switch to any app"}
        self.pv_app.config(text=pv.get("app", ""))
        self.pv_state.config(text=pv.get("state") or "")
        if pv.get("start"):
            s = int(time.time() - pv["start"])
            self.pv_time.config(text=f"{s // 3600:02d}:{s % 3600 // 60:02d}:{s % 60:02d} elapsed" if s >= 3600
                                else f"{s // 60:02d}:{s % 60:02d} elapsed")
        else:
            self.pv_time.config(text="")
        img = self._icon_for(pv.get("exe_path"))
        self.pv_icon.config(image=img or self._logo_big)
        ep = pv.get("exe_path")
        st = icons.status.get(ep, "")
        url = icons.cached_url(ep, p.cfg) if ep else None
        if not ep:
            self.pv_iconstat.config(text="")
        elif st.startswith("failed"):
            self.pv_iconstat.config(text=f"⚠ Logo upload {st[:170]}", fg="#fa777c")
        elif url:
            self.pv_iconstat.config(text=f"✓ Logo sent to Discord: {url}", fg=GREEN)
        else:
            self.pv_iconstat.config(text="Uploading this app's logo for Discord…", fg=MUTED)
        self.host_btn.config(text=f"{p.cfg.get('icon_uploader', 'freeimage')}  ⟳")
        # picker label
        c = p.cfg
        if c.get("mode") != "pinned":
            self.picker.config(text="  Whatever app I'm using   ▾", image="")
        elif c.get("pinned_exe"):
            img = self._small_icon(c.get("pinned_path"))
            self.picker.config(text=f"  {c.get('pinned_name') or c['pinned_exe']}   ▾", image=img or "")
        else:
            self.picker.config(text="  Choose an app…   ▾", image="")
        name = p.current_exe or "current app"
        self.hide_btn.config(text=f"Hide {name[:18]}")
        self.root.after(1000, self.refresh)

    # ---------- window / tray
    def show(self):
        self.root.deiconify()
        self.root.lift()
        self.root.focus_force()

    def hide(self):
        self.root.withdraw()

    def quit(self):
        self.p.stop.set()
        if self.tray:
            self.tray.stop()
        self.root.after(200, self.root.destroy)

    def _start_tray(self):
        try:
            import pystray
            from pystray import Menu, MenuItem as Item
        except Exception:
            return
        ui = lambda f: (lambda *_: self.root.after(0, f))
        menu = Menu(
            Item("Open", ui(self.show), default=True),
            Item("Pause presence", ui(lambda: self.set_pause(not self.p.paused)),
                 checked=lambda _: self.p.paused),
            Item("Private mode", ui(lambda: self.set_cfg("private_mode", not self.p.cfg["private_mode"])),
                 checked=lambda _: self.p.cfg["private_mode"]),
            Item("Open log", lambda *_: os.startfile(LOG_FILE)),
            Menu.SEPARATOR,
            Item("Quit", ui(self.quit)),
        )
        self.tray = pystray.Icon("UniversalRPC", logo_image(64), APP, menu)
        self.tray.run_detached()

    def listen_for_show(self, event):
        import win32event

        def wait():
            while not self.p.stop.is_set():
                if win32event.WaitForSingleObject(event, 500) == win32event.WAIT_OBJECT_0:
                    self.root.after(0, self.show)
        threading.Thread(target=wait, daemon=True).start()


def main():
    import win32api
    import win32event
    import winerror

    # second launch just pops the existing window open
    show_evt = win32event.CreateEvent(None, False, False, "UniversalRPC_show")
    mutex = win32event.CreateMutex(None, False, "UniversalRPC_singleton")
    if win32api.GetLastError() == winerror.ERROR_ALREADY_EXISTS:
        win32event.SetEvent(show_evt)
        return

    try:  # crisp text on high-DPI screens
        import ctypes
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
    except Exception:
        pass

    p = Presence()
    app = App(p, start_hidden="--minimized" in sys.argv)
    app.listen_for_show(show_evt)
    threading.Thread(target=p.loop, daemon=True).start()
    app.root.mainloop()
    p.stop.set()
    time.sleep(0.5)  # let the loop clear the presence
    del mutex


if __name__ == "__main__":
    main()
