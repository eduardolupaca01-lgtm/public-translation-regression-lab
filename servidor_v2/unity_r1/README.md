# Unity R1 — motor integrado en el Servidor

Unity R1 es una implementación propia y limpia. Reconoce versiones Unity identificables de generaciones antiguas a actuales sin lista blanca; la detección de versión se mantiene separada de la compatibilidad instalable de cada combinación de plataforma, runtime, arquitectura y loader. XUnity AutoTranslator y otros traductores son referencias técnicas; no se copia ni se requiere su código o sus binarios.

## Sección 1 — Detección, compatibilidad e instalación

- Probe de solo lectura para ejecutables PE, ELF y Mach-O, incluidos binarios Mach-O universales.
- Reconocimiento de versiones Unity identificables desde generaciones antiguas hasta las actuales; incluye designadores alpha, beta, final, China, patch y experimental, así como sufijos de compilación; no hay whitelist de versiones recientes.
- Detección de Mono, IL2CPP, arquitecturas x86/x64/ARM32/ARM64 y binarios universales, además de cargadores existentes.
- Perfiles de instalación separados por plataforma, versión exacta, runtime, arquitectura, cargador y superficie de texto. Un perfil sin recibo real solo puede probarse como piloto reversible en una copia separada del juego, tras confirmación explícita y comprobación de que el ejecutable de la copia coincide por SHA-256 con el original; nunca se marca como certificado por ese permiso.
- Un perfil solo se certifica mediante un recibo de juego real que vincula hash del ejecutable, hash del plugin, commit del Servidor, OPUS real, presentación y restauración; una clave añadida manualmente no basta.
- Instalador transaccional BepInEx 5.4.23.6 para el primer perfil Windows Mono x86/x64. Verifica SHA-256 del archivo oficial, rechaza conflictos, no sobrescribe archivos ajenos y restaura solo archivos cuya huella siga coincidiendo.
- El registro de perfiles certificados empieza vacío. Detectar una versión no autoriza a instalar; el modo piloto exige una confirmación separada, una copia de juego independiente verificada y deja constancia de que no existe certificación.

## Sección 2 — Inventario y preparación anticipada

- Lectores JSON, CSV, XML, PO, key-value, YAML de Unity, tablas de localización y TextAssets UTF-8.
- UnityPy 1.25.4 como lector de solo lectura para AssetBundles y archivos serializados; versión fijada, acelerador C de typetree desactivado y límites de archivos, bytes, objetos y textos.
- IDs estables, deduplicación y progreso persistente SQLite.
- Todos los textos extraíbles se inventarían sin un máximo funcional de archivos, bytes agregados, objetos o unidades. Los primeros 48 elegibles reciben prioridad inicial; el resto continúa en segundo plano hasta completar el inventario.
- Ventana inicial máxima de 25 segundos; Jugar ahora cierra la espera, no cancela la cola.
- La partida funciona en modo preparado exclusivamente: el plugin solo consulta SQLite. Un cache miss no dispara traducción durante el juego; conserva el texto original y queda registrado como brecha de inventario para ampliar el lector y corregir el pre-scan.

## Sección 3 — OPUS local, presentación y lanzamiento

- Adaptador de registro UnityR1EngineAdapter (id unity, generación R1) para el protocolo del Servidor.
- Worker local por sesión: UnityR1Runtime carga los mismos modelos OPUS empaquetados con el Servidor y crea su instancia NeuralOPUS aislada para esa sesión. El adaptador exige identidad OPUS local, model_id estable y el validador semántico nativo; no usa un proveedor remoto ni un traductor alternativo. La separación de proceso evita bloquear el host y sigue el patrón de workers de los demás motores.
- Servicio local autenticado en 127.0.0.1, con límite de concurrencia y consulta exclusivamente cache-first. Un cache miss devuelve not-found sin crear trabajos de inferencia durante el juego; no existe una llamada de inferencia desde Unity ni fallback remoto.
- Cliente compartido para Mono (.NET Framework 3.5) e IL2CPP (.NET 6); las consultas se hacen fuera del hilo de Unity y la presentación vuelve al hilo principal mediante Update o un runner IL2CPP.
- Adaptadores de presentación para uGUI, TextMeshPro (incluidos SetText(string, ...)), TextMesh, NGUI UILabel y UI Toolkit TextElement. Los campos editables uGUI, TMP_InputField, NGUI UIInput y UI Toolkit TextField se excluyen.
- IMGUI traduce únicamente las sobrecargas de visualización GUI.Label y GUILayout.Label; los argumentos GUIContent se clonan para conservar iconos y tooltips, sin mutar objetos compartidos ni interceptar campos de entrada.
- Las traducciones que no caben se rechazan sin cambiar geometría, tamaño de fuente ni controles del juego. TextMesh usa una política conservadora: no acepta traducciones que aumenten los límites del mesh.
- Reintentos acotados con espera creciente: cuando OPUS termina, la misma superficie se actualiza sin repetir la escena; si el objeto desaparece o el juego cambia el texto, el resultado obsoleto se descarta.
- Launcher Windows Mono que pasa el puerto y token de sesión al juego y cierra el servicio al terminar el proceso.
- Workflow que compila el complemento y empaqueta el loader oficial para Windows x86/x64, con sus avisos y licencias.

## Pruebas automatizadas

Ejecutar:

    python test_runner.py

En CI, el harness C# de presentación comprueba la cola y el hilo principal; un segundo harness comprueba UI Toolkit, NGUI, TextMesh, IMGUI, preservación de GUIContent y exclusión de entradas editables. Ambos harness se ejecutan en Windows y Ubuntu. GitHub Actions instala la versión fijada UnityPy 1.25.4, compila el núcleo y ejecuta las pruebas Python, Go y C#. El trabajo nativo compila el complemento contra BepInEx 5 y referencias Unity 5.6; además verifica instalación/restauración del archivo oficial BepInEx con hashes y genera paquetes Windows x86/x64.

Las pruebas sintéticas verifican contratos, límites de seguridad, inventario exhaustivo, persistencia, rollback, servicio local preparado, el gate de 25 segundos, deduplicación y presentación cache-first. No prueban la carga dentro de un videojuego distribuido ni sustituyen OPUS real. Los recibos de aceptación son la única vía para certificar perfiles.

## Matriz de compatibilidad honesta

| Perfil | Detección | Código/compilación | Juego real | Estado |
|---|---|---|---|---|
| Windows Mono x86 | Sí | BepInEx 5, seis superficies implementadas | Pendiente | No certificado |
| Windows Mono x64 | Sí | BepInEx 5, seis superficies implementadas | Pendiente | No certificado |
| Linux Mono | Sí | Sin instalador/launcher certificado | Pendiente | Detectado |
| macOS Mono | Sí | Sin instalador/launcher certificado | Pendiente | Detectado |
| Windows IL2CPP x64 | Sí | Plugin BepInEx 6 compilado; loader existente requerido | Pendiente | Piloto no certificado |
| Linux IL2CPP x64 | Sí | Plugin BepInEx 6 compilado; loader existente requerido | Pendiente | Piloto no certificado |
| IL2CPP x86/ARM y macOS | Sí | Sin instalador de plugin validado | Pendiente | Detectado |
| UI Toolkit, TextMesh, NGUI, IMGUI | Sí, según paquete presente | Adaptadores y harness sintético | Pendiente | No certificado |

La batería de versiones de detección incluye Unity 1.6, 2.6, 3.5, 4.7, 5.6, 2017–2024 y Unity 6 desde 6000.0 hasta 6000.6. La nomenclatura de versiones se contrasta con la documentación oficial: el identificador puede usar a/b/f/c/p/x y las compilaciones experimentales x no llevan número incremental. No significa que cada juego de esas generaciones ya esté certificado. Unity tiene variaciones por versión, runtime, arquitectura, cargador, paquetes UI y modificaciones del propio juego. Por eso Unity R1 no declara compatibilidad universal basándose solo en que la versión se haya reconocido o el plugin haya compilado.

## Nombre y ubicación de producto

El motor queda integrado directamente en `servidor_v2/unity_r1/`; no existe una subcarpeta `unity_r1/`. El nombre de producto, el paquete Python y el runtime distribuible son Unity R1. Los nombres de los ensamblados nativos `UnityR1.Mono.dll` y `UnityR1.IL2CPP.dll` se conservan como identificadores binarios internos porque el host del Servidor ya los consume; no representan un segundo motor ni una segunda instalación.

## Integración con el Servidor Windows

El host Windows del Servidor integra Unity R1 mediante `unity_host.go`, `ui_unity_windows.go` y el worker empaquetado `UnityR1Runtime.exe`. La pestaña UNITY sigue el patrón visual de los demás motores: un único campo visible para el EXE de la copia, el botón EXE, INSTALAR TRADUCTOR, Estado IA Traductora y el registro. La instalación utiliza únicamente ese EXE seleccionado. Al pulsar INSTALAR TRADUCTOR, el Servidor verifica el ejecutable y su carpeta de datos, pide confirmar que se trata de una copia y crea un manifiesto reversible con hashes. No solicita un segundo EXE.

El host valida que el EXE seleccionado sea un archivo normal y el probe resuelve la carpeta de datos Unity. La interfaz pide confirmación expresa de que el usuario seleccionó una copia independiente; no compara automáticamente la ruta ni el SHA-256 con una instalación original no seleccionada. La instalación y restauración se limitan a la ruta elegida y a los archivos administrados por Unity R1. Los botones JUGAR AHORA y CANCELAR aparecen durante la sesión cuando corresponde. La restauración queda bloqueada mientras el proceso del juego pueda seguir activo.

UnityR1Runtime es un worker local por sesión. Utiliza los modelos OPUS incluidos en el paquete del Servidor y crea la instancia NeuralOPUS de esa sesión; el adaptador conserva el validador nativo y no permite fallback remoto. Esta separación de proceso es intencional y evita cargar inferencia dentro del hilo del juego o del host gráfico.

La integración de host, empaquetado y compilación está cubierta por CI. La aceptación dentro de videojuegos reales sigue pendiente y la realizarás con tus copias de prueba. El objetivo del motor es traducir todos los textos extraíbles antes de jugar; no existe una ruta de traducción bajo demanda durante la partida. Ningún perfil se certifica automáticamente: se exige un recibo real para la combinación exacta de plataforma, runtime, arquitectura y loader.

## Adaptador IL2CPP — alcance actual

- Plugin independiente UnityR1.IL2CPP.dll, dirigido a .NET 6 y compilado contra BepInEx.Unity.IL2CPP 6.0.0-be.793.
- Plataformas iniciales: Windows x64 y Linux x64.
- Requiere una instalación BepInEx 6 IL2CPP existente y verificada, con runtime assembly, BepInEx.Core, LogOutput.log de la versión exacta y Doorstop nativo.
- El instalador solo agrega UnityR1.IL2CPP.dll y un marcador R1 cuando hace falta. No descarga, reemplaza ni actualiza BepInEx.
- BasePlugin.AddComponent registra el runner IL2CPP; el runner bombea la presentación en el hilo principal.
- Comparte el protocolo local cache-first y el OPUS del Servidor; no hace inferencia dentro de Unity.
- CI compila el plugin IL2CPP y prueba el instalador, selección de perfil, hashes y restauración.
- La compilación no certifica ningún juego. La aceptación real de Windows/Linux IL2CPP x64 sigue pendiente.

El resto de plataformas, arquitecturas y versiones de loader permanece detectado pero no instalable por esta variante.


## Diagnóstico y compatibilidad antes de instalar

Unity R1 ofrece diagnósticos estructurados en español para errores de detección, loader, DLL/hash, arquitectura, permisos, servicio, OPUS y restauración. Cada diagnóstico incluye código, severidad, fase, explicación y acción recomendada.

El informe de compatibilidad separa detección, soporte del adaptador, pre-chequeo del loader, cobertura UI y certificación. No declara un juego compatible por el mero hecho de reconocer su versión o compilar el plugin.

La sesión expone diagnostics() y compatibility_report(); el adaptador ofrece diagnose(error, ...) para errores ocurridos antes de crear una sesión. Cuando el servicio local está activo, las rutas autenticadas GET /v1/diagnostics y GET /v1/compatibility están disponibles junto al progreso existente GET /v1/status.

Todas las rutas requieren X-IA-Token, escuchan solo en 127.0.0.1 y rechazan Origin. La pestaña UNITY del host Windows presenta el estado, conserva el diagnóstico estructurado y permite copiar el registro sin tokens ni rutas absolutas.


## Cobertura de diagnóstico y límites de compatibilidad

El catálogo ERRORS cubre los códigos de fallo emitidos por los módulos del motor; la prueba automatizada detecta códigos nuevos sin traducción para evitar regresiones. El informe expone la política de versiones Unity (detección de todas las versiones identificables, sin lista blanca), las combinaciones detectadas pero no instalables y los requisitos exactos de cada loader.

La matriz nativa es Windows Mono x86/x64 con BepInEx 5.4.23.6 y Windows/Linux IL2CPP x64 con BepInEx 6.0.0-be.793 preinstalado. Las demás combinaciones se detectan pero no se modifican. Ninguna fila queda certificada solo por compilar o pasar un harness; se exige un recibo de juego real para el perfil exacto.

<!-- Unity R1 integration verification trigger: exhaustive inventory and prepared-only build -->

<!-- Unity R1 final integration verification trigger 2026-12-02 -->

<!-- Unity R1: final CI rerun after workflow path-filter repair -->
