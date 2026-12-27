from pathlib import Path
import os,sys,json,hashlib,zipfile,io,subprocess,shutil,stat
HERE=Path(__file__).resolve().parent
def digest(v):return hashlib.sha256(v).hexdigest()
def run(*args):subprocess.run([str(a) for a in args],check=True)
def project(path,name,reference):
 path.mkdir()
 for src in (("Native.cs","Tables.cs") if name=="UnityRA.R23" else ("Weave.cs",) if name=="Weave" else ("Tests.cs","Tables.cs")):
  shutil.copyfile(HERE/src,path/src)
 kind="<OutputType>Exe</OutputType>" if name!="UnityRA.R23" else ""
 ref=f'<ItemGroup><Reference Include="{reference.stem}"><HintPath>{reference}</HintPath><Private>true</Private></Reference></ItemGroup>' if reference else ""
 (path/"Build.csproj").write_text(f'<Project Sdk="Microsoft.NET.Sdk"><PropertyGroup><TargetFramework>net6.0</TargetFramework><AssemblyName>{name}</AssemblyName><LangVersion>latest</LangVersion>{kind}</PropertyGroup>{ref}</Project>',encoding="utf8")
 run("dotnet","build",path/"Build.csproj","-c","Release","-o",path/"compiled")
 return path/"compiled"/(name+".dll")
def package(base,out,catalog):
 prior=next(p for p in catalog if p["ID"]=="ra08-il2cpp-x64-r17")
 assert prior["ArchiveSHA256"]=="c2eecff49fa4e0e614390c3e1a8837b603a204791a865f2bd2f9ddfd914ab315"
 newid="ra08-il2cpp-x64-r23";out=out/newid;out.mkdir()
 with zipfile.ZipFile(base) as z:old=z.read("unity-ra/"+prior["ID"]+".zip")
 assert digest(old)==prior["ArchiveSHA256"]
 with zipfile.ZipFile(io.BytesIO(old)) as z:
  assert len(z.namelist())==len(set(z.namelist()))
  payload={n:z.read(n) for n in z.namelist()}
 core=out/"core";core.mkdir()
 for name in ("0Harmony.dll","Mono.Cecil.dll"):(core/name).write_bytes(payload["BepInEx/core/"+name])
 plugin="BepInEx/plugins/UnityRA/UnityRA.IL2CPP.dll";source=out/"old.dll";source.write_bytes(payload[plugin])
 assert digest(payload[plugin])=="55a3e9ff3a890dc5348f84cf22342b8f5a738fbd75c6c3f2f0c42a919ff1164b"
 helper=project(out/"helper","UnityRA.R23",core/"0Harmony.dll")
 weave=project(out/"weave","Weave",core/"Mono.Cecil.dll")
 test=project(out/"tests","Tests",None)
 run("dotnet",test)
 result=out/"patched.dll";run("dotnet",weave,source,helper,result)
 hname="BepInEx/plugins/UnityRA/UnityRA.R23.dll"
 assert hname not in payload
 payload[plugin]=result.read_bytes();payload[hname]=helper.read_bytes()
 for n in (plugin,hname):assert payload[n][:2]==b"MZ" and b"BSJB" in payload[n]
 buf=io.BytesIO()
 with zipfile.ZipFile(buf,"w",zipfile.ZIP_DEFLATED,compresslevel=5) as z:
  for n,v in sorted(payload.items()):
   info=zipfile.ZipInfo(n,(2026,1,1,0,0,0));info.compress_type=zipfile.ZIP_DEFLATED;info.external_attr=(stat.S_IFREG|0o644)<<16;z.writestr(info,v)
 archive=buf.getvalue();pin=prior.copy()
 pin.update(ID=newid,Version="2020.3.19f1",ArchiveSHA256=digest(archive),BuildEvidenceSHA256=digest(json.dumps({"base":prior["ArchiveSHA256"],"plugin":digest(payload[plugin]),"helper":digest(payload[hname]),"runtime_tested":False},sort_keys=True).encode()))
 catalog.append(pin)
 print("R23_PACKAGE_HASH",pin["ArchiveSHA256"],flush=True)
 return {"unity-ra/"+newid+".zip":archive}
