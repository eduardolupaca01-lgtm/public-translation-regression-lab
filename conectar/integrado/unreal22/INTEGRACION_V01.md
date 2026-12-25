# Motor 22 · Unreal Engine V0.1

Primera integración experimental sobre Servidor 21 Chime V0.12. El instalador conserva los otros 21 motores y sus recursos, herramientas OPUS, modelo EN/JA y memoria. Perfil inicial limitado a los hashes del ejecutable Dice UE 5.2.1 de Goblin Slayer NF analizado. No redistribuye archivos del juego ni traducciones externas.

- PAK v11 reversible con las rutas exactas de Game.locres y tablas de escenarios; no cambia PAK, UTOC, UCAS ni partidas originales.
- Datos de juego IoStore: inventario de solo lectura, precarga de frases encontradas; captura dinámica UMG experimental mediante API Lua de UE4SS 3.0.1. No se afirma que el motor haya presentado ninguna sustitución hasta observarla. No se modifica la lógica de juego ni DataTables crudas.
- Lanzador generado junto al ejecutable seleccionado, recibo .ia-unreal-install-v2, bitácora de cobertura, memoria, errores y pendientes.
- Arranque normal con preparación acotada a 15 segundos después de la lectura/validación del perfil; ventana, F10 morado. Mayús para preparar todo; Ctrl o --estatico para prescindir del complemento temporal. --restaurar solo retira archivos propios verificados; no borra memoria.
- UE4SS, MIT, empaquetado desde la versión oficial v3.0.1 en CI. Decodificador separado ooz GPLv3, código fuente y licencia dentro de la distribución. Nada se descarga al jugar.
- Compatibilidad de presentación, orden de montaje real de PAK, textos no UMG y geometría de HUD necesitan prueba real en Windows. La persistencia de traducción dinámica depende del enlace UMG; el paquete estático se reconstruye al volver al juego. No se promete cobertura del 100%.
