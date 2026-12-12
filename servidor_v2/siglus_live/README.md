# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala sobre el juego original: no crea una segunda copia, no reemplaza el ejecutable del motor y no reescribe los archivos \`Scene*.pck\`.

## Flujo de instalación

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona \`SiglusEngine.exe\` (o el ejecutable SIGLUS x86 de la instalación completa).
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica el juego, prepara el runtime OPUS, copia el launcher y el hook, comprueba sus huellas SHA-256 y muestra **Se instaló correctamente**. No extrae ni traduce los paquetes \`Scene*.pck\` durante la instalación.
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

## Momento del contador de 25 segundos

El contador **no** aparece al abrir el Servidor ni al abrir el menú principal del juego.

Se activa una sola vez cuando el motor presenta el primer diálogo narrativo después de que el jugador elige Nueva partida, Empezar o la opción equivalente. En ese momento:

- El hook envía el primer diálogo al trabajador OPUS.
- Aparece una ventana pequeña con una cuenta atrás de hasta 25 segundos.
- El jugador puede pulsar **ESC** para continuar sin esperar.
- Si la traducción llega antes, se muestra el diálogo traducido inmediatamente.
- Si vence el tiempo o se pulsa ESC, se muestra el texto original y el trabajador continúa procesando en segundo plano.

Este mecanismo es una espera limitada para el primer diálogo visible; **no es una precarga completa de todos los textos de los PCK**. Los textos nuevos posteriores se traducen bajo demanda: una primera aparición puede permanecer en inglés si la respuesta no llega a tiempo, y las apariciones posteriores pueden aprovechar la memoria persistente.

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
- Las opciones, menús y notificaciones solo quedan cubiertos si el motor los dibuja a través de \`msg::add_msg\`; esa cobertura todavía requiere validación en el juego real.
- No se considera validada hasta que el usuario pruebe el ejecutable con su juego real y comparta el diagnóstico.

## Validación de compilación

La compilación de FLASH RA16 debe incluir los cinco recursos SIGLUS del paquete: trabajador, CLI de escenas, licencia Unicode, launcher LIVE x86 y hook LIVE x86. El workflow debe compilar y probar los dos binarios nativos x86, empaquetarlos y comprobar sus hashes antes de publicar el EXE.


## Corrección de arranque RA01

La versión anterior creaba el proceso con `CREATE_SUSPENDED` e intentaba enumerar inmediatamente `kernel32.dll`. En ese punto el cargador de Windows todavía podía no haber inicializado los módulos del proceso, provocando `SIGLUS_LIVE_KERNEL32_NOT_FOUND`.

El launcher ahora prepara primero las variables y los eventos, reanuda el hilo inicial para que Windows complete la carga de módulos y espera de forma acotada a `kernel32.dll` antes de inyectar el hook. El test nativo `siglus-live-module-wait-test` reproduce el arranque suspendido y comprueba que la espera encuentra el módulo después de reanudar el proceso.


La dirección remota de `LoadLibraryW` se calcula respecto del módulo que realmente contiene la función. Esto cubre tanto una exportación directa de `kernel32.dll` como una función reenviada a `KernelBase.dll`; no se presupone que ambos módulos compartan la misma base.


## First-dialogue preparation and runtime diagnostics

The preparation indicator is anchored to the top-right corner of the actual game client window. It appears on the first uncached dialogue line, remains visible briefly even if OPUS responds quickly, and waits up to 25 seconds for the first translation.

If a game build introduces an AddMsg call site that is not in the role signature table, the hook now treats that unclassified message as dialogue instead of silently dropping it. The runtime log records whether this fallback was used, whether the first-dialogue wait started, whether OPUS returned a translation, and whether the hook could read the engine string. The log remains in the Windows temporary directory as `IA-SIGLUS-LIVE-<pid>.jsonl`; it records metadata and stable diagnostic codes, not dialogue contents.


## Instalación, primera traducción y diagnóstico

El botón **2. INSTALAR TRADUCTOR** solo verifica el juego, prepara el runtime OPUS, copia el launcher, hook y licencia, y comprueba las huellas SHA-256. No ejecuta `siglusWarmLiveCache`, no extrae todos los `Scene*.pck` y no hace una precarga de escenas. Esto evita que el instalador permanezca ocupado traduciendo archivos durante muchos minutos.

El juego conserva su menú principal normal. Cuando aparece el primer diálogo narrativo sin traducción, el hook envía ese texto a OPUS y muestra un contador de hasta 25 segundos. **ESC** permite continuar con el original. Los mensajes nuevos posteriores esperan como máximo 8 segundos mientras la solicitud siga activa. Si el trabajador rechaza el texto o termina sin una traducción válida, el hook deja de esperar inmediatamente y conserva el original.

Las cadenas formadas solo por puntuación, puntos suspensivos, espacios o controles de formato (por ejemplo, `· · ·`, `\\V[12]` o `%04d`) pasan directamente al motor: no se envían a OPUS ni bloquean el avance. El texto real entre comillas se conserva como contenido traducible; si no está en caché, su primera aparición todavía puede esperar a que OPUS termine. Esta beta aún no tiene una precarga completa de `Scene*.pck` al iniciar el juego.

El indicador compacto permanece en la esquina superior derecha. **F10** abre y cierra un panel con estado del hook y OPUS, textos capturados y mostrados, cola pendiente, errores, memoria, nuevas traducciones, aciertos de caché y cantidad de call-sites no clasificados que se han tratado como texto de diálogo. El panel no muestra el contenido privado de los diálogos.

El hook registra también, mediante `FR_PRIVATE`, la fuente `dat/KosugiMaru-Regular-RSP.ttf` que ya viene con el juego. No instala fuentes en Windows ni copia el archivo.

La captura LIVE está implementada en el punto nativo `msg::add_msg`. Los call-sites no clasificados también se envían como texto traducible para no descartarlos. El lector de mapas de escena acepta ahora los tipos 1, 2 y 3, pero las opciones, notificaciones y controles solo quedarán confirmados cuando la partida real demuestre que pasan por `msg::add_msg` y el panel muestre su captura. Los textos G00/BMP y cualquier texto incrustado en imágenes o vídeos requieren tratamiento visual separado; no se consideran traducidos por el hook de diálogos. El upstream del CLI fijado define modos independientes de G00 (`-g --x`) y OMV (`-v --x`), pero la compilación empaquetada actual no incluye todavía todas las dependencias opcionales de imagen ni valida todos los tipos G00. En cualquier caso, esas operaciones solo extraen recursos: no hacen OCR, no traducen los píxeles ni reconstruyen automáticamente los assets. Esa cadena de OCR/traducción/recomposición aún no está integrada en SIGLUS LIVE.
