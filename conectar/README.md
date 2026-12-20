# Servidor y Conectar · prueba local con 20 perfiles

Se distribuyen dos archivos cifrados en GitHub Actions, uno para Windows y otro para Android. El Servidor instala y diagnostica. Una vez instalado el juego se puede cerrar el Servidor. Conectar contiene una adaptación de Winlator para ejecutar el lanzador en el propio teléfono. La modalidad local sustituye al ensayo anterior de transmisión por red. Las fuentes de ese ensayo siguen en el historial y las carpetas de referencia. Esta compilación no genera Conectar-PC, no solicita un QR y no usa una cuenta remota.

## Instalación en una copia de prueba

1. En Windows x64 extrae el ZIP de Actions y después **Servidor.7z** con la contraseña configurada. Abre **Servidor.exe**. Los nombres de las acciones de RPG y sus opciones de copias se conservan.
2. Elige el motor que corresponde, selecciona el EXE original con el juego cerrado y usa la acción de instalación. Si el registro dice que el archivo de entrada ya existe, el instalador lo conserva. Usa **Estado / Diagnóstico** y **Copiar diagnóstico** para revisar el resultado antes de jugar. El estado de instalación no acredita una sesión de traducción.
3. Prueba el lanzador de la tabla con el Servidor cerrado. En WEB y en los perfiles RPG que crean copias, trabaja en la carpeta resultante. No mezcles el original y dos versiones en un mismo archivo.
4. Exporta una copia de tus partidas. Cierra el juego y comprime la **carpeta completa con el nombre del título**, su IA.exe, el EXE original cuando corresponda, sus datos y los recursos de IA. Conserva archivos ocultos y directorios. Usa ZIP o RAR sin contraseña. No incluyas archivos personales, claves de distribución ni juegos ajenos. Una instalación con rutas absolutas o licencias vinculadas al equipo podría requerir otra preparación.
5. En el teléfono, extrae el ZIP de Actions y después **Conectar.7z**. Instala **Conectar.apk**. El APK es de prueba. Se identifica como pe.conectar.local y tiene un certificado de desarrollo. No desinstales una versión con datos sin exportar antes las partidas. La distribución estable requiere conservar una clave de firma propia en un almacén protegido.
6. En **Importar ZIP o RAR**, elige el archivo. Para un RAR dividido selecciona todas las partes numeradas en la misma operación. Espera la validación y pulsa el nombre del IA.exe. Confirma solo juegos propios o de fuentes de confianza. La firma PE y el nombre de archivo identifican un formato, no garantizan la seguridad del juego.
7. En Android ARM64 se prepara un entorno de Windows por copia. En el menú lateral del juego están los controles de entrada, el teclado y las acciones F10 y F9. Algunas ventanas a pantalla completa, tecnologías gráficas, motores y versiones de .NET o WebView2 podrían ser incompatibles. El estado «Inicio solicitado» no indica que OPUS esté conectado.

## Qué se ejecuta

| N.º | Motor | Entrada del juego | Comportamiento |
|---|---|---|---|
| 01 | Ren’Py | RenPy IA.exe | Arranque ordinario o perfil clásico con los archivos propios verificados |
| 02 | RPG Maker | RPG IA.exe | EXE de la instalación o de la copia aprobada por su subperfil, incluidos XP, VX Ace y las rutas MV/MZ |
| 03 | WEB | Jugar-IA.exe | Anfitrión de la copia de WEB |
| 04 | Godot | Godot IA.exe | EXE con el complemento o arranque anterior verificado de 1.x y 2.x. Un proyecto sin EXE requiere una exportación para Windows |
| 05 | Unity | Unity IA.exe | EXE con el perfil que admite el instalador existente |
| 06 | Flash | Flash IA.exe | Lanzador existente |
| 07 | SRPG Studio | SRPG IA.exe | Ruta LIVE existente |
| 08 | SIGLUS | SIGLUS IA.exe | Proceso de traducción dedicado |
| 09 | Visual Novel Maker | Visual Novel IA.exe | Puente propio |
| 10 | BGI | BGI IA.exe | Adaptador de dibujo existente |
| 11 | SoftPAL | SoftPAL IA.exe | Adaptador existente |
| 12 | CatSystem2 | CatSystem2 IA.exe | Adaptador existente |
| 13 | QLIE | QLIE IA.exe | Adaptador existente |
| 14 | MAGES | MAGES IA.exe | Conserva la secuencia del lanzador del proveedor |
| 15 | RealLive | REALLIVE IA.exe | Adaptador existente |
| 16 | Tyrano | TYRANO IA.exe | Anfitrión y datos privados del perfil |
| 17 | NeXAS | NeXAS IA.exe | Perfil 1.05 del paquete de referencia |
| 18 | WOLF RPG Editor | WOLF RPG IA.exe | Mapas y eventos comunes sueltos con estructura reconocida |
| 19 | RPG Developer Bakin | RPG Bakin IA.exe | Catálogo vivo en la edición reconocida y adaptador de eventos C# en proyectos compatibles |
| 20 | JavaScript | JavaScript IA.exe | NW.js con manifiesto abierto y tablas JSON de idioma compatibles |

Conectar compara los nombres sin distinguir mayúsculas, verifica la cabecera PE y exige una sola entrada reconocida por archivo. Las versiones antiguas con nombres distintos pueden requerir una instalación nueva sobre una copia limpia. Seleccionar el perfil equivocado puede impedir el inicio. Esta lista describe el contrato de entrada y no certifica que los 20 motores funcionen en Android.

## Traducción y diagnóstico

- Los motores existentes conservan los recursos de la [compilación de referencia](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/50458357554). El instalador se recompila en una copia temporal. La compilación comprueba el archivo y el EXE de referencia, el catálogo Unity, cada entrada del manifiesto y la huella del bloque de recursos anexado.
- Los modelos OPUS EN→ES y JA→ES son comunes. El trabajador de 16 motores emplea CTranslate2 4.6.0. SIGLUS tiene un trabajador dedicado con 4.8.3. Los modos de extracción, segmentación de frases, comillas y presentación cambian por adaptador. No se intercambiaron modelos ni se extendió una regla global.

### Prueba nativa v3.9 en Windows

En los tres perfiles nuevos se ha retirado el lector por imagen y toda caja de traducción. F10 abre y cierra las estadísticas. El panel empieza contraído y deja visible el indicador IA Traductora | motor | F10. No incluye fragmentos del guion y no usa F9. El perfil interno lectura2 y el formato del recibo se mantienen para reconocer los lanzadores ya instalados. Los informes de esta revisión se identifican por nativo-v3.8.

Selecciona el EXE original con el juego cerrado. Una actualización válida respalda los recursos anteriores en IA Traductora/.local/anterior-… . La instalación realiza la primera preparación. Al abrir el IA.exe, OPUS continúa en segundo plano y guarda resultados por copia en SQLite. Una escena cargada antes de recibir la traducción puede conservar el texto original hasta la siguiente carga.

- **WOLF** usa una copia privada y valida archivos completos antes y después de cambiar literales en mensajes y elecciones. No admite paquetes .wolf cerrados. En juegos con codificación japonesa antigua algunos acentos se simplifican para evitar caracteres no representables.
- **Bakin v3.5** reconoce la edición por las huellas del lanzador, reproductor, motor, biblioteca y configuración. Usa el juego instalado sin duplicar el paquete. Activa el administrador CLR mediante la configuración específica del reproductor y una referencia temporal de sesión, sin depender de las variables que herede del lanzador. Conserva un registro de recuperación y restaura los bytes de configuración al confirmar el arranque; retira los archivos propios al salir. No modifica ejecutables, paquetes ni comandos en disco. La tarea en el ciclo de actualización de GameMain consulta el catálogo cargado, prioriza mensajes y elecciones de escenas activas y aplica traducciones al mismo campo únicamente si coincide con el literal original. El glosario inicial sigue disponible, pero no cuenta como conexión. Si hay una copia privada anterior, compara cada archivo con su original antes de retirar duplicados; conserva los que difieren en Bakin/respaldo-recuperable, sin sobrescribir las partidas del juego original. Retira también trabajadores históricos y pesos duplicados con recibos verificados. La revisión v3.4 comprueba si la tarea sigue registrada en TaskManager y la repone después de DoReset/Clear incluso si GameMain no cambia. La prueba neutral borra la tarea tres veces durante tres escenas. Se informa el progreso parcial de lectura y la cantidad de reconexiones. Bakin escribe directamente en la carpeta final con un marcador de reanudación verificado y reutiliza los modelos completos; al actualizar, conserva solo el trabajador, el recibo y el lanzador previos hasta la confirmación. La paleta morada se aplica a las veinte pantallas de Servidor y al panel F10 de los tres adaptadores nuevos. Los recursos empaquetados de los diecisiete anteriores se conservan íntegros; sus indicadores requieren una compilación visual independiente. La confirmación dentro del juego real continúa pendiente.
- **Diagnóstico de Bakin** distingue arranque CLR, conexión a catálogo, scripts consultados, memoria, textos y opciones sustituidos. F10 contraído se ajusta al ancho del texto. Si ocurre una interrupción, se revisa el diario de activación antes de iniciar una sesión nueva; cualquier archivo modificado externamente queda protegido.
- **JavaScript** reconoce literales de diálogo y opción en recursos JSON externos. El adaptador de NW.js para package.json local utiliza el elemento de texto existente y descarta respuestas desfasadas. Excluye código, entradas, campos de nombre y opciones HTML que usen el texto como valor. ASAR, package.nw cerrados y texto de Canvas o imágenes carecen de adaptador de dibujo en esta prueba.

WOLF y JavaScript pueden ocupar el tamaño completo del juego otra vez. La copia se ubica en IA Traductora/.local/WOLF/juego o IA Traductora/.local/JavaScript/juego. Conserva esas carpetas antes de actualizar o retirar la prueba. Las partidas guardadas allí no se sincronizan automáticamente con el directorio inicial. Una actualización del juego requiere una nueva copia limpia. El guardado en AppData puede ser compartido por el juego y la copia. Esta prueba no certifica importación ni recuperación de esas nuevas partidas en Android.

### Interpretación del diagnóstico

| Registro | Qué comprueba |
|---|---|
| SESION | Estado, proceso, ventana y salida |
| WORKER | Archivos, entradas, pendientes, omisiones y motivos |
| OPUS | Inferencias aceptadas, diccionario, rechazos y memoria |
| LIVE | Cambios en recursos verificados por relectura, confirmaciones del adaptador y F10 |

Los recursos preparados no cuentan como confirmaciones en el motor. Una confirmación del adaptador tampoco garantiza que el jugador visitara esa escena. La prueba automática utiliza un contrato de eventos simulado y recursos neutrales, sin ejecutar juegos de usuarios.

## Partidas y recuperación

Guarda desde el menú del juego y sal de la sesión antes de usar **Partidas y diagnóstico**. El botón **Exportar partidas** guarda un ZIP con un manifiesto y huellas SHA-256 de las partidas reconocidas. El ZIP de partidas contiene datos personales sin contraseña. Guárdalo en un lugar privado.

Importa la nueva copia como otro juego y haz un primer guardado para que se creen las carpetas necesarias. Usa **Importar partidas de otra versión** solo si el título y el formato son compatibles. Se comprueban motor, nombre normalizado, rutas, límites y huellas. Dos ediciones con el mismo nombre pueden usar formatos diferentes. Conserva la primera copia hasta cargar el guardado y comprobar el progreso. **Recuperar respaldo previo** repone los archivos anteriores de la última copia automática disponible.

Se cubren algunos archivos de guardado bajo la carpeta del juego, como game/saves, save, www/save y SAVEDATA. Las partidas de AppData, del registro, de un perfil WebView, de la nube o con formatos ajenos a la lista de extensiones pueden quedar en el dispositivo. Una exportación parcial no garantiza que se hayan rescatado todos los datos. No retires una copia sin comprobar el respaldo.

En Conectar 0.2.3 se comprueba el recibo interno donde existe. En Ren’Py, RPG, Godot, Unity y los tres perfiles nuevos se contrasta el EXE original con la huella que registró el instalador. En los tres nuevos se comprueban también la huella del lector y la presencia de los recursos de cada idioma. Es una comprobación de integridad de la copia, no una certificación del origen de los ejecutables. Los 13 lanzadores anteriores conservan su detección de nombre y cabecera.

El respaldo previo se actualiza después de validar y aplicar la importación de partidas. Se prueban el rechazo de copias de otro juego, la recuperación y la extracción de un archivo repartido entre dos volúmenes RAR de prueba sin compresión. Una prueba con estos dos volúmenes no garantiza compatibilidad con todos los RAR.

Desde Conectar 0.2.2 se reconocen también Save/System.sav para WOLF y la numeración de volúmenes con sufijos de copia. Copiar diagnóstico muestra contadores locales de la revisión v2, separados por copia.

En Windows usa la restauración propia del motor donde exista. En Windows v3, guarda por separado la carpeta juego de la copia privada antes de retirar cualquier perfil. Para retirar la revisión aparta únicamente el IA.exe creado, su recibo .ia-…-install-v2 y su subcarpeta específica en IA Traductora/.local. Conserva las carpetas compartidas y los respaldos. El servidor de prueba no reescribe los archivos de esos tres juegos. En caso de duda conserva la copia original de todo el directorio.

## Pruebas y distribución

La contraseña de cada 7z procede del secreto EDUARDO_RPG_SOURCE_TOKEN. Este nombre identifica una configuración de Actions. No se incorpora su valor al código, al APK ni al juego. La autorización actual cubre la rama de pruebas y sus artefactos temporales. No hay una publicación estable.

- [Integración del Servidor](integrado/integrar.py) y [pruebas del paquete](integrado/verificar_test.go).
- [Integración de Conectar](movil/integrar.py), [lector y partidas](movil/Archivos.java) y [pruebas Android](qa/LocalTest.java).
- [Flujo reproducible](../.github/workflows/conectar-piloto.yml). Para reproducirlo se necesita acceso al artefacto de referencia y a la contraseña ya configurada.
- [Winlator 11.3 y licencia LGPL 2.1](https://github.com/brunodev85/winlator-app/tree/dce5d3f6486ad36981ec0d74e780f99e5a0a4530). La adaptación de Winlator está en movil y se distribuye bajo la misma licencia. Incluye componentes de terceros como Wine, Box64, Mesa y DXVK con sus propias licencias. [libarchive para Android](https://github.com/zhanghai/libarchive-android/tree/v1.1.6).
- Referencias de formato y lectura [NW.js](https://docs.nwjs.io/For%20Users/Package%20and%20Distribute/), [Phaser](https://docs.phaser.io/phaser/concepts/loader/cache), [Bakin](https://rpgbakin.com/en/products/localization-toolkit/) y [API de eventos](https://rpgbakin.com/csreference/doc/en/index.html).


Bakin v3.5 amplía los literales de pantalla con TELOP y SPTEXT, MenuSettings.MenuItem.text y las entradas visuales explícitas del glosario. Se usa un segmentador específico para el formato del motor que conserva placas de nombre, parámetros, variables y escapes. Se contabilizan menús, glosario, campos descartados, respuestas no aplicadas y refrescos de etiquetas estáticas abiertas. El caché de diálogos de la revisión anterior se reutiliza. No se cambian imágenes, claves, código, variables ni paquetes. WOLF y JavaScript mantienen sus filtros originales.

Bakin v3.6 diferencia un catálogo actualizado de las copias de presentación ya abiertas. Lee LayoutMenuController, GameContent.MessageEntry/ChoicesString y los TextPanel del layout visible, incluida la confirmación de salida. Solicitudes de texto presentado por delante de la cola de menús. Preserva IDs, tiempos, resultado y orden de opciones y comandos; mide texto llano mediante el ajuste nativo cuando está disponible. Las imágenes y los tramos con formato o geometría no verificable quedan intactos. Nuevas métricas visible_dialogues, visible_choices, visible_labels, visible_fit y visible_observed.

Bakin v3.7 anticipa desde el cursor actual de los corredores activos: hasta 48 comandos de texto dentro de los próximos 768 comandos, con renovación al avanzar. Prioriza memoria y solicitudes de pantalla o del evento activo antes de la cola general. Consume las respuestas durante la lectura del catálogo para disponer de ellas en la vista; conserva la validación de referencias compartidas antes de escribir atributos de comandos. Para una página homogénea sin controles permite actualizar texto durante el revelado, distribuyendo su duración original con ajuste nativo sin cambiar el reloj, IDs ni lógica de elección. Incluye campos description de Cast, Item y Skill y párrafos de renderizado especial sin entradas de usuario, preservando color cuando hay un único tramo. Las texturas, formatos complejos y geometrías no comprobadas siguen sin traducción garantizada. Diagnóstico: ahead_requests, ahead_applied, deferred_commands, description_fields, description_applied, visible_early.

Bakin v3.8 añade una ruta de presentación anterior al parser: en la edición cuyo ejecutable y bibliotecas ya se reconocen por huella, usa Lib.Harmony 2.3.3 (MIT, redistribuida con licencia) solo dentro del proceso del reproductor. ReadMessage recibe la traducción antes de crear páginas y ShowChoices recibe una copia traducida del conjunto de etiquetas antes de calcular tamaños y construir las filas. No modifica ramas, índices, opciones habilitadas, variables ni binarios. La confirmación de salida tiene su propio ciclo; se atiende también ahí aunque se suspenda TaskManager. El comienzo de ScriptRunner.Run sirve para priorizar próximos comandos, y una cola de solicitudes separada evita esperar detrás del catálogo. Antes de arrancar se exporta temporalmente un índice de las claves SQLite existentes, sin copiar el juego ni escribir en la memoria original. Los fallos de caché nuevos tienen espera máxima por lote (1,8 s mensaje; 2,2 s opciones); si se agota, conserva el original y continúa. Los textos complejos, rechazados o contenidos en imágenes no tienen cobertura garantizada. F10 y el diagnóstico incluyen contadores de pre_dialogues, pre_choices, pre_ui, pre_misses, pre_timeouts, startup_cache, pre_cache_hits, pre_runs y presentation_hooks.

**Bakin v3.9 (Windows).** La revisión 3.8 solo habilitaba la activación CLR para el reproductor 2.6.0.4. El perfil 2.7.0.4 x64 conserva las firmas de `MessageReader.ReadMessage`, `LayoutMenuController.ShowChoices`, `ScriptRunner.Run`, `TaskManager` y `AskExitView`; se ha verificado por metadata/IL con los archivos originales suministrados. Se amplía la lista cerrada de perfiles a ambas combinaciones de lanzador, reproductor, paquete del reproductor, motor y biblioteca común, y se mantiene la validación transaccional de configuración. No se incluyen binarios, imágenes ni guiones de los juegos. El diagnóstico distingue versión, componente distinto y perfil no verificado. La sugerencia de idioma del segundo perfil precarga OPUS japonés-español; cada literal sigue siendo clasificado por su propia escritura. Se añaden etiquetas japonesas genéricas y un límite de longitud más amplio para el español resultante, conservando los controles del motor. Las pruebas neutrales incluyen diálogo, opciones japonesas, conservación de índices, memoria y rechazo de bibliotecas mezcladas. El juego concreto requiere verificación en Windows.

**Bakin v4.0 (Windows).** Se amplía la traducción de presentación dinámica: etiquetas con variables ya resueltas, textos de combate, inventario, tiendas y nombres visibles del catálogo sin modificar la identidad de las entidades ROM. Se preservan las filas de color, los índices, los importes explícitos y los códigos del motor. Los nombres de personajes japoneses se leen mediante Fugashi/IPADIC y se convierten a romaji cuando existe lectura; las lecturas ambiguas pueden requerir corrección manual. Los nombres de objetos y enemigos se traducen por significado. Se añaden términos genéricos de interfaz, traducción por fragmentos de cadenas bilingües y contadores de cobertura dinámica. OPUS local y memoria conservados. Las pruebas utilizan ejemplos neutrales y no incluyen datos de juegos.

**Bakin v4.1 (Windows).** Además de las dos huellas auditadas 2.6.0.4 y 2.7.0.4, un preflight de metadata PE/CLR comprueba nuevos lanzadores/reproductores y sus referencias, arquitectura, versiones coherentes, contrato del catálogo y paquete del reproductor si está presente. Los candidatos compatibles usan el puente CLR sin asumir que disponen del modo /Dic; solo el catálogo conectado confirma el núcleo. Las revisiones históricas/futuras que no cumplan el contrato se conservan sin alterar. Se añaden valores de configuración exactos en el renderizador, texto mixto generado por variables, lectura de apellidos y respaldo de 4029 lecturas de caracteres extraídas de UniDic 2.1.2 (UniDic Consortium; licencia BSD, BakinKanji.LICENSE.txt). El apellido 矢葺 tiene lectura documentada ヤブキ (diccionarios públicos japoneses de apellidos); las lecturas ambiguas siguen requiriendo contexto. La muestra 1.13.0.0 de la prueba es sintética, no una edición real auditada.
