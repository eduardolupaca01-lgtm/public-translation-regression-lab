# Unity RA05 — presentación nativa, perfiles candidatos

Base: RA04 61cb4f571dd4304200639bb4ffad058ccb4c6521; ejecución 47044506545 aprobada. Se conserva el catálogo de perfiles certificados vacío. No se entrega un instalador habilitado ni se reemplazan motores previos.

## Diseño implementado
- Núcleo C# compartido, dos puntos de entrada (BepInEx 5 Mono; BepInEx 6 IL2CPP con AddComponent). Proyectos separados, referencias explícitas al juego y cargador de cada perfil; sin empaquetar binarios ajenos.
- Adaptadores candidatos uGUI Text, TMP_Text y TextMesh para ambos backends; NGUI UILabel y UI Toolkit Label/Button opcionales en Mono. NGUI requiere UIInput y fuente TrueType comprobables. Toolkit exige documento activo, elemento conectado y Font comprobable; no cubre todos los estilos, fuentes ni bindings. IMGUI y sistemas personalizados quedan pendientes.
- Modificación de la propiedad nativa text; sin overlay, sin OCR, sin modificar ejecutable, assets, tiempos de juego, guardados ni listeners. Una traducción tardía se descarta si cambió el texto, contexto, objeto o revisión. Se restauran solo propiedades que aún contienen el valor aplicado, nunca valores editables. No se garantiza que un juego que lee sus propias propiedades text no dependa de ellas; requiere aceptación real.
- Identidad por escena, ruta de índices de jerarquía, ordinal y clase de componente; fingerprint con EXE, plan y marcadores de backend. No usa nombres de objetos como claves. Captura genérica no conoce necesariamente el recurso exacto; no reutiliza por simple coincidencia de texto la caché de RA02. PlanIndex ofrece reutilización únicamente con identidad completa probada; el escáner genérico prioriza los componentes visibles desde el arranque. Se omite idioma ambiguo: modo auto usa kana o idioma inequívoco del plan; la configuración de perfil puede declarar ja/en.
- El puente lee propietario/plan y verifica el SHA del trabajador instalado, después arranca solo IATraductora.exe de RA04; HTTP local autenticado, sin proxy/redirect/cookies. RA04 verifica instalación, modelos y PID. Solicitudes y espera ocurren en hilo no Unity. El límite local de 25 s libera la presentación aunque no haya descriptor; si no hay traducción, permanece original. No congela escenas ni promete traducir todo antes de 25 s.
- Exclusión de InputField/TMP_InputField, componentes referenciados externamente, antecesores sensibles, UIInput y TextField; exclusiones heurísticas adicionales. No es garantía de detectar todos los sistemas de entrada personalizados. Se valida disponibilidad de glifos antes de aplicar; no se sustituyen fuentes. El ajuste de tamaño, recorte, texto enriquecido complejo y fidelidad visual requieren pruebas en juego.
- Escaneo activo no por frame completo: renovación periódica y observación por lotes limitados; FindObjectsOfType puede costar tiempo aun con presupuesto posterior. Cap de 1024 elementos por tipo/ciclo, 4096 estados y 8192 trabajos cliente. Los contadores no representan cobertura universal. Diagnóstico de sesión sin texto; F10 opcional con Input legacy.
- UnityRA.Mono.dll y UnityRA.IL2CPP.dll son nombres objetivo de los proyectos, no binarios certificados. Se requiere un conjunto exacto de referencias de juego autorizado, de loader y de interop IL2CPP, y validación real de la carga. Mono inicial netstandard2.0 (o net46/net472 por perfil); net35 antiguo queda pendiente. IL2CPP inicial net6.0 ajustable a la versión del loader. No distribuir los shims.

## Validación de laboratorio
CI compila y ejecuta el núcleo y los dos adaptadores contra shims de API explícitamente sintéticos; no prueba una versión real del SDK ni el proceso Unity. Contratos: contexto, cambios tardíos, protección de campos, glifos, prioridad inicial, restauración y protocolo RA04. Windows compila también bootstrap de Servidor. Se requiere aceptación posterior con OPUS real y juegos autorizados: carga real de plugin, captura y visualización, elecciones, escenas, datos intactos, reinicio, rendimiento y recuperación.

## Referencias públicas de API (consultadas como especificación, no se copia implementación)
- https://docs.bepinex.dev/v5.4.11/articles/dev_guide/plugin_tutorial/index.html
- https://docs.bepinex.dev/master/articles/dev_guide/plugin_tutorial/2_plugin_start.html
- https://github.com/BepInEx/BepInEx/blob/master/Runtimes/Unity/BepInEx.Unity.IL2CPP/BasePlugin.cs
- https://docs.unity3d.com/2019.3/Documentation/ScriptReference/Object.FindObjectsOfType.html
- https://docs.unity3d.com/Packages/com.unity.textmeshpro@3.0/api/TMPro.TMP_FontAsset.HasCharacter.html
- https://docs.unity3d.com/2022.3/Documentation/ScriptReference/UIElements.UIDocument.html

## Diagnóstico de presentación RA05
El adaptador envía exclusivamente contadores acumulados por sesión mediante POST /presentation autenticado. El worker rechaza claves ajenas, texto, valores inválidos y retrocesos, y persiste el último registro junto al estado RA04. Estado IA Traductora muestra observaciones, escrituras nativas comprobadas por lectura posterior, exclusiones, fuentes sin glifos y errores. Es telemetría reportada por el adaptador, no una prueba visual; no indica si el proceso sigue vivo. Un fallo en este informe no bloquea las consultas de traducción. Se comprobó también la identidad de elementos reparentados de UI Toolkit y se oculta el método de inicialización gestionado de IL2CPP.
