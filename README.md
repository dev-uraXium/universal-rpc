# Universal RPC

Discord Rich Presence for **any** Windows app. Pick an app, and your Discord status shows its real name, its real logo (pulled straight from the app's `.exe`), and what you're doing in it: the file, the folder or the project.

```
Playing Roblox Studio
  [Roblox Studio logo]   Roblox Studio
                         Building in assets
                         01:02:31 elapsed
```

## Download

Grab `UniversalRPC.exe` from [Releases](../../releases) and run it. You don't need to install Python.

## Setup (one time)

1. Go to <https://discord.com/developers/applications> → **New Application**. Its name is the header on your profile card, so pick something like "Working" or "On my PC". Copy the **Application ID**.
2. Open Universal RPC, paste the ID and click **Save**.
3. Click **Show on my status** and pick an app, or pick **Whatever app I'm using** to follow the focused window.

Discord's **Settings → Activity Privacy → Share your detected activities** must be on.

## Features

- **Choose the app to show.** It stays on your status until you change it. Follow-focus mode is there too.
- **Real app logos.** The icon is extracted from the exe, uploaded once to a free image host (freeimage.host, with catbox.moe as a backup) and cached.
- **Smart details** for VS Code, Cursor, Windsurf, Antigravity, JetBrains IDEs, Visual Studio, Roblox Studio, Blender, DaVinci Resolve, Photoshop, Affinity, Figma, Office, Notepad++, browsers (YouTube and GitHub aware), Windows Terminal, File Explorer (real folder path) and Spotify. Every other app gets a generic title parser.
- **Member list** shows "Playing <your app>" instead of your Discord application's name.
- **Privacy:** private mode (app name only), a list of apps that are never shown (Discord and password managers by default), title-only hiding for chat and mail apps, and keyword blocking ("incognito", "bank", "password"…).
- **Tray icon:** closing the window keeps it running. **Start with Windows** is a toggle in the window.

Advanced settings live in `%APPDATA%\UniversalRPC\config.json`, including per-app name, logo and state overrides, buttons, and a Supabase or custom upload endpoint. The log is in `log.txt` next to it.

## Build from source

Needs Windows and Python 3.10+.

```
setup.bat
```

This installs the requirements, builds `UniversalRPC.exe` with PyInstaller, installs it to `%LOCALAPPDATA%\Programs\UniversalRPC` and adds Start menu and Desktop shortcuts. Run `debug.bat` to start from source with a console.

## Adding an app parser

Add an entry to `RULES` in `parsers.py`, keyed by the lowercase exe name. The function gets `(title, ctx)` and returns `{verb, file, folder}` or `{text}`.

## License

MIT
