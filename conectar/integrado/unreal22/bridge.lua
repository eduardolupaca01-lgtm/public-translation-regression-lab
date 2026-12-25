-- IA Traductora Unreal: only presentation widgets, no modification of gameplay data.
-- UE4SS 3.0.1 public Lua API; runtime compatibility must be verified on the game.
local base=os.getenv("IA_UNREAL_SESSION")
if not base or base=="" then return end
local function file(n) return base.."/"..n end
local function hex(s) return (s:gsub(".",function(c)return string.format("%02x",string.byte(c))end)) end
local function unhex(s)
 if #s%2~=0 or s:find("[^0-9a-f]") then return nil end
 return (s:gsub("..",function(cc)return string.char(tonumber(cc,16))end))
end
local map,targets,requested={}, {}, {}
local offset,captured,applied,errors=0,0,0,0
local busy=false
local function mark()
 local f=io.open(file("runtime-state.txt"),"w")
 if f then f:write(tostring(captured)..","..tostring(applied)..","..tostring(errors).."\n");f:close() end
end
local function load_map()
 local f=io.open(file("answers.tsv"),"rb")
 if not f then return end
 f:seek("set",offset)
 for i=1,3000 do
  local start=f:seek()
  local line=f:read("*l")
  if not line then break end
  -- Incomplete append is retried next pulse.
  local a,b=line:match("^([0-9a-f]+)\t([0-9a-f]+)\tEND$")
  if not a then f:seek("set",start);break end
  a,b=unhex(a),unhex(b)
  if a and b then map[a]=b;targets[b]=true end
  offset=f:seek()
 end
 f:close()
end
local function name_allowed(widget)
 local ok,n=pcall(function()return widget:GetFullName():lower()end)
 if not ok then return false end
 if n:find("default__",1,true) or n:find("speakername",1,true) or n:find("charactername",1,true) or n:find("playername",1,true) or n:find("unitname",1,true) then return false end
 return true
end
local function text_allowed(s)
 return type(s)=="string" and #s>=2 and #s<=14000 and not s:find("%z") and s:find("[%a\128-\255]") and not targets[s] and not s:match("^[/\\]") and not s:match("^%w+_[%w_]+$")
end
local function ask(s)
 if requested[s] or captured>=20000 then return end
 local f=io.open(file("requests.tsv"),"ab")
 if f then f:write(hex(s).."\n");f:close();requested[s]=true;captured=captured+1 end
end
local function update(w)
 if not w:IsValid() or not name_allowed(w) then return end
 local ok,visibility=pcall(function()return w:GetVisibility()end)
 if ok and (visibility==1 or visibility==2) then return end
 local s=w:GetText():ToString()
 if not text_allowed(s) then return end
 local t=map[s]
 if t and t~=s then w:SetText(FText(t));applied=applied+1
 elseif not t then ask(s) end
end
local function pulse()
 if busy then return end
 busy=true
 local ok=pcall(function()
  load_map()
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
if f then f:write("ia-unreal-ue4ss-v1\n");f:close() end
LoopAsync(850,function()
 ExecuteInGameThread(pulse)
 return false
end)
