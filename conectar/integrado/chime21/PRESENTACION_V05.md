# CHIME CFSI V0.5 — cola completa, OPUS local y F10

- Motor 21 integrado en el mismo Servidor.exe de 20 motores, preservación
  exacta de los binarios y ZIP de recursos del último R17/WOLF V35.1.
- El trabajador OPUS EN/JA→ES ya incluido es invocado por su protocolo
  UTF-8 privado (lotes de 6); se validan sus hashes y sus modelos.
- Todas las entradas visibles del catálogo inglés se indexan. Se conservan
  claves, cabecera, comandos, variables, orden, saltos y textos no lingüísticos.
  Las etiquetas de interfaz reciben prioridad. No se afirma identificación
  fiable de todos los nombres propios o cobertura de textos fuera del MO.
- Memoria por SHA-256 del catálogo: journal incremental, deduplicación,
  revalidación, reintento de mensajes rechazados y de líneas independientes.
- Inicio normal: hasta 15 segundos de preparación inicial del trabajador;
  se reutiliza la memoria y se sigue procesando el resto en segundo plano.
  Mayús al abrir / --preparar permite preparar todo; cerrar la preparación
  abre el juego con el progreso acumulado. No esperar a que todo termine.
- El lector nativo usa áreas contiguas. El paquete de catálogo se reconstruye
  y verifica antes de lanzar el juego y se retira al cerrar. No se modifica
  el CFSI original ni se duplican imágenes/voz/audio; no se reescriben
  recursos abiertos. La próxima apertura incorpora la nueva memoria.
- F10 alterna el panel morado de estadísticas cuando el juego está en
  primer plano. Diagnóstico local de contadores, estado, motivos de rechazo.
- El actual lector no confirma sustitución durante la partida ni el render
  de acentos en Windows/Steam. El indicador reporta 0 reemplazos en motor
  y aplica los nuevos cambios al próximo arranque, sin fingir cobertura.
- Si el juego es otra versión o hay paquetes propios de terceros, no se
  sobrescriben. La migración V0.4 exige la huella exacta del launcher previo.
- No se versiona ningún archivo, texto ni traducción del juego privado.
