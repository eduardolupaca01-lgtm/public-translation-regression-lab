# Unity RA08 Fix9 — arranque Mono y frases completas animadas

Base: Fix8 4f9e2124a23f5f4c9dfb3be1652eaee120b4fc8d. Conservar la captura incremental que el propietario confirmó que resolvió las pausas del juego de movimiento. Ningún archivo, diálogo, fuente, partida o credencial del propietario se publica.

## Evidencia y alcance
En la memoria del último archivo de diagnóstico disponible hay varias entradas del mismo diálogo con el límite entre texto visible y texto transparente desplazado letra a letra. El trabajador estaba traduciendo cada fragmento, incluso palabras partidas, en vez de una unidad completa. El analizador anterior trataba también narraciones completas entre signos angulares como etiquetas. Son dos problemas distintos.

Los paquetes de dos juegos Mono sin HUD no incluyen System.Net.Http; uno tampoco incluye System.Runtime.Serialization. El complemento dependía de ambos. Es una incompatibilidad potencial comprobable del empaquetado, no una confirmación del error exacto de inicio: no hay un registro de arranque independiente de cada uno de esos dos juegos. Los archivos repetidos BepInEx.rar/IA Traductora.rar no se pueden atribuir a todas las sesiones simultáneamente.

## Implementación compartida
- Reconocer únicamente el patrón de escritura con un único sufijo transparente de color y sin etiquetas anidadas. Enviar el texto completo una sola vez y conservar el original animado hasta que el escritor termine de mostrarlo. No borrar etiquetas arbitrarias, no revelar texto intencionadamente oculto, no escribir una respuesta obsoleta en el siguiente diálogo.
- Separar narración literal entre <...> de etiquetas de formato. Conservar delimitadores, controles, argumentos y números. Lenguaje, conteo visible y comprobación de glifos usan vocabulario de etiquetas real; comandos desconocidos de una palabra permanecen protegidos.
- Puente local sin dependencia System.Net.Http ni System.Runtime.Serialization: HTTP de System.dll exclusivamente en el hilo del puente y codec JSON de DTO conocidos con límites, campos permitidos, UTF-8 estricto y rechazo de claves duplicadas. No descargar bibliotecas del juego ni introducir resoluciones de tipos arbitrarios.
- Registro del componente TMP al dibujar y recuperación acotada de invalidaciones transitorias del recorrido de escena. No vuelve la búsqueda global por cada cambio de texto. Los límites de capacidad y errores de API no se ignoran. Se cuentan fallos de descubrimiento en el diagnóstico.
- Preparación opcional mientras existe descubrimiento o trabajo real con plan vacío. Un hueco momentáneo de cola no cierra inmediatamente el indicador; espera una quietud de dos segundos, sin superar 25 segundos ni reiniciar por diálogo. Un plan estático completo en memoria sigue sin imponer una espera vacía.
- Categorías de arranque por tipo de excepción, sin rutas ni textos privados.

## Validación y límites
Aplicar tools/apply_ra08_live_fix9.py dos veces antes de cada test/build. Compone todas las revisiones anteriores y verifica recibos SHA. Los contratos prueban JSON estricto, socket local real, escritura letra a letra con una sola solicitud, no exposición anticipada, cambio de diálogo y preparación. La inferencia genuina se valida en el laboratorio empaquetado; este no sustituye juegos reales.

Esta revisión es común a las familias Mono ya autorizadas, no una lista de juegos. No implementa todavía un paquete IL2CPP real ni puede convertir un cargador Mono en IL2CPP. La validación de metadatos incompletos no se omite. La extracción de todos los tipos de guion serializado y la lectura de todo StreamingAssets no se considera terminada. Un plan vacío no demuestra ausencia de texto; la nueva captura tampoco garantiza precarga de frases que el juego aún no ha cargado.

Se conservan modelos OPUS, memoria, carpeta IA Traductora, restauración y contraseña existente; no se modifica lógica de otros motores. Usar copia limpia y cerrada para probar un paquete distinto, conservar el instalador anterior y no borrar manualmente memorias. No hay promesa de compatibilidad universal ni de completar todo el juego en 25 segundos.
