"""Early real pinned OPUS gate. Logs only authored neutral fixture texts.
This must pass before the full multi-engine executable is packaged."""
import argparse,importlib.util,json,re,unicodedata
from pathlib import Path
from types import SimpleNamespace
BASE=Path(__file__).resolve().parents[1]
spec=importlib.util.spec_from_file_location("ia_r49_fix2_real",BASE/"worker"/"IATraductora.py")
ia=importlib.util.module_from_spec(spec);spec.loader.exec_module(ia)
CASES=["6戦目から敵が強くなる。","2人に贈り物を渡します。","おはようございます。","2周目は難易度が上がります。","1週目のゲームです。"]
def diagnostic(neural,original):
    model,source,target=neural._ready("ja")
    variants=[original]+ia.r50_variants(original)
    for phrase in variants:
        tokens=ia.encode_source(source,phrase,neural.source_end_tokens["ja"])
        result=model.translate_batch([tokens],beam_size=6,num_hypotheses=5,disable_unk=True,
                 max_decoding_length=ia.decoding_budget("ja",len(tokens)))[0]
        for hyp in result.hypotheses:
            out=unicodedata.normalize("NFC",target.decode(hyp)).strip()
            recovered=ia.r50_surface("ja",original,ia.r49_fix2_rpg_numeric_surface("ja",original,ia.recover_numeric_surface("ja",original,out)))
            print("R49_FIX2_AUTHORED_MODEL_DIAGNOSTIC "+json.dumps({
                "variant":phrase,"candidate":out[:220],"recovered":recovered[:220],
                "reason":ia.r50_quality_reason("ja",original,recovered)},ensure_ascii=True),flush=True)
def main():
    p=argparse.ArgumentParser();p.add_argument("--engine",type=Path,required=True);a=p.parse_args()
    n=ia.NeuralOPUS(a.engine);n.r49_rpg_japanese=True
    values=n.translate_many("ja",CASES)
    failed=[]
    for i,(src,out) in enumerate(zip(CASES,values)):
        reason=ia.r50_quality_reason("ja",src,out)
        # The exact formerly failing case must remain part of the gate.
        if reason or (i==1 and not re.search(r"regal|obsequi|present|don",out or "",re.I)) or (i==3 and not re.search(r"(?:m[aá]s\s+(?:dif[ií]cil|complicad[oa]|exigente)|(?:dificultad|nivel|desaf[ií]o).{0,70}(?:aument|sub|increment|mayor|m[aá]s\s+alt)|(?:aument|sub|increment|mayor|m[aá]s\s+alt).{0,70}(?:dificultad|nivel|desaf[ií]o))",out or "",re.I)):
            failed.append((i,src))
        print("R49_FIX2_AUTHORED_CASE "+json.dumps({"case":i+1,"translation":out,
             "quality":reason},ensure_ascii=True),flush=True)
    for i,src in failed:diagnostic(n,src)
    if failed:raise RuntimeError("R49_FIX2_REAL_OPUS_CASES_"+",".join(str(i+1) for i,_ in failed))
    # Separate authored, neutral prose exercises both Unicode variants
    # and a number without exceeding the six-item worker batch limit.
    decorated=["おはようございます❤　今日はいい天気ですね❤","120センチの旗♥が風で揺れます♥"]
    values=n.translate_many("ja",decorated)
    for i,(src,out) in enumerate(zip(decorated,values)):
        reason=ia.r50_quality_reason("ja",src,out)
        print("R50_FIX1_AUTHORED_ORNAMENT "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or ia.r51_ornament_signature(src)!=ia.r51_ornament_signature(out):
            diagnostic(n,src)
            raise RuntimeError("R50_FIX1_REAL_ORNAMENT_"+str(i+1))
    # Authored neutral sample matches the structural envelope of an
    # ordinary Japanese message; additionally exercise body-only inference.
    sample="あら❤　図書館で新しい本を見つけてしまいました❤"
    plan=ia.r52_interjection_plan(sample)
    full=n.translate_many("ja",[sample])[0]
    body=n.translate_many("ja",[plan[2]])[0]
    combined=ia.r52_join_interjection(sample,plan,body)
    for label,out in (("whole",full),("body_envelope",combined)):
        reason=ia.r50_quality_reason("ja",sample,out)
        print("R50_FIX2_AUTHORED_DIALOGUE "+json.dumps({"route":label,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or not re.search(r"libr|biblioteca",out or "",re.I) or ia.r51_ornament_signature(out)!=ia.r51_ornament_signature(sample):
            diagnostic(n,sample)
            raise RuntimeError("R50_FIX2_REAL_DIALOGUE_"+label)
    # New neutral fixtures: explicit fraction, zero and a joined clause.
    samples=["目標の３分の１に達しました。","耐久力が0になると修理が必要です。","任務を終えても旅は続きます"]
    values=n.translate_many("ja",samples)
    for i,(src,out) in enumerate(zip(samples,values)):
        reason=ia.r50_quality_reason("ja",src,out)
        print("R54_FIX1_AUTHORED_DIALOGUE "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or (i==0 and ("1/3" not in (out or "") or not re.search(r"objetivo|meta",out or "",re.I))) or (i==1 and not re.search(r"repar|arregl",out or "",re.I)):
            diagnostic(n,src)
            raise RuntimeError("R54_FIX1_REAL_CASE_"+str(i+1))
    typed=["朝1","名声49以下","直前から","生徒A"]
    expected=["Mañana 1","Fama 49 o menos","Desde el último punto","Estudiante A"]
    actual=n.translate_many("ja",typed)
    for i,(src,out,want) in enumerate(zip(typed,actual,expected)):
        reason=ia.r50_quality_reason("ja",src,out)
        print("R57_REAL_TYPED_UI "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if out!=want or reason:raise RuntimeError("R57_REAL_TYPED_UI_"+str(i+1))
    if len(actual)!=len(typed):raise RuntimeError("R57_REAL_TYPED_UI_COUNT")
    named=[("明日は Luna と図書館に行きます。",["Luna"],r"biblioteca"),("私は Mina 、25歳の大学3年生です。",["Mina"],r"universidad")]
    wires=[ia.R60_NAMES_WIRE+json.dumps([src,names],ensure_ascii=False,separators=(",",":")) for src,names,_ in named]
    outputs=n.translate_many("ja",wires)
    for i,(wire,out,(_,_,meaning)) in enumerate(zip(wires,outputs,named)):
        reason=ia.r50_quality_reason("ja",wire,out)
        print("R60_REAL_NAMED "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or not re.search(meaning,out or "",re.I):raise RuntimeError("R60_REAL_NAMED_"+str(i+1))
    if len(outputs)!=len(named):raise RuntimeError("R60_REAL_NAMED_COUNT")
    sample="明日は Nora と図書館に行きます。"
    recovered=ia.r61_alias_neural(n,sample,["Nora"])
    wire=ia.R60_NAMES_WIRE+json.dumps([sample,["Nora"]],ensure_ascii=False,separators=(",",":"))
    reason=ia.r50_quality_reason("ja",wire,recovered)
    print("R61_REAL_ALIAS "+json.dumps({"translation":recovered,"quality":reason},ensure_ascii=True),flush=True)
    if reason or not re.search(r"biblioteca",recovered or "",re.I):
        for profile in (0,1):
            alias=ia.r61_alias_plan(sample,["Nora"],profile)
            if alias:
                print("R61_ALIAS_DIAGNOSTIC_PROFILE "+str(profile),flush=True)
                diagnostic(n,alias[0])
        raise RuntimeError("R61_REAL_ALIAS")
    named_samples=[("新しい友人は Nora という親切な学生です。",["Nora"],r"estudiante|alumn[oa]"),
                   (" Nora は携帯電話で音楽を聴きます。",["Nora"],r"m[uú]sica"),
                   ("明日は Nora と二人で駅に行きます。",["Nora"],r"estaci[oó]n")]
    wires=[ia.R60_NAMES_WIRE+json.dumps([src,names],ensure_ascii=False,separators=(",",":")) for src,names,_ in named_samples]
    answers=n.translate_many("ja",wires)
    for i,(wire,out,(_,_,meaning)) in enumerate(zip(wires,answers,named_samples)):
        reason=ia.r50_quality_reason("ja",wire,out)
        print("R61_REAL_CONTEXT "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or not re.search(meaning,out or "",re.I):raise RuntimeError("R61_REAL_CONTEXT_"+str(i+1))
    if len(answers)!=len(named_samples):raise RuntimeError("R61_REAL_CONTEXT_COUNT")
    counts=[("2倍の量を用意します。",["2"]),("開館まで6カ月です。",["6"])]
    results=n.translate_many("ja",[v[0] for v in counts])
    for i,(out,(src,digits)) in enumerate(zip(results,counts)):
        reason=ia.r50_quality_reason("ja",src,out)
        print("R62_REAL_COUNTER "+json.dumps({"case":i+1,"translation":out,"quality":reason},ensure_ascii=True),flush=True)
        if reason or re.findall(r"[0-9]+",out or "")!=digits:raise RuntimeError("R62_REAL_COUNTER_"+str(i+1))
    if len(results)!=len(counts):raise RuntimeError("R62_REAL_COUNTER_COUNT")
    import sys
    sys.path.insert(0,str(BASE/"worker"))
    import godot_japanese as gj
    def quality(lang,src,out):return gj.reason(ia.native_quality_reason,lang,src,out,{"ミナ":"Mina"})
    fixture="「おはようございます。図書館に行きます♥」"
    value=gj.recover(n,fixture,{"ミナ":"Mina"},quality)
    print("R64_REAL_GODOT_DECORATED "+json.dumps({"translation":value,"quality":quality("ja",fixture,value)},ensure_ascii=True),flush=True)
    if not value or quality("ja",fixture,value) or "♥" not in value or not re.search(r"biblioteca",value,re.I):raise RuntimeError("R64_REAL_GODOT_DECORATED")
    if ia.r64_fixed("開館まであと半年になろうとしていた")!="Faltaba aproximadamente medio año para la apertura.":raise RuntimeError("R64_REAL_TIME")
    print("R49_FIX2_REAL_PINNED_OPUS_PREFLIGHT_PASS",flush=True)
if __name__=="__main__":main()
