#!/usr/bin/env python3
"""Extend the existing R49 RPG-only worker and presentation contracts.
All other engine source and historical overlay receipts remain unchanged."""
import hashlib,json
from pathlib import Path
import apply_rpg_r49 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-r49-fix2-source-state.json"
WORKER="worker/IATraductora.py"
PLUGIN="plugin/IATraductora.js"
MAIN="cmd/servidor/main.go"
TEST="tests/test_mv_dialogue.js"
VX="vxace/IATraductoraVXACE.rb"
XP="rpgxp/IATraductoraXP.rb"
def sha(raw):return hashlib.sha256(raw).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R49_FIX2_ANCHOR:"+a[:120])
    return s.replace(a,b,1)
def patch_worker(s,helper):
    s=once(s,'def normalize_ja_digits(text):',helper+'\ndef normalize_ja_digits(text):')
    s=once(s,'if neural is None and not (self.web or self.vxace or self.rpgxp):self.neural.r49_rpg_japanese=True',
           'if neural is None and not self.web:self.neural.r49_rpg_japanese=True')
    s=once(s,'if getattr(self,"r49_rpg_japanese",False):output=r49_rpg_numeric_surface(lang,original,output)',
           'if getattr(self,"r49_rpg_japanese",False):output=r49_fix2_rpg_numeric_surface(lang,original,output)')
    anchor='            # A beam can repeat despite the ordinary N-best search. For'
    s=once(s,anchor,'''            # For rejected Japanese RPG person counts only, try equivalent
            # Japanese counter spellings with real neural inference.
            # Never translate a successful line again or weaken native QA.
            if lang=="ja" and getattr(self,"r49_rpg_japanese",False):
                for i,answer in enumerate(answers):
                    if answer is not None:continue
                    original=texts[i]
                    variants=r49_fix2_counter_variants(original)
                    encoded_variants=[encode_source(source,v,eos) for v in variants]
                    encoded_variants=[v for v in encoded_variants if v]
                    if not encoded_variants:continue
                    options=dict(kwargs,beam_size=4,num_hypotheses=4,disable_unk=True,
                                 max_decoding_length=max(decoding_budget(lang,len(v)) for v in encoded_variants))
                    try:
                        alternatives=model.translate_batch(encoded_variants,**options)
                        if len(alternatives)!=len(encoded_variants):continue
                        for candidate in alternatives:
                            answer=choose(original,candidate)
                            if answer is not None:
                                answers[i]=answer
                                break
                    except (RuntimeError,ValueError,TypeError):
                        pass
'''+anchor)
    # Explicit MV JSON pilot uses a different neural constructor, so enable
    # the same RPG-only recovery there; do not enable on the WEB service.
    s=once(s,'lambda folder:NeuralOPUS(folder,pilot_threads=2),\n                      TranslationMemory,native_quality_reason,',
           'r49_fix2_offline_neural,\n                      TranslationMemory,native_quality_reason,')
    return s
def patch_vx(s):
    s=once(s,'      { :parsed => parsed, :refs => refs, :queue => queue, :active => nil,',
           '      { :parsed => parsed, :original => strings.map { |v| v.is_a?(String) ? v.dup : v },\n        :unresolved_ja => refs.keys.select { |key| key[0] == "ja" },\n        :refs => refs, :queue => queue, :active => nil,')
    s=once(s,'      value && value.valid_encoding? && !value.strip.empty? && value != key[1] &&',
           '      value && value.valid_encoding? && !value.strip.empty? && value != key[1] &&\n        (key[0] != "ja" || r49_numeric_signature(value) == r49_numeric_signature(key[1])) &&')
    s=once(s,'    def valid_translation?(value, key)', '''    def r49_numeric_signature(text)
      text.tr('０１２３４５６７８９','0123456789').scan(/[0-9]+/).map { |n| n.to_i }.sort
    end

    def valid_translation?(value, key)''')
    s=once(s,'          remember(key, value)\n          p[:refs][key].each',
           '          remember(key, value)\n          p[:unresolved_ja].delete(key) if p[:unresolved_ja]\n          p[:refs][key].each')
    s=once(s,'    def result(p)\n      p[:parsed].map { |row| row.join }\n    end',
           '''    def result(p)
      # A Japanese message or choice group is atomic. Keep every original
      # line if any required Japanese segment failed or timed out.
      return p[:original].map { |v| v.is_a?(String) ? v.dup : v } if p[:unresolved_ja] && !p[:unresolved_ja].empty?
      p[:parsed].map { |row| row.join }
    end''')
    # UI plans have independent rows, not a single message page. Preserve
    # successful rows of a batch of unrelated native menu items.
    s=once(s,'        values = result(@ui_active[:plan])','        values = @ui_active[:plan][:parsed].map { |row| row.join }')
    s=once(s,"    'magic/item'=>'Magia/Objetos', 'collection'=>'Colección',",
           "    'ギャラリー'=>'Galería', '難易度'=>'Dificultad', '戦闘開始'=>'Iniciar combate',\n    'ニューゲーム'=>'Nueva partida', 'コンティニュー'=>'Continuar', 'オプション'=>'Opciones',\n    'magic/item'=>'Magia/Objetos', 'collection'=>'Colección',")
    return s
def patch_xp(s):
    s=once(s,'      # Keep every ready dialogue line even when a different line timed\n      # out. Choices remain atomic: unresolved choices revert as a group.',
           '''      # Japanese dialogue is atomic; do not present a partial page.
      # Keep the previous English-only partial behavior, and keep choices
      # separately atomic, preserving the native indexes/callbacks.
      incomplete_ja = p[:entries].any? { |entry| entry[1][0]=='ja' &&
        (!choice_start || p[:lines][entry[0]]<choice_start) }
      if incomplete_ja
        pieces.each_index do |i|
          pieces[i]=p[:original][i] if !choice_start || p[:lines][i]<choice_start
        end
      end
      # Choices remain atomic: unresolved choices revert as a group.''')
    s=once(s,"    'New Game'=>'Nueva partida','New Quest'=>'Nueva aventura','Continue'=>'Continuar',",
           "    'ギャラリー'=>'Galería','難易度'=>'Dificultad','戦闘開始'=>'Iniciar combate',\n    'ニューゲーム'=>'Nueva partida','コンティニュー'=>'Continuar','オプション'=>'Opciones',\n    'New Game'=>'Nueva partida','New Quest'=>'Nueva aventura','Continue'=>'Continuar',")
    return s
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R49_FIX2_SOURCE_RECEIPT_CHANGED")
        print("R49_FIX2_SOURCE_RECEIPT_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R49_FIX2_BASE_RECEIPT_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    build="RPG-MVMZ-R49-JA-FIX2-20261206"
    updates={
        WORKER:patch_worker(source(WORKER),(root/"tools/r49_fix2_worker.py.src").read_text("utf8")),
        PLUGIN:once(source(PLUGIN),'var BUILD_ID="RPG-MVMZ-R49-JA-20261206";','var BUILD_ID="'+build+'";'),
        MAIN:once(once(source(MAIN),'installerBuildID="RPG-MVMZ-R49-JA-20261206"','installerBuildID="'+build+'"'),
                  'packageBuildID="RPG-MVMZ-R49-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R49-FIX2-MULTIENGINE-20261206"'),
        TEST:once(source(TEST),'includes("RPG-MVMZ-R49-JA-20261206"),"F10 reports the actual R49 plugin build"','includes("'+build+'"),"F10 reports the actual R49 Fix2 plugin build"'),
        VX:patch_vx(source(VX)),XP:patch_xp(source(XP))}
    extra={"tools/apply_rpg_r49_fix2.py","tools/r49_fix2_worker.py.src","tests/test_r49_fix2.py",
           "tests/test_r49_fix2_rgss.rb","tools/probe_r49_fix2_real_model.py","tools/probe_rpg_r49_package.py",
           "docs/RPG_R49_FIX2_ALL_RPG.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R49_FIX2_SOURCE_MISSING:"+p)
    for p,value in updates.items():(root/p).write_bytes(value.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R49_FIX2_ALL_RPG_SOURCE_COMPOSED",len(paths))
if __name__=="__main__":apply()
