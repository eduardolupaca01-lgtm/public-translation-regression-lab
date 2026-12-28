from pathlib import Path
import shutil
HERE=Path(__file__).resolve().parent
def once(s,a,b):
 assert s.count(a)==1,(a,s.count(a));return s.replace(a,b,1)
def apply(ui):
 ui=Path(ui);p=ui/'gamemaker_integrated_windows.go';s=p.read_text('utf8')
 s=once(s,'func pgProbe(game string)(pgInfo,error){','func pgProbe(game string)(pgInfo,error){\n if gmStudioCandidate(game){return gmStudioProbe(game)}')
 s=once(s,'func pgSummary(r pgInfo)string{return','func pgSummary(r pgInfo)string{if r.Format=="STUDIO-VM17"{return "GAME MAKER V3.2 · GameMaker Studio VM17 x64 · familia verificada · EdgeVN antes del render · data.win de solo lectura · OPUS local, F10, no cuadros externos."};return')
 s=once(s,'func pgInstall(game string)(string,error){','func pgInstall(game string)(string,error){\n if gmStudioCandidate(game){return gmStudioInstall(game)}')
 s=once(s,'func pgReport(game string)string{','func pgReport(game string)string{\n if gmStudioCandidate(game){return gmStudioReport(game)}')
 s=once(s,' yes,_,_:=iaUser32.NewProc("MessageBoxW")',' if gmStudioCandidate(ui.nexasFile){q="Cierra el juego. GAME MAKER V3.2 instalará Game Maker IA.exe para GameMaker Studio x64. Preparación inicial máxima 15 s, OPUS local, texto nativo de parrafos, EdgeVN y F10. Sin modificar data.win, imágenes, partidas ni EXE original. Mantén Shift al iniciar para abrir el original. ¿Continuar?"}\n yes,_,_:=iaUser32.NewProc("MessageBoxW")')
 p.write_text(s,'utf8');shutil.copyfile(HERE/'studio_integrated_windows.go',ui/'studio_integrated_windows.go')
 p=ui/'conectar_windows.go';s=p.read_text('utf8');s=once(s,'Motor 25 · Game Maker V0.3. Letras compatibles y mejor ancho de diálogo. Pixel Game Maker MV x86, detección TextData nativa.','Motor 25 · GAME MAKER V3.2. Pixel Game Maker MV x86 (V0.3 conservado) y GameMaker Studio VM17 x64 (familia de render VM17 verificada; verificación SHA-256 de recursos grandes por bloques).');p.write_text(s,'utf8')
 print('GAME_MAKER25_STUDIO_ROUTE_SAME_BUTTON_28_TOTAL')


