"""Actionable Unity R1 diagnostics and evidence-based compatibility reports."""
from __future__ import annotations
import json
import re
import subprocess
import urllib.error
from pathlib import Path
from .profiles import SUPPORTED_IL2CPP_LOADER_VERSION, SUPPORTED_MONO_LOADER_VERSION, evaluate_profile

ERRORS = {
 "UNITY_R1_EXECUTABLE_INVALID":("error","No se encontró el ejecutable","Selecciona el ejecutable principal del juego Unity.",False),
 "UNITY_R1_EXECUTABLE_FORMAT_UNSUPPORTED":("error","Formato del ejecutable no compatible","El archivo no contiene una cabecera PE, ELF o Mach-O reconocible.",False),
 "UNITY_R1_DATA_DIRECTORY_NOT_FOUND":("error","Falta la carpeta de datos de Unity","Busca la carpeta <nombre-del-juego>_Data junto al ejecutable.",False),
 "UNITY_R1_PROFILE_NOT_CERTIFIED_OR_PILOT_CONFIRMED":("warning","El perfil necesita autorización de prueba","Autoriza una prueba reversible en una copia independiente del juego.",False),
 "UNITY_R1_PROFILE_PLATFORM_UNSUPPORTED":("error","Plataforma no soportada","El instalador Mono inicial solo admite Windows x86/x64.",False),
 "UNITY_R1_PROFILE_LOADER_MISMATCH":("error","La versión del loader no coincide","El perfil exige la versión exacta de BepInEx. No reemplaces el loader manualmente.",False),
 "UNITY_R1_EXISTING_LOADER_VERSION_UNVERIFIED":("error","No se pudo verificar BepInEx 5","Falta evidencia válida de la versión o de sus archivos principales.",False),
 "UNITY_R1_LOADER_ARCHIVE_HASH_MISMATCH":("error","El paquete no coincide con su SHA-256","La descarga está incompleta o no corresponde al release esperado. Vuelve a descargarla.",True),
 "UNITY_R1_LOADER_ARCHIVE_INVALID":("error","El paquete del loader no es un ZIP válido","Vuelve a descargar el archivo oficial de BepInEx.",True),
 "UNITY_R1_LOADER_ARCHIVE_LAYOUT_UNSUPPORTED":("error","Estructura del paquete no compatible","El ZIP no contiene los archivos requeridos por el instalador Mono.",False),
 "UNITY_R1_PLUGIN_PAYLOAD_INVALID":("error","El plugin no es una DLL válida","Descarga el artefacto de CI correcto para el runtime y la arquitectura.",False),
 "UNITY_R1_PLUGIN_HASH_REQUIRED":("error","Falta el SHA-256 del plugin","Obtén el hash del manifiesto del artefacto de CI.",False),
 "UNITY_R1_PLUGIN_HASH_MISMATCH":("error","El plugin no coincide con su SHA-256","El archivo está incompleto o pertenece a otra compilación.",False),
 "UNITY_R1_INSTALL_TARGET_EXISTS":("error","El destino ya contiene un archivo","Unity R1 no sobrescribe archivos ajenos. Revisa la ruta afectada manualmente.",False),
 "UNITY_R1_INSTALL_MANIFEST_CONFLICT":("error","Existe un manifiesto incompatible","El registro no coincide con los hashes actuales. Conserva los archivos y revisa el conflicto.",False),
 "UNITY_R1_INSTALL_MANIFEST_INVALID":("error","Manifiesto de instalación no válido","No se puede verificar qué archivos administra Unity R1.",False),
 "UNITY_R1_IL2CPP_RUNTIME_ASSEMBLY_MISSING":("error","Falta BepInEx.Unity.IL2CPP.dll","Repara BepInEx 6 en la copia de prueba. Unity R1 no descarga ni reemplaza el loader.",False),
 "UNITY_R1_IL2CPP_CORE_ASSEMBLY_MISSING":("error","Falta BepInEx.Core.dll","La instalación BepInEx 6 está incompleta. Repara el loader en la copia de prueba.",False),
 "UNITY_R1_IL2CPP_LOADER_VERSION_UNVERIFIED":("error","No se pudo confirmar BepInEx 6.0.0-be.793","Comprueba BepInEx/LogOutput.log y la versión exacta del loader.",False),
 "UNITY_R1_IL2CPP_DOORSTOP_MISSING":("error","Falta Doorstop nativo","Repara el punto de entrada nativo BepInEx 6 en la copia de prueba.",False),
 "UNITY_R1_IL2CPP_PLATFORM_OR_ARCHITECTURE_UNSUPPORTED":("error","Combinación IL2CPP no soportada","El adaptador inicial solo admite Windows x64 y Linux x64.",False),
 "UNITY_R1_IL2CPP_PROFILE_LOADER_MISMATCH":("error","Perfil IL2CPP incompatible con BepInEx 6","El perfil requiere BepInEx 6.0.0-be.793 existente.",False),
 "UNITY_R1_IL2CPP_INSTALL_RECEIPT_CONFLICT":("error","Recibo IL2CPP incompatible","Los archivos no coinciden con sus hashes. Conserva los datos y revisa el conflicto.",False),
 "UNITY_R1_RESTORE_FILE_CHANGED":("error","Un archivo administrado fue modificado","La restauración se detuvo para no borrar cambios ajenos.",False),
 "UNITY_R1_GAME_MUST_BE_CLOSED":("warning","El juego debe estar cerrado","Cierra el juego y espera a que termine el proceso antes de restaurar.",True),
 "UNITY_R1_WORKER_STILL_RUNNING":("warning","El worker OPUS sigue trabajando","Espera a que termine la solicitud activa; R1 conserva la base de datos abierta.",True),
 "UNITY_R1_REQUIRES_SERVER_LOCAL_OPUS_ADAPTER":("error","Falta el adaptador OPUS local","La sesión necesita la instancia OPUS local compartida por el Servidor.",False),
 "UNITY_R1_OPUS_MODEL_ID_MISMATCH":("error","El model_id de OPUS no coincide","El model_id de la sesión debe ser exactamente el mismo que el del worker local.",False),
 "UNITY_R1_SHARED_OPUS_CONTRACT_INVALID":("error","Contrato OPUS local inválido","La instancia OPUS no cumple el contrato compartido que exige Unity R1.",False),
 "UNITY_R1_TRANSLATION_INPUT_INVALID":("error","Entrada de traducción no válida","El idioma o el texto de origen no cumple el contrato del adaptador OPUS local.",False),
 "UNITY_R1_OPUS_EMPTY_RESULT":("error","OPUS devolvió un resultado vacío","No se presenta una traducción vacía; se conserva el texto original.",False),
 "UNITY_R1_OPUS_VALIDATION_REJECTED":("warning","OPUS rechazó la traducción","El validador semántico local rechazó el resultado. Se conserva el texto original.",False),
 "UNITY_R1_BACKEND_UNSUPPORTED":("error","Runtime no soportado","No se instalará sobre un runtime desconocido o ambiguo.",False),

 "UNITY_R1_ARCHIVE_PATH_INVALID":("error","El paquete contiene una ruta insegura","El ZIP incluye una ruta absoluta, relativa o con separadores no permitidos. La extracción fue bloqueada.",False),
 "UNITY_R1_BACKGROUND_WORKER_DID_NOT_STOP":("warning","El worker en segundo plano no se detuvo","Espera a que termine el worker OPUS y vuelve a cerrar la sesión. No fuerces el cierre de la base de datos.",True),
 "UNITY_R1_DIAGNOSTICS_PROVIDER_NOT_CONFIGURED":("warning","Falta conectar el proveedor de diagnóstico","El servicio se inició sin el proveedor de estado de la sesión. Comprueba la creación de la sesión y su adaptador.",False),
 "UNITY_R1_DIAGNOSTICS_UNAVAILABLE":("warning","El diagnóstico no está disponible temporalmente","Comprueba si la sesión sigue activa y vuelve a consultar el estado.",True),
 "UNITY_R1_DIRECTORY_MISSING":("error","Falta una carpeta necesaria","Comprueba la estructura de la instalación y vuelve a seleccionar la carpeta física de la copia de prueba.",False),
 "UNITY_R1_EXISTING_LOADER_LINKED":("error","La carpeta BepInEx existente es un enlace","Unity R1 no escribe a través de enlaces simbólicos. Corrige la ruta en la copia de prueba.",False),
 "UNITY_R1_GAME_ALREADY_LAUNCHED":("warning","El juego ya se inició","No se puede cancelar una sesión cuyo proceso ya está en ejecución. Cierra el juego desde su proceso activo.",False),
 "UNITY_R1_GAME_ROOT_INVALID":("error","La carpeta raíz del juego no es válida","Comprueba que la ruta exista, sea una carpeta física y corresponda a la instalación seleccionada.",False),
 "UNITY_R1_GAME_ROOT_LINKED":("error","La carpeta raíz del juego es un enlace","Selecciona la carpeta física de la copia de prueba. Unity R1 no modifica rutas enlazadas.",False),
 "UNITY_R1_GAME_STILL_RUNNING":("warning","El juego todavía está en ejecución","Cierra el juego por completo antes de restaurar o retirar los archivos administrados.",True),
 "UNITY_R1_IL2CPP_INSTALL_MANIFEST_INVALID":("error","El manifiesto de instalación IL2CPP no es válido","El registro existente no se puede verificar. No se sobrescribirá ni se limpiará automáticamente.",False),
 "UNITY_R1_IL2CPP_INSTALL_MANIFEST_LINKED":("error","El manifiesto IL2CPP es un enlace","Unity R1 no lee ni modifica manifiestos enlazados. Revisa la copia de prueba.",False),
 "UNITY_R1_IL2CPP_LOADER_ARCHIVE_NOT_SUPPORTED":("error","No se permite instalar un paquete BepInEx 6 desde Unity R1","Instala y verifica BepInEx 6.0.0-be.793 por separado. Unity R1 solo agrega su plugin IL2CPP.",False),
 "UNITY_R1_IL2CPP_LOADER_DIRECTORY_UNSAFE":("error","La carpeta del loader IL2CPP no es segura","Comprueba BepInEx y BepInEx/core. Deben ser carpetas físicas y contener los archivos requeridos.",False),
 "UNITY_R1_IL2CPP_MARKER_CONFLICT":("error","El marcador pertenece a otra instalación","El marcador existente no identifica el loader esperado. Revisa la instalación antes de continuar.",False),
 "UNITY_R1_IL2CPP_MARKER_INVALID":("error","El marcador del loader está dañado","El marcador no es JSON válido o supera el tamaño permitido. No se sobrescribirá.",False),
 "UNITY_R1_IL2CPP_MARKER_LINKED":("error","El marcador del loader es un enlace","Unity R1 no modifica marcadores enlazados. Revisa la copia de prueba.",False),
 "UNITY_R1_IL2CPP_MARKER_VERSION_MISMATCH":("error","El marcador declara otra versión del loader","El marcador debe corresponder a BepInEx 6.0.0-be.793 y al runtime IL2CPP.",False),
 "UNITY_R1_IL2CPP_PLATFORM_UNSUPPORTED":("error","Plataforma IL2CPP no soportada","La comprobación del loader IL2CPP solo contempla Windows y Linux.",False),
 "UNITY_R1_INSTALL_MANIFEST_MISSING_OR_UNSAFE":("error","Falta el manifiesto de restauración o no es seguro","Unity R1 no puede demostrar qué archivos administra. No ejecutes una limpieza automática.",False),
 "UNITY_R1_INSTALL_MANIFEST_TOO_LARGE":("error","El manifiesto de instalación supera el límite","El manifiesto excede el tamaño de seguridad permitido y necesita revisión.",False),
 "UNITY_R1_LAUNCH_ARCHITECTURE_UNSUPPORTED":("error","La arquitectura no tiene un ejecutable compatible","La variante Mono solo admite Windows x86/x64; IL2CPP solo admite x64 en Windows/Linux.",False),
 "UNITY_R1_LAUNCH_CANCELLED":("warning","El inicio del juego fue cancelado","La preparación quedó cancelada. Crea una sesión nueva si deseas volver a iniciar el juego.",False),
 "UNITY_R1_LAUNCH_PROFILE_UNSUPPORTED":("error","El perfil de plataforma y runtime no está soportado","No hay una variante de inicio para esta combinación. No fuerces la ejecución.",False),
 "UNITY_R1_LOADER_ARCHITECTURE_UNSUPPORTED":("error","No hay paquete BepInEx para esta arquitectura","El instalador Mono solo dispone de paquetes oficiales fijados para Windows x86/x64.",False),
 "UNITY_R1_LOADER_ARCHIVE_CONTAINS_PLUGIN_PATH":("error","El paquete del loader intenta reemplazar el plugin","El paquete oficial y el plugin Unity R1 deben permanecer separados. La instalación fue cancelada.",False),
 "UNITY_R1_LOADER_ARCHIVE_SIZE_INVALID":("error","El tamaño del paquete del loader no es válido","Vuelve a descargar el release oficial. Se rechazan paquetes vacíos o que superan el límite de seguridad.",True),
 "UNITY_R1_LOADER_ARCHIVE_SYMLINK":("error","El paquete del loader contiene un enlace simbólico","El ZIP fue rechazado por seguridad. Utiliza el release oficial verificado.",False),
 "UNITY_R1_LOADER_ARCHIVE_TRUNCATED":("error","El paquete del loader está incompleto","El contenido extraído no coincide con el tamaño anunciado. Vuelve a descargar el paquete oficial.",True),
 "UNITY_R1_LOADER_ASSET_HASH_INVALID":("error","El SHA-256 del paquete oficial no es válido","El manifiesto contiene un hash mal formado. Corrige el manifiesto antes de instalar.",False),
 "UNITY_R1_LOADER_ASSET_MISSING":("error","Falta el paquete oficial para esta arquitectura","El manifiesto no contiene el release de BepInEx requerido. Actualiza el paquete de instalación.",False),
 "UNITY_R1_LOADER_ASSET_URL_UNTRUSTED":("error","El paquete apunta a un origen no confiable","La descarga no procede del release oficial fijado de BepInEx. Fue bloqueada.",False),
 "UNITY_R1_LOADER_DUPLICATE_ARCHIVE_PATH":("error","El paquete contiene rutas duplicadas","El ZIP no es seguro para extraer. Descarga de nuevo el release oficial.",False),
 "UNITY_R1_LOADER_EXTRACTED_SIZE_INVALID":("error","El contenido extraído supera el límite de seguridad","El paquete fue rechazado para evitar una extracción excesiva. Comprueba que sea el release esperado.",False),
 "UNITY_R1_LOADER_FILE_SIZE_INVALID":("error","Un archivo del loader supera el tamaño permitido","El paquete no coincide con el formato esperado. No se instalaron sus archivos.",False),
 "UNITY_R1_LOADER_MANIFEST_INVALID":("error","El manifiesto de paquetes del loader no es válido","Revisa el esquema, la versión fijada, los enlaces oficiales y los hashes SHA-256.",False),
 "UNITY_R1_LOOPBACK_ONLY":("error","El servicio solo puede escuchar en localhost","Configura el servicio para escuchar en 127.0.0.1. No se permite exponer el puente en la red.",False),
 "UNITY_R1_PREPARATION_NOT_STARTED":("warning","La preparación todavía no ha comenzado","Completa la instalación y el inventario antes de consultar el progreso o iniciar el servicio.",False),
 "UNITY_R1_RESTORE_MANIFEST_CHANGED":("error","El manifiesto cambió durante la restauración","La restauración se detuvo para evitar borrar archivos ajenos. Comprueba el registro y vuelve a diagnosticar.",False),
 "UNITY_R1_RESTORE_PATH_CHANGED":("error","Una ruta cambió durante la restauración","La restauración se detuvo porque la ruta dejó de ser segura. Revisa la copia de prueba antes de repetirla.",False),
 "UNITY_R1_SERVICE_ALREADY_STARTED":("warning","El servicio local ya está iniciado","Utiliza la sesión existente. No es necesario iniciar un segundo servicio.",False),
 "UNITY_R1_SESSION_CLOSED":("warning","La sesión ya está cerrada","Crea una sesión nueva para continuar.",False),
 "UNITY_R1_UNSAFE_DIRECTORY":("error","Se encontró una carpeta insegura","Una carpeta necesaria es un enlace o un archivo. Corrige el conflicto en la copia de prueba.",False),
 "UNITY_R1_WORKER_DID_NOT_STOP":("warning","El worker no se detuvo","Espera a que finalice la solicitud OPUS activa y vuelve a intentar el cierre o la restauración.",True),

 "UNITY_R1_RUNTIME_INPUT_INVALID":("error","Los datos de la solicitud en tiempo de ejecución no son válidos","Comprueba el identificador del juego, el plan de preparación, el modelo OPUS y el idioma antes de enviar el texto.",False),
 "UNITY_R1_PACKAGE_TARGET_EXISTS":("error","El destino del paquete ya existe","El instalador no sobrescribe archivos. Revisa el archivo de destino en la copia de prueba y resuelve el conflicto sin borrar datos ajenos.",False),
 "UNITY_R1_ALREADY_INSTALLED":("warning","El paquete ya está instalado","Ya existe un manifiesto de instalación. No repitas la instalación; verifica el estado actual o utiliza la restauración registrada.",False),
 "UNITY_R1_REMOTE_OR_UNVERIFIED_TRANSLATOR_REJECTED":("error","Se rechazó un traductor remoto o no verificado","La sesión solo acepta el adaptador OPUS local compartido y verificado. No se usará un servicio remoto ni un traductor alternativo.",False),
 "UNITY_R1_OPUS_MODEL_ID_REQUIRED":("error","Falta el identificador del modelo OPUS","Configura el model_id real del worker OPUS local y utiliza el mismo identificador en la sesión.",False),
 "UNITY_R1_PLAN_ARGUMENTS_INVALID":("error","Los argumentos del plan de preparación no son válidos","Comprueba los identificadores de juego, plan y modelo, y que el límite inicial de unidades sea mayor que cero.",False),
 "UNITY_R1_TRANSLATION_INPUT_INVALID":("error","El texto o idioma de traducción no es válido","Envía texto de origen no vacío y selecciona uno de los idiomas admitidos por el adaptador.",False),
 "UNITY_R1_RUNTIME_PLAN_NOT_FOUND":("error","No se encontró el plan de preparación activo","Vuelve a preparar el juego y comprueba que el identificador del plan y del modelo coincida con la sesión.",False),
 "UNITY_R1_OPUS_VALIDATION_REJECTED":("error","OPUS rechazó la validación de la traducción","La validación local no aprobó el resultado. Conserva el texto original y revisa el worker OPUS y sus reglas de validación.",False),
 "UNITY_R1_SHARED_OPUS_CONTRACT_INVALID":("error","El adaptador OPUS local no cumple el contrato requerido","El adaptador debe implementar translate y validate_translation, además de identificarse como OPUS local.",False),
 "UNITY_R1_PACKAGE_PATH_INVALID":("error","El paquete contiene una ruta de archivo no permitida","El instalador rechazó rutas absolutas, rutas que salen del directorio del paquete o el nombre reservado del manifiesto.",False),
 "UNITY_R1_RUNTIME_TEXT_INVALID":("error","El texto recibido en tiempo de ejecución no es válido","Comprueba que el texto no esté vacío, no contenga caracteres NUL y no supere el límite de longitud.",False),
 "UNITY_R1_OPUS_EMPTY_RESULT":("error","OPUS devolvió una traducción vacía","El worker no produjo texto traducido utilizable. Revisa su estado y vuelve a intentar la unidad después de corregirlo.",True),
 "UNITY_R1_PROFILE_NOT_CERTIFIED":("warning","El perfil no está certificado para esta instalación","Esta ruta de instalación requiere un recibo de aceptación de juego real para el perfil exacto. No instales con un perfil solo detectado o de piloto.",False),
 "UNITY_R1_MANIFEST_MISSING":("error","Falta el manifiesto de instalación","No se encontró el registro que permite verificar los archivos administrados. No realices una limpieza manual automática.",False),
 "UNITY_R1_MANIFEST_INVALID":("error","El manifiesto de instalación no es válido","El esquema o la lista de archivos no se puede verificar. Conserva los archivos y revisa el registro antes de restaurar.",False),
}
SURFACES=(("ugui","uGUI","uGUI"),("textmeshpro","TextMeshPro","TextMeshPro"),("textmesh","TextMesh","TextMesh"),("ngui","NGUI UILabel","NGUI"),("ui_toolkit","UI Toolkit TextElement","UI Toolkit"),("imgui","IMGUI Label","IMGUI"))


def _safe_regular(root: Path, relative: str) -> bool:
    current=root
    for part in Path(relative).parts:
        current=current/part
        if current.is_symlink(): return False
    return current.is_file()


def _variant(report: dict) -> str | None:
    platform,backend,arch=report.get("platform"),report.get("backend"),report.get("architecture")
    loaders=report.get("loaders") or []
    if backend=="mono" and platform=="windows" and arch in {"x86","x64"}:
        if not loaders or all(x.get("id")=="bepinex" and x.get("version")==SUPPORTED_MONO_LOADER_VERSION for x in loaders): return "mono"
    if backend=="il2cpp" and platform in {"windows","linux"} and arch=="x64":
        if any(x.get("id")=="bepinex" and x.get("version")==SUPPORTED_IL2CPP_LOADER_VERSION for x in loaders) and all(x.get("id")=="bepinex" for x in loaders): return "il2cpp"
    return None


def _loader_preflight(report: dict, variant: str | None) -> dict:
    loaders=report.get("loaders") or []
    loader=next((x for x in loaders if x.get("id")=="bepinex"),None)
    root_value=report.get("game_root")
    root=Path(root_value) if isinstance(root_value,str) and root_value else None
    if variant=="mono":
        if loader is None: return {"status":"installer-will-provide","required_version":SUPPORTED_MONO_LOADER_VERSION,"observed_version":None,"missing_files":[]}
        observed=loader.get("version")
        if observed!=SUPPORTED_MONO_LOADER_VERSION: return {"status":"version-mismatch","required_version":SUPPORTED_MONO_LOADER_VERSION,"observed_version":observed,"missing_files":[]}
        if root is None: return {"status":"not-checked","required_version":SUPPORTED_MONO_LOADER_VERSION,"observed_version":observed,"missing_files":[]}
        missing=[p for p in ("BepInEx/core/BepInEx.dll","winhttp.dll") if not _safe_regular(root,p)]
        return {"status":"verified" if not missing else "components-missing","required_version":SUPPORTED_MONO_LOADER_VERSION,"observed_version":observed,"missing_files":missing}
    if variant=="il2cpp":
        observed=None if loader is None else loader.get("version")
        if observed!=SUPPORTED_IL2CPP_LOADER_VERSION: return {"status":"missing" if loader is None or not observed else "version-mismatch","required_version":SUPPORTED_IL2CPP_LOADER_VERSION,"observed_version":observed,"missing_files":[]}
        if root is None: return {"status":"not-checked","required_version":SUPPORTED_IL2CPP_LOADER_VERSION,"observed_version":observed,"missing_files":[]}
        missing=[p for p in ("BepInEx/core/BepInEx.Unity.IL2CPP.dll","BepInEx/core/BepInEx.Core.dll","BepInEx/LogOutput.log") if not _safe_regular(root,p)]
        doorstop=("winhttp.dll",) if report.get("platform")=="windows" else ("libdoorstop.so","libdoorstop_x64.so")
        if not any(_safe_regular(root,p) for p in doorstop): missing.append("winhttp.dll" if report.get("platform")=="windows" else "libdoorstop.so | libdoorstop_x64.so")
        return {"status":"verified" if not missing else "components-missing","required_version":SUPPORTED_IL2CPP_LOADER_VERSION,"observed_version":observed,"missing_files":missing}
    return {"status":"not-applicable","required_version":None,"observed_version":None if loader is None else loader.get("version"),"missing_files":[]}


def _registry() -> dict:
    try:
        value=json.loads((Path(__file__).resolve().with_name("compatibility_profiles.json")).read_text(encoding="utf-8"))
        return value if isinstance(value,dict) else {}
    except (OSError,ValueError): return {}


def build_compatibility_report(report: dict, profile: dict | None=None, inventory: dict | None=None, *, registry: dict | None=None) -> dict:
    report=report if isinstance(report,dict) else {}
    registry=registry if isinstance(registry,dict) else _registry()
    profile=profile or evaluate_profile(report,set())
    variant=_variant(report)
    loader=_loader_preflight(report,variant)
    version_exact=bool(report.get("unity_version") and report.get("version_confidence")=="exact")
    runtime_known=report.get("backend") in {"mono","il2cpp"}
    arch_known=report.get("architecture") in {"x86","x64","arm32","arm64","universal"}
    matrix=[
      {"id":"windows-mono-x86","platform":"windows","backend":"mono","architecture":"x86","supported":True,"certified":False,"plugin":"UnityR1.Mono.dll","loader":"BepInEx 5.4.23.6","installation":"R1 installs the pinned official archive when no existing loader is present and verifies its SHA-256.","real_game_validation":"pending"},
      {"id":"windows-mono-x64","platform":"windows","backend":"mono","architecture":"x64","supported":True,"certified":False,"plugin":"UnityR1.Mono.dll","loader":"BepInEx 5.4.23.6","installation":"R1 installs the pinned official archive when no existing loader is present and verifies its SHA-256.","real_game_validation":"pending"},
      {"id":"windows-il2cpp-x64","platform":"windows","backend":"il2cpp","architecture":"x64","supported":True,"certified":False,"plugin":"UnityR1.IL2CPP.dll","loader":"BepInEx 6.0.0-be.793 existente","installation":"R1 adds only its plugin; BepInEx 6 and Doorstop must already be installed and verified.","real_game_validation":"pending"},
      {"id":"linux-il2cpp-x64","platform":"linux","backend":"il2cpp","architecture":"x64","supported":True,"certified":False,"plugin":"UnityR1.IL2CPP.dll","loader":"BepInEx 6.0.0-be.793 existente","installation":"R1 adds only its plugin; BepInEx 6 and Doorstop must already be installed and verified.","real_game_validation":"pending"},
    ]
    ui_registry=registry.get("text_surfaces",{}) if isinstance(registry.get("text_surfaces"),dict) else {}
    surfaces=[]
    for sid,name,reg_name in SURFACES:
        state=ui_registry.get(reg_name,{}).get("state","not-recorded")
        surfaces.append({"id":sid,"name":name,"implementation":state,"automated_evidence":"synthetic-harness" if "harness" in state else "source-and-build-check","real_game_validation":"pending-user-test"})
    if loader["status"] in {"version-mismatch","components-missing","missing"} and variant:
        overall,summary,recommendation="installation-blocked","El adaptador existe, pero faltan archivos del loader o la versión no coincide.","Corrige los archivos o la versión indicados en loader_preflight y vuelve a diagnosticar."
    elif profile.get("state")=="certified":
        overall,summary,recommendation="certified","Este perfil exacto tiene un recibo válido de juego real.","Mantén las versiones registradas; cualquier cambio requiere nueva validación."
    elif profile.get("pilot_available") and not version_exact:
        overall,summary,recommendation="pilot-eligible","El runtime, la plataforma y la arquitectura permiten una prueba reversible, pero la versión exacta de Unity no quedó confirmada. Este perfil no puede certificarse todavía.","Solo continúa en una copia independiente que hayas confirmado. Si el juego no inicia, restaura la copia y conserva el diagnóstico."
    elif profile.get("pilot_available"):
        overall,summary,recommendation="pilot-eligible","La combinación coincide con un adaptador, pero todavía no está certificada.","Prueba solo en una copia independiente, con confirmación expresa y restauración verificable."
    elif profile.get("state")=="incomplete-evidence":
        reasons=report.get("detection_reasons") or []
        if "unity-version-authoritative-conflict" in reasons:
            summary="Las fuentes principales de versión de Unity discrepan. No se permite instalar hasta resolver esa contradicción."
        else:
            missing=[]
            if not report.get("unity_version") or report.get("version_confidence")!="exact": missing.append("versión exacta de Unity")
            if report.get("backend") not in {"mono","il2cpp"}: missing.append("runtime Mono/IL2CPP")
            if report.get("architecture") not in {"x86","x64","arm32","arm64","universal"}: missing.append("arquitectura")
            if report.get("platform") not in {"windows","linux","macos"}: missing.append("plataforma")
            if not report.get("executable_sha256"): missing.append("SHA-256 del ejecutable")
            summary="Faltan datos verificables: "+", ".join(missing or ["evidencia del ejecutable"])+"."
        overall,recommendation="incomplete-detection","No fuerces la instalación. Conserva el informe detallado y corrige la evidencia que falta."
    else:
        overall,summary,recommendation="detected-not-supported","El juego fue detectado, pero esta combinación no tiene un instalador nativo habilitado.","No fuerces la instalación. Conserva el informe y espera un adaptador."
    requirements=[
      {"id":"unity-version","label":"Versión de Unity","status":"verified" if version_exact else "pilot-only" if profile.get("pilot_available") else "incomplete","observed":report.get("unity_version"),"confidence":report.get("version_confidence"),"evidence":report.get("version_evidence",[])},
      {"id":"runtime","label":"Runtime","status":"verified" if runtime_known and report.get("backend")!="ambiguous" else "unknown","observed":report.get("backend")},
      {"id":"architecture","label":"Arquitectura","status":"verified" if arch_known and variant else "unsupported","observed":report.get("architecture")},
      {"id":"loader","label":"Loader","status":loader["status"],"observed":loader["observed_version"],"required":loader["required_version"],"missing_files":loader["missing_files"]},
      {"id":"opus","label":"OPUS local","status":"requires-live-session","detail":"La detección no ejecuta OPUS; la sesión debe recibir el adaptador local real y validar el model_id."},
      {"id":"real-game","label":"Prueba dentro del juego","status":"pending-user-test","detail":"La compilación y los harness no sustituyen una prueba real de carga, presentación y restauración."},
    ]
    return {
      "schema":"unity-r1-compatibility-report-v1","state":overall,"summary":summary,"recommendation":recommendation,
      "detected":{"platform":report.get("platform"),"unity_version":report.get("unity_version"),"version_confidence":report.get("version_confidence"),"version_evidence":report.get("version_evidence",[]),"version_sources":report.get("version_sources",[]),"authoritative_version_source":report.get("authoritative_version_source"),"detection_reasons":report.get("detection_reasons",[]),"backend":report.get("backend"),"backend_evidence":report.get("backend_evidence",[]),"architecture":report.get("architecture"),"architecture_evidence":report.get("architecture_evidence"),"loaders":report.get("loaders") or [],"executable_hash_available":bool(report.get("executable_sha256")),"executable_hash_prefix":str(report.get("executable_sha256",""))[:12] or None},
      "unity_version_policy":{
        "detection":"all-identifiable-versions" if registry.get("policy",{}).get("detect_all_identifiable_versions") else "registry-controlled",
        "version_whitelist":registry.get("policy",{}).get("version_whitelist"),
        "certification":"exact-profile-and-valid-real-game-receipt-required",
        "note":"Se reconocen todas las versiones identificables. Si la versión exacta falta o solo existe evidencia secundaria, puede autorizarse únicamente un piloto reversible con runtime/plataforma/arquitectura verificables; la certificación siempre exige versión exacta y prueba real."
      },
      "unsupported_policy":{
        "default_state":"detected-not-supported",
        "rule":"Cualquier combinación fuera de support_matrix se detecta pero no se modifica ni se instala.",
        "examples":[
          {"platform":"linux","backend":"mono","architecture":"any","supported":False,"reason":"No existe instalador Linux Mono."},
          {"platform":"macos","backend":"mono-or-il2cpp","architecture":"any","supported":False,"reason":"No existe adaptador nativo macOS."},
          {"platform":"windows","backend":"il2cpp","architecture":"x86-or-arm","supported":False,"reason":"IL2CPP solo admite x64."},
          {"platform":"linux","backend":"il2cpp","architecture":"x86-or-arm","supported":False,"reason":"IL2CPP solo admite x64."},
          {"platform":"windows","backend":"mono","architecture":"arm-or-universal","supported":False,"reason":"Mono solo admite x86/x64."},
          {"platform":"unknown","backend":"unknown-or-ambiguous","architecture":"unknown","supported":False,"reason":"No hay evidencia suficiente para elegir un instalador."}
        ]
      },
      "profile":{"key":profile.get("key"),"state":profile.get("state"),"installable":bool(profile.get("installable")),"pilot_available":bool(profile.get("pilot_available")),"requires_pilot_confirmation":bool(profile.get("requires_pilot_confirmation")),"certified":profile.get("state")=="certified","reasons":profile.get("reasons",[])},
      "selected_plugin":{"variant":variant,"filename":"UnityR1.Mono.dll" if variant=="mono" else "UnityR1.IL2CPP.dll" if variant=="il2cpp" else None},
      "loader_preflight":loader,"requirements":requirements,"support_matrix":matrix,"ui_surfaces":surfaces,
      "inventory":{"status":"not-run" if inventory is None else "complete" if inventory.get("complete") else "partial","counts":{} if inventory is None else inventory.get("counts",{}),"binary_status":None if inventory is None else inventory.get("binary_status"),"unsupported_extensions":[] if inventory is None else inventory.get("unsupported_extensions",[])},
      "certification":{"certified":profile.get("state")=="certified","real_game_receipt_required":True,"real_game_validation":"pending" if profile.get("state")!="certified" else "passed","note":"La detección, compilación y pruebas sintéticas no certifican un juego real."},
    }


def diagnose_error(error: object, *, report: dict | None=None, profile: dict | None=None, phase: str | None=None) -> dict:
    raw=str(error) if error is not None else ""
    match=re.search(r"(UNITY_R1_[A-Z0-9_]+)",raw)
    code=match.group(1) if match else None
    affected=None
    if code=="UNITY_R1_INSTALL_TARGET_EXISTS" and ":" in raw:
        candidate=raw.split(":",1)[1].strip().replace("\\","/")
        if candidate and not candidate.startswith("/") and ".." not in candidate.split("/"): affected=candidate[:240]
    if code in ERRORS:
        severity,title,message,retryable=ERRORS[code]
    elif isinstance(error,urllib.error.URLError):
        code,severity,title,message,retryable="UNITY_R1_LOADER_DOWNLOAD_FAILED","error","No se pudo descargar el paquete oficial","Comprueba la conexión y vuelve a intentarlo; la descarga debe pasar la verificación SHA-256.",True
    elif isinstance(error,(TimeoutError,subprocess.TimeoutExpired)):
        code,severity,title,message,retryable="UNITY_R1_OPERATION_TIMEOUT","warning","La operación superó el tiempo de espera","Comprueba si OPUS o el sistema de archivos siguen trabajando y vuelve a intentarlo.",True
    elif isinstance(error,PermissionError):
        code,severity,title,message,retryable="UNITY_R1_PERMISSION_DENIED","error","No hay permisos para acceder a un archivo","Cierra el juego y comprueba los permisos de la copia de prueba.",False
    elif isinstance(error,OSError):
        code,severity,title,message,retryable="UNITY_R1_FILESYSTEM_ERROR","error","El sistema de archivos rechazó la operación","Comprueba espacio, permisos y archivos bloqueados.",False
    else:
        code=code or "UNITY_R1_UNCLASSIFIED_ERROR"
        severity,title,message,retryable="error","Se produjo un error que necesita revisión","Guarda este diagnóstico y los logs de Unity R1/OPUS sin tokens ni secretos.",False
    labels={"detection":"detección","installation":"instalación","preparation":"preparación","service":"servicio local","launch":"inicio del juego","runtime":"ejecución","restoration":"restauración","shutdown":"cierre"}
    evidence={}
    if isinstance(report,dict):
        for key in ("platform","unity_version","backend","architecture","version_confidence"):
            if report.get(key) is not None: evidence[key]=report[key]
    if isinstance(profile,dict) and profile.get("state"): evidence["profile_state"]=profile["state"]
    value={"schema":"unity-r1-diagnostic-v1","status":"warning" if severity=="warning" else "error","severity":severity,"phase":labels.get(phase,phase or "no especificada"),"code":code,"title":title,"message":message,"retryable":retryable,"evidence":evidence,"exception_type":type(error).__name__ if error is not None else None}
    if affected: value["affected_path"]=affected
    return value


def build_session_diagnostics(session: object) -> dict:
    report=getattr(session,"report",{}) or {}
    profile=getattr(session,"profile",{}) or {}
    inventory=getattr(session,"inventory_report",None)
    installation=getattr(session,"installation_report",None)
    compatibility=build_compatibility_report(report,profile,inventory)
    preparation=getattr(session,"preparation",None)
    progress=None
    progress_error=None
    if preparation is not None:
        try: progress=preparation.progress()
        except Exception as exc: progress_error=diagnose_error(exc,report=report,profile=profile,phase="preparation")
    service=getattr(session,"service",None)
    server=getattr(service,"server",None) if service is not None else None
    thread=getattr(service,"http_thread",None) if service is not None else None
    worker=getattr(service,"worker",None) if service is not None else None
    running=bool(server is not None and thread is not None and thread.is_alive())
    worker_running=bool(worker is not None and getattr(worker,"alive",False))
    diagnostic=getattr(session,"last_diagnostic",None) or progress_error
    if diagnostic and diagnostic.get("severity")=="error": status,summary="attention-required",diagnostic.get("title","Hay un problema que necesita revisión.")
    elif compatibility["state"] in {"installation-blocked","detected-not-supported","incomplete-detection"}: status,summary=compatibility["state"],compatibility["summary"]
    elif profile.get("pilot_available") and not getattr(session,"selected_copy_confirmed",False): status,summary="pilot-confirmation-required","El perfil requiere confirmación de piloto en una copia independiente."
    elif running: status,summary="running","El servicio local de Unity R1 está activo."
    elif installation is not None: status,summary="installed","El plugin está instalado; el servicio todavía no está activo."
    else: status,summary="ready-to-install",compatibility["summary"]
    receipt=None if not isinstance(installation,dict) else {k:installation.get(k) for k in ("state","certification","loader_version","plugin_relative","loader_installed_by_r1")}
    return {
      "schema":"unity-r1-session-diagnostics-v1","status":status,"summary":summary,"diagnostic":diagnostic,"compatibility":compatibility,
      "installation":{"state":"not-installed" if installation is None else "installed","receipt":receipt},
        "restoration":{
            "state":"not-run" if getattr(session,"last_restore_report",None) is None else "restored" if session.last_restore_report.get("restored") else "blocked",
            "removed":[] if getattr(session,"last_restore_report",None) is None else session.last_restore_report.get("removed",[]),
            "conflicts":[] if getattr(session,"last_restore_report",None) is None else session.last_restore_report.get("conflicts",[]),
        },
      "inventory":{"state":"not-started" if inventory is None else "complete" if inventory.get("complete") else "partial","counts":{} if inventory is None else inventory.get("counts",{}),"binary_status":None if inventory is None else inventory.get("binary_status"),"unsupported_extensions":[] if inventory is None else inventory.get("unsupported_extensions",[])},
      "preparation":{"state":"not-started" if preparation is None else "active","progress":progress},
      "service":{"state":"running" if running else "stopped" if service is not None else "not-started","host":"127.0.0.1" if running else None,"port":None if server is None else server.server_port,"worker":"running" if worker_running else "stopped" if worker is not None else "not-started"},
      "runtime":{"session_open":not bool(getattr(session,"closed",False)),"platform":report.get("platform"),"backend":report.get("backend"),"architecture":report.get("architecture")},
      "next_action":diagnostic.get("message") if diagnostic else compatibility["recommendation"],
    }
