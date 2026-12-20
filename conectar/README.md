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
| 18 | WOLF RPG Editor | WOLF RPG IA.exe | Piloto visual para datos sueltos o empaquetados con firma reconocida |
| 19 | RPG Developer Bakin | RPG Bakin IA.exe | Piloto visual para data/bakinengine.dll y data/data.rbpack con cabecera BKNPAK 1 |
| 20 | JavaScript | JavaScript IA.exe | Piloto visual para EXE NW.js o Electron con archivos reconocidos. Un HTML suelto se revisa en WEB |

Conectar compara los nombres sin distinguir mayúsculas, verifica la cabecera PE y exige una sola entrada reconocida por archivo. Las versiones antiguas con nombres distintos pueden requerir una instalación nueva sobre una copia limpia. Seleccionar el perfil equivocado puede impedir el inicio. Esta lista describe el contrato de entrada y no certifica que los 20 motores funcionen en Android.

## Traducción y diagnóstico

- Los motores existentes conservan los recursos de la [compilación de referencia](https://github.com/eduardolupaca01-lgtm/public-translation-regression-lab/actions/runs/50458357554). El instalador se recompila en una copia temporal. La compilación comprueba el archivo y el EXE de referencia, el catálogo Unity, cada entrada del manifiesto y la huella del bloque de recursos anexado.
- Los modelos OPUS EN→ES y JA→ES son comunes. El trabajador de 16 motores emplea CTranslate2 4.6.0. SIGLUS tiene un trabajador dedicado con 4.8.3. Los modos de extracción, segmentación de frases, comillas y presentación cambian por adaptador. No se intercambiaron modelos ni se extendió una regla global.
- Los tres pilotos capturan únicamente la ventana activa que pertenece al juego iniciado o a procesos hijos dentro del directorio. Usan RapidOCR y OPUS con caché de sesión. Filtran símbolos de código, plantillas y cambios numéricos. Al leer píxeles no escriben en scripts, tablas de eventos ni archivos empaquetados. La lectura visual puede confundir nombres, cortarse o no obtener una imagen en renderizadores acelerados. El reconocimiento japonés requiere más pruebas.
- **F10** abre o cierra el diagnóstico del piloto, con conteos de lectura y traducción. **F9** oculta o muestra el texto superpuesto. La superposición puede tapar contenido y no equivale a sustitución nativa. Los perfiles anteriores conservan su diagnóstico particular. En algunas variantes RPG la consulta sigue en el Servidor. La revisión lectura-v2 coloca el indicador arriba a la derecha. El detalle ofrece una muestra local y breve del original y el resultado.

### Lectura 2.1 para WOLF, Bakin y JavaScript

La revisión 2.1 mantiene el esquema de diagnóstico lectura-v2. El campo build distingue la versión. Al pasar desde la 2.0 se cotejan la huella del juego, el recibo, el lector y el lanzador. Una actualización verificada deja los archivos anteriores en IA Traductora/.local/anterior-… junto con copias de su entrada y recibo. Esta copia adicional puede requerir espacio.

La traducción utiliza la región del texto. Cuando los cuadros chocan o faltaría espacio se usa una lista. F9 permite ver el original. Los campos positioned y lists cuentan textos colocados por región y grupos en lista, respectivamente. choice_shown cuenta elementos de menú reconocidos y presentados, incluidas opciones por diccionario. translated cuenta resultados aceptados y puede incluir términos frecuentes del menú. Los contadores son acumulados y pueden incluir repeticiones de una misma escena.

En WOLF se reconocen algunos mapas MPS comprimidos con LZ4. Se limitan las longitudes y se comprueba el tamaño del bloque descomprimido. El índice en memoria separa el nombre en una línea entre corchetes y marcas de estilo o iconos conocidas. Si quedan controles o variables se omite la frase. Los contadores compressed_maps, filtered, speakers y choice_index permiten verificar la lectura. El índice no incluye los paquetes cerrados.

En Bakin se usa la imagen del área cliente y se mantienen los paquetes BKNPAK intactos. En JavaScript se consultan textos de archivos HTML de inicio y campos de texto o de opciones en archivos JSON externos identificados. Se excluyen los bloques de scripts, las hojas de estilo y el código. El índice ayuda cuando el texto aparece en pantalla. No se reescriben los archivos de origen.

### Instalación y diagnóstico

Elige el EXE original en el Servidor con el juego cerrado. En instalaciones del piloto inicial, si el recibo interno del IA.exe y el lector anterior coinciden, el instalador conserva la carpeta anterior, respalda el lanzador como entrada-v1.bak y crea la nueva entrada. Si aparece IA_INSTALACION_DISTINTA_CONSERVADA, usa una copia limpia y guarda por separado tus partidas. El recibo nuevo está junto al juego y el lector se instala en IA Traductora/.local dentro del perfil WOLF, Bakin o JavaScript.

Abre el IA.exe. En equipos con teclas multimedia prueba Fn + F10. Si solo ves la ventana del juego usa modo ventana y mantenla en primer plano. Consulta el informe antes de la siguiente sesión.

| Registro | Qué observar |
|---|---|
| SESION | Proceso, duración, ventana reconocida y código de salida |
| WORKER | Estado de carga, último error, índice de diálogos y opciones en WOLF |
| OPUS | Modelos disponibles, salidas aceptadas, rechazos y caché |
| LIVE | Capturas, OCR, panel visible, F9, F10, dibujo, recortes y coincidencias |

Una salida en translated puede no llegar a dibujarse. El campo shown cuenta cuadros con dibujo confirmado por la aplicación y no equivale a sustituciones nativas. Vuelve a comprobar el resultado en el juego, especialmente a pantalla completa. Los archivos de sesión generados no incluyen capturas ni diálogos.

WOLF revisa en memoria los registros 101 y 102 de CommonEvent.dat y mapas MPS en variantes reconocidas. Descarta formatos desconocidos, plantillas y órdenes. El índice solo apoya la lectura visual. Los archivos .wolf y BKNPAK permanecen cerrados. Los tres perfiles carecen de sustitución nativa y no aseguran que se traduzca cada texto.

## Partidas y recuperación

Guarda desde el menú del juego y sal de la sesión antes de usar **Partidas y diagnóstico**. El botón **Exportar partidas** guarda un ZIP con un manifiesto y huellas SHA-256 de las partidas reconocidas. El ZIP de partidas contiene datos personales sin contraseña. Guárdalo en un lugar privado.

Importa la nueva copia como otro juego y haz un primer guardado para que se creen las carpetas necesarias. Usa **Importar partidas de otra versión** solo si el título y el formato son compatibles. Se comprueban motor, nombre normalizado, rutas, límites y huellas. Dos ediciones con el mismo nombre pueden usar formatos diferentes. Conserva la primera copia hasta cargar el guardado y comprobar el progreso. **Recuperar respaldo previo** repone los archivos anteriores de la última copia automática disponible.

Se cubren algunos archivos de guardado bajo la carpeta del juego, como game/saves, save, www/save y SAVEDATA. Las partidas de AppData, del registro, de un perfil WebView, de la nube o con formatos ajenos a la lista de extensiones pueden quedar en el dispositivo. Una exportación parcial no garantiza que se hayan rescatado todos los datos. No retires una copia sin comprobar el respaldo.

En Conectar 0.2.3 se comprueba el recibo interno donde existe. En Ren’Py, RPG, Godot, Unity y los tres perfiles nuevos se contrasta el EXE original con la huella que registró el instalador. En los tres nuevos se comprueban también la huella del lector y la presencia de los recursos de cada idioma. Es una comprobación de integridad de la copia, no una certificación del origen de los ejecutables. Los 13 lanzadores anteriores conservan su detección de nombre y cabecera.

El respaldo previo se actualiza después de validar y aplicar la importación de partidas. Se prueban el rechazo de copias de otro juego, la recuperación y la extracción de un archivo repartido entre dos volúmenes RAR de prueba sin compresión. Una prueba con estos dos volúmenes no garantiza compatibilidad con todos los RAR.

Desde Conectar 0.2.2 se reconocen también Save/System.sav para WOLF y la numeración de volúmenes con sufijos de copia. Copiar diagnóstico muestra contadores locales de la revisión v2, separados por copia.

En Windows usa la restauración propia del motor donde exista. En los tres pilotos, cierra el juego y conserva una copia de tus partidas. Para retirar la revisión aparta únicamente el IA.exe creado, su recibo .ia-…-install-v2 y su subcarpeta específica en IA Traductora/.local. Conserva las carpetas compartidas y los respaldos. El servidor de prueba no reescribe los archivos de esos tres juegos. En caso de duda conserva la copia original de todo el directorio.

## Pruebas y distribución

La contraseña de cada 7z procede del secreto EDUARDO_RPG_SOURCE_TOKEN. Este nombre identifica una configuración de Actions. No se incorpora su valor al código, al APK ni al juego. La autorización actual cubre la rama de pruebas y sus artefactos temporales. No hay una publicación estable.

- [Integración del Servidor](integrado/integrar.py) y [pruebas del paquete](integrado/verificar_test.go).
- [Integración de Conectar](movil/integrar.py), [lector y partidas](movil/Archivos.java) y [pruebas Android](qa/LocalTest.java).
- [Flujo reproducible](../.github/workflows/conectar-piloto.yml). Para reproducirlo se necesita acceso al artefacto de referencia y a la contraseña ya configurada.
- [Winlator 11.3 y licencia LGPL 2.1](https://github.com/brunodev85/winlator-app/tree/dce5d3f6486ad36981ec0d74e780f99e5a0a4530). La adaptación de Winlator está en movil y se distribuye bajo la misma licencia. Incluye componentes de terceros como Wine, Box64, Mesa y DXVK con sus propias licencias. [libarchive para Android](https://github.com/zhanghai/libarchive-android/tree/v1.1.6).
- Referencias de formato y lectura [NW.js](https://docs.nwjs.io/For%20Users/Package%20and%20Distribute/), [Phaser](https://docs.phaser.io/phaser/concepts/loader/cache), [Bakin](https://rpgbakin.com/en/products/localization-toolkit/) y [RapidOCR](https://pypi.org/project/rapidocr-onnxruntime/1.4.4/).

