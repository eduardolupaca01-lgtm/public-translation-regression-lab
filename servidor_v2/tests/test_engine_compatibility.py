"""Regression matrix for the compatibility switch; synthetic dialogue only."""
from __future__ import annotations
import argparse
import ast
import json
import re
import sys
import tempfile
import unittest
import unicodedata
from pathlib import Path
ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT/"worker"), str(ROOT/"tools")]
from engine_compatibility import select_profile, legacy_quote_policy, early_legacy_quote_policy, STRICT_PROFILE
from apply_engine_compatibility import apply_source, PATCHES

# Four distinct surfaces: legacy acceptance, approved strict rejection,
# and two existing non-quote safety/quality gates that must not change.
CASES = [
    ("en", 'She said "hello".', 'Ella dijo «hola».', None, "IA_QUALITY_NATIVE_QUOTES"),
    ("ja", '彼は「こんにちは」と言った。', 'Dijo «hola».', None, "IA_QUALITY_NATIVE_QUOTES"),
    ("en", 'She said "hello".', 'Ella dijo "hola".', None, None),
    ("en", "There are 5 apples.", "Hay 6 manzanas.", "IA_QUALITY_NUMBER_MISSING", "IA_QUALITY_NUMBER_MISSING"),
    ("en", "Play", "Play", "IA_QUALITY_UNCHANGED", "IA_QUALITY_UNCHANGED"),
    ("en", "Start the game", "<bad> Iniciar juego", "IA_QUALITY_EN_MARKUP", "IA_QUALITY_EN_MARKUP"),
]
LEGACY = {
    "renpy": dict(renpy_root=Path("game"),renpy_session="session"),
    "rpg": dict(game_root=Path("game")),
    "web": dict(web_root=Path("game")),
    "godot": dict(godot_root=Path("game")),
    "unity": dict(unity_ra_exe=Path("game.exe"),unity_ra_session="session"),
    "flash": dict(flash_ra_root=Path("game")),
    "srpg": dict(srpg_ra_root=Path("game")),
}
MODERN = {
    "siglus": dict(siglus_batch=True,siglus_cache_root=Path("cache")),
    "visual_novel": dict(visual_novel_root=Path("game")),
    "bgi": dict(bgi_root=Path("game")),
    "softpal": dict(softpal_prepare_root=Path("game")),
    "catsystem2": dict(catsystem2_root=Path("game")),
    "qlie": dict(qlie_root=Path("game")),
    "mages": dict(mages_root=Path("game")),
    "reallive": dict(reallive_root=Path("game")),
    "tyrano": dict(web_root=Path("game")),
    "nexas": dict(nexas_live=True),
}

def select(values, tyrano=False):
    return select_profile(argparse.Namespace(**values), lambda _: tyrano)

def quality_functions(source):
    # Execute the real structural validation functions, not copied test logic.
    # No neural backend, game, proprietary text or subprocess is required.
    tree = ast.parse(source)
    names = {"quality_reason","native_quality_reason"}
    assigns = {"_SIGLUS_QUOTE_RE", "_IA_LEGACY_QUOTE_COMPAT"}
    nodes = [n for n in tree.body if
        (isinstance(n,ast.FunctionDef) and n.name in names) or
        (isinstance(n,ast.Assign) and any(isinstance(x,ast.Name) and x.id in assigns for x in n.targets))]
    env={"re":re,"unicodedata":unicodedata}
    exec(compile(ast.Module(body=nodes,type_ignores=[]),"<quality-audit>","exec"),env)
    return env

def actual_parser(source):
    # Build the actual composed argparse parser, but never execute a game mode.
    node = next(n for n in ast.parse(source).body if isinstance(n,ast.FunctionDef) and n.name=="main")
    body=[]
    for statement in node.body:
        if isinstance(statement,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="args" for x in statement.targets):
            break
        # The real main also records a start timestamp; omit that unrelated
        # statement and retain only assignments/calls for its parser.
        if isinstance(statement,ast.Assign) and any(isinstance(x,ast.Name) and x.id=="p" for x in statement.targets):
            body.append(statement)
        elif isinstance(statement,ast.Expr) and isinstance(statement.value,ast.Call) and isinstance(statement.value.func,ast.Attribute) and isinstance(statement.value.func.value,ast.Name) and statement.value.func.value.id=="p":
            body.append(statement)
    else:
        raise RuntimeError("actual parser not found")
    env={"argparse":argparse,"Path":Path,"sys":sys}
    exec(compile(ast.Module(body=body,type_ignores=[]),"<parser-audit>","exec"),env)
    return env["p"]

class CompatibilityTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.source=(ROOT/"worker"/"IATraductora.py").read_text("utf8")
        cls.patched=apply_source(cls.source)
        cls.original=cls.patched
        for before,after in reversed(PATCHES):
            cls.original=cls.original.replace(after,before,1)
        cls.legacy=quality_functions(cls.patched)
        cls.strict=quality_functions(cls.original)
    def test_all_seventeen_modes(self):
        for mode,values in LEGACY.items():
            with self.subTest(mode=mode):self.assertEqual(select(values),mode)
        for mode,values in MODERN.items():
            with self.subTest(mode=mode):self.assertEqual(select(values,tyrano=mode=="tyrano"),STRICT_PROFILE)
    def test_legacy_and_approved_behavior(self):
        for lang,src,target,old,current in CASES:
            self.assertEqual(self.strict["native_quality_reason"](lang,src,target),current)
            self.legacy["_IA_LEGACY_QUOTE_COMPAT"]=False
            self.assertEqual(self.legacy["native_quality_reason"](lang,src,target),current)
            self.legacy["_IA_LEGACY_QUOTE_COMPAT"]=True
            self.assertEqual(self.legacy["native_quality_reason"](lang,src,target),old)
    def test_unknown_mixed_and_model_checks_stay_strict(self):
        for values in ({}, {"foo":True}, {"check_models":True,"game_root":Path("game")},
                       {"game_root":Path("game"),"bgi_root":Path("game")}, {"game_root":Path("game"),"future_engine_root":Path("game")},
                       {"web_root":Path("game"),"renpy_root":Path("game")}):
            self.assertEqual(select(values),STRICT_PROFILE)
        self.assertEqual(select_profile(argparse.Namespace(web_root=Path("game")),
                       lambda _: (_ for _ in ()).throw(ValueError())),STRICT_PROFILE)
    def test_real_tyrano_receipt_disambiguates_web(self):
        from tyrano_runtime import SCHEMA
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)
            args=argparse.Namespace(web_root=root)
            self.assertTrue(legacy_quote_policy(args))
            (root/"web-copy-v1.json").write_text(json.dumps({"schema":SCHEMA}),encoding="utf8")
            self.assertFalse(legacy_quote_policy(args))
    def test_overlay_reversible_and_idempotent(self):
        self.assertEqual(apply_source(self.original),self.patched)
        self.assertEqual(apply_source(self.patched),self.patched)
        for before,after in PATCHES:
            with self.assertRaises(RuntimeError):
                apply_source(self.original.replace(before,"# anchor missing\n",1))
    def test_early_flash_and_srpg_dispatch(self):
        self.assertTrue(early_legacy_quote_policy(["--flash-ra-root","game"]))
        self.assertTrue(early_legacy_quote_policy(["--srpg-ra-root","game","session"]))
        for argv in (["--nexas-live"],["--flash-ra-root","--bgi-root"],
                     ["--flash-ra-root","game","extra"],["--srpg-ra-root","game"]):
            self.assertFalse(early_legacy_quote_policy(argv))
        if (ROOT/"worker"/".ia-engine-fully-composed").exists():
            self.assertIn('sys.argv[1]=="--flash-ra-root"',self.patched)
            self.assertIn('sys.argv[1]=="--srpg-ra-root"',self.patched)
            self.assertLess(self.patched.index("early_legacy_quote_policy(sys.argv[1:])"),
                            self.patched.index('sys.argv[1]=="--flash-ra-root"'))
    def test_actual_composed_cli(self):
        p=actual_parser(self.patched)
        actions={action.dest for action in p._actions}
        matrix=[
            ("renpy",["--renpy-root","game","--renpy-session","session","--parent-pid","1"]),
            ("rpg",["--game-root","game","--parent-pid","1"]),
            ("rpg",["--game-root","game","--mv-json-direct"]),
            ("rpg",["--game-root","game","--rpgxp-lab","--parent-pid","1"]),
            ("rpg",["--game-root","game","--rpg-hybrid-session","session"]),
            ("godot",["--godot-root","game","--godot-prepare","session"]),
            ("unity",["--unity-ra-exe","game.exe","--unity-ra-session","session"]),

            ("web",["--web-root","game"]),
            (STRICT_PROFILE,["--siglus-live"]),
            (STRICT_PROFILE,["--visual-novel-root","game"]),
            (STRICT_PROFILE,["--bgi-root","game"]),
            (STRICT_PROFILE,["--softpal-cache-root","game"]),
            (STRICT_PROFILE,["--catsystem2-selftest"]),
            (STRICT_PROFILE,["--qlie-selftest"]),
            (STRICT_PROFILE,["--mages-selftest"]),
            (STRICT_PROFILE,["--reallive-selftest"]),
        ]
        for want,argv in matrix:
            selector=argv[0][2:].replace("-","_")
            # A raw pre-compose worker only has its original modes. In CI all
            # overlays are applied first and no required mode may be absent.
            missing=[x for x in argv if x.startswith("--") and x[2:].replace("-","_") not in actions]
            if missing:
                if (ROOT/"worker"/".ia-engine-fully-composed").exists():self.fail("Missing mode: "+", ".join(missing))
                continue
            with self.subTest(argv=argv):
                self.assertEqual(select_profile(p.parse_args(argv),lambda _:False),want)
        self.assertEqual(select_profile(p.parse_args(["--web-root","game"]),lambda _:True),STRICT_PROFILE)
        # NeXAS dispatch bypasses main; the global policy defaults to strict.
        self.assertIn("_IA_LEGACY_QUOTE_COMPAT = False",self.patched)
if __name__=="__main__":unittest.main()
