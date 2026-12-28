"""Turn (exe name, window title) into something presentable.

Every parser returns a dict with any of:
    verb   -> "Editing", "Browsing", "Building"...
    file   -> current file / document
    folder -> project / workspace / folder
    text   -> free-form line used when there's no file/folder
Pure Python so it can be tested anywhere.
"""
import ntpath
import re

DASH = r"\s+[-–—|]\s+"           # " - ", " – ", " — ", " | "
WIN_PATH = re.compile(r"[A-Za-z]:\\[^<>\"|?*\r\n]*")
DIRTY = re.compile(r"^[●•*]\s*|\s*[●•*]$")  # ● • * unsaved markers


def _clean(s):
    return DIRTY.sub("", (s or "").strip()).strip()


def _split(title):
    return [p for p in (_clean(x) for x in re.split(DASH, title)) if p]


def _strip_suffix(title, *suffixes):
    t = title.strip()
    for suf in suffixes:
        m = re.search(DASH + re.escape(suf) + r"(\s.*)?$", t, re.I)
        if m:
            return _clean(t[: m.start()])
        if t.lower() == suf.lower():
            return ""
    return _clean(t)


def _path_bits(text):
    """If text holds a Windows path, return (file, folder)."""
    m = WIN_PATH.search(text or "")
    if not m:
        return None, None
    p = m.group(0).rstrip(" \\]")
    base = ntpath.basename(p)
    if "." in base:  # looks like a file
        return base, ntpath.basename(ntpath.dirname(p)) or None
    return None, base or p


# --------------------------------------------------------------- editors
def vscode_like(app_suffixes):
    def parse(title, ctx):
        t = re.sub(r"^\[[^\]]+\]\s*", "", title)          # [Extension Development Host]
        t = _strip_suffix(t, *app_suffixes)
        parts = _split(t)
        out = {"verb": "Editing"}
        if not parts or parts[0].lower() in ("welcome", "get started"):
            return {"text": "Idling in the editor"}
        if len(parts) >= 2:
            out["file"], out["folder"] = parts[0], re.sub(r"\s*\((Workspace|WSL.*|SSH.*)\)$", "", parts[-1])
        else:
            # single part = either a file or a folder name
            if "." in parts[0]:
                out["file"] = parts[0]
            else:
                out["folder"] = parts[0]
                out["verb"] = "Working"
        if out.get("file", "").lower() in ("settings", "extensions", "keyboard shortcuts"):
            out["verb"] = "Tweaking"
        return out
    return parse


def jetbrains(title, ctx):
    # "Project – File.kt" / "Project – path\File.py [Project]"
    parts = [_clean(p) for p in re.split(r"\s+[–-]\s+", title) if _clean(p)]
    parts = [re.sub(r"\s*\[.*?\]$", "", p) for p in parts]
    parts = [p for p in parts if not re.match(r"^(IntelliJ IDEA|PyCharm|WebStorm|Rider|CLion|GoLand|PhpStorm|Android Studio|DataGrip|RustRover|RubyMine)\b", p)]
    if not parts:
        return {"text": "Idling in the IDE"}
    out = {"verb": "Editing", "folder": parts[0]}
    if len(parts) > 1:
        out["file"] = ntpath.basename(parts[-1].replace("/", "\\"))
    else:
        out["verb"] = "Working"
    return out


def visual_studio(title, ctx):
    t = _strip_suffix(title, "Microsoft Visual Studio")
    t = re.sub(r"\s*\((Running|Debugging|Administrator)\)", "", t)
    return {"verb": "Working", "folder": t} if t else {"text": "Idling"}


def notepadpp(title, ctx):
    t = _strip_suffix(title, "Notepad++")
    f, d = _path_bits(t)
    if f:
        return {"verb": "Editing", "file": f, "folder": d}
    return {"verb": "Editing", "file": t} if t else {}


def simple_doc(app, verb="Editing"):
    def parse(title, ctx):
        names = app if isinstance(app, (list, tuple)) else [app]
        t = _strip_suffix(title, *names)
        if not t or any(t.lower().startswith(n.lower()) for n in names):
            return {}
        t = re.sub(r"\s+@\s+[\d.]+%.*$", "", t)   # Photoshop zoom/colour suffix
        f, d = _path_bits(t)
        if f or d:
            return {"verb": verb, "file": f, "folder": d}
        return {"verb": verb, "file": t}
    return parse


# --------------------------------------------------------------- creative
def roblox_studio(title, ctx):
    t = _strip_suffix(title, "Roblox Studio")
    t = re.sub(r"\s*@\s*.*$", "", t)                     # "Place1 @ 19 Nov 2026"
    if not t or t.lower() == "roblox studio":
        return {"text": "Browsing experiences"}
    return {"verb": "Building", "folder": t}


def blender(title, ctx):
    f, d = _path_bits(title)
    if f:
        return {"verb": "Modeling", "file": f, "folder": d}
    # "* scene.blend - Blender 4.2" / "Blender 4.2"
    t = _strip_suffix(title, "Blender")
    t = re.sub(r"^Blender\s*[\d.]*\s*", "", t).strip(" []")
    if not t or t.lower() == "unsaved":
        return {"text": "Modeling (unsaved)"}
    return {"verb": "Modeling", "file": t}


def resolve(title, ctx):
    t = re.sub(r"^DaVinci Resolve(\s+Studio)?", "", title).strip(" -–")
    return {"verb": "Editing", "folder": t} if t else {"text": "Editing video"}


# --------------------------------------------------------------- browsers
def browser(*names):
    def parse(title, ctx):
        t = _strip_suffix(title, *names)
        t = re.sub(DASH + r"(Profile \d+|Personal|Work|Guest)$", "", t)  # Edge/Chrome profile suffix
        t = re.sub(r"\s+and \d+ more pages?$", "", t)
        if not t or t.lower() in ("new tab", "start page", "nouvel onglet"):
            return {"text": "Opening a new tab"}
        # "Video - YouTube" -> Watching on YouTube
        parts = _split(t)
        site = parts[-1] if len(parts) > 1 else None
        if site and site.lower() == "youtube":
            return {"verb": "Watching", "file": " - ".join(parts[:-1]), "folder": "YouTube"}
        if site and site.lower() == "github":
            return {"verb": "Browsing", "file": " - ".join(parts[:-1]), "folder": "GitHub"}
        return {"verb": "Browsing", "file": t}
    return parse


# --------------------------------------------------------------- system
def terminal(title, ctx):
    t = re.sub(r"^(Administrator|Admin):\s*", "", title).strip()
    f, d = _path_bits(t)
    if d or f:
        return {"verb": "Working", "folder": d or f}
    if t.lower() in ("windows powershell", "command prompt", "powershell", "terminal", "ubuntu"):
        return {"text": "Using the terminal"}
    return {"verb": "Running", "file": t[:60]}


def explorer(title, ctx):
    folder = ctx.get("explorer_path")
    if folder:
        name = ntpath.basename(folder.rstrip("\\")) or folder
        return {"verb": "Browsing", "folder": name}
    t = _strip_suffix(title, "File Explorer")
    if not t or t in ("Program Manager", ""):
        return {"skip": True}  # desktop / taskbar
    return {"verb": "Browsing", "folder": t}


def spotify(title, ctx):
    if title.lower().startswith("spotify"):
        return {"text": "Picking a song"}
    return {"verb": "Listening to", "file": title}


def generic(title, ctx):
    app = ctx.get("app_name") or ""
    t = _strip_suffix(title, app) if app else _clean(title)
    if not t or t.lower() == app.lower():
        return {}
    f, d = _path_bits(t)
    if f or d:
        return {"verb": "Working on", "file": f, "folder": d}
    parts = _split(t)
    if len(parts) >= 2 and app and parts[-1].lower().startswith(app.split()[0].lower()):
        parts = parts[:-1]
    return {"file": " - ".join(parts)}


RULES = {
    "code.exe": vscode_like(["Visual Studio Code", "Visual Studio Code - Insiders"]),
    "code - insiders.exe": vscode_like(["Visual Studio Code - Insiders"]),
    "cursor.exe": vscode_like(["Cursor"]),
    "windsurf.exe": vscode_like(["Windsurf"]),
    "antigravity.exe": vscode_like(["Antigravity"]),
    "vscodium.exe": vscode_like(["VSCodium"]),
    "devenv.exe": visual_studio,
    "notepad++.exe": notepadpp,
    "notepad.exe": simple_doc(["Notepad", "Bloc-notes"]),
    "winword.exe": simple_doc(["Word"], "Writing"),
    "excel.exe": simple_doc(["Excel"]),
    "powerpnt.exe": simple_doc(["PowerPoint"], "Presenting"),
    "robloxstudiobeta.exe": roblox_studio,
    "blender.exe": blender,
    "resolve.exe": resolve,
    "photoshop.exe": simple_doc(["Adobe Photoshop"], "Designing"),
    "illustrator.exe": simple_doc(["Adobe Illustrator"], "Designing"),
    "afterfx.exe": simple_doc(["Adobe After Effects"], "Animating"),
    "adobe premiere pro.exe": simple_doc(["Adobe Premiere Pro"], "Editing"),
    "figma.exe": simple_doc(["Figma"], "Designing"),
    "designer.exe": simple_doc(["Affinity Designer", "Affinity Designer 2"], "Designing"),
    "photo.exe": simple_doc(["Affinity Photo", "Affinity Photo 2"], "Designing"),
    "affinity.exe": simple_doc(["Affinity"], "Designing"),
    "postman.exe": simple_doc(["Postman"], "Testing APIs:"),
    "chrome.exe": browser("Google Chrome"),
    "msedge.exe": browser("Microsoft\u200b Edge", "Microsoft Edge"),
    "firefox.exe": browser("Mozilla Firefox"),
    "brave.exe": browser("Brave"),
    "opera.exe": browser("Opera"),
    "vivaldi.exe": browser("Vivaldi"),
    "arc.exe": browser("Arc"),
    "zen.exe": browser("Zen Browser"),
    "windowsterminal.exe": terminal,
    "cmd.exe": terminal,
    "powershell.exe": terminal,
    "pwsh.exe": terminal,
    "explorer.exe": explorer,
    "spotify.exe": spotify,
}
JETBRAINS = ("idea64.exe", "pycharm64.exe", "webstorm64.exe", "rider64.exe", "clion64.exe",
             "goland64.exe", "phpstorm64.exe", "studio64.exe", "datagrip64.exe", "rustrover64.exe",
             "rubymine64.exe")
for _e in JETBRAINS:
    RULES[_e] = jetbrains


def parse(exe, title, ctx=None):
    ctx = ctx or {}
    exe = (exe or "").lower()
    fn = RULES.get(exe, generic)
    out = fn(title or "", ctx) or {}
    return {k: v for k, v in out.items() if v}


def compose_state(info, show_file=True, show_folder=True):
    """Build the second line shown under the app name."""
    if info.get("text") and not (info.get("file") or info.get("folder")):
        return info["text"]
    verb = info.get("verb", "")
    f = info.get("file") if show_file else None
    d = info.get("folder") if show_folder else None
    if f and d:
        s = f"{verb} {f} • {d}"
    elif f:
        s = f"{verb} {f}"
    elif d:
        s = f"{verb} in {d}" if verb in ("Editing", "Working", "Building", "Modeling", "Working on", "Designing") else f"{verb} {d}"
    else:
        s = info.get("text") or ""
    return s.strip()
