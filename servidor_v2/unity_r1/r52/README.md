# Unity R52 — preparación anticipada (Sección 2)

Esta rama parte de la entrega verificada de R51. No modifica la rama R51.

## Objetivo

Preparar antes de jugar los textos estáticos que los lectores R40/R51 consiguen extraer. La traducción se encola en el SQLite R2 existente y la procesa el trabajador local OPUS R8/R5. No se solicita traducción cuando aparece un texto en pantalla.

## Contrato de preparación

- El plan de recursos R51 ordena los candidatos por familia Unity y dependencias Addressables/StringTable.
- Se priorizan hasta 48 unidades iniciales con prioridad 0 en la cola R2.
- El resto se encola con prioridad 2 y continúa en segundo plano.
- El progreso se deriva de los estados persistentes pending, running, done y rejected de SQLite.
- Un cierre interrumpe el trabajador, no la memoria: al abrir de nuevo se vuelven a registrar las mismas claves y SQLite evita duplicar trabajos ya completados.
- Cuando todas las tareas iniciales llegan a un estado terminal (done o rejected), se escribe initial-settled-v1.json, ligado a la huella del juego, plan y modelo. El progreso conserva por separado cuántas quedaron listas y cuántas fueron rechazadas; las siguientes aperturas no repiten la espera inicial.
- Si el usuario pulsa continuar o se alcanza el límite de 25 segundos antes de completar el grupo inicial, se libera esa sesión sin escribir el marcador. La próxima apertura vuelve a mostrar la preparación y recupera el progreso de SQLite.
- El inventario restante puede seguir pendiente aunque el grupo inicial ya esté listo.

## Límites explícitos de esta primera subetapa

- Se utilizan únicamente textos extraídos por lectores estáticos existentes.
- Los campos de MonoBehaviour marcados como candidatos personalizados no se traducen automáticamente.
- Los textos con idioma ambiguo o fuera de los modelos OPUS en/ja quedan registrados como excluidos, no se adivinan.
- Esta subetapa no certifica que los textos se hayan presentado dentro del juego. La integración de la ventana Unity y la lectura de la memoria desde la interfaz se validarán después.
- La lectura estática no demuestra cobertura universal de todas las versiones, paquetes cifrados o interfaces personalizadas.

## Pruebas

python -m unittest discover -s servidor_v2/unity_r1/r52 -p "test_*.py" -v

La matriz Windows/Ubuntu valida lectura estática, prioridades, persistencia, reanudación, límite de 25 segundos, marcador inicial y exclusión de textos no seguros.


## Identidad compartida con la presentación nativa

Cada unidad preparada usa Line.Id = unit_id y Line.Context = context_group. R52 serializa esa pareja en el mismo formato que R5 LocalStore/Bridge. Cuando el propietario solicita por primera vez esa misma línea, el trabajador recupera el resultado ya preparado desde SQLite, sin crear una segunda tarea. La prueba de integración verifica el mismo identificador de cola y que no se realiza una inferencia adicional.


## Control del trabajador

PreparedSession ejecuta el escaneo R40/R51, registra las unidades con la misma identidad de línea que R5 y publica progreso sin texto fuente. R5 expone ese progreso en /v1/status y acepta POST /v1/preparation/skip para liberar la sesión actual sin guardar el marcador de asentamiento. El trabajador sigue procesando el resto en segundo plano.


## Enlace con el runtime instalado

R8 acepta el modo explícito --r52-prepare. En ese modo valida el perfil del juego, ejecuta PreparedSession con la huella del ejecutable y entrega el controlador al Bridge R5. El modo anterior permanece sin cambios cuando no se pasa esa opción; la activación desde la interfaz se completa en la Sección 3.


El archivo local initial-lines-v1.json contiene solo las primeras unidades necesarias para que el adaptador nativo construya las mismas Line (id/contexto/idioma/texto) que ya están encoladas. Se guarda dentro del sidecar del juego y no se mezcla con el progreso, que continúa sin texto fuente.


## Native startup and prepared-only presentation

The owner runtime passes --r52-prepare. The R8 worker loads OPUS before starting the 25-second initial gate, then scans and queues the static candidate inventory. The native host reads the initial line index, displays the startup panel, polls authenticated R5 progress, and posts an authenticated skip when the user selects Jugar ahora. Closing the game preserves SQLite progress; the settled marker is written only after the initial queue reaches terminal states. The R5 mailbox rejects any line whose exact identity was not present in the static scan, preventing inference from being started by a newly visible dialogue. The existing scene coordinator can still display cached results or original text when a resource was not extracted.
