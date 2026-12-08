"""Exercise the installed R54 picture projector in actual NW.js Canvas.
Generated neutral fixtures only: no commercial graphics, source or saves.
"""
import argparse,hashlib,json,re,secrets,subprocess,time
from pathlib import Path
from probe_r51_nw_runtime import get_runtime,qa_directory
from probe_rpg_r49_package import check,invoke
BUILD="RPG-MVMZ-R54-JA-FIX11-20261207"
BOOT=r"""
const fs=nw.require("fs"),path=nw.require("path"),crypto=nw.require("crypto");
var content=path.dirname(process.execPath),state={errors:0};
function regularUnder(base,file,max){
 try{const st=fs.lstatSync(file),relative=path.relative(fs.realpathSync(base),fs.realpathSync(file));
 return st.isFile()&&!st.isSymbolicLink()&&st.size>0&&st.size<=max&&relative&&!relative.startsWith(".."+path.sep)&&!path.isAbsolute(relative);}catch(_){return false;}
}
function inputFormActive(){return false;}
function remNativeActive(){return false;}
function pluginEnabled(pattern){return pattern.test("MOG_TitleCommands");}
function r48JapaneseLocale(){return true;}
function Sprite_Picture(name,bitmap){this._pictureName=name;this.bitmap=bitmap;this.visible=true;this.refreshes=0;}
Sprite_Picture.prototype.updateBitmap=function(){return "native";};
Sprite_Picture.prototype._refresh=function(){this.refreshes++;};
"""
PROBE=r"""
(function(){
 const sha=b=>crypto.createHash("sha256").update(b).digest("hex"),folder=path.join(content,"img","pictures");
 fs.mkdirSync(folder,{recursive:true});
 const originalSystem=fs.readFileSync(path.join(content,"data","System.json"));
 function make(name){
  const canvas=document.createElement("canvas");canvas.width=223;canvas.height=61;
  const ctx=canvas.getContext("2d");
  ctx.fillStyle="#654321";ctx.fillRect(0,0,223,61);
  ctx.fillStyle="#add8ee";ctx.fillRect(49,12,125,37);
  ctx.font="bold 25px Arial";ctx.textAlign="center";ctx.textBaseline="middle";
  ctx.fillStyle="#101010";ctx.fillText("図書館",111,30);
  const bytes=Buffer.from(canvas.toDataURL("image/png").split(",")[1],"base64");
  const file=path.join(folder,name+".png");fs.writeFileSync(file,bytes);
  const bitmap={width:223,height:61,context:ctx,isReady:()=>true,_baseTexture:{updates:0,update(){this.updates++;}}};
  return {file,bytes,canvas,ctx,bitmap,prior:ctx.getImageData(0,0,223,61).data.slice()};
 }
 const good=make("ic06"),bad=make("ic07"),other=make("ic999");
 const panelCanvas=document.createElement("canvas");panelCanvas.width=1280;panelCanvas.height=720;
 const panelCtx=panelCanvas.getContext("2d");panelCtx.fillStyle="#694426";panelCtx.fillRect(0,0,1280,720);
 const panelBytes=Buffer.from(panelCanvas.toDataURL("image/png").split(",")[1],"base64");
 const panelFile=path.join(folder,"UIerozukan025.png");fs.writeFileSync(panelFile,panelBytes);
 const panelBitmap={width:1280,height:720,context:panelCtx,isReady:()=>true,_baseTexture:{updates:0,update(){this.updates++;}}};
 const panelOriginal=panelCtx.getImageData(0,0,1280,720).data.slice();
 const panelGroup={kind:"help",sha:sha("UIerozukan025\0"+sha(panelBytes)+"\n"),entries:{UIerozukan025:"Ayuda"}};
 const panelRects=r54PictureRects(panelGroup,"UIerozukan025",1280,720);
 const statusCanvas=document.createElement("canvas");statusCanvas.width=1152;statusCanvas.height=720;
 const statusCtx=statusCanvas.getContext("2d");statusCtx.fillStyle="#654321";statusCtx.fillRect(0,0,1152,720);
 const statusBefore=statusCtx.getImageData(0,0,1152,720).data.slice();
 const statusBitmap={width:1152,height:720,context:statusCtx,_baseTexture:{updates:0,update(){this.updates++;}}};
 const statusRects=r64PictureRects(1152,720);
 const statusPaint=r54Paint(statusBitmap,statusRects);
 const statusAfter=statusCtx.getImageData(0,0,1152,720).data;
 const statusRegions=new Set();let statusOutside=true;
 for(let y=0;y<720;y++)for(let x=0;x<1152;x++){
    const i=(y*1152+x)*4;
    if(statusBefore[i]===statusAfter[i]&&statusBefore[i+1]===statusAfter[i+1]&&statusBefore[i+2]===statusAfter[i+2]&&statusBefore[i+3]===statusAfter[i+3])continue;
    const hit=statusRects.findIndex(r=>x>=r.x&&x<r.x+r.w&&y>=r.y&&y<r.y+r.h);
    if(hit<0)statusOutside=false;else statusRegions.add(hit);
 }
 const phaseCanvas=document.createElement("canvas");phaseCanvas.width=180;phaseCanvas.height=64;
 const phaseCtx=phaseCanvas.getContext("2d");phaseCtx.fillStyle="#326d57";phaseCtx.fillRect(0,0,180,64);
 phaseCtx.fillStyle="#ffffff";phaseCtx.font="bold 22px Arial";phaseCtx.fillText("朝1",69,40);
 const phaseOriginal=phaseCtx.getImageData(0,0,180,64).data.slice();
 const phaseBytes=Buffer.from(phaseCanvas.toDataURL("image/png").split(",")[1],"base64");
 const phaseFile=path.join(folder,"朝1.png");fs.writeFileSync(phaseFile,phaseBytes);
 const phaseBitmap={width:180,height:64,context:phaseCtx,isReady:()=>true,_baseTexture:{updates:0,update(){this.updates++;}}};
 const phaseGroup={kind:"phase",sha:sha("朝1\0"+sha(phaseBytes)+"\n"),entries:{"朝1":"Mañana 1"}};
 const digest=sha("ic06\0"+sha(good.bytes)+"\n");
 r54Profiles={profiles:[{systemSHA:sha(originalSystem),suffix:".png",groups:[
  {kind:"icons",sha:digest,entries:{ic06:"Biblioteca"}},
  {kind:"icons",sha:"0".repeat(64),entries:{ic07:"Ayuntamiento"}},panelGroup,phaseGroup
 ]}]};
 // Generated transparent two-state title image. Exercise the installed
 // loadTitle2 wrapper and its verified local file/profile, not game assets.
 const titleDir=path.join(content,"img","titles2");fs.mkdirSync(titleDir,{recursive:true});
 const titleCanvas=document.createElement("canvas");titleCanvas.width=83;titleCanvas.height=60;
 const titleCtx=titleCanvas.getContext("2d");titleCtx.font="bold 16px Arial";titleCtx.fillStyle="#555";
 titleCtx.fillText("開始",12,20);titleCtx.fillText("開始",12,50);
 const titleOriginal=titleCtx.getImageData(0,0,83,60).data.slice();
 const titleBytes=Buffer.from(titleCanvas.toDataURL("image/png").split(",")[1],"base64");
 const titleFile=path.join(titleDir,"Command_0.png_");fs.writeFileSync(titleFile,titleBytes);
 const titleBitmap={width:83,height:60,context:titleCtx,isReady:()=>true,_baseTexture:{updates:0,update(){this.updates++;}}};
 const unknownTitle={width:83,height:60,context:titleCtx,isReady:()=>true,_baseTexture:{updates:0,update(){this.updates++;}}};
 window.ImageManager={loadTitle2(name){return name==="Command_0"?titleBitmap:unknownTitle;}};
 r56Profile={system:sha(originalSystem),actors:"0".repeat(64),titles:{Command_0:{sha:sha(titleBytes),w:83,text:"Nueva partida"}}};
 r56InstallTitle();
 const titleResult=ImageManager.loadTitle2("Command_0");
 ImageManager.loadTitle2("Unknown");
 r54InstallPictures();
 const gs=new Sprite_Picture("ic06",good.bitmap),bs=new Sprite_Picture("ic07",bad.bitmap),os=new Sprite_Picture("ic999",other.bitmap),hs=new Sprite_Picture("UIerozukan025",panelBitmap),ps=new Sprite_Picture("朝1",phaseBitmap);
 const deadline=Date.now()+10000;
 const timer=setInterval(()=>{
  gs.updateBitmap();bs.updateBitmap();os.updateBitmap();hs.updateBitmap();ps.updateBitmap();
  if((r54Stats.painted===3&&r54Stats.deniedGroups===1&&r56Stats.titles===1)||Date.now()>deadline){
   clearInterval(timer);
   for(let i=0;i<8;i++)gs.updateBitmap();
   const after=good.ctx.getImageData(0,0,223,61).data;
   let insideChanged=false,outsideSame=true;
   for(let y=0;y<61;y++)for(let x=0;x<223;x++){
    const i=(y*223+x)*4,different=Array.from(after.slice(i,i+4)).some((v,j)=>v!==good.prior[i+j]);
    if(x>=50&&x<173&&y>=13&&y<48)insideChanged=insideChanged||different;
    else if(different)outsideSame=false;
   }
   const equal=(fixture)=>Array.from(fixture.ctx.getImageData(0,0,223,61).data).every((v,i)=>v===fixture.prior[i]);
   const pafter=panelCtx.getImageData(0,0,1280,720).data,regionHits=new Set();let panelOutside=true;
   for(let y=0;y<720;y++)for(let x=0;x<1280;x++){
    const i=(y*1280+x)*4;
    if(pafter[i]===panelOriginal[i]&&pafter[i+1]===panelOriginal[i+1]&&pafter[i+2]===panelOriginal[i+2]&&pafter[i+3]===panelOriginal[i+3])continue;
    const hit=panelRects.findIndex(r=>x>=r.x&&x<r.x+r.w&&y>=r.y&&y<r.y+r.h);
    if(hit<0)panelOutside=false;else regionHits.add(hit);
   }
   const titleAfter=titleCtx.getImageData(0,0,83,60).data;
   const split=83*30*4,frames=[false,false];
   for(let i=0;i<titleAfter.length;i++){if(titleAfter[i]!==titleOriginal[i])frames[i<split?0:1]=true;}
   const phaseAfter=phaseCtx.getImageData(0,0,180,64).data;let phaseInside=false,phaseOutside=true;
   for(let y=0;y<64;y++)for(let x=0;x<180;x++){
    const i=(y*180+x)*4;
    const diff=phaseAfter[i]!==phaseOriginal[i]||phaseAfter[i+1]!==phaseOriginal[i+1]||phaseAfter[i+2]!==phaseOriginal[i+2]||phaseAfter[i+3]!==phaseOriginal[i+3];
    if(x>=43&&x<137&&y>=15&&y<49)phaseInside=phaseInside||diff;else if(diff)phaseOutside=false;
   }
   const receipt={statusPaint,statusOutside,statusRegions:statusRegions.size,statusOneUpdate:statusBitmap._baseTexture.updates===1,phaseInside,phaseOutside,phaseFileUnchanged:sha(fs.readFileSync(phaseFile))===sha(phaseBytes),phaseOneUpdate:phaseBitmap._baseTexture.updates===1&&ps.refreshes===1,titleFrames:frames.every(Boolean),titleOnce:r56Stats.titles===1&&titleBitmap._baseTexture.updates===1&&unknownTitle._baseTexture.updates===0,
    titleFileUnchanged:sha(fs.readFileSync(titleFile))===sha(titleBytes),titleNativeIdentity:titleResult===titleBitmap,helpRegions:regionHits.size,helpOutsideSame:panelOutside,helpFileUnchanged:sha(fs.readFileSync(panelFile))===sha(panelBytes),helpOneUpdate:panelBitmap._baseTexture.updates===1&&hs.refreshes===1,schema:"r54-canvas-v1",nw:process.versions.nw,painted:r54Stats.painted,verified:r54Stats.verifiedGroups,denied:r54Stats.deniedGroups,
    insideChanged,outsideSame,wrongHashUntouched:equal(bad),unknownUntouched:equal(other),
    filesUnchanged:[good,bad,other].every(f=>sha(fs.readFileSync(f.file))===sha(f.bytes)),
    oneTextureUpdate:good.bitmap._baseTexture.updates===1&&gs.refreshes===1,originalCall:gs.updateBitmap()==="native"};
   const dst=path.join(content,"r54-picture-result.json");
   fs.writeFileSync(dst+".tmp",JSON.stringify(receipt),"utf8");fs.renameSync(dst+".tmp",dst);
   nw.App.quit();
  }
 },50);
})();
"""
def run(a):
    with qa_directory("r54-canvas-") as tmp, qa_directory("r54-canvas-profile-") as profile:
        root,_=get_runtime(tmp,a.runtime_archive)
        files={"package.json":json.dumps({"name":"ia-r54-qa-"+secrets.token_hex(6),"main":"index.html","window":{"width":640,"height":360},"chromium-args":"--disable-gpu"}).encode(),
               "data/System.json":b'{"locale":"ja_JP","startMapId":1}',"js/plugins.js":b"var $plugins = [];",
               "index.html":b'<html lang="ja"><meta charset="utf-8"><body><script src="qa.js"></script></body></html>'}
        for stem in ("rmmz_core","rmmz_managers","rmmz_objects","rmmz_scenes","rmmz_windows"):
            files["js/"+stem+".js"]=b"// neutral fixture"
        (root/"js"/"plugins").mkdir(parents=True,exist_ok=True)
        for name,raw in files.items():
            p=root/name;p.parent.mkdir(parents=True,exist_ok=True);p.write_bytes(raw)
        out=invoke([a.audit,"--game",root/"nw.exe","--package",a.package])
        check(BUILD in out,"R54_CANVAS_INSTALL_ID")
        plugin=(root/"js/plugins/IATraductora.js").read_text("utf8")
        check(BUILD in plugin,"R54_CANVAS_PLUGIN_ID")
        start=plugin.index("// R54 shared display vocabulary, verified local picture-label profiles.")
        end=plugin.index("function stableDisplay(text,identity){",start)
        (root/"qa.js").write_text(BOOT+plugin[start:end]+PROBE,encoding="utf8")
        report=root/"r54-picture-result.json"
        proc=subprocess.Popen([str(root/"nw.exe"),"--user-data-dir="+str(profile),"--disable-breakpad","--disable-crash-reporter"],cwd=root,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        try:
            deadline=time.monotonic()+45
            while time.monotonic()<deadline and not report.is_file() and proc.poll() is None:time.sleep(.1)
            check(report.is_file(),"R54_CANVAS_NO_RECEIPT")
            result=json.loads(report.read_text("utf8"))
            print("R54_CANVAS_RECEIPT "+json.dumps(result,ensure_ascii=True),flush=True)
            check(result.get("nw")=="0.114.0" and result.get("painted")==3 and result.get("verified")==3 and result.get("denied")==1 and result.get("helpRegions")==16,"R54_CANVAS_COUNTS")
            for name in ("insideChanged","outsideSame","wrongHashUntouched","unknownUntouched","filesUnchanged","oneTextureUpdate","originalCall","helpOutsideSame","helpFileUnchanged","helpOneUpdate","titleFrames","titleOnce","titleFileUnchanged","titleNativeIdentity","phaseInside","phaseOutside","phaseFileUnchanged","phaseOneUpdate"):
                check(result.get(name) is True,"R54_CANVAS_"+name)
            check(result.get("statusPaint") is True and result.get("statusOutside") is True and result.get("statusRegions")==15 and result.get("statusOneUpdate") is True,"R64_STATUS_CANVAS_REGIONS")
            proc.wait(timeout=20)
        finally:
            if proc.poll() is None:
                subprocess.run(["taskkill","/PID",str(proc.pid),"/T","/F"],capture_output=True,timeout=20);proc.wait(timeout=20)
        invoke([a.audit,"--game",root/"nw.exe","--recover"])
        for name,raw in files.items():check((root/name).read_bytes()==raw,"R54_CANVAS_ORIGINAL_CHANGED")
        result["restored"]=True
        result["native_game_certified"]=False
        a.report.write_text(json.dumps(result,sort_keys=True)+"\n",encoding="utf8")
        print("R54_ACTUAL_NW_CANVAS_VERIFIED_REGION_AND_RESTORE_PASS",flush=True)
if __name__=="__main__":
    p=argparse.ArgumentParser()
    p.add_argument("--runtime-archive",type=Path,required=True);p.add_argument("--audit",type=Path,required=True);p.add_argument("--package",type=Path,required=True);p.add_argument("--report",type=Path,required=True)
    run(p.parse_args())
