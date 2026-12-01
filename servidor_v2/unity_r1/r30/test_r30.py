import tempfile,unittest,time,subprocess
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch
from PIL import Image
import r30_assets as a
import r30_translate as tr
import r30_visual as vis
from choice_reader import ChoiceReader

HEADER="level\tpage_num\tblock_num\tpar_num\tline_num\tword_num\tleft\ttop\twidth\theight\tconf\ttext\n"
def row(text,x,y,line,n):
    return "5\t1\t1\t1\t%d\t%d\t%d\t%d\t20\t14\t95\t%s\n"%(line,n,x,y,text)

def records():
    result={}
    for table,ident,role,source,_,priority in a.SPECS:
        result.setdefault(table,{"entries":[]})["entries"].append({"table":table,"id":ident,"key":role,
            "source":source,"bundle":"StandaloneWindows64/table.bundle","asset":"assets/table.asset","path_id":12,"plain":True})
    return result

class Scope(unittest.TestCase):
    def test_real_id_selection_rejects_missing_ambiguous_and_changed_source(self):
        r=records();self.assertEqual(len(a.discover_rows(r)),9)
        r["UI Misc_en"]["entries"][0]["source"]="Different warning"
        with self.assertRaises(ValueError):a.discover_rows(r)
        r=records();r["UI Misc_en"]["entries"].append(r["UI Misc_en"]["entries"][0])
        with self.assertRaises(ValueError):a.discover_rows(r)
        r=records();r["InventoryMisc_en"]["entries"][0]["plain"]=False
        with self.assertRaises(ValueError):a.discover_rows(r)
    def test_semantics_and_no_empty_or_wrong_language(self):
        r=a.discover_rows(records())[0]
        self.assertRaises(ValueError,a.check_answer,r,"Hola.")
        self.assertRaises(ValueError,a.check_answer,r,r["source"])
        self.assertRaises(ValueError,a.check_answer,r,None)
    def test_prior_native_gate_not_self_asserted(self):
        with self.assertRaises(ValueError):a.validate_r29({"pass":True})
    def test_multiline_full_match_no_prefix_or_reordered(self):
        t=HEADER+row("Todo",10,10,1,1)+row("el",40,10,1,2)+row("progreso",10,30,2,1)+row("borrado",45,30,2,2)
        found=vis.locate_sequence(t,"Todo el progreso borrado",(100,200,300,400),1)
        self.assertEqual(len(found),1)
        self.assertEqual(found[0]["bounds"],[110,210,165,244])
        self.assertEqual(vis.locate_sequence(t,"Todo el progreso será borrado",(100,200,300,400),1),[])
        self.assertEqual(vis.locate_sequence(t,"borrado progreso",(100,200,300,400),1),[])
    def test_same_frame_exact_negative_language(self):
        t=HEADER+row("Resume",10,10,1,1)
        image=Image.new("RGB",(100,100),"white")
        r=SimpleNamespace(read=lambda *args:t)
        v=vis.read_frame(r,image,{"resume":(0,0,100,100)},{"resume":"Continuación"},{"resume":"Resume"},10**12)
        self.assertTrue(v["conflict"]);self.assertFalse(v["hits"])
    def test_ambiguous_phrase_refused(self):
        t=HEADER+row("Menú",10,10,1,1)+row("Menú",50,10,1,2)
        image=Image.new("RGB",(100,100),"white");r=SimpleNamespace(read=lambda *args:t)
        v=vis.read_frame(r,image,{"back":(0,0,100,100)},{"back":"Menú"},{"back":"Menu back"},10**12)
        self.assertTrue(v["conflict"]);self.assertFalse(v["hits"])
    def test_regions_stay_inside_real_client(self):
        for w,h in ((960,720),(1024,768)):
            for box in vis.pause_details(w,h).values():
                x0,y0,x1,y1=box;self.assertTrue(0<=x0<x1<=w and 0<=y0<y1<=h)

    def test_rotated_title_region_covers_every_authored_corner(self):
        # Old crop started at panel top y=160/170, clipping the title
        # extending above it. Both measured client sizes must include it.
        for w,h in ((960,720),(1024,768)):
            boxes=vis.pause_details(w,h)
            title=boxes["pause-title"];message=boxes["pause-message"]
            old_top=h/2-300*h/1080
            self.assertLess(title[1],old_top)
            for x,y in vis.title_corners(w,h):
                self.assertTrue(title[0]<=x<=title[2] and title[1]<=y<=title[3])
            self.assertLessEqual(title[3],message[1])
            self.assertLessEqual(message[3],boxes["resume"][1])
            self.assertTrue(message[1]<h/2-138.63992*h/1080<message[3])

    def test_title_cannot_be_certified_by_description_reading(self):
        img=Image.new("RGB",(960,720),"white")
        regions=vis.pause_details(*img.size)
        regions={k:regions[k] for k in ("pause-title","pause-message")}
        t=HEADER+row("Take",10,10,1,1)+row("your",40,10,1,2)+row("time.",70,10,1,3)
        reader=SimpleNamespace(read=lambda *args:t)
        result=vis.read_frame(reader,img,regions,
            {"pause-title":"Hold on !","pause-message":"Take your time."},
            {"pause-title":"Espera","pause-message":"Tómate tu tiempo."},10**12)
        self.assertEqual(set(result["hits"]),{"pause-message"})
        self.assertFalse(result["conflict"])
        self.assertTrue(result["complete"])

    def test_deskew_bounds_are_back_in_real_client(self):
        region=vis.pause_details(960,720)["pause-title"]
        size=(region[2]-region[0],region[3]-region[1])
        matrix=vis.title_affine(size)
        cx,cy=size[0]/2,size[1]/2
        a,b,c,d,e,f=matrix
        self.assertAlmostEqual(a*cx+b*cy+c,cx)
        self.assertAlmostEqual(d*cx+e*cy+f,cy)
        # A reading near the center can be mapped without using a
        # transformed screenshot as a substitute for native coordinates.
        t=HEADER+row("Hold",int(cx)-35,int(cy)-8,1,1)+row("on",int(cx)-5,int(cy)-8,1,2)
        hits=vis.locate_sequence(t,"Hold on !",region,1,matrix)
        self.assertEqual(len(hits),1)
        x0,y0,x1,y1=hits[0]["bounds"]
        self.assertTrue(region[0]<=x0<x1<=region[2] and region[1]<=y0<y1<=region[3])
        self.assertIsNone(vis.mapped_bounds(0,0,1,1,region,1,matrix))

    def test_deskew_is_only_a_title_variant_and_no_click_transform(self):
        img=Image.new("RGB",(960,720),"white")
        regions=vis.pause_details(*img.size)
        title=list(vis.variants_for("pause-title",img,regions["pause-title"]))
        self.assertTrue(any(name.startswith("deskew") and psm==7 and matrix is not None
                            for name,_,psm,matrix in title))
        for key in ("resume","settings","back","pause-message"):
            self.assertTrue(all(matrix is None for _,_,_,matrix in vis.variants_for(key,img,regions[key])))

    def test_source_short_choice_geometry_is_inside_each_button(self):
        for w,h in ((960,720),(1024,768)):
            regions=vis.popup_regions(w,h)
            for role in ("confirm","continue"):
                outer=regions[role]
                full=vis.choice_box(w,h,role,outer)
                center=vis.choice_box(w,h,role,outer,True)
                self.assertTrue(outer[0]<full[0]<=center[0]<center[2]<=full[2]<outer[2])
                self.assertTrue(outer[1]<full[1]<full[3]<outer[3])
                self.assertLess(full[3]-full[1],outer[3]-outer[1])
            self.assertLess(regions["confirm"][2],regions["continue"][0])

    def test_short_variants_no_expected_word_in_reader_and_bounded_pixels(self):
        img=Image.new("RGB",(960,720),(120,80,30))
        box=vis.popup_regions(*img.size)["confirm"]
        result=list(vis.scan_variants("confirm",img,box,"Yes","Sí"))
        self.assertTrue(any(name.startswith("choice-") and psm==8 for name,_,psm,_,_,_ in result))
        self.assertTrue(any(name.startswith("choice-") and psm==13 for name,_,psm,_,_,_ in result))
        self.assertTrue(all(im.width*im.height*scale*scale<=vis.MAX_PIXELS for _,im,_,_,_,scale in result))
        ordinary=list(vis.scan_variants("confirm",img,box,"New Game","Juego nuevo"))
        self.assertFalse(any(name.startswith("choice-") for name,_,_,_,_,_ in ordinary))

    def test_padded_word_bounds_map_to_the_real_capture_and_reject_padding(self):
        box=(300,500,400,530)
        scale=4;pad=8
        affine=(1,0,-pad,0,1,-pad)
        size=((100+2*pad)*scale,(30+2*pad)*scale)
        t=HEADER+row("Yes",80,60,1,1)
        hits=vis.locate_sequence(t,"Yes",box,scale,affine,size)
        self.assertEqual(len(hits),1)
        self.assertEqual(hits[0]["bounds"],[312,507,317,511])
        self.assertEqual(vis.locate_sequence(HEADER+row("Yes",0,0,1,1),"Yes",box,scale,affine,size),[])

    def test_blank_button_remains_missing_and_wrong_language_refuses(self):
        img=Image.new("RGB",(960,720),"white")
        box=vis.popup_regions(*img.size)["confirm"]
        empty=vis.read_frame(SimpleNamespace(read=lambda *args:HEADER),img,
            {"confirm":box},{"confirm":"Sí"},{"confirm":"Yes"},10**12)
        self.assertFalse(empty["hits"]);self.assertFalse(empty["conflict"])
        wrong=vis.read_frame(SimpleNamespace(read=lambda *args:HEADER+row("Yes",30,20,1,1)),img,
            {"confirm":box},{"confirm":"Sí"},{"confirm":"Yes"},10**12)
        self.assertTrue(wrong["conflict"]);self.assertFalse(wrong["hits"])

    def test_short_reader_transport_is_bounded_and_unbiased(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);exe=root/"tesseract.exe";exe.write_bytes(b"fixture")
            data=root/"tessdata";data.mkdir()
            for lang in ("eng","spa"):(data/(lang+".traineddata")).write_bytes(b"fixture")
            reader=ChoiceReader(root,{"R25_TESSERACT_EXE":str(exe),"R25_TESSDATA_DIR":str(data)})
            img=Image.new("L",(100,60),255)
            def fake(args,**kw):
                self.assertEqual(kw["stdin"],subprocess.DEVNULL)
                self.assertEqual(kw["stdout"],subprocess.DEVNULL)
                self.assertEqual(kw["env"]["OMP_THREAD_LIMIT"],"1")
                self.assertNotIn("tessedit_char_whitelist"," ".join(args))
                self.assertIn(args[args.index("--psm")+1],("8","13"))
                Path(args[2]).with_suffix(".tsv").write_text(HEADER,encoding="utf8")
                return SimpleNamespace(returncode=0)
            with patch("choice_reader.subprocess.run",side_effect=fake):
                for psm in (8,13):
                    self.assertEqual(reader.read(img,psm,time.monotonic()+30,"contract"),HEADER)
            self.assertEqual(reader.metrics()["counts"],{"completed":2})
            self.assertFalse(list(root.glob("ocr-*")))

if __name__=="__main__":unittest.main()
