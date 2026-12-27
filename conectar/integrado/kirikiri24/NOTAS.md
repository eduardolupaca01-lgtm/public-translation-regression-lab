# KIRIKIRI V0.10 de prueba

## Instalación y arranque

Cierra el juego, abre Servidor.exe y selecciona KIRIKIRI. Elige el ejecutable original, también para actualizar una instalación verificada de V0.9. Abre el juego con KiriKiri IA.exe. Se mantienen la memoria por juego y las partidas.

- Antes de abrir, se comprueba si el juego ya está en ejecución. Se reconocen también copias en otra carpeta si coinciden el nombre y contenido del ejecutable y los nombres y tamaños de los XP3. Si se detecta una partida abierta, se avisa en español sin cerrar su proceso.
- El lanzador examina el ejecutable, los archivos XP3 y los guiones de inicio legibles. Puede solicitar CP932 para juegos antiguos de 32 bits con nombres latinos e interfaces ANSI o mixtas. Se conserva el inicio normal en perfiles modernos y no se modifica el idioma de Windows.
- F10 indica JP 932 cuando se ha solicitado japonés o ya es el idioma del sistema. El diagnóstico registra el motivo en locale_reason. Mantén Ctrl al abrir para utilizar la configuración de Windows o Mayús para iniciar sin el puente de guiones.
- La selección automática es una estimación. Un error de sintaxis también puede proceder del guion o de un archivo dañado. Si una ruta resulta incompatible y Windows no facilita un nombre corto equivalente, conviene usar una ruta sencilla sin tildes.

## Opciones y gráficos

Se reconocen enlaces numerados y se da prioridad al texto visible de las decisiones. Se mantienen las etiquetas, los destinos y el código del juego. También se conservan el manejo de drawText y los perfiles de botones verificados de V0.7.

El motor consulta los nombres finales de los botones de KAG y prepara en segundo plano imágenes PNG de tres estados. Admite botones altos, rótulos centrados de dos líneas y títulos transparentes en zonas rectangulares. Los colores y el texto se aplican en la capa activa. Las imágenes originales no se sobrescriben.

Los recursos firmados, protegidos, ambiguos o incompatibles pueden requerir reconocimiento en pantalla. F9 activa o desactiva el OCR de pantalla. F8 alterna inglés y japonés según los idiomas de OCR disponibles en Windows. La cobertura depende de la legibilidad, el tipo de control y el soporte del juego para el puente.

El contador Gráficos informa de aplicaciones en el juego. Preparados cuenta imágenes disponibles y OCR identifica las detectadas por reconocimiento en los recursos. Las pruebas públicas usan material neutro.

## Cambios de V0.9

- En modo ventana, Windows mantiene el panel F10 también al iniciar con CP932. Se conserva el panel interno en pantalla completa cuando responde el juego.
- Con el puente conectado, los diálogos se dejan al motor. El lector de pantalla admite controles de menús y opciones verificados. Una coincidencia de nombre de archivo por sí sola no autoriza enviar texto libre al traductor.
- Si falta el puente, se lee primero la franja inferior de diálogo y se agrupan hasta cuatro líneas. Esta vía superpone la traducción en la posición del mensaje y depende del reconocimiento de Windows. Puede omitir mensajes muy breves, de poco contraste o fuera de esa zona. Los nombres de los hablantes, las barras de botones y F10 se filtran por separado.
- F10 muestra el modo de diálogo y los bloques que se han dibujado. F9 pausa la lectura en pantalla, incluido el respaldo de diálogo. F8 cambia el idioma del lector. Las capturas de trabajo son temporales. No se procesa audio.

## Cambios de V0.10

Sin conexión al guion, el mensaje se presenta en una ventana de Windows ajustada a su ubicación original. Esta superficie deja pasar los clics. El lanzador compara los píxeles de las letras con el resultado esperado en el escritorio y reintenta la presentación cuando no coinciden. La composición por píxel queda como segunda vía. Las capturas de verificación se usan en memoria.

Al pulsar F10 se muestran los bloques leídos, los enviados para dibujo y los verificados en pantalla. El panel incluye una vista previa de la última traducción recibida del diálogo. Los contadores no garantizan que cada línea sea correcta. La pantalla completa exclusiva y algunos sistemas de captura pueden impedir la comprobación, por lo que conviene probar también en ventana.

Se conserva la traducción interna de los juegos conectados. La actividad del fondo se filtra por la forma de las letras y una pulsación que termina la animación del texto ya no cancela por sí sola una lectura válida. Se descartan más barras de menú mezcladas con frases.
