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

## Regresión corregida: preparación frente a dibujo (draw-call-v2)

La edición comprobada informó 113 eventos rechazados, cero capturas y
recursos originales intactos. En la función de expansión se incrementan
las dos ranuras de argumentos del llamador hasta los terminadores NUL.
La validación anterior esperaba allí el puntero de inicio y rechazaba las
frases válidas. El adaptador ahora intercepta ambas llamadas de dibujo
justo antes de entrar al renderer, cuando se han apilado sus diez
argumentos nuevos, y restaura en los puntos de retorno ya verificados.
Valida la geometría exacta del frame, el escenario y el objeto del
diálogo, los cuatro punteros del objeto y el búfer esperado. No se
relajan las comprobaciones de memoria ni se restauran parches persistentes.

El diagnóstico agrega `profile=draw-call-v2`, `bound` (búferes
validados) y `reject_reasons` (contadores por causa, sin textos ni datos
privados). La prueba x86 de Windows simula el avance de los argumentos
de expansión y usa los diez argumentos reales de un renderer neutro,
para ambas rutas, con la misma función de validación que el lanzador.

## Cobertura de diálogo (draw-call-v2.1)

El punto de dibujo y los límites de memoria de draw-call-v2 no cambian.
El trabajador separa los glifos CP932 de pausa de las palabras: una nota
tras puntuación ya no oculta el límite de una frase. Normaliza signos
conocidos, revalida entradas antiguas de SQLite y recupera interjecciones
puras sin tratar un eco de puntuación como traducción. Una cláusula
rechazada puede reintentarse en hasta tres segmentos con límites
naturales; todos deben pasar la validación antes de dibujar el conjunto.
Los controles desconocidos, caracteres no verificados y salidas que no
caben conservan el original. No se amplían ni se escriben los recursos.
El contador de rechazos incluye códigos diferenciados de origen,
trabajador y codificación final, sin guardar textos en el diagnóstico.
La cifra de dibujos no representa líneas únicas ni certifica calidad
semántica. La última salida anormal se conserva como historial separado.

## Cobertura de diálogo (draw-call-v2.2)

En una sesión real se registraron 102 capturas, 91 sustituciones y 11
resultados sin cambio léxico. El último rechazo fue una interjección
válida en ambos idiomas. Las expresiones neutrales autónomas se
conservan sin contarlas como traducción ni como fallo; pueden formar
parte de una frase compuesta traducida íntegramente. El informe
distingue `preserved` de `failed`. Un eco léxico no neutral sigue siendo
un rechazo; se admite un reintento contextual limitado únicamente cuando
cada segmento de salida corresponde y pasa la validación.

Se verificó estructuralmente en el recurso English una secuencia de
puntuación inválida CP932 `81 01` (cinco entradas). Se permite únicamente
esa secuencia entre caracteres ASCII imprimibles, normalizada a un
separador ASCII en la copia lingüística. No se reemplaza ningún byte
del recurso ni se amplía la lista de otros controles. Los códigos de
control restantes se distinguen sin publicar textos. Los stutters
de una sola palabra pueden reintentarse sin duplicar la inicial y
reconstruirla después de validar la salida. La ejecución nativa y la
restauración permanecen idénticas a la versión anterior.

## Continuidad de sesión (draw-call-v3)

La sesión anterior terminó con 348 sustituciones restauradas, 9 esperas
agotadas y un trabajador que dejó de responder. El último ID solicitado
no coincidía con el último resultado. El código histórico de error
`IA_MODELO_INACCESIBLE` agrupaba también errores generales de archivos;
no basta para afirmar que los pesos OPUS se dañaron.

El dibujo no espera el arranque ni la inferencia durante 8/30 segundos.
Las respuestas listas se leen por el SHA del texto exacto desde un
canal de sesión separado. Si no están listas, la espera prevista es
750 ms como máximo; se reanuda el juego con el original y OPUS sigue
trabajando. Los resultados pendientes son distintos de un rechazo.
El trabajador anticipa hasta doce entradas siguientes de la tabla
verificada cuando la posición se identifica, con lectura prioritaria
de la petición actual después de cada inferencia. Los resultados
positivos de la sesión se publican como archivos nuevos, sin depender
de sustituir el buzón de diagnóstico. Los errores de acceso al buzón
se reintentan sin repetir la inferencia ni finalizar el proceso.
Se permite hasta tres intentos de relanzamiento del trabajador
propio, fuera de una llamada de dibujo y conservando SQLite.

El nuevo directorio de sesión se limita a 4096 respuestas y se limpia
por nombres de archivo verificados al iniciar o restaurar. No se elimina
la memoria persistente. El perfil sigue utilizando los mismos cuatro
puntos de dibujo y restauración; el historial nativo almacena el texto
original, por diseño. Una traducción anticipada no es garantía de que
la siguiente rama narrativa coincida ni de que toda entrada nueva se
muestre traducida al primer dibujo en un equipo lento.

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
