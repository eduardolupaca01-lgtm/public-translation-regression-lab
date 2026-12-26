# Servidor 22 · Unity R20

Versión de prueba derivada de la R19. Los dos perfiles nuevos se seleccionan con las mismas comprobaciones específicas de juego, versión y arquitectura. Los demás motores se conservan.

* Mono reconoce tablas RSCT v0 dentro de SPC, empieza por el catálogo de historia y conserva la carga original. La sustitución temporal en el renderizador usa los códigos de texto y los caracteres de sprites. Restaura las referencias al finalizar el dibujo. Omite geometría no reconocida y sprites 3D.
* IL2CPP prioriza las claves de apertura y vuelve a consultar el cuadro de diálogo activo. Sólo actualiza una respuesta tardía si coincide el texto fuente.
* Ambos perfiles pueden adelantar una traducción previamente enviada y consultar la respuesta de la misma solicitud. El F10 separa la actividad del catálogo de las escrituras. Los contadores incluyen repeticiones de dibujo. No prueban que el jugador haya visto cada frase.

Con el juego cerrado, actualizar Unity para cada título y abrir Unity IA.exe. Revisar R20 en F10. Diagnóstico local en IA Traductora/diagnostico-unity-r20/etapas.log. La prueba con datos sintéticos no sustituye la comprobación en partida. No se incluyen archivos de juegos.
