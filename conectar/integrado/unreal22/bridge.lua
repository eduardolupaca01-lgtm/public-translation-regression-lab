-- Unreal IA V0.2: whole ADV messages BEFORE native per-character composition.
-- Reflected typed properties only; no native offsets or executable writes.
local base=os.getenv("IA_UNREAL_SESSION")
if not base or base=="" then return end
local function file(n) return base.."/"..n end
local function hex(s) return (s:gsub(".",function(c)return string.format("%02x",string.byte(c))end)) end
local function unhex(s)
 if #s%2~=0 or s:find("[^0-9a-f]") then return nil end
 return (s:gsub("..",function(cc)return string.char(tonumber(cc,16))end))
end
local hooks={}
local map,targets,requested={}, {}, {}
local offset,captured,applied,errors,dc,da,loads,talks,parses,rows=0,0,0,0,0,0,0,0,0,0
local busy=false
local function hook_count() local n=0;for _ in pairs(hooks) do n=n+1 end;return n end
local function mark()
 local f=io.open(file("runtime-state.txt"),"w")
 if f then f:write(table.concat({captured,applied,errors,dc,da,hook_count(),loads,talks,parses,rows},",").."\n");f:close() end
end
local function load_map()
 local f=io.open(file("answers.tsv"),"rb")
 if not f then return end
 f:seek("set",offset)
 for i=1,5000 do
  local start=f:seek()
  local line=f:read("*l")
  if not line then break end
  local a,b=line:match("^([0-9a-f]+)\t([0-9a-f]+)\tEND$")
  if not a then f:seek("set",start);break end
  a,b=unhex(a),unhex(b)
  if a and b then map[a]=b;targets[b]=true end
  offset=f:seek()
 end
 f:close()
end
local function plain(value)
 if type(value)=="string" then return value end
 local ok,s=pcall(function()return value:ToString()end)
 if ok and type(s)=="string" then return s end
 return nil
end
local function readparam(p)
 local ok,v=pcall(function()return p:get()end)
 if ok then return plain(v) end
 return nil
end
local function text_allowed(s)
 return type(s)=="string" and #s>=2 and #s<=28000 and not s:find("%z") and s:find("[%a\128-\255]") and not targets[s] and not s:match("^[/\\]") and not s:match("^%w+_[%w_]+$")
end
local function ask(kind,s)
 if type(s)~="string" or #s>28000 or #s==0 then return end
 local k=kind..s
 if requested[k] or captured>=30000 then return end
 local f=io.open(file("requests.tsv"),"ab")
 if f then
  f:write(kind.."\t"..hex(s).."\n");f:close()
  requested[k]=true;captured=captured+1
  if kind=="D" then dc=dc+1 end
 end
end
local function find_target(s)
 if not text_allowed(s) then return nil end
 local t=map[s]
 if t and t~=s then return t end
 return nil
end
local function dialog_param(p)
 local s=readparam(p)
 if not text_allowed(s) then return end
 local t=find_target(s)
 if t then
  -- v3.0.1 StrProperty setter accepts UTF-8 Lua strings.
  p:set(t);applied=applied+1;da=da+1
 else ask("D",s) end
end
local function dialog_array(arr,first,last,request_limit)
 local n=#arr
 if n<1 or n>4096 then return end
 first=math.max(1,math.min(n,first));last=math.min(n,last)
 local pending=0
 for i=first,last do
  local ok,s=pcall(function()return plain(arr[i])end)
  if ok and text_allowed(s) then
   local t=find_target(s)
   if t then
    -- TArray<FString> only, replace existing element, never resize.
    local wrote=pcall(function()arr[i]=t end)
    if wrote then applied=applied+1;da=da+1 else errors=errors+1 end
   elseif pending<request_limit then ask("D",s);pending=pending+1 end
  end
 end
end
local function guarded(fn)
 return function(...)
  local ok=pcall(fn,...)
  if not ok then errors=errors+1 end
 end
end
local function on_load(context,filename,output,success)
 loads=loads+1
 load_map()
 local p=readparam(filename);if p then ask("S",p) end
 local ok,v=pcall(function()return success:get()end)
 if ok and v==false then return end
 local arr=output:get()
 dialog_array(arr,1,math.min(#arr,1024),24)
end
local function on_talk(context,startrow)
 talks=talks+1
 load_map()
 local obj=context:get()
 if not obj:IsValid() then return end
 local arr=obj.MessageData
 local n=#arr
 -- The native field is the verified TArray<FString>. Work only on rows
 -- already present; no modifications to scripting, state or selection IDs.
 if n<=64 then dialog_array(arr,1,n,8)
 else
  local idx=tonumber(startrow:get()) or 0
  local first=math.max(1,math.min(n,idx+1))
  dialog_array(arr,first,math.min(n,first+40),12)
 end
end
local function on_parse(context,source)
 parses=parses+1;load_map();dialog_param(source)
end
local function on_row(context,source)
 rows=rows+1;load_map();dialog_param(source)
end
local function install_one(name,path,before,after)
 if hooks[name] then return end
 local ok,a,b=pcall(RegisterHook,path,before,after)
 if ok and a then hooks[name]={a,b} end
end
local noop=function() end
local function install_hooks()
 -- Native UFunction pre/post behavior verified against the official 3.0.1 API.
 install_one("load","/Script/KinoshitaLib.RyohInterpreterBase:LoadMessageData",noop,guarded(on_load))
 install_one("talk","/Script/KinoshitaLib.AdventureBase:TalkStart",guarded(on_talk),noop)
 install_one("parse","/Script/KinoshitaLib.AdventureBase:ParseTalk",guarded(on_parse),noop)
 install_one("row","/Script/KinoshitaLib.AdventureBase:SetTextRow",guarded(on_row),noop)
end
local function name_allowed(widget)
 local ok,n=pcall(function()return widget:GetFullName():lower()end)
 if not ok then return false end
 if n:find("default__",1,true) or n:find("speakername",1,true) or n:find("charactername",1,true) or n:find("playername",1,true) or n:find("unitname",1,true) then return false end
 -- ADV creates ONE widget per glyph; translating these corrupts sentences.
 if n:find("partscharacterwidget",1,true) or n:find("partsbacklogcharacter",1,true) or n:find("textcharacter",1,true) or n:find("textruby",1,true) then return false end
 return true
end
local function update(w)
 if not w:IsValid() or not name_allowed(w) then return end
 local ok,visibility=pcall(function()return w:GetVisibility()end)
 if ok and (visibility==1 or visibility==2) then return end
 local s=w:GetText():ToString()
 if not text_allowed(s) then return end
 local t=find_target(s)
 if t then w:SetText(FText(t));applied=applied+1
 else ask("U",s) end
end
local function pulse()
 if busy then return end
 busy=true
 local ok=pcall(function()
  load_map();install_hooks()
  for _,cls in ipairs({"TextBlock","RichTextBlock"}) do
   local widgets=FindAllOf(cls)
   if widgets then
    for i=1,math.min(#widgets,1500) do
     local success=pcall(update,widgets[i])
     if not success then errors=errors+1 end
    end
   end
  end
  mark()
 end)
 if not ok then errors=errors+1;mark() end
 busy=false
end
local f=io.open(file("runtime-boot.txt"),"wb")
if f then f:write("ia-unreal-ue4ss-v2\n");f:close() end
load_map()
install_hooks()
mark()
LoopAsync(500,function()
 ExecuteInGameThread(pulse)
 return false
end)
