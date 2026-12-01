"""Controlled contracts only; genuine neural/render evidence stays in CI."""
import copy,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
import r32_memory as m
import r32_il2cpp as installer
import r32_transaction as t

def rows():
    return [{"role":r,"id":i+1,"source":"Source "+r,"answer":"Accepted "+r}
            for i,r in enumerate(m.ROLES)]

def quality(row,answer):
    if not isinstance(answer,str) or not answer.startswith("Accepted "):
        raise ValueError("invalid")

class ContextMemoryContracts(unittest.TestCase):
    def test_exact_neural_comparison(self):
        old=rows();audit=m.compare(old,copy.deepcopy(old),quality)
        self.assertEqual(audit["mode"],"exact-match")
        self.assertEqual(audit["matching_rows"],9)
        self.assertEqual(audit["different_rows"],[])
        self.assertFalse(audit["divergent_answers_installed"])

    def test_valid_difference_never_changes_approved_plan(self):
        old=rows();before=copy.deepcopy(old);live=copy.deepcopy(old)
        live[0]["answer"]="Accepted variant"
        audit=m.compare(old,live,quality)
        self.assertEqual(old,before)
        self.assertEqual(audit["different_rows"],["warning"])
        self.assertEqual(audit["mode"],"approved-memory-on-difference")
        self.assertEqual(audit["matching_rows"],8)
        self.assertFalse(audit["divergent_answers_installed"])
        self.assertEqual(audit["rows"][0]["approved_sha256"],m.hash_answer(old[0]["answer"]))
        self.assertEqual(audit["rows"][0]["live_sha256"],m.hash_answer(live[0]["answer"]))

    def test_invalid_missing_or_changed_source_held(self):
        old=rows()
        for mode in ("answer","source","id","missing","reorder"):
            live=copy.deepcopy(old)
            if mode=="answer":live[0]["answer"]="Rejected"
            elif mode=="source":live[0]["source"]="Wrong"
            elif mode=="id":live[0]["id"]=100
            elif mode=="missing":live.pop()
            else:live.reverse()
            with self.assertRaises(ValueError):m.compare(old,live,quality)

    def test_plan_approval_precedes_selection(self):
        old=rows();doc={"plan":{"rows":old}}
        with patch.object(installer.a,"validate",side_effect=ValueError("pin")):
            with self.assertRaisesRegex(ValueError,"CONTEXT_NEURAL_OUTPUT"):
                installer.select_context_memory(doc,old)
        with patch.object(installer.a,"validate",return_value=doc),patch.object(installer.a.extended,"check_answer",side_effect=quality):
            self.assertEqual(installer.select_context_memory(doc,old)["matching_rows"],9)

    def test_tampered_provenance_or_counts_refused(self):
        old=rows();good=m.compare(old,copy.deepcopy(old),quality)
        for key,value in (("approved_plan_sha256","0"*64),("matching_rows",8),
                          ("different_rows",["warning"]),("mode","approved-memory-on-difference"),
                          ("divergent_answers_installed",True)):
            bad=copy.deepcopy(good);bad[key]=value
            with self.assertRaises(ValueError):m.validate(bad,old)
        changed=copy.deepcopy(old);changed[0]["answer"]="Accepted another"
        with self.assertRaises(ValueError):m.validate(good,changed)

    def test_durable_memory_audit_and_exact_payloads(self):
        old=rows();live=copy.deepcopy(old);live[1]["answer"]="Accepted variant"
        audit=m.compare(old,live,quality)
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/"game";root.mkdir()
            side=root/"IA Traductora";side.mkdir();candidate=Path(d)/"candidate";candidate.mkdir()
            (root/"data").write_bytes(b"original")
            (candidate/"00-new.bin").write_bytes(b"approved")
            targets={"data":(t.sha(b"original"),t.sha(b"approved"))};pin="a"*64
            receipt=t.publish_cache(root,side,targets,candidate,pin,18,audit)
            self.assertEqual(receipt["schema"],"ia-unity-r32-journal-v2")
            self.assertEqual(receipt["context_memory"],audit)
            cache=side/t.CACHE
            original=t.inventory(root)
            for _ in range(2):
                self.assertEqual(t.transition(root,cache,original,targets,pin,True,lambda:None),"installed")
                self.assertEqual((root/"data").read_bytes(),b"approved")
                self.assertEqual(t.transition(root,cache,original,targets,pin,False,lambda:None),"restored")
            self.assertEqual(t.check_cache(cache,targets,pin)["context_memory"],audit)
            self.assertEqual(t.inventory(root),original)

if __name__=="__main__":unittest.main()
