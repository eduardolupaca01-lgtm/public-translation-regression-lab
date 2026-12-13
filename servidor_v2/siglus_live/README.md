# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia, no reemplaza el ejecutable del motor y no reescribe los archivos \`Scene*.pck\`.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, instala el runtime OPUS, copia el launcher y el hook y comprueba sus huellas SHA-256. La instalación no extrae ni traduce escenas; esa preparación empieza al abrir `SIGLUS IA.exe` y se ejecuta en segundo plano mientras el juego está en el menú.
5. En la carpeta original del juego, abre \`SIGLUS IA.exe\`.

El botón **Estado IA Traductora** solo comprueba la instalación y los archivos. No crea copias ni inicia el juego. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Qué hace SIGLUS IA.exe

Al abrir \`SIGLUS IA.exe\` sin argumentos, el launcher:

- Lee el recibo de instalación y verifica el SHA-256 del ejecutable del juego.
- Resuelve el trabajador OPUS y la memoria persistente asociados a ese juego.
- Inicia el motor original desde su propia carpeta.
- Deja que el cargador de Windows complete la inicialización inicial y espera, con un límite de 15 segundos, a que `kernel32.dll` aparezca en el proceso.
- Inyecta el hook x86 y confirma que el trabajador OPUS esté conectado antes de considerar lista la sesión.
- Precarga las opciones y controles conocidos antes de que el menú los dibuje.
- Inicia un preparador en segundo plano que extrae cada `Scene*.pck`, detecta el perfil de exportación DAT y traduce los mapas sin bloquear el hilo del juego.
- Si el módulo no aparece o falla la conexión, registra el código Win32 y detiene la sesión en lugar de continuar sin traducción.
- Deja que el juego muestre su menú principal mientras continúa el escaneo.

No se debe iniciar el launcher con rutas o parámetros manuales para el uso normal. El modo con argumentos se conserva únicamente para diagnóstico.

## Escaneo de escenas durante la sesión

La instalación solo coloca y verifica los archivos del adaptador. Al iniciar `SIGLUS IA.exe`, el trabajador crea la memoria de traducción y precarga primero todas las cadenas UI conocidas, incluidas las dos opciones de selección, los controles del mapa, las etiquetas y los textos de menú.

Después comienza el escaneo de todos los `Scene*.pck` en un hilo de preparación independiente. Extrae cada paquete a un espacio temporal, detecta el perfil mediante una exportación ligera de DAT y guarda los mapas exportados en la caché externa asociada a ese juego. No recompila, modifica ni sustituye los PCK ni el ejecutable original.

La preparación prioriza globalmente los registros de tipo 3 (opciones y etiquetas), después los nombres y finalmente los diálogos. Las traducciones se guardan en SQLite y se publican progresivamente en un snapshot de hasta 200.000 pares y 128 MiB. El hook nativo comprueba los cambios del snapshot y los incorpora sin reiniciar el juego. Así las opciones conocidas están disponibles desde el primer menú y las traducciones de las demás escenas van apareciendo mientras se prepara el resto del juego.

El proceso es reanudable: cada escena exportada y cada traducción guardada permanecen en la caché. Si se cierra el juego o una escena no puede exportarse, el siguiente inicio continúa desde los mapas y traducciones conservados. No hay un límite global de 30 minutos que cancele todo el trabajo. La detección de perfil dispone de un máximo conjunto de 60 segundos por escena; las operaciones individuales de extracción y exportación tienen límites de seguridad propios.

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
- El hook adicional del renderizador de texto cubre opciones `SELBTN` y etiquetas dinámicas de Mappie cuando pasan por la firma verificada. Como respaldo, el adaptador intercepta las rutas GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A` y `TabbedTextOutW/A`. Los textos ANSI se convierten a Unicode para poder mostrar acentos españoles. Los avances horizontales por carácter de `ExtTextOut` se recalculan para la longitud española; los índices de glifo y dibujos `ETO_PDY` conservan la llamada original. F10 muestra además cuántas llamadas reales a los renderizadores de UI se detectaron, para distinguir un hook instalado de una ruta gráfica que realmente se está ejecutando.
- No se considera validada hasta que el usuario pruebe el ejecutable con su juego real y comparta el diagnóstico.

## Validación de compilación

La compilación de FLASH RA16 debe incluir los cinco recursos SIGLUS del paquete: trabajador, CLI de escenas, licencia Unicode, launcher LIVE x86 y hook LIVE x86. El workflow debe compilar y probar los dos binarios nativos x86, empaquetarlos y comprobar sus hashes antes de publicar el EXE.


## Corrección de arranque RA01

La versión anterior creaba el proceso con `CREATE_SUSPENDED` e intentaba enumerar inmediatamente `kernel32.dll`. En ese punto el cargador de Windows todavía podía no haber inicializado los módulos del proceso, provocando `SIGLUS_LIVE_KERNEL32_NOT_FOUND`.

El launcher ahora prepara primero las variables y los eventos, reanuda el hilo inicial para que Windows complete la carga de módulos y espera de forma acotada a `kernel32.dll` antes de inyectar el hook. El test nativo `siglus-live-module-wait-test` reproduce el arranque suspendido y comprueba que la espera encuentra el módulo después de reanudar el proceso.


La dirección remota de `LoadLibraryW` se calcula respecto del módulo que realmente contiene la función. Esto cubre tanto una exportación directa de `kernel32.dll` como una función reenviada a `KernelBase.dll`; no se presupone que ambos módulos compartan la misma base.


## Runtime diagnostics

The compact status indicator remains anchored to the top-right corner of the game client. F10 opens the diagnostics panel. The native game thread never waits for OPUS: cache hits are applied immediately, while uncached text is submitted asynchronously and the original remains visible until a later draw can use the translation. Punctuation-only strings and engine control tokens are filtered; quoted prose remains eligible without blocking.

The runtime log records whether the prewarmed cache was used, whether an asynchronous request was submitted, whether OPUS returned a translation, and whether the hook could read the engine string. The log remains in the Windows temporary directory as `IA-SIGLUS-LIVE-<pid>.jsonl`; it records metadata and stable diagnostic codes, not dialogue contents.

## Instalación, primera traducción y diagnóstico

El botón **2. INSTALAR TRADUCTOR** instala y verifica únicamente el adaptador. Al abrir **SIGLUS IA.exe**, las opciones conocidas se precargan y el escaneo de los `Scene*.pck` comienza en segundo plano. La memoria SQLite y los checkpoints son específicos del juego y persisten entre sesiones. Ni el instalador ni el preparador modifican, recompilan o sustituyen el EXE o los PCK originales.

El snapshot que recibe el hook admite hasta 200.000 pares de traducción y 128 MiB. Se actualiza atómicamente mientras el trabajador prepara escenas, y el adaptador nativo incorpora los cambios durante la sesión. Los mapas exportados y las traducciones se conservan en una caché externa y reanudable.

El hilo del juego no espera a OPUS ni en el primer diálogo ni en los posteriores. Los aciertos de caché se muestran inmediatamente; las solicitudes nuevas se procesan en segundo plano y el original permanece visible hasta que la traducción esté disponible. Los separadores, puntos suspensivos y controles de formato sin contenido traducible no se envían a OPUS. Las comillas dobles, curvas y japonesas se conservan como marcadores protegidos fuera del modelo; el contenido que encierran sí se traduce y las comillas originales se reinsertan exactamente en su posición.

La captura LIVE de diálogos sigue en `msg::add_msg`. El hook adicional del renderizador de texto cubre opciones `SELBTN` y etiquetas dinámicas de Mappie cuando pasan por la firma de renderizado verificada. Como respaldo, el adaptador intercepta GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A` y `TabbedTextOutW/A`; convierte las rutas ANSI a Unicode y recalcula avances horizontales cuando corresponde. El panel F10 distingue UI capturada, mostrada y llamadas reales a los renderizadores.

Los textos incrustados en imágenes G00/BMP y los subtítulos de vídeo OMV/KFX son recursos visuales separados: el hook de texto no traduce sus píxeles. La extracción con `siglus-ssu` es solo el primer paso; OCR, traducción de regiones, recomposición y activación reversible de esos recursos requieren su propio flujo y validación. No se cuentan como traducidos por la precarga de escenas.
