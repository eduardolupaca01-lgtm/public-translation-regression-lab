# Servidor de 22 motores · Unity R21.1

Prueba integrada sobre R20 para dos perfiles de Windows x64. Mantiene la ruta de inicio y la memoria existente. La actualización comprueba arquitectura, versión y juego antes de seleccionar el adaptador.

* El perfil IL2CPP deja al juego el control de los mensajes, cursores y tiempos de escena. La traducción se aplica a la etiqueta visible después de la actualización original. Se comprueba de nuevo el texto fuente y la posición para descartar respuestas de otra escena. Hay una protección de avance para los contadores que no disminuyen y se limita el trabajo de completar un mensaje al número de caracteres restantes. El perfil deja de reescribir la tabla activa y de volver a ejecutar el inicio y fin de los mensajes.
* El perfil Mono conserva el inicio y el catálogo anticipado de RSCT. Usa las líneas y rectángulos disponibles para dibujar traducciones de distinto tamaño y restaura los datos al terminar cada dibujo. Admite espaciado de reserva, colores variables, formato CLT y tildes combinadas y porcentajes literales verificados. Busca los signos españoles en fuentes del juego y puede construir una fuente de respaldo en memoria a partir de Windows.
* F10 muestra el avance del cuadro en IL2CPP y la adaptación de líneas y cobertura de fuentes en Mono. Incluye repeticiones de dibujo. Los contadores de recursos y traducciones preparadas no prueban que el jugador haya visto todas las frases.

Cierra el juego y el servidor anterior. Abre el nuevo Servidor.exe, selecciona UNITY y actualiza cada juego con su ejecutable original. Inicia con Unity IA.exe y comprueba que F10 muestre R21.1. El registro local está en IA Traductora/diagnostico-unity-r21/etapas.log.

Las pruebas usan datos inventados. Queda pendiente confirmar en partida el avance, el dibujo de los acentos y el cambio de escenas. Las instrucciones desconocidas, las texturas con texto y la geometría no válida pueden quedar sin traducir. El paquete no contiene archivos de los juegos.
