# nkGit - menu.py
# Loaded automatically via nuke.pluginAddPath("./nkGit").
import traceback

import nuke

try:
    import nkgit_core
    nkgit_core.install_hooks()           # safe to call twice
    nkgit_core.build_menu()              # "nkGit" menu
    nkgit_core.start_timer()             # timed auto-commit (default 10 min)
    nkgit_core.refresh_status_async()    # pick up status of an already-open script
except Exception:
    print("[nkGit] Menu setup failed:\n{}".format(traceback.format_exc()))
