import json
import struct
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE.parent / "r27"))
sys.path.insert(0, str(HERE.parent / "r40"))
sys.path.insert(0, str(HERE.parent / "r35"))

from binary_catalog import MAGIC, parse_binary_catalog
from catalog_discovery import discover_catalogs_from_rows, family_catalog_summary, parse_catalog_payload
from test_resource_planner import addressables_graph_fixture


def binary_catalog_fixture(version=3):
    buffer = bytearray(b"\0" * 32)

    def append(raw):
        offset = len(buffer)
        buffer.extend(raw)
        return offset

    def string(value):
        raw = value.encode("ascii")
        buffer.extend(struct.pack("<I", len(raw)))
        offset = len(buffer)
        buffer.extend(raw)
        return offset

    def array(items, fmt):
        raw = b"".join(
            struct.pack(fmt, *item) if isinstance(item, tuple) else struct.pack(fmt, item)
            for item in items
        )
        buffer.extend(struct.pack("<I", len(raw)))
        offset = len(buffer)
        buffer.extend(raw)
        return offset

    def type_data(class_name, assembly="Unity.ResourceManager"):
        return append(struct.pack("<II", string(assembly), string(class_name)))

    string_type = type_data("System.String", "mscorlib")
    key_string = string("StringTable_en")
    key_string_object = append(struct.pack("<IH2x", key_string, 0))
    key_object = append(struct.pack("<II", string_type, key_string_object))

    stringtable_type = type_data("UnityEngine.Localization.Tables.StringTable", "Unity.Localization")
    bundle_type = type_data("UnityEngine.ResourceManagement.ResourceLocations.IAssetBundleResource")
    bundle_id = string("{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/localization.bundle")
    bundle_primary = string("localization.bundle")
    bundle_provider = string("AssetBundleProvider")
    bundle_data = append(struct.pack(
        "<IIIIiII", bundle_primary, bundle_id, bundle_provider, 0xFFFFFFFF,
        0, 0xFFFFFFFF, bundle_type,
    ))
    dependency_set = array([bundle_data], "<I")
    table_id = string("Assets/Localization/English.asset")
    table_primary = string("StringTable_en")
    table_provider = string("BundledAssetProvider")
    table_data = append(struct.pack(
        "<IIIIiII", table_primary, table_id, table_provider, dependency_set,
        0, 0xFFFFFFFF, stringtable_type,
    ))
    location_set = array([table_data], "<I")
    keys_offset = array([(key_object, location_set)], "<II")
    header = struct.pack(
        "<ii6I", MAGIC, version, keys_offset, 0xFFFFFFFF, 0xFFFFFFFF,
        0xFFFFFFFF, 0xFFFFFFFF, 0xFFFFFFFF,
    )
    buffer[:32] = header
    return bytes(buffer)


class R51CatalogDiscoveryTests(unittest.TestCase):
    def test_json_catalog_is_recognized_by_content_not_exact_filename(self):
        result = parse_catalog_payload(
            addressables_graph_fixture(), "StreamingAssets/aa/catalog_6000.json"
        )
        self.assertIsNotNone(result)
        self.assertEqual(result["format"], "json")
        self.assertEqual(result["stringtable_addresses"], 1)
        self.assertEqual(
            result["stringtable_bundle_references"],
            ["standalonewindows64/localization.bundle"],
        )

    def test_binary_catalog_reads_typed_stringtable_dependencies(self):
        result = parse_binary_catalog(binary_catalog_fixture(), "StreamingAssets/aa/catalog.bin")
        self.assertIsNotNone(result)
        self.assertEqual(result["format"], "binary")
        self.assertEqual(result["stringtable_addresses"], 1)
        self.assertEqual(
            result["stringtable_bundle_references"],
            ["standalonewindows64/localization.bundle"],
        )

    def test_unknown_binary_catalog_version_is_not_promoted_to_evidence(self):
        self.assertIsNone(parse_binary_catalog(binary_catalog_fixture(version=99)))

    def test_direct_binary_catalog_is_discovered_by_signature(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Game_Data/StreamingAssets/aa/catalog.bin"
            path.parent.mkdir(parents=True)
            path.write_bytes(binary_catalog_fixture())
            result = discover_catalogs_from_rows([
                (path, "Game_Data/StreamingAssets/aa/catalog.bin", None)
            ])
        self.assertEqual(result["catalog_status"], "recognized-stringtables")
        self.assertEqual(result["catalog_format"], "binary")

    def test_catalog_embedded_in_bundle_is_discovered_with_a_bounded_probe(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Game_Data/StreamingAssets/aa/StandaloneWindows64/0001.bundle"
            path.parent.mkdir(parents=True)
            path.write_bytes(b"UnityFS" + b"x" * 128)
            evidence = {
                "recognized": True, "limited": False, "format": "embedded-binary",
                "path": "Game_Data/StreamingAssets/aa/StandaloneWindows64/0001.bundle",
                "bundle_references": ["standalonewindows64/localization.bundle"],
                "stringtable_bundle_references": ["standalonewindows64/localization.bundle"],
                "stringtable_addresses": 1, "stringtable_graph_limited": False,
            }
            rows = [(path, "Game_Data/StreamingAssets/aa/StandaloneWindows64/0001.bundle", None)]
            with patch("catalog_discovery._embedded_catalogs", return_value=[evidence]):
                result = discover_catalogs_from_rows(rows)
        self.assertEqual(result["catalog_status"], "recognized-stringtables")
        self.assertEqual(result["catalog_format"], "embedded-binary")
        self.assertEqual(result["catalog_probe_count"], 1)

    def test_remote_settings_are_reported_without_downloading(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "Game_Data/StreamingAssets/aa/settings.json"
            path.parent.mkdir(parents=True)
            path.write_text(json.dumps({
                "m_CatalogLocations": [{
                    "m_InternalId": "https://cdn.example.invalid/game/catalog.bin"
                }]
            }), encoding="utf8")
            result = discover_catalogs_from_rows([
                (path, "Game_Data/StreamingAssets/aa/settings.json", None)
            ])
        self.assertTrue(result["remote_catalog_configured"])
        self.assertEqual(result["catalog_status"], "remote-catalog-configured")

    def test_bundle_probe_limit_is_reported(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            rows = []
            for index in range(70):
                path = root / f"Game_Data/StreamingAssets/aa/{index:03d}.bundle"
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_bytes(b"UnityFS" + b"x" * 64)
                rows.append((path, f"Game_Data/StreamingAssets/aa/{index:03d}.bundle", None))
            with patch("catalog_discovery._embedded_catalogs", return_value=[]):
                result = discover_catalogs_from_rows(rows)
        self.assertEqual(result["catalog_probe_count"], 64)
        self.assertTrue(result["catalog_probe_limited"])
        self.assertEqual(result["catalog_status"], "not-found-probe-limited")

    def test_unsafe_or_remote_bundle_ids_are_rejected(self):
        from catalog_graph import local_bundle
        for value in (
            "https://cdn.example.invalid/a.bundle",
            "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/../outside.bundle",
            "{UnityEngine.AddressableAssets.Addressables.RuntimePath}/C:/outside.bundle",
        ):
            with self.assertRaises(ValueError):
                local_bundle(value)

    def test_family_summary_uses_cross_version_discovery(self):
        with patch("catalog_discovery.discover_catalogs_from_rows", return_value={
            "stringtable_addresses": 2, "catalogs_recognized": 1,
            "catalog_status": "recognized-stringtables",
        }):
            with tempfile.TemporaryDirectory() as temp:
                (Path(temp) / "Game_Data/StreamingAssets").mkdir(parents=True)
                with patch("readers._walk", return_value=[]):
                    status, count = family_catalog_summary(temp, "Game_Data")
        self.assertEqual(status, "local-json-stringtable-candidate")
        self.assertEqual(count, 2)


if __name__ == "__main__":
    unittest.main()
