import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r2"))
sys.path.insert(0, str(HERE.parent / "r40"))
sys.path.insert(0, str(HERE.parent / "r27"))

from resource_planner import (SCHEMA, catalog_bundle_references, catalog_stringtable_bundle_references, plan_walk, install, summarize)
import readers


def addressables_graph_fixture():
    import base64
    import struct

    def pack(*values):
        return struct.pack("<" + "i" * len(values), *values)

    def key_record(value):
        raw = value.encode("ascii")
        return b"\x00" + pack(len(raw)) + raw

    names = ["StringTable_en", "Unrelated", "dependencies"]
    records = [key_record(name) for name in names]
    offsets = []
    cursor = 4
    for record in records:
        offsets.append(cursor)
        cursor += len(record)
    key_data = pack(len(names)) + b"".join(records)
    bucket_data = (
        pack(3)
        + pack(offsets[0], 1, 0)
        + pack(offsets[1], 1, 2)
        + pack(offsets[2], 1, 1)
    )
    entries = pack(
        3,
        0, 0, 2, 0, -1, 0, 0,
        1, 1, -1, 0, -1, 2, 1,
        2, 1, -1, 0, -1, 1, 1,
    )
    runtime = "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/"
    document = {
        "m_InternalIds": [
            "Assets/English.asset",
            runtime + "StandaloneWindows64/localization.bundle",
            runtime + "StandaloneWindows64/unrelated.bundle",
        ],
        "m_ProviderIds": ["BundledAssetProvider", "AssetBundleProvider"],
        "m_resourceTypes": [
            {"m_ClassName": "UnityEngine.Localization.Tables.StringTable"},
            {"m_ClassName": "IAssetBundleResource"},
        ],
        "m_KeyDataString": base64.b64encode(key_data).decode("ascii"),
        "m_BucketDataString": base64.b64encode(bucket_data).decode("ascii"),
        "m_EntryDataString": base64.b64encode(entries).decode("ascii"),
        "m_ExtraDataString": base64.b64encode(b"").decode("ascii"),
    }
    return json.dumps(document, separators=(",", ":")).encode("utf8")


class R51ResourcePlannerTests(unittest.TestCase):
    def test_typed_stringtable_graph_resolves_only_its_local_bundle(self):
        raw = addressables_graph_fixture()
        result = catalog_stringtable_bundle_references(raw)
        self.assertTrue(result["recognized"])
        self.assertFalse(result["limited"])
        self.assertEqual(result["addresses"], 1)
        self.assertEqual(result["references"], ["standalonewindows64/localization.bundle"])

    def test_unknown_or_malformed_graph_falls_back_without_typed_hints(self):
        result = catalog_stringtable_bundle_references(b'{"m_InternalIds":[]}')
        self.assertFalse(result["recognized"])
        self.assertEqual(result["references"], [])

    def test_stringtable_dependency_outranks_generic_addressables_dependency(self):
        rows = [
            (Path("Game_Data/StreamingAssets/aa/StandaloneWindows64/unrelated.bundle"), "Game_Data/StreamingAssets/aa/StandaloneWindows64/unrelated.bundle", None),
            (Path("Game_Data/StreamingAssets/aa/StandaloneWindows64/localization.bundle"), "Game_Data/StreamingAssets/aa/StandaloneWindows64/localization.bundle", None),
            (Path("Game_Data/StreamingAssets/aa/catalog.json"), "Game_Data/StreamingAssets/aa/catalog.json", None),
        ]
        plan = plan_walk(
            rows, "6000.3.17f1", "il2cpp", "x64",
            {"aa/standalonewindows64/unrelated.bundle"},
            {"catalogs_seen": 1, "catalogs_recognized": 1,
             "stringtable_graph_catalogs_recognized": 1, "stringtable_addresses": 1},
            {"StandaloneWindows64/localization.bundle"},
        )
        ordered = [relative for _, relative, _ in plan["items"]]
        self.assertEqual(ordered, [
            "Game_Data/StreamingAssets/aa/catalog.json",
            "Game_Data/StreamingAssets/aa/StandaloneWindows64/localization.bundle",
            "Game_Data/StreamingAssets/aa/StandaloneWindows64/unrelated.bundle",
        ])
        self.assertEqual(plan["priority_counts"]["addressables_stringtable_dependency"], 1)
        self.assertEqual(plan["priority_counts"]["addressables_dependency"], 1)

    def test_stringtable_graph_controls_the_single_unitypy_budget_slot(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def write(relative, data):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                return path
            write("Game_Data/StreamingAssets/aa/catalog.json", addressables_graph_fixture())
            write("Game_Data/StreamingAssets/aa/StandaloneWindows64/unrelated.bundle", b"UnityFS" + b"x" * 64)
            write("Game_Data/StreamingAssets/aa/StandaloneWindows64/localization.bundle", b"UnityFS" + b"y" * 64)
            calls = []
            old_walk, old_scan = readers._walk, readers.scan
            install(readers, ["--unity-version", "6000.3.17f1", "--backend", "il2cpp", "--arch", "x64"])
            try:
                def fake_parser(raw, relative):
                    calls.append(relative)
                    return {"status": "parsed", "entries": [], "issues": [], "objects_seen": 0}
                with patch("readers.MAX_UNITYPY_CONTAINERS", 1):
                    report = readers.scan(root, unitypy_parser=fake_parser)
            finally:
                readers._walk, readers.scan = old_walk, old_scan
            self.assertEqual(calls, ["Game_Data/StreamingAssets/aa/StandaloneWindows64/localization.bundle"])
            summary = report["resource_plan"]
            self.assertEqual(summary["schema"], SCHEMA)
            self.assertEqual(summary["stringtable_graph_catalogs_recognized"], 1)
            self.assertEqual(summary["stringtable_addresses"], 1)
            self.assertEqual(summary["stringtable_bundle_references"], 1)
            self.assertEqual(summary["matched_stringtable_bundle_files"], 1)
            self.assertEqual(summary["unitypy_attempted_by_priority"]["addressables_stringtable_dependency"], 1)
            self.assertEqual(summary["unitypy_budget_held_by_priority"]["addressables_dependency"], 1)


class R50ResourcePlannerTests(unittest.TestCase):
    def test_catalog_reads_only_safe_local_internal_ids(self):
        raw = json.dumps({
            "m_InternalIds": [
                "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/aa/StandaloneWindows64/strings.bundle",
                "https://cdn.example.invalid/remote.bundle",
                "../outside.bundle",
                "C:/outside.bundle",
                "aa/StandaloneWindows64/scene.bundle",
            ],
            "m_Entries": [],
        }).encode()
        result = catalog_bundle_references(raw)
        self.assertTrue(result["recognized"])
        self.assertEqual(result["references"], [
            "aa/standalonewindows64/scene.bundle",
            "aa/standalonewindows64/strings.bundle",
        ])

    def test_catalog_rejects_duplicate_json_keys_and_oversize_payload(self):
        self.assertFalse(catalog_bundle_references(b'{"m_InternalIds":[],"m_InternalIds":[]}')["recognized"])
        self.assertFalse(catalog_bundle_references(b"x" * (2 * 1024 * 1024 + 1))["recognized"])

    def test_modern_family_prioritizes_addressables_localization_bundles(self):
        rows = [
            (Path("Game_Data/StreamingAssets/aa/StandaloneWindows64/0000.bundle"), "Game_Data/StreamingAssets/aa/StandaloneWindows64/0000.bundle", None),
            (Path("Game_Data/StreamingAssets/aa/StandaloneWindows64/localization-string-tables-en.bundle"), "Game_Data/StreamingAssets/aa/StandaloneWindows64/localization-string-tables-en.bundle", None),
            (Path("Game_Data/resources.assets"), "Game_Data/resources.assets", None),
            (Path("Game_Data/StreamingAssets/aa/catalog.json"), "Game_Data/StreamingAssets/aa/catalog.json", None),
        ]
        plan = plan_walk(
            rows, "6000.3.17f1", "il2cpp", "x64",
            {"aa/standalonewindows64/0000.bundle"},
            {"catalogs_seen": 1, "catalogs_recognized": 1},
        )
        ordered = [relative for _, relative, _ in plan["items"]]
        self.assertEqual(ordered[0], "Game_Data/StreamingAssets/aa/catalog.json")
        self.assertEqual(ordered[1], "Game_Data/StreamingAssets/aa/StandaloneWindows64/0000.bundle")
        self.assertEqual(ordered[2], "Game_Data/StreamingAssets/aa/StandaloneWindows64/localization-string-tables-en.bundle")
        self.assertEqual(plan["family_group"], "modern")
        self.assertEqual(len(ordered), len(rows))

    def test_legacy_family_prioritizes_serialized_core_without_excluding_bundles(self):
        rows = [
            (Path("Game_Data/aa/localization.bundle"), "Game_Data/aa/localization.bundle", None),
            (Path("Game_Data/sharedassets0.assets"), "Game_Data/sharedassets0.assets", None),
            (Path("Game_Data/aa/0001.bundle"), "Game_Data/aa/0001.bundle", None),
        ]
        plan = plan_walk(rows, "5.6.2f1", "mono", "x86")
        self.assertEqual(plan["items"][0][1], "Game_Data/sharedassets0.assets")
        self.assertEqual(len(plan["items"]), 3)
        self.assertEqual(plan["family_group"], "classic")

    def test_plan_is_deterministic_and_preserves_walk_errors(self):
        rows = [
            (Path("Game_Data/aa/0001.bundle"), "Game_Data/aa/0001.bundle", None),
            (None, "Game_Data/linked", "UNITY_R40_LINKED_DIRECTORY"),
            (Path("Game_Data/StreamingAssets/readme.txt"), "Game_Data/StreamingAssets/readme.txt", None),
        ]
        first = plan_walk(rows, "2019.4.40f1", "mono", "x64")
        second = plan_walk(rows, "2019.4.40f1", "mono", "x64")
        self.assertEqual(first["items"], second["items"])
        self.assertEqual(len(first["items"]), len(rows))
        self.assertIn(None, [row[0] for row in first["items"]])

    def test_addressables_catalog_reference_is_parsed_before_generic_bundle_under_budget(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            def write(relative, data):
                path = root / relative
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(data)
                return path
            write(
                "Game_Data/StreamingAssets/aa/catalog.json",
                json.dumps({"m_InternalIds": [
                    "aa/StandaloneWindows64/zzzz-localized.bundle"
                ], "m_Entries": []}).encode(),
            )
            write("Game_Data/StreamingAssets/aa/StandaloneWindows64/0000-generic.bundle", b"UnityFS" + b"x" * 64)
            write("Game_Data/StreamingAssets/aa/StandaloneWindows64/zzzz-localized.bundle", b"UnityFS" + b"y" * 64)
            calls = []
            old_walk, old_scan = readers._walk, readers.scan
            install(readers, ["--unity-version", "6000.3.17f1", "--backend", "il2cpp", "--arch", "x64"])
            discovery = {
                "schema": "ia-unity-addressables-discovery-v1",
                "catalog_status": "recognized-no-stringtables",
                "catalog_format": "json",
                "catalog_paths": ["Game_Data/StreamingAssets/aa/catalog.json"],
                "catalogs_seen": 1, "catalogs_recognized": 1, "catalogs_unrecognized": 0,
                "catalog_probe_count": 0, "catalog_probe_limited": False,
                "remote_catalog_configured": False,
                "bundle_references": ["aa/StandaloneWindows64/zzzz-localized.bundle"],
                "stringtable_bundle_references": [], "stringtable_addresses": 0,
                "stringtable_graph_catalogs_recognized": 0, "stringtable_graph_catalogs_limited": 0,
            }
            try:
                def fake_parser(raw, relative):
                    calls.append(relative)
                    return {"status": "parsed", "entries": [], "issues": [], "objects_seen": 0}
                with patch("catalog_discovery.discover_catalogs_from_rows", return_value=discovery):
                    with patch("readers.MAX_UNITYPY_CONTAINERS", 1):
                        report = readers.scan(root, unitypy_parser=fake_parser)
            finally:
                readers._walk, readers.scan = old_walk, old_scan
            self.assertEqual(calls, ["Game_Data/StreamingAssets/aa/StandaloneWindows64/zzzz-localized.bundle"])
            summary = report["resource_plan"]
            self.assertEqual(summary["schema"], SCHEMA)
            self.assertEqual(summary["catalog_status"], "recognized-no-stringtables")
            self.assertEqual(summary["catalogs_recognized"], 1)
            self.assertEqual(summary["matched_bundle_files"], 1)
            self.assertEqual(summary["unitypy_attempted_by_priority"]["addressables_dependency"], 1)
            self.assertEqual(summary["unitypy_parsed_by_priority"]["addressables_dependency"], 1)
            self.assertEqual(summary["unitypy_budget_held_by_priority"]["generic_bundle"], 1)

    def test_summarize_separates_parsed_failed_and_budget_held(self):
        rows = [
            (Path("Game_Data/a.bundle"), "Game_Data/a.bundle", None),
            (Path("Game_Data/b.bundle"), "Game_Data/b.bundle", None),
            (Path("Game_Data/c.bundle"), "Game_Data/c.bundle", None),
        ]
        plan = plan_walk(rows, "6000.3.17f1", "mono", "x64")
        summary = summarize(plan, [
            {"path": "Game_Data/a.bundle", "parse_state": "parsed"},
            {"path": "Game_Data/b.bundle", "parse_state": "parse_failed"},
            {"path": "Game_Data/c.bundle", "parse_state": "budget_held"},
        ])
        self.assertEqual(summary["unitypy_attempted_by_priority"]["generic_bundle"], 2)
        self.assertEqual(summary["unitypy_parsed_by_priority"]["generic_bundle"], 1)
        self.assertEqual(summary["unitypy_failed_by_priority"]["generic_bundle"], 1)
        self.assertEqual(summary["unitypy_budget_held_by_priority"]["generic_bundle"], 1)


if __name__ == "__main__":
    unittest.main()
