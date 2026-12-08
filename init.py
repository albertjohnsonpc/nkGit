# nkGit - init.py
# Loaded automatically via nuke.pluginAddPath("./nkGit").
import nuke

if nuke.GUI:  # GUI sessions only: render nodes / farm jobs are never touched
    try:
        import nkgit_core
        nkgit_core.install_hooks()   # commit on every script save
    except Exception as exc:
        print("[nkGit] Could not start: {}".format(exc))
