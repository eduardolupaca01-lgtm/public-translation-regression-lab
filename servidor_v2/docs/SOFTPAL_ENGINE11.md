# Motor 11 SoftPAL — instalación inmediata y diagnóstico F10

Rama experimental del Servidor público de Eduardo. El juego de referencia utiliza `ochibo_dl.exe`, `PAL.dll`, `data.pac`, `script.src`, `TEXT.DAT` y `POINT.DAT`.

## Flujo de arranque y recuperación (modo conservador)

1. Instalar conserva el escenario inglés verificado, la memoria SQLite local y los respaldos; no espera la traducción de miles de entradas.
2. Al abrir SoftPAL IA.exe, el lanzador adquiere el mutex de juego, aplica la caché verificada y comprueba ambos archivos antes de iniciar el proceso nativo.
3. Si no hay traducciones aplicables, se prepara un lote de hasta 64 entradas con OPUS, con espera máxima del trabajador de 45 segundos. Se publican únicamente filas completas y seguras disponibles; si faltan traducciones, el juego conserva su texto original.
4. Durante la partida OPUS aprende en SQLite y el F10 informa las entradas aceptadas. Solo se publica un nuevo lote tras una salida normal y el cierre del trabajador. El mismo mutex se mantiene hasta el final de esa publicación.
5. La política `bounded-inplace-v1` prueba el contexto de operandos del escenario antes de considerar una entrada. No modifica script.src, no agrega bytes al TEXT.DAT y conserva las cabeceras, terminadores y presupuestos de bytes por línea. Un texto que no cabe, un marcador incierto o un contexto no reconocido se mantiene en inglés. La política es deliberadamente conservadora; no constituye certificación de todas las variantes o funciones indirectas.
6. Se registra la identidad de la copia, hashes, número de textos al abrir, duración, modo y código de salida del juego. Si la salida es distinta de cero no se publica otro lote. La próxima apertura de la misma copia y huellas inicia una sesión diagnóstica con el respaldo inglés y OPUS pausado, preservando SQLite y las partidas. Una salida normal de esa sesión permite volver al modo normal en el siguiente arranque. El último error permanece separado.
7. Restaurar SoftPAL posee el mutex durante toda la operación, recupera los archivos verificados y conserva SQLite y partidas.

## Verificaciones

- La publicación usa registros sintéticos para comprobar que los textos cortos se mantienen dentro de su espacio original, los punteros no cambian y los textos que no caben permanecen intactos.
- Se verifica migración desde el publicador de tabla ampliada y recuperación diagnóstica sin perder memoria.
- Se prueban el lote de arranque acotado, la lectura del código de salida y la exclusión de restauración y publicación.
- El recibo puede mostrar menos textos aplicados que antes: no implica que se hayan eliminado traducciones de SQLite.
- Se conserva la compilación integrada de los once motores. No se incluyen archivos de juegos en CI.

**Limitación:** esta estrategia no es un hook de traducción en vivo. Solo publica durante el prearranque o después de una salida normal. No garantiza que todos los primeros diálogos tengan una versión que quepa en su espacio original. La estabilidad visual y de ejecución requiere prueba de Windows en el videojuego real; un código de salida no nulo no demuestra por sí solo que una traducción haya originado el fallo.
