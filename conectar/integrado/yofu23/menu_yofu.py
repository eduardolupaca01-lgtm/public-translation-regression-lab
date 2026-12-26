"""Extend existing JavaScript page 19 (motor 20). No menu count changes."""
from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def one(s,a,b):
    assert s.count(a)==1,a
    return s.replace(a,b,1)
def apply(ui):
    ui=Path(ui);p=ui/"conectar_windows.go";n=ui/"ui_nexas_windows.go"
    s=p.read_text("utf8")
    s=one(s,"JavaScript: DOM NW.js","JavaScript: YOFU V1 (Electron / React, diálogos, opciones, interfaz, inventario tipado, OPUS y F10 morado). DOM NW.js")
    s=one(s,"info:=cnDetecta(p,ui.cnPage)",'''if ui.cnPage==19&&yofuCandidate(p){
  lang,e:=yofuProfile(p);if e!=nil{iaNEXASLog(ui,"[IA_YOFU_PERFIL_NO_VERIFICADO] "+iaSafeInstallCode(e.Error()));iaSet(ui.nexasStatus,"Perfil YOFU no verificado.");return}
  ui.nexasFile=p
  iaNEXASLog(ui,"[IA_YOFU_PROFILE] Electron x64 · React · ASAR · idioma="+lang+" · sustitución de presentación")
  iaSet(ui.nexasStatus,"YOFU verificado. Instala JavaScript IA.exe.");return
 }
 info:=cnDetecta(p,ui.cnPage)''')
    s=one(s,"func cnStart(ui *iaUI){","func cnStart(ui *iaUI){\n if ui.cnPage==19&&yofuCandidate(ui.nexasFile){yofuServerStart(ui);return}")
    s=one(s,"func cnReport(ui *iaUI)string{","func cnReport(ui *iaUI)string{\n if ui.cnPage==19&&yofuCandidate(ui.nexasFile){return ui.nexasLogText+yofuServerReport(ui.nexasFile)}")
    p.write_text(s,encoding="utf8")
    s=n.read_text("utf8")
    s=one(s,'if r=="IA_NATIVA_INSTALADA"&&out!=""{','if ui.cnPage==19&&r=="IA_YOFU_ENTRADA_LISTA"&&out!=""{iaSet(ui.nexasStatus,"Abre JavaScript IA.exe · perfil YOFU. F10 diagnóstico.");iaNEXASStatus(ui);return}\n if r=="IA_NATIVA_INSTALADA"&&out!=""{')
    n.write_text(s,encoding="utf8")
    shutil.copyfile(HERE/"yofu_integrated_windows.go",ui/"yofu_integrated_windows.go")
    print("YOFU_PROFILE_JAVASCRIPT_MENU_OK_23")
