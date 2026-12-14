# SIGLUS SELBTN — traducción de opciones en tiempo de ejecución

## Objetivo

Traducir las etiquetas SELBTN cuando el motor las crea para mostrarlas. La traducción reemplaza la cadena nativa del botón antes de que se dibuje. No se prepara un catálogo al abrir el juego, no se parchean paquetes Scene*.pck y no se dibuja una segunda capa de texto.

## Estructura del elemento

El elemento C_elm_btn_select_item contiene tres campos std::wstring relevantes:

- +0x260: base_file, nombre de recurso.
- +0x278: filter_file, nombre de recurso.
- +0x290: etiqueta visible de la opción.

Solo +0x290 se registra como texto traducible. Los dos campos de recursos se excluyen expresamente y nunca se envían a OPUS.

## Ruta de traducción

1. El hook nativo x86 intercepta el constructor y el constructor de copia del elemento de selección.
2. Registra el campo de etiqueta visible item + 0x290; el destructor lo retira del registro.
3. Cuando el motor asigna la etiqueta mediante su rutina de std::wstring::assign, el hook lee la cadena original.
4. Los controles y marcadores de formato se excluyen de la detección, pero la cadena original completa se conserva al enviarla al traductor.
5. Primero se consulta la caché LIVE. Si no hay resultado, se envía una solicitud prioritaria al mismo trabajador OPUS que procesa los diálogos.
6. La cola prioritaria permanece delante de las solicitudes ordinarias y mantiene el orden FIFO entre opciones.
7. Mientras el elemento todavía se construye, el hook espera un máximo de tres segundos. Si OPUS devuelve una traducción válida, la asigna al mismo campo nativo antes de que el botón se muestre.
8. Si OPUS no está disponible, rechaza el texto o vence el tiempo de espera, el motor conserva la cadena original.

La ruta usa la misma instancia OPUS, la misma memoria SQLite aislada por juego, las mismas reglas de calidad y el mismo canal local. No existe un diccionario de frases preparado para las opciones.

## Firmas y seguridad

Las firmas del constructor, constructor de copia, destructor y asignación de subcadena se buscan únicamente en secciones ejecutables del PE x86. Cada firma debe aparecer exactamente una vez. Si falta una firma, aparece duplicada o MinHook no consigue instalar los cuatro hooks, se retiran las instalaciones parciales y SELBTN queda desactivado de forma segura.

Los hooks no cambian índices, orden de opciones, selección, estado de botones ni ramas de eventos. Solo reemplazan el texto visible del campo original.

## Diagnóstico

El panel F10 muestra:

- seen: etiquetas visibles detectadas.
- translated: etiquetas reemplazadas por una traducción OPUS aceptada.
- timeouts: solicitudes que no se resolvieron dentro del límite.
- hooks: activo únicamente cuando las cuatro intercepciones quedaron instaladas.

Estos contadores separan los fallos de captura/firma de los fallos del trabajador o de la traducción.

## Validación

signature_test.cpp prueba las cuatro firmas en rangos ejecutables, las direcciones encontradas, las coincidencias ambiguas y las firmas ausentes. test_siglus_live_ui.py comprueba que solo el campo visible llega a OPUS, que las opciones comparten la cola prioritaria y que el launcher no prepara ni modifica paquetes PCK.
