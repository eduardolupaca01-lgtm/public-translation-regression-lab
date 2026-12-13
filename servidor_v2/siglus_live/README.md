# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia, no reemplaza el ejecutable del motor y no modifica los paquetes `Scene*.pck`. Diálogos, nombres, backlog, controles y opciones SELBTN se traducen cuando el motor los dibuja, mediante el mismo trabajador OPUS y la misma memoria persistente.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, instala el runtime OPUS, copia el launcher y el hook y comprueba sus huellas SHA-256. La instalación no modifica los paquetes del juego.
5. En la carpeta original, abre `SIGLUS IA.exe`. El launcher inicia el motor original, conecta el hook y el trabajador OPUS, y deja que cada texto se traduzca cuando aparece en pantalla.

El botón **Estado IA Traductora** solo comprueba la instalación y los archivos. No crea copias ni inicia el juego. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Qué hace SIGLUS IA.exe

Al abrir \`SIGLUS IA.exe\` sin argumentos, el launcher:

- Lee el recibo de instalación y verifica el SHA-256 del ejecutable del juego.
- Recupera cualquier copia de seguridad antigua pendiente de una versión anterior; no crea nuevos parches PCK.
- Inicia el motor original y carga el hook x86.
- Conecta el trabajador OPUS y carga la memoria SQLite ya existente.
- Intercepta los diálogos en `msg::add_msg` y el texto de interfaz en el renderizador de texto del motor, con GDI/User32 y D3DX como rutas adicionales cuando se utilizan.
- Envía todos los textos elegibles por la misma cola FIFO, sin priorizar SELBTN, diálogos, nombres o controles.
- Si una traducción ya está en memoria, la muestra inmediatamente. Si no existe, envía el texto a OPUS de forma asíncrona y utiliza la traducción en el siguiente dibujo.
- No extrae, recompila, reemplaza ni modifica `Scene*.pck` durante el uso normal.

No se debe iniciar el launcher con rutas o parámetros manuales para el uso normal. El modo con argumentos se conserva únicamente para diagnóstico.

## Traducción bajo demanda durante la sesión

No existe una fase de pretraducción de escenas ni una lista especial de opciones. La ruta es la misma para cada texto:

1. El hook captura el texto que el motor está dibujando.
2. Comprueba la memoria SQLite y la caché activa.
3. Si existe una traducción válida, la sustituye en ese mismo dibujo.
4. Si no existe, envía una solicitud al trabajador OPUS mediante el mismo pipe que utiliza el diálogo.
5. La respuesta pasa por la misma validación de calidad y se guarda en la memoria.
6. En el siguiente dibujo, el hook muestra la traducción conservando los espacios exteriores y los controles de formato.

Los roles de diálogo, nombre, backlog e interfaz se conservan para diagnóstico, pero comparten una única cola FIFO y el mismo flujo OPUS. No hay prioridad especial para SELBTN ni para otro tipo de texto. El hilo del juego nunca espera a que termine la traducción: mientras OPUS trabaja, se mantiene visible el texto original. Las entradas de UI que la beta anterior guardó mediante traducciones fijas se excluyen del snapshot antiguo y se vuelven a solicitar a OPUS; las demás traducciones persistentes se conservan.

El flujo LIVE no extrae, recompila ni parchea `Scene*.pck`. Los respaldos antiguos que haya dejado una beta anterior se restauran al iniciar, pero esta versión no crea nuevos respaldos ni reemplaza paquetes del juego.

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
- Las opciones SELBTN usan el mismo hook de renderizado y el mismo pipe OPUS que los demás textos. F10 muestra cuántas opciones conocidas fueron detectadas por la ruta normal y cuántas traducciones llegaron a mostrarse.
- No se considera validada hasta que el usuario pruebe el ejecutable con su juego real y comparta el diagnóstico.

## Validación de compilación

La compilación de FLASH RA16 debe incluir los cinco recursos SIGLUS del paquete: trabajador, CLI de escenas, licencia Unicode, launcher LIVE x86 y hook LIVE x86. El workflow debe compilar y probar los dos binarios nativos x86, empaquetarlos y comprobar sus hashes antes de publicar el EXE.


## Corrección de arranque RA01

La versión anterior creaba el proceso con `CREATE_SUSPENDED` e intentaba enumerar inmediatamente `kernel32.dll`. En ese punto el cargador de Windows todavía podía no haber inicializado los módulos del proceso, provocando `SIGLUS_LIVE_KERNEL32_NOT_FOUND`.

El launcher ahora prepara primero las variables y los eventos, reanuda el hilo inicial para que Windows complete la carga de módulos y espera de forma acotada a `kernel32.dll` antes de inyectar el hook. El test nativo `siglus-live-module-wait-test` reproduce el arranque suspendido y comprueba que la espera encuentra el módulo después de reanudar el proceso.


La dirección remota de `LoadLibraryW` se calcula respecto del módulo que realmente contiene la función. Esto cubre tanto una exportación directa de `kernel32.dll` como una función reenviada a `KernelBase.dll`; no se presupone que ambos módulos compartan la misma base.


## Runtime diagnostics

The compact status indicator remains anchored to the top-right corner of the game client. F10 opens the diagnostics panel. The native game thread never waits for OPUS: cache hits are applied immediately, while uncached text is submitted asynchronously and the original remains visible until a later draw can use the translation. Punctuation-only strings and engine control tokens are filtered; quoted prose remains eligible without blocking.

The runtime log records whether the text-render hook was found and installed, whether UI text was captured, whether requests reached the shared OPUS pipe, whether translations were accepted, and whether SELBTN source/translated text was seen by the normal live route. The log remains in the Windows temporary directory as `IA-SIGLUS-LIVE-<pid>.jsonl`; it records metadata and stable diagnostic codes, not dialogue contents.

## Instalación, primera traducción y diagnóstico

El botón **2. INSTALAR TRADUCTOR** instala y verifica únicamente el adaptador. Al abrir **SIGLUS IA.exe**, el motor se inicia sin pretraducción ni modificación de PCK. F10 debe mostrar el hook de texto activo, las llamadas de UI, las opciones SELBTN detectadas y las traducciones mostradas por la ruta LIVE. La memoria SQLite es específica del juego y persiste entre sesiones.

Al iniciar la sesión, el hook carga el snapshot de memoria ya existente. Las nuevas traducciones se incorporan directamente a la caché activa del adaptador al recibir cada respuesta OPUS y se guardan en SQLite.

El hilo del juego no espera a OPUS ni en el primer diálogo ni en los posteriores. Los aciertos de caché se muestran inmediatamente; las solicitudes nuevas se procesan en segundo plano y el original permanece visible hasta que la traducción esté disponible. Los separadores, puntos suspensivos y controles de formato sin contenido traducible no se envían a OPUS. Las comillas dobles, curvas y japonesas se conservan como marcadores protegidos fuera del modelo; el contenido que encierran sí se traduce y las comillas originales se reinsertan exactamente en su posición.

La captura LIVE de diálogos sigue en `msg::add_msg`. Las opciones SELBTN y las demás cadenas de interfaz se capturan en el renderizador de texto del motor y pasan por el mismo pipe OPUS, sin traducción fija ni pretraducción. GDI/User32 `TextOutW/A`, `ExtTextOutW/A`, `DrawTextW/A`, `DrawTextExW/A` y `TabbedTextOutW/A` y los hooks D3DX quedan como rutas adicionales cuando el juego los utiliza. El panel F10 distingue UI capturada, mostrada, llamadas reales al renderizador y opciones SELBTN detectadas/traducidas.

Los textos incrustados en imágenes G00/BMP y los subtítulos de vídeo OMV/KFX son recursos visuales separados: el hook de texto no traduce sus píxeles. La extracción con `siglus-ssu` es solo el primer paso; OCR, traducción de regiones, recomposición y activación reversible de esos recursos requieren su propio flujo y validación. No se cuentan como traducidos por la precarga de escenas.
