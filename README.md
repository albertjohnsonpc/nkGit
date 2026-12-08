# nkGit

**Automatic Git version tracking and recovery for Foundry Nuke `.nk` scripts.**

Sudden power outages or unexpected crashes during saving can corrupt `.nk` scripts, leaving them blank or throwing syntax errors with no way to recover your node graph. **nkGit** protects your work by automatically initializing a local Git repository alongside your script, recording non-blocking snapshots on every manual save and on a customizable timer, and letting you safely restore earlier versions or recover deleted scripts without overwriting your active project.

> [!WARNING]
> The code for **nkGit** was generated using Claude. Please review and test it thoroughly in a non-production environment before relying on it for critical client or studio work.

## Features

* **Zero-Setup Git Initialization:** Automatically initializes a Git repository (`git init`) in your script's directory (or reuses an existing parent repository) the first time you save a `.nk` file, creating a `.gitignore` configured to ignore temporary and recovery files.
* **Commit on Manual Save:** Every `Ctrl+S` / `Cmd+S` (`File > Save`) stages and commits your `.nk` file in the background with a timestamped message (`YYYY-MM-DD HH:MM:SS`).
* **Customizable Interval Auto-Commits:** Automatically saves and commits your script every **10 minutes** by default (configurable from `1–240` minutes or toggleable off from the menu).
* **Smart Change Detection:** Skips creating empty commits if nothing in your `.nk` script has changed since the last snapshot.
* **Non-Blocking & Studio-Safe:** Commits run on a background thread after Nuke finishes writing the file, skip hooks/signing so they never hang the UI, and pause automatically while Nuke is rendering.
* **Clutter-Free Artist UI:** Adds a single **nkGit** menu in Nuke with a live tracking status indicator, commit history browser, deleted script recovery, and auto-commit settings.
* **Non-Destructive Recovery:** Restores earlier commits into a dedicated `Recovered_NK_Versions` folder inside your script directory so your active working file is never overwritten.
* **Deleted Script Recovery:** Detects previously tracked `.nk` scripts that were deleted from disk and lets you restore their last saved version directly back into the script folder.

## Requirements

* **Foundry Nuke 13+** (Python 3, PySide2 / PySide6)
* **Git** installed and available on your system `PATH` (or configured via `git_path` in settings)

To verify Git is installed, open a terminal or command prompt and run:

```bash
git --version
```

## Installation

### Easy Install (Windows)

Run `install.bat` from the `nkGit` folder, then restart Nuke.

### Manual

1. Copy the entire `nkGit` folder into your `.nuke` directory:
   * **Windows:** `C:\Users\<you>\.nuke`
   * **macOS / Linux:** `~/.nuke`
2. Open (or create) `~/.nuke/init.py` and add these lines:
   ```python
   import nuke
   nuke.pluginAddPath('./nkGit')
   ```
3. Restart Nuke. A **nkGit** menu will appear in the top menu bar.

### Expected Directory Structure

```text
.nuke/
├── init.py                  # Contains the pluginAddPath('./nkGit') line
└── nkGit/
    ├── init.py
    ├── install.bat
    ├── menu.py
    ├── nkgit_core.py
    └── README.md
```

## Usage & How Script Recovery Works

### 1. Automatic Tracking

Open or create a Nuke script and save it (`File > Save`). **nkGit** immediately sets up Git tracking in the script's directory and creates your first commit.

### 2. Menu Options (`nkGit`)

* **Status Indicator:** Displays live tracking state (e.g., `Tracking – last commit HH:MM:SS`, unsaved state, or `Git not found`).
* **Commit History…:** Opens a clean history window listing all saved timestamps, commit types (Manual vs. `[Auto]`), and commit hashes.
* **Recover Deleted Scripts…:** Lists tracked `.nk` files that have been deleted from disk and allows restoring their last saved version back into the script folder.
* **Auto-Commit Settings…:** Customize the timed auto-save/commit interval (`1–240` minutes, default `10`) or enable/disable timed commits.
* **Commit Now:** Trigger an immediate snapshot outside of your regular save workflow.

### 3. Restoring an Earlier Version

If a power outage corrupts your `.nk` file or you want to roll back an experimental comp change:

1. Open Nuke and go to **nkGit ▸ Commit History…**.
2. Select the timestamped commit you want to recover and click **Restore Selected Version…**.
3. **nkGit** extracts that exact version of the `.nk` file into a `Recovered_NK_Versions` folder inside your script directory (automatically ignored by `.gitignore` and never tracked by nkGit):
   ```text
   shot010/                                  # Your script directory
   ├── .git/
   ├── .gitignore                            # Ignores Recovered_NK_Versions/
   ├── comp_v001.nk                          # Your active working script (untouched)
   └── Recovered_NK_Versions/                # Safe recovery folder created automatically
       └── comp_v001_<hash>_<timestamp>.nk
   ```
4. Choose **Open in Nuke** when prompted (or open the file manually) to inspect your node graph, then save it over your main working script when ready.

### 4. Recovering a Deleted Script

If a tracked `.nk` file is accidentally deleted from a folder:

1. Go to **nkGit ▸ Recover Deleted Scripts…** (works from any open script in that folder, or click **Browse…** to pick the target directory).
2. Select the deleted script from the list and click **Restore to Script Folder** to bring back its last saved version under its original filename.

## Settings File (`~/.nuke/nkgit_settings.json`)

| Key | Default | Description |
| :--- | :--- | :--- |
| `auto_commit_enabled` | `true` | Enables or disables timed auto-save + commit. |
| `interval_minutes` | `10` | Interval between automatic commits (`1–240` minutes). |
| `repo_mode` | `"reuse"` | `"reuse"`: uses an existing parent repository if present, otherwise runs `git init` in the script folder. `"local"`: always initializes a separate repo inside the script folder. |
| `git_path` | `""` | Full path to the `git` executable if it is not on Nuke's `PATH`. |

## Behavior & Pipeline Notes

* **Isolated Commits:** Only the active `.nk` script itself (and a newly created `.gitignore`) is committed; other files or existing staged changes in the repository are never touched.
* **Non-Blocking Execution:** Because `onScriptSave` fires *before* Nuke writes the file to disk, commits run on a background thread after the file write completes so the UI never freezes. Commits also pass `--no-verify --no-gpg-sign` so Git hooks or GPG prompts cannot block Nuke.
* **Render-Safe:** Timed auto-commits are automatically skipped while Nuke is actively rendering or when the script has never been saved (preventing unexpected save dialogs).
* **Per-Script History:** Each `.nk` file maintains its own history; using **Save As** to create a new script version starts tracking that new file cleanly. Scripts opened from inside a `Recovered_NK_Versions` folder are never tracked.
* **macOS:** If Git is not installed, Apple's `git` shim may prompt you to install Xcode Command Line Tools.
* **Network Drives:** If Git reports a *"dubious ownership"* warning on shared studio storage, run the following once in your terminal:
  ```bash
  git config --global --add safe.directory "*"
  ```

## Verification Checklist

1. **Git Init:** Save a new script (e.g., `~/test/shot010/comp_v001.nk`). Verify `.git` and `.gitignore` appear in the folder and the menu status shows `Tracking – last commit HH:MM:SS`.
2. **Manual Save:** Modify a node and press `Ctrl+S` / `Cmd+S` → **nkGit ▸ Commit History…** shows a new timestamped commit. Save again without changes → no duplicate commit is created.
3. **Interval Commit:** Set **Auto-Commit Settings…** to `1` minute, modify a node without saving, and wait ~1 minute → History shows an `[Auto] …` commit (also verifiable via `git -C <script folder> log --oneline`).
4. **Restore Earlier Version:** Select an older commit → **Restore Selected Version…** → verify `<script folder>/Recovered_NK_Versions/comp_v001_<hash>_<timestamp>.nk` is created while your open script remains untouched.
5. **Recover Deleted Script:** With `comp_v01.nk` and `prep_v01.nk` saved at least once, delete `prep_v01.nk` in Explorer/Finder → open **nkGit ▸ Recover Deleted Scripts…** (or use **Browse…** to select the folder) → click **Restore to Script Folder** to bring back the last saved version under the same name.
6. **Missing Git Handling:** Set an invalid `"git_path"` in `~/.nuke/nkgit_settings.json` and save → verify a clear `Git not found` status/message is shown.

## License

MIT License — free for personal and studio pipeline use.
