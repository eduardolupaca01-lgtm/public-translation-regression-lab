# Motor 11 SoftPAL — modo experimental de lectura en vivo

El informe de una sesión con el parche de tamaño fijo registró una salida nativa
`0xC0000005`. La recuperación posterior volvió a los originales. Una salida
anormal no demuestra por sí sola qué instrucción causó el cierre, pero ya no se
considera seguro publicar parches en esta ruta de arranque.

## Ruta de juego

- La instalación deja intactos el escenario y la tabla de texto. Al migrar, un
  recibo antiguo instalado solo puede volver a originales verificados.
- El lanzador comprueba los hashes originales y no aplica ninguna traducción a
  los archivos nativos antes/durante/después de jugar. No hay lote secuencial
  ni recuperación que deshabilite OPUS al próximo lanzamiento.
- En la edición analizada, el perfil exige hashes del ejecutable y PAL.dll.
  Lee únicamente el proceso hijo; identifica el escenario por tamaño y
  cabeceras verificadas, y consulta el buffer del diálogo actual. No escribe
  memoria, no inyecta código ni invoca funciones remotas.
- El trabajador OPUS consulta SQLite, traduce el diálogo actual cuando falta
  y devuelve Unicode por IPC local. La capa independiente muestra la respuesta
  solo si corresponde al diálogo activo. F9 oculta/muestra; F10 indica las
  capturas, resultados y presentaciones por separado.
- Los recibos nativos deben permanecer en ready/0 aplicadas: no significa que
  no haya traducción en la capa. Las partidas y SQLite se preservan.
- Otras ediciones sin perfil comprobado arrancan con los archivos originales
  y un diagnóstico explícito, en vez de utilizar un parche arriesgado.

## Validación y límites

El CI prueba un grafo sintético, lectura real de memoria en un proceso hijo de
Windows, respuesta de caché del ejecutable OPUS congelado para dos diálogos en
una sesión, y la invariancia de los recursos. No se publican archivos de juegos.

El texto español es un subtítulo visual, no modificación de la interfaz
original. La captura real en el juego, posicionamiento, calidad de OPUS para
líneas nuevas, diálogos dinámicos y las opciones de elección deben verificarse
en Windows con la edición analizada. El código no certifica estabilidad de un
juego que también pueda tener errores propios. No promete traducir menús,
ventanas modales, opciones ni otras ediciones aún no verificadas.
