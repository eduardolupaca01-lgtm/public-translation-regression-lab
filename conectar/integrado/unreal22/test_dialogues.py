"""Synthetic exact hooks and complete-message publication (no game files)."""
from pathlib import Path
from threading import Event
import tempfile,unittest,ctypes,ctypes.util,os
from catalogs import Scenario
from translate import Work,key
from dialogues import DialogueIndex,variants
from session import RuntimeBridge,runtime_mode,runtime_failure
class DialogueTests(unittest.TestCase):
    def setUp(self):
        self.source="#N(Speaker)#V(Voice_01)Hello there.\r\nWelcome to town!"
        self.target="#N(Speaker)#V(Voice_01)Hola.\r\n¡Bienvenido!"
        self.path="../../../Dice/Content/data/adv/Scenario/scenario01_en.tab"
        self.idx=DialogueIndex({self.path:Scenario((self.source,"Next message."))})
    def test_full_not_partial(self):
        with tempfile.TemporaryDirectory() as d:
            w=Work(Path(d),Path(d)/"worker.exe");w.add(self.source,self.path)
            w.mem[key("Hello there.")]="Hola."
            self.assertEqual(w.complete(self.source),self.source)
            w.mem[key("Welcome to town!")]="¡Bienvenido!"
            self.assertEqual(w.complete(self.source),self.target)
            self.assertEqual(variants(self.source,self.target)["Hello there.\nWelcome to town!"],"Hola.\n¡Bienvenido!")
    def test_seed_before_game_and_scene_request(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);w=Work(p,p/"worker.exe");w.add(self.source,self.path)
            w.mem[key("Hello there.")]="Hola.";w.mem[key("Welcome to town!")]="¡Bienvenido!"
            bridge=RuntimeBridge(p/"session",w,Event(),self.idx);bridge.publish()
            pairs={}
            for line in (bridge.path/"answers.tsv").read_text().splitlines():
                a,b,end=line.split("\t");self.assertEqual(end,"END");pairs[bytes.fromhex(a).decode()]=bytes.fromhex(b).decode()
            self.assertEqual(pairs[self.source],self.target)
            self.assertEqual(pairs["Hello there.\nWelcome to town!"],"Hola.\n¡Bienvenido!")
            (bridge.path/"requests.tsv").write_text("S\t"+self.path.encode().hex()+"\nD\t"+"Visible dialogue!".encode().hex()+"\n")
            bridge._requests();self.assertEqual(bridge.active_scene,self.path)
            self.assertEqual(w.tasks[w._take()[0]],"Visible dialogue!")
    @unittest.skipUnless(ctypes.util.find_library("lua5.4"),"Lua 5.4 interpreter library not installed")
    def test_lua_native_hooks_mocked(self):
        # Actual Lua code, simulated RemoteUnrealParam and typed FString arrays.
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)
            answer=f"{self.source.encode().hex()}\t{self.target.encode().hex()}\tEND\n"
            (p/"answers.tsv").write_text(answer,encoding="ascii")
            script=f"""
local hooks={{}}
function RegisterHook(p,pre,post)
 assert(p:find("LoadMessageData",1,true)==nil and p:find("ParseTalk",1,true)==nil,"unsafe reflected out-parameter hook")
 assert(post==nil,"unexpected post hook")
 hooks[p]={{pre=pre}};return 1,2
end
function LoopAsync(ms,f) end
function ExecuteInGameThread(f) f() end
function FindAllOf(s) return {{}} end
local function wrap(x)
 return {{value=x,get=function(self)return self.value end,set=function(self,v)self.value=v end}}
end
local function str(hex)
 return (hex:gsub("..",function(cc)return string.char(tonumber(cc,16))end))
end
local a=str("{self.source.encode().hex()}")
local b=str("{self.target.encode().hex()}")
dofile("{(Path(__file__).parent/"bridge.lua").as_posix()}")
assert(hooks["/Script/KinoshitaLib.RyohInterpreterBase:LoadMessageData"]==nil)
assert(hooks["/Script/KinoshitaLib.AdventureBase:ParseTalk"]==nil)
local talk=hooks["/Script/KinoshitaLib.AdventureBase:TalkStart"]
local obj={{IsValid=function()return true end,MessageData={{a}}}}
talk.pre(wrap(obj),wrap(0));assert(obj.MessageData[1]==b)
local row=hooks["/Script/KinoshitaLib.AdventureBase:SetTextRow"]
local src=wrap(a);row.pre(wrap({{}}),src);assert(src.value==b)
"""
            (p/"mock.lua").write_text(script,encoding="utf8")
            lib=ctypes.CDLL(ctypes.util.find_library("lua5.4"))
            lib.luaL_newstate.restype=ctypes.c_void_p
            lib.luaL_openlibs.argtypes=[ctypes.c_void_p];lib.lua_close.argtypes=[ctypes.c_void_p]
            lib.luaL_loadfilex.argtypes=[ctypes.c_void_p,ctypes.c_char_p,ctypes.c_char_p];lib.luaL_loadfilex.restype=ctypes.c_int
            lib.lua_pcallk.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_int,ctypes.c_int,ctypes.c_longlong,ctypes.c_void_p];lib.lua_pcallk.restype=ctypes.c_int
            lib.lua_tolstring.argtypes=[ctypes.c_void_p,ctypes.c_int,ctypes.c_void_p];lib.lua_tolstring.restype=ctypes.c_char_p
            old=os.environ.get("IA_UNREAL_SESSION");old_adv=os.environ.get("IA_UNREAL_ADV")
            os.environ["IA_UNREAL_SESSION"]=str(p);os.environ["IA_UNREAL_ADV"]="1"
            state=lib.luaL_newstate()
            try:
                lib.luaL_openlibs(state);code=lib.luaL_loadfilex(state,os.fsencode(p/"mock.lua"),None)
                if code==0:code=lib.lua_pcallk(state,0,0,0,0,None)
                self.assertEqual(code,0,lib.lua_tolstring(state,-1,None))
            finally:
                lib.lua_close(state)
                if old is None:os.environ.pop("IA_UNREAL_SESSION",None)
                else:os.environ["IA_UNREAL_SESSION"]=old
                if old_adv is None:os.environ.pop("IA_UNREAL_ADV",None)
                else:os.environ["IA_UNREAL_ADV"]=old_adv
            self.assertTrue((p/"runtime-boot.txt").is_file())
            self.assertEqual((p/"runtime-activity.txt").read_text().strip(),"row:complete")
            self.assertIn(",2,0,1,0,1",(p/"runtime-state.txt").read_text())
    def test_recovery(self):
        old={"revision":"unreal-v0.2","state":"game-error","runtime":"boot-observed","runtime_mode":"adv"}
        self.assertEqual(runtime_mode(old),"adv")
        old["revision"]="unreal-v0.3"
        self.assertEqual(runtime_mode(old),"umg-only")
        old["runtime_mode"]="umg-only"
        self.assertEqual(runtime_mode(old),"static")
        old["state"]="exited"
        self.assertEqual(runtime_mode(old),"umg-only")
        self.assertEqual(runtime_mode(old,retry=True),"adv")
        self.assertEqual(runtime_mode(old,static=True),"static")
        self.assertEqual(runtime_failure("Error executing hook pre-callback LoadMessageData: [push_boolproperty] data pointer is nullptr",""),"UE4SS_NULL_OUT_PARAM_LOADMESSAGEDATA")
        self.assertEqual(runtime_failure("","talk:write-message-array"),"ADV_NATIVE_OPERATION_INTERRUPTED")
    def test_script_path_variants(self):
        with tempfile.TemporaryDirectory() as d:
            w=Work(Path(d),Path(d)/"worker.exe")
            self.assertEqual(self.idx.prioritize_scene(w,"data/ADV/Scenario/Scenario01.sc"),self.path)

if __name__=="__main__":unittest.main()
