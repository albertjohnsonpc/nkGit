# nkGit v1.1.0 – Save Now With Message

This update replaces **Force Commit Now** with **Save Now With Message...**, so you can label important versions of your comp in your own words.

## What's new

### Save Now With Message...
Press it, type a short description, and nkGit saves your script and commits it immediately with that message, for example:

> Final grade before client review

- Leave the message empty and it uses a timestamp, exactly like the old Force Commit Now.
- Cancel and nothing is saved or committed.
- Multi-line messages are supported. The first line becomes the commit subject.
- You get a confirmation with the commit hash, or a "Nothing to commit" note if the script hasn't changed since the last commit (no empty commits are created).

### Clearer history
**Commit History** now has three types in its *Type* column:

| Type | Meaning |
|---|---|
| **Save** | Normal save, timestamp message |
| **Auto** | Created by the auto-commit timer |
| **Note** | Created with Save Now With Message, shows your own text |

Notes make it easy to spot the versions that matter when you need to restore one.

## Changes

- **Save Now With Message...** replaces **Force Commit Now** in the nkGit menu.
- Version bumped to **v1.1.0** (About dialog, installer, documentation).
- README updated for the new action and the *Type* column.

See [CHANGELOG.md](CHANGELOG.md) for the full list.

## Upgrading

Nothing to migrate: your settings and existing history are untouched.

- **Windows:** extract `nkGit_installer.zip` and run **`install.bat`**. It replaces the old plugin folder, backs up `init.py` and does not add the `init.py` line a second time.
- **Manual:** replace the `nkGit` folder in your `.nuke` directory with the new one.

Restart Nuke afterwards, then check **nkGit > About nkGit...** to confirm you are on v1.1.0.

## Requirements

Unchanged: Nuke 13+ (Python 3, PySide2/PySide6), Git on `PATH`, Windows, macOS or Linux.

## Assets

- `nkGit_installer.zip`: Windows installer plus the plugin folder (also usable for manual installs on any OS)
