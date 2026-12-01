import sys
import unittest
from pathlib import Path
from unittest.mock import patch

BASE = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BASE / "r41"))
sys.path.insert(0, str(BASE / "r42"))

from custom_collections import (
    SCHEMA,
    collect_semantic_custom_fields,
)
from r42_extended import is_player_facing_field


class R45SemanticCustomCollectionTests(unittest.TestCase):
    def collect(self, tree):
        return collect_semantic_custom_fields(tree, "resources.assets", is_player_facing_field)

    def test_reads_semantic_scalars_and_direct_string_collections(self):
        tree = {
            "m_Name": "InternalObject",
            "notificationMessage": "Quest completed",
            "dialogueLines": ["First line", "Second line"],
            "subtitleLines": [["Subtitle one", "Subtitle two"]],
            "textId": "quest.complete",
            "fontSize": "Internal sizing",
        }
        found, stats, issues = self.collect(tree)
        self.assertEqual(issues, [])
        values = [value.decode() if isinstance(value, bytes) else value for _, value, _ in found]
        self.assertEqual(values, [
            "First line", "Second line", "Quest completed",
            "Subtitle one", "Subtitle two",
        ])
        self.assertEqual(
            [kind for _, _, kind in found],
            [
                "r45_semantic_string_collection",
                "r45_semantic_string_collection",
                "r45_semantic_scalar_field",
                "r45_semantic_string_collection",
                "r45_semantic_string_collection",
            ],
        )
        self.assertEqual(stats["collection_fields_seen"], 2)
        self.assertEqual(stats["collection_value_candidates"], 4)
        self.assertEqual(stats["string_fields_ignored"], 3)
        self.assertNotIn("InternalObject", repr(found))
        self.assertNotIn("quest.complete", repr(found))

    def test_technical_and_unlabelled_string_arrays_are_not_read(self):
        tree = {
            "assetNames": ["scene-root", "panel-root"],
            "scriptPaths": ["Assets/UI/Menu.cs"],
            "arbitrary": ["Do not guess"],
            "dialogueLines": ["Visible dialogue"],
        }
        found, stats, issues = self.collect(tree)
        self.assertEqual(issues, [])
        self.assertEqual([value for _, value, _ in found], ["Visible dialogue"])
        self.assertEqual(stats["collection_values_ignored"], 4)

    def test_semantic_parent_does_not_make_nested_record_fields_semantic(self):
        tree = {
            "dialogueData": {
                "internalName": "ScriptObject",
                "lineText": "A visible line",
                "assetGuid": "guid-internal",
            },
        }
        found, stats, issues = self.collect(tree)
        self.assertEqual(issues, [])
        self.assertEqual([value for _, value, _ in found], ["A visible line"])
        self.assertEqual(found[0][0], "dialogueData/lineText")
        self.assertNotIn("ScriptObject", repr(found))
        self.assertNotIn("guid-internal", repr(found))

    def test_semantic_array_of_records_uses_each_record_field_name(self):
        tree = {
            "choiceOptions": [
                {"m_Text": "Accept", "id": "choice.accept"},
                {"optionLabel": "Cancel", "internalName": "CancelButton"},
            ],
        }
        found, stats, issues = self.collect(tree)
        self.assertEqual(issues, [])
        self.assertEqual([value for _, value, _ in found], ["Accept", "Cancel"])
        self.assertTrue(all(kind == "r45_semantic_scalar_field" for _, _, kind in found))
        self.assertNotIn("choice.accept", repr(found))
        self.assertNotIn("CancelButton", repr(found))

    def test_string_arrays_under_technical_fields_remain_ignored_even_if_nested(self):
        tree = {
            "m_Metadata": {
                "entryNames": ["This parent is technical"],
                "ids": ["id-a", "id-b"],
            },
            "m_Name": ["Internal A", "Internal B"],
        }
        found, stats, issues = self.collect(tree)
        self.assertEqual(issues, [])
        self.assertEqual(found, [])
        self.assertEqual(stats["string_fields_ignored"], 5)

    def test_depth_node_and_path_limits_are_reported(self):
        nested = {"dialogueLines": ["Hello"]}
        for _ in range(5):
            nested = {"container": nested}
        with patch("custom_collections.MAX_DEPTH", 2):
            _, _, issues = self.collect(nested)
        self.assertIn("UNITY_R45_CUSTOM_COMPONENT_DEPTH_LIMIT", {row["code"] for row in issues})

        with patch("custom_collections.MAX_NODES", 2):
            _, _, issues = self.collect({"dialogueLines": ["A", "B", "C"]})
        self.assertIn("UNITY_R45_CUSTOM_COMPONENT_NODE_BUDGET_LIMIT", {row["code"] for row in issues})

        long_key = "dialogue" + ("x" * 1100)
        with patch("custom_collections.MAX_FIELD_PATH_CHARS", 64):
            _, _, issues = self.collect({long_key: ["Hello"]})
        self.assertIn("UNITY_R45_CUSTOM_FIELD_PATH_LIMIT", {row["code"] for row in issues})

    def test_entry_limit_is_fail_closed(self):
        with patch("custom_collections.MAX_ENTRIES", 1):
            found, _, issues = self.collect({"dialogueLines": ["A", "B"]})
        self.assertEqual(len(found), 1)
        self.assertIn("UNITY_R45_CUSTOM_COMPONENT_ENTRY_LIMIT", {row["code"] for row in issues})

    def test_invalid_tree_is_reported(self):
        found, stats, issues = collect_semantic_custom_fields(
            ["not", "a", "mapping"], "resources.assets", is_player_facing_field
        )
        self.assertEqual(found, [])
        self.assertEqual(issues[0]["code"], "UNITY_R45_CUSTOM_TREE_NOT_MAPPING")

    def test_result_is_deterministic_and_json_safe(self):
        tree = {"subtitleLines": ["One", "Two"], "dialogueText": "Hello"}
        first = self.collect(tree)
        second = self.collect(tree)
        self.assertEqual(first, second)
        self.assertEqual(SCHEMA, "ia-unity-r45-semantic-custom-collection-reader-v1")


if __name__ == "__main__":
    unittest.main()
