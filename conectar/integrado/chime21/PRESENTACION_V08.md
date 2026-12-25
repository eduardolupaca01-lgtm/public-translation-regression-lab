# Chime CFSI V0.8 — motor 21
- F10 solicita mostrar el panel cuando todavía está oculto o espera geometría
  estable; solo lo oculta cuando realmente está visible. La geometría real
  admite ventanas SDL con estilo parcial, conservando guardia de monitor
  completo, clic transparente, no activación y debounce de foco.
- Diagnóstico por estado de presentación (contadores de modos, solicitud y
  fallos de mostrar). No implica verificación en el juego real.
- Prioridad de escenas por coincidencia exacta y vista de búsqueda normalizada
  de claves con contexto evNN y saltos físicos. Nunca modifica los bytecodes,
  claves originales, ni la traducción en sí; se usa exclusivamente para ordenar.
- Inventario de todos los miembros del paquete CFSI y de tipos de recurso,
  distinguendo catálogos, referencias de guiones, candidatos gráficos por
  idioma, layouts, objetos y otros formatos. No dice que imágenes o formatos
  pendientes estén traducidos. Reportes locales cobertura-recursos.json y
  pendientes-catalogo.json además de fallos-catalogo.json.
- Actualización del recibo auténtico V0.7 sin borrar memoria ni partidas.
- Los otros 20 motores y el payload local se preservan de forma byte-exacta.
