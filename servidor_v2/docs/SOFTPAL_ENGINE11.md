# Motor 11 SoftPAL — instalación inmediata y diagnóstico F10

Rama experimental del Servidor público de Eduardo. El juego de referencia utiliza `ochibo_dl.exe`, `PAL.dll`, `data.pac`, `script.src`, `TEXT.DAT` y `POINT.DAT`.

## Flujo corregido

1. **Instalar IA Traductora** copia el ejecutable `SoftPAL IA.exe`, OPUS JA/EN, memoria SQLite, una petición de traducción y copias verificadas de los dos archivos originales. No ejecuta OPUS ni modifica `script.src`/`TEXT.DAT` al instalar.
2. El usuario abre **`SoftPAL IA.exe`**. Se lanza el juego inmediatamente, sin esperar las 8.093 entradas. El trabajador OPUS se inicia por separado y sigue funcionando si el juego se cierra antes de terminar.
3. La primera sesión puede mostrar el inglés existente. **No se promete traducción inmediata del primer diálogo.** OPUS prepara la versión española en segundo plano; F10 despliega su progreso, número de entradas procesadas, traducciones aceptadas y omisiones. El instalador nunca muestra ese contador en su barra inferior.
4. El trabajador mantiene un HANDLE de la sesión original y se detiene al terminar el juego. El lanzador espera a que SQLite cierre correctamente y, después de liberar el mutex de juego, ejecuta el modo de caché sin modelos: verifica hashes, referencias de `SCRIPT.SRC`, etiquetas y símbolos CP932, y aplica automáticamente las traducciones aceptadas a `script.src` y `TEXT.DAT`. El lanzador termina al finalizar esa publicación; no deja procesos residentes ni obliga a abrir el juego una segunda vez para aplicar el lote.
5. Al volver a abrir `SoftPAL IA.exe`, el juego usa los diálogos españoles aceptados en sus cuadros nativos; los que fallan la validación conservan el inglés existente. El indicador F10 es pequeño, centrado y transparente a los clics. No hay una segunda caja de subtítulos.
6. **Restaurar SoftPAL** recupera exactamente los dos archivos anteriores y retira solo archivos propios del complemento, sin borrar partidas ni SQLite. No puede ejecutarse mientras el juego o el trabajador están activos.

## Verificaciones

- Botones Win32 con propietario de dibujo: EXE, INSTALAR IA TRADUCTORA, Estado / Diagnóstico y Restaurar SoftPAL comparten el estilo y las descripciones de otros motores.
- Reglas de identificación: solo perfil SoftPAL confirmado; evita mezclar datos del PAC original con una edición localizada distinta.
- Preparación: archivo de entrada SHA-256, OPUS de la infraestructura actual, caché SQLite por juego, resultados locales.
- Publicación: `TEXT.DAT` nuevo añade frases, `script.src` solo modifica referencias comprobadas; transacción en dos archivos con recibo `prepared` recuperable.
- Seguridad: ejecución del juego sin bloqueos, limitación de códigos de formato, mutex de sesión, bloqueo del trabajador y comprobación de PID antes de restaurar.
- Regresiones propias en Windows y Linux; compilación integrada de once motores requiere **Success** y un artefacto verificable antes de entregarlo.

**Limitación técnica expresamente reconocida:** SoftPAL todavía no implementa un hook de traducción en vivo para frases nuevas en el mismo instante en que aparecen. La primera sesión puede mostrar inglés mientras OPUS construye la memoria; al cerrar, el lanzador aplica automáticamente las traducciones validadas. Las siguientes sesiones muestran el español ya preparado. La prueba visual real con el título de referencia sigue pendiente y no se declara superada solo con pruebas simuladas.
