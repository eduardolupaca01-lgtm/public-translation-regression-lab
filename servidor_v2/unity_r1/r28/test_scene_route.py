import unittest
from types import SimpleNamespace
from unittest.mock import patch
import scene_route as r


def tmp(text):
    return {"m_GameObject":{"m_FileID":0,"m_PathID":11},
            "m_Script":{"m_FileID":1,"m_PathID":2},
            "m_text":text,"m_fontAsset":{"m_FileID":1,"m_PathID":3},
            "m_sharedMaterial":{"m_FileID":1,"m_PathID":4},
            "m_fontSize":40,"m_fontSizeMin":18,"m_fontSizeMax":50,
            "m_enableAutoSizing":True,"m_enableWordWrapping":True,
            "m_RaycastTarget":True,"m_isRichText":True}


class SceneContracts(unittest.TestCase):
    def test_only_exact_typed_menu_labels(self):
        trees={("scene",i):tmp(text) for i,text in enumerate(r.SOURCES)}
        trees[("scene",99)]=tmp("CREDITS")
        selected=r.find_targets(trees)
        self.assertEqual(set(selected),set(r.SOURCES))
        self.assertNotIn(("scene",99),[v[0] for v in selected.values()])

    def test_text_without_native_shape_is_rejected(self):
        trees={("scene",i):tmp(text) for i,text in enumerate(r.SOURCES)}
        trees[("scene",0)]={"m_text":"NEW GAME"}
        with self.assertRaisesRegex(ValueError,"not-tmp"):
            r.find_targets(trees)

    def test_duplicates_or_missing_labels_fail(self):
        trees={("scene",i):tmp(text) for i,text in enumerate(r.SOURCES)}
        trees[("scene",99)]=tmp("NEW GAME")
        with self.assertRaisesRegex(ValueError,"ambiguous"):
            r.find_targets(trees)
        del trees[("scene",99)];del trees[("scene",0)]
        with self.assertRaisesRegex(ValueError,"required"):
            r.find_targets(trees)

    def test_native_font_fit_is_required(self):
        trees={("scene",i):tmp(text) for i,text in enumerate(r.SOURCES)}
        trees[("scene",0)]["m_enableAutoSizing"]=False
        with self.assertRaisesRegex(ValueError,"autosizing"):
            r.find_targets(trees)

    def test_reuse_approved_words_and_preserve_uppercase(self):
        plan={"rows":[{"source":"New Game","answer":"Juego nuevo"},
                      {"source":"Settings","answer":"Configuración"},
                      {"source":"Continue","answer":"Continuar"}]}
        with patch.object(r.m.labels,"answer",side_effect=lambda row,v:v):
            self.assertEqual(r.answers(plan),{"NEW GAME":"JUEGO NUEVO",
                        "SETTINGS":"CONFIGURACIÓN","CONTINUE":"CONTINUAR"})
            plan["rows"].append({"source":"New game","answer":"Partida nueva"})
            with self.assertRaisesRegex(ValueError,"conflict"):
                r.answers(plan)

    def test_catalog_location_requires_real_scene_and_group_dependency(self):
        graph=SimpleNamespace(string_keys={r.SCENE:0},buckets=[[7]],
            location=lambda i:{"entry":i,"internal_id":r.SCENE,"type":"UnityEngine.ResourceManagement.ResourceProviders.SceneInstance"},
            dependencies=lambda i:[{"entry":9,"internal_id":"{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/menuscenes_scenes_assets/scenes/menus/mainmenu.unity_6b35390001874cc7cd930268526981e8.bundle"}],
            options=lambda i:{"size":100,"crc":123,"use_web_for_local":False})
        self.assertEqual(r.scene_bundle(graph)[:2],(9,"StandaloneWindows64/menuscenes_scenes_assets/scenes/menus/mainmenu.unity_6b35390001874cc7cd930268526981e8.bundle"))
        graph.dependencies=lambda i:[{"entry":9,"internal_id":"{UnityEngine.AddressableAssets.Addressables.RuntimePath}/StandaloneWindows64/foreign/scenes/menus/mainmenu.unity_6b35390001874cc7cd930268526981e8.bundle"}]
        with self.assertRaisesRegex(ValueError,"bundle-dependency"):
            r.scene_bundle(graph)
        graph.dependencies=lambda i:[{"entry":n,"internal_id":"{UnityEngine.AddressableAssets.Addressables.RuntimePath}/"+r.SCENE_BUNDLE} for n in (9,10)]
        with self.assertRaisesRegex(ValueError,"bundle-dependency"):
            r.scene_bundle(graph)


if __name__=="__main__":
    unittest.main()
