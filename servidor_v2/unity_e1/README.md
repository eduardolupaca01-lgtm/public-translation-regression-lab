# Unity E1 — base limpia

**Proyecto:** adaptador Unity del Servidor público de IA Traductora  
**Rama:** `feature/unity-e1-clean-base-20261202`  
**Estado:** especificación inicial; implementación y pruebas aún pendientes.

## Decisión de arquitectura

Unity E1 comienza desde una rama limpia basada en `main`, no desde R51 ni R52.

R51 y R52 quedan únicamente como material histórico de consulta. Se pueden estudiar sus informes, decisiones, errores y pruebas para aprender de ellos, pero E1 no importa sus módulos, no hereda sus dependencias, no reutiliza sus instaladores y no considera sus pruebas como pruebas aprobadas de E1.

La misma regla se aplica a XUnity AutoTranslator y Ultra Translator: son referencias para investigar comportamientos y problemas conocidos. E1 tendrá código, arquitectura, protocolos, diagnósticos y pruebas propios. No copiar, actualizar, empaquetar ni depender de sus ejecutables o código.

## Objetivo del usuario

El usuario selecciona un juego Unity en el Servidor, instala IA Traductora una sola vez y abre el juego normalmente. E1 prepara traducciones antes de jugar y las presenta dentro de los controles originales del juego.

El flujo requerido es:

1. Detectar e identificar el juego y su perfil Unity.
2. Comprobar si existe un perfil de integración E1 seguro y certificado.
3. Instalar el adaptador E1 y sus componentes empaquetados, con respaldo y restauración.
4. Escanear el contenido accesible antes de entrar a jugar.
5. Priorizar hasta 48 unidades elegibles y preparar ese grupo durante un máximo de 25 segundos.
6. Permitir **Jugar ahora** en cualquier momento; el resto continúa en segundo plano.
7. Mostrar traducciones ya preparadas dentro de las interfaces originales.
8. Guardar el progreso en SQLite y recuperarlo al cerrar y volver a abrir.

**No se utilizará traducción en vivo.** Si un texto no estaba en el inventario aprobado y no tiene traducción preparada, se conserva el original y se registra en el diagnóstico. No se inicia una inferencia nueva cuando el texto aparece en pantalla.

## Alcance de compatibilidad

E1 debe poder detectar y clasificar todas las versiones Unity identificables, desde las generaciones antiguas hasta las actuales. No se debe utilizar una lista cerrada de versiones recientes para descartar un juego.

El detector recopila evidencia de:

- Versión exacta de Unity, cuando esté disponible.
- Backend Mono o IL2CPP.
- Arquitectura x86, x64 o ARM64.
- Estructura del ejecutable y carpeta de datos.
- Gestores de carga existentes y sus versiones.
- Formatos de recursos y sistemas de interfaz identificados.
- Evidencias, incertidumbres y motivos de bloqueo.

**Detectar todas las versiones no equivale a certificar que todas pueden ejecutar el adaptador.** La compatibilidad se certifica por perfil: generación/runtime/arquitectura/mecanismo de carga/superficies de texto. Si un perfil todavía no pasa las pruebas, E1 lo detecta, explica el bloqueo y no modifica el juego.

La matriz inicial debe contemplar:

| Dimensión | Cobertura buscada | Regla |
|---|---|---|
| Unity | Versiones antiguas, intermedias, LTS y actuales | Detectar sin whitelist reciente |
| Runtime | Mono e IL2CPP | Adaptadores y pruebas diferenciados |
| Arquitectura | x86, x64 y ARM64 cuando corresponda | Nunca cargar binarios de arquitectura incorrecta |
| Carga | Gestores existentes y bootstrap propio E1 | No sobrescribir ni duplicar cargadores |
| Texto | uGUI, TextMeshPro, TextMesh, UI Toolkit, NGUI, IMGUI y frameworks adicionales | Cada superficie se declara compatible solo tras prueba |
| Recursos | Catálogos, escenas, prefabs, bundles, assets y formatos verificables | Los recursos desconocidos se diagnostican; no se adivinan |

No se exigirá al usuario pagar por proveedores de traducción ni instalar herramientas externas para usar E1. OPUS local será el único motor neuronal de traducción. Cualquier componente técnico de carga que E1 necesite deberá formar parte del paquete E1 o aprovechar de forma segura un cargador ya presente; nunca se pedirá al usuario instalarlo manualmente como requisito oculto.

## Arquitectura mínima de E1

E1 se organizará en componentes pequeños con contratos estables. No crear varios traductores ni duplicar OPUS o SQLite.

1. **Unity Probe:** detección, evidencia, runtime, arquitectura y diagnóstico de compatibilidad.
2. **Unity Loader:** carga del adaptador E1 para el perfil certificado, instalación reversible y restauración.
3. **Resource Inventory:** lectores previos al juego y catálogo normalizado de textos con ID estable, contexto, idioma y origen.
4. **Preparation Scheduler:** prioridades, límite de espera, reanudación y cola de trabajo.
5. **Shared Translation Core:** conexión con OPUS local y SQLite del protocolo común del Servidor, mediante contratos documentados; no copiar otro motor completo.
6. **Presentation Adapters:** adaptadores de texto específicos por framework, que consultan exclusivamente resultados ya preparados.
7. **Diagnostics and Recovery:** diagnóstico accionable, recibos, hashes, protección de partidas y restauración exacta.

Los componentes 1–4 y 6–7 son responsabilidad específica de E1. El núcleo OPUS/SQLite se integra mediante el protocolo compartido del Servidor cuando su contrato real haya sido verificado. No se inventan endpoints ni se asume que un trabajador está integrado por el mero hecho de existir un binario.

## Contrato de preparación anticipada

- Hasta 48 textos elegibles iniciales con prioridad alta.
- Resto de textos elegibles en segundo plano.
- Ventana inicial máxima de 25 segundos.
- **Jugar ahora** libera la entrada de esa sesión, pero no marca la preparación como completada.
- Si se cierra el juego antes de terminar el grupo inicial, la siguiente apertura muestra la ventana y recupera el progreso, sin repetir traducciones completadas.
- Si el grupo inicial llega a un estado terminal válido, el estado se persiste ligado a la identidad del juego, inventario y modelo. La siguiente apertura no muestra de nuevo la ventana inicial.
- El inventario general puede seguir procesándose después de completar el grupo inicial.
- Los textos rechazados se contabilizan por separado; nunca se cuentan como traducciones listas.
- Ningún texto fuera del catálogo preparado puede provocar una inferencia al aparecer en pantalla.

## Política de investigación externa

### XUnity AutoTranslator

Investigar, sin copiar código ni adoptar su modo de traducción en vivo:

- Diferencias de carga entre Mono e IL2CPP.
- Adaptación a distintos gestores de complementos.
- Descubrimiento y manipulación de componentes de texto.
- Separación entre núcleo, adaptadores de interfaz y caché.
- Conservación de etiquetas, variables, números, rich text, saltos de línea y fuentes.
- Problemas históricos de compatibilidad por versión y runtime.

### Ultra Translator / Babelith

Investigar los comportamientos observables documentados:

- Detección de perfil.
- Instalación y selección de integración.
- Preparación anticipada y caché.
- Cobertura de frameworks de texto.
- Fuentes y problemas de presentación.

Estas investigaciones generan requisitos y pruebas nuevas de E1; no incorporan código o binarios de esos proyectos.

## Tres secciones de trabajo y validación

Las secciones se ejecutan y reportan por separado. Un bloque aprobado no se repite salvo que cambie una dependencia compartida.

### Sección 1 — Detección, compatibilidad e instalación

Pruebas: corpus de versiones antiguas y actuales; Mono/IL2CPP; x86/x64/ARM64; identificación de cargadores; perfiles desconocidos; conflictos; instalación, respaldo, interrupción, reinstalación y restauración.

**Aceptación:** el juego se identifica correctamente; solo se instala un perfil certificado; la instalación es reversible y el diagnóstico explica cada bloqueo.

### Sección 2 — Inventario y preparación anticipada

Pruebas: extracción de recursos soportados; inventario normalizado; idioma y marcadores; deduplicación; prioridad de 48; ventana de 25 segundos; Jugar ahora; segundo plano; cierre/reapertura; recuperación y marcador de grupo inicial completado.

**Aceptación:** el progreso persiste; no se repiten inferencias aprobadas; el comportamiento de la ventana coincide con el flujo descrito; no se solicita traducción en vivo.

### Sección 3 — OPUS, presentación y ejecutable

Pruebas: trabajador OPUS local real; SQLite real; lectura de traducciones preparadas; primera presentación en controles originales; diálogos, opciones, menús y notificaciones por framework; formatos y fuentes; rendimiento; instalación limpia; cierre y restauración; compilación y hashes.

**Aceptación:** traducciones preparadas aparecen dentro del juego real; el paquete incluye los componentes exactos probados; los recibos identifican commit, ejecución y hashes.

Cada sección informa **APROBADO**, **FALLIDO** o **PENDIENTE**, con los escenarios concretos y el enlace a su ejecución. Las pruebas simuladas no sustituyen las pruebas con OPUS real ni la aceptación dentro de juegos reales.

## Reglas para evitar regresiones y trabajo duplicado

- No importar módulos R51/R52 a E1.
- No modificar las ramas históricas.
- No copiar la implementación de otros motores; reutilizar únicamente servicios compartidos del Servidor a través de contratos verificados.
- No incorporar proveedores externos de traducción.
- No declarar compatibilidad por detección, compilación o pruebas simuladas.
- No marcar como aprobado un perfil sin evidencia real.
- No modificar ejecutables, ensamblados, partidas o recursos originales sin respaldo y restauración probada.
- No publicar un ejecutable final mientras falte alguna puerta de aceptación.
- Mantener una sola fuente de verdad para cada contrato y una matriz visible de compatibilidad.

## Límite del repositorio público

Este repositorio público es un laboratorio de regresiones y documentación; no contiene por sí mismo los modelos privados ni la distribución completa del Servidor. Las pruebas públicas de E1 pueden validar contratos y fixtures, pero la compilación del ejecutable real debe ejecutarse en el entorno de distribución autorizado del Servidor, con sus dependencias reales y recibos verificables.

## Estado inicial

- [x] Rama limpia creada desde `main`, sin heredar la rama R51/R52.
- [x] Alcance y reglas de no reutilización documentados.
- [ ] Auditoría de contratos compartidos reales del Servidor.
- [ ] Diseño del detector E1 y corpus de versiones.
- [ ] Diseño de perfiles de carga Mono e IL2CPP.
- [ ] Implementación y pruebas de la Sección 1.
- [ ] Implementación y pruebas de la Sección 2.
- [ ] Implementación y pruebas de la Sección 3.
- [ ] Compilación y entrega del ejecutable E1.

**No se declara ninguna sección aprobada todavía.**
