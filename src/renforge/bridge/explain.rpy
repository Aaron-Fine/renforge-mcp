init 1 python:
    # renforge_explain: where game content is defined and what it does, read
    # from the running game's loaded syntax trees.
    #
    # Not injected as a file of its own: launcher.bridge_payload() appends
    # this block to bridge.rpy's, so the bridge stays one injected artifact
    # with one manifest entry, one digest and one cleanup path. Init priority
    # 1 runs it after the bridge's `init python:` block (priority 0), whose
    # helpers it calls and whose _RENFORGE_HANDLERS table it adds "explain"
    # to. guard.py rewrites this block as it does the bridge's, so the imports
    # below are private names too.

    import builtins
    import json
    import os
    import types
