set -eu
adb install -r app/build/outputs/apk/debug/app-debug.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
python ../pc/emulator.py
adb exec-out run-as pe.conectar.piloto cat files/inicio.png > Inicio.png
python -c "from PIL import Image; im=Image.open('Inicio.png'); im.verify()"
