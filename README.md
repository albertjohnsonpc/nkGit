<div align="center">

<img src="assets/nkGit_logo.svg" alt="nkGit logo" width="140">

# nkGit

**Automatic Git version tracking for Nuke scripts.**
Protect your comp against power loss, crashes and corrupted `.nk` files, with no Git knowledge required.

![Version](https://img.shields.io/badge/version-v1.1.0-blue)
![Nuke](https://img.shields.io/badge/Nuke-13%2B-yellow)
![Python](https://img.shields.io/badge/Python-3-blue)
![Git](https://img.shields.io/badge/requires-Git-orange)
![Platform](https://img.shields.io/badge/platform-Windows%20%7C%20macOS%20%7C%20Linux-lightgrey)
![License](https://img.shields.io/badge/license-MIT-green)

</div>

---

## Overview

`.nk` files are plain-text scripts, which makes them a perfect fit for Git. **nkGit** adds a single compact menu to Nuke and quietly builds a full version history of every script you work on:

- Every save becomes a commit,
- An optional timer saves and commits for you while you work,
- Any earlier version can be pulled back safely,
- A script you accidentally deleted can be brought back from history.

Artists never need to open a terminal. Everything happens from one **nkGit** menu.

> [!IMPORTANT]  
> The code for `nkGit` was generated using `Claude`. Please review and test it thoroughly in a non-production environment before relying on it for critical client or studio work.

## Features

| | |
|---|---|
| **Commit on every save** | Ctrl+S / Cmd+S / *File > Save* stages and commits the script with a timestamp message (`2026-12-08 14:32:10`). |
| **Automatic Git setup** | If the script folder has no repository, nkGit runs `git init` and creates a sensible `.gitignore`. Existing repositories are reused. |
| **Timed auto-commit** | Saves the script and commits on a configurable interval (default **10 min**, range 1–240, or off). Commits are tagged `[Auto]`. |
| **No empty commits** | A commit is only created if the script actually changed. |
| **Commit History** | A lightweight dialog listing date/time, type, message and short hash for every version of the current script. |
| **Safe restore** | Restoring a version writes a *copy* into a `Recovered_NK_Versions` folder inside the script folder. Your working script is never overwritten. |
| **Recover deleted scripts** | Lists scripts (`comp_v01.nk`, `prep_v01.nk`, ...) that are gone from disk but still in Git history, and restores the last saved version under its original name. |
| **Save Now With Message** | Save and commit immediately with your own commit message, e.g. "Final grade before client review". |
| **Live status** | The menu shows whether the script is tracked, when the last commit happened, or if something is wrong (for example Git is missing). |
| **Never blocks the UI** | All Git work runs on a background thread. |
| **Multi-script folders** | Works with many scripts per folder (`comp_v01`, `comp_v02`, `prep_v01`, ...). Only the saved script is committed. |

Supported script types: `.nk`, `.nknc` (Non-Commercial) and `.nkind` (Indie).

## Requirements

- **Nuke 13 or newer** (Python 3, PySide2 or PySide6 — both are handled automatically)
- **Git** installed and available on `PATH` ([git-scm.com](https://git-scm.com/downloads)), or its location set via `git_path` (see [Configuration](#configuration))

nkGit loads in GUI sessions only. Terminal / render sessions (`nuke -t`, farm jobs) are not affected.

## Installation

### Windows (installer)

1. Download and extract the [latest release](https://github.com/albertjohnsonpc/nkGit/releases) zip.
2. Double-click **`install.bat`**.
3. Restart Nuke.

The installer:
- copies the plugin to `%USERPROFILE%\.nuke\nkGit` (replacing an older copy),
- backs up your existing `init.py` as `init.py.bak_<date>_<time>`,
- adds `nuke.pluginAddPath('./nkGit')` to `init.py` (and `import nuke` if missing). Running it twice is safe.

### Manual (Windows / macOS / Linux)

1. Copy the `nkGit` folder into your `.nuke` directory:

   | OS | Location |
   |---|---|
   | Windows | `C:\Users\<you>\.nuke` |
   | macOS / Linux | `~/.nuke` |

2. Add this to `~/.nuke/init.py` (create the file if needed):

   ```python
   import nuke
   nuke.pluginAddPath('./nkGit')
   ```

3. Restart Nuke. An **nkGit** menu appears in the menu bar.

Resulting layout:

```
.nuke/
├── init.py                  <- contains the pluginAddPath line
└── nkGit/
    ├── init.py              <- registers the save hook
    ├── menu.py              <- builds the menu, starts the timer
    ├── nkgit_core.py        <- the plugin
    ├── assets/              <- logo used by the About dialog
    └── README.md
```

### Uninstall

Delete the `nkGit` folder from `.nuke` and remove the `nuke.pluginAddPath('./nkGit')` line from `init.py`. Your version history stays in each script folder's `.git` directory.

## Usage

Just work normally. The first time you save a script, nkGit sets everything up.

### The menu

```
nkGit
├── Status: Tracking - last commit 14:32:10
├── ─────────────
├── Commit History...
├── Recover Deleted Scripts...
├── Save Now With Message...
├── ─────────────
├── Auto-Commit Settings...
├── ─────────────
└── About nkGit...
```

**Status** – click for details: script path, Git version, repository location, last commit, auto-commit state, and the last error if any.

**Commit History...** – shows every version of the current script. Select one and press **Restore Selected Version...** to save a copy of it to
`<script folder>/Recovered_NK_Versions/<script>_<hash>_<timestamp>.nk`.
You can then open the copy straight from the dialog; if your current script has unsaved changes you are asked to save first.

**Recover Deleted Scripts...** – lists scripts that no longer exist on disk but are in Git history. Select one and press **Restore to Script Folder** to get the last saved version back under its original name. Existing files are never overwritten. Use **Browse...** to inspect a different folder.

**Save Now With Message...** – asks for a short description, then saves the script and commits it immediately with that message. Leave it empty to use a timestamp. You get a confirmation with the commit hash, or a note if nothing has changed since the last commit.

**Auto-Commit Settings...** – turn the timer on or off and set the interval in minutes.

**About nkGit...** – shows the logo, the plugin version (**v1.1.0**), a short description, and technical info: Nuke and Git versions, plugin folder, settings file, auto-commit state. **Copy Info** puts these details on the clipboard, handy for bug reports.

### Commit message format

| Source | Message |
|---|---|
| Manual save | `2026-12-08 14:32:10` |
| Save Now With Message | Your message, e.g. `Final grade before client review` |

In **Commit History**, the *Type* column shows **Save** (timestamp), **Auto** (timer) or **Note** (your own message).
| Timed auto-commit | `[Auto] 2026-12-08 14:42:10` |

## How it works

```
 Save (Ctrl+S)                         Timer (every N min)
      │                                       │
      ▼                                       ▼
 onScriptSave callback  ◄──────  nuke.scriptSave() if modified
      │   (fires BEFORE Nuke writes the file)
      ▼
 background thread spawned
      │
      ├─ waits for the main thread  (guarantees the save has finished)
      ├─ waits until file size/mtime are stable
      ├─ repo? ── no ──► git init + .gitignore
      ├─ git add -- <script>
      ├─ git diff --cached --quiet -- <script> ── unchanged ──► stop
      └─ git commit -- <script>   (path-limited)
      │
      ▼
 status cache updated → menu label refreshed on the main thread
```

Key points:

1. **Commit after the save, not before.** Nuke's `onScriptSave` callback runs *before* the file is written. nkGit hands the work to a background thread, which first queues a tiny call onto Nuke's main thread with `nuke.executeInMainThreadWithResult`. That call can only run once the save has completed. A short size/mtime stability check then guards against slow network drives.
2. **Path-limited commits.** nkGit stages and commits only the saved script (plus a newly generated `.gitignore`), so other staged changes in a shared repository are never swept in.
3. **Duplicate protection.** `git diff --cached --quiet` skips the commit when nothing changed. Timed commits additionally compare file size and mtime to avoid touching Git at all when idle.
4. **Safe restore.** Versions are read with `git show <hash>:./<script>` and written to a new file. The working script is never modified.
5. **Deleted script discovery.** Candidates come from `git ls-files --deleted` (deleted on disk, never committed as deleted) and `git log --diff-filter=D` (deletion committed). For each, the newest commit that added or modified it is its last real version.
6. **Never raises in callbacks.** Exceptions inside `onScriptSave` can abort a save, so every callback is wrapped; failures are logged and shown in the status.

## Configuration

Settings live in `~/.nuke/nkgit_settings.json` and are created when you change them in the dialog. Advanced options can be edited by hand:

```json
{
  "auto_commit_enabled": true,
  "interval_minutes": 10,
  "repo_mode": "reuse",
  "git_path": ""
}
```

| Key | Default | Description |
|---|---|---|
| `auto_commit_enabled` | `true` | Enable the timed save + commit. |
| `interval_minutes` | `10` | Interval in minutes (1–240). |
| `repo_mode` | `"reuse"` | `"reuse"`: use an existing repository if the script folder is already inside one, otherwise `git init` in the script folder. `"local"`: always keep a separate repository in the script folder. |
| `git_path` | `""` | Full path to the `git` executable if it is not on Nuke's `PATH`. |

Changes made from the **Auto-Commit Settings** dialog apply immediately. Restart Nuke after editing the file by hand.

## Technical details

| | |
|---|---|
| Language | Python 3 (no third-party dependencies) |
| UI | PySide6 or PySide2, whichever Nuke provides. The logo is loaded from a PNG so no `QtSvg` module is needed |
| Nuke API | `addOnScriptSave`, `addOnScriptLoad`, `scriptSave`, `executeInMainThreadWithResult`, `menu` |
| Git calls | `subprocess` with a clean environment, no console window on Windows, 120 s timeout, stdin closed |
| Threading | One background thread per commit; a lock serialises Git operations. Qt dialogs receive results through queued signals. |
| Commit flags | `--no-verify --no-gpg-sign --quiet` so hooks or signing prompts can never block or hang a save |
| Author identity | Uses your Git `user.name` / `user.email`; falls back to `nkGit` if unset |
| `.gitignore` | Created only for repositories nkGit initialises: ignores `*.autosave`, `*.nk~`, temp/backup files, OS clutter and `Recovered_NK_Versions/` |
| Recovered copies | Excluded from `git status` in existing repositories via a local rule in `.git/info/exclude` (the project's own `.gitignore` is untouched) |
| Environment | `LD_LIBRARY_PATH` / `DYLD_*` are removed for Git calls, since Nuke's bundled libraries can break the system Git |

## Limitations

- Each script file has its own history. *Save As* to a new name (`comp_v02.nk`) starts a new history for that file.
- Only versions that were saved while nkGit was running can be recovered. Unsaved work between two timer ticks is not captured, so keep the interval short if that matters to you.
- Scripts opened from a `Recovered_NK_Versions` folder are deliberately not tracked.
- Nuke's own autosave files are not committed.

## Troubleshooting

| Problem | Fix |
|---|---|
| Status says *Git not found* | Install Git, restart Nuke, or set `git_path` in the settings file. |
| macOS offers to install Command Line Tools | Apple's `git` shim is being triggered. Install Git (for example from git-scm.com or Homebrew) and set `git_path` if needed. |
| *"dubious ownership"* error (network drives) | Run once in a terminal: `git config --global --add safe.directory "*"` |
| Status says *Not tracking - save the script first* | The script is untitled. Use *File > Save As*. |
| Nothing is committed on save | Check **Status** for the last error. Also check that the folder is not named `Recovered_NK_Versions` and that your own `.gitignore` does not ignore `.nk` files. |
| The menu label looks stale | The label refreshes on save and script load; open **Status** for live details. |

Details are also printed to Nuke's Script Editor with the prefix `[nkGit]`.

<!-- ## Versioning

The version is defined once, as `__version__` in `nkgit_core.py`, and is shown in the About dialog and the installer. To release a new version, update it there, in `install.bat` (`VERSION`), and in the version badge above.
-->
## Project structure

```
.
├── README.md
├── assets/
│   └── nkGit_logo.svg           Project logo (used in this README)
├── install.bat                  Windows one-click installer
└── nkGit/                       The plugin folder that goes into .nuke
    ├── init.py                  Registers save/load hooks (GUI sessions only)
    ├── menu.py                  Builds the menu, starts the auto-commit timer
    ├── nkgit_core.py            Git handling, history, restore, recovery, dialogs
    └── assets/
        ├── nkGit_logo.svg       Logo (vector source)
        └── nkGit_logo.png       Logo shown in the About dialog and dialog title bars
```

## Contributing

Issues and pull requests are welcome. When reporting a bug, please include your operating system and the text from **nkGit > About nkGit... > Copy Info** (plugin, Nuke and Git versions), plus the text from **nkGit > Status**.

## License

Released under the [MIT License](LICENSE).
