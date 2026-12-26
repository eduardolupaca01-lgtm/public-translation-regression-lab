# Servidor 22 · Unity R22

Actualización de dibujo para el perfil Mono del juego de verano. Se compila sobre el artefacto verificado R21.1. Se conserva el perfil IL2CPP con todos los archivos de la compilación anterior. La distribución excluye datos y archivos de los juegos.

La posición de los caracteres se calcula con las medidas de la fuente registrada, incluidas altura, línea base y distancia de avance. Cada línea respeta el sentido del eje vertical. Los espacios avanzan sin generar mallas. Las fuentes cargadas de TextMesh Pro se consultan antes de buscar una fuente de Windows. Si falta un carácter español se intenta componer el signo en la misma malla. Se conserva el texto original cuando no hay datos de fuente o geometría válidos.

El perfil prioriza frases conocidas frente a sus prefijos durante la aparición gradual. Las pruebas de las filas y la migración utilizan datos sintéticos. Sigue pendiente confirmar el resultado visual en partida.

Con el juego cerrado, abre Servidor.exe, selecciona UNITY y actualiza el ejecutable original de Danganronpa S. Entra por Unity IA.exe y confirma R22 en F10. El diagnóstico local está en IA Traductora/diagnostico-unity-r22/etapas.log. Compuestos contabiliza dibujos repetidos. Fuentes ES cuenta fuentes con el juego completo de caracteres por fuente directa o de respaldo.
