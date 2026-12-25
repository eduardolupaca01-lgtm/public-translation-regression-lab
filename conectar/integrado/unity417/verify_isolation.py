"""Fail if anything other than the new Unity integration is changed."""
import subprocess
base="0d09de8709de18fef3ddf78ebeda4694c00612bd"
allowed={
 ".github/workflows/conectar-unity-r17.yml",
 "conectar/integrado/apply_unity_417.py",
 "conectar/integrado/build_unity_417.py",
 "conectar/integrado/integrar_unity_417.py",
}
prefix="conectar/integrado/unity417/"
files=subprocess.check_output(["git","diff","--name-only",base,"HEAD"],text=True).splitlines()
if not files or any(n not in allowed and not n.startswith(prefix) for n in files):
    raise RuntimeError("UNITY_417_ENGINE_ISOLATION:"+repr(files))
print("UNITY_417_OTHER_19_MOTORS_SOURCE_UNCHANGED",flush=True)
