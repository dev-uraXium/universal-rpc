import json
import os

DATA_DIR = os.path.join(os.environ.get("APPDATA") or os.path.expanduser("~"), "UniversalRPC")
CONFIG_FILE = os.path.join(DATA_DIR, "config.json")
os.makedirs(DATA_DIR, exist_ok=True)

DEFAULTS = {
    # Discord Developer Portal -> New Application -> copy "Application ID"
    "client_id": "",
    "config_version": 2,
    # "pinned" = always show the app you picked in the window; "auto" = follow the focused app
    "mode": "pinned",
    "pinned_exe": "",
    "pinned_name": "",
    "poll_seconds": 3,
    # Discord rate-limits presence updates; never push faster than this
    "min_update_seconds": 5,

    # Member list shows "Playing <app you're using>" instead of the Discord app's name
    "show_app_as_status": True,

    "idle_minutes": 5,
    "idle_behavior": "show",          # "show" = "Away", "clear" = hide presence while idle

    "show_file": True,
    "show_folder": True,
    "private_mode": False,            # app name + icon only, no titles at all
    "keep_timer_per_app": True,       # timer remembers how long each app has been open this session

    # never show these (case-insensitive exe names)
    "blacklist": ["Discord.exe", "DiscordPTB.exe", "DiscordCanary.exe", "KeePass.exe",
                  "KeePassXC.exe", "1Password.exe", "Bitwarden.exe", "LockApp.exe",
                  "SearchHost.exe", "ShellExperienceHost.exe", "StartMenuExperienceHost.exe",
                  "Taskmgr.exe", "UniversalRPC.exe"],
    # show app name only (no title) for these
    "hide_title_apps": ["WhatsApp.exe", "Telegram.exe", "OUTLOOK.EXE", "olk.exe", "Messenger.exe"],
    # if the window title contains any of these, hide the title for that moment
    "title_blocklist": ["password", "incognito", "inprivate", "private browsing", "bank", "login", "sign in"],

    # icon hosting: "catbox" (free, anonymous), "supabase", "custom", or "none"
    "icon_uploader": "freeimage",
    "catbox_userhash": "",
    "supabase": {"url": "", "key": "", "bucket": "rpc-icons"},
    "custom_upload": {"endpoint": "", "headers": {}},
    "fallback_image": "",             # asset key or URL used until an icon is ready

    # per-app tweaks, keyed by exe name:
    #   "RobloxStudioBeta.exe": {"name": "Roblox Studio", "icon_url": "https://...", "state": "Making games"}
    "app_overrides": {
        "explorer.exe": {"name": "File Explorer"},
        "RobloxStudioBeta.exe": {"name": "Roblox Studio"},
        "WindowsTerminal.exe": {"name": "Terminal"}
    },

    # up to 2 buttons shown on every presence: [{"label": "My GitHub", "url": "https://github.com/..."}]
    "buttons": [],
}


def load():
    cfg = json.loads(json.dumps(DEFAULTS))
    user = {}
    if os.path.exists(CONFIG_FILE):
        try:
            with open(CONFIG_FILE, encoding="utf-8") as f:
                user = json.load(f)
            for k, v in user.items():
                if isinstance(v, dict) and isinstance(cfg.get(k), dict):
                    cfg[k].update(v)
                else:
                    cfg[k] = v
        except Exception as e:
            print(f"[config] couldn't read config.json ({e}); using defaults (file left untouched)")
            return cfg
    if os.path.exists(CONFIG_FILE) and user.get("config_version", 1) < 2:   # catbox images don't load in Discord -> move to freeimage
        cfg["icon_uploader"] = "freeimage"
        cfg["config_version"] = 2
    save(cfg)  # writes any new default keys back so they're discoverable
    return cfg


def save(cfg):
    tmp = CONFIG_FILE + ".tmp"
    with open(tmp, "w", encoding="utf-8") as f:
        json.dump(cfg, f, indent=2)
    os.replace(tmp, CONFIG_FILE)
