"""Pull an app's icon out of its .exe and host it so Discord can show it.

Discord Rich Presence can't take local files — large_image must be an asset key
or a public https URL. So each icon is extracted once, uploaded once, and the URL
is cached in icons.json forever (keyed by exe path + size + mtime).
"""
import hashlib
import io
import json
import os
import threading

import requests
from PIL import Image

from config import DATA_DIR

CACHE_FILE = os.path.join(DATA_DIR, "icons.json")
ICON_DIR = os.path.join(DATA_DIR, "icons")
os.makedirs(ICON_DIR, exist_ok=True)

_lock = threading.Lock()
_pending = set()


def _load():
    try:
        with open(CACHE_FILE, encoding="utf-8") as f:
            return json.load(f)
    except Exception:
        return {}


_cache = {k: v for k, v in _load().items() if v.get("url")}  # retry past failures each launch


def _save():
    tmp = CACHE_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(_cache, f, indent=1)
    os.replace(tmp, CACHE_FILE)


def _key(exe_path):
    try:
        st = os.stat(exe_path)
        raw = f"{exe_path.lower()}|{st.st_size}|{int(st.st_mtime)}"
    except OSError:
        raw = exe_path.lower()
    return hashlib.sha1(raw.encode()).hexdigest()[:16]


# ---------------------------------------------------------------- extraction
def _extract_icoextract(exe_path):
    from icoextract import IconExtractor
    data = IconExtractor(exe_path).get_icon(num=0)
    ico = Image.open(data)
    sizes = sorted(ico.info.get("sizes", [ico.size]), key=lambda s: s[0] * s[1])
    ico.size = sizes[-1]
    ico.load()
    return ico.convert("RGBA")


def _extract_win32(exe_path):
    """Fallback: ask the shell for the icon (works for most exes, max 256px via SHGetImageList is overkill; 48px is fine)."""
    import win32con
    import win32gui
    import win32ui
    large, small = win32gui.ExtractIconEx(exe_path, 0, 1)
    hicon = (large or small)[0]
    for h in (large or []) + (small or []):
        if h != hicon:
            win32gui.DestroyIcon(h)
    size = 48
    hdc = win32ui.CreateDCFromHandle(win32gui.GetDC(0))
    bmp = win32ui.CreateBitmap()
    bmp.CreateCompatibleBitmap(hdc, size, size)
    mem = hdc.CreateCompatibleDC()
    mem.SelectObject(bmp)
    mem.FillSolidRect((0, 0, size, size), 0x00FF00FF)
    win32gui.DrawIconEx(mem.GetSafeHdc(), 0, 0, hicon, size, size, 0, None, win32con.DI_NORMAL)
    raw = bmp.GetBitmapBits(True)
    img = Image.frombuffer("RGBA", (size, size), raw, "raw", "BGRA", 0, 1)
    win32gui.DestroyIcon(hicon)
    # make the magenta key transparent
    px = img.load()
    for y in range(size):
        for x in range(size):
            r, g, b, a = px[x, y]
            px[x, y] = (r, g, b, 0) if (r, g, b) == (255, 0, 255) else (r, g, b, 255)
    return img


def extract_png(exe_path):
    img = None
    for fn in (_extract_icoextract, _extract_win32):
        try:
            img = fn(exe_path)
            if img:
                break
        except Exception:
            continue
    if img is None:
        return None
    # square canvas, upscale small icons cleanly to 512 so Discord doesn't blur them
    side = max(img.size)
    canvas = Image.new("RGBA", (side, side), (0, 0, 0, 0))
    canvas.paste(img, ((side - img.width) // 2, (side - img.height) // 2))
    if side < 512:
        resample = Image.NEAREST if side <= 64 else Image.LANCZOS
        canvas = canvas.resize((512, 512), resample)
    buf = io.BytesIO()
    canvas.save(buf, "PNG", optimize=True)
    return buf.getvalue()


# ---------------------------------------------------------------- uploaders
def _upload_catbox(png, name, cfg):
    r = requests.post(
        "https://catbox.moe/user/api.php",
        data={"reqtype": "fileupload", **({"userhash": cfg["catbox_userhash"]} if cfg.get("catbox_userhash") else {})},
        files={"fileToUpload": (name, png, "image/png")},
        timeout=30,
    )
    r.raise_for_status()
    url = r.text.strip()
    if not url.startswith("https://"):
        raise RuntimeError(f"catbox said: {url[:100]}")
    return url


def _upload_supabase(png, name, cfg):
    sb = cfg["supabase"]
    base, bucket = sb["url"].rstrip("/"), sb.get("bucket", "rpc-icons")
    r = requests.post(
        f"{base}/storage/v1/object/{bucket}/{name}",
        headers={"Authorization": f"Bearer {sb['key']}", "apikey": sb["key"],
                 "Content-Type": "image/png", "x-upsert": "true"},
        data=png, timeout=30,
    )
    r.raise_for_status()
    return f"{base}/storage/v1/object/public/{bucket}/{name}"


def _upload_custom(png, name, cfg):
    """POST multipart 'file' to your own endpoint; it must reply with the URL (plain text or {"url": ...})."""
    c = cfg["custom_upload"]
    r = requests.post(c["endpoint"], files={"file": (name, png, "image/png")},
                      headers=c.get("headers", {}), timeout=30)
    r.raise_for_status()
    try:
        return r.json()["url"]
    except Exception:
        return r.text.strip()


def _upload_freeimage(png, name, cfg):
    """freeimage.host — free, permanent, uses its published public API key."""
    r = requests.post(
        "https://freeimage.host/api/1/upload",
        data={"key": cfg.get("freeimage_key") or "6d207e02198a847aa98d0a2a901485a5", "format": "json"},
        files={"source": (name, png, "image/png")},
        timeout=30,
    )
    r.raise_for_status()
    return r.json()["image"]["url"]


UPLOADERS = {"catbox": _upload_catbox, "freeimage": _upload_freeimage,
             "supabase": _upload_supabase, "custom": _upload_custom}
status = {}   # exe_path -> "uploading" / "ok" / "failed: reason"


# ---------------------------------------------------------------- public API
_local = {}


def cached_url(exe_path, cfg=None):
    e = _cache.get(_key(exe_path), {})
    if cfg and e.get("host", "catbox") != cfg.get("icon_uploader", "freeimage"):
        return None
    return e.get("url")


def local_icon(exe_path):
    """PNG on disk for the preview in the window (extracted even if upload is off/failed)."""
    if exe_path in _local:
        return _local[exe_path]
    k = _key(exe_path)
    e = _cache.get(k, {})
    path = e.get("file")
    if not path or not os.path.exists(path):
        try:
            png = extract_png(exe_path)
            stem = os.path.splitext(os.path.basename(exe_path))[0].lower().replace(" ", "_")
            path = os.path.join(ICON_DIR, f"{stem}_{k}.png")
            if png:
                with open(path, "wb") as f:
                    f.write(png)
            else:
                path = None
        except Exception:
            path = None
    _local[exe_path] = path
    return path


def get_icon_url(exe_path, cfg, log=print):
    """Return a cached URL or None. Extraction+upload runs in the background on first sight."""
    k = _key(exe_path)
    with _lock:
        entry = _cache.get(k)
        want = cfg.get("icon_uploader", "freeimage")
        if entry and entry.get("url") and entry.get("host", "catbox") == want:
            return entry["url"]
        if entry and entry.get("failed", 0) >= 3:
            return None
        if k in _pending or cfg.get("icon_uploader", "catbox") == "none":
            return None
        _pending.add(k)
    threading.Thread(target=_work, args=(exe_path, k, cfg, log), daemon=True).start()
    return None


def _work(exe_path, k, cfg, log):
    try:
        png = extract_png(exe_path)
        if not png:
            raise RuntimeError("no icon in exe")
        stem = os.path.splitext(os.path.basename(exe_path))[0].lower().replace(" ", "_")
        name = f"{stem}_{k}.png"
        with open(os.path.join(ICON_DIR, name), "wb") as f:
            f.write(png)
        status[exe_path] = "uploading"
        first = cfg.get("icon_uploader", "freeimage")
        chain = [first] + [u for u in ("freeimage", "catbox") if u != first]
        url, errs, host = None, [], None
        for u in chain:
            try:
                url = UPLOADERS[u](png, name, cfg)
                host = u
                break
            except Exception as e:
                errs.append(f"{u}: {e}")
                log(f"[icon] {u} upload failed: {e}")
        if not url:
            raise RuntimeError("; ".join(errs)[:200])
        status[exe_path] = "ok"
        with _lock:
            _cache[k] = {"exe": exe_path, "url": url, "host": first, "served_by": host,
                         "file": os.path.join(ICON_DIR, name)}
            _save()
        log(f"[icon] {os.path.basename(exe_path)} -> {url}")
    except Exception as e:
        with _lock:
            e0 = _cache.get(k, {})
            _cache[k] = {"exe": exe_path, "failed": e0.get("failed", 0) + 1}
            _save()
        status[exe_path] = f"failed: {e}"
        log(f"[icon] failed for {exe_path}: {e}")
    finally:
        with _lock:
            _pending.discard(k)
