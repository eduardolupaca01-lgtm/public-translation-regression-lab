# SIGLUS LIVE — opciones y diálogos en tiempo de ejecución

SIGLUS LIVE es un adaptador nativo x86 para el motor SIGLUS. Se instala junto al juego original: no crea una segunda copia, no sustituye el ejecutable del motor y no modifica los paquetes de escena durante el flujo normal.

## Flujo de instalación y arranque

1. En Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona el ejecutable SIGLUS x86 de la instalación completa.
3. Pulsa **2. INSTALAR TRADUCTOR**.
4. El Servidor verifica la identidad del juego e instala el launcher, el hook x86 y el trabajador OPUS con sus huellas SHA-256.
5. En la carpeta original, abre `SIGLUS IA.exe`. El launcher instala el hook y permite que el motor original continúe sin esperar a que OPUS termine de cargar.

El botón **Estado IA Traductora** comprueba la instalación. **Restaurar SIGLUS** retira únicamente los archivos propios del adaptador y conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

Si OPUS sigue calentando o el trabajador no puede arrancar, el juego original puede continuar; la traducción LIVE puede quedar temporalmente inactiva. El launcher no ejecuta una preparación previa obligatoria y no bloquea el inicio por la preparación de escenas.

## Opciones SELBTN: preparación de fondo y captura LIVE

Las opciones se traducen por dos rutas complementarias que comparten OPUS y la memoria SQLite:

### Preparación de fondo, solo lectura

- Después de arrancar el juego y cargar el trabajador, se extraen en segundo plano los mapas de los `Scene*.pck` originales mediante la utilidad de escenas.
- Las opciones generales se reconocen como registros tipo 3.
- Las dos etiquetas confirmadas —`Use something she likes` y `Use something she dislikes`— también se reconocen cuando una versión del exportador las clasifica como tipo 1 o 2.
- La preparación llama a `prewarm_siglus_scenes(..., only_kinds={3}, patch_scene_pcks=False)`.
- Los textos se traducen con la misma instancia OPUS, `translate_siglus_batch` y la misma memoria SQLite persistente que usa el flujo LIVE.
- Las solicitudes visibles del renderizador tienen prioridad sobre los lotes de fondo y sobre la escritura del snapshot.

La preparación de fondo no es requisito para arrancar. Lee los paquetes para extraer los mapas, pero no los reconstruye ni escribe traducciones dentro de ellos.

### Captura del texto que realmente se dibuja

Si una opción aparece antes de que termine la preparación de fondo, el hook la captura desde las rutas de texto del motor:

- El hook interno `TextRender` lee la cadena visible del objeto SIGLUS.
- Los hooks GDI capturan las funciones de dibujo de texto compatibles.
- El motor Rewrite usa `GetCharacterPlacementW/A` para preparar el orden de glifos. SIGLUS LIVE cuenta esas llamadas en F10, pero no sustituye texto en esa API: el motor reconstruye después su búfer de dibujo desde la cadena fuente original.
- La sustitución real ocurre en el renderer interno de Rewrite, localizado por una firma verificada del PE x86. El hook recibe la cadena y su longitud antes de la composición de glifos, consulta la cola OPUS y pasa la traducción solo durante esa llamada de dibujo.
- D3DX captura `PreloadTextA/W` para enviar el texto a LIVE cuanto antes y consulta la caché en `DrawTextA/W` (slots 14/15) para sustituir la cadena dibujada.
- Las rutas GCP/GDI/Uniscribe/D3DX usan la misma cola LIVE y la misma instancia OPUS que los diálogos.

Si la traducción ya está en caché, se muestra en esa llamada de dibujo. Si todavía no existe, la primera pasada conserva el texto original y la solicitud se procesa en segundo plano; cuando OPUS responde, el siguiente repintado normal del mismo botón muestra la traducción. No es necesario salir de la escena ni repetirla.

La sustitución afecta solo a la cadena visible. No cambia la posición, el índice, el orden, la selección ni la acción/evento asociado a la opción. En la ruta interna `TextRender`, el hook restaura la cadena original del objeto después del dibujo; en GDI/D3DX pasa el texto traducido únicamente a la llamada de renderizado.

## Diálogos, nombres y memoria

Los diálogos, nombres, backlog y textos de UI capturados comparten el trabajador LIVE y la memoria SQLite específica del juego. Las respuestas aceptadas se guardan en la memoria persistente y pasan a estar disponibles para los siguientes repintados y sesiones.

Los marcadores, variables, secuencias de control, saltos de línea y comillas protegidas se procesan mediante la lógica común del traductor. Los textos no traducibles conservan el original.

## Integridad de los paquetes originales

- La ruta actual no ejecuta `--siglus-live-prelaunch`.
- La ruta actual no crea respaldos ni aplica parches a `Scene*.pck`.
- Si existe un manifiesto reversible de una versión beta anterior que dejó un paquete modificado, el launcher restaura la copia original verificada antes de iniciar.
- El juego y sus partidas no se sustituyen ni se reescriben como parte de la traducción LIVE.

## Diagnóstico F10

F10 muestra el estado del hook y del trabajador OPUS, los contadores SELBTN LIVE y el número de llamadas a `GetCharacterPlacementW/A`. Cuando la ruta GCP está instalada, el indicador aparece como `Activo + UI/RENDER/GCP/USP10`. F10 también muestra las llamadas del renderer interno y de GCP. Estos contadores proceden de la captura de las etiquetas y del renderizador; no representan paquetes PCK modificados.

El registro de diagnóstico guarda metadatos y códigos estables, no el contenido de los diálogos.

## Cobertura y límites de la beta

- Motor SIGLUS x86.
- Diálogos y nombres que llegan a los hooks LIVE instalados.
- Opciones SELBTN visibles en el renderer interno Rewrite, TextRender, GDI, Uniscribe y D3DX cubiertos por el adaptador. GetCharacterPlacementW/A se usan como contadores de diagnóstico.
- Preparación en segundo plano de los registros tipo 3 y de las dos etiquetas SELBTN confirmadas.
- Imágenes G00/BMP y subtítulos de vídeo OMV/KFX son recursos rasterizados separados y no se traducen con los hooks de texto.
- La compilación y las pruebas automatizadas verifican contratos, captura, cola OPUS, integridad de paquetes y arranque; la compatibilidad visual definitiva debe confirmarse con el juego real y su diagnóstico F10.



## Rewrite Steam: punto real de sustitución de las opciones

Para el ejecutable Rewrite Steam x86 verificado, `GetCharacterPlacementW/A` solo prepara el orden de glifos. El motor vuelve a leer el puntero de texto original después de esa llamada, así que esos hooks se usan como contadores de diagnóstico y no modifican sus argumentos.

La sustitución se hace en el renderer interno de texto de Rewrite, localizado mediante una firma PE única. El hook recibe el puntero y el recuento de caracteres, consulta la caché/cola OPUS y llama al renderer original con un puntero temporal traducido y su longitud. No modifica la cadena almacenada por el juego ni las acciones de los botones. F10 muestra `RENDER: llamadas` y `GCP: llamadas`; el estado esperado con todos los hooks activos es `Activo + UI/RENDER/GCP/USP10`.


## Rewrite Steam x86: SELBTN builder before glyph creation

The real Rewrite capture showed that the two options do not necessarily pass through the dialogue renderer or msg::add_msg. The dedicated selection path receives each option as an MSVC std::wstring and expands it into the glyph vector. That is why a renderer hook can be installed and still never see the choice labels.

SIGLUS LIVE now locates this function with a read-only structural signature: the SELBTN vector<moji>::push_back call site, its enclosing function, the first std::wstring argument, the ret 0x30 stack cleanup, and the call-site role map for print/ruby/name/msgsel/selbtn. On the supplied Rewrite Steam PE, the audit values are builder RVA 0x1B4DC0, SELBTN push call-site RVA 0x1B4F16, and push_back RVA 0x1B5B50. These values document that executable only; the runtime uses the scanner and fails closed if the signature is missing or ambiguous.

The detour replaces only the text pointer passed to the original button builder, before glyphs are created. For the two confirmed SELBTN labels, a cache miss is sent through the shared LIVE queue and may wait up to 6 seconds while that request remains pending. If OPUS does not respond within the bound, the original text is preserved. The selection list, selected index, and button action are unchanged. Scene*.pck remains read-only.
