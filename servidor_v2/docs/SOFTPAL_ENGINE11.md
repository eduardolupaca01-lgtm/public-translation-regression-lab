# Motor 11 SoftPAL — sustitución nativa experimental

El parche persistente anterior produjo una salida 0xC0000005. El siguiente
adaptador de lectura y subtítulos tuvo una sesión con siete capturas, siete
resultados y salida normal, pero no sustituyó el texto del cuadro original.
Este cambio retira esa ventana de traducción.

## Ruta de juego

- Script.src, TEXT.DAT, POINT.DAT, ejecutable y partidas no se publican ni
  modifican. Un recibo antiguo instalado solo puede migrar restaurando los
  dos originales verificados.
- El perfil experimental es exclusivo de la edición x86 verificada por SHA
  del ejecutable y de PAL.dll, firmas de cuatro sitios de ejecución y contexto
  nativo del escenario. El launcher controla únicamente su proceso hijo.
- Se interceptan dos rutas de dibujo (nuevo diálogo y fragmento añadido).
  Antes del dibujo se consulta OPUS/SQLite y se sustituye temporalmente
  el búfer acotado de diálogo; el dibujo lo hace SoftPAL. Inmediatamente
  después del dibujo se restaura y verifica el contenido anterior, antes
  de que el motor continúe. No hay modificación de código ni inyección DLL.
- Las frases compuestas se traducen por oraciones; se rechazan resultados
  incompletos, códigos de control desconocidos, bytes no representables y
  textos que exceden el búfer. El motor de fuente de esta edición solo usa
  ASCII seguro por ahora, por lo que se transliteran los acentos y la ñ.
- Una falta de respuesta tiene tiempo máximo y conserva el original. No se
  exige abrir el juego dos veces. F10 solo muestra diagnóstico; el UI de
  Servidor copia una sola instantánea actualizada, sin duplicar registros.
- El recibo permanece ready/0: significa que no hay cambios en archivos,
  no que no se dibujó español. Las métricas native_replacements y restored
  contabilizan dibujos con reemplazo y devolución del búfer.

## Validación y límites

El CI usa un grafo de escenario sintético y un ejecutable neutro x86 para
verificar la sustitución temporal y restauración con APIs WOW64 en Windows,
además de las pruebas del trabajador congelado e invariancia de recursos.
No se distribuyen archivos originales del juego.

Requiere validación visual en la edición real: no se certifica que todos los
diálogos ajusten al cuadro, que todas las traducciones sean semánticamente
perfectas, ni que otras rutas como opciones, historial, menú o ventanas modales
estén traducidas. La lógica de restauración evita agrandar la tabla nativa y
mantener textos alterados entre llamadas. El modo es experimental; la presencia
de métricas sin verificar una sesión del juego no basta para certificarlo.
