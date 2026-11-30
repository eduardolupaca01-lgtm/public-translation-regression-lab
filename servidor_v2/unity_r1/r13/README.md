# R13 — resolver la activación y ejecutar Unity nativo en Windows

El bloqueo de R9 no es un fallo de OPUS: no hay configuración de activación en GitHub. La documentación oficial de Unity indica que Personal se activa con Unity Hub, no mediante solicitud manual. Personal es gratuita para usuarios elegibles. No es necesario instalar Unity en cada equipo que use el futuro traductor; es un requisito del laboratorio de desarrollo.

## Ruta preferida: Windows activado (sin contraseñas en GitHub)

1. Descarga Unity Hub de https://unity.com/download y activa tu propia licencia desde Settings > Licenses. Si cumples las condiciones, elige Personal. Consulta https://unity.com/pages/license-compliance.
2. Instala primero Unity 2022.3.62f1 desde https://unity.com/releases/editor/whats-new/2022.3.62f1 ; añade Windows Build Support (IL2CPP) y los componentes C++ requeridos para esa prueba. Abre el editor una vez para confirmar la activación. No instales versiones antiguas indiscriminadamente.
3. Descarga el paquete de código de pruebas R13 desde Actions, o clona la rama del Servidor. Python 3.11 x64 o 3.12 x64 (para el ejecutable recomendamos 3.11 como CI). Desde la raíz del paquete, PowerShell:
   
   py -3.11 servidor_v2/unity_r1/r13/local_qa.py --list
   
   py -3.11 servidor_v2/unity_r1/r13/local_qa.py --version 2022.3.62f1 --out .\Unity-R13-Activacion --activation-only

Si el informe muestra PASS_ACTIVATED_EDITOR, el editor oficial ha ejecutado nuestro método mínimo en un proyecto limpio sin paquetes adicionales. No equivale a una prueba de renderizado. Para ejecutar después el laboratorio completo:

   py -3.11 servidor_v2/unity_r1/r13/local_qa.py --version 2022.3.62f1 --out .\Unity-R13-Resultados

El script comprueba primero la activación ejecutando un método real del editor y verificando su versión. Si pasa, genera otra copia limpia, ejecuta el editor oficial con PlayMode, conserva el XML y los logs en tu equipo, verifica la versión exacta y todos los casos, y crea report.json. Si falta el editor, la licencia, paquetes, compilación o gráficos, devuelve HOLD y un diagnóstico fijo; no declara aprobado. Un resultado local es evidencia del equipo, no certificación automática de una distribución comercial. Comparte únicamente report.json si quieres revisar los resultados; revisa el XML y elimina datos privados antes de compartirlo. Nunca compartas credenciales, archivos de licencia ni logs sin revisar.

## Mono e IL2CPP con OPUS auténtico

Si tienes el Servidor.exe R46 exacto (SHA256 dad7c3eee4e8a9ce74732d365973c29c4514719045f8259250bef7098955f98f), se puede ejecutar todo desde un entorno virtual local:
   
   py -3.11 -m venv .venv
   .\.venv\Scripts\python.exe -m pip install pyinstaller==6.16.0 ctranslate2==4.6.0 sentencepiece==0.2.1
   .\.venv\Scripts\python.exe servidor_v2/unity_r1/r13/local_qa.py --version 2022.3.62f1 --out .\Unity-R13-Completo --standalone --servidor-r46 "C:\ruta\Servidor.exe"

No se ejecuta el R46 original, solo se leen 16 archivos de modelos verificados. Se construye un trabajador local a partir del código Unity, se compilan las dos variantes del juego de laboratorio y se exige la evidencia de framebuffer, controles originales, valores dinámicos, memoria, cierre y restauración. Sin subida de ejecutables, modelos ni credenciales. El informe final solo marca cada backend que realmente haya pasado.

## Ruta alternativa: CI hospedado

GameCI documenta https://game.ci/docs/github/activation/. Configura en GitHub Secrets, directamente y únicamente si tienes autorización: Personal (UNITY_LICENSE + UNITY_EMAIL + UNITY_PASSWORD), Pro serial (UNITY_SERIAL + UNITY_EMAIL + UNITY_PASSWORD), o servidor flotante accesible (UNITY_LICENSING_SERVER). No mezcles métodos. El preflight distingue presencia/completitud; no prueba que las credenciales sean válidas. No se recogen ni imprimen valores. La activación real la realiza GameCI. No conectar un runner personal persistente a un repositorio público; GitHub desaconseja esa configuración https://docs.github.com/en/actions/reference/security/secure-use.

## Alcance

Seis perfiles existentes 2019.4.40f1, 2020.3.48f1, 2021.3.45f1, 2022.3.62f1, 2023.2.20f1, 6000.0.62f1. Los cuatro modernos incluyen ruta standalone; los dos transicionales tienen PlayMode. No se certifican todas las versiones ni se desbloquea la instalación hasta obtener evidencia nativa. Los perfiles anteriores a 2019 siguen pendientes. El paquete es código de laboratorio, no un instalador del producto.
