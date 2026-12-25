from struct import pack, pack_into
import unittest
from catalogs import FormatError
from zen_profile import parse_header


class ZenTests(unittest.TestCase):
    def test_header_bounds_and_class(self):
        # Tiny synthetic UE5.2-style summary and one export. This is not a game asset.
        names = pack("<IIQ", 1, 4, 0) + bytes(8) + b"\0\4Demo"
        exp = 44+len(names)
        bundle = exp+72
        graph = bundle+16
        head = graph
        cooked = 512
        class_id = (1<<62)+7
        summary = pack("<11I", 0,head,0,0,0x80002200,cooked,exp,exp,exp,bundle,graph)
        entry = pack("<QQIIQQQQQIB", cooked,3,0,0,0,class_id,0,0,0,0,0)+bytes(3)
        header = summary + names + entry + bytes(16)
        flags, exports = parse_header(header, head+3, {class_id:"DataTable"})
        self.assertEqual(flags,0x80002200)
        self.assertEqual((exports[0].name,exports[0].class_name,exports[0].offset,exports[0].size),("Demo","DataTable",head,3))
        with self.assertRaises(FormatError):
            parse_header(header, head+2,{class_id:"DataTable"})


if __name__ == "__main__":
    unittest.main()
