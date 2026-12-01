# Unity R38 — auditoría de adaptadores y cobertura de texto

**Estado:** revisión estática de arquitectura y código.  
**Base:** R37, commit b038a5e5e48425fe9bf6cf23d5bfcfffe118c2ea.  
**Entrega:** diagnóstico técnico y plan modular; no genera un EXE, no instala nada en juegos y no ejecuta pruebas con videojuegos reales.

## 1. Conclusión ejecutiva

El problema no es simplemente que falte un instalador para cada número de versión. La ruta actual tiene cinco piezas que todavía no forman un sistema completo:

1. **Detector:** reconoce parte del perfil del juego (versión, runtime y arquitectura).
2. **Extractor:** reconoce una clase limitada de recursos de localización.
3. **Traductor:** tiene una base para proteger etiquetas, números y saltos de línea.
4. **Adaptador de presentación:** contiene prototipos para varias superficies de Unity, pero no está conectado a un puente general dentro de juegos compilados.
5. **Instalador:** instala un trabajador lateral y conserva transacciones verificadas; no proporciona por sí solo un adaptador nativo para cualquier juego Unity.

Por eso, ampliar la lista de versiones detectables no hace que el botón de instalación pueda funcionar en todas ellas. La solución propuesta es un **registro de adaptadores compuestos por capacidades**: versión + Mono/IL2CPP + arquitectura + formatos de recursos + superficies de texto + mecanismo de carga autorizado.

El objetivo es evitar dos errores opuestos:

- Rechazar un juego que sí podría atenderse mediante un adaptador compatible.
- Afirmar que está instalado o que traduce todo cuando solamente se reconoció el EXE o se copió el trabajador.

## 2. Referencia revisada: informe de Ultra RenPy

Se revisó en modo de lectura el material del repositorio mario1999lupaca-hue/renpy-universal-lab, rama experiment/v033-renpy-exact-version-candidates:

- docs-v033-INFORME-MAESTRO-TRASPASO-IA-ESTADO-2026-10-10.md
- docs-v027-japon-renpy-rpg-unity-matriz-de-compatibilidad.md
- docs-v0251-familias-renpy-y-adaptadores-futuros.md
- docs-v0254-global-engine-compatibility-matrix.md

Lo útil como referencia arquitectónica es:

- Separar **detección**, **candidato disponible**, **instalación** y **ejecución comprobada**.
- Usar familias técnicas, pero seleccionar un adaptador por coincidencia exacta de perfil.
- No utilizar automáticamente el adaptador de una versión vecina.
- Mantener recibos, identidad del motor, hashes, restauración y bloqueo ante archivos ajenos.
- Mostrar estados pendientes o solo detección cuando no existe un ejecutor verificado.

**Límite de esa referencia:** sus apartados de Unity tratan principalmente la ejecución de juegos Windows desde Android/Winlator. No son un instalador Unity para Windows y no aportan un puente universal para textos de juegos compilados. Se toma únicamente el patrón de catálogo, selección exacta y estados honestos. No se copió ni se modificó ese proyecto.

## 3. Auditoría del código Unity actual

### 3.1 R8 — detección del juego (r8/player.py)

**Qué hace actualmente**

- Comprueba marcadores de datos como globalgamemanagers, mainData, data.unity3d y resources.assets.
- Intenta identificar Mono o IL2CPP sin cargar DLL del juego.
- Cruza versión serializada, arquitectura y algunos marcadores de metadata.
- Restringe los perfiles admitidos a x86/x64 y bloquea perfiles ambiguos o protegidos.

**Riesgos o límites**

- La presencia de un marcador no equivale a un inventario completo de recursos.
- Si faltan los marcadores esperados, la versión no se puede confirmar aunque el juego sea Unity.
- Hay excepciones explícitas para ciertos valores de metadata de Unity 6; no se debe asumir que todo parche futuro queda reconocido automáticamente.
- No se cubre ARM64 en esta ruta.
- Un runtime mixto, metadata desconocida o distribución protegida debe seguir en diagnóstico, no convertirse en un perfil instalable por aproximación.

**Mejora necesaria:** construir una huella del perfil con varias evidencias independientes y devolver certeza por campo: confirmado, candidato, conflicto o desconocido. La familia de versión nunca debe sustituir la comprobación del runtime y la arquitectura.

### 3.2 R10 y R37 — diagnóstico e informe

**Qué hace actualmente**

- R10 mantiene la instalación universal deshabilitada y native_certified=false.
- R37 reúne los resultados R10, R35 y R36 en un solo informe.
- El informe diferencia el trabajador integrado, el adaptador lateral, la SQLite histórica y el estado del perfil.

**Fallo potencial detectado en el informe**

R37 considera que el trabajador integrado está disponible cuando el recurso embebido tiene tamaño suficiente y comienza con MZ. Eso demuestra presencia de un archivo ejecutable, pero no demuestra que:

- el proceso pueda arrancar;
- el protocolo local responda;
- los modelos OPUS estén presentes y sus hashes coincidan;
- la inferencia funcione;
- el puente del juego esté conectado;
- alguna superficie nativa haya registrado textos.

**Corrección propuesta:** separar estos estados en el informe:

1. Binario del trabajador embebido: presente / ausente.
2. Modelos OPUS: verificados / incompletos / no comprobados.
3. Proceso y protocolo: respuesta válida / error / no comprobado.
4. Adaptador dentro del juego: verificado / ausente / conflicto.
5. Superficies detectadas y conectadas: conteo por tipo.
6. Traducción y presentación: comprobadas por separado.

No mostrar trabajador operativo por la sola presencia de un EXE.

### 3.3 R2 — traducción y protección del texto (r2/unity_pipeline.py)

**Base que conviene conservar**

- Reconoce y equilibra varias etiquetas de formato, incluida la etiqueta de color.
- Comprueba números y saltos de línea.
- Divide textos largos por límites de palabra o frase.
- Reconstruye el texto conservando las etiquetas originales.
- Rechaza una reconstrucción incompleta.

**Límite de integración**

El validador R2 puede proteger etiquetas y saltos de línea, pero R35 usa un filtro más restrictivo antes de llegar a ese validador. Esa diferencia provoca que muchos textos no entren al flujo de traducción.

**Mejora necesaria:** un único contrato estructurado para texto, con nodos separados para:

- texto traducible;
- etiquetas de color, tamaño, fuente y estilo;
- variables y marcadores de formato;
- números, teclas, rutas y URL;
- saltos de línea;
- iconos y referencias a sprites;
- pluralización y valores dinámicos.

Los marcadores deben conservar identidad y cantidad. Se podrá cambiar su orden cuando el idioma lo necesite, pero nunca perderlos, duplicarlos ni traducirlos como palabras normales.

### 3.4 R2 — superficies nativas (r2/NativeSurfaces.cs)

**Prototipos encontrados**

- TextMesh
- GUIText para SDK antiguos
- IMGUI
- uGUI
- TextMesh Pro
- UI Toolkit

También hay contratos para no modificar campos editables, detectar controles destruidos, respetar animaciones de revelado y restaurar el texto anterior cuando una presentación no puede completarse.

**Límites importantes**

- Son adaptadores optativos para controles conocidos; no descubren automáticamente todos los controles de un juego compilado.
- TextMesh y GUIText requieren medición y callbacks nativos aportados por el propietario del control.
- IMGUI necesita integrarse en el OnGUI original; crear otra capa OnGUI no equivale a interceptar correctamente el botón original.
- No hay adaptador explícito de modelo para opciones de Dropdown, TMP_Dropdown, grupos de elecciones, notificaciones, tooltips o mensajes efímeros.
- El código no incorpora por sí mismo un cargador Mono ni un puente IL2CPP.
- NATIVE_SURFACES.md deja claro que el contrato C# 3 y sus pruebas con superficies simuladas no son una compilación contra cada SDK real de Unity.

**Mejora necesaria:** separar los adaptadores de superficie del adaptador de runtime. Un control uGUI no debe depender de que el juego use Mono, y un puente IL2CPP no debe asumir que el juego utiliza TMP.

### 3.5 R35 — familia y catálogo (r35/r35_family.py, r35/r35_catalog.py)

**Qué reconoce hoy**

- Propone superficies candidatas según la familia de versión.
- Si el perfil cumple las condiciones, inspecciona Addressables/catalog.json.
- Identifica ubicaciones de tipo StringTable.
- Construye cambios tipados para bundles locales y comprueba hashes, CRC, objetos no seleccionados y dependencias.

**Límite principal**

El catálogo actual no es un extractor general de todo Unity. Se concentra en Addressables y StringTables. No cubre todavía de forma general:

- Resources y TextAsset;
- bundles sin el catálogo JSON esperado;
- archivos de texto en StreamingAssets;
- otros catálogos de localización;
- cadenas dentro de componentes y código;
- textos generados dinámicamente durante una escena;
- texto dibujado mediante una implementación personalizada.

Además, r35_catalog.plain() acepta textos de una sola línea con límites de longitud y rechaza NUL, CR/LF, llaves, ángulos y porcentaje. Esto excluye precisamente varios casos que se necesitan para una cobertura amplia: variables, placeholders, formato enriquecido, etiquetas de color y mensajes multilínea.

**Mejora necesaria:** crear lectores separados por formato y reemplazar el filtro plain por el contrato de tokens estructurados de R2. No se debe relajar la validación eliminando controles; se debe entender cada marcador y conservarlo correctamente.

### 3.6 R35 — pruebas de trabajador y recursos

r35_live.py usa descriptores sintéticos de juegos para recorrer perfiles Mono/IL2CPP y verifica el trabajador OPUS, la memoria, la instalación lateral, la restauración y la reactivación. El propio informe mantiene native_render_certified=false.

Esto sirve para comprobar el paquete y el protocolo del trabajador, pero no demuestra que un juego real haya registrado todos sus diálogos, botones o notificaciones.

### 3.7 R36 — instalación y autorización (r36_router.py, r36_approval.py, r36_journal.py)

**Qué hace bien y debe conservarse**

- Verifica autorización externa, hashes y recibos.
- Prepara los archivos en una carpeta temporal.
- Publica el paquete lateral de forma controlada.
- Mantiene una transacción de instalación/restauración con comprobación de estado y hashes.
- Se bloquea ante cambios ajenos o conflictos, en vez de sobrescribirlos.

**Por qué no es universal**

- El perfil Mono tiene destinos explícitos bajo DaggerfallUnity_Data/StreamingAssets/Text/, con hashes y contenidos fijados.
- El perfil IL2CPP deriva de un catálogo y bundle previamente aprobados, también fijados por hashes.
- El plan de aprobación contiene un número concreto de filas y llamadas de traducción previamente validadas.
- El router selecciona los perfiles que conoce; no construye un adaptador nuevo para una versión no registrada.

Esto es un instalador seguro para perfiles concretos, no un instalador general para cualquier Unity.

### 3.8 R8 — paquete lateral (r8/installer.py)

El paquete lateral contiene el trabajador y los modelos OPUS verificados, con manifiesto, hashes, recibo, inventario exacto y restauración. La ruta actual exige un trabajador x64.

Eso resuelve la instalación del trabajador, pero no equivale a instalar un puente de presentación dentro del juego. El recibo de propietario comprueba la identidad de un adaptador existente; no crea por sí mismo un adaptador Mono o IL2CPP compatible con cualquier juego.

### 3.9 R25/R28 — OCR

Los módulos OCR encontrados están acotados a lectura de imágenes para QA y diagnóstico. No son un adaptador que cambie los textos dentro del juego. Se pueden conservar como canal auxiliar para detectar texto visual que no aparece en los recursos, pero no se debe contar como texto traducido hasta que exista una forma segura de presentar su traducción.

## 4. Fallos que debemos prevenir

| Área | Fallo posible | Prevención |
|---|---|---|
| Perfil | Confundir versión, runtime o arquitectura | Huella con evidencias cruzadas y perfil exacto |
| Recursos | No encontrar el catálogo esperado | Lectores por formato y estado no reconocido, no asumir ausencia de textos |
| Addressables | Bundle o dependencia incorrecta | Validar catálogo, dependencias, CRC y SHA antes de preparar cambios |
| Texto | Perder variables, etiquetas o saltos de línea | AST de texto y tokens protegidos |
| Contexto | Traducir un OK de menú como un OK de diálogo | Clave estable con tabla, asset, escena, componente y contexto |
| Texto dinámico | La UI sobrescribe una traducción o la notificación desaparece | Registro por ciclo de vida, prioridades y caché |
| Opciones | Traducir el botón pero no las opciones del desplegable | Adaptadores de modelo para Dropdown/TMP_Dropdown y elecciones |
| Diseño | Texto cortado, fuente sin glifos o desbordamiento | Medición nativa, fallback de fuente y reflow atómico |
| Animación | Perder el efecto de escritura o revelado | Mantener el progreso nativo y actualizar en el hilo de UI |
| Runtime | Mono e IL2CPP reciben el mismo puente incorrecto | Paquetes de runtime separados y selección exacta |
| Instalación | El trabajador existe, pero el juego no tiene puente | Handshake del adaptador y estados separados |
| Restauración | Sobrescribir archivos ajenos o dejar una instalación parcial | Recibo, inventario exacto, hashes y rollback |

## 5. Arquitectura propuesta: adaptadores compuestos

No recomiendo crear un instalador completamente distinto para cada parche de Unity. Tampoco recomiendo un único adaptador que prometa funcionar en todos.

La opción más sencilla de mantener es componer el adaptador a partir de módulos independientes:

### A. Detector de perfil

Devuelve:

- versión exacta;
- familia de versión;
- Mono o IL2CPP;
- arquitectura;
- distribución y lanzador;
- formato de metadata;
- confianza de cada detección.

### B. Adaptadores de recursos

Cada lector declara qué formato entiende:

- Addressables + StringTables;
- Localization String/Asset Tables;
- AssetBundles;
- Resources + TextAsset;
- StreamingAssets;
- otros formatos identificados y aprobados.

No se debe usar un lector de Addressables para interpretar un bundle desconocido.

### C. Adaptadores de runtime

- Mono/Managed: paquete compilado para la generación de runtime correspondiente y un mecanismo de carga compatible.
- IL2CPP: puente nativo independiente, con arquitectura y metadata compatibles.
- Perfil sin mecanismo de carga autorizado: diagnóstico, no instalación.

### D. Adaptadores de superficie

Cada módulo registra y presenta únicamente sus controles:

- GUIText y TextMesh;
- IMGUI;
- uGUI;
- TextMesh Pro;
- UI Toolkit;
- Dropdown y opciones;
- elecciones y botones;
- tooltips y notificaciones;
- textos dinámicos.

La existencia de una superficie candidata por versión no significa que esté presente en el juego. Se debe detectar y contar.

### E. Traductor y presentador

- OPUS fuera del hilo de UI.
- Caché por identidad estable del texto y contexto.
- Protección de etiquetas, variables, placeholders, plurales, números y saltos de línea.
- Medición del texto traducido con el control nativo.
- Reflow cuando el texto no cabe.
- Si no se puede presentar completo, conservar el original y registrar el motivo; nunca declarar éxito con texto cortado.

### F. Instalador y restaurador

El instalador selecciona un conjunto de módulos cuyo manifiesto coincida con el perfil exacto. Antes de publicar el paquete debe verificar dependencias, hashes, tamaño, recibo, permisos y ausencia de conflictos. La publicación y la restauración deben conservar el modelo transaccional del R36.

## 6. Familias de trabajo propuestas

Las familias son grupos de investigación y compilación, no promesas de compatibilidad automática:

| Familia | Versiones orientativas | Enfoque |
|---|---|---|
| Legacy | Unity 1.x–5.x | GUIText, TextMesh, IMGUI y runtimes antiguos; compilación separada |
| Classic | 2017–2019 | Mono/IL2CPP, uGUI y TMP si está instalado |
| Transitional | 2020–2021 | uGUI/TMP y UI Toolkit cuando el paquete runtime exista |
| Modern | 2022–2023 | uGUI/TMP, UI Toolkit y paquetes de localización detectados |
| Unity 6 | 6000.x | Perfil exacto, versión de paquetes y Smart Strings |
| Preview | 7000.x alfa | Solo detección hasta disponer de contrato estable |

La familia nunca basta para instalar: también se deben comprobar backend, arquitectura, paquetes, recursos y superficies reales. UI Toolkit runtime es un paquete con disponibilidad y características que cambian por generación; no se debe activar solo porque el número de Unity sea moderno.

Referencias oficiales para mantener la matriz actualizada:

- https://docs.unity3d.com/2023.2/Documentation/Manual/UIElements.html
- https://docs.unity3d.com/6000.0/Manual/com.unity.localization.html
- https://docs.unity3d.com/6000.0/Manual/best-practice-guides/ui-toolkit-for-advanced-unity-developers/localization.html

## 7. Qué debe mostrar el informe nuevo

Por cada tipo de recurso y superficie, registrar uno de estos estados:

- NO_DETECTADO: no se encontró evidencia.
- CANDIDATO: hay indicios, falta confirmar.
- DETECTADO: existe el recurso o control.
- LEIBLE: el adaptador pudo leerlo.
- TRADUCIBLE: el texto pasó el contrato de tokens.
- PRESENTADO: el control confirmó que muestra el texto completo.
- BLOQUEADO: se indica el motivo y el archivo/módulo que falta.

También debe separar trabajador, modelos OPUS, protocolo, runtime bridge, recursos y presentación. El informe copiable debe conservar los códigos de error, no solo un mensaje genérico.

## 8. Orden de trabajo sin pruebas reales ni nuevo EXE

1. **Cerrar el inventario y el contrato de adaptadores**: perfiles, recursos, superficies y estados.
2. **Corregir el diagnóstico** para no confundir trabajador embebido con trabajador operativo ni superficie candidata con superficie conectada.
3. **Unificar el tratamiento de texto**: usar el validador estructurado de R2 también en los lectores R35.
4. **Añadir lectores por formato** de manera independiente, empezando por recursos que se puedan identificar sin modificar el juego.
5. **Implementar los puentes por runtime y familia**, sin habilitarlos hasta que sus manifiestos coincidan.
6. **Conectar las superficies** una por una y ampliar el informe para mostrar cobertura real.

En esta fase solo corresponde revisión estática, matrices de capacidades, validadores y fixtures sintéticos. No se ejecutan juegos reales, no se instala ningún adaptador en un juego y no se construye un nuevo EXE.

## 9. Criterio de salida

La mejora estará lista para preparar el nuevo EXE cuando:

- el selector identifique correctamente perfiles conocidos y desconocidos;
- el registro nunca elija un adaptador por aproximación;
- cada adaptador declare versiones, runtime, arquitectura, recursos y superficies que soporta;
- el extractor no descarte silenciosamente variables, colores, opciones o textos multilínea;
- el trabajador y los modelos tengan un estado independiente de la presentación;
- la instalación tenga una ruta y restauración verificables;
- el informe indique exactamente qué textos se detectan, cuáles se pueden traducir y cuáles no se pueden presentar.

**Conclusión:** R2 aporta la base de superficies y protección de formato; R35 aporta lectura tipada de un formato concreto; R36 aporta transacciones y autorización. El trabajo siguiente es conectarlos mediante un registro de capacidades y ampliar los lectores/puentes por familia. No hace falta multiplicar parches ni crear un EXE antes de cerrar esa arquitectura.
