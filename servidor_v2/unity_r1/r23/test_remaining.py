import unittest
from remaining_matrix import load
import real_matrix as old
class Tests(unittest.TestCase):
    def test_no_repetition_and_full_published_windows_matrix(self):
        rows=load();prior=old.load_manifest()
        keys=lambda rs:{(x["version"],x["variant"]) for x in rs}
        self.assertFalse(keys(rows)&keys(prior))
        self.assertEqual(len(keys(rows)|keys(prior)),64)
        self.assertEqual(len({x["version"] for x in rows+prior}),27)
    def test_both_architectures_and_backends(self):
        rows=load()
        self.assertEqual({x["arch"] for x in rows},{"x86","x64"})
        self.assertEqual({x["backend"] for x in rows},{"mono","il2cpp"})
        self.assertTrue(any(x["variant"].endswith("-master") for x in rows))
        self.assertEqual({x["version"].split(".")[0] for x in rows}|{x["version"].split(".")[0] for x in old.load_manifest()},{"5","2017","2018","2019","2020","2021","2022","2023","6000"})
if __name__=="__main__":unittest.main()
