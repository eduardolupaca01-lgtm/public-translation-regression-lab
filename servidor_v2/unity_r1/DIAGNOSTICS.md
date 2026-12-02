# Unity R1 — diagnóstico y compatibilidad

## Diagnóstico de errores

El catálogo de diagnóstico cubre los códigos de fallo emitidos por los módulos del motor. Cada entrada devuelve código estable UNITY_R1_*, severidad, fase, título en español, acción segura recomendada, posibilidad de reintento y evidencia disponible de la detección. La ruta afectada solo se incluye cuando es relativa y segura.

No se incluyen tokens, secretos, stack traces ni rutas absolutas. Los errores desconocidos conservan su código si lo tienen y solicitan guardar los logs sin secretos. Los timeouts de operaciones y procesos se presentan como avisos reintentables.

## Matriz de soporte nativo

| Plataforma | Runtime | Arquitectura | Plugin | Loader |
|---|---|---|---|---|
| Windows | Mono | x86 | UnityR1.Mono.dll | BepInEx 5.4.23.6; Unity R1 instala el paquete oficial fijado y verifica SHA-256 si no existe uno previo |
| Windows | Mono | x64 | UnityR1.Mono.dll | BepInEx 5.4.23.6; Unity R1 instala el paquete oficial fijado y verifica SHA-256 si no existe uno previo |
| Windows | IL2CPP | x64 | UnityR1.IL2CPP.dll | BepInEx 6.0.0-be.793 ya instalado; Unity R1 solo agrega el plugin |
| Linux | IL2CPP | x64 | UnityR1.IL2CPP.dll | BepInEx 6.0.0-be.793 ya instalado; Unity R1 solo agrega el plugin |

Cualquier versión de Unity identificable se reconoce sin lista blanca. Las combinaciones de plataforma/runtime/arquitectura fuera de esta matriz se detectan, pero permanecen en modo de solo diagnóstico y no se modifican. Entre las combinaciones no instalables están Linux Mono, macOS Mono/IL2CPP, IL2CPP x86/ARM, Mono ARM y runtimes o arquitecturas desconocidos.

## Versiones de Unity

La detección está configurada para identificar todas las versiones reconocibles; no existe una lista blanca de versiones Unity. Si falta la versión exacta o solo existe evidencia secundaria, un perfil puede ser pilot-eligible únicamente cuando plataforma, runtime, arquitectura, hash y loader son suficientes para seleccionar el adaptador. Ese estado exige confirmación expresa de una copia independiente y nunca certifica el perfil. Un conflicto entre fuentes principales de versión bloquea el piloto. La certificación requiere un recibo válido de prueba en un juego real para el perfil exacto.

## Loader y pre-chequeos

- Mono: BepInEx 5.4.23.6. Si no existe un loader previo, el instalador puede aportar el paquete oficial fijado y verificar su SHA-256. Una instalación previa debe coincidir exactamente y contener los componentes requeridos.
- IL2CPP: BepInEx 6.0.0-be.793 debe estar instalado previamente. Se comprueban el runtime assembly, BepInEx.Core, el log de versión y Doorstop. Unity R1 no descarga, sustituye ni actualiza BepInEx 6.
- Los manifiestos, marcadores, hashes, rutas, tamaños y enlaces simbólicos se validan antes de escribir o restaurar.

## Interfaces de texto

El informe enumera uGUI, TextMeshPro, TextMesh, NGUI UILabel, UI Toolkit TextElement e IMGUI Label. Muestra por separado el estado de implementación y la evidencia automatizada (compilación/harness). La validación dentro de un juego real permanece pendiente; una prueba sintética no certifica una interfaz en un juego real.

## Estado y rutas locales

La sesión expone diagnostics() y compatibility_report(). El adaptador expone diagnose(error, ...) incluso cuando todavía no existe una sesión.

Con una sesión activa, el servicio local ofrece:
- GET /v1/diagnostics: instalación, restauración, inventario, preparación, servicio y último error.
- GET /v1/compatibility: matriz, política de versiones, combinaciones no soportadas y pre-requisitos.
- GET /v1/status: progreso de preparación existente.

Las rutas requieren X-IA-Token, escuchan exclusivamente en 127.0.0.1 y rechazan solicitudes con Origin. El token nunca se devuelve en el informe.

## Estado de integración anfitriona

La interfaz anfitriona Windows ya presenta el estado, progreso, diagnóstico copiable, Jugar ahora, cancelar y restauración. Quedan pendientes las pruebas de aceptación dentro de juegos reales y los recibos de certificación para cada combinación exacta.


## OPUS, preparación y paquetes administrados

El catálogo también identifica fallos del contrato OPUS local (modelo ausente, traductor remoto/no verificado, contrato incompleto, resultado vacío o validación rechazada), argumentos de preparación y planes inexistentes, texto de runtime inválido y conflictos de rutas/manifiestos del paquete administrado. Estos errores se explican sin exponer secretos ni sustituir OPUS por otro servicio.

## Inventario completo y modo preparado exclusivamente

La exploración de recursos de texto y archivos UnityPy no aplica límites funcionales de cantidad de archivos, bytes agregados, objetos, textos ni longitud de cadenas. Se mantienen controles de integridad de rutas, enlaces simbólicos, errores de lectura y estructuras recursivas malformadas. La partida solo consulta SQLite; los cache miss no se traducen ni se encolan durante el juego. La cobertura incompleta se informa en el diagnóstico para ampliar el inventario.
