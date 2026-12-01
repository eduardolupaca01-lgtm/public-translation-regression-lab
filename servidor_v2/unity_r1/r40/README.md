# Unity R40 — inventario de recursos de solo lectura

**Estado:** inventario local y extracción acotada de texto; no instalación.  
**Base:** R39 capability registry.  
**No hace:** modificar archivos de juego, ejecutar videojuegos, traducir con OPUS, instalar adaptadores ni generar el EXE final.

## Qué incorpora

### 1. StreamingAssets

- Recorre la carpeta sin seguir enlaces simbólicos ni junctions.
- Identifica documentos de texto y documentos estructurados.
- Extrae como documento completo únicamente extensiones de texto plano declaradas y dentro de límites.
- R41 añade lectura de JSON/CSV/XML únicamente cuando coinciden con esquemas de localización declarados.
- R42 añade TSV, un subconjunto YAML con esquema explícito y gettext PO/POT; los formatos desconocidos siguen pendientes.

### 2. Resources y TextAsset

- Identifica contenedores de recursos y archivos serializados.
- Usa UnityPy solo en un proceso separado, con bytes de entrada acotados y tiempo límite.
- Para objetos TextAsset lee m_Name como contexto y m_Script como contenido, únicamente si la carga es texto Unicode válido.
- R41/R42 inspeccionan TextAsset para reconocer los esquemas declarados JSON/CSV/XML/TSV/YAML/PO antes de tratarlo como texto plano.
- Los bytes binarios, datos corruptos o valores no lingüísticos se informan como omitidos.

### 3. AssetBundles

- Reconoce cabeceras UnityFS, UnityRaw y UnityWeb y extensiones conocidas.
- Los bundles compatibles se pasan al lector aislado.
- No se reconstruyen ni se guardan bundles, catálogos o archivos de salida dentro del juego.

### 4. Escenas, prefabs y componentes

- En escenas/prefabs YAML de texto extrae únicamente campos de interfaz declarados (m_Text, m_Tooltip, m_Title, m_Description, m_Placeholder, etc.).
- En contenedores binarios UnityPy lee objetos con tipos de superficie conocidos y sus campos de texto permitidos.
- R42 añade candidatos de texto de MonoBehaviour únicamente cuando el nombre del campo coincide con una lista semántica conservadora (por ejemplo, notificationMessage o subtitleText).
- R44 especializa las listas de campos para GUIText, TextMesh, uGUI, TMP y UI Toolkit; también recorre únicamente los campos de opciones m_Options/m_Text declarados para Dropdown y TMP_Dropdown.
- R44 detecta archivos UXML en cualquier subcarpeta inspeccionada y extrae atributos de texto/label/tooltip/placeholder/title y opciones choices de controles UI Toolkit conocidos.
- R45 añade lectura de arrays/listas de strings únicamente cuando el nombre del campo contenedor pasa la allowlist semántica (por ejemplo, dialogueLines, subtitleLines, optionLabels o notificationMessages). Las listas de registros se inspeccionan por los nombres de sus campos hijos; los arrays sin nombre semántico no se adivinan.
- Las expresiones de binding, controles personalizados, contenedores IMGUI y elementos UXML no soportados se informan como pendientes.
- No traduce m_Name, IDs, claves, rutas, GUID, estilos, colores, fuentes ni cadenas arbitrarias de código.
- Componentes no reconocidos, campos no semánticos, texto cifrado y valores runtime permanecen fuera de la cobertura.

## Límites y seguridad

- Límites: 50.000 archivos, 1 GiB total inventariado, 256 MiB por archivo, 128 MiB por contenedor parseado, 2 MiB por documento de texto, 100.000 caracteres por entrada, 16 MiB de texto total, 250.000 objetos por contenedor, 64 contenedores UnityPy, 512 MiB de parseo acumulado y 300 segundos de trabajo UnityPy. Cada proceso lector tiene un máximo de 15 segundos.
- No se siguen enlaces simbólicos ni junctions; no se aceptan rutas que salgan de la raíz.
- UnityPy corre en un proceso hijo, recibe solo bytes acotados y no se ejecuta código del videojuego.
- El resultado contiene ruta relativa, SHA-256, contexto, estado del lector y motivos de omisión.
- Los formatos estructurados sin esquema declarado y los contenedores no parseados quedan como pendientes; no se informa cobertura completa.
- El inventario incluye unidades de traducción deduplicadas por idioma, texto y grupo contextual; cada unidad conserva todas sus apariciones y ubicaciones.
- R42 identifica plantillas estáticas con placeholders, tokens printf y etiquetas de marcado, y valida su conservación sin sustituir valores.
- El informe distingue plantillas detectadas de valores dinámicos: nunca lee nombres, contadores ni otros valores runtime.
- R43 incorpora una matriz que compara superficies candidatas según la familia de Unity con los tipos de componentes realmente observados por el lector serializado.
- R43 separa GUIText, TextMesh, uGUI, TextMesh Pro y UI Toolkit cuando el nombre del tipo es inequívoco; nombres como Text o Button sin namespace quedan ambiguos y no se adivina su superficie.
- IMGUI aparece como candidato no observable mediante el lector de objetos serializados. La presencia del paquete y de controles reales sigue sin inspeccionarse.
- El diagnóstico agrupa los códigos de error, muestra ejemplos de rutas y resume los formatos estructurados encontrados.
- R44 añade contadores UXML, tipos de controles UI Toolkit observados y evidencia de opciones, tabs, toolbars y barras de progreso.
- R45 añade contadores de campos de colección, valores de arrays examinados, valores extraídos y valores descartados; los límites de profundidad, nodos y entradas generan diagnósticos bloqueantes.
- complete=false significa que hubo límites, errores, esquemas pendientes o entradas omitidas que requieren revisión.
- read_only=true, game_files_modified=false, translation_performed=false e install_allowed=false se mantienen siempre.

## Ejecución

Desde esta carpeta:

    python -m unittest -v

Inventario de una copia cerrada del juego:

    python readers.py --root "D:\Games\MyUnityGame"

Inventario con perfil exacto para comparar candidatos de superficie:

    python readers.py --root "D:\Games\MyUnityGame" --unity-version 6000.3.17f1 --backend mono --arch x64

Para omitir el parseo de contenedores Unity y limitarse al inventario/archivos de texto:

    python readers.py --root "D:\Games\MyUnityGame" --no-unitypy

El comando imprime JSON con files, text_entries, translation_units, dynamic_templates, template_analysis_issues, surface_coverage, diagnostic_summary, issues, coverage y contadores, incluyendo los documentos UXML reconocidos. Si no se suministra la versión, backend y arquitectura, las superficies quedan como profile_not_supplied. No escribe un informe dentro de la carpeta inspeccionada. El informe nunca declara que todos los textos del juego estén cubiertos.

## Siguiente paso

R41 añadió lectores estructurados y deduplicación contextual; R42 amplió formatos y plantillas; R43 añadió la matriz de superficies; R44 añadió lectores por superficie y UXML; R45 amplía los campos personalizados a colecciones de strings con nombres semánticos. Estas lecturas son evidencia estática: no certifican paquete, control activo, presentación nativa ni cobertura total. No se debe traducir ni instalar hasta saber qué se leyó y qué quedó fuera.
