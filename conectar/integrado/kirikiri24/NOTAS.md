# KIRIKIRI V0.13 de prueba

## Instalar o actualizar

Cierra el juego y abre Servidor.exe. Selecciona KIRIKIRI y el ejecutable original del juego. Una instalación reconocida de la V0.12 se actualiza en su misma carpeta. El instalador comprueba el recibo y guarda una copia del lanzador anterior. Se conservan la memoria local y las partidas.

Inicia con KiriKiri IA.exe. El lanzador inicia el original sin esperar a que se traduzca el catálogo. Cuando corresponde, solicita japonés para ese proceso. Para usar la configuración de Windows, mantén Ctrl al abrir. Para iniciar sin el puente, mantén Mayús al abrir.

## Corrección del inicio con japonés

El perfil temporal de Locale Emulator conserva la línea de comandos completa con sus comillas. Los nombres largos de carpetas con espacios ya no dependen de que Windows genere rutas 8.3. El lanzador conserva la ruta del archivo de inicio de KAG y el directorio de trabajo originales. F10 se oculta al aparecer cuadros de error o confirmación de Windows.

## Diálogos

- El juego conserva su cuadro de diálogo. El traductor entrega texto a KAG antes de que lo muestre.
- Se mantiene el procesamiento de escenas en los juegos compatibles con el puente KAG. En perfiles con firmas, XP3 y la opción de inicio compatible con startup.tjs se prueba una segunda vía que cambia el contenido de los mensajes de texto del analizador. Los comandos y destinos de las elecciones quedan en el juego.
- El traductor conserva la frase original si falta la conexión o la respuesta. El avance rápido puede dejar pasar frases nuevas. La consulta directa tiene un presupuesto compartido de espera de hasta 85 ms para el analizador y 140 ms para TextRender, una vez cada 400 ms, sin espera durante skip. Las respuestas tardías siguen disponibles para las siguientes apariciones y no se duplican solicitudes. Una frase sin traducción disponible se mantiene original, sin borrar el cuadro ni detener la animación.
- Se añade un adaptador de presentación para el método documentado TextRenderBase.render, y la detección de instancias KAGParserEx al enlazar la extensión. Los controles conocidos de estilo, tiempo y enlaces se conservan. Los formatos ambiguos conservan el original.
- Se retiraron la lectura del escritorio y los cuadros de traducción externos de la V0.10. F8 y F9 ya no controlan el lector de pantalla. El reconocimiento de letras se reserva para recursos gráficos de menús y opciones que el puente de escenas puede sustituir.
- Los juegos con interfaces privadas, motores modificados o restricciones de inicio pueden conservar el inglés. No se cambia el ejecutable, las firmas ni los archivos XP3.

## Comprobar con F10

F10 muestra la conexión, los reemplazos, las opciones y los errores. Una conexión por sí sola no confirma una traducción. Al avanzar una frase comprueba el contador Reemplazos y el texto del propio juego. El contador incluye las opciones de texto. No se repite el diálogo en el panel. Parser y render muestran llamadas efectivas, y se indican la mayor espera y las respuestas tardías recuperadas.

Si un juego sigue en inglés, el archivo IA Traductora/.local/KIRIKIRI/diagnostico.json distingue el inicio del módulo, la conexión con el analizador y la entrega de texto. Para informar del resultado basta ese archivo con una captura de F10. Guarda una copia antes de volver a abrir el mismo juego.
