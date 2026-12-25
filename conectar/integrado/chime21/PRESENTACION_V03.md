# Motor 21 — Chime CFSI, presentación V0.3 integrada

El usuario confirmó que V0.2 modificaba textos pero estos se veían como
secuencias incoherentes. No hay captura de los caracteres ni confirmación
del origen. Un catálogo GNU MO aceptado por el lector estándar no demuestra
que el lector del juego o su fuente puedan presentarlo correctamente.

## Dos caminos de diagnóstico, desde Chime IA.exe

* Instalar únicamente desde Servidor.exe, botón CHIME CFSI junto a SIGLUS.
  Los otros 20 motores pertenecen a la compilación auténtica Unity R17 /
  WOLF V35.1; se conservan los dos trabajadores incrustados y el ZIP de
  recursos/modelos byte por byte. El nuevo ejecutable se incluye en Servidor
  y se genera junto a ReZERO-TPT.exe, nunca como entrega aparte.
* Cerrar el juego y abrir Chime IA.exe. Sí: modo de presentación estable,
  solo etiquetas ASCII de longitud exacta. No: control, mismo catálogo
  original inglés sin un solo byte modificado. Ambos modos usan el CFSI
  suplementario; se retira al cerrar si no sigue el juego abierto.
* Por ejemplo se esperan Ajustes, Anular, Guia, Leer y Archivo donde
  existan esas coincidencias exactas y no haya datos alias. No se alteran
  tablas, punteros, tamaños, claves, otros valores, hash ni fuentes.
* Se reconoce y migra la prueba V0.2 solo si coincide byte por byte. Un
  paquete de otra modificación no se sobreescribe. Se conservan los archivos
  originales, archivos de guardado y los paquetes de audio.
* Para abrir el juego sin ningún paquete propio, ejecutar Chime IA.exe con
  argumento --original. Para retirar un paquete propio sin jugar, --restaurar.
* El diagnóstico incluye modo, conteo de candidatos y huella del catálogo;
  se lee desde Estado / Diagnóstico del servidor, y reside en
  IA Traductora/.local/CHIME/diagnostico.json. No contiene textos del juego.

Si el control intacto también muestra letras raras, el montaje del paquete o
la resolución del recurso es la cuestión que debe investigarse. Si control
funciona y modo estable no, revisar la interpretación de cadenas/glyphs. Si
ambos funcionan, incorporar traducciones variables, controles y OPUS. Esta
revisión todavía no habilita OPUS completo, sustitución dinámica ni F10.
No se marca presentación correcta sin la prueba real del usuario.
