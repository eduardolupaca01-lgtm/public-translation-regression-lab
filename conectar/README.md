# Conectar · piloto 02

Esta rama de pruebas añade un cliente Android y un panel opcional de Windows. El servidor de referencia permanece en la revisión `3d9515c9cef2f06a1f7d2d26ba0410f8445600b8`. Los archivos de juegos, partidas y modelos quedan en la PC.

## Prueba inicial

1. Extrae por completo el artefacto Windows x64. Mantén `Conectar-PC.exe` y `_internal` juntos. El APK de depuración requiere Android 10 o posterior. La firma temporal puede cambiar entre compilaciones.
2. En una red privada de confianza, abre **Vincular Android → Usar práctica**, selecciona la IPv4 que comparte red con el teléfono y activa el QR. Comprueba el juego y la carpeta en Windows. Evita exponer el servicio a Internet.
3. En Conectar, escanea el QR y entra en **Juegos → Iniciar o continuar**. Deja la ventana del juego visible y en primer plano. Toca para hacer clic, mantén pulsado para el clic derecho o utiliza los controles. F10 envía esa tecla al juego. El sistema puede denegar entradas o devolver una imagen negra en ciertos motores.
4. Avanza, guarda en el juego y pulsa **Salir** en el teléfono. Esto conserva la ejecución de Windows. Al volver a entrar, comprueba el mismo progreso. Usa **Solicitar cierre en la PC** y confirma allí. Espera a que termine el proceso antes de exportar.
5. En **Partidas** exporta un .cns, cambia el paso guardado y cierra otra vez. Importa la copia y confirma en Windows. Vuelve a abrir y comprueba el paso. Para terminar el acceso usa **Revocar** en la PC, incluso si ya desvinculaste el teléfono.

## Juegos autorizados

Empieza con una copia de prueba y usa el diagnóstico del Servidor original. Solo registra ejecutables de origen confiable. Un recibo local y su huella detectan cambios respecto al registro, pero no acreditan al distribuidor. Se registra un juego en cada sesión.

* Ren’Py moderno, RPG Maker MV/MZ, Godot con PCK integrado y Unity RA08 Mono ofrecen una entrada opcional por usuario. Se crea después de instalar la IA desde el perfil correspondiente. Las entradas y recibos están en `%LOCALAPPDATA%\ConectarPiloto\entradas`. Al cambiar el juego, conserva aparte la entrada anterior y su .cnr antes de crear otra.
* WEB conserva su copia jugable. SIGLUS, Visual Novel, BGI, SoftPAL, CatSystem2, QLIE, MAGES, RealLive y NeXAS leen el recibo de su instalador. Para Flash y SRPG selecciona también el ejecutable que posee la ventana. La selección queda limitada al directorio del juego. Tyrano v4 valida el lanzador público y la copia privada. Un perfil sin coincidencia se detiene.
* El botón **Abrir sección en Servidor.exe** requiere el servidor de referencia original. El panel no modifica su selector. Los nuevos perfiles aparecen bajo SRPG en el panel adicional.
* WOLF RPG lee 101 y 102 en variantes admitidas de mapas y eventos comunes sueltos. Bakin trabaja con una selección explícita de filas de diálogo en la primera hoja XLSX de un autor. Phaser 3 local busca secciones dialogue, choices, menus y descriptions en archivos en.json o ja.json de i18n o locales, también bajo assets. La vista previa usa hasta doce candidatos y los modelos del Servidor verificado en memoria. No instala ni escribe en el juego. F10 alterna el informe del panel. Una vista previa no acredita integración jugable.

## Contrato de sesión v1

TCP en una IPv4 privada elegida en Windows y puerto efímero. TLS 1.3 con verificación por huella SHA-256 del certificado presentado en el QR. El código de un uso caduca en 180 segundos. El token de sesión en memoria dura hasta dos horas. Los mensajes son JSON UTF-8 precedidos por tamaño de cuatro bytes en orden de red. El primer mensaje incluye v y auth. Windows devuelve el token y los datos del juego. El cliente reintenta la conexión al interrumpirse. El QR se trata como un secreto.

| Operación | Efecto |
| --- | --- |
| start, status | Abrir el registro autorizado o continuar el proceso. Consultar estado. |
| frame | JPEG de ventana y, si se autoriza y está disponible, PCM estéreo de 48 kHz y 16 bits. |
| input | Flechas, Intro, Escape, F10 y clics normalizados dentro de la ventana activa. |
| detach, close | Dejar la vista o solicitar cierre normal con confirmación en la PC. |
| export, import | Copia cifrada en base64. Importar requiere un segundo mensaje con los datos y confirmación local. |

La llamada ordinaria tiene un límite de 4096 bytes. Los mensajes de datos tienen un máximo de 24 MiB. Ninguna operación acepta una ruta o un comando del teléfono. La red arranca apagada. El audio de proceso es opcional y experimental.

## Recuperación y retirada

Se respaldan carpetas completas reconocidas de práctica, game/saves de Ren’Py, save o www/save de RPG Maker y Local Storage de perfiles WEB y Tyrano compatibles. El uso de IndexedDB, AppData alternativo o guardado externo puede dejar partidas fuera. Verifica primero una ranura desechable. Al detectar un archivo inesperado la copia queda bloqueada. Límite de 12 MiB de contenido y 512 entradas. Vuelve a vincular después de crear la primera partida si la carpeta no existía.

El manifiesto incluye fecha, perfil, identidad, edición y huellas de archivo. El cifrado AES-GCM usa una clave local protegida por DPAPI. Conserva `cuenta.dpapi` y la misma cuenta y equipo. Se exige el mismo directorio y, para WebView2, origen y puerto. Una edición distinta requiere confirmación. No se garantiza conversión de formatos ni traslado de PC. Cada recuperación compara el estado antes y después y conserva una carpeta hermana `conectar-anterior-*`. Si falla la verificación se intenta revertir el cambio. Con el juego cerrado, aparta la carpeta actual y devuelve a la anterior el nombre original para una reversión manual.

Revoca la red y cierra el panel. Retira solo el complemento y sus entradas, conservando la clave y copias mientras las necesites. Usa la restauración propia del Servidor para cada instalación anterior. No borres directorios del juego.

## Repetición y límites

El flujo `.github/workflows/conectar-piloto.yml` comprueba aislamiento, pruebas de unidad, registro con ventanas propias, APK, emulador, instalación de un proyecto Tyrano neutral y revisión OPUS. El trabajo de integración requiere que el artefacto de referencia 50458357554 siga disponible y que el repositorio tenga configurado el acceso habitual al paquete. Ningún recurso de ese artefacto forma parte de las descargas nuevas. La aprobación sigue pendiente de pruebas jugables por edición, móvil físico, audio y restauración efectiva de las ranuras reales.
