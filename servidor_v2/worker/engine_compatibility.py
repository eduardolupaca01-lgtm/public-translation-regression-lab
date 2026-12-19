"""Compatibility policy for the *shared* PC translator.

One CLI process serves one engine. The existing, strict policy is the default
for all approved engines added since SIGLUS, direct imports and unknown modes.
Only the established pre-SIGLUS entry points recover their prior quote behavior.
No model, engine-specific runtime, installer, saved game or file is changed.
"""
from __future__ import annotations

# Positive namespace selectors, not positional path names or user-controlled
# environment variables. Any explicit new-engine argument keeps the strict gate.
APPROVED_MODE_PREFIXES = (
    "siglus_", "visual_novel_", "bgi_", "softpal_", "catsystem2_",
    "qlie_", "mages_", "reallive_", "tyrano_", "nexas_",
)
# The root/session selectors below already belong to the pre-SIGLUS Server.
LEGACY_MODE_SELECTORS = {
    "renpy": ("renpy_root", "renpy_session"),
    "rpg": ("game_root", "halva_content", "rpgxp_lab", "mv_json_pilot",
            "mv_json_direct", "rpg_hybrid_session"),
    "godot": ("godot_root", "godot_session", "godot_prepare", "godot_legacy_launch"),
    "unity": ("unity_ra_exe", "unity_ra_session"),
    "flash": ("flash_ra_root",),
    "srpg": ("srpg_ra_root",),
}
STRICT_PROFILE = "approved-strict"
COMMON_CLI_FIELDS = {"parent_pid","diagnostic_file","web_port","web_no_browser","check_models"}
KNOWN_LEGACY_FIELDS = COMMON_CLI_FIELDS | {"web_root"} | {
    selector for selectors in LEGACY_MODE_SELECTORS.values() for selector in selectors
}

def active(value):
    # argparse uses None, False, zero or empty strings for absent selectors.
    return value is not None and value is not False and value != 0 and value != ""

def select_profile(args, is_tyrano=None):
    """Select only a recognized legacy mode; ambiguous invocations stay strict.

    WEB and TYRANO intentionally share --web-root. Use the exact same detection
    routine as Service, not a folder name or a file-extension heuristic.
    """
    values = vars(args)
    if any(active(v) and name.startswith(APPROVED_MODE_PREFIXES)
           for name, v in values.items()):
        return STRICT_PROFILE
    if active(values.get("check_models")):
        return STRICT_PROFILE
    # Future unrecognized active arguments cannot silently inherit a legacy
    # profile, even if a future launcher reuses --game-root.
    if any(active(v) and name not in KNOWN_LEGACY_FIELDS for name,v in values.items()):
        return STRICT_PROFILE
    candidates = [name for name, selectors in LEGACY_MODE_SELECTORS.items()
                  if any(active(values.get(s)) for s in selectors)]
    if active(values.get("web_root")):
        if candidates:
            return STRICT_PROFILE
        try:
            if is_tyrano is None:
                from tyrano_runtime import is_tyrano_copy
                is_tyrano = is_tyrano_copy
            if is_tyrano(values["web_root"]):
                return STRICT_PROFILE
        except Exception:
            # Original engine validation still owns failure diagnostics.
            return STRICT_PROFILE
        candidates.append("web")
    return candidates[0] if len(candidates) == 1 else STRICT_PROFILE

def legacy_quote_policy(args, is_tyrano=None):
    return select_profile(args, is_tyrano) != STRICT_PROFILE

def early_legacy_quote_policy(argv):
    """The established FLASH/SRPG modes dispatch before argparse."""
    if len(argv)==2 and argv[0]=="--flash-ra-root" and argv[1] and not argv[1].startswith("--"):
        return True
    if len(argv)==3 and argv[0]=="--srpg-ra-root" and argv[1] and not argv[1].startswith("--") and argv[2] and not argv[2].startswith("--"):
        return True
    return False
