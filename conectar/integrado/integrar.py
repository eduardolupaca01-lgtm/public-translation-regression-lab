"""Genera únicamente en la copia de compilación. No altera los adaptadores publicados."""
from pathlib import Path
import hashlib, io, json, os, re, shutil, struct, subprocess, sys, zipfile
src=Path(__file__).resolve().parent
ui=Path('cmd/servidor')
def edit(page,*edits):
    f=ui/('ui'+('_'+page if page else '')+'_windows.go')
    data=f.read_text(encoding='utf8')
    for old,new in edits:
        assert data.count(old)==1,(page,old,data.count(old))
        data=data.replace(old,new)
    f.write_text(data,encoding='utf8')
def overlay():
    shutil.copyfile(src/'panel_windows.go',ui/'conectar_windows.go')
    titles=['WOLF RPG','RPG BAKIN','JAVASCRIPT']
    edit('',
        ('nexasBtn uintptr','nexasBtn uintptr\n    cnBtns [3]uintptr\n    cnTab [4]cnTab\n    cnPage int'),
        ('"TYRANO","NEXAS"}','"TYRANO","NEXAS","WOLF RPG","RPG BAKIN","JAVASCRIPT"}'),
        ('{Label:"+",X:200,Y:617,Width:160,Height:54,Command:iaCmdMenuMore,Disabled:true},',
         '\n'.join('{Label:"%s",X:200,Y:%d,Width:160,Height:54,Command:%d},'%(t,617+k*70,318+k) for k,t in enumerate(titles))),
        ('case "+":ui.moreEnginesBtn=handle','\n'.join('case "%s":ui.cnBtns[%d]=handle'%(t,k) for k,t in enumerate(titles))),
        ('case iaCmdMenuNEXAS:', '\n'.join('case %d:if lparam==ui.cnBtns[%d]{iaSwitchProgram(ui,%d)}'%(318+k,k,k+17) for k in range(3))+'\n        case iaCmdMenuNEXAS:'),
        ('if code=="IA_MV_JSON_DIRECTO_LISTO"&&newGame!=""{','''if code=="IA_INSTALACION_COMPLETADA_VERIFICADA"||((code=="IA_MV_JSON_DIRECTO_LISTO"||code=="IA_MV_JSON_COPIA_LISTA")&&newGame!=""){
            target:=ui.gameFile;if newGame!=""{target=newGame}
            iaLog("["+cnEntrada(target,1,false,false)+"]")
        }else if code=="IA_MV_JSON_DIRECTO_RECUPERADO"||code=="IA_RECUPERACION_REGISTRO_ORIGINAL_VERIFICADA"{iaLog("["+cnEntrada(ui.gameFile,1,false,true)+"]")}
        if code=="IA_MV_JSON_DIRECTO_LISTO"&&newGame!=""{'''),
        ('NEXAS motor 17. Menú','NEXAS motor 17. WOLF RPG, RPG Bakin y JavaScript en pruebas. Menú'))
    edit('theme',
        ('case iaCmdMenuNEXAS: return "NEXAS", true','case 318,319,320: return iaEngineMenuLabels[id-301],true\n    case iaCmdMenuNEXAS: return "NEXAS", true'),
        ('case iaCmdMenuNEXAS: return ui.nexasActive','case 318,319,320: return ui.cnPage==id-301\n    case iaCmdMenuNEXAS: return ui.nexasActive&&ui.cnPage==16'),
        ('title=="NEXAS"{font','title=="NEXAS"||title=="WOLF RPG"||title=="RPG BAKIN"||title=="JAVASCRIPT"{font'))
    edit('renpy',('ui.renpyActive=section==0','cnCambia(ui,section)\n    ui.renpyActive=section==0'),
        ('ui.nexasActive=section==16','ui.nexasActive=section>=16'),
        ('ui.nexasStatus}{show(h,section==16)}','ui.nexasStatus}{show(h,section>=16)}'),
        ('if ui.moreEnginesBtn!=0{','for _,h:=range ui.cnBtns{if h!=0{iaShowWindow.Call(h,5);iaInvalidateRect.Call(h,0,1)}}\n    if ui.moreEnginesBtn!=0{'),
        ('case "IA_RENPY_INSTALADO":iaSet(ui.renpyStatus,"Instalación completa. Abre el EXE original del juego.")','case "IA_RENPY_INSTALADO":msg:=cnEntrada(ui.renpyFile,0,false,false);iaRenpyLog(ui,msg);iaSet(ui.renpyStatus,msg)'),
        ('case "IA_RENPY_RESTAURADO":iaSet','case "IA_RENPY_RESTAURADO":iaRenpyLog(ui,cnEntrada(ui.renpyFile,0,false,true));iaSet'))
    edit('godot',('iaGodotLog(ui,"["+s+"]");iaSet(ui.godotStatus,s)','''iaGodotLog(ui,"["+s+"]");iaSet(ui.godotStatus,s)
 if s=="IA_GODOT_INSTALADO_PILOTO"||s=="IA_GODOT_RESTAURADO"{msg:=cnEntrada(ui.godotFile,3,ui.godotLegacy,s=="IA_GODOT_RESTAURADO");iaGodotLog(ui,msg);iaSet(ui.godotStatus,msg)}'''))
    edit('unity_ra',('out.log="[UNITY_RA_OPERATION_',r'''if e==nil{msg:=cnEntrada(selected,4,false,restore);out.log=msg+"\r\n"+out.log;out.status=msg}
  out.log="[UNITY_RA_OPERATION_'''))
    edit('nexas',
        ('func iaNEXASSelect(ui *iaUI){','func iaNEXASSelect(ui *iaUI){\n if ui.cnPage>16{cnSelect(ui);return}'),
        ('func iaNEXASStart(ui *iaUI){','func iaNEXASStart(ui *iaUI){\n if ui.cnPage>16{cnStart(ui);return}'),
        ('func iaNEXASReport(ui *iaUI)string{','func iaNEXASReport(ui *iaUI)string{\n if ui.cnPage>16{return cnReport(ui)}'),
        ('if r=="IA_NEXAS_INSTALADO"','if r=="IA_LECTURA_INSTALADA"&&out!=""{iaSet(ui.nexasStatus,"Prueba "+filepath.Base(out)+" y pulsa F10.");iaNEXASStatus(ui);return}\n if r=="IA_NEXAS_INSTALADO"'))
def run(*cmd):
    subprocess.run([str(c) for c in cmd],check=True)
def build():
    base=Path(os.environ['CN_SERVER'])
    assert hashlib.file_digest(base.open('rb'),'sha256').hexdigest()=='371a7008581ca712b42a2f1ac669ac8d2af8534ec924ea507b10d2d295384cd8'
    with base.open('rb') as f:
        f.seek(-56,2)
        size,digest,magic=struct.unpack('<Q32s16s',f.read(56))
        assert magic==b'SERVIDOR2ZIPSHA1' and 0<size<=900<<20
        off=base.stat().st_size-size-56
        f.seek(0);bootstrap=f.read(off)
    # Recuperar el catálogo original íntegro con sus hashes de evidencia.
    catalogs=re.findall(rb'\[\{"ArchiveSHA256":"[a-f0-9]{64}","Arch":[^\x00\n\]]{80,1900}\}\]',bootstrap)
    if not catalogs:
        catalogs=[m.group() for m in re.finditer(rb'\[\{"Arch":"x(?:86|64)","ArchiveSHA256":[^\x00\n\]]{80,1900}\}\]',bootstrap)]
    assert len(set(catalogs))==1,('CATALOGO_UNITY',len(catalogs))
    catalog=json.loads(catalogs[0])
    with zipfile.ZipFile(base) as z:
        m=json.loads(z.read('manifest.json'))['files']
        assert len(m)==225 and len(catalog)==2
        for item in catalog:
            assert item['ArchiveSHA256']==m['unity-ra/'+item['ID']+'.zip']
        pin=m['IATraductora.exe']
    Path('unity_ra/experimental_profiles.json').write_bytes(catalogs[0]+b'\n')
    print('CATALOGO_UNITY_ORIGINAL_OK',flush=True)
    run('go','build','-trimpath','-ldflags','-H=windowsgui -s -w','-o',ui/'inicio.bin',src/'lanzador.go')
    shutil.copyfile(src/'dist/Lectura.exe',ui/'lectura.bin')
    flags=f'-H=windowsgui -X main.flashWorkerPin={pin} -X main.srpgWorkerPin={pin}'
    dest=Path(os.environ['RUNNER_TEMP'])/'Servidor.exe'
    run('go','build','-trimpath','-ldflags',flags,'-o',dest,'./cmd/servidor')
    with dest.open('ab') as out,base.open('rb') as f:
        f.seek(off);shutil.copyfileobj(f,out)
    with dest.open('rb') as f:
        f.seek(-size-56,2);assert hashlib.sha256(f.read(size)).digest()==digest
    run(dest,'--unity-ra-package-audit','--package',dest)
    print('PAQUETE_225_IDENTICO_AUDITADO',flush=True)
    os.environ['CN_FINAL']=str(dest)
    shutil.copyfile(src/'verificar_test.go',ui/'conectar20_test.go')
    run('go','test','./cmd/servidor','-run','^TestIntegrado20','-count=1','-v')
if __name__=='__main__':
    overlay()
    if '--check' not in sys.argv:build()
