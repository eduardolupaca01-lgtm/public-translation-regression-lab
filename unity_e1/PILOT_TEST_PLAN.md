# Unity E1 — plan de prueba piloto reversible

Este procedimiento valida el primer perfil implementado: Windows x86/x64 + Unity Mono + BepInEx 5.4.23.6. No se aplica a IL2CPP, Linux, macOS ni a versiones que no coincidan con el perfil detectado.

## Antes de iniciar

- Usar una copia completa del juego en una carpeta distinta a la instalación original.
- La copia debe conservar el mismo ejecutable y al menos un marcador de datos Unity con el mismo SHA-256 que el original. E1 verifica ambos puntos antes de permitir el piloto.
- Cerrar el juego y cualquier launcher que mantenga sus archivos abiertos.
- Tener el Servidor ejecutándose con su instancia OPUS local real y su validador semántico.
- Verificar que el paquete Windows x86/x64 fue descargado del artefacto de CI y que el hash del plugin coincide con su manifiesto.
- No continuar si la detección devuelve IL2CPP, backend ambiguo, versión ambigua, arquitectura no soportada o un cargador incompatible.

## Ejecución

1. Seleccionar el ejecutable de la copia y la ruta del juego original usada como referencia de copia.
2. Confirmar por separado que se acepta un piloto reversible en esa copia. La confirmación no certifica compatibilidad.
3. Ejecutar la detección y guardar el informe: versión Unity, plataforma, Mono, arquitectura, cargador y SHA-256.
4. Instalar BepInEx 5.4.23.6 y UnityE1.Mono.dll. El instalador debe verificar hashes, no sobrescribir archivos existentes y registrar el manifiesto de restauración.
5. Iniciar la preparación. Confirmar que se inventarían recursos, que OPUS local procesa la cola y que el servicio escucha solo en 127.0.0.1.
6. Esperar a que termine el lote inicial o usar Jugar ahora. Los textos restantes deben continuar preparándose en segundo plano.
7. Abrir el juego y comprobar uGUI, TextMeshPro (propiedad text y SetText(string, ...)), TextMesh, NGUI UILabel y UI Toolkit TextElement cuando estén presentes.
8. En IMGUI, comprobar GUI.Label y GUILayout.Label con argumentos string y GUIContent; confirmar que los iconos y tooltips se conservan.
9. Provocar un texto que no exista en los recursos inventariados: debe conservar el original al aparecer, entrar una sola vez en la cola OPUS y sustituirse en el mismo control cuando la traducción válida esté lista, sin repetir la escena ni crear una ventana adicional.
10. Repetir el mismo texto en varios frames y superficies para comprobar deduplicación. Cambiar el texto antes de que llegue OPUS y confirmar que no se aplica una traducción obsoleta.
11. Confirmar que InputField, TMP_InputField, NGUI UIInput y UI Toolkit TextField siguen editables; que números, placeholders, etiquetas y saltos de línea se conservan; y que el texto que no cabe mantiene el original sin modificar geometría.
12. Jugar durante al menos 15 minutos, cambiar escenas y abrir/cerrar menús para comprobar estabilidad, memoria y ausencia de errores repetidos.
13. Cerrar el juego normalmente. Esperar a que el worker OPUS y el servicio local terminen.
14. Ejecutar restauración. Debe eliminar solo los archivos instalados por E1 cuyos hashes sigan coincidiendo; ante cualquier conflicto debe detenerse sin borrar datos ajenos.

## Evidencia que debe guardarse

- Informe de detección anterior a la instalación.
- Clave exacta del perfil y estado pilot.
- Hash SHA-256 del paquete, del plugin y del ejecutable.
- Recibo de preparación con cantidad de recursos encontrados, preparados, pendientes y rechazados.
- Contadores de textos observados, cache hits, runtime enqueued, traducciones válidas, deduplicaciones y fallos.
- Evidencia de cada superficie UI presente y de que los controles de entrada se excluyeron.
- LogOutput.log de BepInEx y log del Servidor/OPUS, sin tokens ni secretos.
- Capturas del mismo menú o diálogo antes/después, sin incluir datos privados.
- Resultado de restauración y listado de archivos retirados.
- Incidencias: escena, texto, idioma, framework UI, versión Unity y pasos para reproducir.

## Criterio de aceptación

El piloto solo se considera satisfactorio si el juego inicia y cierra sin errores, las superficies presentes se traducen correctamente, un texto no inventariado se traduce durante su primera aparición sin repetir la escena, el resultado reemplaza el texto en el mismo control, los campos editables no se alteran, los fallos conservan el original, el OPUS real responde localmente y la restauración termina sin conflictos.

Un piloto satisfactorio aporta evidencia para solicitar la certificación de ese perfil exacto. No certifica automáticamente otras versiones Unity, arquitecturas, juegos, frameworks UI ni IL2CPP.
