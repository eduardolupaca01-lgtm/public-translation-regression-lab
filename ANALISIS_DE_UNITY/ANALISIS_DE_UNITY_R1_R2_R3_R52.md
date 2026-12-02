# Análisis de Unity — respaldo histórico R1, R2, R3 y R52

## Identificación y cadena de custodia

- Cuenta GitHub: \`eduardolupaca01-lgtm\`
- Repositorio: \`public-translation-regression-lab\`
- Rama de origen: \`feature/servidor-r47-unity-r52-preparation-20261201\`
- Commit exacto respaldado: \`291a17a7ef7e8b9e1daefd1f9c7f12d57c6794a3\`
- Fecha del commit: 2026-12-02 02:07:30 UTC
- Árbol Git del commit: \`c7e159181d3e50777afdf9e10da5035c9612082e\`
- Rama de respaldo: \`archive/analisis-de-unity-r52-20261202\`
- Carpeta histórica Unity conservada: \`servidor_v2/unity_r1/\`
- Árbol de esa carpeta: \`0581b92a6b88613b5dd55036753a7f2fd9cc3db8\`
- Inventario de la carpeta histórica: 396 archivos, 2.359.536 bytes y 52 directorios de hitos.

La rama de respaldo se creó directamente desde el commit de R52. Antes de añadir este documento se verificó que el HEAD de la rama de respaldo y el HEAD de la rama de origen eran exactamente el mismo SHA. El respaldo conserva el repositorio completo en ese estado, no solo la carpeta Unity. Este documento se añade como un commit posterior exclusivamente en la rama de archivo; la rama de origen no se altera por la creación de este análisis.

## 1. Unity R1 — primer piloto independiente

Fuente principal: \`servidor_v2/unity_r1/README.md\`, \`unity_core.py\`, \`test_unity_core.py\` y \`UnityTextSlot.cs\`.

R1 fue el primer laboratorio independiente para Unity. Su alcance documentado fue deliberadamente conservador:

1. **Detección sin modificación:** lectura de ejecutable PE de Windows, indicios de Mono e IL2CPP y pistas de Steam. La detección no certificaba runtime, versión ni instalación.
2. **Inventario explícito:** lectura incremental de CSV con columnas \`Key/en\` o \`Key/ja\`; no era un lector universal de Assets ni de catálogos binarios.
3. **Contrato de texto:** preservación de marcas de formato, placeholders, números y saltos de línea; rechazo de respuestas obsoletas cuando cambiaba el texto o desaparecía el componente.
4. **Cliente local experimental:** petición HTTP al endpoint existente \`/translate\`, con \`X-IA-Token\`, \`source\`, \`target=es\` y \`text\`. El cliente no iniciaba el worker; se probaba contra un servidor controlado, no contra inferencia OPUS real.
5. **Presentación nativa opt-in:** \`UnityTextSlot.cs\` estaba pensado para proyectos propios o autorizados Unity 2021.3+ con uGUI y TextMeshPro. El host debía proporcionar la sesión y llamar a \`Present/Reveal\`. Medía el texto con la API nativa y, si no cabía, conservaba el original y marcaba que hacía falta reflujo nativo.
6. **Pruebas y límites:** el README inicial registra nueve métodos Python aprobados; el README de R2 posteriormente registra doce pruebas por sistema operativo para la referencia R1 posterior. El propio documento R1 dice que el componente C# no se había compilado ni ejecutado dentro de Unity en esa sesión.

**Conclusión histórica:** R1 estableció contratos y un prototipo de presentación; no era todavía un instalador universal, no certificaba juegos distribuidos y no demostraba ejecución nativa real.

## 2. Unity R2 — base de recursos, cola y contrato de presentación

Fuente principal: \`servidor_v2/unity_r1/r2/README.md\`, \`unity_pipeline.py\`, \`segmented_queue.py\`, \`unity_worker_client.py\` y sus pruebas.

R2 amplió el laboratorio en cuatro áreas:

- **Perfiles de versión y lectura limitada:** reconocimiento de familias 1.x–5.x, 2017–2023, 6000.x y 7000.x. El lector de UnityFS/UnityRaw/UnityWeb inspeccionaba metadatos de cabecera; no leía el payload binario. Se admitían exportaciones de localización JSON con esquema explícito y el CSV de R1.
- **Reconstrucción de texto enriquecido:** validación de tags, placeholders, controles de teclado, CRLF y números. La reconstrucción era de todo o nada, en fragmentos de hasta 400 caracteres, sin cortar palabras ni tokens de formato.
- **Cola SQLite persistente:** identidad por contexto, idioma y modelo; reclamación de hasta seis trabajos, recuperación de leases vencidos, hasta tres intentos y rechazo de respuestas obsoletas. La documentación indicaba que no se modificaban las partidas guardadas y que la cola era de un hilo por conexión, coordinada mediante SQLite.
- **Contrato de worker y presentación:** el cliente local contemplaba \`/translate\` y \`/translate_batch\`, origen en/ja, destino es, límite de 1.800 caracteres y lotes de hasta seis. Se añadieron prototipos C# de presentación con superficies simuladas.

**Límite documentado:** la compilación .NET 8/C# 3 y los dobles de prueba no equivalían a compilar contra el SDK oficial de Unity Mono/IL2CPP. El README afirma expresamente que no se habían descargado los pesos OPUS originales ni demostrado inferencia neuronal real mediante ese contrato.

## 3. Unity R3 — cómo queda registrado realmente

En el snapshot de R52 no existe \`servidor_v2/unity_r1/r3/\`. La consulta del árbol Git confirma que tampoco hay historial de commits para esa ruta. El README de la carpeta \`r2\` titula y documenta la etapa como **Unity R2–R4**, y el historial de cambios de esa carpeta registra commits agrupados con ese mismo nombre.

Por tanto, no se atribuye a R3 una implementación independiente que el repositorio no respalda. Para el registro histórico, R3 queda comprendido dentro de la etapa conjunta R2–R4; sus cambios no se separan artificialmente de los contratos, cola y presentación descritos arriba.

## 4. Unity R52 — preparación anticipada antes de jugar

Fuentes principales:
- \`servidor_v2/unity_r1/r52/README.md\`
- \`servidor_v2/unity_r1/r52/LEEME.txt\`
- \`servidor_v2/unity_r1/r52/preparation.py\`
- \`servidor_v2/unity_r1/r52/final_gate.py\`
- \`servidor_v2/unity_r1/r52/test_*.py\`
- \`servidor_v2/unity_r1/r52/native-probe/\`

R52 se documentó como una subetapa que parte de R51 y prepara, antes de abrir el juego, los textos estáticos que los lectores R40/R51 pueden extraer:

1. **Plan de recursos:** ordena candidatos por familia Unity y dependencias de Addressables/StringTable.
2. **Prioridad inicial:** hasta 48 unidades con prioridad 0 en la cola SQLite R2; el resto se registra con prioridad 2 y sigue en segundo plano.
3. **Progreso persistente:** el progreso deriva de los estados SQLite \`pending\`, \`running\`, \`done\` y \`rejected\`.
4. **Reanudación:** al cerrar el juego se conserva el progreso; al abrir de nuevo se vuelven a registrar las mismas identidades y SQLite evita duplicar trabajos completados.
5. **Puerta inicial:** cuando las 48 unidades iniciales llegan a estado terminal se escribe \`initial-settled-v1.json\`, ligado a la huella del juego, el plan y el modelo. Si se pulsa Jugar ahora o se alcanzan 25 segundos antes de terminar el lote, no se escribe el marcador y la siguiente apertura recupera el progreso.
6. **Identidad compartida:** R52 usa \`Line.Id = unit_id\` y \`Line.Context = context_group\`, en el mismo formato de R5, para recuperar una traducción ya preparada sin crear una segunda inferencia.
7. **Worker y runtime:** \`PreparedSession\` registra el inventario R40/R51 en la cola R2; R5 publica \`/v1/status\` y acepta \`POST /v1/preparation/skip\`; R8 acepta el modo explícito \`--r52-prepare\`.
8. **Índice inicial:** \`initial-lines-v1.json\` guarda en el sidecar del juego las primeras líneas que necesita el adaptador nativo. No mezcla texto fuente en el progreso público.

### Pruebas y evidencia de R52

La carpeta R52 contiene preparación, puerta final, pruebas de preparación, integración de runtime y worker, además de un proyecto de sondeo nativo con stubs. Los tres workflows asociados al commit respaldado terminaron correctamente:

- [Contratos R52 y regresiones estables — ejecución 46792659900](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/46792659900): contratos R52 en Ubuntu y Windows, contratos generales, regresiones estables y entrega.
- [Comprobaciones Python stdlib — ejecución 46792659910](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/46792659910): Windows y Ubuntu.
- [Preparación R52 — ejecución 46792659944](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/46792659944): Ubuntu y Windows.

### Límites que R52 declara expresamente

- Solo prepara textos extraídos por los lectores estáticos existentes.
- Los candidatos de campos personalizados MonoBehaviour no se traducen automáticamente.
- Idiomas ambiguos y textos fuera de en/ja se excluyen; no se adivinan.
- Un texto ausente del escaneo no debe iniciar una inferencia nueva al aparecer en pantalla en el modo preparado.
- Las pruebas automáticas no sustituyen la prueba manual en un juego real.
- La documentación no certifica compatibilidad universal de versiones, paquetes cifrados, interfaces personalizadas ni renderizado nativo real.

## 5. Inventario preservado

El respaldo completo conserva los hitos que están dentro de \`servidor_v2/unity_r1/\`: R2, R5, R8–R52, incluyendo las variantes \`r18_legacy\`, \`r19_catalog\`, \`r21_data\` y \`r25_win\`. El árbol de la carpeta tiene 396 archivos y 52 directorios; no se ha descartado ninguna de esas rutas en la rama de archivo.

La subcarpeta R52 conserva su README, LEEME, implementación, puerta final, pruebas de preparación/runtime/worker y el proyecto \`native-probe\`. El resto del repositorio de servidor también permanece en el snapshot completo del commit original.

## 6. Nota de migración: E1 como nueva Unity R1

La rama independiente de E1 que se revisó tiene como commit de trabajo \`f4b578f1d1c947a389ebb1c7759637f8e523df61\`. Su CI más reciente revisado terminó con cinco trabajos aprobados: núcleo en Ubuntu, Windows y macOS, compilación Mono y compilación IL2CPP. Los tres núcleos ejecutaron 133 pruebas con cero fallos, cero errores y cero omitidas.

El alcance de instalación que el código E1 declara actualmente es más limitado que su detección:
- Windows Mono x86/x64 con BepInEx 5.4.23.6.
- Windows/Linux IL2CPP x64 con BepInEx 6.0.0-be.793 ya instalado.
- Otras combinaciones se detectan y diagnostican, pero no se instalan.
- Se informan seis superficies: uGUI, TextMeshPro, TextMesh, NGUI, UI Toolkit e IMGUI.
- No se declara certificación de juego real por el solo hecho de compilar o pasar pruebas sintéticas.

**Integración con el Servidor: estado comprobado, no supuesto.** El contrato E1 exige que el host inyecte el OPUS local compartido, el mismo \`model_id\`, la DLL y su SHA-256, gestione la confirmación de piloto/copia separada y conecte progreso, Jugar ahora, cancelar, cierre y restauración. En el snapshot de servidor revisado, \`cmd/servidor/main.go\` contiene rutas/flags para otros motores (incluido Godot), pero no registra Unity; \`worker/IATraductora.py\` tampoco tiene argumentos o runtime Unity. La rama \`feature/servidor-unity-e1-clean-20261202\` añade un README de contrato, no el registro ejecutable del motor.

Por eso, el respaldo no afirma que la integración con el ejecutable del Servidor ya exista. La migración a la nueva carpeta \`servidor_v2/unity_r1\` debe conservar el contrato OPUS local y completar el puente del worker y el host; hasta que esas piezas estén conectadas y probadas, se debe etiquetar como integración pendiente, no como integración final.

## 7. Regla de seguridad para la siguiente etapa

Este documento es el registro histórico del estado anterior a la sustitución. La rama de archivo es inmutable desde el punto de vista del trabajo de migración: los cambios nuevos deben realizarse en una rama de trabajo separada. La restauración y cualquier instalación sobre juegos reales siguen sujetas a las confirmaciones, copia independiente, hashes y recibos de aceptación correspondientes.
