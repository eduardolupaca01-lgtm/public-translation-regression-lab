"""Controlled contracts for exact source scope, not native evidence."""
import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import quest_extension as q
import inventory_extension as il
import plan as p

class Contracts(unittest.TestCase):
    def test_message_source_pin_and_actions(self):
        name="_TUTOR__";raw=b"Quest: _TUTOR__\nDisplayName: Tutorial\nQRC:\n\nMessage:  1012\n<ce> Page 1\n<ce>\n<ce> Press Escape.\n\nQBN:\n\nsay 1012\n"
        with self.assertRaisesRegex(ValueError,"blob"):q.row(raw,name,1012,"say","say 1012")
        with patch.object(q,"verify_source",return_value=raw.decode("utf8")):
            row=q.row(raw,name,1012,"say","say 1012")
            self.assertEqual(row["paragraphs"],["Page 1","Press Escape."])
            with self.assertRaises(ValueError):q.row(raw,name,1012,"say","say 1025")
    def test_inventory_discovery_excludes_metadata_and_wrong_identity(self):
        records={}
        for spec in il.SPECS:
            table,ident,role,source,_=spec
            if source is None:source="Hawaiian Pizza is a very common dish on this island. It has pineapple and tomato."
            records.setdefault(table,{"entries":[]})["entries"].append({"table":table,"id":ident,
                "source":source,"key":role,"path_id":1,"asset":"table.asset","bundle":"StandaloneWindows64/test.bundle","plain":True})
        rows=il.discover(records);self.assertEqual(len(rows),10)
        bad=copy.deepcopy(records);bad[il.NAMES]["entries"][0]["plain"]=False
        with self.assertRaises(ValueError):il.discover(bad)
        bad=copy.deepcopy(records);bad[il.DESC]["entries"][0]["source"]="Wrong value"
        with self.assertRaises(ValueError):il.discover(bad)
    def test_inventory_semantics(self):
        row={"role":"ginger","source":"Ginger"}
        self.assertEqual(il.answer(row,"Jengibre"),"Jengibre")
        for value in ("Ginger","Manzana",""):
            with self.assertRaises(ValueError):il.answer(row,value)
    def test_previous_gates_are_not_universal(self):
        with self.assertRaises(ValueError):p.prior_gate({"pass":True},{"pass":True})
    def test_plan_binds_rows_and_discovery(self):
        doc={"schema":"unity-r34-discovery-v1","r32_run":p.R32_RUN,"r33_run":p.R33_RUN,
             "mono":[{"id":i} for i in range(3)],"il2cpp":[{"id":i} for i in range(10)]}
        plan={"schema":"unity-r34-opus-v1","discovery_sha256":p.sha(doc),"model":"r15-file-"+"a"*64,
              "mono":[{**r,"answers":["answer"]} for r in doc["mono"]],"il2cpp":[{**r,"answer":"answer"} for r in doc["il2cpp"]],
              "neural_calls":{"mono":5,"il2cpp":10},"cache_reopen_calls":0}
        self.assertEqual(p.translated(doc,plan),plan)
        for key in ("mono","il2cpp"):
            bad=copy.deepcopy(plan);bad[key][0]["id"]=999
            with self.assertRaises(ValueError):p.translated(doc,bad)
        bad=copy.deepcopy(plan);bad["cache_reopen_calls"]=1
        with self.assertRaises(ValueError):p.translated(doc,bad)
if __name__=="__main__":unittest.main()
