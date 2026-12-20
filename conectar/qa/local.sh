set -eu
adb shell getprop ro.product.cpu.abilist
adb install -r ../Conectar.apk
adb install -r app/build/outputs/apk/androidTest/debug/app-debug-androidTest.apk
adb shell am instrument -w pe.conectar.local.test/com.winlator.LocalTest | tee informe.txt
adb exec-out run-as pe.conectar.local cat files/inicio.png > ../Inicio.png
grep -q 'LOCAL_OK_20_ZIP_RAR_PARTIDAS' informe.txt
