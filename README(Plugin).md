# nkGit v1.1.0 – Git version tracking for Nuke scripts

Requires Nuke 13+ (Python 3, PySide2/PySide6) and Git on PATH.

## Install
1. Copy this whole `nkGit` folder into your `.nuke` folder
   (Windows: `C:\Users\<you>\.nuke`, macOS/Linux: `~/.nuke`).
2. Open (or create) `~/.nuke/init.py` and add these lines:
   ```python
   import nuke
   nuke.pluginAddPath('./nkGit')
   ```
3. Restart Nuke. A **nkGit** menu appears in the menu bar.

Result:
```
.nuke/
  init.py              <- contains the pluginAddPath line
  nkGit/
    init.py  menu.py  nkgit_core.py  assets/  README.md
```

## Verify
1. **Git init:** save a new script, e.g. `~/test/shot010/comp_v001.nk`. The folder now contains
   `.git` and `.gitignore`, and the menu status reads "Tracking – last commit HH:MM:SS".
2. **Manual save:** change a node, press Ctrl+S → *nkGit ▸ Commit History…* shows a new
   timestamped commit. Press Ctrl+S again without changes → no new commit.
3. **Interval commit:** *Auto-Commit Settings…* → 1 min. Change a node, don't save, wait ~1 min.
   History shows an `[Auto] …` commit (check also: `git -C <script folder> log --oneline`).
4. **Restore:** select an old commit → *Restore Selected Version…*. A copy appears in
   `<script folder>/Recovered_NK_Versions/comp_v001_<hash>_<timestamp>.nk`;
   your open script is untouched. Choose *Open in Nuke* if wanted.
5. **Recover deleted script:** with `comp_v01.nk` and `prep_v01.nk` saved at least once, delete
   `prep_v01.nk` in Explorer. *nkGit ▸ Recover Deleted Scripts…* lists it; *Restore to Script Folder*
   brings back the last saved version under the same name. (Works from any open script, or use
   *Browse…* to pick the folder.)
6. **No Git:** put a bogus `"git_path"` in the settings file, save → clear "Git not found" message.

## Settings file – `~/.nuke/nkgit_settings.json`
| key | default | meaning |
|---|---|---|
| `auto_commit_enabled` | `true` | timed save + commit |
| `interval_minutes` | `10` | 1–240 |
| `repo_mode` | `"reuse"` | `"reuse"`: use an existing parent repo if there is one, else `git init` in the script folder. `"local"`: always a separate repo in the script folder |
| `git_path` | `""` | full path to git if it is not on Nuke's PATH |

## Behaviour notes
- Only the script itself (and a new `.gitignore`) is committed; other files and other staged
  changes in the repo are never touched.
- Commits skip hooks and signing (`--no-verify --no-gpg-sign`) so they can't block or hang.
- `onScriptSave` fires *before* Nuke writes the file, so commits run on a background thread
  after the write finishes. The UI never waits on Git.
- Scripts inside a `Recovered_NK_Versions` folder are never tracked.
- Each script file has its own history; Save As to a new name starts a new history.
- Timed commits are skipped while Nuke is rendering or the script is unsaved (no surprise dialogs).
- macOS: if Git isn't installed, Apple's `git` shim may offer to install Command Line Tools.
- Network drives: if Git reports "dubious ownership", run
  `git config --global --add safe.directory "*"` once.
