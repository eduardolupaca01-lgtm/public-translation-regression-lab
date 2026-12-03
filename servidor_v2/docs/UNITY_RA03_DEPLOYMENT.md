# Unity RA03 — perfiles e instalación reversible

Base exacta RA02: fee010c9cbc554c3accd28b2205b26739bb546a4 (CI 47041992627 SUCCESS). Se mantienen los cuatro motores existentes. No se copia el traductor Unity anterior.

## Alcance implementado
- Resolución de perfil por versión exacta, backend y ABI. Mono antiguo requiere revisión específica; Mono moderno se orienta a BepInEx 5; IL2CPP a BepInEx 6. Son familias candidatas, no certificaciones. No se usa un DLL universal.
- El catálogo de producción empieza vacío: una entrada requiere SHA-256 de ZIP completo y evidencia de aceptación real revisada. Los perfiles sintéticos se crean solo dentro de tests. Sin una entrada real no hay autorización para instalar. No se descargan cargadores durante instalación ni se ejecutan instaladores secundarios.
- Verificación del paquete: SHA-256 externo, límites de tamaño, rutas Windows canónicas, archivos ordinarios, colisiones de mayúsculas, selección de núcleo/plugin propio y arquitectura de proxy. Solo directorios autorizados; no escritura de EXE, datos o partidas. El paquete final de Servidor suministrará ZIPs como unity-ra/<perfil>.zip.
- En una copia cerrada, el motor prepara una carpeta UnityRA/payload con archivos exclusivos y manifiesto ligado al SHA del EXE, comprueba conflictos con otros cargadores y activa enlaces físicos create-only; winhttp.dll se publica al final. Windows verifica que no esté corriendo un proceso con el nombre seleccionado. Nunca mata procesos ni intenta eludir protección de juegos.
- Restauración inversa: validar manifiesto contra el paquete confiable, comprobar hashes y que cada destino sea el mismo archivo físico que su staging; retirar proxy primero. Ningún archivo ajeno se elimina. Interrupción después del manifiesto permite restaurar las publicaciones parciales. Lock de sistema operativo evita operaciones RA simultáneas y se libera al terminar el proceso.
- Se conserva staging/recibo, logs y datos nuevos del juego. Reinstalación sobre una carpeta con staging previo o cargador ajeno se bloquea; la migración de instalaciones y limpieza del staging previo quedan fuera de este lote. Si se copia una instalación ya activada y se pierden los hardlinks, la restauración se bloquea en vez de suponer propiedad. NTFS u otro filesystem con hardlinks es requisito; no se usa fallback de sobrescritura. No promete resistencia a un actor hostil que modifica directorios simultáneamente, ni a inicio externo del juego justo entre la comprobación y la operación.
- Los tests usan PE/ZIP ficticios y guardia controlada para comprobar los cuatro pares Mono/IL2CPP x86/x64, orden de activación, conflictos, reinicio/interrupción, rechazo de manipulación, conservación de guardados y logs. No ejecutan ningún cargador ni traducen.

## Referencias
https://docs.bepinex.dev/articles/user_guide/installation/ (Unity Mono);
https://docs.bepinex.dev/master/articles/user_guide/installation/unity_il2cpp.html (IL2CPP, variantes de arquitectura y builds bleeding-edge);
https://docs.bepinex.dev/v5.4.11/articles/dev_guide/plugin_tutorial/index.html (plugin propio).
No se incorpora código ni binarios BepInEx todavía. El código de captura/presentación nativa y la conexión OPUS de RA se desarrollan de forma independiente. Licencias y procedencia de cargadores deben revisarse antes de distribuirlos.

## Conexión con Servidor
- El catálogo compilado y el empaquetador comparten certified_profiles.json (vacío en RA03). Un ZIP que no figure con SHA exacto no puede formar parte del paquete final ni habilitar la instalación. La API de instalación/restauración comprueba de nuevo que el perfil está certificado; los fixtures solo llaman a funciones internas.
- Los botones Win32 Instalar/Restaurar ejecutan operaciones en segundo plano tras confirmación explícita y una nueva comprobación del paquete incrustado. Estado IA Traductora vuelve a inspeccionar el recibo y el juego. Se informa del estado de archivos, nunca de traducción activa sin prueba real.
- pack.py admite --unity-ra-dir (opcional). El lector de paquetes mantiene los límites previos y admite hasta 8 ZIP RA certificados. Los motores existentes conservan su ruta de empaquetado cuando no se proporciona ese directorio.
