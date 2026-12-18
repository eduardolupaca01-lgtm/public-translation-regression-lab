# Motor 14: MAGES. / SC3 (perfil mages-sc3-native-v1)

Perfil inicial para la edición inglesa de STEINS;GATE HD analizada, con el
parche CoZ 2.1 ya instalado. No se admiten otras ediciones por similitud
de nombres: se validan SHA-256 de Game.exe, Launcher.exe, los dos MPK de scripts y el DLL
existente. No se distribuye contenido del juego ni se instala el parche
inglés. El instalador solo crea los componentes propios y su recibo.

## Uso
1. Cerrar el juego y el launcher; seleccionar `Launcher.exe` o `Game.exe` en MAGES, debajo de QLIE.
2. Instalar o actualizar IA Traductora y abrir `MAGES IA.exe`.
3. Se abre el **Launcher.exe original** (CoZ 2.1); el usuario ajusta sus opciones y pulsa **Start Game**. OPUS local se inicia en segundo plano al abrir este launcher. La IA identifica por ascendencia, identidad del archivo, instante de creación y SHA el proceso Game.exe que el launcher crea. Se espera a que el juego muestre su propia ventana antes de conectar la traducción nativa. No se ejecuta Game.exe directamente ni se imitan sus argumentos o comprobaciones.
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

Revisión original-launcher-normal-v4: el launcher se ejecuta normalmente, sin DEBUG_PROCESS ni suspensión. No se depura el launcher. El observador identifica el Game.exe nuevo aunque su padre termine, y espera una ventana de juego visible y estable. La conexión nativa se intenta una sola vez sobre el juego ya abierto, únicamente si la firma SC3 (o su salto hacia el DLL CoZ verificado) es reconocida. Si la conexión no está disponible, se conserva el juego tal como se abrió y se registra el motivo; nunca se intenta evadir controles del ejecutable. Cerrar el launcher sin pulsar Start Game finaliza normalmente.

La revisión v4 reconoce el aviso estándar MSVC de nombre de hilo
(0x406D1388) de primera oportunidad con cuatro parámetros x86 válidos.
Se confirma como un aviso de depuración, no como fallo de ejecución.
No se ocultan otras excepciones ni se omiten comprobaciones del juego.
El diagnóstico registra los avisos atendidos, excepciones no atendidas,
última oportunidad y salida anormal. El nombre y la dirección del hilo
no se guardan.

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
menú y paquete. La prueba Windows usa un launcher neutro que crea un hijo detached y se cierra. Ambos comprueban que no están bajo depuración al iniciar; se verifica el inicio normal, identidad del hijo, espera de disponibilidad, cierre prematuro, cancelación y rechazo de otro EXE con el mismo nombre. Se requiere prueba en Windows con la copia verificada
para confirmar que el retorno nativo y el renderizado real funcionan;
el análisis estático de archivos no sustituye esa prueba. Se añade un proceso de prueba x86 neutro que emite el aviso real de nombre de hilo después de la conexión, exige que continúe hasta cerrar con código cero y comprueba que avisos malformados y excepciones reales no se silencien.

## Revisión story-priority-v5
Se conserva íntegro el método de arranque v4 y la validación nativa SC3.
Los accesos a cadenas por el juego pueden ser precargas, no necesariamente
diálogo visible. TIPS, correo y adjuntos ya no desplazan al capítulo activo:
las peticiones de historia conservan su orden de captura, y se adelantan
hasta 24 entradas de la escena. Una tanda de auxiliares solicitados recibe
turno cada cinco tandas de historia; al agotarse la historia se procesan
también los demás auxiliares. La lectura de SQLite y la publicación de todas
las cadenas reutilizables se hacen antes de cargar el modelo, sin esperar a
que termine una traducción nueva. No se borra la memoria existente.

Los errores de inferencia por lote se aíslan y las respuestas válidas se
conservan incluso si falla una escritura de memoria. Un texto que falla
repetidamente conserva el original y puede volver a intentarse en otra
sesión. Las métricas distinguen cadenas de historia, auxiliares, recuperación
de caché, capturas con traducción lista, errores de inferencia, caché e IPC.
Una cadena lista no equivale a una sustitución nativa: la próxima lectura
verificada del juego debe consumirla. La primera sesión con caché fría
puede seguir mostrando texto original mientras OPUS trabaja; no hay espera
obligatoria ni modificación de los archivos del juego.
