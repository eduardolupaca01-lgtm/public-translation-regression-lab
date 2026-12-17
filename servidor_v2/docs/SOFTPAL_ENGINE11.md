# Motor 11 — SoftPAL (Windows 10 x64 Servidor, prototipo seguro)

## Fuente de prueba y alcance

Esta rama se basa en el motor 10 BGI / Ethornell del repositorio público de Eduardo. Única cuenta autorizada para escritura: `eduardolupaca01-lgtm`. No se ha incorporado al repositorio ningún fichero propietario del videojuego aportado como referencia.

La copia de referencia muestra un ejecutable PE que importa `PAL.dll`, biblioteca en `dll/PAL.dll`, paquete `data.pac` (cabecera `PAC `), 18 miembros indexados en el paquete, escenario `SCRIPT.SRC` (cabecera `Sv20`), tabla `TEXT.DAT` (`$TEXT_LIST__` sellada) y `POINT.DAT` (`$POINT_LIST_****`). También incorpora `data/script.src` y `data/TEXT.DAT` sueltos de otra edición/localización. El índice `TEXT.DAT` suelto declara 8.101 entradas fuente y contiene una región adicional de localización: **las dos regiones no deben confundirse ni asignarse por desplazamiento sin comprobar el formato**.

## Integración realizada en esta etapa

- Se agregó `SOFTPAL` en el cuarto puesto de la columna izquierda del menú, después de BGI, sin desplazar los otros diez motores.
- Se añadió una página de selección EXE, diagnóstico y estado de lectura independientes.
- `detectSoftpal` valida ejecutable, PAL.dll, PAC, metadatos y límites; impide mezclar el `script.src` suelto de una edición con el `TEXT.DAT` empaquetado de otra.
- Se verifican las cabeceras y se calculan SHA-256 de recursos para poder auditar cambios futuros.
- El lector solo analiza el índice `_TEXT_LIST__` accesible, conservando todos los datos del juego; no intenta descifrar formatos desconocidos ni modificar su contenido.
- Los botones Instalar y Restaurar permanecen desactivados. Es una protección deliberada: **no existe todavía una transacción SoftPAL certificada**.
- Las pruebas construyen PAC ficticios de origen propio; validan recursos sueltos y empaquetados, índices corruptos, rutas no seguras y rechazo de ejecutables de motores distintos.

## Requisitos de aceptación para habilitar instalación

1. Interpretar completamente índices y referencias en `SCRIPT.SRC`, `TEXT.DAT`, `POINT.DAT`; los archivos sellados requieren lectores certificados. No alterar direcciones internas por traducir una cadena de distinta longitud.
2. Proteger códigos de texto, `<br>`, ruby y elecciones. Mandar solamente los fragmentos lingüísticos al trabajador OPUS existente, reutilizando el contrato de caché, idioma y límites.
3. Preparar una copia traducida temporal, verificar que la reconstrucción conserva los índices y todos los opcodes, publicar de forma atómica y registrar hashes y respaldos originales. Revertir íntegramente si alguna prueba falla.
4. Proveer `SoftPAL IA.exe` con supervisión del proceso del juego, cierre sin procesos huérfanos y control de ubicación de datos; compartir infraestructura existente, no introducir motor externo.
5. Activar F10 en ventana independiente compacta para diagnóstico, **sin superponer traducciones** sobre el texto; prioridad a las ventanas del juego.
6. Validar traducción visual dentro del videojuego en Windows 10, decisiones, persistencia tras reinicio, restauración exacta y desinstalación sin bloqueos antes de publicar un EXE.

## Estado

**Detector y interfaz del motor 11 implementados.** El motor de traducción instalado, el gancho nativo, el lanzador SoftPAL y el paquete Windows final **no se han certificado ni anunciado como funcionales**. Ninguna modificación a juego, partidas o a la rama estable.
