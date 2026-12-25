# CHIME V0.12 — perfil de pantalla efectivo

El diagnóstico de V0.11 muestra un inicio brevemente decorado seguido de una superficie de monitor completo, sin intentos de mostrar la insignia. La configuración de instalación cambiaba correctamente pero no era necesariamente la configuración efectiva. El ejecutable del perfil verificado abre primero el config.json de Documentos/My Games/ReZERO-TPT y solo usa el config.json local como alternativa.

- Resuelve Documentos con la API de Windows utilizada por el juego (no supone USERPROFILE ni una ruta traducida).
- Prioriza el archivo de perfil existente y solo cambia window-mode de manera reversible. Registra origen y huella de ruta, restaura el archivo exacto y conserva otros cambios; rechaza rutas y formatos no verificados.
- Si no hay perfil, utiliza la configuración local; no crea ni elimina archivos de preferencias. Recupera diarios anteriores válidos.
- Conserva la protección frente a pantalla exclusiva, la insignia y F10 de V0.11; mantiene los otros motores intactos.
- Las pruebas simulan ambas configuraciones coexistentes, fallback, diario de ubicación y preservación del contenido. El juego real debe probarse en el equipo del usuario.
