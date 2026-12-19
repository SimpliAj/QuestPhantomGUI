import requests
import subprocess
import sys
import os
import json
import time
import ctypes
import shutil
from datetime import datetime, timezone
import threading
import queue
import math
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from datetime import timedelta
import customtkinter as ctk
from tkinter import messagebox
import webbrowser
from PIL import Image, ImageOps, ImageTk, ImageDraw, ImageFont, ImageChops
from io import BytesIO

APP_NAME = "QuestPhantom"
def resource_path(relative_path):
    # Frozen: files are unpacked to _MEIPASS. From source: logo files live next to src/.
    base_path = getattr(sys, "_MEIPASS", os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
    return os.path.join(base_path, relative_path)

LOGO_PATH = resource_path("logo.png")
ICON_PATH = resource_path("logo.ico")
BG_COLOR = "#0E1015"
PANEL_COLOR = "#12151C"
CARD_COLOR = "#161922"
NAV_ACTIVE = "#1F2533"
NAV_HOVER = "#1A1F2B"
BORDER = "#1F2430"
BORDER_STRONG = "#2C3345"
TEXT = "#E6EAF2"
TEXT_DIM = "#A3ABBA"
MUTED_TEXT = "#8B93A3"
ACCENT_COLOR = "#6EE7B7"
ACCENT_HOVER = "#4FD0A1"
ACCENT_TEXT = "#06281C"
AMBER = "#FBBF24"
QUESTPHANTOM_SCRIPT_URL = "https://raw.githubusercontent.com/SimpliAj/QuestPhantom/refs/heads/main/main.js"
QUESTPHANTOM_README_URL = "https://github.com/SimpliAj/QuestPhantom#-installation--usage"

# ===================== DEPENDENCIES =====================
def install_dependencies():
    if getattr(sys, "frozen", False):
        return
    deps = ["requests", "pyinstaller", "customtkinter", "pypresence", "pillow"]
    for dep in deps:
        try:
            subprocess.check_call([sys.executable, "-m", "pip", "install", "--quiet", dep])
        except:
            pass

install_dependencies()

# ===================== API =====================
# Primary source first; the GitHub mirror fills in quests the API is missing (or all of them if the API is down/frozen).
QUEST_SOURCES = [
    "https://api.discordquest.com/api/quests",
    "https://raw.githubusercontent.com/aamiaa/discord-api-diff/refs/heads/main/quests.json",
]

def _fetch_source(url):
    try:
        response = requests.get(url, timeout=15)
        response.raise_for_status()
        data = response.json()
        return data if isinstance(data, list) else []
    except Exception:
        return []

def get_active_quests():
    merged = {}
    for url in QUEST_SOURCES:
        for q in _fetch_source(url):
            if isinstance(q, dict) and q.get("id") and str(q["id"]) not in merged:
                merged[str(q["id"])] = q
    now = datetime.now(timezone.utc)
    active = []
    for q in merged.values():
        config = q.get("config", q)
        starts = config.get("starts_at") or q.get("starts_at")
        expires = config.get("expires_at") or q.get("expires_at")
        if starts and expires:
            try:
                s = datetime.fromisoformat(starts.replace("Z", "+00:00"))
                e = datetime.fromisoformat(expires.replace("Z", "+00:00"))
                if s <= now <= e:
                    active.append(q)
            except ValueError:
                continue
    return active

def extract_quest_info(quest):
    config = quest.get("config", quest)
    name_candidates = [
        config.get("messages", {}).get("game_title"),
        config.get("application", {}).get("name"),
        config.get("application_name"),
        config.get("game_title"),
    ]
    app_name = next((n for n in name_candidates if n and "discord" not in str(n).lower()), None) or "Unknown Quest"

    app_id = None
    if isinstance(config.get("application"), dict):
        app_id = config["application"].get("id")
    if not app_id:
        app_id = config.get("application_id") or quest.get("application_id")

    expires = (config.get("expires_at") or "Unknown")[:10]
    quest_id = str(config.get("id") or quest.get("id", ""))
    quest_name = config.get("messages", {}).get("quest_name", "")
    colors = config.get("colors", {})
    primary = colors.get("primary", "#5865F2")
    secondary = colors.get("secondary", "#5865F2")

    target_seconds = 0
    task_keys = []
    for tc_key in ("task_config", "task_config_v2"):
        tc = config.get(tc_key, {})
        tasks = tc.get("tasks", {}) if isinstance(tc, dict) else {}
        if tasks:
            task_keys = list(tasks.keys())
            targets = [t.get("target", 0) for t in tasks.values() if isinstance(t, dict) and t.get("target", 0) > 0]
            if targets:
                target_seconds = max(targets)
            break

    SUPPORTED_TASKS = {"PLAY_ON_DESKTOP", "STREAM_ON_DESKTOP", "PLAY_ACTIVITY",
                       "PLAY_ON_PLATFORM", "PLAY_ON_XBOX", "PLAY_ON_PLAYSTATION"}
    PHONE_TASKS = {"PLAY_ON_PHONE", "PLAY_ON_MOBILE", "MOBILE_ACTIVITY"}
    VIDEO_TASKS = {"WATCH_VIDEO", "VIEW_CONTENT", "WATCH_TRAILER", "WATCH_STREAM"}

    task_keys_upper = {k.upper() for k in task_keys}
    if task_keys_upper & VIDEO_TASKS or any("VIDEO" in k for k in task_keys_upper):
        quest_support = "video"
    elif task_keys_upper & PHONE_TASKS or any("MOBILE" in k or "PHONE" in k for k in task_keys_upper):
        quest_support = "phone"
    elif task_keys_upper & SUPPORTED_TASKS:
        quest_support = "supported"
    else:
        quest_support = "unknown"

    assets = config.get("assets", {})
    if not isinstance(assets, dict):
        assets = {}
    hero_asset = assets.get("hero")
    game_tile = next((assets.get(k) for k in ("game_tile_dark", "game_tile_light", "game_tile")
                      if assets.get(k) and assets.get(k) != "PLACEHOLDER"), None)

    game_domains = {"steampowered.com", "epicgames.com", "battle.net", "origin.com",
                    "xbox.com", "playstation.com", "nintendo.com", "minecraft.net",
                    "ea.com", "ubisoft.com", "activision.com", "bethesda.net",
                    "riotgames.com", "leagueoflegends.com", "blizzard.com"}
    app_link = ""
    if isinstance(config.get("application"), dict):
        app_link = config["application"].get("link", "") or ""
    is_game = not app_link or any(d in app_link for d in game_domains)

    rewards = config.get("rewards_config", {}).get("rewards", [])
    first_reward = rewards[0] if rewards else {}
    reward_name = first_reward.get("messages", {}).get("name", "") if rewards else ""
    reward_type = first_reward.get("type") if rewards else None
    orb_quantity = first_reward.get("orb_quantity") if rewards else None

    # Discord reward types: 1 = redeemable code/item, 3 = avatar decoration, 4 = orbs.
    n = reward_name.lower()
    if orb_quantity or reward_type == 4:
        reward_category = "orbs"
    elif reward_type == 3:
        reward_category = "decoration"
    elif reward_type == 1:
        reward_category = "game_item"
    elif any(k in n for k in ["orb", "coin", "token", "credit", "gem", "gold", "currency",
                             "points", "cash", "resource", "material", "shard", "crystal"]):
        reward_category = "orbs"
    elif any(k in n for k in ["decoration", "avatar decoration", "profile effect", "nameplate",
                               "skin", "outfit", "jetpack", "wings", "hat", "buddy",
                               "costume", "aura", "effect", "profile", "cosmetic"]):
        reward_category = "decoration"
    elif any(k in n for k in ["key", "game", "dlc", "access", "code", "voucher", "license",
                               "item", "bundle", "loot", "chest", "crate", "weapon", "boost",
                               "pass", "pack", "coupon"]):
        reward_category = "game_item"
    elif reward_name:
        reward_category = "other"
    else:
        reward_category = "none"

    return {
        "app_name": str(app_name),
        "app_id": str(app_id) if app_id else "No ID",
        "expires": expires,
        "quest_id": quest_id,
        "quest_name": str(quest_name),
        "primary_color": primary,
        "secondary_color": secondary,
        "target_seconds": int(target_seconds),
        "hero_asset": hero_asset,
        "is_game": is_game,
        "reward_name": str(reward_name),
        "reward_category": reward_category,
        "orb_quantity": int(orb_quantity or 0),
        "reward_asset": first_reward.get("asset") or "",
        "game_tile": game_tile,
        "publisher": config.get("messages", {}).get("game_publisher", "") or "",
        "expires_at": config.get("expires_at") or "",
        "quest_support": quest_support,
        "task_keys": task_keys,
    }


_detectable_cache = None

def _load_detectable():
    global _detectable_cache
    if _detectable_cache is None:
        try:
            r = requests.get("https://discord.com/api/v9/applications/detectable", timeout=15)
            r.raise_for_status()
            _detectable_cache = r.json()
        except Exception:
            _detectable_cache = []

def get_detectable_entry(app_id, app_name):
    _load_detectable()
    for entry in _detectable_cache:
        if str(entry.get("id")) == str(app_id):
            return entry
    app_lower = app_name.lower()
    for entry in _detectable_cache:
        if entry.get("name", "").lower() == app_lower:
            return entry
    return None

def get_detectable_exe(app_id, app_name):
    entry = get_detectable_entry(app_id, app_name)
    if not entry:
        return None
    exes = [e for e in entry.get("executables", [])
            if not e.get("is_launcher", False) and e.get("os") == "win32"]
    if not exes:
        exes = entry.get("executables", [])
    return exes[0]["name"] if exes else None

def get_steam_appid(app_id, app_name):
    entry = get_detectable_entry(app_id, app_name)
    if not entry:
        return None
    for sku in entry.get("third_party_skus", []):
        if sku.get("distributor") == "steam":
            return sku.get("id") or sku.get("sku")
    return None


def load_logo_image(size=(64, 64)):
    if not os.path.exists(LOGO_PATH):
        return None
    try:
        img = Image.open(LOGO_PATH).resize(size, Image.LANCZOS)
        return ctk.CTkImage(light_image=img, dark_image=img, size=size)
    except Exception:
        return None

def set_windows_app_id():
    if os.name != "nt":
        return
    try:
        ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID("QuestPhantom.Desktop")
    except Exception:
        pass

def questphantom_app_dir(app_id):
    appdata = os.environ.get("APPDATA", os.path.expanduser("~"))
    return os.path.join(appdata, "QuestPhantom", str(app_id))

def questphantom_root_dir():
    return os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "QuestPhantom")

def settings_path():
    return os.path.join(questphantom_root_dir(), "settings.json")

def load_settings():
    defaults = {
        "window_geometry": "1380x880",
        "keep_exe_after_session": False,
        "quest_runs": {},
        "quest_builds": {},
    }
    try:
        with open(settings_path(), "r", encoding="utf-8") as settings_file:
            data = json.load(settings_file)
        defaults.update({k: data[k] for k in defaults if k in data})
    except Exception:
        pass
    return defaults

def save_settings(settings):
    try:
        os.makedirs(questphantom_root_dir(), exist_ok=True)
        with open(settings_path(), "w", encoding="utf-8") as settings_file:
            json.dump(settings, settings_file, indent=2)
    except Exception:
        pass

def build_manifest_path(app_id):
    return os.path.join(questphantom_app_dir(app_id), "build.json")

def write_build_manifest(app_id, app_name, exe_path):
    try:
        os.makedirs(os.path.dirname(exe_path), exist_ok=True)
        with open(build_manifest_path(app_id), "w", encoding="utf-8") as manifest:
            json.dump({
                "app_id": str(app_id),
                "app_name": app_name,
                "exe_path": exe_path,
                "created_at": datetime.now(timezone.utc).isoformat(),
            }, manifest, indent=2)
    except Exception:
        pass

def find_existing_spoofer_exe(app_id):
    app_dir = questphantom_app_dir(app_id)
    manifest_file = build_manifest_path(app_id)
    try:
        if os.path.exists(manifest_file):
            with open(manifest_file, "r", encoding="utf-8") as manifest:
                data = json.load(manifest)
            exe_path = data.get("exe_path")
            if exe_path and os.path.exists(exe_path):
                return exe_path
    except Exception:
        pass
    if not os.path.isdir(app_dir):
        return None
    for root, _dirs, files in os.walk(app_dir):
        for name in files:
            if name.lower().endswith(".exe"):
                return os.path.join(root, name)
    return None

def cleanup_spoofer_exe(exe_path, app_id):
    app_dir = questphantom_app_dir(app_id)
    try:
        if exe_path and os.path.exists(exe_path):
            os.remove(exe_path)
        manifest = build_manifest_path(app_id)
        if os.path.exists(manifest):
            os.remove(manifest)
        for root, _dirs, _files in sorted(os.walk(app_dir), key=lambda w: len(w[0]), reverse=True):
            if not os.listdir(root):
                os.rmdir(root)
    except Exception:
        pass

def is_internal_test_quest(info):
    searchable = " ".join([
        info.get("app_name", ""),
        info.get("quest_name", ""),
        info.get("reward_name", ""),
    ]).upper()
    if "PLACEHOLDER" in searchable or "[TEST]" in searchable:
        return True
    if info.get("expires") == "2030-01-01" and "V4 QUEST BUNDLE PLUS V-BUCKS X30" in searchable:
        return True
    if info.get("expires") == "2030-06-01" and "SKY RUNNERS V2" in searchable:
        return True
    return False

def _find_steam_dir():
    candidates = [
        r"C:\Program Files (x86)\Steam",
        r"C:\Program Files\Steam",
        os.path.join(os.environ.get("PROGRAMFILES(X86)", ""), "Steam"),
        os.path.join(os.environ.get("PROGRAMFILES", ""), "Steam"),
    ]
    for p in candidates:
        if p and os.path.isdir(p):
            return p
    return None

def _write_steam_manifest(steam_dir, steam_appid, game_name):
    manifest = f'''AppState
{{
\t"appid"\t\t"{steam_appid}"
\t"Universe"\t\t"1"
\t"name"\t\t"{game_name}"
\t"StateFlags"\t\t"4"
\t"installdir"\t\t"{game_name}"
\t"LastUpdated"\t\t"0"
\t"SizeOnDisk"\t\t"0"
\t"buildid"\t\t"0"
\t"LastOwner"\t\t"0"
\t"BytesToDownload"\t\t"0"
\t"BytesDownloaded"\t\t"0"
}}
'''
    manifest_path = os.path.join(steam_dir, "steamapps", f"appmanifest_{steam_appid}.acf")
    try:
        with open(manifest_path, "w") as f:
            f.write(manifest)
    except Exception:
        pass

# ===================== SPOOFER =====================
def create_spoofer_exe(app_id, app_name, quest_id, target_seconds, primary_color,
                       secondary_color, quest_name, hero_asset=None, progress_callback=None,
                       game_tile=None, reward_name=None):
    safe_name = "".join(c if c.isalnum() else "_" for c in app_name)[:50]
    py_file = f"Quest_{safe_name}.py"

    if progress_callback:
        progress_callback(f"Looking up exe name for {app_name}...")
    detectable = get_detectable_exe(app_id, app_name)
    sub_dirs = []
    if detectable:
        # Discord matches running games by the end of their path (e.g. "win64/arkascended_be.exe"),
        # so rebuild those folders instead of dropping the exe straight into the app folder.
        parts = [p for p in detectable.replace("\\", "/").split("/")
                 if p and p not in (".", "..") and ":" not in p]
        sub_dirs = parts[:-1]
        exe_name = os.path.basename(parts[-1] if parts else detectable).replace(".exe", "").replace(".app", "")
        if progress_callback:
            progress_callback(f"Found: {detectable}")
    else:
        exe_name = f"Quest_{safe_name}"
        if progress_callback:
            progress_callback("Not in detectable list, using fallback name")

    game_dir = questphantom_app_dir(app_id)
    exe_dir = os.path.join(game_dir, *sub_dirs)
    os.makedirs(exe_dir, exist_ok=True)
    if progress_callback:
        progress_callback(f"Creating spoofing exe in: {exe_dir}")

    exe_path = os.path.join(exe_dir, f"{exe_name}.exe")
    dist_exe = os.path.join("dist", f"{exe_name}.exe")

    tile_url = cdn_url(game_tile, quest_id)
    hero_url = cdn_url(hero_asset, quest_id)
    config = "\n".join(f"{k} = {v!r}" for k, v in (
        ("APPLICATION_ID", str(app_id)), ("GAME_NAME", app_name), ("QUEST_NAME", quest_name),
        ("REWARD_NAME", reward_name or ""), ("TARGET_SECONDS", int(target_seconds or 0)),
        ("TILE_URL", tile_url), ("HERO_URL", hero_url)))
    code = ACTIVITY_TEMPLATE.replace("__CONFIG__", config)

    # Bake the artwork into the exe so the window and taskbar show it even offline.
    asset_dir = os.path.abspath(f"{exe_name}_assets")
    shutil.rmtree(asset_dir, ignore_errors=True)
    os.makedirs(asset_dir, exist_ok=True)
    asset_files = []
    icon_file = None
    for url, name in ((tile_url, "qp_tile.png"), (hero_url, "qp_hero.png")):
        if not url:
            continue
        try:
            r = requests.get(url, timeout=15)
            r.raise_for_status()
            img = Image.open(BytesIO(r.content)).convert("RGBA")
        except Exception:
            continue
        img.save(os.path.join(asset_dir, name))
        asset_files.append(os.path.join(asset_dir, name))
        if name == "qp_tile.png":
            icon_file = os.path.join(asset_dir, "qp_icon.ico")
            ImageOps.fit(img, (256, 256), Image.LANCZOS).save(
                icon_file, sizes=[(16, 16), (24, 24), (32, 32), (48, 48), (64, 64), (128, 128), (256, 256)])
            asset_files.append(icon_file)
    asset_lines = "".join(f"datas.append((r'{f}', '.'))\n" for f in asset_files)

    with open(py_file, "w", encoding="utf-8") as f:
        f.write(code)

    if progress_callback:
        progress_callback(f"Building {app_name} as {exe_name}.exe ...")

    if getattr(sys, "frozen", False):
        python_exe = shutil.which("python") or shutil.which("python3")
        if not python_exe:
            if progress_callback:
                progress_callback("Error: Python not found in PATH — cannot build from .exe")
            return None
        prefix_result = subprocess.run(
            [python_exe, "-c", "import sys; print(sys.prefix)"],
            capture_output=True, text=True, creationflags=subprocess.CREATE_NO_WINDOW
        )
        python_prefix = prefix_result.stdout.strip()
    else:
        python_exe = sys.executable
        python_prefix = sys.prefix

    # pyi_rth__tkinter.py expects TCL_LIBRARY=_tcl_data and TK_LIBRARY=_tk_data,
    # so bundle the CONTENTS of tcl8.x / tk8.x directly into those dest dirs.
    import re as _re
    tcl_root = os.path.join(python_prefix, "tcl")
    tcl_datas_lines = ""
    if os.path.isdir(tcl_root):
        for name in os.listdir(tcl_root):
            src = os.path.join(tcl_root, name)
            if os.path.isdir(src):
                if _re.match(r'tcl\d+\.\d+', name):
                    tcl_datas_lines += f"datas.append((r'{src}', '_tcl_data'))\n"
                elif _re.match(r'tk\d+\.\d+', name):
                    tcl_datas_lines += f"datas.append((r'{src}', '_tk_data'))\n"

    spec_content = f"""# -*- mode: python ; coding: utf-8 -*-
from PyInstaller.utils.hooks import collect_data_files
datas = []
datas += collect_data_files('customtkinter')
{tcl_datas_lines}
{asset_lines}
a = Analysis(
    [r'{py_file}'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['PIL', 'PIL.Image', 'PIL.ImageOps', 'PIL.ImageDraw', 'PIL.ImageTk', 'customtkinter', 'pypresence', 'requests', 'tkinter', '_tkinter'],
    hookspath=[],
    hooksconfig={{}},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name='{exe_name}',
    icon={icon_file!r},
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    upx_exclude=[],
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
)
"""
    spec_file = f"{exe_name}.spec"
    with open(spec_file, "w", encoding="utf-8") as f:
        f.write(spec_content)

    log_path = "build.log"
    try:
        result = subprocess.run(
            [python_exe, "-m", "PyInstaller", "--clean", "--noconfirm", spec_file],
            capture_output=True, text=True, timeout=300,
            creationflags=subprocess.CREATE_NO_WINDOW
        )
        shutil.rmtree(asset_dir, ignore_errors=True)
        with open(log_path, "w", encoding="utf-8") as lf:
            lf.write(result.stdout + "\n" + result.stderr)

        if os.path.exists(dist_exe):
            shutil.copy2(dist_exe, exe_path)
            write_build_manifest(app_id, app_name, exe_path)
            if progress_callback:
                progress_callback(f"Built {app_name} -> {exe_name}.exe")
            return exe_path
        else:
            if progress_callback:
                progress_callback("Build failed - see build.log")
            return None
    except subprocess.TimeoutExpired:
        if progress_callback:
            progress_callback("Timeout after 5 min")
        return None
    except Exception as e:
        with open(log_path, "w", encoding="utf-8") as lf:
            lf.write(str(e))
        if progress_callback:
            progress_callback(f"Error: {e}")
        return None

ACTIVITY_TEMPLATE = r'''# -*- coding: utf-8 -*-
import ctypes
import os
import sys
import threading
import time
from io import BytesIO

import customtkinter as ctk
import requests
from PIL import Image, ImageDraw, ImageOps, ImageTk
from pypresence import Presence

__CONFIG__

BG = "#0E1015"
CARD = "#161922"
BORDER = "#1F2430"
TEXT = "#E6EAF2"
DIM = "#A3ABBA"
MUTED = "#8B93A3"
ACCENT = "#6EE7B7"
AMBER = "#FBBF24"
RED = "#F87171"


def bundled(name):
    path = os.path.join(getattr(sys, "_MEIPASS", os.path.dirname(os.path.abspath(__file__))), name)
    return path if os.path.exists(path) else None


def load_image(file_name, url):
    path = bundled(file_name)
    try:
        if path:
            return Image.open(path).convert("RGBA")
        if url:
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            return Image.open(BytesIO(r.content)).convert("RGBA")
    except Exception:
        pass
    return None


def rounded(img, size, radius, bg):
    s = 2
    big = ImageOps.fit(img, (size[0] * s, size[1] * s), Image.LANCZOS)
    mask = Image.new("L", big.size, 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, big.size[0] - 1, big.size[1] - 1], radius=radius * s, fill=255)
    base = Image.new("RGBA", big.size, bg)
    base.paste(big, (0, 0), mask)
    return ctk.CTkImage(light_image=base, dark_image=base, size=size)


def initial_elapsed():
    try:
        if "--initial-elapsed" in sys.argv:
            return max(0, int(float(sys.argv[sys.argv.index("--initial-elapsed") + 1])))
    except Exception:
        pass
    return 0


def clock(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    return f"{m:02d}:{s:02d}"


class ActivityWindow(ctk.CTk):
    def __init__(self):
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(f"QuestPhantom.Activity.{APPLICATION_ID}")
        except Exception:
            pass
        super().__init__()
        ctk.set_appearance_mode("dark")
        self.title(f"{GAME_NAME} - QuestPhantom")
        self.geometry("440x530")
        self.resizable(False, False)
        self.configure(fg_color=BG)
        self.protocol("WM_DELETE_WINDOW", self.destroy)

        self.tile_pil = load_image("qp_tile.png", TILE_URL)
        self.hero_pil = load_image("qp_hero.png", HERO_URL)
        if self.tile_pil:
            ico = self.tile_pil.resize((256, 256), Image.LANCZOS)
            self._icon = ImageTk.PhotoImage(ico)
            self.iconphoto(True, self._icon)
            ico_path = bundled("qp_icon.ico")
            if ico_path:
                try:
                    self.iconbitmap(ico_path)
                except Exception:
                    pass

        card = ctk.CTkFrame(self, fg_color=CARD, corner_radius=16, border_width=1, border_color=BORDER)
        card.pack(fill="both", expand=True, padx=16, pady=16)

        hero = ctk.CTkLabel(card, text="", width=406, height=180, fg_color="#20242F", corner_radius=14)
        hero.pack(padx=1, pady=(1, 0))
        if self.hero_pil:
            hero.configure(image=rounded(self.hero_pil, (406, 180), 14, CARD), fg_color="transparent")

        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(16, 0))
        if self.tile_pil:
            ctk.CTkLabel(head, text="", image=rounded(self.tile_pil, (52, 52), 12, CARD)).pack(side="left")
        names = ctk.CTkFrame(head, fg_color="transparent")
        names.pack(side="left", padx=14, fill="x", expand=True)
        ctk.CTkLabel(names, text=GAME_NAME, font=ctk.CTkFont(family="Segoe UI Semibold", size=19),
                     text_color=TEXT, anchor="w").pack(fill="x")
        ctk.CTkLabel(names, text=REWARD_NAME or QUEST_NAME, font=ctk.CTkFont(family="Segoe UI", size=13),
                     text_color=DIM, anchor="w").pack(fill="x")

        status = ctk.CTkFrame(card, fg_color="transparent")
        status.pack(fill="x", padx=20, pady=(18, 0))
        self.dot = ctk.CTkLabel(status, text="●", text_color=AMBER, font=ctk.CTkFont(size=14))
        self.dot.pack(side="left")
        self.status = ctk.CTkLabel(status, text="Connecting to Discord…", text_color=DIM,
                                   font=ctk.CTkFont(family="Segoe UI", size=13))
        self.status.pack(side="left", padx=(6, 0))

        self.bar = ctk.CTkProgressBar(card, height=10, corner_radius=5, progress_color=ACCENT, fg_color="#262C3A")
        self.bar.pack(fill="x", padx=20, pady=(12, 0))
        self.bar.set(0)
        foot = ctk.CTkFrame(card, fg_color="transparent")
        foot.pack(fill="x", padx=20, pady=(8, 0))
        self.pct = ctk.CTkLabel(foot, text="0%", text_color=ACCENT, font=ctk.CTkFont(family="Segoe UI Semibold", size=13))
        self.pct.pack(side="left")
        self.time_label = ctk.CTkLabel(foot, text="", text_color=DIM, font=ctk.CTkFont(family="Segoe UI", size=13))
        self.time_label.pack(side="right")

        self.note = ctk.CTkLabel(card, text="Keep this window open until it reaches 100%.", text_color=MUTED,
                                 font=ctk.CTkFont(family="Segoe UI", size=12))
        self.note.pack(pady=(14, 0))
        self.stop_btn = ctk.CTkButton(card, text="Stop", height=40, corner_radius=10, fg_color="transparent",
                                      hover_color="#1A1F2B", border_width=1, border_color="#3A4254", text_color=TEXT,
                                      font=ctk.CTkFont(family="Segoe UI Semibold", size=13), command=self.destroy)
        self.stop_btn.pack(fill="x", padx=20, pady=(14, 20), side="bottom")

        self.connected = None
        self.initial = initial_elapsed()
        self.start = time.time()
        self.rpc = None
        threading.Thread(target=self._rpc_loop, daemon=True).start()
        self._tick()

    def _set_connected(self, ok):
        if ok == self.connected:
            return
        self.connected = ok
        self.dot.configure(text_color=ACCENT if ok else RED)
        self.status.configure(text="Connected to Discord" if ok else "Discord not found – open the Discord desktop app")

    def _tick(self):
        elapsed = self.initial + int(time.time() - self.start)
        if TARGET_SECONDS > 0:
            shown = min(elapsed, TARGET_SECONDS)
            self.bar.set(shown / TARGET_SECONDS)
            self.pct.configure(text=f"{int(shown * 100 / TARGET_SECONDS)}%")
            self.time_label.configure(text=f"{clock(shown)} / {clock(TARGET_SECONDS)}")
            if elapsed >= TARGET_SECONDS:
                self.note.configure(text="Quest complete – claim your reward in Discord.", text_color=ACCENT)
                self.stop_btn.configure(text="Close")
                self.after(4000, self.destroy)
                return
        else:
            self.time_label.configure(text=clock(elapsed))
        self.after(1000, self._tick)

    def _rpc_loop(self):
        start = int(time.time()) - self.initial
        while True:
            try:
                if self.rpc is None:
                    self.rpc = Presence(APPLICATION_ID)
                    self.rpc.connect()
                self.rpc.update(state="In Game", details="Playing", name=GAME_NAME, large_text=GAME_NAME, start=start)
                self.after(0, lambda: self._set_connected(True))
            except Exception:
                self.rpc = None
                self.after(0, lambda: self._set_connected(False))
            time.sleep(15)


if __name__ == "__main__":
    ActivityWindow().mainloop()
'''


# ===================== IMAGES & ICONS =====================
def _font(size, bold=False):
    for name in (("segoeuib.ttf", "arialbd.ttf") if bold else ("segoeui.ttf", "arial.ttf")):
        try:
            return ImageFont.truetype(name, size)
        except Exception:
            continue
    return ImageFont.load_default()

def rounded_image(pil, size, radius, bg):
    scale = 2
    w, h = size[0] * scale, size[1] * scale
    img = ImageOps.fit(pil.convert("RGBA"), (w, h), Image.LANCZOS)
    mask = Image.new("L", (w * 2, h * 2), 0)
    ImageDraw.Draw(mask).rounded_rectangle([0, 0, w * 2 - 1, h * 2 - 1], radius=radius * scale * 2, fill=255)
    mask = mask.resize((w, h), Image.LANCZOS)
    img.putalpha(ImageChops.multiply(img.getchannel("A"), mask))
    base = Image.new("RGBA", (w, h), bg)
    base.alpha_composite(img)
    return ctk.CTkImage(light_image=base, dark_image=base, size=size)

TILE_COLORS = ["#7A4BD1", "#2F7D5B", "#B2452F", "#2563EB", "#C2410C", "#0F766E", "#8A6A1F", "#1D4ED8", "#9D174D"]

def initials_image(name, size, radius, bg):
    words = [w for w in "".join(c if c.isalnum() else " " for c in name).split() if w]
    letters = "".join(w[0] for w in words[:2]).upper() or "?"
    color = TILE_COLORS[sum(map(ord, name)) % len(TILE_COLORS)]
    s = size[0] * 4
    im = Image.new("RGBA", (s, s), color)
    d = ImageDraw.Draw(im)
    f = _font(int(s * 0.36), bold=True)
    box = d.textbbox((0, 0), letters, font=f)
    d.text(((s - (box[2] - box[0])) / 2 - box[0], (s - (box[3] - box[1])) / 2 - box[1]), letters, font=f, fill="#FFFFFF")
    return rounded_image(im, size, radius, bg)

def orb_image(size, bg):
    s = 256
    im = Image.new("RGBA", (s, s), "#1E2042")
    d = ImageDraw.Draw(im)
    d.ellipse([28, 28, 228, 228], fill="#5B5FEF")
    d.ellipse([63, 63, 193, 193], fill="#8B8CF8")
    c = s / 2
    d.polygon([(c, 63), (c + 22, c - 22), (193, c), (c + 22, c + 22), (c, 193), (c - 22, c + 22), (63, c), (c - 22, c - 22)], fill="#FFFFFF")
    return rounded_image(im, size, max(4, size[0] // 5), bg)

def symbol_image(kind, size, bg):
    s = 256
    tint = {"decoration": ("#3A1D3F", "#F0ABFC"), "game_item": ("#2A2414", "#FCD34D")}.get(kind, ("#232938", "#A3ABBA"))
    im = Image.new("RGBA", (s, s), tint[0])
    d = ImageDraw.Draw(im)
    if kind == "decoration":
        d.ellipse([58, 70, 198, 210], outline=tint[1], width=16)
        d.ellipse([103, 115, 153, 165], fill=tint[1])
    else:
        d.rounded_rectangle([56, 104, 200, 208], radius=14, outline=tint[1], width=14)
        d.line([128, 104, 128, 208], fill=tint[1], width=14)
        d.line([56, 140, 200, 140], fill=tint[1], width=14)
    return rounded_image(im, size, max(4, size[0] // 5), bg)

def line_icon(kind, color, size=18):
    s = size * 6
    im = Image.new("RGBA", (s, s), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    w = max(2, int(s * 0.09))
    p = lambda *v: [x * s for x in v]
    if kind == "grid":
        for x, y in ((0.12, 0.12), (0.58, 0.12), (0.12, 0.58), (0.58, 0.58)):
            d.rounded_rectangle(p(x, y, x + 0.3, y + 0.3), radius=int(s * 0.06), outline=color, width=w)
    elif kind == "clock":
        d.ellipse(p(0.1, 0.1, 0.9, 0.9), outline=color, width=w)
        d.line(p(0.5, 0.28, 0.5, 0.52, 0.66, 0.62), fill=color, width=w, joint="curve")
    elif kind == "check":
        d.line(p(0.14, 0.52, 0.38, 0.76, 0.86, 0.26), fill=color, width=w, joint="curve")
    elif kind == "video":
        d.rounded_rectangle(p(0.08, 0.22, 0.92, 0.78), radius=int(s * 0.1), outline=color, width=w)
        d.polygon(p(0.42, 0.37, 0.64, 0.5, 0.42, 0.63), fill=color)
    elif kind == "chart":
        for x, top in ((0.2, 0.45), (0.45, 0.15), (0.7, 0.55)):
            d.line(p(x, top, x, 0.85), fill=color, width=w)
        d.line(p(0.06, 0.88, 0.94, 0.88), fill=color, width=w)
    elif kind == "help":
        d.ellipse(p(0.1, 0.1, 0.9, 0.9), outline=color, width=w)
        d.arc(p(0.36, 0.26, 0.64, 0.54), start=180, end=90, fill=color, width=w)
        d.line(p(0.5, 0.54, 0.5, 0.62), fill=color, width=w)
        d.ellipse(p(0.46, 0.7, 0.54, 0.78), fill=color)
    elif kind == "settings":
        for y, x in ((0.25, 0.35), (0.5, 0.65), (0.75, 0.3)):
            d.line(p(0.1, y, 0.9, y), fill=color, width=w)
            d.ellipse(p(x - 0.09, y - 0.09, x + 0.09, y + 0.09), fill=PANEL_COLOR, outline=color, width=w)
    elif kind == "refresh":
        d.arc(p(0.14, 0.14, 0.86, 0.86), start=40, end=330, fill=color, width=w)
        d.polygon(p(0.92, 0.12, 0.92, 0.46, 0.6, 0.38), fill=color)
    im = im.resize((size * 2, size * 2), Image.LANCZOS)
    return ctk.CTkImage(light_image=im, dark_image=im, size=(size, size))

def cdn_url(path, quest_id=""):
    if not path or path == "PLACEHOLDER":
        return None
    if path.startswith("http"):
        return path
    if "/" in path:
        return f"https://cdn.discordapp.com/{path}"
    return f"https://cdn.discordapp.com/quests/{quest_id}/{path}"

def reward_image_url(info):
    asset = info.get("reward_asset") or ""
    if not asset or asset == "PLACEHOLDER":
        return None
    if asset.lower().endswith((".mp4", ".webm")):
        # Decorations ship as video; Discord's media proxy returns a still frame.
        path = asset if "/" in asset else f"quests/{info.get('quest_id')}/{asset}"
        return f"https://media.discordapp.net/{path}?format=png&width=160&height=160"
    return cdn_url(asset, info.get("quest_id"))

def parse_iso(value):
    try:
        return datetime.fromisoformat(str(value).replace("Z", "+00:00"))
    except ValueError:
        return None

def expires_text(info):
    exp = parse_iso(info.get("expires_at"))
    if not exp:
        return info.get("expires", ""), False
    left = (exp - datetime.now(timezone.utc)).total_seconds()
    if left <= 0:
        return "expired", True
    if left < 86400:
        return f"in {max(1, int(left // 3600))} h", True
    days = math.ceil(left / 86400)
    return (f"in {days} day" if days == 1 else f"in {days} days"), days <= 3

def fmt_clock(seconds):
    m, s = divmod(max(0, int(seconds)), 60)
    return f"{m:02d}:{s:02d}"

def fmt_duration(seconds):
    if seconds < 60:
        return f"{int(seconds)} sec"
    minutes = int(round(seconds / 60))
    if minutes < 60:
        return f"{minutes} min"
    return f"{minutes // 60} h {minutes % 60} min" if minutes % 60 else f"{minutes // 60} h"

REWARD_KIND_LABEL = {"orbs": "Orbs", "decoration": "Avatar decoration", "game_item": "In-game item"}
REWARD_KIND_COLOR = {"orbs": "#A5A6FB", "decoration": "#F0ABFC", "game_item": "#FCD34D"}


# ===================== MAIN GUI =====================
class QuestSpooferApp(ctk.CTk):
    def __init__(self):
        set_windows_app_id()
        super().__init__()
        self.settings = load_settings()
        self.title(APP_NAME)
        self._apply_window_icon()
        self.geometry(self.settings.get("window_geometry", "1380x880"))
        self.minsize(1120, 720)
        self.configure(fg_color=BG_COLOR)
        ctk.set_appearance_mode("dark")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        self.keep_exe_var = ctk.BooleanVar(value=bool(self.settings.get("keep_exe_after_session", False)))
        self._ui_queue = queue.Queue()
        self._image_pool = ThreadPoolExecutor(max_workers=6)
        self._image_cache = {}
        self._pil_cache = {}
        self._build_lock = threading.Lock()
        self.sessions = {}
        self.building = set()
        self.built_exes = {}
        self._all_infos = []
        self._video_infos = []
        self._total_raw = 0
        self._unsupported_count = 0
        self._loaded_at = None
        self._row_widgets = {}
        self._session_widgets = {}
        self.reward_filter = "All"
        self.search_text = ""
        self._filter_job = None
        self.stats_range = "All time"
        self.current_page = "available"

        self.font_h1 = ctk.CTkFont(family="Segoe UI Semibold", size=24)
        self.font_h2 = ctk.CTkFont(family="Segoe UI Semibold", size=18)
        self.font_body = ctk.CTkFont(family="Segoe UI", size=14)
        self.font_bold = ctk.CTkFont(family="Segoe UI Semibold", size=14)
        self.font_small = ctk.CTkFont(family="Segoe UI", size=12)
        self.font_small_bold = ctk.CTkFont(family="Segoe UI Semibold", size=12)
        self.font_label = ctk.CTkFont(family="Segoe UI Semibold", size=11)
        self.font_big = ctk.CTkFont(family="Segoe UI Semibold", size=30)

        self.grid_columnconfigure(1, weight=1)
        self.grid_rowconfigure(0, weight=1)
        self._build_sidebar()
        self.main = ctk.CTkFrame(self, fg_color=BG_COLOR, corner_radius=0)
        self.main.grid(row=0, column=1, sticky="nsew")
        self.main.grid_columnconfigure(0, weight=1)
        self.main.grid_rowconfigure(0, weight=1)
        self.page_host = ctk.CTkFrame(self.main, fg_color=BG_COLOR, corner_radius=0)
        self.page_host.grid(row=0, column=0, sticky="nsew", padx=32, pady=(24, 8))
        self.status = ctk.CTkLabel(self.main, text="", text_color=MUTED_TEXT, font=self.font_small, anchor="w")
        self.status.grid(row=1, column=0, sticky="ew", padx=32, pady=(0, 10))

        self.after(50, self._drain_ui_queue)
        self.after(1000, self._tick_sessions)
        self.after(30000, self._tick_sources_label)
        self.show_page("available")
        self.load_quests()

    # ---------- threading helpers ----------
    def run_on_ui(self, fn):
        self._ui_queue.put(fn)

    def _drain_ui_queue(self):
        try:
            while True:
                self._ui_queue.get_nowait()()
        except queue.Empty:
            pass
        self.after(50, self._drain_ui_queue)

    def set_status(self, text):
        self.run_on_ui(lambda: self.status.configure(text=text))

    # ---------- images ----------
    def _fetch_pil(self, url):
        if url in self._pil_cache:
            return self._pil_cache[url]
        try:
            r = requests.get(url, timeout=10)
            r.raise_for_status()
            img = Image.open(BytesIO(r.content))
            img.load()
        except Exception:
            img = None
        self._pil_cache[url] = img
        return img

    def load_image(self, label, url, size, radius, bg, fallback):
        label.configure(image=fallback)
        label._qp_image = fallback
        if not url:
            return
        key = (url, size, radius, bg)
        if key in self._image_cache:
            label.configure(image=self._image_cache[key])
            label._qp_image = self._image_cache[key]
            return

        def work():
            pil = self._fetch_pil(url)
            if pil is None:
                return

            def apply():
                if key not in self._image_cache:
                    self._image_cache[key] = rounded_image(pil, size, radius, bg)
                if label.winfo_exists():
                    label.configure(image=self._image_cache[key])
                    label._qp_image = self._image_cache[key]
            self.run_on_ui(apply)
        self._image_pool.submit(work)

    def game_icon(self, parent, info, size, bg):
        label = ctk.CTkLabel(parent, text="", width=size, height=size)
        self.load_image(label, cdn_url(info.get("game_tile"), info.get("quest_id")), (size, size),
                        max(6, size // 4), bg, initials_image(info.get("app_name", "?"), (size, size), max(6, size // 4), bg))
        return label

    def reward_icon(self, parent, info, size, bg):
        label = ctk.CTkLabel(parent, text="", width=size, height=size)
        kind = info.get("reward_category")
        if kind == "orbs":
            label.configure(image=orb_image((size, size), bg))
            label._qp_image = label.cget("image")
            return label
        self.load_image(label, info.get("reward_image_url") or reward_image_url(info), (size, size),
                        max(6, size // 4), bg, symbol_image(kind, (size, size), bg))
        return label

    # ---------- sidebar ----------
    def _build_sidebar(self):
        bar = ctk.CTkFrame(self, fg_color=PANEL_COLOR, corner_radius=0, width=236, border_width=0)
        bar.grid(row=0, column=0, sticky="nsw")
        bar.grid_propagate(False)
        bar.pack_propagate(False)
        ctk.CTkFrame(self, fg_color=BORDER, width=1, corner_radius=0).grid(row=0, column=0, sticky="nse")

        brand = ctk.CTkFrame(bar, fg_color="transparent")
        brand.pack(fill="x", padx=20, pady=(22, 22))
        self._logo_img = load_logo_image((38, 38))
        ctk.CTkLabel(brand, text="" if self._logo_img else "QP", image=self._logo_img, width=38, height=38).pack(side="left")
        ctk.CTkLabel(brand, text=APP_NAME, font=ctk.CTkFont(family="Segoe UI Semibold", size=18),
                     text_color=TEXT).pack(side="left", padx=(12, 0))

        self.nav = {}
        self._nav_label(bar, "QUESTS", top=0)
        self._nav_item(bar, "available", "Available", "grid")
        self._nav_item(bar, "running", "Running", "clock")
        self._nav_item(bar, "completed", "Completed", "check")
        self._nav_item(bar, "video", "Video quests", "video")
        self._nav_label(bar, "INSIGHTS", top=16)
        self._nav_item(bar, "stats", "Stats", "chart")

        bottom = ctk.CTkFrame(bar, fg_color="transparent")
        bottom.pack(side="bottom", fill="x", pady=(0, 16))
        self.sources_box = ctk.CTkFrame(bottom, fg_color=CARD_COLOR, corner_radius=10)
        self.sources_box.pack(fill="x", padx=14, pady=(10, 0), side="bottom")
        self.sources_label = ctk.CTkLabel(self.sources_box, text="Loading quests…", font=self.font_small,
                                          text_color=MUTED_TEXT, justify="left", anchor="w")
        self.sources_label.pack(fill="x", padx=12, pady=10)
        self._nav_item(bottom, "settings", "Settings", "settings", side="bottom")
        self._nav_item(bottom, "help", "How it works", "help", side="bottom")

    def _nav_label(self, parent, text, top):
        ctk.CTkLabel(parent, text=text, font=self.font_label, text_color=MUTED_TEXT, anchor="w").pack(
            fill="x", padx=26, pady=(top, 4))

    def _nav_item(self, parent, key, text, icon, side="top"):
        icons = (line_icon(icon, TEXT_DIM), line_icon(icon, ACCENT_COLOR))
        btn = ctk.CTkButton(parent, text=text, image=icons[0], anchor="w", height=42, corner_radius=10,
                            fg_color="transparent", hover_color=NAV_HOVER, text_color="#C9D1DE",
                            font=self.font_body, compound="left", command=lambda: self.show_page(key))
        btn.pack(fill="x", padx=14, pady=1, side=side)
        badge = ctk.CTkLabel(btn, text="", font=self.font_small_bold, text_color=TEXT_DIM, fg_color=PANEL_COLOR,
                             corner_radius=9, height=20)
        badge.bind("<Button-1>", lambda _e: self.show_page(key))
        self.nav[key] = (btn, badge, icons)

    def _refresh_nav(self):
        completed = len(self._completed_runs())
        counts = {"available": len(self._all_infos), "running": len(self.sessions),
                  "completed": completed, "video": len(self._video_infos)}
        for key, (btn, badge, icons) in self.nav.items():
            active = key == self.current_page
            btn.configure(fg_color=NAV_ACTIVE if active else "transparent",
                          text_color="#FFFFFF" if active else "#C9D1DE",
                          image=icons[1] if active else icons[0])
            n = counts.get(key)
            if not n:
                badge.place_forget()
                continue
            if key == "running":
                badge.configure(text=f" {n} ", fg_color="#2D2410", text_color=AMBER, corner_radius=9)
            else:
                badge.configure(text=str(n), fg_color=NAV_ACTIVE if active else PANEL_COLOR, text_color=TEXT_DIM,
                                corner_radius=0)
            badge.place(relx=1.0, x=-12, rely=0.5, anchor="e")

    def _tick_sources_label(self):
        self._update_sources_label()
        self.after(30000, self._tick_sources_label)

    def _update_sources_label(self):
        if not self._loaded_at:
            return
        mins = int((time.time() - self._loaded_at) // 60)
        ago = "just now" if mins < 1 else f"{mins} min ago"
        self.sources_label.configure(
            text=f"{len(self._all_infos)} game quests · {self._unsupported_count} other\nUpdated {ago}")

    # ---------- pages ----------
    def show_page(self, key):
        self.current_page = key
        for w in self.page_host.winfo_children():
            w.destroy()
        self._row_widgets = {}
        self._session_widgets = {}
        self.status.configure(text="")
        {"available": self._page_available, "running": self._page_running, "completed": self._page_completed,
         "video": self._page_video, "stats": self._page_stats, "help": self._page_help,
         "settings": self._page_settings}[key]()
        self._refresh_nav()

    def _page_header(self, parent, title, subtitle=""):
        head = ctk.CTkFrame(parent, fg_color="transparent")
        head.pack(fill="x", pady=(0, 16))
        ctk.CTkLabel(head, text=title, font=self.font_h1, text_color=TEXT).pack(side="left")
        if subtitle:
            ctk.CTkLabel(head, text=subtitle, font=self.font_small, text_color=MUTED_TEXT).pack(side="left", padx=(14, 0), pady=(6, 0))
        return head

    def _card(self, parent, **kw):
        return ctk.CTkFrame(parent, fg_color=CARD_COLOR, corner_radius=14, border_width=1, border_color=BORDER, **kw)

    def _notice(self, parent, text):
        box = ctk.CTkFrame(parent, fg_color="#1F1A0E", corner_radius=10, border_width=1, border_color="#4A3B12")
        box.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(box, text="!", width=22, height=22, corner_radius=11, fg_color=AMBER, text_color="#1F1A0E",
                     font=self.font_small_bold).pack(side="left", padx=(14, 10), pady=10)
        ctk.CTkLabel(box, text=text, font=self.font_body, text_color="#F5DFA0", anchor="w", justify="left",
                     wraplength=900).pack(side="left", fill="x", expand=True, pady=10, padx=(0, 14))

    def _empty(self, parent, text):
        box = self._card(parent)
        box.pack(fill="x", pady=4)
        ctk.CTkLabel(box, text=text, font=self.font_body, text_color=MUTED_TEXT).pack(padx=20, pady=28)

    # ----- available -----
    def _page_available(self):
        page = self.page_host
        if self.sessions:
            self._page_header(page, "Running now", "Keep the activity windows open until they reach 100%")
            self._session_grid(page)
            ctk.CTkFrame(page, fg_color="transparent", height=8).pack()

        head = ctk.CTkFrame(page, fg_color="transparent")
        head.pack(fill="x", pady=(0, 12))
        ctk.CTkLabel(head, text="Available quests", font=self.font_h1 if not self.sessions else self.font_h2,
                     text_color=TEXT).pack(side="left")
        ctk.CTkButton(head, text="", image=line_icon("refresh", TEXT_DIM, 16), width=38, height=38, corner_radius=10,
                      fg_color=CARD_COLOR, hover_color=NAV_HOVER, border_width=1, border_color=BORDER_STRONG,
                      command=self.load_quests).pack(side="right")
        seg = ctk.CTkSegmentedButton(head, values=["All", "Orbs", "Deco", "Items"], command=self._set_reward_filter,
                                     height=38, font=self.font_small_bold, fg_color=CARD_COLOR,
                                     selected_color=NAV_ACTIVE, selected_hover_color=NAV_ACTIVE,
                                     unselected_color=CARD_COLOR, unselected_hover_color=NAV_HOVER,
                                     text_color=TEXT, corner_radius=10)
        seg.set(self.reward_filter)
        seg.pack(side="right", padx=10)
        self.search_entry = ctk.CTkEntry(head, width=260, height=38, placeholder_text="Search game or reward",
                                         fg_color=CARD_COLOR, border_color=BORDER_STRONG, corner_radius=10,
                                         font=self.font_body, text_color=TEXT, placeholder_text_color=MUTED_TEXT)
        if self.search_text:
            self.search_entry.insert(0, self.search_text)
        self.search_entry.bind("<KeyRelease>", lambda _e: self._queue_filter_apply())
        self.search_entry.pack(side="right")

        self._notice(page, "Accept each quest in Discord first (Discord → Quests → Accept). Discord only counts play "
                           "time for quests you have accepted.")

        table = self._card(page)
        table.pack(fill="both", expand=True)
        self._table_header(table, ["Game", "Reward", "Time", "Expires", "Action"])
        self.table_body = ctk.CTkScrollableFrame(table, fg_color=CARD_COLOR, corner_radius=0,
                                                 scrollbar_button_color=BORDER_STRONG,
                                                 scrollbar_button_hover_color="#465166")
        self.table_body.pack(fill="both", expand=True, padx=2, pady=(0, 8))
        self._fill_table()

    def _columns(self, frame):
        for col, weight in enumerate((22, 18, 7, 9, 12)):
            frame.grid_columnconfigure(col, weight=weight, uniform="cols")

    def _table_header(self, table, names):
        head = ctk.CTkFrame(table, fg_color="#12151C", corner_radius=0, height=38)
        head.pack(fill="x", padx=1, pady=(1, 0))
        self._columns(head)
        for col, name in enumerate(names):
            ctk.CTkLabel(head, text=name.upper(), font=self.font_label, text_color=MUTED_TEXT,
                         anchor="e" if col == len(names) - 1 else "w").grid(
                row=0, column=col, sticky="ew", padx=(18 if col == 0 else 8, 22 if col == len(names) - 1 else 8), pady=9)

    def _set_reward_filter(self, value):
        self.reward_filter = value
        self._fill_table()

    def _queue_filter_apply(self):
        if self._filter_job:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(180, self._run_queued_filter)

    def _run_queued_filter(self):
        self._filter_job = None
        if self.current_page == "available" and self.search_entry.winfo_exists():
            self.search_text = self.search_entry.get()
            self._fill_table()

    def _filtered_infos(self):
        cat = {"Orbs": "orbs", "Deco": "decoration", "Items": "game_item"}.get(self.reward_filter)
        infos = [i for i in self._all_infos if not cat or i["reward_category"] == cat]
        query = self.search_text.strip().lower()
        if query:
            infos = [i for i in infos if query in i.get("_search_text", "")]
        return sorted(infos, key=lambda i: i.get("expires_at") or "9999")

    def _fill_table(self):
        if not hasattr(self, "table_body") or not self.table_body.winfo_exists():
            return
        for w in self.table_body.winfo_children():
            w.destroy()
        self._row_widgets = {}
        infos = self._filtered_infos()
        if not infos:
            msg = "Loading active quests…" if self._loaded_at is None else "No game quests match this filter."
            ctk.CTkLabel(self.table_body, text=msg, font=self.font_body, text_color=MUTED_TEXT).pack(pady=40)
        for idx, info in enumerate(infos):
            self._table_row(info, idx)
        total = len(self._all_infos)
        self.status.configure(text=f"{len(infos)} shown · {total} game quests you can build · "
                                   f"{self._unsupported_count} video/other quests hidden (see Video quests)")

    def _table_row(self, info, idx):
        row = ctk.CTkFrame(self.table_body, fg_color=CARD_COLOR, corner_radius=0)
        row.pack(fill="x")
        if idx:
            ctk.CTkFrame(row, fg_color=BORDER, height=1, corner_radius=0).grid(row=0, column=0, columnspan=5, sticky="ew")
        self._columns(row)
        game = ctk.CTkFrame(row, fg_color="transparent")
        game.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=9)
        self.game_icon(game, info, 38, CARD_COLOR).pack(side="left")
        ctk.CTkLabel(game, text=info["app_name"], font=self.font_bold, text_color=TEXT, anchor="w").pack(
            side="left", padx=(12, 0), fill="x", expand=True)

        reward = ctk.CTkFrame(row, fg_color="transparent")
        reward.grid(row=1, column=1, sticky="ew", padx=8)
        self.reward_icon(reward, info, 40, CARD_COLOR).pack(side="left")
        texts = ctk.CTkFrame(reward, fg_color="transparent")
        texts.pack(side="left", padx=(10, 0), fill="x", expand=True)
        name = info.get("reward_name") or "Reward"
        if info.get("reward_category") == "decoration":
            name = name.replace(" Avatar Decoration", "")
        ctk.CTkLabel(texts, text=name, font=self.font_body, text_color=TEXT, anchor="w").pack(fill="x")
        kind = info.get("reward_category")
        if kind in REWARD_KIND_LABEL:
            ctk.CTkLabel(texts, text=REWARD_KIND_LABEL[kind].upper(), font=self.font_label,
                         text_color=REWARD_KIND_COLOR[kind], anchor="w").pack(fill="x")

        ctk.CTkLabel(row, text=fmt_duration(info.get("target_seconds", 0)) if info.get("target_seconds") else "–",
                     font=self.font_body, text_color=TEXT_DIM, anchor="w").grid(row=1, column=2, sticky="ew", padx=8)
        exp, soon = expires_text(info)
        ctk.CTkLabel(row, text=exp, font=self.font_bold if soon else self.font_body,
                     text_color=AMBER if soon else TEXT_DIM, anchor="w").grid(row=1, column=3, sticky="ew", padx=8)
        btn = ctk.CTkButton(row, text="", width=128, height=36, corner_radius=9, font=self.font_small_bold,
                            command=lambda i=info: self.on_quest_action(i))
        btn.grid(row=1, column=4, sticky="e", padx=(8, 18))
        self._row_widgets[info["app_id"]] = btn
        self._style_action(info, btn)

    def _style_action(self, info, btn):
        app_id = info["app_id"]
        run = self._quest_run_state(info)
        if app_id in self.sessions:
            pct = self._session_percent(self.sessions[app_id])
            btn.configure(text=f"Running {pct}%", state="disabled", fg_color="#2D2410", text_color_disabled=AMBER,
                          border_width=0)
        elif app_id in self.building:
            btn.configure(text="Building…", state="disabled", fg_color=NAV_ACTIVE, text_color_disabled=TEXT_DIM,
                          border_width=0)
        elif run.get("completed"):
            btn.configure(text="Completed", state="disabled", fg_color="#10261E", text_color_disabled=ACCENT_COLOR,
                          border_width=0)
        elif app_id in self.built_exes:
            label = f"Resume {run.get('progress', 0)}%" if run.get("progress") else "Start"
            btn.configure(text=label, state="normal", fg_color=ACCENT_COLOR, hover_color=ACCENT_HOVER,
                          text_color=ACCENT_TEXT, border_width=0)
        else:
            btn.configure(text="Build & start", state="normal", fg_color=NAV_ACTIVE, hover_color="#283043",
                          text_color=TEXT, border_width=1, border_color="#3A4254")

    def _refresh_actions(self):
        infos = {i["app_id"]: i for i in self._all_infos}
        for app_id, btn in list(self._row_widgets.items()):
            if btn.winfo_exists() and app_id in infos:
                self._style_action(infos[app_id], btn)

    # ----- sessions -----
    def _session_grid(self, parent, columns=2):
        grid = ctk.CTkFrame(parent, fg_color="transparent")
        grid.pack(fill="x")
        for c in range(columns):
            grid.grid_columnconfigure(c, weight=1, uniform="s")
        for idx, (app_id, sess) in enumerate(self.sessions.items()):
            card = self._card(grid)
            card.grid(row=idx // columns, column=idx % columns, sticky="ew",
                      padx=(0, 8) if idx % columns == 0 else (8, 0), pady=(0, 12))
            top = ctk.CTkFrame(card, fg_color="transparent")
            top.pack(fill="x", padx=18, pady=(16, 10))
            info = sess["info"]
            self.game_icon(top, info, 52, CARD_COLOR).pack(side="left")
            mid = ctk.CTkFrame(top, fg_color="transparent")
            mid.pack(side="left", padx=14, fill="x", expand=True)
            ctk.CTkLabel(mid, text=info["app_name"], font=ctk.CTkFont(family="Segoe UI Semibold", size=16),
                         text_color=TEXT, anchor="w").pack(fill="x")
            rw = ctk.CTkFrame(mid, fg_color="transparent")
            rw.pack(fill="x", pady=(4, 0))
            self.reward_icon(rw, info, 26, CARD_COLOR).pack(side="left")
            ctk.CTkLabel(rw, text=info.get("reward_name") or "Reward", font=self.font_small, text_color="#C9D1DE",
                         anchor="w").pack(side="left", padx=(8, 0))
            ctk.CTkButton(top, text="Stop", width=70, height=36, corner_radius=9, fg_color="transparent",
                          hover_color=NAV_HOVER, border_width=1, border_color="#3A4254", text_color=TEXT,
                          font=self.font_small_bold, command=lambda a=app_id: self.stop_session(a)).pack(side="right")
            bar = ctk.CTkProgressBar(card, height=8, corner_radius=4, progress_color=ACCENT_COLOR, fg_color="#262C3A")
            bar.pack(fill="x", padx=18)
            foot = ctk.CTkFrame(card, fg_color="transparent")
            foot.pack(fill="x", padx=18, pady=(8, 14))
            pct = ctk.CTkLabel(foot, text="", font=self.font_small_bold, text_color=ACCENT_COLOR)
            pct.pack(side="left")
            clock = ctk.CTkLabel(foot, text="", font=self.font_small, text_color=TEXT_DIM)
            clock.pack(side="right")
            self._session_widgets[app_id] = (bar, pct, clock)
        self._update_session_widgets()

    def _session_elapsed(self, sess):
        return sess["prev"] + max(0, int(time.time() - sess["started"]))

    def _session_percent(self, sess):
        return self._progress_percent(self._session_elapsed(sess), int(sess["info"].get("target_seconds") or 0))

    def _update_session_widgets(self):
        for app_id, (bar, pct, clock) in list(self._session_widgets.items()):
            sess = self.sessions.get(app_id)
            if not sess or not bar.winfo_exists():
                continue
            target = int(sess["info"].get("target_seconds") or 0)
            elapsed = min(self._session_elapsed(sess), target) if target else self._session_elapsed(sess)
            p = self._session_percent(sess)
            bar.set(p / 100)
            pct.configure(text=f"{p}%")
            clock.configure(text=f"{fmt_clock(elapsed)} / {fmt_clock(target)} · {fmt_clock(target - elapsed)} left"
                            if target else fmt_clock(elapsed))

    def _tick_sessions(self):
        now = time.time()
        finished = []
        for app_id, sess in self.sessions.items():
            elapsed = self._session_elapsed(sess)
            if now - sess["saved"] >= 10:
                sess["saved"] = now
                self._record_quest_progress(sess["info"], elapsed)
            if sess["proc"].poll() is not None:
                finished.append(app_id)
        for app_id in finished:
            self._finish_session(app_id)
        self._update_session_widgets()
        if self.sessions:
            self._refresh_actions()
        self.after(1000, self._tick_sessions)

    def on_quest_action(self, info):
        app_id = info["app_id"]
        if app_id in self.sessions or app_id in self.building or app_id == "No ID":
            return
        if not self._confirm_accept_quests(info):
            return
        if app_id in self.built_exes and os.path.exists(self.built_exes[app_id]):
            self._start_session(info)
            return
        self.built_exes.pop(app_id, None)
        self.building.add(app_id)
        self._refresh_actions()
        threading.Thread(target=self._build_and_start, args=(info,), daemon=True).start()

    def _build_and_start(self, info):
        app_id = info["app_id"]
        with self._build_lock:
            exe_path = find_existing_spoofer_exe(app_id)
            if not exe_path:
                self.set_status(f"Building {info['app_name']}… this takes about 30 seconds.")
                exe_path = create_spoofer_exe(
                    app_id=app_id, app_name=info["app_name"], quest_id=info["quest_id"],
                    target_seconds=info["target_seconds"], primary_color=info["primary_color"],
                    secondary_color=info["secondary_color"], quest_name=info["quest_name"],
                    hero_asset=info.get("hero_asset"), progress_callback=self.set_status,
                    game_tile=info.get("game_tile"), reward_name=info.get("reward_name"))

        def done():
            self.building.discard(app_id)
            if exe_path:
                self.built_exes[app_id] = exe_path
                self._record_quest_build(info, exe_path)
                self._start_session(info)
            else:
                self.status.configure(text=f"Build failed for {info['app_name']} – see build.log next to QuestPhantom.")
                self._refresh_actions()
        self.run_on_ui(done)

    def _start_session(self, info):
        app_id = info["app_id"]
        exe_path = self.built_exes[app_id]
        previous = self._resume_elapsed(info)
        try:
            proc = subprocess.Popen([exe_path, "--initial-elapsed", str(previous)], cwd=os.path.dirname(exe_path) or None)
        except Exception as e:
            messagebox.showerror("Error", f"Could not start:\n{e}")
            return
        self.sessions[app_id] = {"proc": proc, "info": info, "started": time.time(), "prev": previous,
                                 "exe": exe_path, "saved": time.time()}
        if self.current_page in ("available", "running"):
            self.show_page(self.current_page)
        else:
            self._refresh_nav()
        self.status.configure(text=f"Started {info['app_name']}. Keep the activity window open until it reaches 100%.")

    def _kill_tree(self, proc):
        if proc.poll() is not None:
            return
        try:
            subprocess.run(["taskkill", "/PID", str(proc.pid), "/T", "/F"], capture_output=True,
                           creationflags=subprocess.CREATE_NO_WINDOW)
        except Exception:
            proc.kill()

    def stop_session(self, app_id):
        sess = self.sessions.get(app_id)
        if sess:
            self._kill_tree(sess["proc"])

    def _finish_session(self, app_id):
        sess = self.sessions.pop(app_id)
        info = sess["info"]
        elapsed = self._session_elapsed(sess)
        target = int(info.get("target_seconds") or 0)
        completed = target <= 0 or elapsed >= max(1, target - 2)
        self._record_quest_progress(info, elapsed, completed=completed)
        if completed:
            msg = f"{info['app_name']} completed – claim your reward in Discord."
            if not self.keep_exe_var.get():
                self.after(30000, lambda: self._cleanup_build(app_id, sess["exe"]))
        else:
            msg = f"{info['app_name']} stopped at {self._progress_percent(elapsed, target)}%. Progress is saved."
        if self.current_page in ("available", "running", "completed", "stats"):
            self.show_page(self.current_page)
        else:
            self._refresh_nav()
        self.status.configure(text=msg)

    def _cleanup_build(self, app_id, exe_path):
        if app_id in self.sessions:
            return
        cleanup_spoofer_exe(exe_path, app_id)
        self.built_exes.pop(app_id, None)
        self._clear_quest_build(app_id)
        self._refresh_actions()

    def _page_running(self):
        self._page_header(self.page_host, "Running", "Activity windows QuestPhantom started")
        if not self.sessions:
            self._empty(self.page_host, "Nothing running. Pick a quest under Available and press Build & start.")
            return
        self._session_grid(self.page_host, columns=2)

    # ----- completed -----
    def _completed_runs(self):
        runs = [r for r in self.settings.get("quest_runs", {}).values() if r.get("completed")]
        return sorted(runs, key=lambda r: r.get("completed_at", ""), reverse=True)

    def _page_completed(self):
        self._page_header(self.page_host, "Completed", "Remember to claim each reward in Discord")
        runs = self._completed_runs()
        if not runs:
            self._empty(self.page_host, "No completed quests yet.")
            return
        table = self._card(self.page_host)
        table.pack(fill="both", expand=True)
        self._table_header(table, ["Game", "Reward", "Time", "Completed", ""])
        body = ctk.CTkScrollableFrame(table, fg_color=CARD_COLOR, corner_radius=0,
                                      scrollbar_button_color=BORDER_STRONG)
        body.pack(fill="both", expand=True, padx=2, pady=(0, 8))
        for idx, run in enumerate(runs):
            info = {"app_name": run.get("app_name") or "Unknown", "game_tile": run.get("game_tile"),
                    "quest_id": run.get("quest_id"), "reward_category": run.get("reward_category"),
                    "reward_name": run.get("reward_name"), "reward_image_url": run.get("reward_image_url")}
            row = ctk.CTkFrame(body, fg_color=CARD_COLOR, corner_radius=0)
            row.pack(fill="x")
            if idx:
                ctk.CTkFrame(row, fg_color=BORDER, height=1, corner_radius=0).grid(row=0, column=0, columnspan=5, sticky="ew")
            self._columns(row)
            game = ctk.CTkFrame(row, fg_color="transparent")
            game.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=9)
            self.game_icon(game, info, 38, CARD_COLOR).pack(side="left")
            ctk.CTkLabel(game, text=info["app_name"], font=self.font_bold, text_color=TEXT, anchor="w").pack(side="left", padx=(12, 0))
            reward = ctk.CTkFrame(row, fg_color="transparent")
            reward.grid(row=1, column=1, sticky="ew", padx=8)
            self.reward_icon(reward, info, 40, CARD_COLOR).pack(side="left")
            ctk.CTkLabel(reward, text=(info.get("reward_name") or "–").replace(" Avatar Decoration", ""),
                         font=self.font_body, text_color=TEXT,
                         anchor="w").pack(side="left", padx=(10, 0))
            ctk.CTkLabel(row, text=fmt_duration(run.get("target_seconds") or run.get("elapsed_seconds") or 0),
                         font=self.font_body, text_color=TEXT_DIM, anchor="w").grid(row=1, column=2, sticky="ew", padx=8)
            when = parse_iso(run.get("completed_at"))
            ctk.CTkLabel(row, text=when.astimezone().strftime("%b %d, %H:%M") if when else "–", font=self.font_body,
                         text_color=TEXT_DIM, anchor="w").grid(row=1, column=3, sticky="ew", padx=8)

    # ----- video quests -----
    def _page_video(self):
        page = self.page_host
        self._page_header(page, "Video quests", "These can't be done with a game EXE")
        self._notice(page, "Accept the video quests in Discord first (Discord → Quests → Accept). The script only "
                           "completes quests you have accepted.")
        guide = self._card(page)
        guide.pack(fill="x", pady=(0, 16))
        inner = ctk.CTkFrame(guide, fg_color="transparent")
        inner.pack(fill="x", padx=20, pady=18)
        left = ctk.CTkFrame(inner, fg_color="transparent")
        left.pack(side="left", fill="x", expand=True)
        ctk.CTkLabel(left, text="Use the QuestPhantom script in the Discord desktop app", font=self.font_h2,
                     text_color=TEXT, anchor="w").pack(fill="x")
        steps = [
            "Accept the video quests in Discord (Quests in the left sidebar).",
            "Open the Discord desktop app and press Ctrl+Shift+I, then open the Console tab.",
            "Click Copy script, paste it into the console and press Enter.",
            "Keep Discord open until the console logs \"Quest completed!\", then press Mark done below.",
        ]
        for n, step in enumerate(steps, 1):
            line = ctk.CTkFrame(left, fg_color="transparent")
            line.pack(fill="x", pady=(8 if n == 1 else 4, 0))
            ctk.CTkLabel(line, text=str(n), width=24, height=24, corner_radius=12, fg_color=NAV_ACTIVE,
                         text_color=ACCENT_COLOR, font=self.font_small_bold).pack(side="left")
            ctk.CTkLabel(line, text=step, font=self.font_body, text_color="#C9D1DE", anchor="w").pack(side="left", padx=(10, 0))
        ctk.CTkLabel(left, text="Only paste the official QuestPhantom script: code pasted into Discord's console has full "
                                "access to your account. If Ctrl+Shift+I does nothing, follow the QuestPhantom guide.",
                     font=self.font_small, text_color=MUTED_TEXT, anchor="w", justify="left", wraplength=640).pack(fill="x", pady=(12, 0))
        right = ctk.CTkFrame(inner, fg_color="transparent")
        right.pack(side="right", anchor="n", padx=(20, 0))
        ctk.CTkButton(right, text="Copy script", width=170, height=44, corner_radius=10, fg_color=ACCENT_COLOR,
                      hover_color=ACCENT_HOVER, text_color=ACCENT_TEXT, font=self.font_bold,
                      command=self.copy_script).pack()
        ctk.CTkButton(right, text="Open guide", width=170, height=40, corner_radius=10, fg_color="transparent",
                      hover_color=NAV_HOVER, border_width=1, border_color="#3A4254", text_color=TEXT,
                      font=self.font_small_bold, command=lambda: webbrowser.open(QUESTPHANTOM_README_URL)).pack(pady=(10, 0))

        table = self._card(page)
        table.pack(fill="both", expand=True)
        self._table_header(table, ["Quest", "Reward", "Time", "Expires", ""])
        body = ctk.CTkScrollableFrame(table, fg_color=CARD_COLOR, corner_radius=0, scrollbar_button_color=BORDER_STRONG)
        body.pack(fill="both", expand=True, padx=2, pady=(0, 8))
        if not self._video_infos:
            ctk.CTkLabel(body, text="No active video quests right now.", font=self.font_body,
                         text_color=MUTED_TEXT).pack(pady=30)
        for idx, info in enumerate(sorted(self._video_infos, key=lambda i: i.get("expires_at") or "9999")):
            row = ctk.CTkFrame(body, fg_color=CARD_COLOR, corner_radius=0)
            row.pack(fill="x")
            if idx:
                ctk.CTkFrame(row, fg_color=BORDER, height=1, corner_radius=0).grid(row=0, column=0, columnspan=5, sticky="ew")
            self._columns(row)
            game = ctk.CTkFrame(row, fg_color="transparent")
            game.grid(row=1, column=0, sticky="ew", padx=(16, 8), pady=9)
            self.game_icon(game, info, 38, CARD_COLOR).pack(side="left")
            ctk.CTkLabel(game, text=info.get("quest_name") or info["app_name"], font=self.font_bold, text_color=TEXT,
                         anchor="w").pack(side="left", padx=(12, 0))
            reward = ctk.CTkFrame(row, fg_color="transparent")
            reward.grid(row=1, column=1, sticky="ew", padx=8)
            self.reward_icon(reward, info, 40, CARD_COLOR).pack(side="left")
            ctk.CTkLabel(reward, text=(info.get("reward_name") or "–").replace(" Avatar Decoration", ""),
                         font=self.font_body, text_color=TEXT, anchor="w").pack(side="left", padx=(10, 0))
            ctk.CTkLabel(row, text=fmt_duration(info.get("target_seconds", 0)) if info.get("target_seconds") else "–",
                         font=self.font_body, text_color=TEXT_DIM, anchor="w").grid(row=1, column=2, sticky="ew", padx=8)
            exp, soon = expires_text(info)
            ctk.CTkLabel(row, text=exp, font=self.font_bold if soon else self.font_body,
                         text_color=AMBER if soon else TEXT_DIM, anchor="w").grid(row=1, column=3, sticky="ew", padx=8)
            # The script runs inside Discord, so QuestPhantom can't see when it finishes: let the user log it.
            if self._quest_run_state(info).get("completed"):
                ctk.CTkButton(row, text="Done", width=110, height=34, corner_radius=9, state="disabled",
                              fg_color="#10261E", text_color_disabled=ACCENT_COLOR, font=self.font_small_bold).grid(
                    row=1, column=4, sticky="e", padx=(8, 18))
            else:
                ctk.CTkButton(row, text="Mark done", width=110, height=34, corner_radius=9, fg_color=NAV_ACTIVE,
                              hover_color="#283043", border_width=1, border_color="#3A4254", text_color=TEXT,
                              font=self.font_small_bold, command=lambda i=info: self._mark_video_done(i)).grid(
                    row=1, column=4, sticky="e", padx=(8, 18))

    def _mark_video_done(self, info):
        self._record_quest_progress(info, int(info.get("target_seconds") or 0), completed=True)
        self.show_page("video")
        self.status.configure(text=f"Marked \"{info.get('quest_name') or info['app_name']}\" as done. It now counts in Stats.")

    def copy_script(self):
        self.status.configure(text="Downloading the latest QuestPhantom script…")

        def work():
            try:
                r = requests.get(QUESTPHANTOM_SCRIPT_URL, timeout=15)
                r.raise_for_status()
                script = r.text
            except Exception as e:
                self.set_status(f"Could not download the script ({e}). Open the guide and copy main.js manually.")
                return

            def apply():
                self.clipboard_clear()
                self.clipboard_append(script)
                self.update()
                self.status.configure(text=f"Script copied ({len(script.splitlines())} lines). "
                                           "Paste it into the Console in the Discord desktop app.")
            self.run_on_ui(apply)
        threading.Thread(target=work, daemon=True).start()

    # ----- stats -----
    def _page_stats(self):
        page = self.page_host
        head = self._page_header(page, "Your stats")
        seg = ctk.CTkSegmentedButton(head, values=["All time", "This month"], command=self._set_stats_range,
                                     height=36, font=self.font_small_bold, fg_color=CARD_COLOR,
                                     selected_color=NAV_ACTIVE, selected_hover_color=NAV_ACTIVE,
                                     unselected_color=CARD_COLOR, unselected_hover_color=NAV_HOVER,
                                     text_color=TEXT, corner_radius=10)
        seg.set(self.stats_range)
        seg.pack(side="right")

        runs = self._completed_runs()
        now = datetime.now(timezone.utc)
        if self.stats_range == "This month":
            runs = [r for r in runs if (d := parse_iso(r.get("completed_at"))) and d.year == now.year and d.month == now.month]
        week_ago = now - timedelta(days=7)
        orbs = sum(int(r.get("orb_quantity") or 0) for r in runs)
        orbs_week = sum(int(r.get("orb_quantity") or 0) for r in runs
                        if (d := parse_iso(r.get("completed_at"))) and d >= week_ago)
        decos = [r for r in runs if r.get("reward_category") == "decoration"]
        items = [r for r in runs if r.get("reward_category") == "game_item"]
        seconds = sum(int(r.get("target_seconds") or r.get("elapsed_seconds") or 0) for r in runs)

        tiles = ctk.CTkFrame(page, fg_color="transparent")
        tiles.pack(fill="x", pady=(0, 14))
        for c in range(4):
            tiles.grid_columnconfigure(c, weight=1, uniform="t")
        self._stat_tile(tiles, 0, orb_image((26, 26), CARD_COLOR), "Orbs earned", f"{orbs:,}",
                        f"+{orbs_week:,} this week" if orbs_week else "Nothing this week", ACCENT_COLOR if orbs_week else MUTED_TEXT)
        deco_tile = self._stat_tile(tiles, 1, symbol_image("decoration", (26, 26), CARD_COLOR), "Decorations", str(len(decos)), "")
        thumbs = ctk.CTkFrame(deco_tile, fg_color="transparent")
        thumbs.pack(anchor="w", padx=18, pady=(0, 16))
        for r in decos[:6]:
            self.reward_icon(thumbs, {"reward_category": "decoration", "reward_image_url": r.get("reward_image_url")},
                             26, CARD_COLOR).pack(side="left", padx=(0, 4))
        if not decos:
            ctk.CTkLabel(thumbs, text="None yet", font=self.font_small, text_color=MUTED_TEXT).pack(anchor="w")
        self._stat_tile(tiles, 2, symbol_image("game_item", (26, 26), CARD_COLOR), "In-game drops", str(len(items)),
                        items[0].get("app_name", "") if items else "None yet", TEXT_DIM)
        self._stat_tile(tiles, 3, line_icon("check", ACCENT_COLOR, 24), "Quests completed", str(len(runs)),
                        f"{fmt_duration(seconds)} of play time spoofed" if seconds else "Start one under Available", TEXT_DIM)

        lower = ctk.CTkFrame(page, fg_color="transparent")
        lower.pack(fill="both", expand=True)
        lower.grid_columnconfigure(0, weight=27, uniform="l")
        lower.grid_columnconfigure(1, weight=20, uniform="l")
        lower.grid_rowconfigure(0, weight=1)
        self._weekly_chart(lower, runs)
        right = ctk.CTkFrame(lower, fg_color="transparent")
        right.grid(row=0, column=1, sticky="nsew", padx=(14, 0))
        self._most_played(right, runs)
        self._recent_rewards(right, runs)

    def _set_stats_range(self, value):
        self.stats_range = value
        self.show_page("stats")

    def _stat_tile(self, parent, col, image, label, value, sub, sub_color=TEXT_DIM):
        tile = self._card(parent)
        tile.grid(row=0, column=col, sticky="nsew", padx=(0 if col == 0 else 7, 0 if col == 3 else 7))
        top = ctk.CTkFrame(tile, fg_color="transparent")
        top.pack(fill="x", padx=18, pady=(16, 4))
        ctk.CTkLabel(top, text="", image=image, width=26, height=26).pack(side="left")
        ctk.CTkLabel(top, text=label, font=self.font_small, text_color=TEXT_DIM).pack(side="left", padx=(10, 0))
        ctk.CTkLabel(tile, text=value, font=self.font_big, text_color=TEXT, anchor="w").pack(fill="x", padx=18)
        if sub:
            ctk.CTkLabel(tile, text=sub, font=self.font_small, text_color=sub_color, anchor="w").pack(fill="x", padx=18, pady=(0, 16))
        return tile

    def _weekly_chart(self, parent, runs):
        card = self._card(parent)
        card.grid(row=0, column=0, sticky="nsew")
        head = ctk.CTkFrame(card, fg_color="transparent")
        head.pack(fill="x", padx=20, pady=(18, 0))
        ctk.CTkLabel(head, text="Quests per week", font=self.font_h2, text_color=TEXT).pack(side="left")
        ctk.CTkLabel(head, text="Last 8 weeks", font=self.font_small, text_color=MUTED_TEXT).pack(side="right")
        today = datetime.now().astimezone().date()
        monday = today - timedelta(days=today.weekday())
        weeks = [monday - timedelta(weeks=7 - i) for i in range(8)]
        counts = [0] * 8
        for r in runs:
            d = parse_iso(r.get("completed_at"))
            if not d:
                continue
            day = d.astimezone().date()
            for i, start in enumerate(weeks):
                if start <= day < start + timedelta(days=7):
                    counts[i] += 1
        peak = max(counts) or 1
        chart = ctk.CTkFrame(card, fg_color="transparent")
        chart.pack(fill="both", expand=True, padx=20, pady=(12, 18))
        for i, (start, n) in enumerate(zip(weeks, counts)):
            chart.grid_columnconfigure(i, weight=1, uniform="w")
            chart.grid_rowconfigure(0, weight=1)
            col = ctk.CTkFrame(chart, fg_color="transparent")
            col.grid(row=0, column=i, sticky="nsew", padx=6)
            spacer = ctk.CTkFrame(col, fg_color="transparent")
            spacer.pack(fill="both", expand=True)
            ctk.CTkLabel(col, text=str(n), font=self.font_small_bold, text_color="#C9D1DE").pack()
            ctk.CTkFrame(col, fg_color=ACCENT_COLOR if i == 7 else "#3B4A6B", corner_radius=5,
                         height=max(4, int(190 * n / peak))).pack(fill="x", pady=(4, 0))
            ctk.CTkLabel(col, text=start.strftime("%b %d"), font=self.font_small, text_color=MUTED_TEXT).pack(pady=(6, 0))

    def _most_played(self, parent, runs):
        card = self._card(parent)
        card.pack(fill="x")
        inner = ctk.CTkFrame(card, fg_color="transparent")
        inner.pack(fill="x", padx=18, pady=16)
        counts = Counter(r.get("app_name") for r in runs if r.get("app_name"))
        if not counts:
            ctk.CTkLabel(inner, text="MOST PLAYED GAME", font=self.font_label, text_color=MUTED_TEXT, anchor="w").pack(fill="x")
            ctk.CTkLabel(inner, text="No quests completed yet", font=self.font_body, text_color=TEXT_DIM, anchor="w").pack(fill="x")
            return
        name, n = counts.most_common(1)[0]
        game_runs = [r for r in runs if r.get("app_name") == name]
        tile_run = next((r for r in game_runs if r.get("game_tile")), game_runs[0])
        self.game_icon(inner, {"app_name": name, "game_tile": tile_run.get("game_tile"),
                               "quest_id": tile_run.get("quest_id")}, 60, CARD_COLOR).pack(side="left")
        texts = ctk.CTkFrame(inner, fg_color="transparent")
        texts.pack(side="left", padx=16, fill="x", expand=True)
        ctk.CTkLabel(texts, text="MOST PLAYED GAME", font=self.font_label, text_color=MUTED_TEXT, anchor="w").pack(fill="x")
        ctk.CTkLabel(texts, text=name, font=ctk.CTkFont(family="Segoe UI Semibold", size=19), text_color=TEXT, anchor="w").pack(fill="x")
        secs = sum(int(r.get("target_seconds") or r.get("elapsed_seconds") or 0) for r in game_runs)
        orbs = sum(int(r.get("orb_quantity") or 0) for r in game_runs)
        parts = [f"{n} quest" + ("s" if n != 1 else ""), fmt_duration(secs)] + ([f"{orbs:,} Orbs"] if orbs else [])
        ctk.CTkLabel(texts, text=" · ".join(parts), font=self.font_small, text_color=TEXT_DIM, anchor="w").pack(fill="x")

    def _recent_rewards(self, parent, runs):
        card = self._card(parent)
        card.pack(fill="both", expand=True, pady=(14, 0))
        ctk.CTkLabel(card, text="Recent rewards", font=self.font_h2, text_color=TEXT, anchor="w").pack(fill="x", padx=18, pady=(16, 6))
        if not runs:
            ctk.CTkLabel(card, text="Completed quests show up here.", font=self.font_small, text_color=MUTED_TEXT,
                         anchor="w").pack(fill="x", padx=18)
        for r in runs[:5]:
            line = ctk.CTkFrame(card, fg_color="transparent")
            line.pack(fill="x", padx=18, pady=5)
            self.reward_icon(line, {"reward_category": r.get("reward_category"), "reward_image_url": r.get("reward_image_url")},
                             38, CARD_COLOR).pack(side="left")
            texts = ctk.CTkFrame(line, fg_color="transparent")
            texts.pack(side="left", padx=12, fill="x", expand=True)
            ctk.CTkLabel(texts, text=(r.get("reward_name") or "Reward").replace(" Avatar Decoration", ""),
                         font=self.font_bold, text_color=TEXT, anchor="w").pack(fill="x")
            ctk.CTkLabel(texts, text=r.get("app_name") or "", font=self.font_small, text_color=MUTED_TEXT, anchor="w").pack(fill="x")
            d = parse_iso(r.get("completed_at"))
            ctk.CTkLabel(line, text=d.astimezone().strftime("%b %d") if d else "", font=self.font_small,
                         text_color=MUTED_TEXT).pack(side="right")

    # ----- help & settings -----
    def _section(self, parent, title, body):
        box = self._card(parent)
        box.pack(fill="x", pady=6)
        ctk.CTkLabel(box, text=title, font=self.font_bold, text_color=TEXT, anchor="w").pack(fill="x", padx=18, pady=(14, 2))
        ctk.CTkLabel(box, text=body, font=self.font_body, text_color=TEXT_DIM, anchor="w", justify="left",
                     wraplength=820).pack(fill="x", padx=18, pady=(0, 14))
        return box

    def _page_help(self):
        page = ctk.CTkScrollableFrame(self.page_host, fg_color=BG_COLOR, scrollbar_button_color=BORDER_STRONG)
        page.pack(fill="both", expand=True)
        self._page_header(page, "How it works")
        self._section(page, "1. Accept the quest in Discord",
                      "Open Discord, go to Quests in the left sidebar and click Accept on the quest you want.")
        self._section(page, "2. Build & start",
                      "Under Available, press Build & start. QuestPhantom builds a small Windows app named like the game's "
                      "executable (as Discord knows it) and starts it. Discord sees the game running and counts play time.")
        self._section(page, "3. Keep it open",
                      "Keep the activity window open until it reaches 100%. Progress is tracked under Running and saved, so a "
                      "stopped quest resumes where it left off. Then claim the reward in Discord.")
        self._section(page, "Which quests are listed",
                      "Available only lists quests that need play time on desktop (PLAY_ON_DESKTOP / STREAM_ON_DESKTOP) for "
                      "games Discord can detect. Video quests can't be done with an EXE: see Video quests for the console script.")
        self._section(page, "Generated files",
                      f"Builds are stored in {questphantom_root_dir()}\\<app_id>\\ and removed 30 seconds after a completed "
                      "session unless Keep EXE is on (Settings).")
        self._section(page, "Risk",
                      "Automating quests breaks Discord's Terms of Service. Discord has suspended quest access for accounts it "
                      "caught. Use at your own risk.")

    def _page_settings(self):
        page = self.page_host
        self._page_header(page, "Settings")
        box = self._card(page)
        box.pack(fill="x", pady=6)
        ctk.CTkSwitch(box, text="Keep EXE after a completed session", variable=self.keep_exe_var,
                      command=self._save_runtime_settings, progress_color=ACCENT_COLOR, font=self.font_bold,
                      text_color=TEXT).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(box, text="Off: the generated EXE is deleted 30 seconds after the quest completes. On: it stays and "
                               "the next start skips the build.", font=self.font_body, text_color=TEXT_DIM, anchor="w",
                     justify="left", wraplength=820).pack(fill="x", padx=18, pady=(0, 16))
        folders = self._section(page, "Folders", f"Builds and settings: {questphantom_root_dir()}")
        row = ctk.CTkFrame(folders, fg_color="transparent")
        row.pack(fill="x", padx=18, pady=(0, 16))
        for text, cmd in (("Open AppData folder", self.open_appdata), ("Open build folder", self.open_dist)):
            ctk.CTkButton(row, text=text, height=38, corner_radius=9, fg_color=NAV_ACTIVE, hover_color="#283043",
                          text_color=TEXT, font=self.font_small_bold, command=cmd).pack(side="left", padx=(0, 10))
        self._section(page, "Saved data", "Window size, Keep EXE, builds and your completed quests (used for Stats) are "
                                          "stored in settings.json in the folder above.")

    # ---------- dialogs ----------
    def _dialog(self, title, heading, body, ok_text, cancel_text="Cancel"):
        result = {"ok": False}
        win = ctk.CTkToplevel(self)
        win.title(title)
        self._center_modal(win, 520, 300)
        win.resizable(False, False)
        win.configure(fg_color=BG_COLOR)
        win.transient(self)
        win.grab_set()
        panel = self._card(win)
        panel.pack(fill="both", expand=True, padx=16, pady=16)
        ctk.CTkLabel(panel, text=heading, font=self.font_h2, text_color=TEXT, anchor="w").pack(fill="x", padx=22, pady=(20, 8))
        ctk.CTkLabel(panel, text=body, font=self.font_body, text_color=TEXT_DIM, anchor="w", justify="left",
                     wraplength=440).pack(fill="x", padx=22)
        buttons = ctk.CTkFrame(panel, fg_color="transparent")
        buttons.pack(side="bottom", fill="x", padx=22, pady=20)

        def close(ok):
            result["ok"] = ok
            win.destroy()
        ctk.CTkButton(buttons, text=ok_text, height=40, corner_radius=10, fg_color=ACCENT_COLOR, hover_color=ACCENT_HOVER,
                      text_color=ACCENT_TEXT, font=self.font_bold, command=lambda: close(True)).pack(side="right")
        ctk.CTkButton(buttons, text=cancel_text, width=100, height=40, corner_radius=10, fg_color="transparent",
                      hover_color=NAV_HOVER, border_width=1, border_color="#3A4254", text_color=TEXT,
                      font=self.font_small_bold, command=lambda: close(False)).pack(side="right", padx=(0, 10))
        win.protocol("WM_DELETE_WINDOW", lambda: close(False))
        self.wait_window(win)
        return result["ok"]

    def _confirm_accept_quests(self, info):
        return self._dialog("Accept quest first", f"Accepted {info['app_name']} in Discord?",
                            "Open Discord → Quests and click Accept on this quest first. Otherwise the play time "
                            "QuestPhantom generates isn't counted.", "Yes, start")

    def _center_modal(self, win, width, height):
        self.update_idletasks()
        x = self.winfo_x() + max(0, (self.winfo_width() - width) // 2)
        y = self.winfo_y() + max(0, (self.winfo_height() - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

    # ---------- persistence ----------
    def _apply_window_icon(self):
        try:
            if os.path.exists(ICON_PATH):
                self.iconbitmap(ICON_PATH)
        except Exception:
            pass
        try:
            if os.path.exists(LOGO_PATH):
                img = Image.open(LOGO_PATH).resize((256, 256), Image.LANCZOS)
                self._window_icon = ImageTk.PhotoImage(img)
                self.iconphoto(True, self._window_icon)
        except Exception:
            pass

    def _save_runtime_settings(self):
        self.settings["window_geometry"] = self.geometry()
        self.settings["keep_exe_after_session"] = bool(self.keep_exe_var.get())
        save_settings(self.settings)

    def _quest_run_key(self, info):
        return str(info.get("quest_id") or info.get("app_id"))

    def _quest_run_state(self, info):
        return self.settings.get("quest_runs", {}).get(self._quest_run_key(info), {})

    def _quest_build_state(self, info):
        return self.settings.get("quest_builds", {}).get(str(info.get("app_id")), {})

    def _record_quest_build(self, info, exe_path):
        self.settings.setdefault("quest_builds", {})[str(info.get("app_id"))] = {
            "app_id": info.get("app_id"),
            "app_name": info.get("app_name"),
            "quest_id": info.get("quest_id"),
            "exe_path": exe_path,
            "built_at": datetime.now(timezone.utc).isoformat(),
        }
        save_settings(self.settings)

    def _clear_quest_build(self, app_id):
        self.settings.setdefault("quest_builds", {}).pop(str(app_id), None)
        save_settings(self.settings)

    def _record_quest_progress(self, info, elapsed_seconds, completed=False):
        target = int(info.get("target_seconds", 0) or 0)
        existing_elapsed = int(self._quest_run_state(info).get("elapsed_seconds", 0) or 0)
        elapsed_seconds = max(int(elapsed_seconds), existing_elapsed)
        progress = 100 if completed else self._progress_percent(elapsed_seconds, target)
        runs = self.settings.setdefault("quest_runs", {})
        existing = runs.get(self._quest_run_key(info), {})
        existing.update({
            "app_id": info.get("app_id"),
            "app_name": info.get("app_name"),
            "quest_id": info.get("quest_id"),
            "quest_name": info.get("quest_name"),
            "reward_name": info.get("reward_name"),
            "reward_category": info.get("reward_category"),
            "orb_quantity": info.get("orb_quantity", 0),
            "reward_image_url": reward_image_url(info),
            "game_tile": info.get("game_tile"),
            "target_seconds": target,
            "completed": bool(completed) or bool(existing.get("completed")),
            "progress": progress,
            "elapsed_seconds": int(elapsed_seconds),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        if completed and not existing.get("completed_at"):
            existing["completed_at"] = datetime.now(timezone.utc).isoformat()
        runs[self._quest_run_key(info)] = existing
        save_settings(self.settings)

    def _resume_elapsed(self, info):
        run_state = self._quest_run_state(info)
        if run_state.get("completed"):
            return 0
        return max(0, int(run_state.get("elapsed_seconds", 0) or 0))

    def _progress_percent(self, elapsed, target):
        if target <= 0:
            return 100
        return max(0, min(100, int((elapsed / target) * 100)))

    def _on_close(self):
        if self.sessions:
            n = len(self.sessions)
            if not self._dialog("Quit QuestPhantom", f"Stop {n} running session{'s' if n > 1 else ''}?",
                                "Quitting closes the activity windows QuestPhantom started. Progress so far is saved and "
                                "resumes next time.", "Stop & quit"):
                return
            for app_id, sess in list(self.sessions.items()):
                self._record_quest_progress(sess["info"], self._session_elapsed(sess))
                self._kill_tree(sess["proc"])
        self._save_runtime_settings()
        self._image_pool.shutdown(wait=False, cancel_futures=True)
        self.destroy()

    # ---------- loading ----------
    def load_quests(self):
        self.status.configure(text="Loading active quests…")
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        quests = get_active_quests()
        _load_detectable()
        self.run_on_ui(lambda: self._fill(quests))

    def _fill(self, quests):
        seen, video_seen = set(), set()
        unique, videos = [], []
        unsupported_count = 0
        for q in quests:
            info = extract_quest_info(q)
            if is_internal_test_quest(info):
                continue
            key = (info["app_id"], info["reward_name"], info["target_seconds"]) if info["app_id"] != "No ID" else info["quest_id"]
            if info.get("quest_support") != "supported":
                unsupported_count += 1
                if info.get("quest_support") == "video" and key not in video_seen:
                    video_seen.add(key)
                    videos.append(info)
                continue
            info["_search_text"] = " ".join([
                info.get("app_name", ""),
                info.get("quest_name", ""),
                info.get("reward_name", ""),
            ]).lower()
            # Language/region variants of one quest share app, reward and target but not the hero image path.
            if key not in seen:
                seen.add(key)
                unique.append(info)
        self._all_infos = unique
        self._video_infos = videos
        self._total_raw = len(quests)
        self._unsupported_count = unsupported_count
        self._loaded_at = time.time()
        self._detect_existing_builds()
        self._update_sources_label()
        if not quests:
            self.status.configure(text="Could not load quests. Check your connection and press refresh.")
        self.show_page(self.current_page)

    def _detect_existing_builds(self):
        for info in self._all_infos:
            build_state = self._quest_build_state(info)
            exe_path = build_state.get("exe_path") if os.path.exists(build_state.get("exe_path", "")) else None
            if not exe_path:
                exe_path = find_existing_spoofer_exe(info["app_id"])
            if exe_path:
                self.built_exes[info["app_id"]] = exe_path
                self._record_quest_build(info, exe_path)

    def open_dist(self):
        if os.path.exists("dist"):
            webbrowser.open(os.path.abspath("dist"))
        else:
            messagebox.showinfo("Info", "The build folder does not exist yet.")

    def open_appdata(self):
        path = questphantom_root_dir()
        os.makedirs(path, exist_ok=True)
        webbrowser.open(path)

if __name__ == "__main__":
    app = QuestSpooferApp()
    app.mainloop()
