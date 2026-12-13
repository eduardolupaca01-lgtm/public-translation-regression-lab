# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia ni reemplaza el ejecutable del motor. Para traducir las opciones antes del primer menú, el launcher aplica un parche temporal y reversible a los \`Scene*.pck\`, con copia de seguridad y restauración al cerrar el juego.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, instala el runtime OPUS, copia el launcher y el hook y comprueba sus huellas SHA-256. La instalación no modifica los paquetes del juego.
5. En la carpeta original, abre \`SIGLUS IA.exe\`. Antes de crear el proceso del motor, el launcher extrae y valida las escenas, traduce las entradas de selección tipo 3 con OPUS y aplica los cambios de forma temporal y reversible.

El botón **Estado IA Traductora** solo comprueba la instalación y los archivos. No crea copias ni inicia el juego. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Qué hace SIGLUS IA.exe

Al abrir \`SIGLUS IA.exe\` sin argumentos, el launcher:

- Lee el recibo de instalación y verifica el SHA-256 del ejecutable del juego.
- Recupera primero cualquier copia de seguridad pendiente de una sesión interrumpida.
- Extrae cada `Scene*.pck` en un espacio temporal y valida el perfil de texto antes de aceptar un mapa.
- Busca las dos cadenas SELBTN directamente en las tablas UTF-16 de los DAT compilados, probando los perfiles de XOR admitidos. No depende de extraer los scripts `.ss` incrustados. Selecciona únicamente un perfil que exporte ambas cadenas como registros tipo 3; si no puede encontrarlas, usa el test round-trip de `siglus-ssu` cuando el paquete conserve fuentes. Nunca acepta un perfil solo porque haya producido un CSV con filas.
- Exporta los mapas DAT, traduce todas las entradas de tipo 3 con OPUS y comprueba que las dos opciones de origen estén presentes.
- Reconstruye los bloques de escena afectados, crea copias de seguridad atómicas y aplica temporalmente los cambios a los `Scene*.pck`.
- Verifica que las dos opciones en español estén dentro del paquete modificado. Si falta una, restaura los originales y no inicia el juego.
- Solo después de validar la preparación, inicia el motor original e inyecta el hook x86. El hook confirma que el trabajador OPUS esté conectado.
- Al cerrar el juego, restaura los PCK originales. Si el proceso se interrumpe, el siguiente inicio recupera las copias pendientes.

No se debe iniciar el launcher con rutas o parámetros manuales para el uso normal. El modo con argumentos se conserva únicamente para diagnóstico.

## Escaneo de escenas durante la sesión

La instalación solo coloca y verifica los archivos del adaptador. La preparación de opciones ocurre antes de iniciar el motor, no después de entrar al menú.

Para cada `Scene*.pck`, el trabajador extrae todos los DAT y sus mapas de texto a una caché externa por juego. Si `siglus-ssu -x` devuelve un código de advertencia por un checksum de fuente original, el prelaunch solo continúa cuando valida individualmente todos los DAT esperados en el índice del PCK. La detección de perfil busca las cadenas SELBTN en las tablas UTF-16 de los DAT compilados y comprueba que el mapa las exporte como tipo 3. No depende de que los scripts fuente `.ss` incrustados puedan extraerse. Los mapas viejos generados con el criterio anterior se invalidan mediante una nueva versión de esquema de caché.

La traducción previa se limita a todos los registros tipo 3, que incluyen las opciones SELBTN y otras etiquetas. Cada registro elegible se envía por lotes a OPUS, se escribe en el mapa y se reinserta en el DAT. El PCK se reconstruye conservando las demás escenas y metadatos. Antes de iniciar el juego, el servidor verifica las dos cadenas de control y exige que todos los registros tipo 3 elegibles hayan recibido traducción. Si OPUS rechaza una entrada o queda cualquier texto candidato sin traducir, restaura los PCK originales y no inicia el motor.

Los PCK originales se respaldan antes de reemplazarlos. Se restauran al cerrar el juego, cuando el launcher detecta una sesión interrumpida y también al comienzo de la siguiente ejecución. El hilo de renderizado no espera a OPUS durante la partida: los diálogos LIVE que no estén en caché siguen su ruta asíncrona habitual. El prelaunch tiene un límite de seguridad de 30 minutos; si no termina, restaura los PCK y cancela el inicio.

El hilo de renderizado no espera a OPUS. Si el texto está en la caché, se sustituye inmediatamente; si no, se envía una solicitud asíncrona y se utiliza la traducción en el siguiente dibujo. El hook acepta también opciones con espacios exteriores y conserva ese formato al sustituir el texto.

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
- La ruta principal de opciones SELBTN es la extracción de texto de los DAT compilados (registros de tipo 3) y su parche temporal en `Scene*.pck`; no depende de que D3DX/GDI capture el botón durante el dibujo. Los hooks de renderizado y GDI/User32 siguen como respaldo para etiquetas dinámicas y otros textos que realmente pasan por esas funciones. F10 distingue las llamadas de renderizado de los contadores de escenas y cadenas aplicadas desde los PCK.
- No se considera validada hasta que el usuario pruebe el ejecutable con su juego real y comparta el diagnóstico.

## Validación de compilación

La compilación de FLASH RA16 debe incluir los cinco recursos SIGLUS del paquete: trabajador, CLI de escenas, licencia Unicode, launcher LIVE x86 y hook LIVE x86. El workflow debe compilar y probar los dos binarios nativos x86, empaquetarlos y comprobar sus hashes antes de publicar el EXE.


## Corrección de arranque RA01

La versión anterior creaba el proceso con `CREATE_SUSPENDED` e intentaba enumerar inmediatamente `kernel32.dll`. En ese punto el cargador de Windows todavía podía no haber inicializado los módulos del proceso, provocando `SIGLUS_LIVE_KERNEL32_NOT_FOUND`.

El launcher ahora prepara primero las variables y los eventos, reanuda el hilo inicial para que Windows complete la carga de módulos y espera de forma acotada a `kernel32.dll` antes de inyectar el hook. El test nativo `siglus-live-module-wait-test` reproduce el arranque suspendido y comprueba que la espera encuentra el módulo después de reanudar el proceso.


La dirección remota de `LoadLibraryW` se calcula respecto del módulo que realmente contiene la función. Esto cubre tanto una exportación directa de `kernel32.dll` como una función reenviada a `KernelBase.dll`; no se presupone que ambos módulos compartan la misma base.


## Runtime diagnostics

The compact status indicator remains anchored to the top-right corner of the game client. F10 opens the diagnostics panel. The native game thread never waits for OPUS: cache hits are applied immediately, while uncached text is submitted asynchronously and the original remains visible until a later draw can use the translation. Punctuation-only strings and engine control tokens are filtered; quoted prose remains eligible without blocking.

The runtime log records whether the prelaunch profile was validated, how many PCK scenes and type-3 strings were patched, whether an asynchronous request was submitted, whether OPUS returned a translation, and whether the hook could read the engine string. The log remains in the Windows temporary directory as `IA-SIGLUS-LIVE-<pid>.jsonl`; it records metadata and stable diagnostic codes, not dialogue contents.

## Instalación, primera traducción y diagnóstico

El botón **2. INSTALAR TRADUCTOR** instala y verifica únicamente el adaptador. Al abrir **SIGLUS IA.exe**, el prelaunch valida el perfil de extracción, traduce los registros de tipo 3 con OPUS y aplica temporalmente las cadenas a los `Scene*.pck` con copias de seguridad. F10 debe mostrar los contadores de escenas y cadenas PCK; los contadores D3DX/SELBTN del hook pueden seguir en cero si el motor no dibuja esas opciones por las rutas interceptadas. Al cerrar el juego, los PCK originales se restauran. La memoria SQLite y los checkpoints son específicos del juego y persisten entre sesiones.

El snapshot que recibe el hook admite hasta 200.000 pares de traducción y 128 MiB. Se actualiza atómicamente mientras el trabajador prepara escenas, y el adaptador nativo incorpora los cambios durante la sesión. Los mapas exportados y las traducciones se conservan en una caché externa y reanudable.

El hilo del juego no espera a OPUS ni en el primer diálogo ni en los posteriores. Los aciertos de caché se muestran inmediatamente; las solicitudes nuevas se procesan en segundo plano y el original permanece visible hasta que la traducción esté disponible. Los separadores, puntos suspensivos y controles de formato sin contenido traducible no se envían a OPUS. Las comillas dobles, curvas y japonesas se conservan como marcadores protegidos fuera del modelo; el contenido que encierran sí se traduce y las comillas originales se reinsertan exactamente en su posición.

La captura LIVE de diálogos sigue en `msg::add_msg`. Las opciones `SELBTN` se preparan desde los DAT de `Scene*.pck`; el hook adicional del renderizador de texto queda como respaldo para etiquetas dinámicas de Mappie cuando pasan por la firma verificada. El adaptador también intercepta GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A` y `TabbedTextOutW/A`; convierte las rutas ANSI a Unicode y recalcula avances horizontales cuando corresponde. El panel F10 distingue UI capturada, mostrada, llamadas reales a los renderizadores y contadores de escenas/cadenas parcheadas desde PCK.

Los textos incrustados en imágenes G00/BMP y los subtítulos de vídeo OMV/KFX son recursos visuales separados: el hook de texto no traduce sus píxeles. La extracción con `siglus-ssu` es solo el primer paso; OCR, traducción de regiones, recomposición y activación reversible de esos recursos requieren su propio flujo y validación. No se cuentan como traducidos por la precarga de escenas.
