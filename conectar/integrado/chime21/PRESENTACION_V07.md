# Chime CFSI V0.7 — motor 21
- Corrige la interferencia probable de la ventana diagnóstica con la pantalla
  completa: no se superpone una ventana externa a pantalla completa o modo
  sin bordes. En ventana decorada, panel superior derecho, sin activar foco y
  con clics transparentes; espera geometría estable, no reclama z-order
  repetidamente. F10, F9 y Ctrl+Mayús+T conservados.
- Las traducciones verificadas sobre el catálogo se aplican únicamente cuando el
  juego mantiene el primer plano estable. La traducción y el diario continúan
  independientemente del panel; alternativa --sin-panel y --estatico-sin-panel.
- Corrige las etiquetas del menú NEW GAME, LOAD GAME, QUIT y OPTIONS, incluida
  la sustitución de traducciones anteriores del diario para esas etiquetas.
- Migra exclusivamente el recibo y lanzador auténticos V0.6; conserva memoria,
  modelos y partidas. Los 20 motores previos y su payload no cambian.
- Prueba neutral de geometría/debounce y modos pantalla completa; prueba
  Windows de creación, banderas de clics transparentes y no activación.
  No equivale a probar el juego real ni garantiza estabilidad de la presentación
  del modo de pantalla completa, que deberá comprobarse en el equipo del jugador.
