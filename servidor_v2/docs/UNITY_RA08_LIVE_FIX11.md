# Unity RA08 Fix11 — validación de instalación y arranque observable

Continúa Fix10 sin cambiar los modelos OPUS, la contraseña de entrega, las memorias ni la lógica de los demás motores. Conserva los tres adaptadores y la captura incremental. No certifica compatibilidad universal ni da por resueltos los cuatro juegos.

## Causa reproducida
Fix10 instalaba BepInEx/patchers/UnityRA.Boot.dll, pero verified_installation del trabajador rechazaba ese mismo archivo con IA_UNITY_RA_DEPLOYMENT_FILES antes de publicar la sesión. La regresión se reproduce con instalación, recibo, hashes y enlaces físicos coherentes. Explica un fallo determinista de los paquetes Mono de Fix10. Los registros suministrados de un juego confirman complemento 0.8.10 iniciado y trabajador sin conexión con reinicios. No hace falta atribuirlo a los modelos, a Internet o al idioma del texto.

Se autoriza solamente el nombre exacto del parcheador propio, para Mono. Siguen verificándose hashes, enlaces, ejecutable, propietario, modelo y plan. No se autoriza la carpeta de parcheadores completa.

## Diagnóstico y recuperación
El complemento pasa al trabajador un informe de arranque distinto por intento. Solo se admiten categorías acotadas, sin rutas, diálogos ni credenciales. Se registran las fases de validación y el código de fallo. Un rechazo permanente de propiedad o integridad no provoca reinicios inútiles. Los fallos de transporte transitorios conservan reintentos limitados fuera del hilo del juego; identidad o formato inválido no se confunden con un fallo de red. El indicador no presenta una validación fallida como carga activa.

## Activación Mono condicionada por evidencia
Para instalaciones nuevas se leen únicamente las tablas de importación del ejecutable y UnityPlayer.dll. Cuando importan version.dll y ninguno importa winhttp.dll, el instalador puede usar los mismos bytes del proxy verificado por el catálogo bajo el nombre version.dll, después de verificar sus exportaciones requeridas. En casos desconocidos conserva winhttp.dll. Nunca instala ambos, modifica el ejecutable ni sobrescribe DLL ajenas. El recibo conserva el nombre elegido; inspección y restauración usan ese mismo nombre.

Es una medida general de compatibilidad, no la confirmación de la causa del juego sin marca de arranque. Su EXE y UnityPlayer.dll no se incluyeron entre los datos disponibles. Las pruebas sintéticas y la comprobación de exportaciones no sustituyen probar la activación en ese juego.

## Metadatos IL2CPP
El diagnóstico diferencia archivo ausente, ilegible, cabecera truncada, firma no reconocida o versión inválida. Conserva el rechazo a instalar cuando no hay cabecera válida. El archivo global-metadata.dat del caso bloqueado no está entre los archivos inspeccionados; su fallo exacto y una posible adaptación siguen pendientes. No se omite la validación ni se declara que ese juego ya pueda instalarse.

## Laboratorio y alcance
La prueba de paquete ahora exige el archivo Mono x64 real incrustado en el EXE y todos sus archivos, incluido UnityRA.Boot.dll. El laboratorio anterior usaba cuatro archivos de ejemplo y no podía detectar esta incompatibilidad. Se verifican la sesión del trabajador congelado, OPUS japonés/inglés y reapertura con memoria. El proceso padre de laboratorio no es un jugador Unity, y no carga las DLL; aprobarlo no demuestra traducción visual en los juegos.

Los contratos nuevos cubren parcheador propio y ajeno, hashes alterados, enlaces físicos, proxy único, archivo ajeno, selección y restauración de activación, códigos de arranque estrictos y errores de metadatos. No se publican archivos de juego, partidas, fuentes ni registros privados.

Probar con copia limpia y cerrada, conservando el instalador de la versión anterior para restaurar su instalación. No mezclar paquetes ni renombrar manualmente DLL. La extracción adicional de formatos desconocidos no se considera terminada en esta revisión; primero debe funcionar el arranque y la sesión.
