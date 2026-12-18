# Motor 12: CatSystem2 (kif-scene-v3)

Este perfil conserva el CST/KIF verificado de la versión anterior y añade
una consulta de registros de diálogo para escenas ya cargadas. No usa una
capa de subtítulos ni la escritura de traducciones en el buffer original.

## Flujo

1. Con el juego cerrado, instala o actualiza IA Traductora en Servidor >
   CATSYSTEM2. Se conservan la memoria SQLite, el KIF propio y las partidas.
   Se admiten los tres perfiles anteriores.
2. Abre `CatSystem2 IA.exe`. Tras comprobar la integridad de la instalación,
   se crea el proceso del juego original y se inicia OPUS de forma
   independiente. No se espera la preparación de OPUS, no aparece un
   aviso de preparación y no se bloquea el menú principal.
3. El trabajador lee las escenas y la memoria en segundo plano. Prioriza
   el inicio y, cuando se detecta actividad, el registro actual y los
   siguientes 120 diálogos. Luego sigue recorriendo el catálogo.
4. El juego puede cargar escenas CST completas ya disponibles y consultar
   nuevas traducciones dentro de una escena previamente cargada. El indicador
   se muestra únicamente sobre el juego enfocado. F10 detalla los registros
   disponibles, consultas, traducciones nativas y pendientes.
5. El KIF anterior se mantiene intacto durante todo el juego. Al salir
   normalmente, se verifica y publica el nuevo KIF para la próxima sesión.
   Una salida anormal conserva el KIF anterior y la memoria SQLite. Servidor
   solo instala, diagnostica, copia el diagnóstico y restaura.

## Verificaciones y alcance

- Solo la edición x86 cuyo ejecutable y catálogo efectivo coinciden con
  las huellas comprobadas. Se verifican las firmas del parser, el retorno
  de la consulta de diálogo y cuatro consumidores de texto. No se modifican
  archivos originales ni paquetes ajenos.
- Se reconstruyen escenas completas preservando tablas, controles y
  registros no traducibles. Las traducciones pueden superar la longitud
  de la cadena original, dentro del límite CST de 1.024 bytes.
- En el retorno de consulta se cotejan el tipo del registro, su posición,
  la tabla de offsets, la identidad de la escena y el hash del texto
  original. Solo un resultado completo validado puede sustituir EAX por
  un puntero a texto de propiedad del lanzador, conservado e inmutable hasta
  el cierre del proceso. No se modifican los punteros de la escena ni su
  memoria original. Los consumidores verificados copian el texto y siguen
  usando el mecanismo nativo del juego.
- No se espera por OPUS en ninguna consulta. Una línea aún no disponible
  puede seguir en inglés hasta la siguiente consulta o carga; no se
  promete que 66.000 diálogos puedan traducirse durante unos segundos en
  el menú. Las instrucciones desconocidas y resultados no válidos quedan
  intactos. Se mantiene la normalización ASCII conservadora.
- Pruebas neutrales con KIF, tabla de posiciones, traducción posterior
  a la carga, migración, arranque sin dependencia de OPUS, publicación
  al cerrar, destino remoto WOW64 y conservación de registros no
  traducibles. El juego real no se incluye en GitHub ni en CI.
