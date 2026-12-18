# Motor 12: CatSystem2 (kif-scene-v2)

Este perfil recupera la vía CST/KIF que produjo traducciones nativas en la
edición x86 verificada. No usa la sustitución de cadenas in situ de
`native-string-v1`, cuyo límite de bytes dejaba frases largas en inglés.

## Flujo

1. Con el juego cerrado, selecciona el EXE principal en Servidor > CATSYSTEM2
   e instala o actualiza IA Traductora. Se admiten los dos perfiles anteriores.
   La actualización conserva su memoria SQLite, paquete propio y partidas.
2. Abre `CatSystem2 IA.exe`. Sin preguntas de preparación ni botones OPUS
   en Servidor. El lanzador verifica el catálogo, recupera las traducciones
   existentes, prioriza la escena inicial y prepara un lote inicial acotado
   (45 s de presupuesto de traducción, 8 s con KIF previo, además de verificar
   archivos e iniciar OPUS). Un indicador no modal informa del arranque.
3. Se publica el paquete KIF adicional verificado antes de iniciar el juego.
   OPUS sigue preparando escenas en segundo plano, primero las cercanas a
   la última escena leída. El motor carga las escenas más nuevas disponibles
   por su parser nativo, sin una espera de traducción por cada línea.
4. El indicador superior derecho aparece con el juego enfocado. F10 muestra
   cobertura inicial, memoria, escenas cargadas, pendientes y errores.
   No se dibuja una segunda caja de diálogo.
5. Al salir normalmente, se verifica y publica el KIF actualizado para la
   próxima sesión. En una salida anormal se conserva el KIF inicial y la
   memoria SQLite. Servidor solo instala, diagnostica, copia el diagnóstico
   y restaura.

## Verificaciones y alcance

- Solo la edición x86 cuyo ejecutable y catálogo efectivo coinciden con
  las huellas comprobadas. Los tres puntos del parser se verifican en
  memoria. Los archivos de origen no se reescriben; no se publican KIF con
  el juego abierto. Los paquetes ajenos no se sobrescriben.
- Se reconstruyen escenas completas: tablas de desplazamientos, bloques,
  controles y registros no traducibles. Las traducciones pueden ser más
  largas que la cadena inglesa, dentro de los límites CST verificados.
- El parser obtiene un buffer temporal con la escena completa y su longitud.
  El puntero del llamador y el recurso original no se modifican. El motor
  asigna y posee el resultado descomprimido, y se libera la entrada temporal
  tras el retorno. Ante una escena desconocida, resultado pendiente o firma
  no verificada, se mantiene el KIF de inicio o el texto original.
- Una escena ya cargada no se sustituye a mitad de su ejecución: las nuevas
  traducciones aparecen al cargar escenas posteriores o volver a cargarlas.
  No se promete cobertura del 100 % en la primera sesión; los controles
  desconocidos y resultados no válidos conservan el original. El texto
  sigue la normalización ASCII conservadora de la edición verificada.
- Las pruebas incluyen escenas sintéticas, traducciones más largas,
  reconstrucción, migración sin pérdida, publicación solo con juego cerrado,
  recuperación de errores OPUS, ABI y argumentos en un proceso WOW64
  suspendido. No se incluyen recursos, escenas, diálogos ni partidas del
  juego en el repositorio. La experiencia real requiere validación en el
  juego de Windows.
