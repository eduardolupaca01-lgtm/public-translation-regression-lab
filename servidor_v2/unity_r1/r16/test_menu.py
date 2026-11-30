import unittest
from menu_table import read_menu,translate,apply,KEYS
RAW=b"\xef\xbb\xbf- comment\r\n\r\nschema: *key,text\r\nexit,   Exit\r\nhiddenFolders,   Show Hidden Folders\r\nother,   Keep it, intact\r\n"
class MenuTests(unittest.TestCase):
    def plan(self):return translate(RAW,lambda lang,text:{"Exit":"Salir","Show Hidden Folders":"Mostrar carpetas ocultas"}[text])
    def test_preserve_unselected_bytes_and_restore(self):
        result=apply(RAW,self.plan())
        self.assertEqual(result,RAW.replace(b"Exit\r\n",b"Salir\r\n").replace(b"Show Hidden Folders",b"Mostrar carpetas ocultas"))
        self.assertEqual(read_menu(result)["other"],"Keep it, intact")
    def test_wrong_version_or_keys_or_unsafe_answer(self):
        plan=self.plan()
        self.assertRaises(ValueError,apply,RAW+b"\r\n",plan)
        for invalid in ("Salir, ahora","Salir\notro","Salir // comentario","Exit","Hola"):
            plan=self.plan();plan["translated"]["exit"]=invalid
            self.assertRaises(ValueError,apply,RAW,plan)
        plan=self.plan();plan["translated"]["other"]="No"
        self.assertRaises(ValueError,apply,RAW,plan)
    def test_duplicate_or_wrong_schema(self):
        self.assertRaises(ValueError,read_menu,RAW+b"exit,again\r\n")
        self.assertRaises(ValueError,read_menu,RAW.replace(b"schema: *key,text",b"schema: *id,value"))
if __name__=="__main__":unittest.main()
