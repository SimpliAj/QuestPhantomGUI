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
import customtkinter as ctk
from tkinter import ttk, messagebox
import webbrowser
from PIL import Image, ImageOps, ImageTk
from io import BytesIO

APP_NAME = "QuestPhantom"
def resource_path(relative_path):
    base_path = getattr(sys, "_MEIPASS", os.path.abspath("."))
    return os.path.join(base_path, relative_path)

LOGO_PATH = resource_path("logo.png")
ICON_PATH = resource_path("logo.ico")
BG_COLOR = "#101217"
PANEL_COLOR = "#171a22"
CARD_COLOR = "#20242f"
CARD_SELECTED_COLOR = "#2e3651"
ACCENT_COLOR = "#6ee7b7"
MUTED_TEXT = "#9aa3b2"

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
    hero_asset = assets.get("hero") if isinstance(assets, dict) else None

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

    n = reward_name.lower()
    if reward_type == 1:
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


def load_cdn_image(quest_id, hero_asset, size=(244, 137)):
    if "/" in hero_asset:
        url = f"https://cdn.discordapp.com/{hero_asset}"
    else:
        url = f"https://cdn.discordapp.com/quests/{quest_id}/{hero_asset}"
    try:
        response = requests.get(url, timeout=10)
        response.raise_for_status()
        img = fit_hero_image(Image.open(BytesIO(response.content)), size)
        return ctk.CTkImage(light_image=img, dark_image=img, size=size)
    except Exception:
        return None

def fit_hero_image(image, size, zoom=1.62):
    crop_size = (
        max(1, int(size[0] / zoom)),
        max(1, int(size[1] / zoom)),
    )
    cropped = ImageOps.fit(image, crop_size, Image.LANCZOS, centering=(0.5, 0.5))
    fitted = cropped.resize(size, Image.LANCZOS)
    if fitted.mode in ("RGBA", "LA"):
        background = Image.new("RGBA", fitted.size, CARD_COLOR)
        background.alpha_composite(fitted.convert("RGBA"))
        return background.convert("RGB")
    return fitted.convert("RGB")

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
    try:
        for name in os.listdir(app_dir):
            exe_path = os.path.join(app_dir, name)
            if name.lower().endswith(".exe") and os.path.isfile(exe_path):
                return exe_path
    except Exception:
        pass
    return None

def cleanup_spoofer_exe(exe_path):
    try:
        if exe_path and os.path.exists(exe_path):
            os.remove(exe_path)
        folder = os.path.dirname(exe_path)
        manifest = os.path.join(folder, "build.json")
        if os.path.exists(manifest):
            os.remove(manifest)
        if os.path.isdir(folder) and not os.listdir(folder):
            os.rmdir(folder)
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
                       secondary_color, quest_name, hero_asset=None, progress_callback=None):
    safe_name = "".join(c if c.isalnum() else "_" for c in app_name)[:50]
    py_file = f"Quest_{safe_name}.py"

    if progress_callback:
        progress_callback(f"Looking up exe name for {app_name}...")
    detectable = get_detectable_exe(app_id, app_name)
    if detectable:
        exe_name = os.path.basename(detectable).replace(".exe", "").replace(".app", "")
        if progress_callback:
            progress_callback(f"Found: {detectable}")
    else:
        exe_name = f"Quest_{safe_name}"
        if progress_callback:
            progress_callback(f"Not in detectable list, using fallback name")

    game_dir = questphantom_app_dir(app_id)
    os.makedirs(game_dir, exist_ok=True)
    if progress_callback:
        progress_callback(f"Creating spoofing exe in: {game_dir}")

    exe_path = os.path.join(game_dir, f"{exe_name}.exe")
    dist_exe = os.path.join("dist", f"{exe_name}.exe")

    code = f'''# -*- coding: utf-8 -*-
import sys
import time
import customtkinter as ctk
from pypresence import Presence
import threading
import requests
from PIL import Image, ImageOps
from io import BytesIO

APPLICATION_ID = "{app_id}"
GAME_NAME = "{app_name}"
QUEST_NAME = "{quest_name}"
QUEST_ID = "{quest_id}"
TARGET_SECONDS = {target_seconds}
PRIMARY_COLOR = "{primary_color}"
HERO_ASSET = "{hero_asset or ''}"

def _initial_elapsed():
    try:
        if "--initial-elapsed" in sys.argv:
            idx = sys.argv.index("--initial-elapsed")
            return max(0, int(float(sys.argv[idx + 1])))
    except Exception:
        pass
    return 0

def _fit_hero_image(image, size, zoom=1.45):
    crop_size = (
        max(1, int(size[0] / zoom)),
        max(1, int(size[1] / zoom)),
    )
    cropped = ImageOps.fit(image, crop_size, Image.LANCZOS, centering=(0.5, 0.5))
    fitted = cropped.resize(size, Image.LANCZOS)
    if fitted.mode in ("RGBA", "LA"):
        background = Image.new("RGBA", fitted.size, "#20242f")
        background.alpha_composite(fitted.convert("RGBA"))
        return background.convert("RGB")
    return fitted.convert("RGB")

def _load_hero():
    if not HERO_ASSET:
        return None
    if "/" in HERO_ASSET:
        url = f"https://cdn.discordapp.com/{{HERO_ASSET}}"
    else:
        url = f"https://cdn.discordapp.com/quests/{{QUEST_ID}}/{{HERO_ASSET}}"
    try:
        r = requests.get(url, timeout=10)
        r.raise_for_status()
        img = _fit_hero_image(Image.open(BytesIO(r.content)), (380, 214))
        return ctk.CTkImage(light_image=img, dark_image=img, size=(380, 214))
    except Exception:
        return None

class ActivityWindow(ctk.CTk):
    def __init__(self):
        super().__init__()
        self.title(f"{{GAME_NAME}} - Game Activity")
        self.geometry("420x580")
        ctk.set_appearance_mode("dark")
        self.resizable(False, False)

        self.hero_label = ctk.CTkLabel(self, text="", width=380, height=214,
                                        fg_color="#20242f", corner_radius=0)
        self.hero_label.pack(pady=(14, 6))

        ctk.CTkLabel(self, text=GAME_NAME,
                     font=ctk.CTkFont(size=22, weight="bold")).pack(pady=2)
        ctk.CTkLabel(self, text=QUEST_NAME,
                     text_color="gray", font=ctk.CTkFont(size=13)).pack()
        ctk.CTkLabel(self, text="Activity is running",
                     text_color="lightgreen").pack(pady=2)

        self.timer_label = ctk.CTkLabel(
            self, text="Discord: Connected | 00:00 / --:--",
            font=ctk.CTkFont(size=14))
        self.timer_label.pack(pady=10)

        self.complete_label = ctk.CTkLabel(self, text="",
                                            text_color="#89b4fa",
                                            font=ctk.CTkFont(size=13))
        self.complete_label.pack()

        self.stop_btn = ctk.CTkButton(self, text="Stop Activity",
                                       fg_color="red", command=self.destroy)
        self.stop_btn.pack(pady=16)

        self.initial_elapsed = _initial_elapsed()
        self.start_time = time.time()
        threading.Thread(target=self._load_hero_async, daemon=True).start()
        threading.Thread(target=self._update_timer, daemon=True).start()

        try:
            self.rpc = Presence(APPLICATION_ID)
            self.rpc.connect()
            threading.Thread(target=self._rpc_loop, daemon=True).start()
        except Exception:
            pass

    def _load_hero_async(self):
        img = _load_hero()
        if img:
            self.after(0, lambda: self.hero_label.configure(image=img))

    def _update_timer(self):
        if TARGET_SECONDS > 0:
            tm, ts = divmod(TARGET_SECONDS, 60)
            target_str = f"{{tm:02d}}:{{ts:02d}}"
        else:
            target_str = "--:--"
        while True:
            elapsed = self.initial_elapsed + int(time.time() - self.start_time)
            if TARGET_SECONDS > 0 and elapsed >= TARGET_SECONDS:
                self.after(0, self._show_complete)
                break
            em, es = divmod(elapsed, 60)
            text = f"Discord: Connected | {{em:02d}}:{{es:02d}} / {{target_str}}"
            self.after(0, lambda t=text: self.timer_label.configure(text=t))
            time.sleep(1)

    def _show_complete(self):
        if TARGET_SECONDS > 0:
            tm, ts = divmod(TARGET_SECONDS, 60)
            self.timer_label.configure(
                text=f"Discord: Connected | {{tm:02d}}:{{ts:02d}} / {{tm:02d}}:{{ts:02d}}")
        self.complete_label.configure(
            text="Quest complete. Redeem your reward in Discord.")
        self.stop_btn.configure(text="Close")
        self.after(3000, self.destroy)

    def _rpc_loop(self):
        start = int(time.time()) - self.initial_elapsed
        while True:
            try:
                self.rpc.update(state="In Game", details="Playing",
                                name=GAME_NAME, large_text=GAME_NAME, start=start)
            except Exception:
                pass
            time.sleep(15)

if __name__ == "__main__":
    app = ActivityWindow()
    app.mainloop()
'''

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
a = Analysis(
    [r'{py_file}'],
    pathex=[],
    binaries=[],
    datas=datas,
    hiddenimports=['PIL', 'PIL.Image', 'PIL.ImageOps', 'customtkinter', 'pypresence', 'requests', 'tkinter', '_tkinter'],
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

# ===================== QUEST CARD =====================
class QuestCard(ctk.CTkFrame):
    CARD_W = 280
    IMG_H = 158

    def __init__(self, parent, info: dict, on_select=None, **kwargs):
        super().__init__(
            parent,
            width=self.CARD_W,
            corner_radius=10,
            fg_color=CARD_COLOR,
            border_width=1,
            border_color="#2d3442",
            **kwargs
        )
        self.info = info
        self.selected = False
        self.on_select = on_select
        self._hero_img = None

        self.hero_label = ctk.CTkLabel(
            self, text="", width=self.CARD_W - 16, height=self.IMG_H,
            fg_color=CARD_COLOR, corner_radius=0
        )
        self.hero_label.pack(padx=8, pady=(8, 4))

        name_row = ctk.CTkFrame(self, fg_color="transparent")
        name_row.pack(padx=10, pady=(4, 0), fill="x")
        ctk.CTkLabel(
            name_row,
            text=info["app_name"],
            font=ctk.CTkFont(size=15, weight="bold"),
            wraplength=190,
            anchor="w"
        ).pack(side="left")

        badges = ctk.CTkFrame(name_row, fg_color="transparent")
        badges.pack(side="right")
        duration_label = self._duration_badge(info.get("target_seconds", 0))
        if duration_label:
            ctk.CTkLabel(
                badges,
                text=duration_label,
                fg_color="#303847",
                corner_radius=5,
                text_color="#d9e1ee",
                font=ctk.CTkFont(size=10, weight="bold"),
                padx=6,
                pady=1
            ).pack(side="left", padx=(0, 5))

        category_label, category_color = self._category_badge(info)
        ctk.CTkLabel(
            badges,
            text=category_label,
            fg_color=category_color,
            corner_radius=5,
            text_color="#0b0f14",
            font=ctk.CTkFont(size=10, weight="bold"),
            padx=6,
            pady=1
        ).pack(side="left")

        ctk.CTkLabel(
            self,
            text=info["quest_name"] or info["app_name"],
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(size=12),
            wraplength=240,
            anchor="w"
        ).pack(padx=10, fill="x")

        if info.get("reward_name"):
            ctk.CTkLabel(
                self,
                text=info["reward_name"],
                text_color="#f8d66d",
                font=ctk.CTkFont(size=11),
                wraplength=240,
                anchor="w"
            ).pack(padx=10, fill="x")

        ctk.CTkLabel(
            self,
            text=f"Expires: {info['expires']}",
            text_color="#737d8d",
            font=ctk.CTkFont(size=11),
            anchor="w"
        ).pack(padx=10, fill="x")

        self.status_label = ctk.CTkLabel(
            self, text="Ready", text_color=ACCENT_COLOR,
            font=ctk.CTkFont(size=11), anchor="w"
        )
        self.status_label.pack(padx=10, pady=(2, 8), fill="x")

        for widget in self.winfo_children():
            widget.bind("<Button-1>", self._toggle)
        self.bind("<Button-1>", self._toggle)

        if info["quest_id"] and info.get("hero_asset"):
            threading.Thread(target=self._load_hero, daemon=True).start()

    def _load_hero(self):
        img = load_cdn_image(self.info["quest_id"], self.info["hero_asset"],
                             size=(self.CARD_W - 16, self.IMG_H))
        if img:
            self._hero_img = img
            self.after(0, lambda: self.hero_label.configure(image=img))

    def _toggle(self, _event=None):
        self.selected = not self.selected
        self.configure(
            fg_color=CARD_SELECTED_COLOR if self.selected else CARD_COLOR,
            border_color=ACCENT_COLOR if self.selected else "#2d3442"
        )
        if self.on_select:
            self.on_select(self)

    def set_status(self, text, color=ACCENT_COLOR):
        self.after(0, lambda: self.status_label.configure(text=text, text_color=color))

    def _category_badge(self, info):
        labels = {
            "orbs": ("ORBS", "#8dd4ff"),
            "decoration": ("DECOR", "#f6c177"),
            "game_item": ("ITEM", ACCENT_COLOR),
            "other": ("OTHER", "#c8d3f5"),
            "none": ("QUEST", "#aab2c0"),
        }
        return labels.get(info.get("reward_category"), labels["none"])

    def _duration_badge(self, seconds):
        if not seconds:
            return ""
        minutes = max(1, int(round(seconds / 60)))
        if minutes < 60:
            return f"{minutes}M"
        hours = minutes // 60
        rest = minutes % 60
        return f"{hours}H" if rest == 0 else f"{hours}H{rest}M"


# ===================== MAIN GUI =====================
class QuestSpooferApp(ctk.CTk):
    def __init__(self):
        set_windows_app_id()
        super().__init__()
        self.settings = load_settings()
        self.title(APP_NAME)
        self._apply_window_icon()
        self.geometry(self.settings.get("window_geometry", "1380x880"))
        self.minsize(980, 720)
        self.configure(fg_color=BG_COLOR)
        ctk.set_appearance_mode("dark")
        self.protocol("WM_DELETE_WINDOW", self._on_close)

        header = ctk.CTkFrame(self, fg_color=PANEL_COLOR, corner_radius=0)
        header.pack(fill="x", padx=0, pady=0)

        title_frame = ctk.CTkFrame(header, fg_color="transparent")
        title_frame.pack(side="left", padx=22, pady=16)

        self._logo_img = load_logo_image((58, 58))
        ctk.CTkLabel(
            title_frame,
            text="" if self._logo_img else "QP",
            image=self._logo_img,
            width=58,
            height=58,
            fg_color="#0d1118",
            corner_radius=8,
            font=ctk.CTkFont(size=18, weight="bold")
        ).pack(side="left", padx=(0, 14))

        text_frame = ctk.CTkFrame(title_frame, fg_color="transparent")
        text_frame.pack(side="left")
        ctk.CTkLabel(
            text_frame,
            text=APP_NAME,
            font=ctk.CTkFont(size=30, weight="bold"),
            anchor="w"
        ).pack(anchor="w")
        ctk.CTkLabel(
            text_frame,
            text="Active Discord quest builder",
            text_color=MUTED_TEXT,
            font=ctk.CTkFont(size=13),
            anchor="w"
        ).pack(anchor="w")

        toolbar = ctk.CTkFrame(header, fg_color="transparent")
        toolbar.pack(side="right", padx=22, pady=16)

        self.search_var = ctk.StringVar(value="")
        self._filter_job = None
        self.search_var.trace_add("write", lambda *_: self._queue_filter_apply())
        ctk.CTkEntry(
            toolbar,
            width=260,
            height=38,
            placeholder_text="Search quests",
            textvariable=self.search_var,
            fg_color="#0d1118",
            border_color="#2d3442"
        ).pack(side="left", padx=(0, 10))

        ctk.CTkButton(
            toolbar,
            text="↻",
            width=42,
            height=38,
            fg_color=ACCENT_COLOR,
            hover_color="#4fd0a1",
            text_color="#0b0f14",
            font=ctk.CTkFont(size=20, weight="bold"),
            command=self.load_quests
        ).pack(side="left")

        ctk.CTkButton(
            toolbar,
            text="?",
            width=42,
            height=38,
            fg_color="#2f3544",
            hover_color="#3c4658",
            font=ctk.CTkFont(size=17, weight="bold"),
            command=self.show_wiki
        ).pack(side="left", padx=(10, 0))

        filter_frame = ctk.CTkFrame(self, fg_color="transparent")
        filter_frame.pack(pady=(16, 6))
        self.active_filter = "all"
        self._filter_btns = {}
        filters = [
            ("all", "All Quests"),
            ("orbs", "Orbs Only"),
            ("decoration", "Decoration Only"),
            ("game_item", "Game Items Only"),
        ]
        for fid, flabel in filters:
            btn = ctk.CTkButton(
                filter_frame,
                text=flabel,
                width=150,
                height=36,
                fg_color=ACCENT_COLOR if fid == "all" else "#171a22",
                hover_color="#273044",
                text_color="#0b0f14" if fid == "all" else "#d9e1ee",
                border_width=1,
                border_color="#303847",
                command=lambda f=fid: self._apply_filter(f)
            )
            btn.pack(side="left", padx=4)
            self._filter_btns[fid] = btn

        self.scroll_frame = ctk.CTkScrollableFrame(
            self,
            fg_color="transparent",
            scrollbar_button_color="#303847",
            scrollbar_button_hover_color="#465166"
        )
        self.scroll_frame.pack(fill="both", expand=True, padx=20, pady=10)
        self._last_cols = 0
        self._resize_job = None
        self._pending_cols = None
        self.scroll_frame.bind("<Configure>", self._queue_grid_reflow, add="+")

        btn_frame = ctk.CTkFrame(self, fg_color=PANEL_COLOR, corner_radius=0)
        btn_frame.pack(fill="x", pady=(0, 0))
        inner_actions = ctk.CTkFrame(btn_frame, fg_color="transparent")
        inner_actions.pack(pady=12)
        ctk.CTkButton(inner_actions, text="Build Selected", width=140, command=self.build_selected).pack(side="left", padx=6)
        ctk.CTkButton(inner_actions, text="Start Selected", width=140, command=self.start_selected).pack(side="left", padx=6)
        self.keep_exe_var = ctk.BooleanVar(value=bool(self.settings.get("keep_exe_after_session", False)))
        ctk.CTkButton(
            inner_actions,
            text="⚙ Settings",
            width=118,
            height=32,
            fg_color="#2f3544",
            hover_color="#3c4658",
            font=ctk.CTkFont(size=13, weight="bold"),
            command=self.show_settings
        ).pack(side="left", padx=6)

        self.status = ctk.CTkLabel(self, text="Ready...", text_color=MUTED_TEXT)
        self.status.pack(pady=(8, 10))

        self.cards = []
        self._card_cache = {}
        self._empty_state = None
        self.built_exes = {}
        self._all_infos = []
        self._total_raw = 0
        self._unsupported_count = 0
        self.load_quests()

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

    def show_wiki(self):
        appdata_root = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "QuestPhantom")
        win = ctk.CTkToplevel(self)
        win.title("QuestPhantom Wiki")
        self._center_modal(win, 620, 560)
        win.resizable(False, False)
        win.configure(fg_color=BG_COLOR)
        win.transient(self)
        win.grab_set()

        panel = ctk.CTkFrame(win, fg_color=PANEL_COLOR, corner_radius=8)
        panel.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(
            panel,
            text="Wiki",
            font=ctk.CTkFont(size=24, weight="bold"),
            anchor="w"
        ).pack(anchor="w", padx=20, pady=(18, 8))

        self._popup_section(
            panel,
            "Supported quests",
            "Desktop play/activity quests are listed. Video, mobile/phone, and unknown task types are hidden because they cannot be represented by a local Windows desktop activity."
        )
        self._popup_section(
            panel,
            "Generated files",
            f"Temporary spoofing EXEs are built under {appdata_root}\\<app_id>\\. Existing builds are reused when build.json or an EXE is found."
        )
        self._popup_section(
            panel,
            "Completion tracking",
            "QuestPhantom records completed quests in settings.json when the activity window runs for the required time. Completed cards show 100% on later launches."
        )
        self._popup_section(
            panel,
            "Workflow",
            "Accept the quest in Discord first, then build and start it here. When Keep EXE is off, the spoofing EXE is removed after completion."
        )

        ctk.CTkButton(
            panel,
            text="Close",
            width=110,
            height=36,
            fg_color=ACCENT_COLOR,
            hover_color="#4fd0a1",
            text_color="#0b0f14",
            command=win.destroy
        ).pack(anchor="e", padx=20, pady=(0, 18))

    def show_settings(self):
        win = ctk.CTkToplevel(self)
        win.title("QuestPhantom Settings")
        self._center_modal(win, 560, 500)
        win.resizable(False, False)
        win.configure(fg_color=BG_COLOR)
        win.transient(self)
        win.grab_set()

        panel = ctk.CTkFrame(win, fg_color=PANEL_COLOR, corner_radius=8)
        panel.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(
            panel,
            text="Settings",
            font=ctk.CTkFont(size=22, weight="bold"),
            anchor="w"
        ).pack(anchor="w", padx=18, pady=(16, 4))
        ctk.CTkLabel(
            panel,
            text="QuestPhantom stores temporary spoofing EXEs and build metadata under %APPDATA%\\QuestPhantom.",
            text_color=MUTED_TEXT,
            wraplength=500,
            justify="left",
            anchor="w"
        ).pack(anchor="w", padx=18, pady=(0, 14))
        self._popup_section(
            panel,
            "Saved preferences",
            "Window size, Keep EXE, and completed quest history are stored in %APPDATA%\\QuestPhantom\\settings.json."
        )

        ctk.CTkButton(
            panel,
            text="Open dist folder",
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2f3544",
            hover_color="#3c4658",
            command=self.open_dist
        ).pack(fill="x", padx=18, pady=5)
        ctk.CTkButton(
            panel,
            text="Open appdata folder",
            height=42,
            font=ctk.CTkFont(size=13, weight="bold"),
            fg_color="#2f3544",
            hover_color="#3c4658",
            command=self.open_appdata
        ).pack(fill="x", padx=18, pady=5)

        toggle_row = ctk.CTkFrame(panel, fg_color="#11151d", corner_radius=8)
        toggle_row.pack(fill="x", padx=18, pady=(16, 8))
        ctk.CTkSwitch(
            toggle_row,
            text="Keep EXE after session",
            variable=self.keep_exe_var,
            command=self._save_runtime_settings,
            progress_color=ACCENT_COLOR
        ).pack(anchor="w", padx=14, pady=(12, 4))
        ctk.CTkLabel(
            toggle_row,
            text="Off: the generated spoofing EXE is deleted after the quest activity window completes and closes. On: the EXE stays for reuse.",
            text_color=MUTED_TEXT,
            wraplength=470,
            justify="left",
            anchor="w"
        ).pack(anchor="w", padx=14, pady=(0, 12))

        ctk.CTkButton(
            panel,
            text="Close",
            width=110,
            height=36,
            fg_color=ACCENT_COLOR,
            hover_color="#4fd0a1",
            text_color="#0b0f14",
            command=win.destroy
        ).pack(anchor="e", padx=18, pady=(10, 16))

    def _popup_section(self, parent, title, body):
        section = ctk.CTkFrame(parent, fg_color="#11151d", corner_radius=8)
        section.pack(fill="x", padx=18, pady=6)
        ctk.CTkLabel(
            section,
            text=title,
            font=ctk.CTkFont(size=14, weight="bold"),
            anchor="w"
        ).pack(anchor="w", padx=14, pady=(10, 2))
        ctk.CTkLabel(
            section,
            text=body,
            text_color=MUTED_TEXT,
            wraplength=530,
            justify="left",
            anchor="w"
        ).pack(anchor="w", padx=14, pady=(0, 10))

    def _center_modal(self, win, width, height):
        self.update_idletasks()
        root_x = self.winfo_x()
        root_y = self.winfo_y()
        root_w = max(1, self.winfo_width())
        root_h = max(1, self.winfo_height())
        x = root_x + max(0, (root_w - width) // 2)
        y = root_y + max(0, (root_h - height) // 2)
        win.geometry(f"{width}x{height}+{x}+{y}")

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
        builds = self.settings.setdefault("quest_builds", {})
        builds[str(info.get("app_id"))] = {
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
            "quest_name": info.get("quest_name"),
            "completed": bool(completed),
            "progress": progress,
            "elapsed_seconds": int(elapsed_seconds),
            "updated_at": datetime.now(timezone.utc).isoformat(),
        })
        if completed:
            existing["completed_at"] = datetime.now(timezone.utc).isoformat()
        runs[self._quest_run_key(info)] = existing
        save_settings(self.settings)

    def _record_quest_completed(self, info, elapsed_seconds):
        self._record_quest_progress(info, elapsed_seconds, completed=True)

    def _on_close(self):
        self._save_runtime_settings()
        self.destroy()

    def load_quests(self):
        for w in self.scroll_frame.winfo_children():
            w.destroy()
        self.cards = []
        self._card_cache = {}
        self._empty_state = None
        self.status.configure(text="Loading active quests...")
        threading.Thread(target=self._load, daemon=True).start()

    def _load(self):
        quests = get_active_quests()
        self.after(0, self._fill, quests)

    def _fill(self, quests):
        seen = set()
        unique = []
        unsupported_count = 0
        for q in quests:
            info = extract_quest_info(q)
            if is_internal_test_quest(info):
                continue
            if info.get("quest_support") != "supported":
                unsupported_count += 1
                continue
            info["_search_text"] = " ".join([
                info.get("app_name", ""),
                info.get("quest_name", ""),
                info.get("reward_name", ""),
            ]).lower()
            # Language/region variants of one quest share app, reward and target but not the hero image path.
            key = (info["app_id"], info["reward_name"], info["target_seconds"]) if info["app_id"] != "No ID" else info["quest_id"]
            if key not in seen:
                seen.add(key)
                unique.append(info)
        self._all_infos = unique
        self._total_raw = len(quests)
        self._unsupported_count = unsupported_count
        self._detect_existing_builds()
        self._apply_filter(self.active_filter)

    def _queue_filter_apply(self):
        if self._filter_job:
            self.after_cancel(self._filter_job)
        self._filter_job = self.after(180, self._run_queued_filter)

    def _run_queued_filter(self):
        self._filter_job = None
        self._apply_filter(self.active_filter)

    def _detect_existing_builds(self):
        for info in self._all_infos:
            build_state = self._quest_build_state(info)
            exe_path = build_state.get("exe_path") if os.path.exists(build_state.get("exe_path", "")) else None
            if not exe_path:
                exe_path = find_existing_spoofer_exe(info["app_id"])
            if exe_path:
                self.built_exes[info["app_id"]] = exe_path
                info["existing_exe_path"] = exe_path
                self._record_quest_build(info, exe_path)

    def _apply_filter(self, fid):
        self.active_filter = fid
        for k, btn in self._filter_btns.items():
            active = k == fid
            btn.configure(
                fg_color=ACCENT_COLOR if active else "#171a22",
                text_color="#0b0f14" if active else "#d9e1ee",
                border_color=ACCENT_COLOR if active else "#303847"
            )
        if self._empty_state:
            self._empty_state.grid_forget()
        for card in self.cards:
            card.grid_forget()
        self.cards = []
        infos = self._all_infos if fid == "all" else [
            i for i in self._all_infos if i["reward_category"] == fid
        ]
        query = self.search_var.get().strip().lower() if hasattr(self, "search_var") else ""
        if query:
            infos = [
                i for i in infos
                if query in i.get("_search_text", "")
            ]
        cols = self._grid_columns()
        self._last_cols = cols
        if not infos:
            self._show_empty_state()
        for i, info in enumerate(infos):
            card = self._get_card(info)
            self.cards.append(card)
        self._layout_cards(cols)
        total = getattr(self, "_total_raw", len(self._all_infos))
        hidden = getattr(self, "_unsupported_count", 0)
        self.status.configure(
            text=f"{len(infos)} shown | {len(self._all_infos)} supported | {hidden} unsupported hidden | {total} total"
        )

    def _get_card(self, info):
        key = self._card_key(info)
        if key not in self._card_cache:
            self._card_cache[key] = QuestCard(self.scroll_frame, info)
            run_state = self._quest_run_state(info)
            if run_state.get("completed"):
                self._card_cache[key].set_status("Completed 100%", "#6ee7b7")
            elif run_state.get("progress", 0) > 0:
                self._card_cache[key].set_status(f"Progress {run_state.get('progress')}%", "#f8d66d")
            elif info["app_id"] in self.built_exes:
                self._card_cache[key].set_status("Built (existing)", "#a6e3a1")
        return self._card_cache[key]

    def _card_key(self, info):
        return (
            info.get("app_id"),
            info.get("quest_id"),
            info.get("hero_asset") or "",
            info.get("reward_name") or "",
        )

    def _show_empty_state(self):
        if self._empty_state is None:
            self._empty_state = ctk.CTkFrame(self.scroll_frame, fg_color=PANEL_COLOR, corner_radius=8)
            ctk.CTkLabel(
                self._empty_state,
                text="No quests match this filter",
                width=360,
                height=90,
                text_color=MUTED_TEXT,
                font=ctk.CTkFont(size=14)
            ).pack(padx=18, pady=18)
        self._empty_state.grid(row=0, column=0, padx=8, pady=12, sticky="nw")

    def _layout_cards(self, cols=None):
        cols = cols or self._grid_columns()
        self._last_cols = cols
        for i, card in enumerate(self.cards):
            card.grid(row=i // cols, column=i % cols, padx=8, pady=8, sticky="nw")
        self.after_idle(self._refresh_scroll_region)

    def _refresh_scroll_region(self):
        try:
            self.scroll_frame._parent_canvas.configure(
                scrollregion=self.scroll_frame._parent_canvas.bbox("all")
            )
        except Exception:
            pass

    def _grid_columns(self):
        frame_width = self.scroll_frame.winfo_width()
        if frame_width <= 1:
            frame_width = self.winfo_width() - 64
        cell_width = QuestCard.CARD_W + 18
        return max(1, frame_width // cell_width)

    def _queue_grid_reflow(self, _event=None):
        if not self.cards:
            return
        cols = self._grid_columns()
        if cols == self._last_cols:
            self._pending_cols = None
            return
        self._pending_cols = cols
        if self._resize_job is None:
            self._resize_job = self.after(260, self._reflow_grid_if_needed)

    def _reflow_grid_if_needed(self):
        self._resize_job = None
        cols = self._pending_cols or self._grid_columns()
        self._pending_cols = None
        if self.cards and cols != self._last_cols:
            self._layout_cards(cols)

    def build_selected(self):
        selected = [c for c in self.cards if c.selected]
        if not selected:
            messagebox.showwarning("Selection", "Please select a quest!")
            return
        threading.Thread(target=self._build_thread, args=(selected,), daemon=True).start()

    def _build_thread(self, cards):
        for card in cards:
            info = card.info
            if info["app_id"] == "No ID":
                continue
            if info.get("quest_support") != "supported":
                self.after(0, lambda n=info["app_name"]: self.status.configure(
                    text=f"Skipped {n} — {info.get('quest_support')} quest not supported"))
                continue
            existing = find_existing_spoofer_exe(info["app_id"])
            if existing:
                self.built_exes[info["app_id"]] = existing
                self._record_quest_build(info, existing)
                card.set_status("Built (existing)", "#a6e3a1")
                self.after(0, lambda n=info["app_name"]: self.status.configure(
                    text=f"Existing build found: {n}"))
                continue
            self.after(0, lambda n=info["app_name"]: self.status.configure(text=f"Building: {n}"))
            exe_path = create_spoofer_exe(
                app_id=info["app_id"],
                app_name=info["app_name"],
                quest_id=info["quest_id"],
                target_seconds=info["target_seconds"],
                primary_color=info["primary_color"],
                secondary_color=info["secondary_color"],
                quest_name=info["quest_name"],
                hero_asset=info.get("hero_asset"),
                progress_callback=lambda m: self.after(0, lambda msg=m: self.status.configure(text=msg)),
            )
            if exe_path:
                self.built_exes[info["app_id"]] = exe_path
                self._record_quest_build(info, exe_path)
                card.set_status("Built", "#a6e3a1")
        self.after(0, lambda: self.status.configure(
            text="Build complete. EXEs are stored in %APPDATA%\\QuestPhantom until started and closed."))

    def start_selected(self):
        selected = [
            c for c in self._card_cache.values()
            if c.selected and c.info["app_id"] in self.built_exes
        ]
        if not selected:
            self.status.configure(text="No built quest selected.")
            return
        if not self._confirm_accept_quests(selected):
            return
        for card in selected:
            app_id = card.info["app_id"]
            try:
                exe_path = self.built_exes[app_id]
                previous_elapsed = self._resume_elapsed(card.info)
                started_at = time.time()
                proc = subprocess.Popen(
                    [exe_path, "--initial-elapsed", str(previous_elapsed)],
                    cwd=os.path.dirname(exe_path) or None
                )
                self.status.configure(text=f"Started {card.info['app_name']} from {exe_path}")
                threading.Thread(
                    target=self._cleanup_after_process,
                    args=(proc, exe_path, app_id, card, card.info, started_at, previous_elapsed),
                    daemon=True
                ).start()
                threading.Thread(
                    target=self._track_running_progress,
                    args=(proc, card, card.info, started_at, previous_elapsed),
                    daemon=True
                ).start()
            except Exception as e:
                messagebox.showerror("Error", f"Could not start:\n{e}")

    def _resume_elapsed(self, info):
        run_state = self._quest_run_state(info)
        if run_state.get("completed"):
            return 0
        return max(0, int(run_state.get("elapsed_seconds", 0) or 0))

    def _track_running_progress(self, proc, card, info, started_at, previous_elapsed):
        target = int(info.get("target_seconds", 0) or 0)
        last_progress = -1
        while proc.poll() is None:
            elapsed = previous_elapsed + max(0, int(time.time() - started_at))
            progress = self._progress_percent(elapsed, target)
            if progress != last_progress:
                self._record_quest_progress(info, elapsed, completed=progress >= 100)
                self.after(0, lambda p=progress: card.set_status(
                    f"Progress {p}%" if p < 100 else "Completed 100%",
                    "#f8d66d" if p < 100 else "#6ee7b7"
                ))
                last_progress = progress
            if progress >= 100:
                return
            time.sleep(5)

    def _cleanup_after_process(self, proc, exe_path, app_id, card, info, started_at, previous_elapsed):
        try:
            proc.wait()
        except Exception:
            pass
        elapsed = previous_elapsed + max(0, int(time.time() - started_at))
        target = int(info.get("target_seconds", 0) or 0)
        completed = target <= 0 or elapsed >= max(1, target - 2)
        if completed:
            self._record_quest_completed(info, elapsed)
        if self.keep_exe_var.get() or not completed:
            status_text = "Completed 100% (kept)" if completed else f"Stopped at {self._progress_percent(elapsed, target)}%"
            self.after(0, lambda t=status_text: card.set_status(t, "#6ee7b7" if completed else "#f8d66d"))
            self.after(0, lambda: self.status.configure(
                text=f"Session ended. Kept spoofing EXE in {os.path.dirname(exe_path)}"))
            return
        self.after(0, lambda: card.set_status("Completed 100% - cleanup in 30s", "#6ee7b7"))
        self.after(0, lambda: self.status.configure(
            text=f"Completed. Removing spoofing EXE from {os.path.dirname(exe_path)} in 30 seconds."))
        time.sleep(30)
        cleanup_spoofer_exe(exe_path)
        self.built_exes.pop(app_id, None)
        self._clear_quest_build(app_id)
        status_text = "Completed 100%" if completed else f"Stopped at {self._progress_percent(elapsed, target)}%"
        self.after(0, lambda t=status_text: card.set_status(t, "#6ee7b7" if completed else "#f8d66d"))
        self.after(0, lambda: self.status.configure(
            text=f"Session ended. Removed spoofing EXE from {os.path.dirname(exe_path)}"))

    def _progress_percent(self, elapsed, target):
        if target <= 0:
            return 100
        return max(0, min(100, int((elapsed / target) * 100)))

    def _confirm_accept_quests(self, selected):
        result = {"ok": False}
        names = ", ".join(c.info["app_name"] for c in selected)

        win = ctk.CTkToplevel(self)
        win.title("Accept Quest First")
        self._center_modal(win, 540, 420)
        win.resizable(False, False)
        win.configure(fg_color=BG_COLOR)
        win.transient(self)
        win.grab_set()

        panel = ctk.CTkFrame(win, fg_color=PANEL_COLOR, corner_radius=8)
        panel.pack(fill="both", expand=True, padx=18, pady=18)

        ctk.CTkLabel(
            panel,
            text="Accept Quest in Discord First",
            font=ctk.CTkFont(size=22, weight="bold"),
            anchor="w"
        ).pack(anchor="w", padx=20, pady=(18, 6))
        ctk.CTkLabel(
            panel,
            text=f"Before starting: {names}",
            text_color=MUTED_TEXT,
            wraplength=480,
            justify="left",
            anchor="w"
        ).pack(anchor="w", padx=20, pady=(0, 14))

        self._popup_section(
            panel,
            "Discord checklist",
            "Open Discord, go to Quests in the left sidebar, find the selected quest, and click Accept before launching the local activity."
        )
        self._popup_section(
            panel,
            "What starts next",
            "QuestPhantom launches the generated Windows EXE from %APPDATA%\\QuestPhantom and tracks the local activity timer until it completes or closes."
        )

        buttons = ctk.CTkFrame(panel, fg_color="transparent")
        buttons.pack(fill="x", padx=20, pady=(12, 18))

        def cancel():
            result["ok"] = False
            win.destroy()

        def launch():
            result["ok"] = True
            win.destroy()

        ctk.CTkButton(
            buttons,
            text="Cancel",
            width=110,
            height=36,
            fg_color="#2f3544",
            hover_color="#3c4658",
            command=cancel
        ).pack(side="right", padx=(8, 0))
        ctk.CTkButton(
            buttons,
            text="Launch Activity",
            width=150,
            height=36,
            fg_color=ACCENT_COLOR,
            hover_color="#4fd0a1",
            text_color="#0b0f14",
            command=launch
        ).pack(side="right")

        win.protocol("WM_DELETE_WINDOW", cancel)
        self.wait_window(win)
        return result["ok"]

    def open_dist(self):
        if os.path.exists("dist"):
            webbrowser.open(os.path.abspath("dist"))
        else:
            messagebox.showinfo("Info", "dist folder does not exist yet.")

    def open_appdata(self):
        path = os.path.join(os.environ.get("APPDATA", os.path.expanduser("~")), "QuestPhantom")
        os.makedirs(path, exist_ok=True)
        webbrowser.open(path)

if __name__ == "__main__":
    app = QuestSpooferApp()
    app.mainloop()
