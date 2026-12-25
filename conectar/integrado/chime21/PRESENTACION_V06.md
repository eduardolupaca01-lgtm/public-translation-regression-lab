# Chime CFSI — motor 21 / V0.6
Integrado a la base exacta del servidor de 20 motores; conserva el payload,
trabajadores y perfiles previos. Solo instala Chime IA.exe desde Servidor.

- Priorización por correspondencia exacta entre claves del catálogo y guiones
  ASB; arranque, menú y escenarios en orden. Todo el catálogo queda en cola.
- Panel morado automático, F10, F9 y Ctrl+Mayús+T; diagnóstico de visibilidad,
  pintados, activaciones y comprobaciones de primer plano.
- Recibo .ia-chime-install-v2 con huellas de ejecutable, catálogo, lanzador y
  dependencias. Migración desde lanzadores V0.4 y V0.5 autenticados.
- Catálogo dinámico experimental únicamente para el ejecutable exacto
  comprobado. Reserva privada de valores singulares; comprueba claves y
  contenido de cada ranura antes de escribir. No modifica código ni punteros.
  Conserva traducciones sin aplicar en memoria local. El contador RAM indica
  escrituras verificadas, no que se hayan dibujado en pantalla.
- Alternativa --estatico para comparar sin reservar ni escribir en memoria.
  Los paquetes originales, imágenes, voces y partidas no se modifican.
- Pruebas neutrales y de Windows con datos sintéticos. La ejecución en el
  juego real queda pendiente de la prueba en el equipo del jugador.
