# Motor 21 — Chime CFSI · prueba de presentación V0.2

**La traducción en partida aún no está confirmada.** Esta utilidad independiente
prueba el montaje de un catálogo localizado. No es el instalador definitivo, no
integra OPUS, no traduce diálogos, no incorpora F10 y no afecta a los 20 motores
anteriores. No contiene archivos del videojuego.

## Hallazgo estático específico de la muestra analizada

El ejecutable x64 examinado (huella SHA-256 fijada en el código) enumera archivos
de extensión CFSI cuyo nombre base comienza por `0`. Su lista se ordena
ascendentemente con comparación lexicográfica antes del montaje. En el lector
de archivos de cada carpeta, la inserción utiliza una búsqueda lower_bound; si
ya hay una entrada de nombre igual, retorna sin reemplazar el descriptor.
Por tanto, el candidato `0.cfsi` debe preceder a `00000000.cfsi` y aportar
solo `locale/en.mo`. Esto es evidencia estática, no una observación del juego
en funcionamiento, y no autoriza otros ejecutables/versiones.

## Comprobación privada sobre el archivo real

- 19.672 claves del catálogo inglés.
- 12 valores genéricos sustituidos exactamente (menús).
- 19.660 valores de catálogo conservados.
- 4.998 otros recursos del CFSI principal siguen apuntando al paquete original
  en el modelo de resolución observado.
- Paquete candidato: 3.551.584 bytes (3,39 MiB).
- Lectura del catálogo reconstruido independiente con GNUTranslations de Python:
  correcta; claves, encabezado, valores ajenos y tabla hash intactos.
- No se guarda ni se publica aquí el paquete candidato ni otro recurso del juego.
  `local_probe.py` permite reproducir el test con un archivo privado.

## Prueba en Windows

1. Cerrar el juego y su lanzador; ejecutar `Chime CFSI Prueba.exe`.
2. Seleccionar `ReZERO-TPT.exe` de la instalación legítima correspondiente a la
   versión analizada. Confirmar creación. La herramienta acepta únicamente la
   huella de esa versión, sin otros paquetes CFSI numerados y sin sobrescribir
   un `0.cfsi` ajeno. Requiere un volumen que admita enlaces duros (por ejemplo
   NTFS), usados solo para la publicación atómica del nuevo paquete.
3. Abrir el juego con su mecanismo habitual, en idioma inglés. Buscar
   etiquetas como _Opciones_, _Guardar_, _Cargar_, _Atrás_ o _Menú IA_.
   No se espera que todo el menú o los diálogos aparezcan traducidos todavía.
4. Enviar captura o mensaje de error. Cerrar juego y lanzador; volver a abrir
   la utilidad, seleccionar el mismo EXE y aceptar retirar la prueba.
   Solo se retira el paquete si su contenido coincide exactamente con el generado.

La prueba no inicia por sí sola ningún ejecutable del juego ni altera sus
archivos originales, ajustes, guardados, DRM o fuentes. La instalación completa
permanece deshabilitada, pendiente de verificar el resultado visual. No se
deben probar ejecutables no confiables ni deshabilitar la protección de Windows.
