"""
nkgit_core - nkGit v1.1.0 for Nuke
====================================
Automatic Git version tracking for .nk scripts, to protect work against
sudden power loss and script corruption.

* Commits the .nk file on every save (Ctrl+S / File > Save).
* Optional timed auto-save + commit (default every 10 minutes).
* "Save Now With Message": save and commit immediately with your own commit message.
* Safe restore: old versions are written to a recovery folder inside the
  script folder, the working script is never overwritten.
* Recover deleted scripts (comp_v01.nk, prep_v01.nk, ...) from Git history.
* All Git work runs on a background thread, so Nuke's UI never waits on Git.

Targets Nuke 13+ (Python 3, PySide2 or PySide6).
"""

import json
import os
import re
import shutil
import subprocess
import threading
import time
import traceback
from datetime import datetime

import nuke

try:
    from PySide6 import QtCore, QtGui, QtWidgets
except ImportError:
    try:
        from PySide2 import QtCore, QtGui, QtWidgets
    except ImportError:  # e.g. terminal Nuke
        QtCore = QtGui = QtWidgets = None

__version__ = "1.1.0"
AUTHOR = "Albert Johnson" # shown in the About dialog when set
HOMEPAGE_URL = ""    # shown in the About dialog when set
LICENSE_NAME = "MIT"
ABOUT_DESCRIPTION = (
    "nkGit automatically tracks your Nuke scripts with Git, so a power cut or a corrupted "
    "script never costs you your work.\n\n"
    "Every save is committed, an optional timer saves and commits while you work, any earlier "
    "version can be restored safely into a recovery folder, and scripts you deleted by "
    "accident can be recovered from history.")

MENU_NAME = "nkGit"
ASSETS_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "assets")
LOGO_PNG = os.path.join(ASSETS_DIR, "nkGit_logo.png")   # PNG: no QtSvg dependency in Nuke
SCRIPT_EXTENSIONS = (".nk", ".nknc", ".nkind")
RECOVERY_DIR_NAME = "Recovered_NK_Versions"
SETTINGS_PATH = os.path.join(os.path.expanduser("~"), ".nuke", "nkgit_settings.json")

MIN_INTERVAL, MAX_INTERVAL = 1, 240
DEFAULT_SETTINGS = {
    "auto_commit_enabled": True,
    "interval_minutes": 10,
    # "reuse": if the script folder is already inside a Git repo, use that repo.
    # "local": always keep a separate repo in the script folder itself.
    "repo_mode": "reuse",
    # Optional full path to the git executable if it is not on Nuke's PATH.
    "git_path": "",
}

GITIGNORE_TEXT = """\
# Created by nkGit
# Nuke autosave / backup / temp files
*.autosave
*.nk~
*.nknc~
*.nkind~
*.tmp
*.bak
~*

# OS clutter
.DS_Store
Thumbs.db
desktop.ini

# Safety copies made by "Restore" - not part of the history
Recovered_NK_Versions/
"""


# --------------------------------------------------------------------------
# Errors, logging, settings
# --------------------------------------------------------------------------

class GuardError(Exception):
    pass


class GitUnavailable(GuardError):
    pass


class GitError(GuardError):
    pass


def _log(msg):
    print("[nkGit] {}".format(msg))


def _stamp():
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


def load_settings():
    settings = dict(DEFAULT_SETTINGS)
    try:
        with open(SETTINGS_PATH, "r") as fh:
            settings.update(json.load(fh))
    except (IOError, OSError, ValueError):
        pass
    try:
        minutes = int(settings["interval_minutes"])
    except (TypeError, ValueError):
        minutes = DEFAULT_SETTINGS["interval_minutes"]
    settings["interval_minutes"] = max(MIN_INTERVAL, min(MAX_INTERVAL, minutes))
    settings["auto_commit_enabled"] = bool(settings["auto_commit_enabled"])
    if settings["repo_mode"] not in ("reuse", "local"):
        settings["repo_mode"] = "reuse"
    return settings


def save_settings(settings):
    os.makedirs(os.path.dirname(SETTINGS_PATH), exist_ok=True)
    with open(SETTINGS_PATH, "w") as fh:
        json.dump(settings, fh, indent=2)


# --------------------------------------------------------------------------
# Git plumbing (never call from Nuke's main thread for anything slow)
# --------------------------------------------------------------------------

_NO_WINDOW = {"creationflags": subprocess.CREATE_NO_WINDOW} if os.name == "nt" else {}
_git_lock = threading.Lock()


def _git_exe():
    custom = (load_settings().get("git_path") or "").strip()
    if custom:
        return custom if os.path.isfile(custom) else None
    return shutil.which("git")


def _git_env():
    env = dict(os.environ)
    env["GIT_TERMINAL_PROMPT"] = "0"
    # Nuke's bundled libraries can break the system git on Linux/macOS.
    for var in ("LD_LIBRARY_PATH", "DYLD_LIBRARY_PATH", "DYLD_FRAMEWORK_PATH"):
        env.pop(var, None)
    return env


def _run_git(args, cwd, cfg=None, binary=False, timeout=120):
    exe = _git_exe()
    if not exe:
        raise GitUnavailable(
            "Git was not found. Install Git and make sure it is on your PATH "
            "(or set \"git_path\" in {}).".format(SETTINGS_PATH))
    cmd = [exe] + list(cfg or []) + list(args)
    try:
        proc = subprocess.run(
            cmd, cwd=cwd, stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE, stderr=subprocess.PIPE,
            env=_git_env(), timeout=timeout, **_NO_WINDOW)
    except FileNotFoundError:
        raise GitUnavailable("Git could not be started: {}".format(exe))
    except subprocess.TimeoutExpired:
        raise GitError("Git timed out running: git {}".format(" ".join(args)))
    out = proc.stdout if binary else proc.stdout.decode("utf-8", "replace")
    err = proc.stderr.decode("utf-8", "replace")
    return proc.returncode, out, err


def _explain(err, fallback):
    err = (err or "").strip()
    if "dubious ownership" in err:
        return ("Git refuses this folder (\"dubious ownership\", common on network drives). "
                "Run once in a terminal:\n  git config --global --add safe.directory \"*\"")
    return err or fallback


def _must(args, cwd, cfg=None):
    rc, out, err = _run_git(args, cwd, cfg)
    if rc != 0:
        raise GitError(_explain(err or out, "git {} failed".format(args[0])))
    return out


def _git_version():
    try:
        rc, out, _ = _run_git(["--version"], None, timeout=10)
        return out.strip() if rc == 0 else None
    except GuardError:
        return None


def _find_repo(script_dir):
    """Return the repo root that should hold this script, or None if there is none yet."""
    if load_settings()["repo_mode"] == "local":
        return script_dir if os.path.exists(os.path.join(script_dir, ".git")) else None
    rc, out, err = _run_git(["rev-parse", "--show-toplevel"], script_dir)
    if rc == 0:
        return out.strip()
    if "dubious ownership" in err:
        raise GitError(_explain(err, ""))
    return None


def _identity_cfg(cwd):
    """Fallback author identity so commits never fail on a fresh machine."""
    cfg = []
    for key, default in (("user.name", "nkGit"),
                         ("user.email", "nkgit@localhost")):
        rc, out, _ = _run_git(["config", key], cwd)
        if rc != 0 or not out.strip():
            cfg += ["-c", "{}={}".format(key, default)]
    return cfg


def _write_gitignore(script_dir):
    target = os.path.join(script_dir, ".gitignore")
    if os.path.exists(target):
        return False
    with open(target, "w") as fh:
        fh.write(GITIGNORE_TEXT)
    return True


def _file_sig(path):
    try:
        st = os.stat(path)
        return (st.st_size, st.st_mtime_ns)
    except OSError:
        return None


def _wait_until_stable(path, timeout=15.0):
    """Wait until Nuke has finished writing the file (size/mtime stop changing)."""
    deadline = time.time() + timeout
    last, stable = None, 0
    while time.time() < deadline:
        sig = _file_sig(path)
        if sig is not None and sig == last:
            stable += 1
            if stable >= 2:
                return True
        else:
            stable = 0
        last = sig
        time.sleep(0.25)
    return False


# --------------------------------------------------------------------------
# Script state (cache used by the menu / status; no Git calls on the main thread)
# --------------------------------------------------------------------------

_state = {}          # script path -> dict(repo, hash, when, msg, error, sig)
_next_kind = None    # main-thread only: tags the next onScriptSave ("auto" / "force")
_next_message = None # main-thread only: custom commit message for the next save
_warned_missing = False


def _update_state(path, **kw):
    _state.setdefault(path, {}).update(kw)


def _current_script_path():
    try:
        name = nuke.root().name()
    except Exception:
        return None
    if not name or name == "Root":
        return None
    return os.path.abspath(name)


def _should_track(path):
    if not path or not path.lower().endswith(SCRIPT_EXTENSIONS):
        return False
    return os.path.basename(os.path.dirname(path)) != RECOVERY_DIR_NAME


def _fmt_when(epoch):
    dt = datetime.fromtimestamp(epoch)
    if dt.date() == datetime.now().date():
        return dt.strftime("%H:%M:%S")
    return dt.strftime("%Y-%m-%d %H:%M")


def status_summary():
    """Short, cheap label for the menu. Never runs Git."""
    if not _git_exe():
        return "Status: Git not found - install Git"
    path = _current_script_path()
    if not path:
        return "Status: Not tracking - save the script first"
    if not _should_track(path):
        return "Status: Not tracking (recovery copy)"
    st = _state.get(path, {})
    if st.get("error"):
        return "Status: Error - click for details"
    if st.get("when"):
        return "Status: Tracking - last commit {}".format(_fmt_when(st["when"]))
    if st.get("repo"):
        return "Status: Tracking - no commits yet"
    return "Status: Ready - Git repo is created on save"


def status_details():
    path = _current_script_path()
    settings = load_settings()
    lines = ["Script: {}".format(path or "(not saved yet)")]
    exe = _git_exe()
    lines.append("Git: {}".format(_git_version() or exe) if exe else
                 "Git: NOT FOUND - install Git or set \"git_path\" in\n  {}".format(SETTINGS_PATH))
    st = _state.get(path, {}) if path else {}
    lines.append("Repository: {}".format(st.get("repo") or "(created on next save)"))
    if st.get("when"):
        lines.append("Last commit: {} - {} ({})".format(
            st.get("hash", "?"), st.get("msg", ""), _fmt_when(st["when"])))
    if settings["auto_commit_enabled"]:
        lines.append("Auto-commit: every {} min".format(settings["interval_minutes"]))
    else:
        lines.append("Auto-commit: off")
    if st.get("error"):
        lines.append("\nLast problem:\n{}".format(st["error"]))
    return "\n".join(lines)


# --------------------------------------------------------------------------
# Commit / history / restore (worker-thread safe)
# --------------------------------------------------------------------------

def _commit_script(path, kind, stamp, message=None):
    """Stage + commit one script. Returns dict(status='committed'|'unchanged', ...)."""
    script_dir, name = os.path.dirname(path), os.path.basename(path)
    sig = _file_sig(path)
    if kind == "auto" and sig is not None and _state.get(path, {}).get("sig") == sig:
        return {"status": "unchanged", "sig": sig}

    root = _find_repo(script_dir)
    wrote_ignore = False
    if root is None:
        _must(["init"], script_dir)
        wrote_ignore = _write_gitignore(script_dir)
        root = script_dir

    paths = [name] + ([".gitignore"] if wrote_ignore else [])
    _must(["add", "--"] + paths, script_dir)
    rc, _, err = _run_git(["diff", "--cached", "--quiet", "--"] + paths, script_dir)
    if rc == 0:
        return {"status": "unchanged", "root": root, "sig": sig}
    if rc != 1:
        raise GitError(_explain(err, "git diff failed"))

    message = (message or "").strip() or ("[Auto] {}".format(stamp) if kind == "auto" else stamp)
    _must(["commit", "--quiet", "--no-verify", "--no-gpg-sign", "-m", message, "--"] + paths,
          script_dir, cfg=_identity_cfg(script_dir))
    rc, out, _ = _run_git(["rev-parse", "--short", "HEAD"], script_dir)
    return {"status": "committed", "root": root, "sig": sig, "msg": message,
            "hash": out.strip() if rc == 0 else "?", "when": time.time()}


_TIMESTAMP_RE = re.compile(r"^\d{4}-\d{2}-\d{2} \d{2}:\d{2}:\d{2}$")


def _commit_type(subject):
    if subject.startswith("[Auto]"):
        return "Auto"
    return "Save" if _TIMESTAMP_RE.match(subject) else "Note"


def get_history(path, limit=300):
    """Commits that touched this script, newest first."""
    script_dir, name = os.path.dirname(path), os.path.basename(path)
    if _find_repo(script_dir) is None:
        return []
    rc, out, err = _run_git(
        ["log", "-n{}".format(limit), "--format=%H%x1f%h%x1f%ct%x1f%s", "--", name], script_dir)
    if rc != 0:
        if "does not have any commits" in err or "bad default revision" in err:
            return []
        raise GitError(_explain(err, "git log failed"))
    history = []
    for line in out.splitlines():
        parts = line.split("\x1f")
        if len(parts) != 4:
            continue
        full, short, epoch, subject = parts
        history.append({
            "hash": full, "short": short, "subject": subject,
            "date": datetime.fromtimestamp(int(epoch)).strftime("%Y-%m-%d %H:%M:%S"),
            "type": _commit_type(subject),
        })
    return history


def _exclude_recovery_dir(script_dir):
    """Keep recovered copies out of `git status` in repos we did not create
    (local-only rule in .git/info/exclude; the project's .gitignore is not touched)."""
    try:
        rc, out, _ = _run_git(["rev-parse", "--git-path", "info/exclude"], script_dir)
        if rc != 0:
            return
        exclude = out.strip()
        if not os.path.isabs(exclude):
            exclude = os.path.join(script_dir, exclude)
        rule = RECOVERY_DIR_NAME + "/"
        existing = ""
        if os.path.exists(exclude):
            with open(exclude, "r") as fh:
                existing = fh.read()
        if rule in existing.splitlines():
            return
        os.makedirs(os.path.dirname(exclude), exist_ok=True)
        with open(exclude, "a") as fh:
            fh.write(("" if existing.endswith("\n") or not existing else "\n") + rule + "\n")
    except Exception:
        pass  # purely cosmetic; never block a restore


def restore_commit(path, commit_hash):
    """
    Write the version of `path` from `commit_hash` into
    <script folder>/Recovered_NK_Versions/<name>_<hash>_<timestamp>.nk
    The working script is never touched. Returns the recovered file's path.
    """
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit_hash or ""):
        raise GuardError("Invalid commit id.")
    script_dir, name = os.path.dirname(path), os.path.basename(path)
    if _find_repo(script_dir) is None:
        raise GitError("No Git history exists for this script yet.")

    rc, data, err = _run_git(["show", "{}:./{}".format(commit_hash, name)],
                             script_dir, binary=True)
    if rc != 0:
        raise GitError(_explain(err, "Could not read that version from Git."))

    stem, ext = os.path.splitext(name)
    filename = "{}_{}_{}{}".format(stem, commit_hash[:7],
                                   datetime.now().strftime("%Y%m%d_%H%M%S"), ext)
    folder = os.path.join(script_dir, RECOVERY_DIR_NAME)
    try:
        os.makedirs(folder, exist_ok=True)
        target = os.path.join(folder, filename)
        with open(target, "wb") as fh:
            fh.write(data)
    except OSError as exc:
        raise GuardError("Could not write the recovered file: {}".format(exc))
    _exclude_recovery_dir(script_dir)
    return target


def _is_script_name(name):
    return bool(name) and name == os.path.basename(name) and name.lower().endswith(SCRIPT_EXTENSIONS)


def find_deleted_scripts(script_dir):
    """
    Scripts in `script_dir` that Git has a history for but that no longer exist on disk
    (deleted in Explorer/Finder, or deleted and committed). Newest first.
    Each entry: name, hash, short, when (epoch), subject of the last commit that had it.
    """
    if _find_repo(script_dir) is None:
        return []
    cfg = ["-c", "core.quotepath=off"]
    names = set()
    # 1) tracked files that are missing from disk (the usual "I deleted it" case)
    rc, out, _ = _run_git(["ls-files", "--deleted", "--", "."], script_dir, cfg=cfg)
    if rc == 0:
        names.update(out.splitlines())
    # 2) files whose deletion was committed (e.g. by `git add -A` / other tools)
    rc, out, _ = _run_git(["log", "--diff-filter=D", "--name-only", "--relative",
                           "--format=", "--", "."], script_dir, cfg=cfg)
    if rc == 0:
        names.update(line for line in out.splitlines() if line.strip())

    found = []
    for name in sorted(names):
        if not _is_script_name(name) or os.path.exists(os.path.join(script_dir, name)):
            continue
        # newest commit in which the file was added/modified = its last real version
        rc, out, _ = _run_git(["log", "--diff-filter=ACMRT", "--format=%H%x1f%h%x1f%ct%x1f%s",
                               "--", name], script_dir, cfg=cfg)
        lines = out.splitlines() if rc == 0 else []
        parts = lines[0].split("\x1f") if lines else []
        if len(parts) == 4:
            found.append({"name": name, "hash": parts[0], "short": parts[1],
                          "when": int(parts[2]), "subject": parts[3]})
    found.sort(key=lambda e: e["when"], reverse=True)
    return found


def restore_deleted_script(script_dir, name, commit_hash):
    """Bring a deleted script back under its original name. Never overwrites a file."""
    if not re.fullmatch(r"[0-9a-f]{7,40}", commit_hash or "") or not _is_script_name(name):
        raise GuardError("Invalid script or commit.")
    target = os.path.join(script_dir, name)
    if os.path.exists(target):
        raise GuardError("{} already exists - nkGit never overwrites existing scripts.".format(name))
    rc, data, err = _run_git(["show", "{}:./{}".format(commit_hash, name)],
                             script_dir, binary=True)
    if rc != 0:
        raise GitError(_explain(err, "Could not read that version from Git."))
    try:
        with open(target, "xb") as fh:      # "x": fail instead of overwrite
            fh.write(data)
    except FileExistsError:
        raise GuardError("{} already exists - nkGit never overwrites existing scripts.".format(name))
    except OSError as exc:
        raise GuardError("Could not write {}: {}".format(name, exc))
    return target


# --------------------------------------------------------------------------
# Background scheduling
# --------------------------------------------------------------------------

def _spawn(fn, *args):
    threading.Thread(target=fn, args=args, daemon=True, name="nkGit").start()


def _popup(msg):
    nuke.executeInMainThread(nuke.message, args=(msg,))


def _refresh_menu():
    nuke.executeInMainThread(build_menu)


def _schedule_commit(kind, message=None):
    _spawn(_commit_job, kind, _stamp(), message)


def _commit_job(kind, stamp, message=None):
    global _warned_missing
    path = None
    try:
        # Queued on Nuke's main thread, so it only runs after the save has finished.
        path = nuke.executeInMainThreadWithResult(_current_script_path)
        if not _should_track(path):
            _refresh_menu()
            return
        _wait_until_stable(path)
        with _git_lock:
            result = _commit_script(path, kind, stamp, message)

        _update_state(path, error=None, sig=result.get("sig"))
        if result.get("root"):
            _update_state(path, repo=result["root"])
        if result["status"] == "committed":
            _update_state(path, hash=result["hash"], when=result["when"], msg=result["msg"])
            _log("Committed {} ({})".format(os.path.basename(path), result["hash"]))
        _refresh_menu()
        if kind == "force":
            if result["status"] == "committed":
                _popup("Committed {} as {}.".format(os.path.basename(path), result["hash"]))
            else:
                _popup("Nothing to commit - no changes since the last commit.")
    except GitUnavailable as exc:
        if path:
            _update_state(path, error=str(exc))
        _log(str(exc))
        _refresh_menu()
        if not _warned_missing or kind == "force":
            _warned_missing = True
            _popup("nkGit: {}".format(exc))
    except Exception as exc:  # never let a worker die silently
        if path:
            _update_state(path, error=str(exc))
        _log("Commit failed: {}\n{}".format(exc, traceback.format_exc()))
        _refresh_menu()
        if kind == "force":
            _popup("nkGit: commit failed.\n\n{}".format(exc))


def refresh_status_async():
    """Look up existing repo / last commit for the current script (background)."""
    def job():
        path = None
        try:
            path = nuke.executeInMainThreadWithResult(_current_script_path)
            if not _should_track(path):
                return
            with _git_lock:
                root = _find_repo(os.path.dirname(path))
                info = {"repo": root, "error": None}
                if root:
                    rc, out, _ = _run_git(
                        ["log", "-1", "--format=%h%x1f%ct%x1f%s", "--", os.path.basename(path)],
                        os.path.dirname(path))
                    parts = out.strip().split("\x1f") if rc == 0 else []
                    if len(parts) == 3:
                        info.update(hash=parts[0], when=int(parts[1]), msg=parts[2])
            _update_state(path, **info)
        except GuardError as exc:
            if path:
                _update_state(path, error=str(exc))
        except Exception:
            _log(traceback.format_exc())
        finally:
            _refresh_menu()
    _spawn(job)


# --------------------------------------------------------------------------
# Nuke callbacks and timer
# --------------------------------------------------------------------------

def _on_script_save():
    """onScriptSave runs BEFORE the file is written, so the commit happens on a
    background thread after the save completes. Must never raise (would abort the save)."""
    global _next_kind, _next_message
    kind, _next_kind = (_next_kind or "save"), None
    message, _next_message = _next_message, None
    try:
        _schedule_commit(kind, message)
    except Exception:
        _log(traceback.format_exc())


def _on_script_load():
    try:
        refresh_status_async()
    except Exception:
        _log(traceback.format_exc())


_hooks_installed = False


def install_hooks():
    """Register save/load callbacks (GUI sessions only, so render farms are untouched)."""
    global _hooks_installed
    if _hooks_installed or not nuke.GUI:
        return
    nuke.addOnScriptSave(_on_script_save)
    nuke.addOnScriptLoad(_on_script_load)
    _hooks_installed = True


_timer = None


def _on_timer():
    global _next_kind
    try:
        if nuke.executing():
            return
        path = _current_script_path()
        if not _should_track(path):
            return
        if nuke.root().modified():
            _next_kind = "auto"
            try:
                nuke.scriptSave()          # fires onScriptSave -> background commit
            finally:
                _next_kind = None
        else:
            _schedule_commit("auto")       # catch edits made outside this session
    except Exception:
        _log(traceback.format_exc())


def stop_timer():
    global _timer
    if _timer is not None:
        _timer.stop()
        _timer = None


def start_timer():
    """(Re)start the auto-commit timer from the saved settings."""
    global _timer
    stop_timer()
    settings = load_settings()
    if QtCore is None or not nuke.GUI or not settings["auto_commit_enabled"]:
        return
    _timer = QtCore.QTimer()
    _timer.setInterval(settings["interval_minutes"] * 60 * 1000)
    _timer.timeout.connect(_on_timer)
    _timer.start()


# --------------------------------------------------------------------------
# Menu actions
# --------------------------------------------------------------------------

def build_menu():
    """(Re)build the single top-level menu. Safe to call repeatedly."""
    if not nuke.GUI:
        return
    menu = nuke.menu("Nuke").addMenu(MENU_NAME)
    try:
        menu.clearMenu()
    except Exception:
        pass
    menu.addCommand(status_summary(), show_status)
    menu.addSeparator()
    menu.addCommand("Commit History...", show_history)
    menu.addCommand("Recover Deleted Scripts...", show_recover)
    menu.addCommand("Save Now With Message...", save_with_message)
    menu.addSeparator()
    menu.addCommand("Auto-Commit Settings...", show_settings)
    menu.addSeparator()
    menu.addCommand("About nkGit...", show_about)


def show_status():
    nuke.message(status_details())


def _ask_commit_message():
    """Ask for a commit message. Returns the text ('' = use a timestamp) or None if cancelled."""
    if QtWidgets is None:
        return nuke.getInput("Commit message (leave empty for a timestamp):", "")
    dialog = SaveMessageDialog(_main_window())
    if _exec(dialog) != QtWidgets.QDialog.Accepted:
        return None
    return dialog.message()


def save_with_message():
    """Save the script right now and commit it with a custom message."""
    global _next_kind, _next_message
    path = _current_script_path()
    if not path:
        nuke.message("Save the script once first (File > Save As), then nkGit can track it.")
        return
    if not _should_track(path):
        nuke.message("This script is a recovery copy and is not tracked.\n"
                     "Use Save As to put it in a project folder first.")
        return
    if nuke.executing():
        nuke.message("Nuke is rendering - try again when it has finished.")
        return
    message = _ask_commit_message()
    if message is None:
        return
    _next_kind, _next_message = "force", message
    try:
        nuke.scriptSave()          # fires onScriptSave -> background commit with this message
    except Exception as exc:
        nuke.message("Could not save the script:\n{}".format(exc))
    finally:
        _next_kind, _next_message = None, None


def about_info(git_version=None):
    """Plain-text technical info (shown in the About dialog and copyable for bug reports)."""
    settings = load_settings()
    lines = [
        "nkGit v{}".format(__version__),
        "Nuke: {}".format(getattr(nuke, "NUKE_VERSION_STRING", "unknown")),
        "Git: {}".format(git_version or "not found"),
        "Plugin folder: {}".format(os.path.dirname(os.path.abspath(__file__))),
        "Settings file: {}".format(SETTINGS_PATH),
        "Auto-commit: {}".format(
            "every {} min".format(settings["interval_minutes"])
            if settings["auto_commit_enabled"] else "off"),
        "Repository mode: {}".format(settings["repo_mode"]),
    ]
    return "\n".join(lines)


def show_about():
    if QtWidgets is None:
        nuke.message("{}\n\n{}".format(ABOUT_DESCRIPTION, about_info(_git_version())))
        return
    _exec(AboutDialog(_main_window()))


def show_settings():
    if QtWidgets is None:
        nuke.message("Qt is not available in this session.")
        return
    if _exec(SettingsDialog(_main_window())) == QtWidgets.QDialog.Accepted:
        build_menu()


_history_dlg = None


def show_history():
    global _history_dlg
    if QtWidgets is None:
        nuke.message("Qt is not available in this session.")
        return
    path = _current_script_path()
    if not path:
        nuke.message("Save the script first - there is no history yet.")
        return
    if not _should_track(path):
        nuke.message("This script is a recovery copy and is not tracked.")
        return
    try:
        if _history_dlg is not None:
            _history_dlg.close()
    except RuntimeError:
        pass
    _history_dlg = HistoryDialog(path, _main_window())
    _history_dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    _history_dlg.show()


_recover_dlg = None


def show_recover():
    global _recover_dlg
    if QtWidgets is None:
        nuke.message("Qt is not available in this session.")
        return
    path = _current_script_path()
    folder = os.path.dirname(path) if path else None
    if folder and os.path.basename(folder) == RECOVERY_DIR_NAME:
        folder = os.path.dirname(folder)
    try:
        if _recover_dlg is not None:
            _recover_dlg.close()
    except RuntimeError:
        pass
    _recover_dlg = RecoverDialog(folder, _main_window())
    _recover_dlg.setAttribute(QtCore.Qt.WA_DeleteOnClose)
    _recover_dlg.show()


def open_in_nuke(path):
    """Open a recovered script, protecting any unsaved work in the current session."""
    if nuke.root().modified():
        box = QtWidgets.QMessageBox(_main_window())
        box.setIcon(QtWidgets.QMessageBox.Question)
        box.setWindowTitle("Open Recovered Script")
        box.setText("The current script has unsaved changes.")
        box.setInformativeText("Opening the recovered script replaces it in this Nuke session.")
        save_btn = box.addButton("Save Current First", QtWidgets.QMessageBox.AcceptRole)
        box.addButton("Open Without Saving", QtWidgets.QMessageBox.DestructiveRole)
        cancel_btn = box.addButton("Cancel", QtWidgets.QMessageBox.RejectRole)
        _exec(box)
        clicked = box.clickedButton()
        if clicked is None or clicked == cancel_btn:
            return
        if clicked == save_btn:
            if _current_script_path():
                nuke.scriptSave()
            else:
                nuke.scriptSaveAs()
            if nuke.root().modified():      # save was cancelled
                return
    nuke.scriptOpen(path)


# --------------------------------------------------------------------------
# Qt UI
# --------------------------------------------------------------------------

def _exec(dialog):
    runner = getattr(dialog, "exec", None) or dialog.exec_
    return runner()


def _main_window():
    if QtWidgets is None:
        return None
    app = QtWidgets.QApplication.instance()
    if app is None:
        return None
    for widget in app.topLevelWidgets():
        if isinstance(widget, QtWidgets.QMainWindow) and widget.isVisible():
            return widget
    return app.activeWindow()


if QtWidgets is not None:

    _active_calls = set()

    def _logo_pixmap(size=None):
        """The nkGit logo as a QPixmap (None if the asset is missing)."""
        pixmap = QtGui.QPixmap(LOGO_PNG)
        if pixmap.isNull():
            return None
        if size:
            pixmap = pixmap.scaled(size, size, QtCore.Qt.KeepAspectRatio,
                                   QtCore.Qt.SmoothTransformation)
        return pixmap

    class _BaseDialog(QtWidgets.QDialog):
        """All nkGit dialogs share the logo as their window icon."""

        def __init__(self, parent=None):
            super().__init__(parent)
            logo = _logo_pixmap()
            if logo is not None:
                self.setWindowIcon(QtGui.QIcon(logo))

    class _Async(QtCore.QObject):
        """Run fn() on a worker thread; deliver (result, error) on the main thread."""
        done = QtCore.Signal(object, object)

        def __init__(self, fn):
            super().__init__()
            self._fn = fn

        def start(self):
            _active_calls.add(self)
            threading.Thread(target=self._run, daemon=True).start()

        def _run(self):
            try:
                result, error = self._fn(), None
            except Exception as exc:
                result, error = None, exc
            self.done.emit(result, error)
            _active_calls.discard(self)

    class SettingsDialog(_BaseDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("nkGit - Auto-Commit Settings")
            settings = load_settings()

            self._enabled = QtWidgets.QCheckBox("Save and commit automatically on a timer")
            self._enabled.setChecked(settings["auto_commit_enabled"])
            self._minutes = QtWidgets.QSpinBox()
            self._minutes.setRange(MIN_INTERVAL, MAX_INTERVAL)
            self._minutes.setSuffix(" min")
            self._minutes.setValue(settings["interval_minutes"])
            self._minutes.setEnabled(settings["auto_commit_enabled"])
            self._enabled.toggled.connect(self._minutes.setEnabled)

            hint = QtWidgets.QLabel(
                "Saves normally always create a commit. The timer also saves your script\n"
                "and commits only when something has changed.")
            hint.setWordWrap(True)

            form = QtWidgets.QFormLayout()
            form.addRow(self._enabled)
            form.addRow("Interval:", self._minutes)

            buttons = QtWidgets.QDialogButtonBox(
                QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
            buttons.accepted.connect(self._apply)
            buttons.rejected.connect(self.reject)

            layout = QtWidgets.QVBoxLayout(self)
            layout.addLayout(form)
            layout.addWidget(hint)
            layout.addWidget(buttons)

        def _apply(self):
            settings = load_settings()
            settings["auto_commit_enabled"] = self._enabled.isChecked()
            settings["interval_minutes"] = self._minutes.value()
            try:
                save_settings(settings)
            except OSError as exc:
                QtWidgets.QMessageBox.warning(self, "nkGit", "Could not save settings:\n{}".format(exc))
                return
            start_timer()
            self.accept()

    class HistoryDialog(_BaseDialog):
        def __init__(self, path, parent=None):
            super().__init__(parent)
            self._path = path
            self._call = None
            self.setWindowTitle("Commit History - {}".format(os.path.basename(path)))
            self.resize(740, 420)

            self._info = QtWidgets.QLabel("Loading history...")
            self._table = QtWidgets.QTableWidget(0, 4)
            self._table.setHorizontalHeaderLabels(["Date / Time", "Type", "Message", "Commit"])
            self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self._table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
            self._table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            self._table.verticalHeader().setVisible(False)
            self._table.horizontalHeader().setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
            self._table.itemSelectionChanged.connect(self._update_buttons)
            self._table.itemDoubleClicked.connect(lambda *_: self._restore())

            note = QtWidgets.QLabel(
                "Restoring never overwrites your current script - the selected version is "
                "saved as a copy in a \"{}\" folder inside your script folder.".format(RECOVERY_DIR_NAME))
            note.setWordWrap(True)

            self._restore_btn = QtWidgets.QPushButton("Restore Selected Version...")
            self._restore_btn.setEnabled(False)
            self._restore_btn.clicked.connect(self._restore)
            refresh_btn = QtWidgets.QPushButton("Refresh")
            refresh_btn.clicked.connect(self._load)
            close_btn = QtWidgets.QPushButton("Close")
            close_btn.clicked.connect(self.close)

            row = QtWidgets.QHBoxLayout()
            row.addWidget(self._restore_btn)
            row.addStretch(1)
            row.addWidget(refresh_btn)
            row.addWidget(close_btn)

            layout = QtWidgets.QVBoxLayout(self)
            layout.addWidget(self._info)
            layout.addWidget(self._table)
            layout.addWidget(note)
            layout.addLayout(row)
            self._load()

        def _load(self):
            self._info.setText("Loading history...")
            self._call = _Async(lambda: get_history(self._path))
            self._call.done.connect(self._loaded)
            self._call.start()

        def _loaded(self, history, error):
            self._table.setRowCount(0)
            if error is not None:
                self._info.setText("Could not read history: {}".format(error))
                return
            if not history:
                self._info.setText("No commits yet - save the script to create the first one.")
                return
            self._info.setText("{} version(s) of {}".format(len(history), os.path.basename(self._path)))
            self._table.setRowCount(len(history))
            for row, entry in enumerate(history):
                values = [entry["date"], entry["type"], entry["subject"], entry["short"]]
                for col, value in enumerate(values):
                    item = QtWidgets.QTableWidgetItem(value)
                    item.setData(QtCore.Qt.UserRole, entry["hash"])
                    self._table.setItem(row, col, item)
            self._table.resizeColumnToContents(0)
            self._table.selectRow(0)

        def _update_buttons(self):
            self._restore_btn.setEnabled(self._table.currentRow() >= 0)

        def _restore(self):
            row = self._table.currentRow()
            if row < 0:
                return
            commit = self._table.item(row, 0).data(QtCore.Qt.UserRole)
            self._restore_btn.setEnabled(False)
            self._call = _Async(lambda: restore_commit(self._path, commit))
            self._call.done.connect(self._restored)
            self._call.start()

        def _restored(self, recovered, error):
            self._update_buttons()
            if error is not None:
                QtWidgets.QMessageBox.warning(self, "nkGit", "Restore failed:\n{}".format(error))
                return
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Information)
            box.setWindowTitle("Version Restored")
            box.setText("Saved a copy of that version to:")
            box.setInformativeText("{}\n\nYour current script was not changed.".format(recovered))
            open_btn = box.addButton("Open in Nuke", QtWidgets.QMessageBox.AcceptRole)
            folder_btn = box.addButton("Show Folder", QtWidgets.QMessageBox.ActionRole)
            box.addButton("Close", QtWidgets.QMessageBox.RejectRole)
            _exec(box)
            clicked = box.clickedButton()
            if clicked == open_btn:
                try:
                    open_in_nuke(recovered)
                except Exception as exc:
                    QtWidgets.QMessageBox.warning(self, "nkGit", "Could not open it:\n{}".format(exc))
            elif clicked == folder_btn:
                QtGui.QDesktopServices.openUrl(
                    QtCore.QUrl.fromLocalFile(os.path.dirname(recovered)))

    class RecoverDialog(_BaseDialog):
        """Lists scripts that are gone from disk but still in Git, and restores them."""

        def __init__(self, folder, parent=None):
            super().__init__(parent)
            self._folder = os.path.abspath(folder) if folder else ""
            self._call = None
            self.setWindowTitle("Recover Deleted Scripts")
            self.resize(700, 400)

            self._folder_edit = QtWidgets.QLineEdit(self._folder)
            self._folder_edit.setReadOnly(True)
            browse_btn = QtWidgets.QPushButton("Browse...")
            browse_btn.clicked.connect(self._browse)
            folder_row = QtWidgets.QHBoxLayout()
            folder_row.addWidget(QtWidgets.QLabel("Script folder:"))
            folder_row.addWidget(self._folder_edit, 1)
            folder_row.addWidget(browse_btn)

            self._info = QtWidgets.QLabel("")
            self._table = QtWidgets.QTableWidget(0, 3)
            self._table.setHorizontalHeaderLabels(["Script", "Last saved version", "Commit"])
            self._table.setSelectionBehavior(QtWidgets.QAbstractItemView.SelectRows)
            self._table.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
            self._table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
            self._table.verticalHeader().setVisible(False)
            self._table.horizontalHeader().setSectionResizeMode(0, QtWidgets.QHeaderView.Stretch)
            self._table.itemSelectionChanged.connect(self._update_buttons)
            self._table.itemDoubleClicked.connect(lambda *_: self._restore())

            note = QtWidgets.QLabel(
                "Restores the last saved version of the script under its original name, in the "
                "folder above. An existing file is never overwritten. Only versions that were "
                "saved while nkGit was active can be recovered.")
            note.setWordWrap(True)

            self._restore_btn = QtWidgets.QPushButton("Restore to Script Folder")
            self._restore_btn.setEnabled(False)
            self._restore_btn.clicked.connect(self._restore)
            refresh_btn = QtWidgets.QPushButton("Refresh")
            refresh_btn.clicked.connect(self._load)
            close_btn = QtWidgets.QPushButton("Close")
            close_btn.clicked.connect(self.close)
            buttons = QtWidgets.QHBoxLayout()
            buttons.addWidget(self._restore_btn)
            buttons.addStretch(1)
            buttons.addWidget(refresh_btn)
            buttons.addWidget(close_btn)

            layout = QtWidgets.QVBoxLayout(self)
            layout.addLayout(folder_row)
            layout.addWidget(self._info)
            layout.addWidget(self._table)
            layout.addWidget(note)
            layout.addLayout(buttons)
            self._load()

        def _browse(self):
            start = self._folder or os.path.expanduser("~")
            chosen = QtWidgets.QFileDialog.getExistingDirectory(self, "Choose script folder", start)
            if chosen:
                self._folder = os.path.abspath(chosen)
                self._folder_edit.setText(self._folder)
                self._load()

        def _load(self):
            self._table.setRowCount(0)
            if not self._folder:
                self._info.setText("Choose the folder your scripts live in.")
                return
            self._info.setText("Searching Git history...")
            folder = self._folder
            self._call = _Async(lambda: find_deleted_scripts(folder))
            self._call.done.connect(self._loaded)
            self._call.start()

        def _loaded(self, found, error):
            self._table.setRowCount(0)
            if error is not None:
                self._info.setText("Could not search history: {}".format(error))
                return
            if not found:
                self._info.setText("No deleted scripts found in this folder.")
                return
            self._info.setText("{} deleted script(s) can be recovered.".format(len(found)))
            self._table.setRowCount(len(found))
            for row, entry in enumerate(found):
                saved = datetime.fromtimestamp(entry["when"]).strftime("%Y-%m-%d %H:%M:%S")
                for col, value in enumerate([entry["name"], saved, entry["short"]]):
                    item = QtWidgets.QTableWidgetItem(value)
                    item.setData(QtCore.Qt.UserRole, entry["hash"])
                    self._table.setItem(row, col, item)
            self._table.resizeColumnToContents(1)
            self._table.selectRow(0)

        def _update_buttons(self):
            self._restore_btn.setEnabled(self._table.currentRow() >= 0)

        def _restore(self):
            row = self._table.currentRow()
            if row < 0:
                return
            name = self._table.item(row, 0).text()
            commit = self._table.item(row, 0).data(QtCore.Qt.UserRole)
            folder = self._folder
            self._restore_btn.setEnabled(False)
            self._call = _Async(lambda: restore_deleted_script(folder, name, commit))
            self._call.done.connect(self._restored)
            self._call.start()

        def _restored(self, restored, error):
            self._update_buttons()
            if error is not None:
                QtWidgets.QMessageBox.warning(self, "nkGit", "Restore failed:\n{}".format(error))
                self._load()
                return
            box = QtWidgets.QMessageBox(self)
            box.setIcon(QtWidgets.QMessageBox.Information)
            box.setWindowTitle("Script Restored")
            box.setText("Restored:")
            box.setInformativeText(restored)
            open_btn = box.addButton("Open in Nuke", QtWidgets.QMessageBox.AcceptRole)
            box.addButton("Close", QtWidgets.QMessageBox.RejectRole)
            _exec(box)
            self._load()
            if box.clickedButton() == open_btn:
                try:
                    open_in_nuke(restored)
                except Exception as exc:
                    QtWidgets.QMessageBox.warning(self, "nkGit", "Could not open it:\n{}".format(exc))

    class AboutDialog(_BaseDialog):
        def __init__(self, parent=None):
            super().__init__(parent)
            self._call = None
            self.setWindowTitle("About nkGit")
            self.setMinimumWidth(480)

            title = QtWidgets.QLabel("<span style='font-size:22pt; font-weight:600;'>nkGit</span>")
            version = QtWidgets.QLabel("Version v{}".format(__version__))
            tagline = QtWidgets.QLabel("Git version tracking for Nuke scripts")
            logo = _logo_pixmap(104)
            logo_label = None
            if logo is not None:
                logo_label = QtWidgets.QLabel()
                logo_label.setPixmap(logo)
                logo_label.setFixedSize(104, 104)
            description = QtWidgets.QLabel(ABOUT_DESCRIPTION)
            description.setWordWrap(True)

            self._details = QtWidgets.QLabel(about_info("checking..."))
            self._details.setTextInteractionFlags(QtCore.Qt.TextSelectableByMouse)
            self._details.setWordWrap(True)
            box = QtWidgets.QFrame()
            box.setFrameShape(QtWidgets.QFrame.StyledPanel)
            box_layout = QtWidgets.QVBoxLayout(box)
            box_layout.addWidget(self._details)

            extra = []
            if AUTHOR:
                extra.append("Author: {}".format(AUTHOR))
            if HOMEPAGE_URL:
                extra.append("<a href=\"{0}\">{0}</a>".format(HOMEPAGE_URL))
            extra.append("License: {}".format(LICENSE_NAME))
            footer = QtWidgets.QLabel("<br>".join(extra))
            footer.setOpenExternalLinks(True)

            copy_btn = QtWidgets.QPushButton("Copy Info")
            copy_btn.setToolTip("Copy the details above to the clipboard (handy for bug reports)")
            copy_btn.clicked.connect(self._copy)
            close_btn = QtWidgets.QPushButton("Close")
            close_btn.setDefault(True)
            close_btn.clicked.connect(self.accept)
            row = QtWidgets.QHBoxLayout()
            row.addWidget(copy_btn)
            row.addStretch(1)
            row.addWidget(close_btn)

            heading = QtWidgets.QVBoxLayout()
            heading.addStretch(1)
            heading.addWidget(title)
            heading.addWidget(version)
            heading.addWidget(tagline)
            heading.addStretch(1)
            header = QtWidgets.QHBoxLayout()
            if logo_label is not None:
                header.addWidget(logo_label)
                header.addSpacing(8)
            header.addLayout(heading, 1)

            layout = QtWidgets.QVBoxLayout(self)
            layout.addLayout(header)
            layout.addSpacing(8)
            layout.addWidget(description)
            layout.addSpacing(8)
            layout.addWidget(box)
            layout.addWidget(footer)
            layout.addLayout(row)

            self._call = _Async(_git_version)
            self._call.done.connect(self._git_ready)
            self._call.start()

        def _git_ready(self, version, error):
            self._details.setText(about_info(None if error else version))

        def _copy(self):
            QtWidgets.QApplication.clipboard().setText(self._details.text())

    class SaveMessageDialog(_BaseDialog):
        """Small prompt for a custom commit message."""

        def __init__(self, parent=None):
            super().__init__(parent)
            self.setWindowTitle("Save Now With Message")
            self.setMinimumWidth(420)

            label = QtWidgets.QLabel("Describe this version:")
            self._text = QtWidgets.QPlainTextEdit()
            self._text.setPlaceholderText("e.g. Final grade before client review")
            self._text.setFixedHeight(80)
            hint = QtWidgets.QLabel(
                "The script is saved and committed right away. "
                "Leave the message empty to use a timestamp.")
            hint.setWordWrap(True)

            buttons = QtWidgets.QDialogButtonBox(
                QtWidgets.QDialogButtonBox.Ok | QtWidgets.QDialogButtonBox.Cancel)
            buttons.button(QtWidgets.QDialogButtonBox.Ok).setText("Save && Commit")
            buttons.accepted.connect(self.accept)
            buttons.rejected.connect(self.reject)

            layout = QtWidgets.QVBoxLayout(self)
            layout.addWidget(label)
            layout.addWidget(self._text)
            layout.addWidget(hint)
            layout.addWidget(buttons)
            self._text.setFocus()

        def message(self):
            return self._text.toPlainText().strip()
