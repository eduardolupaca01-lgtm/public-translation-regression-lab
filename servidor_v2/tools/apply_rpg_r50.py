#!/usr/bin/env python3
"""R50 on the verified R49 Fix2 assembly: Japanese RPG-only recovery."""
import hashlib,json
from pathlib import Path
import apply_rpg_r49_fix2 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r50-japanese-source-state.json"
PLUGIN="plugin/IATraductora.js"
WORKER="worker/IATraductora.py"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
VX="vxace/IATraductoraVXACE.rb"
XP="rpgxp/IATraductoraXP.rb"
BUILD="RPG-MVMZ-R50-JA-20261206"
BASE_PLUGIN_SHA="447e083c6f257766c14c8b724530494572e738030dc65115b143e321ae731de1"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R50_ANCHOR:"+a[:120])
    return s.replace(a,b,1)
def within(s,a,b,old,new):
    i=s.index(a);j=s.index(b,i+len(a));return s[:i]+once(s[i:j],old,new)+s[j:]
def patch_plugin(s,helper):
    s=once(s,'var BUILD_ID="RPG-MVMZ-R49-JA-FIX2-20261206";','var BUILD_ID="'+BUILD+'";')
    s=once(s,'function r49RoleLabel(raw){',helper+'\nfunction r49RoleLabel(raw){\n    var extended=r50RoleLabel(raw);if(extended!==null)return extended;')
    s=within(s,'function projectedSpeakerName(raw){','function protectMZName', '    var role=r49RoleLabel(raw);','    var compound=r50AuthoredName(raw);if(compound!==null)return compound;\n    var role=r49RoleLabel(raw);')
    s=once(s,'return (r49RoleLabel(base)||r48NameReading(base)||base)+suffix;','return (r50AuthoredName(base)||r49RoleLabel(base)||r48NameReading(base)||base)+suffix;')
    s=once(s,'        var shown=r48NameReading(raw);','        var shown=r50AuthoredName(raw)||r48NameReading(raw);')
    s=once(s,'function hookNativeSurface(){\n    r48InstallBitmapGlyphs();\n    r49InstallNativeHooks();','function hookNativeSurface(){\n    r48InstallBitmapGlyphs();\n    r49InstallNativeHooks();r50InstallChoiceHelp();')
    s=once(s,'function stableDisplay(text,identity){\n    if(typeof text!=="string"||!text)return null;','function stableDisplay(text,identity){\n    if(typeof text!=="string"||!text)return null;\n    var r50=r50Fixed(text);if(r50!==null)return r50;')
    s=once(s,'    if(source==="ja"&&(spuriousLaughter(original,result)||spuriousApplause(original,result)||r24FragmentNoise(original,result)))return false;',
           '    if(source==="ja"&&r50SemanticReason(original,result)){r50Stats.semanticRejected++;return false;}\n    if(source==="ja"&&(spuriousLaughter(original,result)||spuriousApplause(original,result)||r24FragmentNoise(original,result)))return false;')
    s=once(s,'                        $gameMessage._texts=old.split("\\n");state.shown++;',
           '                        if(source==="ja"&&r49HelpState(this))projection={message:$gameMessage,raw:rawText,text:old,used:false,scripted:true};\n                        else {$gameMessage._texts=old.split("\\n");state.shown++;}')
    s=once(s,'        var ops=planNativeWords(parsed,stage,win,g);\n        if(!ops)return false;',
           '        var ops=planNativeWords(parsed,stage,win,g);\n        if(!ops&&ticket.r49Help&&ticket.source==="ja"&&Number(stage.fontSize)>16){\n            var originalSize=Number(stage.fontSize);\n            for(var attempt=1;attempt<=3&&!ops;attempt++){\n                stage.fontSize=Math.max(14,Math.floor(originalSize*(1-attempt*0.1)));\n                ops=planNativeWords(parsed,stage,win,g);\n            }\n        }\n        if(!ops)return false;')
    s=once(s,'        r49Stats:r49Stats,r49Role:r49RoleLabel,','        r50Stats:r50Stats,r50Fixed:r50Fixed,r50Role:r50RoleLabel,r50Name:function(raw){literalSpeakerLabel(raw);return r50AuthoredName(raw);},r50Semantic:r50SemanticReason,\n        r49Stats:r49Stats,r49Role:r49RoleLabel,')
    return s
def patch_worker(s,helper):
    s=once(s,'def normalize_ja_digits(text):',helper+'\ndef normalize_ja_digits(text):')
    s=once(s,'            def choose(original,result):','''            r50_profile=bool(getattr(self,"r49_rpg_japanese",False))
            quality=r50_quality_reason if r50_profile else native_quality_reason
            def choose(original,result):''')
    s=once(s,'                    if getattr(self,"r49_rpg_japanese",False):output=r49_fix2_rpg_numeric_surface(lang,original,output)\n                    if native_quality_reason(lang,original,output) is None:',
           '                    if r50_profile:\n                        output=r50_surface(lang,original,r49_fix2_rpg_numeric_surface(lang,original,output))\n                    if quality(lang,original,output) is None:')
    s=once(s,'                            if native_quality_reason(lang,original,combined) is None:',
           '                            if quality(lang,original,combined) is None:')
    s=once(s,'                    variants=r49_fix2_counter_variants(original)','                    variants=r50_variants(original)')
    anchor='            # A beam can repeat despite the ordinary N-best search. For'
    s=once(s,anchor,'''            # A decorated Japanese display line is recovered only as a
            # complete result, preserving every literal ornament and count.
            if lang=="ja" and r50_profile:
                for i,answer in enumerate(answers):
                    if answer is not None:continue
                    original=texts[i]
                    pieces=r50_decoration_parts(original)
                    if pieces is None:continue
                    indexes=[j for j in range(0,len(pieces),2) if pieces[j].strip()]
                    encoded_parts=[encode_source(source,pieces[j].strip(),eos) for j in indexes]
                    if not encoded_parts or any(not p for p in encoded_parts):continue
                    try:
                        options=dict(kwargs,beam_size=4,num_hypotheses=4,disable_unk=True,
                                     max_decoding_length=max(decoding_budget(lang,len(p)) for p in encoded_parts))
                        candidates=model.translate_batch(encoded_parts,**options)
                        if len(candidates)!=len(indexes):continue
                        translated=[choose(pieces[j].strip(),c) for j,c in zip(indexes,candidates)]
                        if any(v is None for v in translated):continue
                        for j,v in zip(indexes,translated):
                            raw=pieces[j]
                            pieces[j]=raw[:len(raw)-len(raw.lstrip())]+v+raw[len(raw.rstrip()):]
                        result="".join(pieces)
                        if quality(lang,original,result) is None:answers[i]=result
                    except (RuntimeError,ValueError,TypeError):
                        pass
'''+anchor)
    s=once(s,'    def get(self,key,lang,text):','''    def quality(self,lang,text,output):
        validator=r50_quality_reason if getattr(self,"r50_rpg",False) else native_quality_reason
        return validator(lang,text,output)
    def get(self,key,lang,text):''')
    s=once(s,'return row[0] if row and not native_quality_reason(lang,text,row[0]) else None','return row[0] if row and not self.quality(lang,text,row[0]) else None')
    s=within(s,'class TranslationMemory:','def decoding_budget','if native_quality_reason(lang,text,output):','if self.quality(lang,text,output):')
    s=once(s,'        self.memory=TranslationMemory(self.game)','        self.memory=TranslationMemory(self.game)\n        self.memory.r50_rpg=not self.web and neural is None')
    s=within(s,'class Service:','def make_handler','reason=native_quality_reason(lang,text,output)','reason=self.memory.quality(lang,text,output)')
    s=within(s,'class Service:','def make_handler','reason=native_quality_reason(lang,text,out)','reason=self.memory.quality(lang,text,out)')
    s=once(s,'r49_fix2_offline_neural,\n                      TranslationMemory,native_quality_reason,',
           'r49_fix2_offline_neural,\n                      r50_offline_memory,r50_quality_reason,')
    return s
def patch_vx(s,helper):
    s=once(s,'    def ui_local_term(text)',helper+'\n    def ui_local_term(text)\n      role=r50_role_label(text);return role if role')
    s=once(s,"    'ギャラリー'=>'Galería', '難易度'=>'Dificultad', '戦闘開始'=>'Iniciar combate',",
           "    '補正なし'=>'Sin modificadores', '補正なし。'=>'Sin modificadores.', '攻撃力'=>'Ataque', '体力'=>'Vitalidad',\n    'ギャラリー'=>'Galería', '難易度'=>'Dificultad', '戦闘開始'=>'Iniciar combate',")
    return s
def patch_xp(s,helper):
    s=once(s,'    def value(text)\n      return text unless text.is_a?(String) && !IATraductoraXP.identity?(text)',helper+'\n    def value(text)\n      return text unless text.is_a?(String) && !IATraductoraXP.identity?(text)\n      role=r50_role_label(text);return role if role')
    s=once(s,"    'ギャラリー'=>'Galería','難易度'=>'Dificultad','戦闘開始'=>'Iniciar combate',",
           "    '補正なし'=>'Sin modificadores','補正なし。'=>'Sin modificadores.','攻撃力'=>'Ataque','体力'=>'Vitalidad',\n    'ギャラリー'=>'Galería','難易度'=>'Dificultad','戦闘開始'=>'Iniciar combate',")
    return s
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R50_SOURCE_RECEIPT_CHANGED")
        print("R50_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R50_BASE_RECEIPT_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    plugin=source(PLUGIN)
    if sha(plugin.encode("utf8"))!=BASE_PLUGIN_SHA:raise RuntimeError("R50_INSTALLED_BASE_SHA:"+sha(plugin.encode("utf8")))
    lex=json.loads((root/"tools/r50_japanese_lexicon.json").read_text("utf8"))
    lexjson=json.dumps(lex,ensure_ascii=False,separators=(",",":"))
    helper=(root/"tools/r50_japanese_support.js.src").read_text("utf8").replace("__R50_LEXICON__",lexjson)
    py=(root/"tools/r50_japanese_worker.py.src").read_text("utf8").replace("__R50_LEXICON__",repr(lex))
    rb=(root/"tools/r50_japanese_rgss.rb.src").read_text("utf8")
    tests=once(source(TEST),'includes("RPG-MVMZ-R49-JA-FIX2-20261206"),"F10 reports the actual R49 Fix2 plugin build"','includes("'+BUILD+'"),"F10 reports the actual R50 plugin build"')
    tests=once(tests,'    await testR49JapaneseNativeCoverage();\n    await testR49ChoiceHelpLateSameSelection();',
                    '    await testR50JapaneseCoverage();\n    await testR49JapaneseNativeCoverage();\n    await testR49ChoiceHelpLateSameSelection();')
    tests=once(tests,"(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r49-japanese')",
               (root/"tools/r50_japanese_tests.js.src").read_text("utf8")+"\n(async()=>{\n    if(process.argv.slice(2).join(' ')==='--r50-japanese'){await testR50JapaneseCoverage();return;}\n    if(process.argv.slice(2).join(' ')==='--r49-japanese')")
    updates={PLUGIN:patch_plugin(plugin,helper),WORKER:patch_worker(source(WORKER),py),
        MAIN:once(once(source(MAIN),'installerBuildID="RPG-MVMZ-R49-JA-FIX2-20261206"','installerBuildID="'+BUILD+'"'),
                  'packageBuildID="RPG-MVMZ-R49-FIX2-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R50-MULTIENGINE-20261206"'),
        TEST:tests,VX:patch_vx(source(VX),rb),XP:patch_xp(source(XP),rb)}
    extra={"tools/apply_rpg_r50.py","tools/r50_japanese_lexicon.json","tools/r50_japanese_support.js.src",
           "tools/r50_japanese_worker.py.src","tools/r50_japanese_rgss.rb.src","tools/r50_japanese_tests.js.src",
           "tests/test_r50_japanese.py","tests/test_r50_rgss.rb","tools/probe_r49_fix2_real_model.py",
           "tools/probe_rpg_r49_package.py","docs/RPG_R50_JAPANESE.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R50_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R50_JAPANESE_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
