# Unity RA — fundamento propio del quinto motor de Servidor

Fecha: 2026-12-03. Base exacta: 3f14260507a3338b9e2040f5eae2dedcbfe0a3da, rama feature/servidor-multimotor-clean-20261202 (cuatro motores sin la implementación anterior de Unity). La rama RA no hereda ni copia Unity R1. El historial se conserva como referencia; no se borran repositorios, juegos, partidas ni archivos de terceros.

## Contrato de producto
- Una sola selección del EXE de una copia cerrada. El quinto botón se llama UNITY y su panel conserva el estilo de Ren'Py, con Estado IA Traductora, Copiar diagnóstico, Restaurar Unity y Cerrar.
- Detección independiente, diferenciando versión candidata, ABI/arquitectura, Mono/IL2CPP y superficies; detección no equivale a autorización de instalar.
- Compartir OPUS local del Servidor, no añadir otro servicio de traducción. Preparación prioritaria inicial de hasta 25 segundos (presupuesto, no una garantía de traducir todo); inventario persistente y OPUS para resto en segundo plano, sin bloquear el hilo principal. La presentación usa textos preparados; si falta una traducción se conserva el original y se registra la cobertura.
- Reemplazo nativo, no una segunda capa de texto. Proteger variables, etiquetas, elecciones, nombres, entrada editable, fuentes y layout. Caché por juego, idioma, versión del recurso y contexto; invalidación por hash.
- Instalar automáticamente únicamente en perfiles certificados y copias autorizadas; detectar cargadores existentes/conflictos. Restauración por manifiesto, sin sobrescribir cambios ajenos.
- Estado debe distinguir detección, adaptador ausente, cargador incompatible, preparación, OPUS, texto capturado y aplicado, fallos y restauración. Nunca etiquetar un proceso de inspección fallido como OK.
- No se cambia la lógica de traducción de Ren'Py, RPG, WEB ni Godot.

## Evidencia histórica consultada (solo lectura)
Camacho: PR 23 (CSV explícito), 24 (UnityFS: solo cabecera, no lector), 25 (transacción), repositorio camachogomez791-byte/tenshixgame-tx20026. Panda: PR 4 (consolidación histórica de adaptadores), pandascanlation-art/tenshixgame-tx. No se importa código privado ni se publica contenido de esos repositorios. Eduardo: PR 38 y 40 muestran los problemas de doble selección e inspección incompleta de la línea anterior. El nuevo detector no arranca un proceso Python congelado para identificar el juego.

## Referencias públicas, no componentes incorporados
- https://github.com/bbepis/XUnity.AutoTranslator : separación de cargadores, superficies, caché, limitaciones IL2CPP.
- https://github.com/BepInEx/BepInEx : familias Mono/IL2CPP y arquitectura. Su UnityInfo.cs documenta posiciones candidatas de versiones en cabeceras; RA tiene un lector propio acotado y exige consistencia.
- https://docs.bepinex.dev/master/articles/user_guide/installation/unity_il2cpp.html : selección de loader por ABI, inicialización de IL2CPP.
- https://github.com/zhongxiaw/XUnity.AutoTranslator-Chinese-UI : interfaz comunitaria y documentación en chino, no evidencia de compatibilidad universal.
- https://github.com/guibiaoguo/XUnity.AutoTranslator : superficies históricas; no incorporar traductores online.
- https://github.com/topics/xunity-autotranslator : localizar mejoras comunitarias y verificar licencia, commits y resultados antes de incorporar cualquier dependencia.
- El historial adjunto describe Ultra RenPy/Babelith; no se ha validado su informe privado ni se adopta su código o motor.

## Matriz de trabajo
| Familia candidata | ABI | Identificar | Instalar/ejecutar |
| --- | --- | --- | --- |
| Unity 1–5 | Mono x86/x64; IL2CPP cuando exista evidencia | Cabeceras reconocibles; incompleta si falta evidencia | No certificado |
| Unity 2017–2018 | Mono, IL2CPP x86/x64 | Igual | No certificado |
| Unity 2019–2023 | Mono, IL2CPP x86/x64 | Igual | No certificado |
| Unity 6000+ | Mono, IL2CPP x86/x64 | Igual | No certificado |
| Cualquier otra, ARM64, protegido, launcher, versión desconocida | diagnóstico | No adivinar | Bloqueado |

No es una afirmación de cobertura para todas las versiones. Los fixtures de PE y marcadores no son juegos reales.

## Lotes de implementación
A: detección independiente, selección, panel nativo, pruebas de cabeceras y diagnóstico. 
B: lectores versionados UnityFS/serialized assets, TextAsset/CSV/JSON/String Tables/Addressables, recursos dinámicos; inventario medido por superficie con límites y errores explícitos.
C: perfiles de carga independientes Mono legacy/moderno, IL2CPP; proveedores de compatibilidad probados y artefactos con versiones y SHA; instalación/restauración transaccional.
D: OPUS y persistencia existentes del Servidor; preparación inicial de 25 s y resto anticipado, presupuestos de cola, reanudación; validación de marcadores.
E: captura y presentación nativa (uGUI, TMP, TextMesh, IMGUI, NGUI, UI Toolkit, sistemas personalizados); pruebas de cambio de escena y menús.
F: empaquetado, pruebas focalizadas y matriz de juegos autorizados en Windows 10; no publicar candidatos como versiones universales.

El lote A no instala ni restaura y no enlaza OPUS; los botones quedan deshabilitados deliberadamente. Las pruebas nuevas son de identificación y navegación, no de traducción ni de compatibilidad real.
