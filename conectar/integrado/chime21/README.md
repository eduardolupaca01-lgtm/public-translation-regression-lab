# Motor 21 — Chime CFSI IA · fase 1 / laboratorio

Base de integración: commit `e099e430130b0dbf34513f13e08c6c159745a6a7`
(Servidor 20, Unity R17, WOLF V35.1). No se reutiliza un instalador antiguo.
No se cambia NEXUS APK/Manual ni ninguno de los veinte adaptadores.

## Evidencia de la muestra privada

El RAR de once volúmenes se abrió y se enumeraron 126 entradas. Se leyeron el
ejecutable nativo x64, sus dependencias, configuraciones y el bloque principal
de 4.078.377.376 bytes sin alterar el original. Se revisaron los índices de
los otros dos paquetes por separado, sin duplicar su audio.

| Recurso | Resultado |
| --- | --- |
| 00000000.cfsi | 141 carpetas, 4.999 entradas, índice hasta 135.899 y base alineada 135.904 |
| bgm.cfsi | 43 entradas OGG |
| voice.cfsi | 36.374 entradas OGG |
| .asb | 252 cabeceras ASB verificadas; 119 eventos, 49 mapas, 27 batalla, 35 personajes, 12 comunes, 7 depuración, 2 base, 1 título |
| .mo | 3 catálogos GNU Gettext rev. 0, UTF-8, 19.672 claves por catálogo, sin entradas vacías en la muestra inglesa |
| .bft | 10 fuentes bitmap comprimidas; tablas inglesas con 988 entradas cada una y los 16 códigos españoles verificados; render pendiente |
| .dds | 3.448 imágenes, no clasificadas visualmente |

Los tres MO comparten el mismo conjunto y orden de claves. La versión inglesa
mide 3.551.460 bytes, incluye 10.388 entradas multilínea y aproximadamente
242–253 mil palabras (criterios distintos de tokenización). La reconstrucción
local de cada catálogo conservó todas las parejas clave/valor y el bloque hash
original. Se validó además con el lector GNUTranslations de Python. Se generó
en una carpeta temporal un CFSI candidato de 3.551.504 bytes con un solo MO
sin cambios, y se releyó correctamente. **No se instaló ni ejecutó el juego.**

Las tablas de las fuentes en32 y en40 tienen 988 códigos Unicode estrictamente ordenados en registros de 16 bytes; las 16 letras y signos españoles (áéíóúüñ, mayúsculas, ¿¡) aparecen en ambos. No se confirmó el dibujo ni el ajuste tipográfico en Windows.

El ejecutable contiene las firmas de AngelScript, gettext/ngettext y
`:locale/%s.mo`. Las rutas indican un resolutor de paquetes; el análisis
estático muestra montaje de archivos CFSI en el arranque y un filtro de nombre
que comienza por 0 para paquetes principales, además de montaje separado del
audio. La prioridad entre recursos duplicados no está probada en ejecución.
El catálogo parece cargarse antes de las escenas. No se afirma que un archivo
MO suelto, un paquete suplementario o una actualización en disco cambien los
textos ya cargados. Solo 308 claves largas completas se observaron directamente
como bytes contiguos en ASB; eso no mide su cobertura real (posibles cadenas
compiladas, fragmentadas o referencias indirectas). No aplicar búsqueda a ciegas
en ASB. El lanzador Electron no es el motor de juego.

## Código nuevo

- `chime_cfsi.py`: lector selectivo CFSI, lector/reconstructor MO, validación
  de límites/orden/UTF-8, control básico de marcadores y candidato de paquete
  que solo admite MO. Sin extracción de audio ni imágenes.
- `chime_inspect.go`: diagnóstico nativo sin dependencias externas de Python;
  detección PE x64 y evidencia independiente de CFSI, ASB y catálogo. No escribe
  recursos ni promete traducción.
- `menu21.py`: overlay de integración después de `integrar.overlay()` de los
  veinte motores. Reubica los 21 botones en tres columnas, Chime junto a SIGLUS,
  y conserva sus identificadores anteriores. El botón de instalación de Chime
  queda desactivado hasta comprobar el funcionamiento en Windows; tampoco desvía
  al adaptador de WOLF, JavaScript, Bakin o Unity.
- Pruebas con muestras artificiales: archivos truncados, rutas no válidas,
  solapamientos, UTF-8, controles, plural y preservación de las claves/hash.

## Validación pendiente antes de habilitar Chime CFSI IA.exe

1. En una instalación legítima cerrada de prueba, comprobar precedencia y
   resolución de un paquete suplementario o mecanismo de localización admitido,
   primero con una etiqueta de menú neutral. Restauración debe eliminar solo
   archivos propios; el CFSI original debe quedar idéntico.
2. Comprobar render real de caracteres españoles, saltos de línea, cuadros,
   anchura, nombres de hablantes y opciones, incluidos diálogos y combate.
3. Integrar OPUS local existente con memoria llave (huella de juego + idioma +
   clave original + huella del valor). Preservar claves y controles, distinguir
   nombres mediante contexto verificado, no mediante la longitud del texto.
4. Si la localización solo se carga al inicio, comprobar una vía nativa de
   actualización de gettext antes de afirmar traducción en primera aparición.
   Objetivo: arranque <=15 s, caché y prioridad de escena, nunca esperar a
   traducir todas las entradas. Medir en Windows.
5. F10 morado con contadores de captura, presentación, recursos, cola, memoria,
   rechazos con causa y campos pendientes. No confundir recursos preparados
   con reemplazos realmente observados. Ninguna caja externa de subtítulos.
6. Integrar el nuevo runtime con los veinte anteriores, verificar los hashes
   del payload base, ejecutar todas las regresiones y el recorrido Win32 de los
   21 botones. No se publica un EXE de traducción como terminado en esta fase.

Ningún activo, ejecutable, catálogo textual, música, traducción comercial o
archivo del juego original se publica en el repositorio.
