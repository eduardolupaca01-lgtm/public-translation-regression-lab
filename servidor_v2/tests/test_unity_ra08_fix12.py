"""Source-level regression contracts; not a Windows/game certification."""
import sys
import unittest
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/"tools"))
from build_unity_ra12_interop import patch_sources

class Fix12(unittest.TestCase):
    def test_guard_both_enum_entry_points(self):
        setup="        internal static void Setup()\n        {\n            GetFieldDefaultValueHook.ApplyHook();\n        }"
        lookup="        var enumPtr = Il2CppClassPointerStore.GetNativeClassPointer(type);"
        enum=lookup+"\n"+lookup
        a,b=patch_sources(setup,enum)
        self.assertIn("UnityVersion.Major == 2023",a)
        self.assertIn("UnityVersion.Minor == 2",a)
        self.assertIn("if (!EnumDefaultHookGuarded)\n                GetFieldDefaultValueHook.ApplyHook();",a)
        self.assertEqual(b.count("if (InjectorHelpers.EnumDefaultHookGuarded)"),2)
        self.assertEqual(b.count("System.NotSupportedException"),2)
        for part in b.split(lookup)[:-1]:
            self.assertIn("EnumDefaultHookGuarded",part)
        with self.assertRaises(RuntimeError): patch_sources(a,b)
        with self.assertRaises(RuntimeError): patch_sources(setup,lookup)

    def test_composed_scope_and_visual_contract(self):
        if not (ROOT/".ra08-fix12-source-state.json").exists():
            self.skipTest("source overlay not yet composed")
        for path in ("unity_ra_native/unity/LiveHud.cs","unity_ra_native/il2cpp/DynamicIl2Cpp.cs"):
            s=(ROOT/path).read_text("utf-8")
            self.assertIn("IA Traductora | Unity | F10",s)
            self.assertIn("new Color(.12f,.075f,.19f,.96f)",s)
            self.assertIn("new Color(.63f,.36f,.94f,1f)",s)
            self.assertIn("oldBackground",s)
            self.assertIn("oldContent",s)
            self.assertIn("oldTint",s)
        builder=(ROOT/"tools/build_unity_ra10_il2cpp.py").read_text("utf-8")
        self.assertIn('sha(raw)!=IL2CPP_LOADER',builder)
        self.assertIn('build_guarded_runtime(work,mscorlib)',builder)
        # Preserve explicit non-certification of the game.
        self.assertIn('"runtime_tested":False',builder)

if __name__=="__main__": unittest.main()
