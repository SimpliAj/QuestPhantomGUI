# <img src="https://i.imgur.com/PF8Tq4C.png" width="50" alt="QuestPhantom">  QuestPhantomGUI

QuestPhantom GUI is a Windows desktop app for Discord quests: it lists the active game quests, builds and runs a local game EXE so Discord counts play time, tracks progress and keeps stats. Video quests are covered by the QuestPhantom console script.

The original QuestPhantom project lives here:

https://github.com/SimpliAj/QuestPhantom

## What This Version Does

- Lists the active Discord quests you can finish with a game EXE: quests that need play time on desktop (`PLAY_ON_DESKTOP` / `STREAM_ON_DESKTOP`) for games Discord can detect.
- Shows game icons, reward images (Orbs, avatar decorations, in-game items), quest length and time left, like the Quests page in Discord.
- **Build & start** in one click: builds a small Windows `.exe` named like the game's executable and starts it, so Discord counts play time.
- **Running**: live progress for every session (time played, time left, Stop button). Progress is saved, so a stopped quest resumes where it left off.
- **Completed** and **Stats**: Orbs earned, decorations, in-game drops, quests per week, most played game and recent rewards.
- **Video quests**: lists video quests and the QuestPhantom console script for them (Copy script + guide).
- Search and reward filter (All / Orbs / Deco / Items).
- Quest data from api.discordquest.com, with GitHub mirrors as fallback.

## Screenshots

<img src="screenshots/available.png" width="900" alt="Available quests with two running sessions">

<details>
<summary><strong>More screenshots</strong></summary>

<br>

**Running**

<img src="screenshots/running.png" width="900" alt="Running sessions">

**Video quests**

<img src="screenshots/video.png" width="900" alt="Video quests and the console script guide">

**Stats**

<img src="screenshots/stats.png" width="900" alt="Stats page">

**Completed**

<img src="screenshots/completed.png" width="900" alt="Completed quests">

</details>

## Usage

### Game quests (EXE)

1. Open Discord → **Quests** and click **Accept** on the quest. Discord only counts play time for accepted quests.
2. In QuestPhantom, press **Build & start** next to the quest (the first build takes about 30 seconds).
3. Keep the activity window open until it reaches 100%. Track it under **Running**.
4. Claim the reward in Discord.

### Video quests (console script)

Video quests can't be done with an EXE. Use the [QuestPhantom](https://github.com/SimpliAj/QuestPhantom) script inside the Discord desktop app:

1. Accept the video quests in Discord.
2. In QuestPhantom open **Video quests** and click **Copy script** (downloads the latest official script).
3. In the Discord desktop app press `Ctrl+Shift+I`, open the **Console** tab, paste and press Enter. If `Ctrl+Shift+I` does nothing, follow the [QuestPhantom guide](https://github.com/SimpliAj/QuestPhantom#readme).
4. When the console logs `Quest completed!`, press **Mark done** so it counts in your Stats.

> [!CAUTION]
> Code pasted into Discord's console has full access to your account. Only paste the official QuestPhantom script.

## Important Limitations

The EXE only works for desktop play-time quests. These are not listed under Available:

- Video/watch quests (see **Video quests** above)
- Mobile/phone quests
- Activity/achievement quests and internal Discord test quests

## Transparency

Generated EXEs are stored under:

```text
%APPDATA%\QuestPhantom\<app_id>\
```

They are deleted 30 seconds after a completed session unless **Keep EXE** is on (Settings). Settings, progress and your completed quests (used for Stats) are saved in `%APPDATA%\QuestPhantom\settings.json`. Nothing is sent anywhere: the app only downloads quest data, images and the QuestPhantom script.

## Requirements

- Windows
- Internet access for quest data and images
- Python 3.10+ in PATH with `pyinstaller` installed: QuestPhantom uses it to build the game EXE, also when you run the release `QuestPhantom.exe` (from source, dependencies install automatically on first launch)

Download `QuestPhantom.exe` from the [latest release](https://github.com/SimpliAj/QuestPhantomGUI/releases/latest), or run `python src/main.py`.

## Notes

This GUI is a desktop wrapper around the QuestPhantom workflow. For the console script and upstream updates, see:

https://github.com/SimpliAj/QuestPhantom



---
## ⚠️ User Information

> [!WARNING]
> **Use at your own risk!**
> 
> This script emulates the games .exe so discord thinks you are playing the game.
>

---



## 🎥 Video Demonstration

<details>
<summary><strong>Watch Demo Video</strong></summary>

<br>

<a href="https://www.youtube.com/watch?v=NtXxS3QWJfs">
  <img src="https://img.youtube.com/vi/NtXxS3QWJfs/maxresdefault.jpg" alt="QuestPhantomGUI Demo" width="800">
</a>

<br>

Click the thumbnail above to watch the full video on YouTube.
