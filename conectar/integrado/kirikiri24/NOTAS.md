# Motor 24 · KIRIKIRI V0.2 (estabilización experimental)
- Arranque del EXE original desde su directorio, sin copiar el juego, esperar OPUS ni escribir KS/XP3/TJS. Se elimina el menú de preparación. Se mide el tiempo de lanzamiento y se prueba un EXE neutral en ruta Unicode con el límite de 15 s.
- Se limpia el entorno heredado de PyInstaller al lanzar programas externos. Esto evita una clase de incompatibilidad, sin afirmar que sea la causa de todos los errores anteriores.
- Seguimiento del proceso por ruta exacta y descendientes del mismo directorio. F10 en la ventana del juego; F9 pausa/reanuda OCR y F8 alterna en-US/ja-JP según idiomas instalados.
- OCR Windows persistente, grupos multilínea, prioridad de textos visibles sobre el inventario, capa Win32 no activable y transparente a clics. Se descartan resultados visuales obsoletos al navegar y se contabilizan los resultados mostrados.
- El inventario KAG/XP3 se mantiene **solo para memoria y pretraducción**, sin publicar archivos en el juego. La sustitución nativa se desactiva en esta versión para evitar nuevas alteraciones de código, firmas y errores. OCR no equivale a sustitución nativa; puede fallar con fuentes artísticas, contenido cambiante, fullscreen exclusivo o textos que no caben.
- Actualización de la entrada V0.1 solo si coinciden launcher, recibo, EXE y pines OPUS. Respaldo del lanzamiento anterior. No se borran copias ni guardados previos. No se migran automáticamente partidas de una copia previa al original.
- No se incluyen datos de juegos privados en el repositorio ni se envían capturas del juego a un servicio remoto.
- Pruebas sintéticas neutrales; la cobertura de juegos comerciales y sustitución nativa en primera aparición siguen pendientes de validación real.
