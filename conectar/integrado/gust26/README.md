# Motor 26 — GUST ENGINE V0.3 (perfil FT)

Nuevo botón en segunda columna de la última fila, junto a GAME MAKER. Conserva el paquete de 243 miembros y los ejecutables embebidos de los motores previos a partir del Servidor 25 V0.3 verificado.

## Alcance del perfil

Detección por PE x64, referencias nativas a tabla de mensajes, RDB de sistema/interfaz y cabecera XML.E v3. No se asume compatibilidad con todos los títulos de Gust/Koei Tecmo. El procesamiento se restringe al esquema FT comprobado. Los idiomas originales y los recursos de scripts, combate, estadísticas y gráficos se conservan.

En la copia aportada de FAIRY TAIL (2020) se inspeccionaron 588 entradas de archivo, se descodificaron 438 XML.E y se verificaron 11 121 identificadores y 10 316 atributos de mensaje en la tabla ENG, con 1 661 controles ESC y 3 784 saltos codificados. Las tablas comunes del juego referencian estos identificadores en diálogos, NPC, misiones, objetos e interfaz. La tabla de palabras secundaria no contiene material de juego sustancial. Las cifras son observaciones sobre una versión concreta, no una garantía de traducción completa.

## Funcionamiento

- Seleccionar el ejecutable original instalado. Instala **Gust Engine IA.exe** junto al juego, el trabajador OPUS local y una copia exacta del recurso original.
- El proceso de preparación comienza al instalar; se priorizan diálogos iniciales, sistema y combate, luego el resto. Los fragmentos se guardan en memoria por juego. No se envían datos del juego al repositorio.
- Solo se reemplazan atributos de texto completo; el resto de los bytes y todos los identificadores, saltos, marcadores de control y orden XML se validan. Los nombres propios, créditos y códigos quedan protegidos; roles comunes se traducen. Una fila sin traducción completa conserva el original.
- Se descodifican y recodifican los recursos mediante Gust Tools, comprobando que el resultado se puede descodificar exactamente. Antes de iniciar se aplica la última copia validada mediante escritura atómica con diario de recuperación.
- El juego se abre normalmente, en su idioma inglés. No se dibujan cuadros de diálogo externos. Solo hay un panel informativo F10. Se restaura la tabla original al cerrar; ante cierre abrupto se restaura en el siguiente arranque si los hashes coinciden. Si hubo cambios externos, se detiene para no sobrescribirlos.
- La tabla puede cargarse una vez al comienzo: las nuevas traducciones se aplican al siguiente inicio. En V0.2 se reserva una ventana inicial de 15 segundos antes de arrancar el juego, además del tiempo de inicialización de procesos. Para cobertura máxima, dejar acabar la preparación y reiniciar. No se garantiza traducción de toda la primera partida con caché fría.
- Shift al abrir o `--original`: restaurar y abrir sin traducción. `--restaurar`: restauración sin jugar, con el juego cerrado. `--sin-tildes` o `--con-tildes`: preparar una variante opcional; UTF-8 por defecto, pues francés ya utiliza caracteres acentuados. La representación en pantalla de los caracteres españoles y el ajuste al ancho real se deben probar en Windows.
- F10 indica mensajes aplicados al inicio y preparados, pendientes, estado OPUS y perfil. Las texturas/renderizado RDB no se procesan en V0.1. La presentación real en el juego y la cobertura total siguen pendientes de prueba; no se modifica el ejecutable original.

## Gust Tools

CLI independiente `gust_enc` de VitaSmith, GPL-3.0-or-later, fijado a [35f655c42dff052f0a1b49331611fd5a71a15ae0](https://github.com/VitaSmith/gust_tools/tree/35f655c42dff052f0a1b49331611fd5a71a15ae0). El lanzador incorpora su ejecutable, configuración, licencia y archivo del código fuente correspondiente, compilado sin cambios. No distribuye recursos, texto, binarios ni claves del juego. El traductor no modifica sistemas de licencia ni proporciona emuladores. 

## V0.2: traducción nativa en vivo

Para el ejecutable FT x64 comprobado por SHA-256 y firmas de funciones, el lanzador inicia exclusivamente el juego seleccionado y conecta un puente de consulta de mensajes y establecimiento de texto nativo. Se conservan originales intactos. El mapa de textos completos se actualiza en segundo plano, los fallos de caché se priorizan y el puente nunca espera a OPUS. Una nueva traducción puede sustituir el texto en la siguiente consulta del juego; también intenta refrescar el mismo panel cuando el motor vuelve a medir el texto o actualiza el componente de diálogo, solo en el hilo nativo y si la cadena visible sigue siendo la misma. La prueba sintética comprueba ese comportamiento; no equivale a una sesión real de FAIRY TAIL. Si otro perfil no coincide con la ABI, la ruta de recursos permanece como respaldo. No se toca la lógica, licencias ni texturas.

V0.2 reserva 15 segundos al abrir normalmente, priorizando el menú principal y las escenas iniciales. No hay garantía de acabar toda la traducción en ese tiempo; el trabajo en vivo continúa después. Shift abre sin espera ni puente.


## V0.3 — inicio medido y globos nativos

En una sesión aportada por el usuario, el perfil nativo aplicó 24 245 consultas, sin errores registrados, pero el contador de refrescos quedó en cero. La espera aparecía como una constante en F10, no una medición. Se mantiene el diseño de V0.2 y se añade un progreso de inicio de 15 segundos real medido y registrado, que se cierra antes de abrir el juego. La preparación comienza también durante la instalación. Los subtítulos de cinemáticas y los encuentros iniciales identificados por los datos de capítulo tienen prioridad; una consulta pendiente anticipa hasta cuatro filas de su misma secuencia. Las firmas verificadas del ejecutable habilitan también los ticks de los componentes nativos Tweet y Balloon, con comprobación del estado visible y del panel real. La prueba neutral incluye actualización de diálogo, globo, texto nativo ya cacheado y no sobrescritura de un diálogo que avanzó. Todo ocurre en el hilo normal del juego sin esperar a OPUS. No se promete refrescar cualquier componente desconocido ni terminar todos los textos en 15 segundos. La prueba de partida real sigue siendo necesaria. Conserva memoria de V0.1/V0.2 y los otros 25 motores.
