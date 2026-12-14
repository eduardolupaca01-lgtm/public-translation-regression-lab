# SIGLUS LIVE — integración beta en Servidor FLASH RA16

SIGLUS LIVE es el adaptador nativo x86 del motor SIGLUS integrado en el Servidor público. Conserva el ejecutable original del juego y utiliza el mismo trabajador OPUS y la misma memoria SQLite que los diálogos. No crea un traductor independiente ni modifica paquetes Scene*.pck para traducir opciones.

## Instalación y ejecución

1. En el Servidor FLASH RA16, abre la sección SIGLUS.
2. Selecciona el ejecutable SIGLUS x86 de la instalación original.
3. Pulsa 2. INSTALAR TRADUCTOR.
4. El Servidor verifica el juego, instala el runtime OPUS, el launcher y el hook nativo, y comprueba sus huellas SHA-256.
5. Abre SIGLUS IA.exe en la carpeta del juego. El launcher restaura cualquier respaldo residual de una versión beta anterior y después inicia el motor original con el hook LIVE.

El botón Estado IA Traductora comprueba la instalación y los archivos. Restaurar SIGLUS retira únicamente los archivos propios del adaptador; conserva el ejecutable original, los paquetes de escenas, las partidas y la memoria.

## Diálogos y opciones SELBTN

Los diálogos, nombres y backlog siguen la ruta LIVE de msg::add_msg. Las opciones SELBTN se crean mediante una ruta nativa distinta y no pasan por msg::add_msg.

Cada C_elm_btn_select_item contiene tres cadenas relevantes: base_file en +0x260, filter_file en +0x278 y la etiqueta visible en +0x290. El hook registra únicamente +0x290; los nombres de recursos nunca se envían al traductor.

Cuando el motor asigna la etiqueta visible, el hook consulta primero la caché LIVE. Si no existe un resultado, envía la opción con prioridad al mismo trabajador OPUS y espera mientras el elemento se construye. Una traducción aceptada reemplaza la cadena del mismo botón antes de dibujarlo. Si el trabajador no responde, la traducción es rechazada o vence el tiempo de espera, el motor conserva el texto original.

Las opciones y los diálogos comparten la misma instancia OPUS, la misma memoria SQLite y el mismo canal local. Las opciones no se preparan antes de abrir el juego, no se extraen de registros PCK y no dependen de frases de prueba fijas.

## Firmas y diagnóstico

Las firmas del ciclo de vida de las opciones y de std::wstring::assign se buscan solo en las secciones ejecutables del PE x86. El hook SELBTN se activa únicamente si cada firma aparece una sola vez y los cuatro hooks se instalan correctamente. Si alguna comprobación falla, no se altera el control original.

F10 muestra los contadores de opciones detectadas, traducidas y tiempos de espera, además del estado de los hooks. Esto permite distinguir un fallo de captura de uno del trabajador OPUS.

## Seguridad y límites

- El motor original se inicia sin modificar los paquetes Scene*.pck.
- La restauración al iniciar existe únicamente para limpiar respaldos residuales de versiones beta anteriores.
- No se cambian índices, orden, selección, estado de botones ni ramas de eventos.
- Si la traducción falla, el texto original permanece en el control.
- Los recursos gráficos incrustados en imágenes o vídeos no se traducen mediante estos hooks de texto.

## Validación

La compilación Windows x86 y las pruebas de firmas, integración y trabajador deben aprobarse antes de entregar un ejecutable para probarlo en el juego real.
