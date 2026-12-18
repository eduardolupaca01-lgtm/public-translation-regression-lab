# Motor 13: QLIE (literal-quotes-v3)

La edición inglesa aportada de Walkure Romanze se identifica por su ejecutable
PE32 y el archivo `GameData/data10.pack` (FilePackVer1.0, 500 entradas incluidas
499 escenas de diálogo). El paquete base data0 tiene FilePackVer3.0. El detector
acepta la familia QLIE pero solo instala con ambos hashes exactos de la edición
analizada. No se distribuye ningún archivo del juego ni texto extraído.

El instalador agrega únicamente `QLIE IA.exe`, su recibo y el motor OPUS local;
el botón QLIE queda debajo de CatSystem2. El ejecutable original sigue siendo
utilizable sin traducción. El lanzamiento normal no espera la carga de OPUS.
Se valida el modelo de forma independiente en segundo plano. La memoria SQLite
de QLIE se conserva entre sesiones. El worker lee la tabla de escenarios inglesa
y prioriza la ruta común, y luego el diálogo actual y los 120 siguientes.
La versión no reescribe ni desempaqueta en disco los PACK originales.

La ruta de texto nativo se restringe a la firma de dibujo x86 localizada
estáticamente (EDX, Delphi AnsiString), retornos verificados y descriptor de
mensaje. La respuesta se obtiene de un buzón privado sin esperar a OPUS. Se
sustituye únicamente el puntero del argumento; los nuevos buffers tienen
cabecera de cadena literal Delphi y permanecen válidos durante la sesión.
Controles de formato y bytes desconocidos se conservan. El contrato CP932 del
juego requiere inicialmente texto español ASCII sin tildes para evitar glifos
inválidos; no se modifican fuentes. F10 muestra contadores, no diálogos. El panel ampliado calcula el tamaño
con la fuente real del dibujo, sin mantener un rectángulo fijo de 540×190.
El trabajador admite lotes de hasta seis segmentos (límite real de
NeuralOPUS). Los errores se clasifican por fase y conservan las solicitudes
pendientes, con espera progresiva de hasta 20 segundos. La prueba del
ejecutable OPUS congelado usa ocho frases neutrales y valida publicación IPC
y recuperación persistente de la memoria en una segunda sesión. 
   
La revisión physical-lines-v2 corrige un desajuste entre catálogos de
párrafos completos y la llamada nativa, que recibe líneas físicas separadas.
El lector conserva ambos niveles: el mismo resultado OPUS completo se divide
en límites de palabra, sin truncar ni duplicar, y se publica con las claves
exactas de cada línea. Si una línea se repite en varios párrafos, una pareja
adyacente inequívoca identifica su contexto; si no se verifica esa pareja,
se traduce el fragmento de modo independiente. Los buzones por clave y
contexto evitan perder capturas de líneas consecutivas. Se conserva la
memoria v2 y el recibo de instalación para actualizar sin borrar traducciones.
Los contadores distinguen líneas preparadas, contextos, solicitudes y
rechazos de formato. La prueba congelada ahora también exige reconstrucción
de un párrafo de dos líneas y recepción de las dos solicitudes simultáneas.

La revisión literal-quotes-v3 admite las llaves de énfasis visibles de la
edición inglesa: ambos lectores las convierten a comillas simples ASCII,
incluso cuando la apertura o cierre se encuentra al principio o final de
una línea física. El lector no interrumpe el párrafo si la segunda línea
comienza con una llave. Las etiquetas nativas permitidas se conservan, y
controles desconocidos de corchetes, rutas y demás sintaxis siguen excluidos.
Si OPUS rechaza una cita, se prueba primero una variante con comillas
normales y después el contenido sin el énfasis, solo para el segmento
rechazado. La clave canónica, las validaciones y la memoria existente
permanecen. Una palabra idéntica válida se conserva sin contabilizarla
como error de formato; las citas y las conservaciones se muestran en F10.
Los barridos de memoria se limitan por tanda para volver a atender nuevas
solicitudes aun cuando se dispone de miles de traducciones previas.
Las pruebas neutrales verifican citas en línea única, citas que cruzan
líneas, una segunda línea que empieza con llave, controles excluidos,
y publicación contextual. El probe congelado incluye una cita de dos
líneas en sesiones con y sin memoria previa.

El perfil necesita una prueba con el juego real. Las pruebas del repositorio
usan archivos y procesos sintéticos, sin contenido de terceros. La primera
línea puede permanecer en inglés si OPUS todavía no terminó o si el descriptor
no se reconoce, sin bloquear la partida. No se promete cobertura completa de
todas las ediciones QLIE ni de recursos gráficos/UI.

Referencia del formato: GARbro, morkt, MIT,
ArcFormats/Qlie/Encryption.cs. Rutina QLIE1 de dibujo documentada en
LunaHook/engine32/QLIE.cpp; las direcciones y bytes del perfil son de la
inspección independiente del ejecutable aportado.
