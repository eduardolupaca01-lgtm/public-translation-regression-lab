# Servidor FLASH RA02 — AVM1 y AVM2 experimental

## Instalación y prueba
Restaurar una instalación RA01 con el instalador correspondiente o usar una copia limpia y cerrada. Seleccionar FLASH, elegir el SWF o un proyector reconocido, instalar y abrir **Jugar Flash con IA.exe**. El EXE original no activa el complemento. Los originales no se modifican. Se conserva IA Traductora/Flash, la memoria y las partidas de Ruffle durante la restauración; no se migran las partidas de Adobe. Se mantiene la contraseña anterior de entrega.

El nuevo diagnóstico distingue el último intento del lanzador de la sesión del trabajador. Ausencia de sesión no demuestra que el juego haya sido abierto mediante el lanzador. Las etapas y fallos se registran con categorías, sin publicar rutas privadas, textos ni credenciales.

## Cambios
Se incluye un adaptador AVM1/ActionScript 1–2 independiente, además del adaptador AVM2/ActionScript 3. Ambos utilizan la misma IA local OPUS existente, memoria, preparación opcional de hasta 25 segundos y controles F10. El AVM1 protege campos editables, contraseñas y campos ligados a variables de la lógica del juego. La inferencia no se ejecuta en el hilo de animación.

MZ es la cabecera de un ejecutable Windows, no RPG Maker MZ ni la compresión Flash. Se informa por separado el contenedor y el SWF interno FWS/CWS/ZWS. Se incorpora lectura LZMA con límites de diccionario, salida y estructura. Se amplían los límites de SWF a 512 MiB y el inventario a dos millones de etiquetas, manteniendo rechazos de entradas truncadas y malformadas.

Un reproductor independiente junto a un solo SWF puede seleccionar ese SWF conservando la identidad del juego real. Si hay varios SWF se pide elegir uno, sin ejecutar todos ni adivinar. Se admite un SWF validado en el límite del overlay PE; no se buscan firmas arbitrarias en código nativo y no se elude cifrado o autenticación.

Los recursos relativos se conservan; el puente admite consultas de caché acotadas en recursos del juego, no en la API. El servidor sigue en loopback autenticado. AVM1 y AVM2 usan puentes adecuados a sus respectivas máquinas virtuales.

## Preparación y límites
La preparación prioriza textos visibles y candidatos de recursos reconocidos; sigue durante la partida. No garantiza leer el guion completo en 25 segundos. Las colecciones deben conservar su estructura. El soporte de lectura de un formato no garantiza que Ruffle ejecute todas sus APIs.

Esta revisión no promete traducción universal. Texto estático dibujado, curvas o imágenes, motores Stage3D y sistemas de texto propios, AIR y contenedores cifrados no tienen aceptación general. Un campo ligado a una variable se protege, no se cambia a ciegas. Los idiomas de OPUS incluidos siguen siendo inglés/japonés hacia español.

## Pruebas
Las pruebas separan: detección estructural de archivos aportados localmente; arranque limitado con traductor controlado; SWF sintéticos propios en Ruffle real; y ejecución Windows del paquete final con OPUS real, memoria en reapertura y restauración para AVM1 y AVM2. Solo las últimas pruebas usan el OPUS empaquetado. Ninguna certifica todas las escenas de los juegos del propietario.

No se suben juegos, fuentes, partidas ni sus diálogos al repositorio. No se modifica la lógica de los cinco módulos anteriores. Si falla un juego, copiar Estado IA Traductora y F10 indicando si se abrió Jugar Flash con IA.exe.

## RA02 delivery repair (2026-12-04)

Runs 47432208148 and 47437221936 built the EXE but failed before packaged OPUS acceptance. The RA01 package reader still required four Flash assets while RA02's packer included five (the new AVM1 SWF). The second run's diagnostic also expected two Unity profiles instead of the three existing Fix11 profiles. This scoped RA02 composition delta updates the exact five-file Flash set, rejects missing/extra/empty/unsafe entries, and retains the existing manifest, aggregate size limits, model pins and strict Unity certification gate. The diagnostic validates the precise three experimental Unity profiles and the four compiled Flash pins against the actual sealed package. A synthetic appended-ZIP regression runs in the existing RA07 contract step on Windows and Linux before expensive packaging. The original delivery workflow and encrypted archive password are unchanged. No game certification or successful delivery is claimed until the new run completes.
