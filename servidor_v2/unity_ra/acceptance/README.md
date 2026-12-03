# RA07: certificados de aceptación

El catálogo actual está vacío. No crear registros con resultados de simuladores, datos inventados o simple compilación.

Cada futuro perfil requiere revisión humana de una ejecución real del jugador Windows, coincidencia de versión/backend/ABI, archivo ZIP completo y plugin propio, hashes del trabajador/modelos compartidos, prueba de diálogo/elecciones/menús nativos, protección de campos editables, OPUS real, presupuesto inicial, memoria, restauración, originales intactos y licencia. El formato exacto se valida en tools/unity_ra_release.py. El SHA del registro revisado se incorpora a certified_profiles.json solo después de la revisión. Los registros y catálogo se mantienen bajo revisión de código. No se deben subir juegos privados, diálogos, tokens ni referencias de SDK sin permiso.

Un registro JSON o un hash no constituyen por sí solos una prueba de ejecución. El gate controla la coherencia del empaquetado con evidencia revisada, no la autenticidad de una afirmación falsa. 
