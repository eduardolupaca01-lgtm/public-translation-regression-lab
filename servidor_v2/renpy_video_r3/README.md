# Servidor Ren'Py Video R3 — Neural Natural (experimental)
Complemento independiente: no necesita ejecutar R1. Requiere la IA Traductora Ren'Py normal instalada (OPUS). No modifica el RPA, WebM, audio, scripts originales ni el traductor estable.

## Prueba rápida
1. Si R1 sigue trabajando, pulsa Ctrl+C en su ventana y espera a que termine; conserva su carpeta y los archivos generados. Cierra el juego.
2. Descomprime el artefacto R3 en carpeta nueva, ejecuta Preparar R3.cmd y elige la carpeta principal del juego.
3. Opción 1: tres clips priorizados de diálogos, OCR nuevo a 4 fps en 14% inferior, OPUS y recuperación temporal + LaMa para píxeles restantes. Opción 2: LaMa en cada máscara para comparación (más lento). Opción 3: reutiliza resultados R1 verificados cuando existen; opción 4: todos los clips, con reutilización opcional de R1. No hace falta esperar a R1. La primera inferencia LaMa descarga 208 MB, SHA256 fijado; no envía vídeos a Internet.
4. Abre el juego y revisa los nombres del informe IA Traductora RenPy Video R3/report-r3.json. Los clips no preparados quedan originales, sin banda negra. No se afirma que la detección sea completa. Para desactivar, con juego cerrado mueve game/ia_servidor_video_r3 fuera de game. R1 vuelve a funcionar si su hook existe.
5. Para seleccionar un clip: ".venv\Scripts\python.exe" natural.py "RUTA" --match "cat1 - english.webm" --limit 1 --backend auto. --fps 6 o --top .80 amplían detección a costa de tiempo. OCR y traducciones R3 tienen caché propia; --reuse-r1 es opcional y comprueba SHA256 y sello del origen.

## Modelos
- LaMa ONNX: modelo neuronal real de 512x512, tiles con contexto y composición únicamente en máscara. Carve/LaMa-ONNX (Apache-2.0), SHA256 1faef5301d78db7dda502fe59966957ec4b79dd64e16f03ed96913c7a4eb68d6. https://huggingface.co/Carve/LaMa-ONNX/blob/main/lama_fp32.onnx. Original https://github.com/advimman/lama. ONNX Runtime CPU por defecto; usa CUDA/DirectML solo si el proveedor está instalado y funciona. No se garantiza aceleración GPU.
- Temporal: flujo óptico bidireccional, recuperación de píxeles expuestos y máscara localizada; auto utiliza LaMa solo para residuos relevantes. LaMa forzado puede ser más lento y parpadear.
- ProPainter oficial: adaptador experimental de ventanas PNG y máscaras; NO se incluyen pesos ni código externo. Requiere instalación oficial separada, entorno compatible, pesos y autorización de uso no comercial (NTU S-Lab License 1.0). https://github.com/sczhou/ProPainter. Ejemplo: ".venv\Scripts\python.exe" natural.py "RUTA" --limit 1 --backend propainter --model-repo "C:\ProPainter" --model-python "C:\ProPainterEnv\python.exe" --research-only --fp16
- DiffuEraser oficial (Alibaba Tongyi Lab): adaptador experimental para entrada vídeo+vídeo máscara, con validación de número de fotogramas y composición localizada. Requiere entorno y pesos oficiales, incluido ProPainter, SD1.5 y VAE. Revisar todas sus licencias. https://github.com/lixiaowen-xw/DiffuEraser. Mismo comando con --backend diffueraser y rutas propias. El programa no instala ni ejecuta automáticamente repositorios externos. No se ha verificado inferencia real GPU de estos dos adaptadores. No usar comercialmente sin permisos.
- STTN y modelos más recientes no se presentan como integrados sin pruebas reales. No se combinan modelos a ciegas ni se promete calidad perfecta.

## Límites
R3 conserva tiempos nativos de los parches PNG; la detección OCR muestreada puede omitir subtítulos muy breves o fuera del recorte. Los modelos reconstruyen píxeles ocultos y pueden equivocarse. Los clips/cues rechazados quedan originales. Solo Ren'Py 8.5.3 Movie sin máscaras; no movie_cutscene. Clips de más de 180 s o geometría/PTS no admitidos quedan para revisión. PNG por fotograma puede ocupar espacio y afectar fluidez. Las pruebas CI usan material sintético neutral, no el juego. No es un nuevo Servidor.exe.

CI exige pruebas de OCR real en modo nuevo (traducción de referencia, no OPUS real), inferencia real LaMa CPU y render nativo 8.5.3. Los modelos externos requieren ensayos GPU por separado. La caché exacta de máscaras OCR evita repetir entradas idénticas sin fusionar frases distintas.
