# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia, no reemplaza el ejecutable del motor y no reescribe los archivos \`Scene*.pck\`.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, instala el runtime OPUS, copia el launcher y el hook y comprueba sus huellas SHA-256. Después lee cada `Scene*.pck` en un espacio temporal y prepara los tipos de texto 1, 2 y 3 en la memoria SQLite del juego. Los archivos originales no se reescriben.
5. En la carpeta original del juego, abre \`SIGLUS IA.exe\`.

El botón **Estado IA Traductora** solo comprueba la instalación y los archivos. No crea copias ni inicia el juego. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Qué hace SIGLUS IA.exe

Al abrir \`SIGLUS IA.exe\` sin argumentos, el launcher:

- Lee el recibo de instalación y verifica el SHA-256 del ejecutable del juego.
- Resuelve el trabajador OPUS y la memoria persistente asociados a ese juego.
- Inicia el motor original desde su propia carpeta.
- Deja que el cargador de Windows complete la inicialización inicial y espera, con un límite de 15 segundos, a que `kernel32.dll` aparezca en el proceso.
- Inyecta el hook x86 y confirma que el trabajador OPUS esté conectado antes de considerar lista la sesión.
- Si el módulo no aparece o falla la conexión, registra el código Win32 y detiene la sesión en lugar de continuar sin traducción.
- Deja que el juego muestre su menú principal normalmente.

No se debe iniciar el launcher con rutas o parámetros manuales para el uso normal. El modo con argumentos se conserva únicamente para diagnóstico.

## Preparación anticipada y primera presentación

Después de instalar el adaptador, el Servidor ejecuta `siglusWarmLiveCache` antes de que el usuario abra `SIGLUS IA.exe`. Primero extrae cada `Scene*.pck` a un espacio temporal, sin necesitar un perfil de compilación. Luego identifica el perfil mediante una exportación ligera de un DAT pequeño y genera las tablas de cadenas de todas las escenas. Los resultados se guardan en la memoria SQLite asociada a ese juego. Esta operación no escribe, recompila ni sustituye el EXE ni los PCK originales.

Antes de escanear escenas, precarga como tipo 3 las dos opciones de selección, todos los controles del mapa y las etiquetas visibles en las capturas: `Controls`, `Move map`, `Location`, `Events`, `SCALE`, `FLICK`, `ARROW`, `KEY`, `AUTOSKIP`, `HELP`, `Enable/disable scroll inertia` y sus descripciones, además de las opciones del menú principal y las frases del fondo aurora. Al procesar los CSV de todas las escenas, el traductor prioriza globalmente todos los registros de tipo 3 antes de nombres y diálogos, para que las opciones estén listas antes de iniciar la partida.

La preparación prueba los perfiles mediante `-m` (exportación de texto DAT) empezando por el perfil 0 y continuando por los demás perfiles compatibles si hace falta. Ya no ejecuta `siglus-ssu test`, que reconstruía y comparaba el PCK completo y podía tardar varios minutos sin aportar nada a la extracción de cadenas. Cada escena tiene un límite de 60 segundos para esa comprobación; el instalador emite progreso cada 15 segundos. Si no puede confirmar el perfil, la instalación queda identificada como parcial y conserva las opciones y frases ya guardadas para el hook LIVE. El presupuesto total de preparación es de hasta 30 minutos, con progreso durante la exportación y traducción. No se declara la preparación completa cuando no lo está.

Al iniciar el juego, el trabajador construye un snapshot de hasta 50.000 traducciones (máximo 64 MiB). Esto permite que los diálogos, las opciones `SELBTN` y las etiquetas dinámicas de Mappie que estén en las tablas de escena se sustituyan en su primera presentación, sin esperar a que el jugador vuelva a visitar la escena.

El hilo del juego nunca espera una respuesta de OPUS: tanto el primer diálogo como los mensajes posteriores sin caché se envían en segundo plano. La cola admite 2.048 solicitudes pendientes y prioriza las opciones/etiquetas de UI sobre diálogos, nombres y backlog. Si la traducción ya está en caché, se aplica inmediatamente; si no, el motor muestra el original y lo sustituye en un dibujo posterior cuando la traducción queda disponible. Los textos formados únicamente por puntos, separadores, espacios o controles de formato se filtran antes de enviar solicitudes. Las comillas se extraen como marcadores protegidos, el texto que contienen se envía a OPUS y los signos originales se reinsertan sin cambios.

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

El botón **2. INSTALAR TRADUCTOR** instala y verifica el adaptador y luego prepara las tablas de cadenas de todos los `Scene*.pck` en una carpeta temporal. La precarga incluye los tipos 1, 2 y 3: diálogos, nombres, opciones y etiquetas de interfaz. La memoria SQLite es específica del juego y persiste entre sesiones. El instalador nunca modifica, recompila ni sustituye el EXE o los PCK originales.

El snapshot que recibe el hook admite hasta 50.000 pares de traducción y 64 MiB. Así se evita que la caché nativa descarte una parte importante de las traducciones ya guardadas. El presupuesto total de preparación es de hasta 30 minutos; cada perfil de texto se prueba mediante exportación DAT ligera durante un máximo de 60 segundos. Si una escena no se puede extraer o validar, el estado queda como parcial y la memoria anterior se conserva para reintentar.

El hilo del juego no espera a OPUS ni en el primer diálogo ni en los posteriores. Los aciertos de caché se muestran inmediatamente; las solicitudes nuevas se procesan en segundo plano y el original permanece visible hasta que la traducción esté disponible. Los separadores, puntos suspensivos y controles de formato sin contenido traducible no se envían a OPUS. Las comillas dobles, curvas y japonesas se conservan como marcadores protegidos fuera del modelo; el contenido que encierran sí se traduce y las comillas originales se reinsertan exactamente en su posición.

La captura LIVE de diálogos sigue en `msg::add_msg`. El hook adicional del renderizador de texto cubre opciones `SELBTN` y etiquetas dinámicas de Mappie cuando pasan por la firma de renderizado verificada. Como respaldo, el adaptador intercepta GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A` y `TabbedTextOutW/A`; convierte las rutas ANSI a Unicode y recalcula avances horizontales cuando corresponde. El panel F10 distingue UI capturada, mostrada y llamadas reales a los renderizadores.

Los textos incrustados en imágenes G00/BMP y los subtítulos de vídeo OMV/KFX son recursos visuales separados: el hook de texto no traduce sus píxeles. La extracción con `siglus-ssu` es solo el primer paso; OCR, traducción de regiones, recomposición y activación reversible de esos recursos requieren su propio flujo y validación. No se cuentan como traducidos por la precarga de escenas.
