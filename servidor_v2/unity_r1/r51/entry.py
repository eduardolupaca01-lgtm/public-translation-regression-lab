"""R47 frozen worker entry: preserve existing Unity commands and add read-only inventory diagnostics."""
import argparse
import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
for part in (
    "r2", "r5", "r8", "r10", "r14", "r15", "r16", "r18", "r19",
    "r19_catalog", "r20", "r21", "r22", "r26", "r27", "r28", "r29",
    "r30", "r32", "r34", "r35", "r36", "r39", "r40", "r41", "r42",
    "r43", "r44", "r45", "r46", "r47", "r50", "r51", "r52",
):
    sys.path.insert(0, str(HERE.parent / part))
sys.path.insert(0, str(HERE.parents[1] / "worker"))

def check_worker_imports(order):
    """Prove the legacy installer and R42 inventory coexist in the same worker."""
    if order == "inventory-first":
        import readers
        import r36_router
    elif order == "installer-first":
        import r36_router
        import readers
    else:
        return 2
    import r42_extended
    legacy = r36_router.mono.base.catalog
    if (legacy.SCHEMA != "ia-unity-r19-expanded-catalog-v1"
            or not hasattr(legacy, "PLAN") or not hasattr(legacy, "RECEIPT")
            or not callable(getattr(legacy, "make_plan", None))
            or readers.EXTENDED_READER_SCHEMA != "ia-unity-r42-extended-readers-and-template-analysis-v1"
            or readers.parse_extended_structured_text is not r42_extended.parse_extended_structured_text
            or legacy is r42_extended):
        print("UNITY_R47_WORKER_IMPORT_CONFLICT", file=sys.stderr, flush=True)
        return 2
    import resource_planner
    if resource_planner.SCHEMA != "ia-unity-r51-resource-priority-v1":
        print("UNITY_R51_RESOURCE_PLANNER_IMPORT_FAILED", file=sys.stderr, flush=True)
        return 2
    try:
        from catalog_graph import Catalog, local_bundle
        from catalog_discovery import SCHEMA as discovery_schema, install_r35_family_patch
        from binary_catalog import MAGIC, parse_binary_catalog
        import UnityPy
    except Exception:
        print("UNITY_R51_ADDRESSABLES_DISCOVERY_IMPORT_FAILED", file=sys.stderr, flush=True)
        return 2
    if (not callable(Catalog) or not callable(local_bundle)
            or discovery_schema != "ia-unity-addressables-discovery-v1"
            or MAGIC != 0x0DE38942 or not callable(parse_binary_catalog)
            or not callable(UnityPy.load) or not callable(install_r35_family_patch)):
        print("UNITY_R51_ADDRESSABLES_DISCOVERY_IMPORT_FAILED", file=sys.stderr, flush=True)
        return 2
    print("UNITY_R51_RESOURCE_PLANNER_IMPORT_PASS:" + order, flush=True)
    return 0





def check_r52_imports():
    try:
        from preparation import SCHEMA, PreparedSession, is_prepared_request
        from segmented_queue import count_context
        from unity_bridge import Bridge
    except Exception:
        print("UNITY_R52_PREPARATION_IMPORT_FAILED", file=sys.stderr, flush=True)
        return 2
    if (SCHEMA != "ia-unity-r52-preparation-plan-v1"
            or not callable(PreparedSession)
            or not callable(is_prepared_request)
            or not callable(count_context)
            or not callable(Bridge)):
        print("UNITY_R52_PREPARATION_IMPORT_FAILED", file=sys.stderr, flush=True)
        return 2
    print("UNITY_R52_PREPARATION_IMPORT_PASS", flush=True)
    return 0


def run_r51_diagnostic(argv):
    import readers
    from resource_planner import install
    state = install(readers, argv)
    import diagnostic
    original_build = diagnostic.build_diagnostic
    def build_with_resource_plan(*args, **kwargs):
        report = original_build(*args, **kwargs)
        plan = state.get("summary")
        if plan is None and state.get("plan") is not None:
            from resource_planner import summarize
            plan = summarize(state["plan"], [])
        if plan is not None:
            report["resource_plan"] = plan
        return report
    diagnostic.build_diagnostic = build_with_resource_plan
    return diagnostic.main(argv)


if __name__ == "__main__":
    if len(sys.argv) > 1:
        if sys.argv[1] == "--r52-import-check":
            raise SystemExit(check_r52_imports())
        if sys.argv[1] == "--r47-import-check":
            raise SystemExit(check_worker_imports(sys.argv[2] if len(sys.argv) == 3 else ""))
        if sys.argv[1] == "--unitypy-worker":
            # R40 decodes the child protocol as UTF-8, including on Windows.
            sys.stdout.reconfigure(encoding="utf-8", errors="strict")
            sys.path.insert(0, str(HERE.parent / "r40"))
            from readers import _worker_main
            raise SystemExit(_worker_main())
        if sys.argv[1] == "--r47-diagnose":
            sys.path.insert(0, str(HERE))
            try:
                raise SystemExit(run_r51_diagnostic(sys.argv[2:]))
            except SystemExit:
                raise
            except Exception:
                print('{"schema":"ia-unity-r47-diagnostic-v1","state":"failed","code":"UNITY_R47_DIAGNOSTIC_IMPORT_FAILED"}', file=sys.stderr, flush=True)
                raise SystemExit(2)
        if sys.argv[1] == "--r36-pilot":
            from r36_router import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r36-owner":
            try:
                from catalog_discovery import install_r35_family_patch
                if not install_r35_family_patch():
                    raise RuntimeError("R51_R35_CATALOG_PATCH_FAILED")
                from r36_owner import main
            except Exception:
                print("UNITY_R51_CATALOG_DISCOVERY_PATCH_FAILED", file=sys.stderr, flush=True)
                raise SystemExit(2)
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r36-build":
            from r36_approval import load
            from r36_router import prepare_local
            parser = argparse.ArgumentParser()
            parser.add_argument("--exe", type=Path, required=True)
            parser.add_argument("--out", type=Path, required=True)
            parser.add_argument("--kind", choices=("mono", "il2cpp"), required=True)
            args = parser.parse_args(sys.argv[2:])
            try:
                prepare_local(args.exe, args.out, load(), args.kind)
            except Exception:
                print("UNITY_R36_PARSER_HELD", file=sys.stderr, flush=True)
                raise SystemExit(2)
            raise SystemExit(0)
        if sys.argv[1] == "--r32-pilot":
            from r32_router import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r32-build":
            from r32_approval import load
            from r32_il2cpp import prepare_local
            parser = argparse.ArgumentParser()
            parser.add_argument("--exe", type=Path, required=True)
            parser.add_argument("--out", type=Path, required=True)
            args = parser.parse_args(sys.argv[2:])
            try:
                prepare_local(args.exe, args.out, load())
            except Exception:
                print("UNITY_R32_PARSER_PREPARE", file=sys.stderr, flush=True)
                raise SystemExit(2)
            raise SystemExit(0)
        if sys.argv[1] == "--r29-pilot":
            from r29_router import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r29-build":
            from r29_approval import load
            from r29_il2cpp import prepare_local
            parser = argparse.ArgumentParser()
            parser.add_argument("--exe", type=Path, required=True)
            parser.add_argument("--out", type=Path, required=True)
            args = parser.parse_args(sys.argv[2:])
            prepare_local(args.exe, args.out, load())
            raise SystemExit(0)
        if sys.argv[1] == "--r22-pilot":
            from integrated import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r20-pilot":
            from unified import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r18-pilot":
            from combined import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r15-pilot":
            from pilot import main
            raise SystemExit(main(sys.argv[2:]))
        if sys.argv[1] == "--r10-inspect":
            sys.path.insert(0, str(HERE.parent / "r10"))
            from r10_diagnostic import main
            raise SystemExit(main(sys.argv[2:]))

    from unity_runtime import main
    raise SystemExit(main())
