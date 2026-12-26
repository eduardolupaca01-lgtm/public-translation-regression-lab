# LANCARSE V0.2 — motor 23
- Conserva los 22 adaptadores, trabajadores y el paquete de R22. El instalador actualiza exclusivamente la entrada Lancarse V0.1 verificada y preserva su memoria.
- El diagnóstico V0.1 mostraba preparación completa y salida del proceso sin una sesión visible de juego. Se elimina la reconstrucción de LPKG del camino habitual; la recuperación de una transacción previa permanece.
- Cuenta regresiva de preparación de 15 s y botón para iniciar antes. OPUS continúa en segundo plano.
- Perfil MT x64 v1.05 exacto: dos consultas MTBL nativas verificadas. Usa un catálogo de fuentes UTF-16 con comparación exacta, publicación de destinos inmutables y métricas de consultas/uso real. Si no hay traducción lista, retorna el puntero original. Las futuras escenas consultan el mismo catálogo actualizado; no se modifica el EXE ni los archivos de recursos en disco.
- No se modifican comprobaciones de Steam. Si el ejecutable termina antes de mostrar la ventana, se permite observar un relanzamiento legítimo del mismo archivo y se registra si no aparece.
- F10 morado en la ventana observada (modo ventana/sin bordes). Unicode opcional; por defecto se conservan letras base sin diacríticos hasta validar fuente.
- Pruebas sintéticas del formato, restauración previa y ejecución del lookup (incluida publicación durante sesión y cambio de tabla). No se distribuyen materiales del juego. El arranque y la cobertura de diálogos en partida aún requieren prueba del usuario; texto rasterizado, otros formatos o rutas ajenas a MTBL no están demostrados.
