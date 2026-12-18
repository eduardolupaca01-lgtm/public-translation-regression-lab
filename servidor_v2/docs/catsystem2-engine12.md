# Motor 12: CatSystem2 (native-string-v1)

## Flujo

1. Cierra el juego y selecciona su EXE principal en Servidor > CATSYSTEM2.
2. Instala IA Traductora. Si ya tienes el perfil anterior, el botón permite
   actualizarlo; conserva la memoria SQLite y las partidas.
3. Abre `CatSystem2 IA.exe`. No se pregunta por una preparación completa o un
   lote parcial. El lanzador verifica el catálogo local y arranca el juego.
4. El indicador de IA Traductora aparece arriba a la derecha únicamente cuando
   el juego tiene el foco. F10 alterna el diagnóstico no modal. Las traducciones
   se intentan en el texto nativo, sin ventana de subtítulos.
5. Servidor conserva Estado / Diagnóstico, Copiar diagnóstico, Restaurar
   CatSystem2 y Cerrar. No controla lotes OPUS durante una sesión del juego.

## Seguridad y alcance

- Solo la edición x86 con el SHA-256 certificado; se coteja también el catálogo
  efectivo de escenas. Las firmas del punto de entrada y retorno de la rutina
  de expansión de cadenas se verifican en memoria.
- La antigua copia española adicional `update99.int` se retira al iniciar
  el perfil nuevo **solo si** coincide con su recibo. Un paquete ajeno bloquea
  la migración. El instalador no modifica recursos del juego.
- OPUS usa la memoria existente y anticipa hasta seis mensajes cercanos en
  segundo plano. Una petición activa tiene espera acotada; el juego conserva
  el original si no hay resultado. Los comandos, nombres y textos no incluidos
  en el catálogo de diálogos no se escriben en memoria.
- Únicamente se admite una sustitución completa que conserve los controles y
  quepa en los bytes del mensaje original, en una región de memoria escribible.
  No hay truncamiento ni ampliación de buffers. Esto limita la cobertura,
  particularmente las traducciones españolas más largas y los controles no
  reconocidos. La normalización ASCII es conservadora y no preserva tildes.
- Los contadores de sustituciones representan cadenas comprobadas al retornar
  de la rutina, **no** una inspección de píxeles dibujados. El historial de
  conversación y las opciones no están certificados. El perfil requiere prueba
  real en Windows para determinar cobertura y estabilidad.
- No se incorporan juegos, escenas, voces, imágenes, claves de un título o
  partidas al repositorio ni a GitHub Actions. Pruebas con recursos sintéticos
  neutrales y verificaciones de formato, memoria, límites y ABI.

El modo anterior de KIF queda disponible internamente para las pruebas de
regresión y la restauración de instalaciones antiguas; la interfaz del nuevo
lanzador no inicia ese modo.
