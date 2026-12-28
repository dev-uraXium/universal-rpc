"""Windows bits: foreground window, owning process, app name, idle time, Explorer folder."""
import ctypes
import os
from ctypes import wintypes

import psutil
import win32api
import win32gui
import win32process

user32 = ctypes.windll.user32
kernel32 = ctypes.windll.kernel32


class LASTINPUTINFO(ctypes.Structure):
    _fields_ = [("cbSize", wintypes.UINT), ("dwTime", wintypes.DWORD)]


def idle_seconds():
    lii = LASTINPUTINFO()
    lii.cbSize = ctypes.sizeof(lii)
    if not user32.GetLastInputInfo(ctypes.byref(lii)):
        return 0
    return (kernel32.GetTickCount() - lii.dwTime) / 1000.0


def _pid(hwnd):
    return win32process.GetWindowThreadProcessId(hwnd)[1]


def _uwp_real_pid(hwnd, host_pid):
    """UWP apps live under ApplicationFrameHost; find the child window's real process."""
    found = []

    def cb(child, _):
        p = _pid(child)
        if p != host_pid:
            found.append(p)
            return False
        return True

    try:
        win32gui.EnumChildWindows(hwnd, cb, None)
    except Exception:
        pass  # EnumChildWindows raises when the callback stops early
    return found[0] if found else host_pid


def foreground():
    """Return dict(hwnd, pid, exe_path, exe_name, title) or None."""
    hwnd = win32gui.GetForegroundWindow()
    if not hwnd:
        return None
    title = win32gui.GetWindowText(hwnd) or ""
    pid = _pid(hwnd)
    try:
        proc = psutil.Process(pid)
        name = proc.name()
        if name.lower() == "applicationframehost.exe":
            proc = psutil.Process(_uwp_real_pid(hwnd, pid))
            name = proc.name()
        path = proc.exe()
    except (psutil.Error, OSError):
        return None
    return {"hwnd": hwnd, "pid": proc.pid, "exe_path": path, "exe_name": name, "title": title}


_name_cache = {}


def app_display_name(exe_path):
    """Read FileDescription / ProductName from the exe's version resource."""
    if exe_path in _name_cache:
        return _name_cache[exe_path]
    name = None
    try:
        langs = win32api.GetFileVersionInfo(exe_path, r"\VarFileInfo\Translation")
        for lang, cp in langs or []:
            base = "\\StringFileInfo\\%04x%04x\\" % (lang, cp)
            for key in ("FileDescription", "ProductName"):
                try:
                    v = win32api.GetFileVersionInfo(exe_path, base + key)
                except Exception:
                    v = None
                if v and v.strip() and len(v.strip()) > 1:
                    name = v.strip()
                    break
            if name:
                break
    except Exception:
        pass
    if not name:
        name = os.path.splitext(os.path.basename(exe_path))[0]
    _name_cache[exe_path] = name
    return name


def explorer_folder(hwnd):
    """Path of the folder open in a File Explorer window (via Shell COM)."""
    try:
        import pythoncom
        import win32com.client
        pythoncom.CoInitialize()
        shell = win32com.client.Dispatch("Shell.Application")
        for w in shell.Windows():
            try:
                if int(w.HWND) == int(hwnd):
                    return w.Document.Folder.Self.Path
            except Exception:
                continue
    except Exception:
        pass
    return None


# ------------------------------------------------------------ running apps (for "pick an app" mode)
_SKIP_EXES = {"textinputhost.exe", "applicationframehost.exe", "shellexperiencehost.exe",
              "searchhost.exe", "startmenuexperiencehost.exe", "lockapp.exe", "systemsettingsbroker.exe",
              "nvidia overlay.exe", "widgets.exe", "gamebar.exe"}


def _cloaked(hwnd):
    try:
        val = ctypes.c_int(0)
        ctypes.windll.dwmapi.DwmGetWindowAttribute(wintypes.HWND(hwnd), 14, ctypes.byref(val), ctypes.sizeof(val))
        return val.value != 0
    except Exception:
        return False


def _app_window(hwnd):
    if not win32gui.IsWindowVisible(hwnd) or not win32gui.GetWindowText(hwnd):
        return False
    if win32gui.GetWindow(hwnd, 4):  # GW_OWNER -> owned popup, not a main window
        return False
    ex = win32gui.GetWindowLong(hwnd, -20)  # GWL_EXSTYLE
    if ex & 0x80:  # WS_EX_TOOLWINDOW
        return False
    return not _cloaked(hwnd)


def app_windows():
    """All main app windows, front-most first: list of dict(hwnd,pid,exe_path,exe_name,title,started)."""
    out, own = [], os.getpid()

    def cb(hwnd, _):
        try:
            if not _app_window(hwnd):
                return True
            pid = _pid(hwnd)
            if pid == own:
                return True
            proc = psutil.Process(pid)
            name = proc.name()
            if name.lower() == "applicationframehost.exe":
                proc = psutil.Process(_uwp_real_pid(hwnd, pid))
                name = proc.name()
            if name.lower() in _SKIP_EXES:
                return True
            title = win32gui.GetWindowText(hwnd)
            if name.lower() == "explorer.exe" and title in ("Program Manager", ""):
                return True
            out.append({"hwnd": hwnd, "pid": proc.pid, "exe_path": proc.exe(), "exe_name": name,
                        "title": title, "started": proc.create_time()})
        except Exception:
            pass
        return True

    win32gui.EnumWindows(cb, None)  # EnumWindows walks in z-order (top first)
    return out


def running_apps():
    """One entry per exe, front-most window wins."""
    seen, apps = set(), []
    for w in app_windows():
        k = w["exe_name"].lower()
        if k not in seen:
            seen.add(k)
            apps.append(w)
    return apps


def window_for_exe(exe_name):
    exe_name = exe_name.lower()
    for w in app_windows():
        if w["exe_name"].lower() == exe_name:
            return w
    return None
