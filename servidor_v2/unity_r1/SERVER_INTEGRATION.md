# Unity R1 — contrato de integración con el Servidor

Este documento define el límite entre el host del Servidor y el motor Unity R1. El host Windows del Servidor integra este contrato mediante `unity_host.go`, `ui_unity_windows.go` y el worker empaquetado `UnityR1Runtime.exe`. El worker reutiliza el motor OPUS local del Servidor; no crea un proveedor remoto.

## 1. Identidad del motor

El host registra UnityR1EngineAdapter con:

- engine_id = unity
- adapter_generation = R1
- protocol_version = 1

La detección llama a detect(executable) y devuelve la versión exacta encontrada, plataforma, backend Mono/IL2CPP, arquitectura, cargadores y huella SHA-256 del ejecutable. Detectar no equivale a certificar.

## 2. Contrato OPUS compartido

El host Windows inicia `UnityR1Runtime.exe` como worker local aislado para cada sesión. Dentro de ese proceso, `worker_entry.py` crea la instancia `NeuralOPUS` usando los modelos locales incluidos en el paquete del Servidor y la envuelve con el adaptador OPUS de Unity R1. No se reutiliza el mismo objeto Python en memoria de otro proceso: la separación por sesión es intencional y sigue el patrón de workers locales de los demás motores.

La instancia de la sesión debe exponer:

- engine_id == opus-local
- is_local is True
- model_id estable y no vacío
- translate(source_language, source_text) -> str
- validate_translation(source_language, source_text, result) -> True

Si falta una de estas garantías, Unity R1 rechaza la sesión. No se usa un proveedor remoto ni un traductor alternativo. El validador semántico sigue siendo el nativo del OPUS local del Servidor. Los fallos temporales del worker se clasifican como reintentables; una traducción inválida o rechazada no se presenta.

## 3. Preparar antes de abrir el juego

El host entrega al adaptador:

1. Ruta del ejecutable detectado.
2. Ruta SQLite propia de Unity R1.
3. UnityR1Runtime construye la instancia OPUS local de esa sesión a partir de los modelos empaquetados y la entrega al SharedOpusAdapter.
4. model_id idéntico al del worker OPUS.
5. DLL interna seleccionada por UnityR1EngineAdapter.plugin_variant(report) y su SHA-256 esperado: Mono o IL2CPP, nunca intercambiables.
6. Confirmación explícita del usuario de que seleccionó una copia independiente para el modo piloto. El host valida que el EXE seleccionado sea un archivo normal; el probe resuelve la carpeta de datos Unity y calcula la huella del ejecutable seleccionado. La interfaz no compara automáticamente esa ruta ni su hash con una instalación original no seleccionada, por lo que el usuario debe preparar conscientemente la copia antes de continuar.

create_session(...) vuelve a detectar el juego y evalúa su clave de perfil contra compatibility_profiles.json. Si no hay recibo real válido, el perfil no se certifica. El contrato real del worker utiliza selected_copy_confirmed=True después de la confirmación expresa del usuario. Unity R1 mantiene manifiestos y hashes de los archivos que administra y restaura únicamente esos archivos; ese permiso abre un piloto reversible en la copia elegida, no cambia el perfil a certificado.

prepare(...) instala/verifica el paquete de forma idempotente, inventaría los recursos, crea la cola de preparación y arranca el servicio local. Un perfil pilot-eligible solo pasa si la sesión fue creada con confirmación explícita y una copia separada verificada; el recibo de instalación queda marcado como pilot, nunca como certified. Devuelve PendingUnityLaunch: el juego todavía no se ha abierto.

## 4. Ventana de preparación y Jugar ahora

El host consulta pending.progress() para mostrar el estado. El plan inventaría y encola todas las entradas extraíbles, sin máximo funcional de archivos, bytes, objetos o unidades. Prioriza las primeras 48 entradas elegibles para la ventana inicial y mantiene el resto en cola. La puerta inicial se cierra cuando termina ese lote o al alcanzar 25 segundos.

- Al vencer el tiempo, el host puede llamar a pending.launch_if_ready().
- El botón Jugar ahora llama a pending.play_now().
- Cancelar antes de lanzar llama a pending.cancel(), detiene el worker y restaura solo los archivos administrados por Unity R1 que sigan coincidiendo con su hash.
- wait_and_launch() existe como ruta de conveniencia para automatización, no para ocultar el estado de preparación a la UI.

La preparación restante continúa en segundo plano después de abrir el juego. Durante la partida el plugin solo consulta las traducciones ya guardadas en SQLite. Un cache miss no se encola ni invoca OPUS: el texto original permanece visible y el diagnóstico registra la brecha para mejorar el inventario en una versión posterior. No se realiza traducción bajo demanda.

## 5. Sesión del plugin nativo

El host pasa al proceso del juego dos variables de entorno:

- IA_UNITY_R1_PORT: puerto efímero del servicio local.
- IA_UNITY_R1_TOKEN: token aleatorio de sesión de 256 bits.

El servicio escucha únicamente en 127.0.0.1, rechaza Origin, exige X-IA-Token, limita concurrencia y publica /v1/prepared-lookup y /v1/status. La ruta prepared-lookup es exclusivamente cache-first: devuelve la traducción si existe y, en caso contrario, responde found=false sin encolar el texto ni invocar OPUS. No publica /translate ni /v1/request. No existe inferencia durante el juego.

El plugin hace las consultas de red fuera del hilo de Unity. La lectura y modificación de componentes Unity ocurre en Update, en el hilo principal. Si OPUS no responde o rechaza el texto, el original permanece visible; no se crean ventanas superpuestas.

## 6. Cierre y restauración

Al terminar el proceso, el host debe esperar a que el juego esté cerrado, cerrar el servicio y el worker, y llamar a restore(session, game_closed=True). Si el worker no se detuvo o el juego sigue abierto, la restauración no se fuerza. Si cualquier archivo administrado fue modificado desde la instalación, Unity R1 conserva todo y devuelve un conflicto en vez de borrar datos ajenos.

## 7. Integración implementada en el host Windows

La integración está implementada en el host Windows del Servidor:

- registra el motor unity / R1 en la quinta pestaña;
- solicita el EXE en el único campo visible y pide al usuario confirmar que seleccionó una copia independiente;
- valida el archivo ejecutable y deja que el probe encuentre la carpeta de datos Unity; no compara automáticamente con una ruta original;
- extrae del paquete la DLL correspondiente y comprueba su hash;
- conecta el worker local OPUS, el servicio loopback y la memoria SQLite;
- expone instalación/preparación, progreso, Jugar ahora, cancelar, estado, diagnóstico copiable y restauración;
- bloquea la restauración mientras el juego pueda seguir ejecutándose.

CI comprueba los contratos del motor, el host, el empaquetado, los harness C# y la compilación Windows. La carga dentro de videojuegos reales sigue requiriendo tus pruebas y un recibo de aceptación para la combinación exacta de versión, backend, arquitectura y loader. Un piloto requiere confirmación expresa del usuario de que seleccionó una copia independiente; el host no compara automáticamente con una ruta original. Nunca se presenta como compatibilidad certificada.

## 8. Selección de adaptador nativo conectada al host Windows

UnityR1EngineAdapter.plugin_variant(report) y plugin_filename(report) exponen la selección de artefacto:

- Windows Mono x86/x64: UnityR1.Mono.dll. Acepta ausencia de loader previo porque el instalador Mono puede instalar BepInEx 5.4.23.6, o una instalación existente con esa versión exacta.
- Windows/Linux IL2CPP x64: UnityR1.IL2CPP.dll. Exige BepInEx 6.0.0-be.793 existente y detectado. El instalador agrega solamente el plugin y no toca el loader.
- Otras combinaciones: devuelve None y deben bloquearse antes de escribir archivos o iniciar el juego.

El plugin IL2CPP deriva de BepInEx.Unity.IL2CPP.BasePlugin y registra un runner mediante AddComponent. El runner ejecuta el Pump de presentación en el hilo principal. Los lookups de red continúan en workers. La instalación IL2CPP requiere el runtime assembly, BepInEx.Core, la versión exacta en LogOutput.log y Doorstop nativo.

El host registra la variante seleccionada por el informe de compatibilidad y solo entrega la DLL cuyo nombre y hash corresponden al backend detectado. La compilación del Servidor empaqueta ambas variantes; el piloto no equivale a certificación real.


## 9. Diagnóstico conectado a la UI del host

Unity R1 expone resultados estructurados desde el host Windows distribuible:

- UnityR1EngineAdapter.diagnose convierte errores de detección/instalación en un diagnóstico en español, incluso si no llegó a crearse una sesión.
- UnityR1EngineAdapter.compatibility_report produce la matriz, los requisitos del loader, las superficies UI y el estado de certificación.
- session.diagnostics combina último error, instalación, inventario, preparación y servicio.
- GET /v1/diagnostics y GET /v1/compatibility están disponibles en el servicio local autenticado cuando la sesión está activa.

El botón de estado del host presenta title, message, code, severity, retryable y affected_path. Si la instalación falla antes de iniciar el servicio, el host debe conservar la sesión y consultar adapter.diagnostics(session); si falla la detección/creación de sesión, debe usar adapter.diagnose(error, phase="detection").

La pestaña UNITY del host presenta el diagnóstico previo y permite copiar el registro. Durante una sesión, el botón de estado consulta el servicio local. El registro conserva el código, fase, severidad, evidencia segura y el JSON del diagnóstico. Los errores de arranque del worker añaden un resumen de stderr filtrado para no copiar tokens ni rutas absolutas.


## 10. Contrato ampliado de compatibilidad y errores

El informe unity-r1-compatibility-report-v1 incluye unity_version_policy, support_matrix, unsupported_policy, loader_preflight, ui_surfaces y certification. La matriz nativa está limitada a Windows Mono x86/x64 con BepInEx 5.4.23.6 y Windows/Linux IL2CPP x64 con BepInEx 6.0.0-be.793 ya instalado. Todas las demás combinaciones se detectan sin modificarse.

El informe de sesión añade restoration para mostrar si no se ha intentado, se restauró o quedó bloqueada, junto con los archivos retirados y conflictos relativos. El catálogo de errores cubre los códigos emitidos por los módulos del motor y la suite detecta automáticamente códigos nuevos sin explicación.

La detección de versión Unity no tiene lista blanca; reconocer una versión no equivale a certificarla. La certificación sigue exigiendo un recibo válido de prueba en un juego real para la combinación exacta. La entrega del Servidor incluye el runtime y los adaptadores, pero no convierte automáticamente un perfil piloto en certificado.
