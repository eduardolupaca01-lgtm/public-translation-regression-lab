# Servidor Ren'Py Video R3 — Natural Temporal, piloto 1

Primer piloto ligero de la arquitectura investigada: recuperacion temporal de fondo con OpenCV, flujo bidireccional y control de consistencia, reconstruccion Telea para trazos residuales, mascara localizada de letras blancas con contorno oscuro, PNG alfa a tiempos nativos, texto español nativo separado. No utiliza SEDiT, HintErase, DiffuEraser ni ProPainter; los dos primeros no tienen integracion reproducible verificada y los otros requieren dependencias/modelos y revision de licencia. No es un modelo neuronal nuevo. La calidad en escenas reales queda pendiente.

## Probar
1. Termina R1 y cierra el juego. Conserva IA Traductora RenPy Video.
2. Extrae el artefacto R3 en una carpeta propia y ejecuta Preparar R3.cmd. Selecciona la carpeta que contiene game y el EXE. Usa Python 3.11, FFmpeg y FFprobe ya instalados; descarga solo NumPy y OpenCV en un entorno separado.
3. Por defecto prepara tres clips con traduccion R1, priorizando Cinematic Dialouge. No repite OCR ni OPUS. Mira report-r3.json para conocer los nombres y los cues aceptados/rechazados.
4. Abre el juego. Solo los clips/cues aceptados tienen reparacion y texto español; los demas quedan originales, sin banda negra. R3 usa el reloj del Movie, no un segundo canal de video. No altera el RPA ni los WebM originales. Puede haber residuos, errores de mascara, parpadeo o carga de PNG; evaluar antes de ampliar.
5. Para probar un clip concreto: desde CMD en la carpeta del complemento, ".venv\Scripts\python.exe" natural.py "RUTA_DEL_JUEGO" --match "cat1 - english.webm" --limit 1
6. Para volver a R1, con juego cerrado, mueve la carpeta propia game/ia_servidor_video_r3 fuera de game. No borres R1. Para reactivar vuelve a colocarla. No se modifican los archivos del hook R1.
7. --all procesa todos los clips con cues R1; no recomendado hasta validar el piloto. PNG por fotograma puede ocupar espacio y exigir decodificacion durante el juego. Los clips de mas de 180 s, PTS invalidos, mascaras dudosas y huecos grandes se marcan para revision. El catalogo solo admite Ren'Py 8.5.3 Movie sin mascara. No cubre movie_cutscene.

Los parches se guardan en game/ia_servidor_video_r3/patches y el informe en IA Traductora RenPy Video R3. El procesamiento es local. La salida no certifica que todo el texto original se haya detectado ni que el fondo oculto sea identico. Se reutilizan los tiempos aproximados de R1 y se recortan bordes dudosos; no se amplian intervalos. Los archivos originales se verifican por SHA256 al extraer y por sello al cargar. No se usa banda negra ni se recompone el video completo.

CI usa exclusivamente material sintetico neutral, no recursos de juegos. Las pruebas miden composicion localizada, recuperacion de fondo conocido, tiempos y render nativo. No certifican rendimiento de una GPU ni calidad en Godson.
