"""Build only the guarded Il2CppInterop runtime from the pinned upstream source.

The enum-default hook is optional for normal class injection. Its native target
can be incorrectly located in affected builds (upstream issue #284). Scope the
guard to Unity 2023.2, reject explicit enum additions and registration before mutation, and retain
the original behavior on other Unity versions. No game files are modified.
"""
from pathlib import Path
import subprocess

COMMIT = "dbda1cb353b0f4253345dc45136d170b9e50a5a0"
URL = "https://github.com/BepInEx/Il2CppInterop.git"
GUARD = "EnumDefaultHookGuarded"
SETUP_PATH = "Il2CppInterop.Runtime/Injection/InjectorHelpers.cs"
ENUM_PATH = "Il2CppInterop.Runtime/Injection/EnumInjector.cs"


def replace_once(source, old, new):
    if source.count(old) != 1:
        raise RuntimeError("RA12_INTEROP_SOURCE_ANCHOR")
    return source.replace(old, new, 1)


def patch_sources(setup, enum):
    if GUARD in setup or GUARD in enum:
        raise RuntimeError("RA12_INTEROP_ALREADY_PATCHED")
    setup = replace_once(setup, "        internal static void Setup()",
        "        // Unity RA12: native enum-default hook is unsafe on 2023.2.\n"
        "        internal static bool EnumDefaultHookGuarded =>\n"
        "            Il2CppInteropRuntime.Instance.UnityVersion.Major == 2023 &&\n"
        "            Il2CppInteropRuntime.Instance.UnityVersion.Minor == 2;\n\n"
        "        internal static void Setup()")
    setup = replace_once(setup, "            GetFieldDefaultValueHook.ApplyHook();",
        "            if (!EnumDefaultHookGuarded)\n"
        "                GetFieldDefaultValueHook.ApplyHook();")
    # Both public non-generic entry points use this same lookup; the
    # generic overloads delegate to them. Guard both before native mutation.
    anchor = "        var enumPtr = Il2CppClassPointerStore.GetNativeClassPointer(type);"
    if enum.count(anchor) != 2:
        raise RuntimeError("RA12_ENUM_ENTRY_POINTS_CHANGED")
    enum = enum.replace(anchor,
        '        if (InjectorHelpers.EnumDefaultHookGuarded)\n'
        '            throw new System.NotSupportedException("RA12: injected enum defaults are disabled on Unity 2023.2 pending native hook verification.");\n\n'
        + anchor)
    return setup, enum


def build_guarded_runtime(work, mscorlib):
    root = work / "ra12-interop-source"
    root.mkdir()
    def git(*args):
        return subprocess.check_output(["git", "-C", str(root), *args], text=True).strip()
    git("init")
    git("remote", "add", "origin", URL)
    git("fetch", "--depth=1", "origin", COMMIT)
    git("checkout", "--detach", "FETCH_HEAD")
    if git("rev-parse", "HEAD") != COMMIT:
        raise RuntimeError("RA12_INTEROP_COMMIT_MISMATCH")
    setup, enum = patch_sources((root / SETUP_PATH).read_text("utf-8-sig"),
                                 (root / ENUM_PATH).read_text("utf-8-sig"))
    (root / SETUP_PATH).write_text(setup, encoding="utf-8")
    (root / ENUM_PATH).write_text(enum, encoding="utf-8")
    # Same verified compile-only mscorlib as the existing adapter.
    lib = root / "Il2CppInterop.Runtime/Libs/Il2Cppmscorlib.dll"
    lib.parent.mkdir(parents=True, exist_ok=True)
    lib.write_bytes(mscorlib)
    target = work / "ra12-interop-build"
    subprocess.run(["dotnet", "build", str(root / "Il2CppInterop.Runtime/Il2CppInterop.Runtime.csproj"),
                    "-c", "Release", "-o", str(target),
                    "-p:GeneratePackageOnBuild=false", "-p:Version=1.5.3",
                    "-p:AssemblyVersion=1.5.3.0", "-p:FileVersion=1.5.3.0",
                    "-p:InformationalVersion=1.5.3+ra12." + COMMIT,
                    "-p:ContinuousIntegrationBuild=true"], check=True)
    raw = (target / "Il2CppInterop.Runtime.dll").read_bytes()
    if not raw.startswith(b"MZ") or b"BSJB" not in raw or GUARD.encode() not in raw:
        raise RuntimeError("RA12_INTEROP_BUILD_INVALID")
    print("RA12_GUARDED_RUNTIME_BUILT_NOT_GAME_CERTIFIED", flush=True)
    return raw
