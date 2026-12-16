# Changelog

All notable changes to **nkGit** are documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/), and this project follows [Semantic Versioning](https://semver.org/).

## [1.1.0] - 2026-12-15

### Added
- **Save Now With Message...** menu action. It asks for a short description, saves the script and commits it immediately with that message (for example "Final grade before client review"). Leaving the message empty uses a timestamp. Multi-line messages are supported, with the first line used as the commit subject.
- Confirmation after the commit with the short hash, or a "Nothing to commit" note when the script has not changed since the last commit.
- New **Note** type in Commit History for commits made with a custom message. Timestamp commits remain **Save** and timer commits remain **Auto**.

### Changed
- **Save Now With Message...** replaces **Force Commit Now** in the nkGit menu. Leaving the message empty behaves exactly like the old action.
- Version bumped to **v1.1.0** in the plugin, the About dialog, the Windows installer and the documentation.
- README updated: features, menu overview, usage, commit message formats and the Commit History *Type* column.

### Removed
- **Force Commit Now** menu item (superseded by Save Now With Message).

## [1.0.0] - Initial release

### Added
- Automatic Git tracking of Nuke scripts (`.nk`, `.nknc`, `.nkind`): a commit on every save, with a timestamp message.
- Automatic `git init` and a sensible `.gitignore` when the script folder has no repository; existing repositories are reused (`repo_mode` setting).
- Timed auto-commit that saves the script and commits on an interval (default 10 minutes, 1–240, or off), with `[Auto]` commit messages.
- No empty or duplicate commits, and path-limited commits that only ever include the saved script.
- Background Git processing so Nuke's UI is never blocked.
- **nkGit** menu with a live status indicator.
- **Commit History** dialog with date/time, type, message and short hash.
- **Safe restore**: previous versions are written as copies to a `Recovered_NK_Versions` folder inside the script folder, and the working script is never overwritten. Recovered copies can be opened directly, with a prompt to save unsaved work first.
- **Recover Deleted Scripts** dialog that finds scripts missing from disk but present in Git history and restores the last saved version under its original name, without overwriting existing files.
- **Auto-Commit Settings** dialog.
- **About nkGit** dialog with logo, version and technical info, including a *Copy Info* button for bug reports.
- Windows one-click installer (`install.bat`) that copies the plugin, backs up `init.py` and adds the `pluginAddPath` line.
- Clear error messages when Git is missing or not on `PATH`, optional `git_path` setting, and handling for "dubious ownership" errors on network drives.
- Commits skip hooks and signing, use a fallback author identity, and run with Nuke's bundled libraries removed from Git's environment.
- Loads in GUI sessions only, so render nodes and farm jobs are unaffected.
- Project logo, GitHub README and release notes.
