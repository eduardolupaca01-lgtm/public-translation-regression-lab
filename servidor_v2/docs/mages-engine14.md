# Motor 14: MAGES. / SC3 (perfil mages-sc3-native-v1)

Perfil inicial para la edición inglesa de STEINS;GATE HD analizada, con el
parche CoZ 2.1 ya instalado. No se admiten otras ediciones por similitud
de nombres: se validan SHA-256 de Game.exe, Launcher.exe, los dos MPK de scripts y el DLL
existente. No se distribuye contenido del juego ni se instala el parche
inglés. El instalador solo crea los componentes propios y su recibo.

## Uso
1. Cerrar el juego y el launcher; seleccionar `Launcher.exe` o `Game.exe` en MAGES, debajo de QLIE.
2. Instalar o actualizar IA Traductora y abrir `MAGES IA.exe`.
3. Se abre el **Launcher.exe original** (CoZ 2.1); el usuario ajusta sus opciones y pulsa **Start Game**. OPUS local se inicia en segundo plano al abrir este launcher. La IA identifica por archivo y SHA el proceso Game.exe que el launcher crea. No se ejecuta Game.exe directamente ni se imitan sus argumentos o comprobaciones.
4. F10 alterna el panel compacto de diagnóstico. Si no hay traducción
   válida aún, el diálogo original sigue apareciendo.
5. Copiar diagnóstico desde el Servidor después de probar.

## Formato y seguridad del perfil
MPK v2 contiene SC3 con tabla de punteros LE y cadenas de índices de
glifos de dos bytes, comandos de longitud fija/expresiones y FF terminal.
La tabla de glifos latinos se deriva de los rangos SC3 publicados en
https://github.com/CommitteeOfZero/sc3tools (recursos sghd).
Los comandos, sus argumentos y nombres de hablantes se conservan
exactamente. Se verificaron 34 054 cadenas candidatas de 179 scripts
incluidos los mensajes y TIPS. Se excluyen recursos internos, nombres
de archivos y comandos; no se prometen traducciones de imágenes o menús.
La fuente nativa no ofrece todos los caracteres del español: el perfil
inicial translitera únicamente los acentos que no puede representar.

La supervisión usa DEBUG_PROCESS y conserva el proceso hijo aunque el launcher original se cierre. Los procesos ajenos al Game.exe verificado no reciben breakpoints ni sustituciones. Cerrar el launcher sin pulsar Start Game finaliza normalmente.

El lanzador utiliza los puntos de interrupción de hardware WOW64 en
la rutina de obtención SC3 y su retorno verificado, sobre la base real
del módulo. Comprueba identidad del archivo/entrada, argumentos,
dirección de retorno y bytes exactos antes de sustituir un puntero
a texto de datos propio. No modifica código ni archivos originales,
ni desactiva o sustituye el parche existente. Memoria propia inmutable
acotada a 64 MiB y liberada con el proceso. Cuando el contexto,
firma o texto no coincide, conserva el original.

El worker recibe referencias por ID de archivo/entrada y hash, no
texto de captura indiscriminada. Prioriza la escena activa, prepara el
prólogo y demás escenas en paralelo; la memoria SQLite sobrevive a
sesiones. Los resultados se publican por cadena completa y se validan
antes del uso nativo. La cola no bloquea la ejecución por inferencia.

## Verificación
Pruebas sin recursos del juego: límites MPK, SC3, glifos, comandos,
hablantes, cola, inferencia simulada, reapertura SQLite/OPUS real en CI,
menú y paquete. La prueba Windows usa un launcher neutro que crea un hijo detached y se cierra, comprobando identidad, continuidad del hijo y cierre sin iniciar. Se requiere prueba en Windows con la copia verificada
para confirmar que el retorno nativo y el renderizado real funcionan;
el análisis estático de archivos no sustituye esa prueba.
