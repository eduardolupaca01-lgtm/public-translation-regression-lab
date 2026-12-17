# Motor 12 — CatSystem2 (perfil KIF overlay v1)

Nueva hoja debajo de SoftPAL. Identificación mediante PE x86, la biblioteca
cs2conf.dll, firma CatScene y la cabecera KIF. No es Ren'Py ni SoftPAL.

Perfil inicial: una edición examinada de The Fruit of Grisaia. El hash del EXE
y el hash combinado de todos los escenarios efectivos se comprueban antes de
publicar. Otras ediciones se detectan, pero no se instalan automáticamente.

## Evidencia local, sin redistribuir recursos
* 16 volúmenes RAR5, 6 archivos base/actualizaciones con índices reconocidos.
* 384 escenarios efectivos después de aplicar prioridades de actualización.
* 78 258 registros de mensaje (0x20), de los cuales 66 018 candidatos del
  perfil conservador de controles. No equivale a traducciones aceptadas.
* Todos los escenarios efectivos pasan lectura y reconstrucción estructural
  sin cambios, conservando sus tablas de bloques y registros.

## Operación
1. Seleccionar el EXE principal de una copia cerrada.
2. Instalar IA Traductora; no se inicia OPUS ni cambia un recurso original.
3. Abrir CatSystem2 IA.exe. Si no hay parche, permite preparar todo o un lote
   inicial con límite nominal de 75 s de inferencia, más análisis/reconstrucción.
   El lote inicial no cubre toda la historia.
4. Para mayor cobertura, usar Preparar traducción completa en Servidor con el
   juego cerrado. La memoria SQLite evita recalcular traducciones validadas.
   El mismo botón permite pausar en el límite del lote actual sin perder memoria.
5. F10 durante el juego informa cuántos diálogos fueron preparados al abrir,
   no cuántos se dibujaron. Estado / Diagnóstico y Copiar diagnóstico muestran el perfil, progreso,
   resultado OPUS, recibo del paquete y último código de salida del juego.
6. Restaurar original elimina solo update99.int si coincide con el recibo;
   conserva la memoria, el traductor y los originales del juego.

La implementación prepara un paquete KIF adicional **antes del inicio**.
La enumeración update??.INT y el número de prioridad se observaron en el EXE.
No se vuelve a escribir scene.int, update*.int existentes, ni se modifica
memoria del proceso. No es traducción en vivo: las líneas nuevas requieren
preparación previa. No se ha verificado la prioridad efectiva en una ejecución
visual del juego real en Windows. El primer perfil es una beta conservadora,
no traducción completa certificada. El español se normaliza a ASCII por
seguridad de la codificación nativa; opciones, nombres, comandos, gráficos
y marcadores desconocidos permanecen intactos.

Pruebas públicas: archivos sintéticos neutrales para KIF cifrado/sin cifrar,
CST, reconstrucción selectiva, OPUS congelado, transacción y restauración.
No se incorporan juegos, escenas, voces, fuentes, claves de un título o
partidas al repositorio o a GitHub Actions.
