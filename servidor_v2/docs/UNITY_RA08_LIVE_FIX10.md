# Unity RA08 Fix10 — paquete experimental Mono e IL2CPP

Continúa Fix9 y conserva la captura incremental de Fix8. Las mejoras no dependen del nombre de un juego. No es una certificación universal de compatibilidad.

## Cambios
Mono se compila para net46, sin fachada netstandard. El preloader propio verifica el arranque y selecciona MonoBehaviour solo cuando la entrada de BepInEx conserva su valor Application predeterminado. No se escriben ensamblados del juego. Un registro local pequeño native-boot-v1.json distingue cargador, complemento, interfaz y trabajador, sin diálogos ni credenciales. Es un último informe, no prueba de sesión actual por sí solo.

El lector del instalador interpreta campos de diálogo reconocidos de TypeTree en objetos MonoBehaviour y TextMesh, además de TextAsset. Reconoce un esquema JSON de partes, pasajes y respuestas; excluye identificadores, rutas y datos de entrada. El complemento precarga campos conocidos de Fungus Say/Menu de los objetos cargados. Las solicitudes visibles tienen prioridad sobre esa preparación y las respuestas se reutilizan solo si su identidad no es ambigua.

La preparación opcional puede comenzar durante el arranque, antes de conectar OPUS. Muestra fase, pendientes y diálogos anticipados; permite continuar, no pausa física ni animación. Tiene un máximo de 25 segundos y puede terminar antes tras quietud real. Un plan recuperado de memoria no impone un contador vacío. No significa que todos los guiones desconocidos estén escaneados.

El paquete incorpora tres adaptadores: Mono x86, Mono x64 e IL2CPP x64. IL2CPP usa BepInEx build 793 y bibliotecas públicas con hashes verificados, no simulaciones. Su presentación utiliza los componentes UI/TMP generados por el cargador, protección de campos editables, memoria y puente OPUS comunes, panel F10, fuentes existentes de respaldo, límites de revelado y cola de respuestas. Las referencias Unity de compilación no se distribuyen.

## Primera apertura IL2CPP
BepInEx debe generar interoperabilidad específica del juego antes de ejecutar el complemento. Esa etapa puede tardar y puede descargar bibliotecas base de Unity del servicio del cargador. No pertenece al contador opcional de 25 segundos, que aparece después del arranque del complemento. La traducción continúa siendo local. Si no aparece la interfaz, copiar Estado IA Traductora y el registro del cargador de esa misma copia, sin publicar archivos de juego ni credenciales.

## Alcance y límites
La autorización experimental conserva las familias modernas ya definidas y comprueba backend, arquitectura, integridad y metadatos. No usa un adaptador Mono en IL2CPP. Los metadatos incompletos siguen bloqueados; no se saltan esa validación ni las protecciones de archivos ajenos. Versiones anteriores a la familia admitida, formatos propietarios, guiones sin TypeTree o no cargados y otros sistemas de texto pueden requerir integración adicional.

No se modifican pesos OPUS, la lógica de los otros motores ni la contraseña de entrega. Se conserva IA Traductora y la restauración basada en propiedad de archivos. Para probar: usar una copia limpia y cerrada del juego, conservar el instalador anterior para restaurar su propia instalación, no mezclar versiones ni borrar manualmente las memorias. No se distribuyen juegos, partidas ni fuentes del propietario.

## Validación
La compilación aplica tools/apply_ra08_live_fix10.py y verifica dos veces su recibo SHA. Las pruebas cubren extracción tipada con ambos órdenes de bytes, truncamientos, exclusión de campos sensibles, prioridad de precarga, identidad de memoria y preparación inicial. Las pruebas C# simuladas no equivalen a un juego ejecutándose. El flujo compila los tres adaptadores con dependencias reales, verifica los archivos incluidos y ejecuta traducción OPUS genuina desde el EXE empaquetado. La comprobación visual en juegos reales corresponde a la prueba experimental del propietario.
