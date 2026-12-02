# Unity R1 — plan de prueba piloto reversible

Este procedimiento cubre los perfiles nativos piloto disponibles: Windows Mono x86/x64 con BepInEx 5.4.23.6 y Windows/Linux IL2CPP x64 con BepInEx 6.0.0-be.793 existente. No certifica otros runtimes, arquitecturas, loaders ni plataformas.

## Antes de iniciar

- Usar una copia completa del juego en una carpeta distinta a la instalación original.
- El usuario selecciona una sola copia independiente del juego y confirma esa selección. Unity R1 valida el ejecutable y la carpeta de datos antes de instalar; no solicita un segundo EXE original.
- Cerrar el juego y cualquier launcher que mantenga sus archivos abiertos.
- Tener el Servidor ejecutándose con su instancia OPUS local real y su validador semántico.
- Verificar que el paquete Windows x86/x64 fue descargado del artefacto de CI y que el hash del plugin coincide con su manifiesto.
- Para este procedimiento Mono, no continuar si el backend es ambiguo, existe conflicto entre fuentes principales de versión, la arquitectura no está soportada o el cargador es incompatible. Si la versión exacta no aparece o solo hay evidencia secundaria, solo se permite un piloto reversible cuando plataforma, Mono, arquitectura y hash del ejecutable estén verificados y el usuario confirme una copia independiente. Ese piloto nunca certifica el perfil. Para IL2CPP, seguir la sección específica.

## Ejecución

1. En la pestaña UNITY, selecciona el EXE de la copia en el único campo visible. Pulsa INSTALAR TRADUCTOR; el Servidor inspecciona ese mismo juego, solicita una confirmación de que es una copia independiente y realiza la instalación reversible en esa misma carpeta. No aparece un segundo selector.
2. Confirmar por separado que se acepta un piloto reversible en esa copia. La confirmación no certifica compatibilidad.
3. Ejecutar la detección y guardar el informe: versión Unity, plataforma, Mono, arquitectura, cargador y SHA-256.
4. Instalar BepInEx 5.4.23.6 y UnityR1.Mono.dll. El instalador debe verificar hashes, no sobrescribir archivos existentes y registrar el manifiesto de restauración.
5. Iniciar la preparación. Confirmar que se inventarían recursos, que OPUS local procesa la cola y que el servicio escucha solo en 127.0.0.1.
6. Esperar a que termine el lote inicial o usar Jugar ahora. Los textos restantes deben continuar preparándose en segundo plano.
7. Abrir el juego y comprobar uGUI, TextMeshPro (propiedad text y SetText(string, ...)), TextMesh, NGUI UILabel y UI Toolkit TextElement cuando estén presentes.
8. En IMGUI, comprobar GUI.Label y GUILayout.Label con argumentos string y GUIContent; confirmar que los iconos y tooltips se conservan.
9. Provocar un texto que no exista en los recursos inventariados: durante la partida debe conservar el original, no entrar en una cola OPUS ni iniciar inferencia; el cache miss debe quedar registrado como brecha de inventario para corregir el pre-scan en una preparación posterior.
10. Repetir el mismo texto en varios frames y superficies para comprobar que los lookups cache-first no generan trabajos duplicados ni inferencia durante la partida. En la fase de preparación, comprobar la deduplicación y que una respuesta obsoleta no se aplica a una versión posterior del recurso.
11. Confirmar que InputField, TMP_InputField, NGUI UIInput y UI Toolkit TextField siguen editables; que números, placeholders, etiquetas y saltos de línea se conservan; y que el texto que no cabe mantiene el original sin modificar geometría.
12. Jugar durante al menos 15 minutos, cambiar escenas y abrir/cerrar menús para comprobar estabilidad, memoria y ausencia de errores repetidos.
13. Cerrar el juego normalmente. Esperar a que el worker OPUS y el servicio local terminen.
14. Ejecutar restauración. Debe eliminar solo los archivos instalados por Unity R1 cuyos hashes sigan coincidiendo; ante cualquier conflicto debe detenerse sin borrar datos ajenos.


## Piloto IL2CPP — Windows/Linux x64

1. Preparar una copia completa del juego en una carpeta separada de la instalación original y seleccionar su EXE. El host valida el ejecutable y el probe busca la carpeta de datos Unity; la interfaz solicita confirmación expresa de que se seleccionó una copia, pero no compara automáticamente el EXE con una ruta original.
2. Confirmar expresamente el modo piloto. La confirmación permite una prueba reversible, no certifica compatibilidad.
3. Verificar backend IL2CPP y arquitectura x64.
4. Confirmar que el juego ya contiene BepInEx 6.0.0-be.793: BepInEx/core/BepInEx.Unity.IL2CPP.dll, BepInEx/core/BepInEx.Core.dll, BepInEx/LogOutput.log con la versión exacta y Doorstop nativo (winhttp.dll o libdoorstop.so).
5. Si el loader falta, está en otra versión o falta un componente, abortar sin escribir archivos. Unity R1 no instala ni actualiza BepInEx 6.
6. Instalar solo UnityR1.IL2CPP.dll y el marcador/recibo R1. Verificar que el hash del plugin coincide con el paquete.
7. Iniciar el juego y comprobar que BepInEx carga el plugin, Il2CppInterop se inicializa y el runner ejecuta el Pump en el hilo principal.
8. Probar las superficies UI presentes, los controles editables, las dimensiones y los textos incluidos en el inventario previo se presenten desde SQLite; los cache miss conserven el original sin iniciar traducción durante el juego.
9. Confirmar que no se ejecuta inferencia en el hilo de Unity y que los fallos conservan el texto original.
10. Cerrar el juego, detener el worker y el servicio, y restaurar. Solo se deben retirar el plugin y el marcador creados por Unity R1; BepInEx 6 y Doorstop deben permanecer intactos.

## Evidencia que debe guardarse

- Informe de detección anterior a la instalación.
- Clave exacta del perfil y estado pilot.
- Hash SHA-256 del paquete, del plugin y del ejecutable.
- Recibo de preparación con cantidad de recursos encontrados, preparados, pendientes y rechazados.
- Contadores de textos inventariados, preparados, pendientes, cache hits, cache miss, rechazados y errores de lectura.
- Evidencia de cada superficie UI presente y de que los controles de entrada se excluyeron.
- LogOutput.log de BepInEx y log del Servidor/OPUS, sin tokens ni secretos.
- Capturas del mismo menú o diálogo antes/después, sin incluir datos privados.
- Resultado de restauración y listado de archivos retirados.
- Incidencias: escena, texto, idioma, framework UI, versión Unity y pasos para reproducir.

## Criterio de aceptación

El piloto solo se considera satisfactorio si el juego inicia y cierra sin errores, las superficies presentes se traducen correctamente, ningún cache miss invoque traducción durante la partida y los textos inventariables estén preparados antes del juego, el resultado reemplaza el texto en el mismo control, los campos editables no se alteran, los fallos conservan el original, el OPUS real responde localmente y la restauración termina sin conflictos.

Un piloto satisfactorio aporta evidencia para solicitar la certificación de ese perfil exacto. No certifica automáticamente otras versiones Unity, arquitecturas, juegos, frameworks UI ni IL2CPP.


## Diagnóstico que debe enviarse cuando una prueba falle

Si la detección, instalación, preparación, carga del plugin, traducción en partida o restauración falla:

1. No repitas la instalación sobre la misma copia si el estado de restauración indica conflicto o si el juego puede seguir abierto.
2. En la pestaña UNITY, pulsa **Copiar diagnóstico** y conserva el registro completo, incluido el bloque `UNITY_R1_DIAGNOSTIC_JSON` cuando exista.
3. Indica el identificador/versión del Servidor, versión Unity detectada, Mono o IL2CPP, arquitectura, versión del loader y el botón/etapa en que ocurrió el fallo.
4. Indica si el juego llegó a abrirse, si se cerró normalmente y si la restauración terminó o quedó bloqueada.
5. Adjunta una captura del mensaje visible si ayuda a reproducirlo. No envíes el EXE del juego, partidas guardadas, tokens ni archivos privados del juego.

El diagnóstico estructurado está diseñado para omitir tokens y rutas absolutas. Si el worker falla antes de emitir JSON, el registro incluye el código de salida y un resumen de stderr filtrado. El diagnóstico sirve para corregir el motor y añadir una regresión reproducible; no se certifica el perfil hasta repetir la prueba real con éxito.

