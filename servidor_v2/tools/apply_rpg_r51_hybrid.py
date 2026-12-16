#!/usr/bin/env python3
"""Add the independent hybrid RPG route on the verified R50 Fix2 sources."""
from pathlib import Path
import hashlib,json
import apply_rpg_r50_fix2 as previous
ROOT=Path(__file__).resolve().parents[1]
STAMP=".rpg-hybrid-r51-source-state.json"
def sha(b):return hashlib.sha256(b).hexdigest()
def once(s,a,b):
    if s.count(a)!=1:raise RuntimeError("R51_ANCHOR:"+a[:120])
    return s.replace(a,b,1)
def apply(root=ROOT):
    root=Path(root);stamp=root/STAMP
    if stamp.exists():
        receipt=json.loads(stamp.read_text("utf8"))
        if not receipt or any(sha((root/p).read_bytes())!=h for p,h in receipt.items()):raise RuntimeError("R51_RECEIPT_CHANGED")
        print("R51_SOURCE_VERIFIED");return
    previous.apply(root)
    old=json.loads((root/previous.STAMP).read_text("utf8"))
    def source(p):
        raw=(root/p).read_bytes()
        if p in old and old[p]!=sha(raw):raise RuntimeError("R51_BASE_CHANGED:"+p)
        return raw.decode("utf8").replace("\r\n","\n")
    main="cmd/servidor/main.go";recover="cmd/servidor/recovery.go";halva="cmd/servidor/halva.go";ui="cmd/servidor/ui_windows.go";worker="worker/IATraductora.py"
    m=source(main)
    m=once(m,'packageBuildID="RPG-MVMZ-R50-FIX2-MULTIENGINE-20261206"','packageBuildID="RPG-MVMZ-R51-FIX6-DETECTOR1-MULTIENGINE-20261207"')
    m=once(m,'  if err.Error()==rpgxpLooseRouteCode{return xpInstallLab(gameEXE,pkg)}','  if err.Error()==hybridPending{return hybridInstall(gameEXE,pkg)}\n  if err.Error()==rpgxpLooseRouteCode{return xpInstallLab(gameEXE,pkg)}')
    m=once(m,'  if err.Error()==rpgxpLooseRouteCode{return xpInstalledIdentity(gameEXE,pkg)}','  if err.Error()==hybridPending{return hybridIdentity(gameEXE,pkg)}\n  if err.Error()==rpgxpLooseRouteCode{return xpInstalledIdentity(gameEXE,pkg)}')
    rec=once(source(recover),'  if err.Error()==rpgxpLooseRouteCode{return xpRecoverLab(gameEXE)}','  if err.Error()==hybridPending{return hybridRecover(gameEXE)}\n  if err.Error()==rpgxpLooseRouteCode{return xpRecoverLab(gameEXE)}')
    h=once(source(halva),' if e.Error()==rpgxpLooseRouteCode{return rpgxpTrialKind,nil}',' if e.Error()==hybridPending{if _,err:=hybridTarget(gameEXE);err!=nil{return "",err};return hybridKind,nil}\n if e.Error()==rpgxpLooseRouteCode{return rpgxpTrialKind,nil}')
    u=once(source(ui),'    if ui.jsonPilot{iaJSONPilotAction(true);return}','''    if ui.jsonPilot{iaJSONPilotAction(true);return}
    if kind,e:=detectInstallTarget(ui.gameFile);e==nil&&kind==hybridKind{
        yes,_,_:=iaUser32.NewProc("MessageBoxW").Call(ui.hwnd,
            uintptr(unsafe.Pointer(iaUTF16("Phaser/MV experimental. Cierra el juego y selecciona una copia. Se respaldará index.html y se añadirá un adaptador local. ¿Instalar en esta copia?"))),
            uintptr(unsafe.Pointer(iaUTF16("Servidor R51 - RPG híbrido"))),0x24|0x100)
        if yes!=6{return}
    }''')
    w=source(worker)
    w=once(w,'def normalize_ja_digits(text):',(root/"tools/r53_shared_rpg_japanese.py.src").read_text("utf8")+'\ndef normalize_ja_digits(text):')
    w=once(w,'    if reason or lang!="ja":return reason\n    if not r51_ornaments_valid(original,out):','    if reason or lang!="ja":return reason\n    reason=r53_quality(lang,original,out)\n    if reason:return reason\n    if not r51_ornaments_valid(original,out):')
    w=once(w,'                        output=r51_restore_ornaments(lang,original,output)','                        output=r53_percent_surface(lang,original,output)\n                        output=r51_restore_ornaments(lang,original,output)')
    anchor='            # Opening interjections separated by an authored decoration'
    w=once(w,anchor,'''            # Recover balanced Japanese display punctuation and explicit
            # simple ratios; the original cache key and native QA stay.
            if lang=="ja" and r50_profile:
                for i,answer in enumerate(answers):
                    if answer is not None:continue
                    original=texts[i]
                    plan=r53_recovery_plan(original)
                    if plan is None:continue
                    tokens=encode_source(source,plan[0],eos)
                    if not tokens:continue
                    for beam in (4,1):
                        try:
                            options=dict(kwargs,beam_size=beam,num_hypotheses=beam,disable_unk=True,
                                         max_decoding_length=decoding_budget(lang,len(tokens)))
                            candidates=model.translate_batch([tokens],**options)
                            if len(candidates)!=1:continue
                            body=choose(plan[0],candidates[0])
                            joined=r53_restore(original,plan,body)
                            if joined is not None:
                                answers[i]=joined
                                break
                        except (RuntimeError,ValueError,TypeError):
                            continue
'''+anchor)
    w=once(w,'class Service:',(root/"tools/r51_hybrid_worker.py.src").read_text("utf8")+'\nclass Service:')
    w=once(w,'*,halva_content=None,web_mode=False,rpgxp_mode=False):','*,halva_content=None,web_mode=False,rpgxp_mode=False,hybrid_session=None):')
    w=once(w,'        if rpgxp_mode:\n            if self.halva or web_mode:', '        self.hybrid_session=hybrid_session\n        self.hybrid_parent=0\n        if hybrid_session is not None:\n            if self.halva or web_mode or rpgxp_mode:raise ValueError("IA_RPG_HIBRIDO_ARGUMENTOS_INVALIDOS")\n            self.game,self.content=hybrid_game_root(game,engine,hybrid_session)\n        elif rpgxp_mode:\n            if self.halva or web_mode:')
    w=once(w,'    folder.mkdir(exist_ok=True,mode=0o700)\n    if folder.is_symlink() or not folder.resolve().is_relative_to(service.game):','    hybrid=getattr(service,"hybrid_session",None)\n    if hybrid:folder=service.game/"IA Traductora"/".local"/"Rpg"\n    folder.mkdir(exist_ok=True,mode=0o700)\n    if folder.is_symlink() or not folder.resolve().is_relative_to(service.game):')
    w=once(w,'    dest=folder/"bridge.json"\n    if dest.is_symlink():','    dest=folder/("hybrid-"+hybrid+".json" if hybrid else "bridge.json")\n    if dest.is_symlink():')
    w=once(w,'    tmp=folder/(".ia-"+secrets.token_hex(12)+".tmp")','    if hybrid:item.update(session=hybrid,parent_pid=service.hybrid_parent)\n    tmp=folder/(".ia-"+secrets.token_hex(12)+".tmp")')
    w=once(w,'    if service.vxace or xp:\n        # VX Ace','    if service.vxace or xp or getattr(service,"hybrid_session",None):\n        # VX Ace') if '    if service.vxace or xp:\n        # VX Ace' in w else once(w,'    if service.vxace or xp:\n        # ThreadingHTTPServer','    if service.vxace or xp or getattr(service,"hybrid_session",None):\n        # ThreadingHTTPServer')
    w=once(w,'        timeout=10 if (getattr(service,"vxace",False) or getattr(service,"rpgxp",False)) else None','        timeout=10 if (getattr(service,"vxace",False) or getattr(service,"rpgxp",False) or getattr(service,"hybrid_session",None)) else None')
    w=once(w,'    p.add_argument("--game-root",type=Path)','    p.add_argument("--game-root",type=Path)\n    p.add_argument("--rpg-hybrid-session")')
    w=once(w,'        if args.mv_json_pilot or args.mv_json_direct:\n            write_startup_code(args.diagnostic_file,"IA_MV_JSON_FASE_ENTRADA")','''        if args.rpg_hybrid_session is not None:
            # Exclusive explicit route. The game itself is never executed by the worker.
            allowed={"game_root","parent_pid","rpg_hybrid_session","diagnostic_file","web_port"}
            if args.game_root is None or args.parent_pid<=0 or args.web_port!=8765 or any(v for k,v in vars(args).items() if k not in allowed):
                raise ValueError("IA_RPG_HIBRIDO_ARGUMENTOS_INVALIDOS")
            engine=Path(sys.executable if getattr(sys,"frozen",False) else __file__).resolve().parent
            write_startup_code(args.diagnostic_file,"IA_RPG_HIBRIDO_VALIDANDO")
            service=Service(args.game_root,engine,hybrid_session=args.rpg_hybrid_session)
            service.hybrid_parent=args.parent_pid
            write_startup_code(args.diagnostic_file,"IA_RPG_HIBRIDO_MODELOS_LISTOS")
            run(service,args.parent_pid,args.diagnostic_file)
            return
        if args.mv_json_pilot or args.mv_json_direct:
            write_startup_code(args.diagnostic_file,"IA_MV_JSON_FASE_ENTRADA")''')
    old_code='    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA)_[A-Z0-9_]{1,64}",str(error)):return str(error)'
    siglus_code='    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA|SIGLUS)_[A-Z0-9_]{1,64}",str(error)):return str(error)'
    hybrid_code='    if re.fullmatch(r"IA_(?:MV_JSON|GODOT|UNITY_RA|SIGLUS|RPG_HIBRIDO)_[A-Z0-9_]{1,64}",str(error)):return str(error)'
    if old_code in w:
        w=once(w,old_code,hybrid_code)
    elif siglus_code in w:
        w=once(w,siglus_code,hybrid_code)
    elif hybrid_code not in w:
        raise RuntimeError("R51_ANCHOR: safe_startup_code category allowlist")
    updates={main:m,recover:rec,halva:h,ui:u,worker:w}
    extra={"cmd/servidor/rpg_hybrid_r51.go","cmd/servidor/rpg_hybrid_launcher.go","cmd/servidor/rpg_hybrid_upgrade.go","cmd/servidor/hybrid_adapter.js","cmd/servidor/rpg_hybrid_r51_test.go","tools/r51_hybrid_worker.py.src","tools/r53_shared_rpg_japanese.py.src","tools/extract_verified_rpg_models.py","tools/rpg_model_pins.json","tests/test_rpg_model_source.py","tests/test_r53_shared_rpg.py","tests/test_r51_fix6_surfaces.js","tools/apply_rpg_r51_hybrid.py","tests/test_r51_hybrid.js","tests/test_r51_hybrid.py","tools/probe_r51_hybrid_package.py","tests/test_r51_nw_boot.js","tests/test_r51_native_dialogue.js","tools/probe_r51_nw_runtime.py","docs/RPG_R51_HYBRID.md"}
    for p in extra:
        if not (root/p).is_file():raise RuntimeError("R51_MISSING:"+p)
    for p,s in updates.items():(root/p).write_bytes(s.encode("utf8"))
    paths=set(old)|set(updates)|extra
    stamp.write_text(json.dumps({p:sha((root/p).read_bytes()) for p in sorted(paths)},sort_keys=True,indent=2)+"\n")
    print("R51_HYBRID_COMPOSED",len(paths))
if __name__=="__main__":apply()
