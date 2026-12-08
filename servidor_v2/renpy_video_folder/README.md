# R3 Video Folder Fix 5 — GPU Hybrid + Japanese
Experimental independiente. Extraer en una NUEVA carpeta, nunca sobre Fix 4 en ejecucion. Puede leer los mismos modelos OPUS verificados de la IA normal, solo lectura. No modifica la instalacion de Godson ni RPA ni la ejecucion anterior. Resultados separados NOMBRE_R3_FIX5_EN_ES o NOMBRE_R3_FIX5_JA_ES. No usa ni altera NOMBRE_R3_ES de Fix 4. Los modos CPU y DirectML tienen venv separados; no instalar dos distribuciones ONNX Runtime en el mismo entorno.

## Windows
Abrir Traducir carpeta R3.cmd, seleccionar carpeta original que contiene el video (para esta prueba, una carpeta con un solo video japones). Elegir idioma 1 ingles / 2 japones. Dispositivo 1 CPU, 2 hibrido (OCR CPU y LaMa DirectML), 3 GPU (OCR y LaMa DirectML cuando el runtime y operador lo permitan, con CPU de respaldo). Recomendado para RX 560 4GB: hibrido, opcion 1 de procesamiento. No CUDA. OPUS y FFmpeg siguen usando CPU. Las dos sesiones comparten RAM, CPU y discos; el uso de GPU puede perjudicar otros trabajos. No modificar controladores durante la prueba.

Opciones de trabajo 1 un video, 2 inventario OCR, 3 todos recursivamente, 4 un video con LaMa mas intensiva. Mismos mecanismos de exportacion sin perdida, verificacion de resolucion/FPS/SAR/PTS/hash audio y pixeles por encima de ROI que Fix 4. LaMa lazy y solo pixeles pendientes. El perfil japones usa PP-OCRv4 deteccion multilingue y reconocimiento JAPAN, OPUS ja-es. No reconoce automaticamente ingles mezclado, texto vertical ni garantiza todos los caracteres; perfil de letras claras en zona inferior. Revisar SRT e informe.json. Un video sin texto detectado no garantiza ausencia de texto. Los errores no publican una salida incompleta.

DirectML: onnxruntime-directml 1.22.0 en Windows Python 3.11, opciones secuenciales sin memory pattern, GPU 0, fallback CPU si no disponible o falla. LaMa registra proveedor real de sesion, nodos ejecutados del primer bloque si el perfil esta disponible, tiempo de inferencia y causa de fallback. Un proveedor listado no garantiza aceleracion real; comparar en la PC. OCR registra proveedor de sesion, no prueba nodos GPU. En modo GPU se suelta OCR antes de LaMa para reducir uso de VRAM. No hay garantia de velocidad ni de caber en 4GB. CI en host virtual no equivale a RX560 fisica.

Los originales y resultados Fix 4 se conservan. Para reanudar Fix 5, misma carpeta original e idioma; resultados verificados se reutilizan. No copiar cache antigua. Pruebas de regresion de rutas, exportacion, OPUS real y reconocimiento japones sintetico. No se publican modelos OPUS o recursos de juegos. La licencia de cada modelo sigue aplicando.

Referencias: https://onnxruntime.ai/docs/execution-providers/DirectML-ExecutionProvider.html ; https://rapidai.github.io/RapidOCRDocs/main/en/model_list/ .

Opcion 5: diagnostico de velocidad sobre el mismo bloque sintetico de LaMa, sin leer videos ni escribir resultados. El informe diagnostico-gpu.json indica si se comprobaron nodos DML y solo calcula speedup si DirectML se ejecuto sin fallback. No extrapolar directamente a toda la biblioteca.

### Fix 5.1 — consola Unicode
El motor directo configura stdout/stderr con backslashreplace antes de imprimir rutas o iniciar el OCR, incluso si se ejecuta sin el lanzador. Los nombres reales, JSON y SRT siguen intactos. La prueba japonesa completa se ejecuta bajo CP1252 estricto y exige exportacion real, rutas japonesas conservadas y audio/video verificados. No se modifica la logica de DirectML ni se omiten pruebas.
