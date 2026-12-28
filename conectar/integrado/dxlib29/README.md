# DXLIB V0.2 · motor 29
Perfil piloto exacto para el juego proporcionado por el usuario: PE x86, DXArchive v4, SHA-256 de EXE y data/data.dxa. No se distribuyen archivos ni textos del juego.
- Inventario local de solo lectura: 1.562 entradas totales; 51 archivos de texto inglés estructurados, 839 candidatos en la prueba local. Menús, objetos, instrucciones, eventos y demás texto dibujado se priorizan.
- Intercepta una llamada cdecl verificada después del formateo varargs en el EXE del juego (458 referencias al wrapper), no las funciones de lógica.
- La tabla de traducciones se actualiza en memoria, consulta no bloqueante del render. OPUS trabaja aparte. Primera preparación hasta 15 segundos; memoria para siguientes sesiones. CP932 narrow: las tildes incompatibles se convierten a letras base, no desaparecen.
- No altera data.dxa, EXE original, imágenes, ni partidas, no recopia el juego. F10 es únicamente diagnóstico. El perfil exacto se comprueba antes de instalar y ejecutar. Shift al abrir DxLib IA.exe abre original.
- CI verifica la fixture neutra DXA v4, puente x86 y menú 29, conserva 243 payloads y los lanzadores de la base GAME MAKER V2. El juego real no se ejecuta en CI; la cobertura de render, ajuste de ancho de diálogo y textos de textura quedan por validar en Windows.

V0.2 corrige el rechazo de V0.1: la ruta del archivo es data/data.dxa, no data.dxa junto al EXE. El instalador, recibo y runtime usan la misma ruta fija. Pruebas neutrales comprueban detección y rechazo de archivos incorrectos.
