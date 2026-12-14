# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia ni reemplaza el ejecutable del motor. Los diálogos, nombres y backlog usan el hook LIVE y el trabajador OPUS. Las opciones almacenadas como registros tipo 3 en `Scene*.pck`, que el renderizador no expone de forma fiable, se preparan con el mismo OPUS y la misma memoria antes de iniciar el motor; cada paquete se respalda con SHA-256 y se restaura al cerrar el juego.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, instala el runtime OPUS, copia el launcher y el hook y comprueba sus huellas SHA-256. La instalación no modifica los paquetes del juego.
5. En la carpeta original, abre `SIGLUS IA.exe`. El launcher recupera primero cualquier parche anterior, prepara las opciones tipo 3 con OPUS, verifica que todas las traducciones pendientes estén aceptadas, aplica los cambios reversibles y luego inicia el motor original con el hook LIVE.

El botón **Estado IA Traductora** solo comprueba la instalación y los archivos. No crea copias ni inicia el juego. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Qué hace SIGLUS IA.exe

Al abrir `SIGLUS IA.exe` sin argumentos, el launcher:

- Lee el recibo de instalación y verifica el SHA-256 del ejecutable del juego.
- Recupera cualquier parche de escena que haya quedado de una sesión interrumpida.
- Extrae los registros de escena, prepara las opciones tipo 3 mediante el trabajador OPUS y la memoria persistente, y valida el conjunto completo antes de modificar ningún paquete.
- Crea respaldos SHA-256 y aplica las traducciones de opciones a los `Scene*.pck` correspondientes.
- Inicia el motor original, carga el hook x86 y conecta el trabajador OPUS para los diálogos y demás textos visibles.
- Si la preparación falla o alguna opción pendiente es rechazada, restaura los paquetes y no inicia el juego.
- Al cerrar el juego, restaura cada `Scene*.pck` desde su respaldo verificado. Si el proceso se interrumpe, el siguiente lanzamiento restaura antes de verificar la identidad del juego.

No se debe iniciar el launcher con rutas o parámetros manuales para el uso normal. El modo con argumentos se conserva únicamente para diagnóstico.

## Traducción LIVE y opciones SELBTN

La ruta de diálogo LIVE sigue siendo bajo demanda. Las opciones SELBTN usan una preparación reversible previa al lanzamiento porque el motor no las entrega de forma fiable al hook de texto:

1. El trabajador extrae los mapas de cada `Scene*.pck` con el perfil de cifrado verificado.
2. Identifica todos los registros de opciones tipo 3 por su estructura, sin depender de frases fijas. Las dos etiquetas SELBTN confirmadas en la captura también se reconocen si una versión del exportador las clasifica como tipo 1 o 2; no se incluyen indiscriminadamente los demás registros de esos tipos.
3. Reutiliza la memoria SQLite y envía las opciones pendientes al mismo trabajador OPUS, con la misma validación de calidad.
4. Si no se detecta ningún registro de opción, o si OPUS rechaza una opción pendiente, no se inicia el juego ni se aplican parches parciales.
5. Si las opciones detectadas ya están en español, el paquete no se modifica. Si hay traducciones nuevas o recuperadas de la memoria, reconstruye únicamente esos registros y las etiquetas confirmadas, preserva el resto de los datos y verifica el paquete.
6. El juego se inicia con las opciones disponibles en español; los diálogos siguen traduciendo por la ruta LIVE.

Los textos de diálogo, nombre, backlog y UI que sí captura el hook comparten una única cola FIFO. No se añade un diccionario fijo ni se cambian las traducciones aprobadas. Al cerrar el juego, los paquetes se restauran desde copias cuya huella debe coincidir con el original. Si Windows interrumpe el proceso, el siguiente inicio restaura antes de comprobar la identidad del juego.

## Archivos y memoria

En la carpeta del juego se instalan:

- \`SIGLUS IA.exe\`
- \`IA Traductora/SIGLUS/siglus-live-hook.dll\`
- \`IA Traductora/SIGLUS/install-v1.json\`
- La licencia de MinHook.

El trabajador OPUS y la caché aislada por juego se guardan bajo el perfil local de Windows:

- \`%LOCALAPPDATA%/IA Traductora/Siglus/<fingerprint>/engine/\`
- \`%LOCALAPPDATA%/IA Traductora/SiglusBeta/<cache-key>/\`

El recibo vincula el launcher con el ejecutable y los paquetes de escenas detectados. Si el juego cambia, se debe volver a verificar/reinstalar antes de iniciar otra sesión.

## Cobertura y límites de esta beta

- Motor SIGLUS x86 y archivos de escenas \`Scene*.pck\`.
- Captura de diálogos, nombres, backlog y call-sites adicionales que llegan a \`msg::add_msg\`; los no clasificados se envían como texto traducible.
- Trabajador OPUS japonés/español e inglés/español con memoria persistente.
- El hook solo sustituye texto cuando recibe una traducción válida; si no, conserva el original.
- Las opciones SELBTN se preparan a partir de todos los registros tipo 3 y de las dos etiquetas confirmadas cuando el exportador las clasifica como tipo 1/2; no dependen de una lista cerrada de frases. Si no se detectan opciones, el prelaunch falla de forma segura. Si ya están en español, no reescribe el PCK. F10 distingue opciones preparadas desde PCK de opciones capturadas por el hook LIVE.
- No se considera validada hasta que el usuario pruebe el ejecutable con su juego real y comparta el diagnóstico.

## Validación de compilación

La compilación de FLASH RA16 debe incluir los cinco recursos SIGLUS del paquete: trabajador, CLI de escenas, licencia Unicode, launcher LIVE x86 y hook LIVE x86. El workflow debe compilar y probar los dos binarios nativos x86, empaquetarlos y comprobar sus hashes antes de publicar el EXE.


## Corrección de arranque RA01

La versión anterior creaba el proceso con `CREATE_SUSPENDED` e intentaba enumerar inmediatamente `kernel32.dll`. En ese punto el cargador de Windows todavía podía no haber inicializado los módulos del proceso, provocando `SIGLUS_LIVE_KERNEL32_NOT_FOUND`.

El launcher ahora prepara primero las variables y los eventos, reanuda el hilo inicial para que Windows complete la carga de módulos y espera de forma acotada a `kernel32.dll` antes de inyectar el hook. El test nativo `siglus-live-module-wait-test` reproduce el arranque suspendido y comprueba que la espera encuentra el módulo después de reanudar el proceso.


La dirección remota de `LoadLibraryW` se calcula respecto del módulo que realmente contiene la función. Esto cubre tanto una exportación directa de `kernel32.dll` como una función reenviada a `KernelBase.dll`; no se presupone que ambos módulos compartan la misma base.


## Runtime diagnostics

The compact status indicator remains anchored to the top-right corner of the game client. F10 opens the diagnostics panel. The native game thread never waits for OPUS for live-captured text: cache hits are applied immediately, while uncached text is submitted asynchronously. SELBTN options are prepared reversibly before the engine starts because their type-3 records are not reliably surfaced by the renderer. Punctuation-only strings and engine control tokens are filtered; quoted prose remains eligible without blocking.

The runtime log records whether the text-render hook was found and installed, whether UI text was captured, whether requests reached the shared OPUS pipe, whether translations were accepted, and whether SELBTN source/translated text was seen by the normal live route. The log remains in the Windows temporary directory as `IA-SIGLUS-LIVE-<pid>.jsonl`; it records metadata and stable diagnostic codes, not dialogue contents.

## Instalación, primera traducción y diagnóstico

El botón **2. INSTALAR TRADUCTOR** instala y verifica únicamente el adaptador. Al abrir **SIGLUS IA.exe**, primero se recuperan parches interrumpidos y se preparan las opciones tipo 3 con OPUS. F10 muestra por separado las escenas/opciones preparadas desde PCK y los textos capturados/mostrados por la ruta LIVE. La memoria SQLite es específica del juego y persiste entre sesiones.

Al iniciar la sesión, el hook carga el snapshot de memoria ya existente. Las nuevas traducciones se incorporan directamente a la caché activa del adaptador al recibir cada respuesta OPUS y se guardan en SQLite.

El hilo del juego no espera a OPUS ni en el primer diálogo ni en los posteriores. Los aciertos de caché se muestran inmediatamente; las solicitudes nuevas se procesan en segundo plano y el original permanece visible hasta que la traducción esté disponible. Los separadores, puntos suspensivos y controles de formato sin contenido traducible no se envían a OPUS. Las comillas dobles, curvas y japonesas se conservan como marcadores protegidos fuera del modelo; el contenido que encierran sí se traduce y las comillas originales se reinsertan exactamente en su posición.

La captura LIVE de diálogos sigue en `msg::add_msg`. Las demás cadenas de UI que expone el renderizador pasan por el mismo pipe OPUS. Las opciones SELBTN se preparan desde los registros tipo 3 de `Scene*.pck` antes de iniciar el motor, porque la instrumentación anterior registró cero llamadas útiles de UI para esas opciones. GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A`, `TabbedTextOutW/A` y D3DX se conservan como rutas adicionales. El panel F10 distingue UI capturada, mostrada, llamadas reales al renderizador y opciones SELBTN detectadas/traducidas.

Los textos incrustados en imágenes G00/BMP y los subtítulos de vídeo OMV/KFX son recursos visuales separados: el hook de texto no traduce sus píxeles. La extracción con `siglus-ssu` es solo el primer paso; OCR, traducción de regiones, recomposición y activación reversible de esos recursos requieren su propio flujo y validación. No se cuentan como traducidos por la precarga de escenas.
