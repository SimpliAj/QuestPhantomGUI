# <img src="https://i.imgur.com/PF8Tq4C.png" width="50" alt="QuestPhantom">  QuestPhantomGUI

QuestPhantom GUI is a Windows desktop version of QuestPhantom with a simple interface for browsing active Discord quests, filtering supported rewards, and building local spoofing executables for game/activity quests.

The original QuestPhantom project lives here:

https://github.com/SimpliAj/QuestPhantom

## What This Version Does

- Shows active supported Discord quests in a desktop UI.
- Filters quests by reward type:
  - All Questss
  - Orbs Only
  - Decoration Only
  - Game Items Only
- Builds a temporary Windows `.exe` used for game/activity spoofing.
- Stores generated files under `%APPDATA%\QuestPhantom\<app_id>\`.
- Reuses existing builds from previous sessions when available.
- Cleans up generated spoofing files after the activity window completes, unless `Keep EXE` is enabled.

## Important Limitations

QuestPhantom GUI only supports game/activity style quests that can be represented through a Windows desktop activity.

It does not support:

- Video/watch quests
- Mobile/phone quests
- Unknown or internal Discord test quest types
- Any quest type that cannot be spoofed through a local Windows desktop executable

Unsupported quests are hidden from the main quest list.

## Transparency

When you build a quest, QuestPhantom GUI creates a local spoofing executable for that game under:

```text
%APPDATA%\QuestPhantom\<app_id>\
```

The Settings window includes shortcuts to open both the local `dist` folder and the QuestPhantom AppData folder. By default, generated spoofing files are removed after the session ends. Enable `Keep EXE` if you want to keep them for reuse.

## Requirements

- Windows
- Python
- Internet access for fetching quest data and quest images

The app installs its Python dependencies automatically when launched.

## Usage

1. Run `main.py`.
2. Accept the quest in Discord first.
3. Select a supported quest in the UI.
4. Click `Build Selected`.
5. Click `Start Selected`.
6. Keep the activity window open until the timer reaches 100%.

## Notes

This GUI is a desktop-focused wrapper around the QuestPhantom workflow. For the main project, documentation, and upstream updates, use the original repository:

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
