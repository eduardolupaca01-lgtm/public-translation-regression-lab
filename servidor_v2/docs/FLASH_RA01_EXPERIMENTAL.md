# Servidor FLASH RA01 — primera ruta experimental AS3

## Uso
En Servidor seleccionar FLASH, elegir el SWF o un EXE proyector reconocido de una copia cerrada y pulsar Instalar traductor. La instalación conserva el archivo original y añade `IA Traductora/Flash` y `Jugar Flash con IA.exe`.

**Abrir `Jugar Flash con IA.exe` para esta prueba. Abrir el EXE original no activa este adaptador.** El lanzador utiliza Ruffle 0.8.0 incluido y un complemento AS3 nuevo; no requiere instalar el complemento antiguo de Adobe. Los recursos externos deben permanecer junto al juego en su estructura original.

Las partidas de este reproductor son independientes de las partidas del reproductor original; RA01 no las migra. Se conservan en `IA Traductora/Flash/saves`. Restaurar retira archivos propios registrados, no el original, la memoria ni esas partidas. Una reinstalación requiere restaurar primero y conservar la misma identidad del juego. No borrar archivos manualmente ni restaurar con la sesión abierta.

## Alcance
Primera ruta: SWF AS3/AVM2 sin compresión o zlib (FWS/CWS) y proyectores con pie reconocido. TextField de solo lectura, captura incremental y sustitución dentro del componente. Detección de inglés/japonés y traducción a español con el OPUS existente de Servidor; selector automático/inglés/japonés. Campos editables, contraseñas y HTML interactivo no se traducen. La aplicación de una respuesta comprueba el texto actual para no pisar la línea siguiente. Ajuste de tamaño limitado y fuente de sistema cuando faltan glifos; si no cabe conserva el original e informa el rechazo, no corta la frase.

No es compatibilidad universal. AVM1/ActionScript 1–2 se detecta pero no se instala con el adaptador AS3. AIR, ZWS/LZMA, texto estático convertido a curvas, imágenes, algunos sistemas de texto personalizados y múltiples estilos HTML necesitan rutas adicionales. Ruffle tampoco garantiza ejecutar todo contenido Flash. Un fallo de compatibilidad no se etiqueta como traducción completa.

## Preparación, memoria y rendimiento
Desde el arranque del complemento aparece una preparación opcional de hasta 25 segundos, con Continuar sin esperar y panel F10. Busca candidatos en constantes de los SWF y campos JSON reconocidos y prioriza las solicitudes visibles. Recorre también componentes cargados mientras se juega. La exploración tiene límites de tiempo, tamaño, profundidad y cantidad; la etiqueta de inventario parcial permanece. No promete leer todos los archivos ni traducir todo el juego en 25 segundos. Termina antes tras quietud comprobada; no reinicia una espera por cada frase. Recupera memoria por identidad del juego, idioma, texto y política; no sustituye modelos ni pesos.

La inferencia se ejecuta fuera del hilo de animación. Los recorridos gráficos tienen límites de elementos y tiempo; las medidas del ensayo pequeño no prueban el rendimiento de un juego grande. No se modifica la lógica ActionScript del autor. La preparación usa lectura, no reescritura indiscriminada de cadenas del código.

## Diagnóstico
Estado IA Traductora y Copiar diagnóstico funcionan aunque no se haya iniciado el juego. El panel diferencia detección, archivos verificados, arranque, conexión local, traducciones listas y aplicaciones. El informe guardado es el último informe, no prueba por sí mismo una sesión actual. Solo se exponen categorías y contadores; no rutas privadas, diálogos ni credenciales. Los modelos se ejecutan localmente. La comunicación del complemento es un puente autenticado en 127.0.0.1 con acceso limitado a recursos de esa copia. No hay un servicio de traducción de pago ni una IA nueva.

## Construcción y pruebas
Implementación nueva de Servidor. Las referencias históricas se usaron para definir casos de prueba, sin importar código de Tenshixgame ni modificar sus repositorios. Se parte de Unity Fix11 y se mantiene la lógica de los cinco módulos previos y la contraseña de entrega. Las dependencias públicas del reproductor y compilador están fijadas por SHA-256; sus licencias se incluyen. No se distribuyen fuentes del sistema, juegos ni partidas del usuario.

La validación separa pruebas unitarias de detector, restauración y memoria, ejecución nativa de un SWF sintético propio con traductor controlado, y prueba Windows del paquete con OPUS genuino, Ruffle real, reapertura y restauración. La publicación exige superar estas etapas. Ninguna de ellas certifica todavía un juego del propietario. El campo editable de la prueba debe conservarse y no enviarse a traducción.

Para informar fallos de un juego real: copiar el diagnóstico del módulo FLASH y el panel F10, indicando si abrió el lanzador nuevo. No enviar partidas ni credenciales.
