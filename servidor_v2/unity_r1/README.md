# Servidor — motor 05 / Unity R1 (piloto independiente)

Base de referencia estable: aafee60a4f118b98eed10d8ca53bb4297d3049fb, ejecución 46362976831, 56/56 trabajos Godot. No se sustituye ni modifica ningún archivo existente. Código de Unity escrito para este piloto, no importado de otros proyectos.

## Lo que existe en este commit
- Detector conservador Windows PE, indicios Mono/IL2CPP y Steam, sin escribir ni ejecutar juegos. No certifica la versión, el backend o la instalación por sí solo.
- Inventario incremental de CSV explícito Key/en o Key/ja. No implica lectura de todos los Assets, catálogos o binarios.
- Contrato de texto completo: marcas de formato y cantidades, claves con contexto, rechazo de respuestas obsoletas y política de ajuste sin recortar. La prueba de 100001 registros es de inventario CSV, no de componentes Unity reales.
- Cliente experimental de HTTP local compatible con la forma del endpoint existente /translate (X-IA-Token, source, target=es, text). No inicia el trabajador; prueba con servidor controlado, no OPUS.
- UnityTextSlot.cs: componente opt-in para proyectos propios/autorizados Unity 2021.3+ con uGUI y TextMeshPro, sin superposición. Se vincula un único control de presentación y el anfitrión debe proporcionar la sesión local legítima y llamar Present/Reveal. Mide texto con API nativa, y si no cabe, conserva el original y marca native-reflow-required. No se ha compilado ni ejecutado en Unity en esta sesión. No es un instalador de juegos distribuidos ni un escáner de todas las superficies.
- Pruebas Python locales: 9 métodos aprobados. Ejecutar desde esta carpeta: python -m unittest -v.

## Puertas obligatorias de integración
1. Detección por evidencia real, versiones y arquitectura; permisos de modificación, Mono e IL2CPP con SDK real; Steam por rutas admitidas y sin eludir DRM, protección ni anticheat.
2. Inventario de Localization/String Tables, TextAsset, Addressables, AssetBundles, escenas, prefabs, Ink/Yarn/Naninovel y sistemas personalizados; cifrados solo mediante interfaces autorizadas de contenido ya presentado. Informar formatos desconocidos y textos gráficos.
3. Puente de trabajador OPUS del Servidor, vida del proceso vinculada al juego, caché SQLite dentro del juego y deduplicación por idioma/contexto; preparación opcional 25 s con F9 y diagnóstico independiente F10. Prioridad continua de primera aparición y siguientes escenas. El prototipo actual presenta el original mientras espera; no supera aún la puerta primera aparición.
4. Superficies nativas uGUI/TMP/UI Toolkit/IMGUI/TextMesh/subtítulos/notificaciones/menús/opciones; texto de animación completo, cancelación de respuestas tardías y protección de campos editables y claves.
5. Ajuste nativo por dimensiones reales y fuentes con acentos; reflujo, altura/paginación o desplazamiento autorizado si no cabe a tamaño legible; jamás cortar etiquetas, ni limitar la traducción al número de caracteres del original. Probar texto 2x y 3x, máscaras, márgenes, resoluciones y animaciones. Exigir una captura/recibo de render real y no solo valores internos.
6. Instalación reversible con hashes, restauración exacta, protección de partidas, cierre del trabajador y traslado de la carpeta; sin escritura persistente global.
7. Solo después de aprobar Mono e IL2CPP, OPUS genuino, instalación y render real, integrar el botón 05 UNITY en Servidor.exe y conservar las 56 puertas anteriores. No publicar una entrega funcional antes de la aceptación.
