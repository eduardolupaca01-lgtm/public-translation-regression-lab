# Motor 22 Unreal V0.2 · Diálogos completos

La interfaz general V0.1 fue reportada como traducida; diálogos no. El perfil del título Dice se mantiene limitado a la compilación identificada por las huellas del motor 22. El perfil se verificó mediante inspección privada de los recursos de prueba, sin incorporar contenidos del juego al repositorio.

- 39 escenarios TAB, 9171 posiciones no vacías, 8775 superficies únicas.
- La aventura usa widgets por carácter, no un único UMG TextBlock por mensaje. El historial también divide caracteres. Los widgets de carácter y furigana no se utilizan como entradas independientes.
- Los metadatos reflejados identifican LoadMessageData (salida TArray<FString>), AdventureBase.MessageData (TArray<FString>), TalkStart, ParseTalk y SetTextRow. Se han añadido rutas candidatas tipadas para sustituir textos completos antes de dividirlos, conservando etiquetas de voz, nombres y comandos.
- Memoria OPUS previa reutilizada, prioridad por escenario activo y siguientes frases, preparación inicial acotada a 15 s. Se publican las equivalencias de frases completas antes de lanzar el juego y durante la sesión.
- F10 y diagnóstico local: estado del loader, hooks de diálogo registrados, llamadas Load/Talk/Parse/Row, capturas y sustituciones ADV, apertura preparada/total.
- Actualización desde V0.1 solo de launcher y recibo propios verificados; se conservan los originales, OPUS y memoria. El servidor toma la misma base Chime V0.12 con los 21 motores anteriores intactos.
- Las pruebas neutrales incluyen reproducción de slots y comandos, publicación de mensajes completos y ejecución real del puente Lua con objetos Unreal simulados. No prueban que el runtime efectivamente se cargue en una partida Windows ni que el motor acepte el PAK suplementario en cada escena. Esas rutas requieren confirmación del usuario con el juego real. No se modifica el ejecutable original ni se reconstruyen archivos IoStore.
