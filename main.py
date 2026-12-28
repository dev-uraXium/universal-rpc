"""Universal RPC — shows whatever app you're focused on as your Discord Rich Presence."""
import os
import sys
import threading
import time
import traceback

import config as cfgmod
import icons
import parsers
import winapi
from discord_ipc import DiscordIPC

LOG_FILE = os.path.join(cfgmod.DATA_DIR, "log.txt")


def log(msg):
    line = time.strftime("%H:%M:%S ") + str(msg)
    try:
        print(line)
    except Exception:
        pass  # pythonw has no console
    try:
        with open(LOG_FILE, "a", encoding="utf-8") as f:
            f.write(line + "\n")
    except Exception:
        pass


def _fit(s, n=128):
    s = (s or "").strip()
    if len(s) > n:
        s = s[: n - 1] + "…"
    return s.ljust(2, "⠀") if s else None  # Discord needs >= 2 chars


class Presence:
    def __init__(self):
        self.cfg = cfgmod.load()
        self.ipc = None
        self.paused = False
        self.stop = threading.Event()
        self.last_sent = None
        self.last_push = 0.0
        self.app_started = {}     # exe -> first-seen timestamp (per session)
        self.current_exe = None
        self.current_since = time.time()
        self.status = "Starting…"
        self.connected = False
        self.preview = None       # what's being shown right now, for the window
        self.on_status = lambda s: None

    # ------------------------------------------------------------ helpers
    def set_status(self, s):
        if s != self.status:
            self.status = s
            log(s)
            self.on_status(s)

    def reload(self):
        self.cfg = cfgmod.load()
        self.last_sent = None
        if self.ipc and self.ipc.client_id != str(self.cfg["client_id"]):
            self.ipc.close()
            self.ipc = None
        log("[config] reloaded")

    def _ensure_ipc(self):
        if not self.cfg.get("client_id"):
            self.connected = False
            self.set_status("Paste your Discord Application ID below")
            return False
        if self.ipc and self.ipc.connected:
            return True
        self.ipc = DiscordIPC(self.cfg["client_id"])
        try:
            user = self.ipc.connect()
            self.connected = True
            self.set_status(f"Connected as {user.get('global_name') or user.get('username', '?')}")
            self.last_sent = None
            return True
        except Exception as e:
            self.connected = False
            self.set_status("Waiting for Discord… (is the Discord app open?)" if "running" in str(e)
                            else f"Discord refused the Application ID — check it ({e})")
            self.ipc = None
            return False

    def _in(self, exe, key):
        return exe.lower() in {x.lower() for x in self.cfg.get(key, [])}

    def _override(self, exe):
        for k, v in self.cfg.get("app_overrides", {}).items():
            if k.lower() == exe.lower():
                return v
        return {}

    # ------------------------------------------------------------ build activity
    def build(self):
        cfg = self.cfg
        pinned = cfg.get("mode") == "pinned"
        if pinned and not cfg.get("pinned_exe"):
            self.preview = {"app": "Nothing chosen", "state": "Pick an app to show above"}
            return None, None
        if not pinned and winapi.idle_seconds() >= cfg["idle_minutes"] * 60:
            if cfg["idle_behavior"] == "clear":
                self.preview = {"app": "Away", "state": "Hidden while you're idle"}
                return None, "idle"
            self.preview = {"app": "Away", "state": "AFK for a bit"}
            return {
                "type": 0, "details": "Away", "state": _fit("AFK for a bit"),
                "assets": {k: v for k, v in {"large_image": cfg.get("fallback_image") or None,
                                             "large_text": "Away"}.items() if v},
            }, "idle"

        if pinned:
            fg = winapi.window_for_exe(cfg["pinned_exe"])
            if not fg:
                self.preview = {"app": cfg.get("pinned_name") or cfg["pinned_exe"],
                                "state": "Not running right now, so nothing is shown"}
                return None, None
        else:
            fg = winapi.foreground()
        if not fg:
            return "keep", None
        exe, path, title = fg["exe_name"], fg["exe_path"], fg["title"]
        if fg["pid"] == os.getpid():  # our own window
            return "keep", None
        if not pinned and self._in(exe, "blacklist"):
            self.preview = {"exe": exe, "app": "Hidden", "state": f"{exe} is on your hidden list"}
            self.current_exe = exe
            return None, exe

        ov = self._override(exe)
        app_name = ov.get("name") or winapi.app_display_name(path)

        ctx = {"app_name": app_name}
        if exe.lower() == "explorer.exe":
            p = winapi.explorer_folder(fg["hwnd"])
            if p and not p.startswith("::"):
                ctx["explorer_path"] = p

        info = parsers.parse(exe, title, ctx)
        if info.get("skip"):
            return "keep", None

        hide_title = (cfg["private_mode"] or self._in(exe, "hide_title_apps")
                      or any(w in title.lower() for w in (x.lower() for x in cfg["title_blocklist"])))
        if ov.get("state"):
            state = ov["state"]
        elif hide_title:
            state = "Using the app"
        else:
            state = parsers.compose_state(info, cfg["show_file"], cfg["show_folder"]) or "Using the app"

        # timer
        if exe != self.current_exe:
            self.current_exe = exe
            self.current_since = time.time()
        if pinned and fg.get("started"):
            start = fg["started"]          # how long the app has been open
        elif cfg["keep_timer_per_app"]:
            start = self.app_started.setdefault(exe.lower(), time.time())
        else:
            start = self.current_since

        icon = ov.get("icon_url") or icons.get_icon_url(path, cfg, log) or cfg.get("fallback_image") or None
        act = {
            "type": 0,
            "details": _fit(app_name),
            "state": _fit(state),
            "timestamps": {"start": int(start)},
            "assets": {},
        }
        if icon:
            act["assets"]["large_image"] = icon
            act["assets"]["large_text"] = _fit(app_name)
        if not act["assets"]:
            del act["assets"]
        if cfg.get("show_app_as_status", True):
            act["status_display_type"] = 2   # member list shows "Playing <details>" = the app's name
        btns = [b for b in cfg.get("buttons", []) if b.get("label") and b.get("url")][:2]
        if btns:
            act["buttons"] = [{"label": _fit(b["label"], 32), "url": b["url"]} for b in btns]
        act = {k: v for k, v in act.items() if v is not None}
        self.preview = {"exe": exe, "exe_path": path, "app": app_name, "state": act.get("state"), "start": start}
        return act, exe

    # ------------------------------------------------------------ loop
    def loop(self):
        while not self.stop.is_set():
            try:
                self.tick()
            except Exception:
                log(traceback.format_exc())
            self.stop.wait(max(1, self.cfg.get("poll_seconds", 3)))
        if self.ipc:
            try:
                self.ipc.set_activity(None)
            except Exception:
                pass
            self.ipc.close()

    def tick(self):
        if not self._ensure_ipc():
            return
        if self.paused:
            act = None
            self.preview = {"app": "Paused", "state": "Nothing is being shown"}
        else:
            act, _ = self.build()
            if act == "keep":
                return
        # compare without the timer so switching windows of the same app doesn't spam
        if act == self.last_sent:
            return
        if time.time() - self.last_push < self.cfg.get("min_update_seconds", 5):
            return  # will be picked up next tick
        try:
            self.ipc.set_activity(act)
            self.last_sent = act
            self.last_push = time.time()
            if act:
                log(f"[rpc] {act.get('details')} | {act.get('state')}")
            else:
                log("[rpc] cleared")
        except ConnectionError as e:
            self.connected = False
            self.set_status("Waiting for Discord… (is the Discord app open?)")
            self.ipc = None
        except ValueError as e:
            log(f"[rpc] Discord rejected update: {e}")
            self.last_sent = act  # don't hammer with the same bad payload


if __name__ == "__main__":
    import ui
    ui.main()
