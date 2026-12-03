# Unity RA07 — integración y puerta de entrega

Base RA06: 537c7f0d6378843a442a84b3efeb775a2c736015; CI 47050709762 aprobada.

- Auditoría del mismo paquete ZIP adjunto que lee Servidor: hashes de todas las entradas, worker OPUS compartido, dos modelos, licencias, componentes VX Ace/XP/Web/JSON, archivos Unity certificados. Un EXE sin perfiles no se presenta como versión funcional Unity. CLI --unity-ra-package-audit [--package archivo] y --unity-ra-require-certified.
- CLI --unity-ra-inspect, --unity-ra-status, --unity-ra-install y --unity-ra-restore para laboratorios automatizados, mutuamente excluyentes; la instalación solo usa el catálogo compilado y la copia cerrada, sin bypass de certificación.
- La opción --require-unity-ra del empaquetador exige al menos un perfil Mono e IL2CPP, y todos los ZIP de un catálogo aprobado deben corresponder a evidencia de aceptación revisada y a los hashes exactos de los modelos y worker de la entrega. Mantener los cuatro motores existentes y sus formatos de paquete.
- El catálogo permanece vacío: aún no hay un jugador Unity real autorizado certificado ni binarios de adaptador compilados contra sus referencias. Las pruebas sintéticas no se convertirán en registros de aceptación. La documentación de BepInEx exige referencias de las bibliotecas del juego: https://github.com/BepInEx/bepinex-docs/blob/master/articles/dev_guide/plugin_tutorial/2_plugin_start.md. IL2CPP requiere interop apropiado para el juego: https://github.com/BepInEx/Il2CppInterop. No se publica código ni librerías de terceros sin revisión.
