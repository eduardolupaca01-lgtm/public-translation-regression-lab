# SIGLUS SELBTN — traducción LIVE de opciones

## Objetivo

Traducir las opciones de elección dentro de la ventana original del juego. La etiqueta visible se traduce sin cambiar el índice de la opción, su posición, el estado del botón ni la acción/evento que ejecuta.

Las etiquetas confirmadas por la captura son:

- `Use something she likes`
- `Use something she dislikes`

## Dos entradas hacia la misma memoria

### 1. Preparación de fondo, solo lectura

Después de iniciar el juego y cargar OPUS, el trabajador puede recorrer en segundo plano los `Scene*.pck` originales mediante la utilidad de extracción:

- Las opciones generales se reconocen como registros tipo 3.
- Las dos etiquetas SELBTN confirmadas también se reconocen cuando el exportador las clasifica como tipo 1/2.
- Los mapas extraídos y sus puntos de control se guardan en `cache_root/prewarm-maps`.
- Cada texto se traduce mediante `translate_siglus_batch`, la misma instancia OPUS y la misma memoria SQLite persistente que utiliza el flujo LIVE.
- La preparación llama a `prewarm_siglus_scenes(..., only_kinds={3}, patch_scene_pcks=False)`.

La ruta de juego no ejecuta `--siglus-live-prelaunch`, no espera a que termine el inventario de escenas y no reconstruye ni parchea `Scene*.pck`. La única operación de escritura sobre un paquete puede ser la restauración de una copia original verificada que haya dejado una versión beta anterior.

### 2. Captura del texto que realmente se dibuja

La preparación de fondo no es requisito para que una opción se traduzca. Si una opción aparece antes de estar en caché, el hook LIVE la captura y la envía por la cola compartida:

- `CaptureTextRender` lee la cadena MSVC `std::wstring` que recibe el renderizador SIGLUS.
- Los hooks GDI capturan las rutas de dibujo de texto que usan las versiones compatibles del motor.
- El ejecutable Rewrite aportado importa `GetCharacterPlacementW/A`; F10 cuenta esas llamadas. No se sustituye en esa API porque el motor vuelve a leer la cadena fuente después del cálculo de orden de glifos.
- El renderer interno que recibe la cadena completa antes de la composición de glifos se localiza mediante una firma PE x86 única. SIGLUS LIVE sustituye el puntero y la longitud únicamente durante esa llamada, con la misma cola OPUS, sin cambiar la cadena almacenada por el juego.
- Los hooks D3DX interceptan `ID3DXFont::DrawTextA/W` (slots 14/15). Los hooks de `PreloadTextA/W` también capturan y envían texto a LIVE para adelantar la solicitud; la sustitución se hace en la llamada de dibujo.
- La captura usa `TextRole::ui` y `g_live.Submit`, la misma cola FIFO que los diálogos, nombres y textos de historial.
- Si la traducción ya está en la caché LIVE, se sustituye la cadena dibujada. Si aún no está, se envía una solicitud y se conserva el texto original hasta que OPUS responda; el siguiente dibujo vuelve a consultar la caché y muestra la traducción.

La sustitución afecta solo al texto que se dibuja. En la ruta de `CaptureTextRender` se restaura la cadena original del objeto después de llamar al renderizador. En GDI/D3DX se pasa la cadena traducida a la llamada de dibujo. No se escribe en la lista interna de elecciones.

## Prioridad y arranque

- El lanzador confirma el hook nativo y permite que el motor original continúe sin esperar a que OPUS termine de cargar.
- El trabajador abre una sola instancia OPUS y una sola memoria SQLite para la preparación de fondo y las solicitudes LIVE.
- Las solicitudes visibles señalan `live_waiting` y tienen prioridad sobre el siguiente lote de fondo.
- La escritura del snapshot de caché también cede ante solicitudes LIVE.
- Si la preparación de escenas falla, la captura LIVE continúa disponible; el error de preparación no bloquea el juego.
- Si el trabajador no arranca o sigue calentando, el juego original puede continuar. El panel F10 muestra el estado real del hook/trabajador.

No se necesita salir de la escena ni repetirla para que una opción capturada por el renderizador reciba su traducción. Si no estaba precargada, se muestra en español en el siguiente dibujo del botón una vez que OPUS responde.

## Calidad, memoria y formato

La ruta utiliza `translate_siglus_batch`, la validación `native_quality_reason`, la memoria SQLite `TranslationMemory(..., "SiglusBeta")` y el protocolo local de SIGLUS LIVE. Los marcadores, saltos de línea y secuencias de control se preservan por la lógica común del traductor. Las antiguas entradas fijas de la versión beta se excluyen del snapshot heredado para que estas etiquetas vuelvan a pasar por OPUS y queden guardadas con el esquema actual.

## Diagnóstico F10

El panel informa los contadores SELBTN, llamadas GCP y llamadas al renderer interno. Cuando se instala la firma del renderer, F10 muestra `Activo + UI/RENDER/GCP/USP10`; no depende de un contador de paquetes PCK parcheados.

## Validación automatizada

- `test_siglus_live_runtime.py`: misma callback OPUS para diálogo y SELBTN, preparación de fondo sin parche PCK y prioridad LIVE entre lotes.
- `test_siglus_live_preparation.py`: extracción de escenas, orden de mapas, detección de anclas SELBTN y conservación de los bytes originales cuando `patch_scene_pcks=False`.
- `test_siglus_live_ui.py`: captura TextRender/GetCharacterPlacement/GDI/Uniscribe/D3DX, sustitución en el renderer interno, diagnóstico GCP y conservación del índice/acción.
- `test_siglus_live_launcher.py`: sin prelaunch, sin espera de OPUS y sin bloqueo del motor por fallo del trabajador.
- `panel_test.cpp`: contadores SELBTN LIVE visibles en el panel F10.


## Punto de sustitución específico de Rewrite Steam

En el ejecutable aportado, `GetCharacterPlacementW/A` calcula el orden de glifos, pero el motor reconstruye después el búfer de dibujo desde el puntero de texto fuente. Por eso GCP se mantiene como diagnóstico y no se reemplaza texto en esa API.

El hook de sustitución está en la entrada del renderer interno de Rewrite, localizada por una firma PE x86 única. Recibe la cadena y longitud antes de la composición de glifos y pasa la traducción OPUS solo durante esa llamada. La cadena fuente, los índices de selección y las acciones del juego permanecen intactos. F10 separa las llamadas `GCP` de las llamadas `RENDER` para confirmar la ruta real.


## ABI x86 del renderer Rewrite: corrección de argumentos

La inspección del PE original confirma la disposición real de los argumentos de pila del renderer en RVA `0x5C967`:

| Ubicación | Significado |
|---|---|
| `ECX` | objeto `this` del renderer |
| `[ebp+0x08]` | contexto/interfaz; se vuelve a utilizar al salir mediante su vtable |
| `[ebp+0x0C]` | puntero al texto fuente |
| `[ebp+0x10]` | cantidad de caracteres (o `-1` para longitud terminada en NUL) |
| `[ebp+0x14]` | argumento adicional |
| `[ebp+0x18]` | flags de dibujo |
| `[ebp+0x1C]` | argumento adicional |
| `[ebp+0x20]` | selector ANSI/Unicode |
| `[ebp+0x24]` | argumento adicional |

La detour anterior omitía el argumento de contexto. En consecuencia, trataba el objeto de contexto como si fuera el texto y el puntero del texto como si fuera el contador. La captura de opciones nunca recibía la cadena real, por lo que F10 podía mostrar el hook general activo mientras `SELBTN LIVE` permanecía en cero.

La detour corregida conserva el contexto y pasa el puntero, el contador y el selector ANSI/Unicode desde sus posiciones verificadas. El objeto de contexto se entrega intacto al renderer original. Se añadieron regresiones de los offsets x86 y pruebas del mapeo de argumentos para evitar que vuelva a desplazarse la firma.

Esta corrección es necesaria para que las dos opciones de la escena `seen01003` entren en la cola LIVE compartida con OPUS. La aceptación visual exige que F10 registre ambas fuentes y que las dos cadenas se sustituyan dentro de los botones originales; la compilación por sí sola no se considera prueba visual.


## Rewrite Steam x86: the actual SELBTN entry point

The real Rewrite capture showed that the dialogue renderer and GDI/Uniscribe routes do not necessarily receive SELBTN options. The function that builds each option receives its text as an MSVC std::wstring at [ebp+0x08] and expands it into a glyph vector. The previous hook could therefore be installed without ever being called for those options.

The FindSelbtnBuilder scanner identifies the SELBTN vector<moji>::push_back call site, finds its containing function, and validates the string argument, the ret 0x30 cleanup, and the print/ruby/name/msgsel/selbtn call-site distribution. For the supplied SiglusEngine_SteamEN.exe, the audit values are builder RVA 0x1B4DC0, push call-site RVA 0x1B4F16, and push_back RVA 0x1B5B50. The runtime does not use fixed addresses: it installs the detour only when the signature is unique and all structural checks pass.

The detour receives each option label before glyph creation and passes a temporary MSVC string to the original builder. The two confirmed labels may wait up to 6 seconds only while their request is pending in the shared LIVE queue; if OPUS does not return a translation within that bound, the source is preserved. All remaining builder arguments are forwarded unchanged. The selection index, order, event action, and Scene*.pck bytes are not modified.


## SteamEN: causa exacta del rechazo de la firma SELBTN

La revisión binaria del `SiglusEngine_SteamEN.exe` adjuntado encontró por qué el hook específico no llegaba a instalarse. La firma del constructor SELBTN era única y coincidían el argumento `std::wstring`, la limpieza de pila `ret 0x30` y el destino de `vector<moji>::push_back`. El rechazo estaba en el mapa de roles: el patrón de impresión solo reconocía `8d 8b` (base EBX), pero el caller real usa `8d 8e` (base ESI) en el callsite VA `0x5DF346`. El resultado era `print_calls=0`, `other_calls=1` y `glyph_vector_push_role_map_mismatch`; por eso F10 informaba hook SELBTN no confirmado y cero llamadas/detectados/mostrados.

La corrección reconoce únicamente las dos formas exactas verificadas (EBX y ESI), sin relajar la regla de unicidad ni aceptar callsites desconocidos. Al volver a analizar el PE aportado, el mapa queda: ruby=2, name=1, msgsel=1, selbtn=1, print=1, other=0. La firma SELBTN única permanece en VA `0x5B4F16`, dentro del constructor VA `0x5B4DC0`, con `push_back` VA `0x5B5B50`.

Se añadió una regresión `rewrite_selbtn_builder_accepts_esi_print_caller`; las formas EBX y ESI se aceptan, mientras que las pruebas negativas de firma ambigua, llamada desconocida y caller de impresión ausente siguen rechazando el hook.

## DLL actualizada y actualización segura

La DLL del paquete instalado que se adjuntó tenía SHA-256 `a504ef5a2ab4675868939e94bf7ed3be3b157ed58e6b3fd827d850dad6c700fb`. La DLL nativa recién compilada con la corrección tiene SHA-256 `752ee176ea85681fa28d93c6a584a6e4be34095a4c3c7d837aaaf9df4aebf9b4` (artefacto `SIGLUS-LIVE-x86-native-adapter`, ID `16826336888`). Cambiar solo el EXE no sustituye el DLL que ya está instalado en el juego.

El recibo instalado adjunto tiene el runtime fingerprint anterior `7d38167d7b5de7cd945ee1cdfe72c49ea5fe83dbf81d11782f63aa853db8b304`. La política de instalación exige restaurar primero una versión cuyo runtime fingerprint sea distinto: con el juego cerrado, ejecutar **Restaurar SIGLUS LIVE** en el Servidor anterior y luego instalar desde el nuevo Servidor. Esto permite retirar solo los archivos que coincidan con sus hashes del recibo; no se debe borrar manualmente el DLL, el recibo ni los respaldos.

La aceptación dentro del juego sigue siendo F10 con el hook SELBTN confirmado y, en la escena que contiene las dos opciones verificadas, dos llamadas, dos textos detectados y dos traducciones mostradas. La aprobación del compilador no sustituye esa comprobación visual.
