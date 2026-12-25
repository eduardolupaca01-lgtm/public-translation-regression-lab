# Motor 22 Unreal V0.3 — corrección del cierre de V0.2

## Evidencia privada de partida
El diagnóstico de V0.2 confirmó runtime boot-observed, 20 sustituciones nativas UMG, 692 entradas de catálogo aplicadas, 52 slots de diálogo preparados antes del arranque, 48/48 prioritarios, 0 sustituciones ADV registradas y código de salida 3. El log real contiene:
`Error executing hook pre-callback /Script/KinoshitaLib.RyohInterpreterBase:LoadMessageData: [push_boolproperty] data pointer is nullptr`.
La llamada recibe parámetros de salida de Blueprint. UE4SS prepara todos los parámetros reflejados antes de ejecutar la función Lua, incluso si el pre-callback no hace nada; pcall no intercepta una violación de acceso nativa. Otra función con parámetros de salida, ParseTalk, queda excluida preventivamente.

## Corrección
- No registrar LoadMessageData ni ParseTalk. La lista cerrada de candidatos ADV conserva TalkStart y SetTextRow, sin FUNC_HasOutParms en la metadata PE, y usa exclusivamente pre-callbacks tipados. El primer método prioriza y sustituye elementos existentes del array MessageData; el segundo usa el texto de entrada completo. No se cambian tamaños de arrays, offsets ni el ejecutable.
- Conserva las rutas UMG, los PAK reversibles, OPUS local y la memoria del juego.
- El F10 informa 2 hooks candidatos, modo de ejecución, capturas y reemplazos ADV. Se guarda la última fase nativa y se clasifica el fallo. Si V0.3 falla, el siguiente arranque reduce los hooks ADV y, ante un segundo fallo, usa solo la capa estática. Las opciones explícitas siguen disponibles.
- La memoria real de la prueba anterior permite preparar las 400 filas elegibles del escenario inicial en inglés. Relectura del PAK construido con esa memoria confirma que se conservaron slots y comandos. No incorpora ninguna frase del juego, memoria privada ni traducción al repositorio.
- Migración verificada desde V0.1 y V0.2; mismo servidor de 22 motores. La compilación compara los 21 motores anteriores y su paquete con la base exacta.

## Validación pendiente
Pruebas locales de Lua con objetos Unreal simulados comprueban que solo se registran las dos funciones sin parámetros de salida. El fallo concreto de V0.2 queda eliminado del código de registro. Aún falta verificar ejecución en una partida Windows real, render de los diálogos y comportamiento de los demás escenarios. Los hooks siguen siendo candidatos, no garantía de ausencia de otros fallos.
