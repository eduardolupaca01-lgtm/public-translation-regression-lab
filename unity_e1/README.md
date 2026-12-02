# Unity E1 — implementación independiente

Unity E1 is a clean implementation. It does not import earlier Unity modules. Historical Unity work is research material only. XUnity AutoTranslator and other translators are technical references only; no source or binary is copied or required.

## Secciones

- **Sección 1 — Detección, perfiles e instalación:** inspección de solo lectura de ejecutable, versión Unity, runtime, arquitectura y cargadores. La detección no certifica compatibilidad. La instalación es reversible, verifica hashes y exige un perfil certificado. El registro comienza vacío.
- **Sección 2 — Inventario y preparación:** lectores JSON/CSV/XML/PO/key-value, YAML de Unity y tablas de localización. Para AssetBundles y archivos serializados se integra UnityPy 1.25.4, fijado como dependencia opcional y usado en modo de solo lectura; se desactiva su acelerador C de typetree y se aplican límites de archivos, bytes, objetos y textos. Los primeros 48 trabajos tienen prioridad; el resto sigue en segundo plano. La ventana inicial no supera 25 segundos; Jugar ahora cierra la espera, no la cola. SQLite conserva el progreso.
- **Sección 3 — OPUS y presentación:** contrato para usar la instancia OPUS local propiedad del Servidor, sin crear otro traductor. El servicio local autenticado solo expone búsquedas preparadas. Un fallo de caché devuelve el original y no inicia inferencia. Existe fuente de un adaptador BepInEx 5 / Mono / uGUI y un proyecto .NET 3.5 para compilarlo con referencias Unity 5.6.

## Dependencias y referencias

- UnityPy 1.25.4 (MIT) se usa únicamente como lector de recursos binarios. Su upstream declara soporte desde Unity 3.0, pero sigue en desarrollo activo y advierte de cambios entre versiones menores; por eso E1 fija la versión y conserva un diagnóstico cuando un archivo no se puede leer.
- El adaptador Mono usa las APIs de BepInEx 5 y Unity UI como referencias de compilación. No se incorpora el código de XUnity AutoTranslator.
- BepInEx 6 / IL2CPP requiere una implementación y una matriz de pruebas distintas; no se marca como soportado por el adaptador Mono.

## Pruebas

Ejecutar el núcleo Python:

    python -m unittest discover -s unity_e1/tests -v

GitHub Actions valida Windows y Ubuntu, instala la versión fijada de UnityPy, ejecuta todas las pruebas y guarda recibos JSON. Un trabajo adicional restaura y compila el complemento BepInEx Mono y publica su DLL como artefacto de compilación.

Las pruebas con fixtures y un OPUS falso validan contratos, persistencia y rutas de control. **No** certifican la calidad del OPUS real, el arranque de un juego distribuido, la carga de un perfil concreto ni el renderizado en un videojuego real.

## Estado honesto de aceptación

| Área | Estado automatizado | Aceptación real |
|---|---|---|
| Probe y perfiles | Pruebas sintéticas | Corpus real de juegos y detección en Windows/Linux/macOS pendientes |
| Instalación/restauración | Pruebas de sidecar y hashes | Instalación del loader, respaldo y restauración en juegos reales pendientes |
| Inventario de texto | Pruebas de formatos | Cobertura de recursos reales por juego pendiente |
| AssetBundles | Lector UnityPy fijado y tests con doble | Fixtures reales de AssetBundles antiguos/modernos pendientes |
| Preparación | Cola, 48/25 s, recuperación | OPUS local real y pruebas de carga prolongada pendientes |
| Mono/uGUI | Proyecto y código fuente; build CI en curso | Carga y presentación en juego real pendiente |
| IL2CPP | Detección y clasificación | Plugin, build y aceptación real pendientes |
| TMP, UI Toolkit, TextMesh, NGUI, IMGUI | Contratos iniciales | Adaptadores concretos y pruebas reales pendientes |
| Servidor | Contrato de integración | Conexión con el host/worker OPUS real pendiente |

**Ningún perfil de Unity está certificado todavía.** La compatibilidad se certifica por versión exacta, runtime, arquitectura, sistema de carga y superficie de texto. Reconocer una versión no significa que E1 ya pueda modificarla con seguridad.

## Integración con el Servidor

El repositorio público de regresiones no contiene el código fuente del host distribuible ni la instancia real del worker OPUS. E1 mantiene un contrato explícito y no inventa endpoints. El enlace final con el ejecutable del Servidor debe realizarse en su repositorio de código fuente autorizado, cuando esté disponible.
