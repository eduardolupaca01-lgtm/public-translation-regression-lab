# KIRIKIRI V0.15 de prueba

## Instalar o actualizar

Cierra el juego y abre Servidor.exe. Selecciona KIRIKIRI y el ejecutable original del juego. Una instalación reconocida de la V0.14 se actualiza en su misma carpeta. El instalador comprueba el recibo y guarda una copia del lanzador anterior. Se conservan la memoria local y las partidas.

Inicia con KiriKiri IA.exe. El lanzador inicia el original sin esperar a que se traduzca el catálogo. Cuando corresponde, solicita japonés para ese proceso. Para usar la configuración de Windows, mantén Ctrl al abrir. Para iniciar sin el puente, mantén Mayús al abrir.

## Corrección del inicio con japonés

El perfil temporal de Locale Emulator conserva la línea de comandos completa con sus comillas. Los nombres largos de carpetas con espacios ya no dependen de que Windows genere rutas 8.3. El lanzador conserva la ruta del archivo de inicio de KAG y el directorio de trabajo originales. F10 se oculta al aparecer cuadros de error o confirmación de Windows.

## Diálogos

- El juego conserva su cuadro de diálogo. El traductor entrega texto a KAG antes de que lo muestre.
- Se mantiene el procesamiento de escenas en los juegos compatibles con el puente KAG. En perfiles con firmas, XP3 y la opción de inicio compatible con startup.tjs se prueba una segunda vía que cambia el contenido de los mensajes de texto del analizador. Los comandos y destinos de las elecciones quedan en el juego.
- El traductor conserva la frase original si falta la conexión o la respuesta. El avance rápido puede dejar pasar frases nuevas. La V0.13 perdía frases nuevas al limitar la espera a 85/140 ms. Ahora se prioriza el texto visible y se despierta el worker ocupado en su espera de cola. Se dispone de un presupuesto por ráfaga de hasta 2,5 s en la primera consulta fría, y de hasta 900 ms después de una pausa normal. Cuando termina correctamente esa primera consulta, la carga inicial no consume el presupuesto normal de la siguiente frase. No hay espera durante skip, y una ráfaga no acumula una espera por cada fragmento. Las respuestas tardías se reutilizan. Se evita la caché negativa de rutas de TVP con nombres de consulta únicos que se normalizan al mismo archivo local, sin vaciar la caché global de recursos. Si el callback original de KAG entrega una escena, se anticipan sus líneas sin alterar el contenido ni cargar archivos protegidos fuera de su flujo normal. La primera traducción sin memoria todavía puede tardar.
- Se añade un adaptador de presentación para el método documentado TextRenderBase.render, y la detección de instancias KAGParserEx al enlazar la extensión. La V0.13 añadía o descartaba argumentos en ciertas variantes de TextRender, causando Invalid argument count. V0.14 reenvía exactamente la cantidad, tipos, objetos y valores de todos los argumentos originales, sustituyendo exclusivamente el texto. Los controles conocidos de estilo, tiempo y enlaces se conservan. Los formatos ambiguos conservan el original.
- Se retiraron la lectura del escritorio y los cuadros de traducción externos de la V0.10. F8 y F9 ya no controlan el lector de pantalla. El reconocimiento de letras se reserva para recursos gráficos de menús y opciones que el puente de escenas puede sustituir.
- Los juegos con interfaces privadas, motores modificados o restricciones de inicio pueden conservar el inglés. No se cambia el ejecutable, las firmas ni los archivos XP3.

## Comprobar con F10

F10 muestra la conexión, los reemplazos, las opciones y los errores. Una conexión por sí sola no confirma una traducción. Al avanzar una frase comprueba el contador Reemplazos y el texto del propio juego. El contador incluye las opciones de texto. No se repite el diálogo en el panel. El JSON registra la cantidad mínima y máxima de argumentos de render, fallos nativos y solicitudes atendidas. Parser y render muestran llamadas efectivas, y se indican la mayor espera y las respuestas tardías recuperadas.

Si un juego sigue en inglés, el archivo IA Traductora/.local/KIRIKIRI/diagnostico.json distingue el inicio del módulo, la conexión con el analizador y la entrega de texto. Para informar del resultado basta ese archivo con una captura de F10. Guarda una copia antes de volver a abrir el mismo juego.

## V0.15: preparación de diálogos completos

- El analizador observa la escena ya cargada mediante curStorage/curLine y, en su temporizador, lee la misma escena mediante la API local de almacenamiento del motor. No clona el parser, ejecuta scripts adicionales del juego, modifica archivos originales ni evita protecciones. Se prioriza la página actual y las siguientes, con cola acotada en segundo plano. Si el almacenamiento no está disponible, se conserva la ruta anterior.
- Los bloques de líneas contiguas se agrupan conservando las órdenes nativas. La respuesta de una página conocida solo se publica cuando todas sus líneas válidas están disponibles. La caché de traducciones se entrega al motor en lotes inmutables y se utiliza sin IPC por línea. Después del precargado, una página todavía sin preparar tiene una espera máxima de 180 ms por ráfaga (excepto la inicial fría); si no llega, se conserva el original. No se cambia la lógica del adaptador TextRenderBase.
- F10 indica escenas anticipadas y aciertos de caché rápida. Las pruebas de Windows utilizan recursos neutrales propios, no los juegos privados del usuario.
