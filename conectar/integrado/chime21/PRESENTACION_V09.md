# Chime CFSI V0.9 — corrección F10
- El diagnóstico V0.8 registró 1263 clasificaciones fullscreen, 4 windowed, dos pulsaciones y cero intentos de mostrar el panel. Se corrige la clasificación, no OPUS.
- Hilo de interfaz con DPI por monitor, marco y cliente en coordenadas de pantalla mediante WINDOWINFO; evidencia de barra de título visible y área no cliente. Una ventana decorada próxima a pantalla completa no se descarta por el tamaño del cliente.
- La protección de pantalla completa sin marco visible se conserva. Se mantiene el debounce, el panel superior derecho, transparencia a clics y ausencia de activación. No cambia la ventana del juego.
- El diagnóstico conserva muestras por modo: marco, cliente, monitor, barra de título, estilo y DPI. Se preservan las métricas y archivos de cobertura V0.8.
- Pruebas neutrales de geometría y transiciones; prueba Windows de una ventana nativa real, HUD visible en la esquina superior derecha sin tomar foco, y popup de monitor completo protegido. No equivale a validar el juego real en el PC del usuario.
- Migración del recibo V0.8 validada contra el ejecutable del artefacto anterior firmado por hash. Los demás motores y la traducción CHIME no se modifican.
