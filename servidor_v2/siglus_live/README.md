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

Este mecanismo es una espera limitada para el primer diálogo visible; **no es una precarga completa de todos los textos de los PCK**. Los textos nuevos posteriores se traducen bajo demanda sin detener el hilo del juego; la primera aparición conserva el original y un redibujado posterior puede mostrar la traducción desde la memoria persistente.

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

El juego conserva su menú principal normal. Cuando aparece el primer diálogo narrativo sin traducción, el hook envía ese texto a OPUS y muestra un contador de hasta 25 segundos. **ESC** permite continuar con el original. Los mensajes nuevos posteriores se encolan de forma asíncrona y no detienen el hilo del juego. Si todavía no hay traducción en caché, se muestra el original y una redibujada posterior puede usar la traducción.

Las cadenas formadas solo por puntuación, puntos suspensivos, espacios o controles de formato (por ejemplo, `· · ·`, `\\V[12]` o `%04d`) pasan directamente al motor: no se envían a OPUS ni bloquean el avance. El texto real entre comillas se conserva como contenido traducible; los mensajes posteriores se procesan en segundo plano. Solo el primer diálogo narrativo visible utiliza la espera limitada de 25 segundos. Esta beta aún no tiene una precarga completa de `Scene*.pck` al iniciar el juego.

El indicador compacto permanece en la esquina superior derecha. **F10** abre y cierra un panel con estado del hook y OPUS, contadores generales y separados de UI (`UI: capturados / mostrados`), cola pendiente, errores, memoria, nuevas traducciones, aciertos de caché y cantidad de call-sites no clasificados. El panel no muestra el contenido privado de los diálogos.

El hook registra también, mediante `FR_PRIVATE`, la fuente `dat/KosugiMaru-Regular-RSP.ttf` que ya viene con el juego. No instala fuentes en Windows ni copia el archivo.

La captura LIVE está implementada en el punto nativo `msg::add_msg`. Los call-sites no clasificados también se envían como texto traducible para no descartarlos. El lector de mapas de escena acepta ahora los tipos 1, 2 y 3, pero las opciones, notificaciones y controles solo quedarán confirmados cuando la partida real demuestre que pasan por `msg::add_msg` y el panel muestre su captura. Los textos G00/BMP y cualquier texto incrustado en imágenes o vídeos requieren tratamiento visual separado; no se consideran traducidos por el hook de diálogos. El upstream del CLI fijado define modos independientes de G00 (`-g --x`) y OMV (`-v --x`), pero la compilación empaquetada actual no incluye todavía todas las dependencias opcionales de imagen ni valida todos los tipos G00. En cualquier caso, esas operaciones solo extraen recursos: no hacen OCR, no traducen los píxeles ni reconstruyen automáticamente los assets. Esa cadena de OCR/traducción/recomposición aún no está integrada en SIGLUS LIVE.


## Findings from the user's original Rewrite+ SceneEN.pck (read-only analysis)

The uploaded `SceneEN.pck` was inspected without writing to the game files. SHA-256: `e4c10dfa48d225d42fe62b47884d8395fe4d989457f015bc0b4a37fc16843e5e`; size: 22,702,263 bytes. Its pack header reports `scn_data_exe_angou_mod=0`. The archive contains 168 scene names and 190 embedded source entries; all 190 source entries were decoded successfully.

### Choice text is a separate native command

- Scene: `seen01003`; embedded source comment identifies script ID `2002`.
- Its compiled string table contains `Use something she likes` at string index 71 and `Use something she dislikes` at index 72.
- The recovered source uses `SELBTN` for these choices. The engine API profile defines `global.selbtn` as command code 76, with related `selbtn_ready` (126) and `selbtn_cancel` (77).
- These strings do not enter the `msg::add_msg` hook. The current branch now adds a second high-level text-object renderer hook intended to cover `global.selbtn` UI strings. Its signature matches once in the user's exact engine; whether the real `SELBTN` widgets use this renderer still needs a live-game test with the separate F10 UI counters.

### Mappie uses both dynamic labels and image assets

- The compiled map scene `sys40_mp50_01003_m00` contains repeated `Forest` and `Forest Trees` strings.
- Its recovered source uses `@note("Forest","")`. The macro forwards to `@MpNoteSet`, which calls `farcall(sys40_mp30,41,...)`; this is a separate map-note text path, not `msg::add_msg`.
- The Mappie source creates the help object from `mp_help00.g00`, the hint object from `mp_hint00.g00`, and the explanation objects from `mp_setu00.g00` and `mp_setu01.g00`. These are image assets, so text baked into those images requires OCR/recomposition or a separately rendered replacement, not the dialogue hook.
- The supplied `g00/md5.txt` index lists 4,145 graphics and records these hashes: `mp_help00.g00` 4697e751f83a7d3e89cbe0c92ae91d89; `mp_hint00.g00` 2ddb13540d170b1170a47dede76bd09a; `mp_setu00.g00` cf85731c5ed700e969dac66b57e61586; `mp_setu01.g00` dd3759ded855f9d86a4931675ff18bd3. The MD5 index proves the expected resource names and hashes, but the current RAR5 reader stops at a solid-volume block before it can enumerate the complete archive. Their presence or absence in the uploaded G00 volumes is therefore not yet established; the index is not the image data itself. The actual payloads are still needed for visual/OCR inspection.

### OMV/KFX movie subtitles are a separate visual layer

The recovered source's `$en_mov_play_wait` helper creates an OMV movie object for `$video_name` and a second KFX movie object for `$video_name + "_kfx"`. The opening scene `sys50_ef00_ev10.ss` calls `$en_mov_play_wait("op00", "op00", ...)`; the MOV archive listing contains `mov/op00.omv` (432,961,932 bytes) and `mov/op00_kfx.omv` (27,308,065 bytes). The two quote lines in the user's screenshots are absent from the decoded scene/source text and likely belong to the KFX overlay, but their frames have not yet been visually inspected. The OMV/KFX payloads have not been extracted from the solid multi-volume archive in this analysis.

### Required next evidence

The engine executable has already been recovered from the earlier uploaded game archive and statically checked; it does not need to be uploaded again. The remaining visual assets needed are the loose `mp_help00.g00`, `mp_hint00.g00`, `mp_setu00.g00`, and `mp_setu01.g00` files (or the missing G00 volume(s)), plus the loose `mov/op00_kfx.omv` file so the two opening quote lines can be matched to frames and tested for OCR/recomposition. The user-supplied originals remain untouched.


### Asynchronous native text-object renderer (corrected from exact executable disassembly; real-game validation pending)

The user's `SiglusEngine_SteamEN.exe` was recovered from the earlier multipart game archive and inspected statically. The unique high-level UTF-16 text renderer is at RVA `0x1A9280` (VA `0x5A9280`). Its disassembly proves that `ECX/this +0x28` is the glyph stride used in raster calculations; it is **not** a string. The first stack argument is a render-context object, and the renderer loads a pointer from `context+0x44`, then reads the MSVC x86 `std::wstring` fields at offsets `+0x00`, `+0x10`, and `+0x14` before iterating the UTF-16 characters. The unique signature matches once in the exact executable. Hooking lower-level `TextOutW` would be too late because it is called per glyph.

The native adapter now has a fail-closed signature scan for that high-level renderer. The hook reads the string through the verified pointer at `context+0x44`; it never writes to `this+0x28`. When the unique signature is present, the hook:
- Reads the complete MSVC x86 `std::wstring` pointed to by `context+0x44`.
- Skips punctuation/control-only strings and translations already present in the cache.
- Submits uncached UI text with low-priority `ui` priority without blocking the game/render thread.
- Uses a cached Spanish translation on a later render by temporarily swapping the pointed-to string object, then restoring the original value.
- Counts newly queued UI strings and unique UI strings rendered translated in separate F10 counters (`UI: capturados / mostrados`), apart from the aggregate dialogue counters.
- Writes redacted `role:"ui"` diagnostic records containing sequence, length, and render RVA, but never the UI text itself.
- Shows `Hook: Activo + UI` in F10 when the extra renderer hook is installed. If the signature is missing or ambiguous, the adapter keeps the existing `msg::add_msg` hook and reports that the UI renderer hook is unavailable; it does not guess an address.
- Adds a native layout regression that verifies the render-context string pointer is at `+0x44`, not at the renderer object's `this+0x28` glyph-stride field.

This is intended to cover dynamic text from `global.selbtn` choice buttons and Mappie note labels such as `Forest`, which bypass `msg::add_msg`. It does not translate text baked into `mp_help00.g00`, `mp_hint00.g00`, `mp_setu00.g00`, `mp_setu01.g00`, or pixels in OMV/KFX videos. The native signature, text-object layout and UI hook tests must pass before packaging, and actual choice/map redraw behavior still requires validation in the user's game.


The live message hook also no longer waits for OPUS on subsequent uncached dialogue messages. It queues the request and returns the original immediately; the same high-level text-object renderer can display the cached Spanish result on a later draw. The one-time first-dialogue wait remains capped at 25 seconds and can still be skipped with **ESC**. Punctuation-only/control-only messages bypass both queues.
