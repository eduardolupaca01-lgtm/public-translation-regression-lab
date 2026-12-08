# Servidor Ren'Py Video R1 — experimental, independiente

Procesa automáticamente todos los vídeos de la carpeta game, incluidos RPA 2.0/3.0 con entradas de vídeo contiguas sin prefijos. No modifica los archivos de vídeo, audio, RPA, scripts originales ni el traductor instalado. OCR local RapidOCR (modelos PP-OCR de PaddleOCR sobre ONNX Runtime), con alternativa Tesseract; traducción usando los modelos OPUS de la instalación Ren'Py existente. Las huellas de los modelos se verifican antes de la inferencia. Se guarda un catálogo de intervalos, cuadros y traducciones y archivos SRT auxiliares en IA Traductora RenPy Video.

## Uso
1. Mantén una copia del juego descomprimido y la IA Traductora Ren'Py instalada; cierra el juego.
2. Windows: instala Python 3.11 y FFmpeg/FFprobe en PATH. Descomprime el complemento y ejecuta Preparar videos.cmd. La primera instalación de dependencias/modelos OCR requiere Internet; las imágenes y textos se procesan localmente.
3. El perfil del lanzador es inglés, franja inferior desde 88%, máscara blanca y 6 muestras/s. Para otros títulos, utiliza directamente Python con --lang ja o --top 0.75, sin --white si hay letras coloreadas. Sin --limit se recorre toda la biblioteca. --inventory solo inventaría.
4. Abre el juego original. El hook independiente compone los subtítulos sobre Movie.render en Ren'Py 8.5.3; lee el tiempo real del canal. No añade un reloj independiente, no modifica las transiciones ni el avance.
5. report.json distingue translated, review, error, no_text_detected. Un resultado sin texto detectado no certifica ausencia de letras. El OCR puede omitir texto muy breve, fuentes difíciles o texto fuera de la zona seleccionada. Los subtítulos rechazados conservan la imagen original. La memoria se conserva entre ejecuciones y la preparación puede reanudarse.
6. Desactivar: con el juego cerrado, retira únicamente game/ia_servidor_video_r1 (boot.rpy y su compilado propio). Conserva IA Traductora RenPy Video si quieres reutilizar la memoria.

No es todavía un nuevo Servidor.exe ni una certificación de 288 vídeos traducidos. El adaptador experimental se restringe a 8.5.3 y a Movie displayable sin máscaras; movie_cutscene fullscreen, archivos con prefijos RPA no verificados, pistas separadas de subtítulos y otros motores requieren pruebas/rutas adicionales. La banda opaca modifica visualmente solo la región inferior, no los bytes del vídeo. No realiza inpainting. No hay envío de contenido del usuario a la nube ni publicación de recursos comerciales en CI.

Referencias de implementación: Ren'Py 8.5.3, https://www.renpy.org/doc/html/movie.html y audio.html; RapidOCR 3.10.0 y su documentación de modelos; FFmpeg. El worker compartido permanece sin cambios. Las pruebas públicas usan exclusivamente clips sintéticos neutrales.

### Revisión del piloto
La primera ejecución de OCR real pasó FFmpeg/Tesseract, pero RapidOCR rechazó parámetros de versión escritos como strings. Se usan los Enum definidos en su versión v3.10.0. Se excluyen los Ogg exclusivamente de audio mediante FFprobe, se validan ambos modelos antes de abrir OPUS y se revalidan resultados de memoria. El modo inventario no instala archivos.

El paquete del piloto se publica solo si pasan las pruebas de inventario, OCR real y presentación Movie en el SDK oficial 8.5.3. El ensayo nativo usa texto español de referencia y el helper Text del cliente existente, no inferencia del juego comercial. No es una certificación de calidad semántica ni de cobertura de todos los vídeos.
