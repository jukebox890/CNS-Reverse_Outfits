-- Run with Lua 5.4 or LuaJIT from a source checkout, or use Test-Timers.py.
-- Only synthetic objects and callbacks are used. No game files are required.
local Accessory = ...
if type(Accessory) ~= "table" then
    local source = debug.getinfo(1, "S").source:gsub("^@", "")
    local directory = source:match("^(.*[/\\])") or ""
    Accessory = assert(loadfile(directory .. "../app/Assets/CNSRuntime/AccessoryLink.lua"))()
end

local function run(mode)
    -- Runtime contract tests with synthetic asset identities and typed properties.
    local nextID,nativeCalls=0,0
    local function object(kind,name)
        nextID=nextID+1
        local o={kind=kind,name=name,address=nextID,alive=true}
        function o:IsValid() nativeCalls=nativeCalls+1;return self.alive end
        function o:GetAddress() return self.address end
        function o:GetFullName() return self.kind..' '..self.name end
        function o:IsA(value)
            if type(value)=='table' then value=value.name end
            local exact='/Script/Engine.'..self.kind
            return exact==value or value=='/Script/Engine.MaterialInstance' and
                (self.kind=='MaterialInstanceConstant' or self.kind=='MaterialInstanceDynamic')
        end
        return o
    end
    local engineClasses={}
    for _,name in ipairs({'Actor','SkeletalMeshComponent'}) do
        local c=object('Class','/Script/Engine.'..name)
        function c:IsChildOf(parent) return self.name==parent.name end
        engineClasses[c.name]=c
    end
    function StaticFindObject(name) return engineClasses[name] end
    local function klass(name,fields)
        local c=object('BlueprintGeneratedClass','/Game/Test/'..name..'.'..name..'_C')
        function c:ForEachProperty(callback)
            for _,row in ipairs(fields or {}) do
                local p={}
                function p:GetFullName() return row.kind..' '..row.name end
                function p:GetPropertyClass() return engineClasses['/Script/Engine.'..row.type] end
                function p:GetFName() return {ToString=function() return row.name end} end
                if callback(p) then break end
            end
        end
        function c:GetSuperStruct() return nil end
        return c
    end
    local function component(name,mesh,mats,owner)
        local c=object('SkeletalMeshComponent','/Game/Level.'..name)
        c.SkeletalMesh=object('SkeletalMesh',mesh);c.materials=mats;c.owner=owner;c.AttachChildren={};c.writes=0
        function c:GetOwner() return self.owner end
        function c:GetMaterial(i) return self.materials[i+1] end
        function c:GetNumMaterials() return #self.materials end
        function c:SetMaterial(i,value) self.materials[i+1]=value;self.writes=self.writes+1 end
        function c:GetPostProcessInstance() return self.post end
        function c:GetAnimInstance() return nil end
        return c
    end
    local function unrealArray(items)
        return {ForEach=function(_,callback)
            for i,value in ipairs(items) do if callback(i,{get=function() return value end}) then break end end
        end}
    end
    local source=object('MaterialInstanceConstant','/Game/Test/Shared.Shared')
    local other=object('MaterialInstanceConstant','/Game/Test/Other.Other')
    local blue=object('MaterialInstanceConstant','/Game/OutfitReversalPrepared/Materials/Blue.Blue');blue.Parent=source
    local white=object('MaterialInstanceConstant','/Game/OutfitReversalPrepared/Materials/White.White');white.Parent=source
    local blueMID=object('MaterialInstanceDynamic','/Game/Level.BlueMID');blueMID.Parent=blue
    local whiteMID=object('MaterialInstanceDynamic','/Game/Level.WhiteMID');whiteMID.Parent=white
    local player=object('Actor','/Game/Level.Player')
    local mainMesh='/Game/Test/Body.Body'
    local body=component('Body',mainMesh,{blueMID},player)
    function player:GetSBSkeletalMeshComponent(i) if i==0 then return body end end
    local dynamic=component('Dynamic','/Game/Test/Aux.Aux',{source,other},player)
    local attachedOnly=component('AttachedOnly','/Game/Test/Aux.Aux',{source},player)
    body.AttachChildren=unrealArray({dynamic,attachedOnly})
    local holder=object('Actor','/Game/Level.Holder')
    function holder:GetOwner() return player end
    holder.SourcePointer=body
    local default=component('Default','/Game/Test/Aux.Aux',{source,other},holder)
    holder.DefaultPointer=default;holder.DynamicPointer=dynamic
    holder.class=klass('Holder',{{kind='ObjectProperty',name='SourcePointer',type='SkeletalMeshComponent'},
        {kind='ObjectProperty',name='DefaultPointer',type='SkeletalMeshComponent'},
        {kind='ObjectProperty',name='DynamicPointer',type='SkeletalMeshComponent'},
        {kind='WeakObjectProperty',name='WeakDanger',type='Actor'}})
    function holder:GetClass() return self.class end
    setmetatable(holder,{__index=function(_,name) if name=='WeakDanger' then error('WEAK PROPERTY READ') end end})
    local anim=object('AnimInstance','/Game/Level.BodyAnim')
    anim.HolderPointer=holder;anim.class=klass('Animation',{{kind='ObjectProperty',name='HolderPointer',type='Actor'}})
    function anim:GetClass() return self.class end
    function anim:GetOwningComponent() return body end
    body.post=anim
    local function variant(mat)
     return {mesh=mainMesh,materials={mat.name},accessorySources={{sourceMaterial=source.name,bodySlot=0,preparedMaterial=mat.name}}}
    end
    local prepared={schemaVersion=1,outfits={test={variants={variant(white)},previousVersions={{variants={variant(blue)}}}}}}
    local bridge=Accessory.new({prepared=prepared})
    bridge.CaptureMesh('EVE','Mesh',body,player)
    bridge.Tick()
    assert(dynamic.materials[1]==blueMID and default.materials[1]==blueMID,'both live auxiliary components must link')
    assert(attachedOnly.materials[1]==blueMID,'documented TArray/RemoteParam attachment enumeration must work')
    assert(dynamic.materials[2]==other and default.materials[2]==other,'unmatched materials must stay original')
    assert(dynamic.writes==1 and default.writes==1)
    for _=1,5 do bridge.Tick() end
    assert(dynamic.writes==1 and default.writes==1,'unchanged state must not perform repeated SetMaterial')
    body.materials[1]=whiteMID;bridge.Tick()
    assert(dynamic.materials[1]==whiteMID and default.materials[1]==whiteMID,'selecting another saved colour version must update both')
    body.materials[1]=source;bridge.Tick()
    assert(dynamic.materials[1]==source and default.materials[1]==source,'original selection must restore both auxiliaries')
    body.materials[1]=blueMID;bridge.CaptureMesh("EVE","Mesh",body,player);bridge.Tick()
    assert(dynamic.materials[1]==blueMID)
    dynamic.materials[1]=other -- Another mod takes ownership. Do not overwrite it.
    bridge.Tick();assert(dynamic.materials[1]==other)
    body.SkeletalMesh=object('SkeletalMesh','/Game/Test/Different.Different');bridge.Tick()
    assert(default.materials[1]==source,'leaving the outfit must restore still-owned slots')
    assert(dynamic.materials[1]==other,'restoration must preserve another writer')
    -- A disconnected actor/component with matching source materials is never scanned.
    local stranger=component('Stranger','/Game/Test/Aux.Aux',{source},object('Actor','/Game/Level.Stranger'))
    assert(stranger.writes==0)
    -- Recreated components are discovered via the actual attachment/holder graph.
    body.SkeletalMesh=object('SkeletalMesh',mainMesh);body.materials[1]=blueMID;bridge.CaptureMesh('EVE','Mesh',body,player)
    dynamic.alive=false
    local replacement=component('Replacement','/Game/Test/Aux.Aux',{source},player)
    holder.DynamicPointer=replacement;body.AttachChildren={replacement}
    for _=1,3 do bridge.Tick() end
    assert(replacement.materials[1]==blueMID,'a recreated ribbon must inherit current prepared colour')
    replacement.SkeletalMesh=object('SkeletalMesh','/Game/Test/Reused.Reused');replacement.materials[1]=other
    bridge.Tick();assert(replacement.materials[1]==other,'a component reused for another mesh must not receive old materials')
    -- Scheduler contract: no permanent loop and no native reads while dormant.
    local delays, games, stale = {}, {}, {}
    local directCalls, legacyCalls, gameCalls, ticks = 0, 0, 0, 0
    local function legacyDelay(ms, fn)
        assert(ms == 1000)
        legacyCalls = legacyCalls + 1
        delays[#delays+1] = {fn = fn}
    end
    local function gameDispatch(fn)
        gameCalls = gameCalls + 1
        games[#games+1] = fn
    end
    ExecuteWithDelay, ExecuteInGameThread = legacyDelay, gameDispatch
    ExecuteInGameThreadWithDelay, IsValidDelayedActionHandle, IsDelayedActionActive = nil, nil, nil
    if mode == "disabled" then
        ExecuteInGameThreadWithDelay = false
    elseif mode ~= "legacy" then
        function ExecuteInGameThreadWithDelay(ms, fn)
            assert(ms == 1000)
            directCalls = directCalls + 1
            if mode == "direct" or mode == "both" or mode == "switch" and directCalls <= 4 then
                delays[#delays+1] = {fn = fn, direct = true}
                return directCalls
            end
            -- A loader can retain the callback even if it reports failure.
            stale[#stale+1] = fn
            if mode == "throws" then error("timer disabled") end
            if mode == "nil" then return nil end
            if mode == "false" then return false end
            if mode == "zero" then return 0 end
            if mode == "negative" then return -1 end
            if mode == "fraction" then return 1.5 end
            if mode == "string" then return "1" end
            return directCalls
        end
        if mode == "direct" then
            ExecuteWithDelay, ExecuteInGameThread = nil, nil
        elseif mode == "invalid" then
            function IsValidDelayedActionHandle(handle) return false end
        elseif mode == "both" or mode == "switch" or mode == "inactive" or mode == "status error" then
            function IsDelayedActionActive(handle)
                assert(handle == directCalls)
                if mode == "status error" then error("unavailable status") end
                return mode == "both" or mode == "switch" and handle <= 4
            end
        end
    end
    local function checkStale()
        local reads, count, queued = nativeCalls, #delays, #games
        for _, fn in ipairs(stale) do fn() end
        assert(nativeCalls == reads and #delays == count and #games == queued,
            "an old callback consumed pending work or accessed a UObject")
    end
    local function step()
        checkStale()
        assert(#delays <= 1 and #games == 0, "duplicated timer")
        local job = table.remove(delays, 1)
        if not job then return end
        local before, count = nativeCalls, ticks
        job.fn()
        if not job.direct then
            assert(nativeCalls == before and ticks == count, "async timer must not access UObjects")
        end
        stale[#stale+1] = job.fn
        checkStale()
        local fn = table.remove(games, 1)
        if fn then fn(); stale[#stale+1] = fn end
        assert(ticks <= count + 1 and #delays <= 1 and #games == 0, "duplicate game-thread work")
        checkStale()
    end
    local function selection(mat)
        return {Mesh=mainMesh,Materials={mat.name},OutfitColoursPrepared=true}
    end
    local scheduled=Accessory.new({prepared=prepared})
    local tick = scheduled.Tick
    function scheduled.Tick()
        ticks = ticks + 1
        tick()
    end
    scheduled.Start(); scheduled.Start(); assert(#delays==0 and #games==0,'startup must be dormant')
    scheduled.CaptureMesh('EVE','Mesh',body,player)
    scheduled.SelectionChanged('EVE','Body',selection(blue))
    assert(#delays==1,'capture and selection must coalesce')
    scheduled.SelectionChanged('EVE','Body',{Mesh=mainMesh,Materials={}})
    local idleCalls=nativeCalls
    for _=1,20 do step() end
    assert(#delays==0 and #games==0 and nativeCalls==idleCalls,'original choice must cancel all repeated/native work')
    -- A prepared outfit with no auxiliary components exhausts a bounded probe window.
    body.post=nil;body.AttachChildren={};body.materials[1]=blueMID
    scheduled.CaptureMesh('EVE','Mesh',body,player)
    scheduled.SelectionChanged('EVE','Body',selection(blue))
    for _=1,20 do step() end
    assert(ticks == 8, "eight unsuccessful probes should end polling")
    assert(#delays==0 and #games==0,'no auxiliaries must not cause an indefinite loop')
    idleCalls=nativeCalls
    for _=1,10 do step() end
    assert(nativeCalls==idleCalls,'no native polling after empty probe window')
    -- A delayed spawned component inside the probe window is still discovered.
    scheduled.SelectionChanged('EVE','Body',selection(blue))
    for _=1,3 do step() end
    local late=component('Late','/Game/Test/Aux.Aux',{source},player)
    body.AttachChildren=unrealArray({late})
    for _=1,3 do step() end
    assert(late.materials[1]==blueMID and #delays==1,'verified auxiliary keeps only its active checks')
    local writes=late.writes
    for _=1,4 do step() end
    assert(late.writes==writes,'stable active links must not repeat writes')
    -- A saved white alternative wakes and updates without duplicating timers.
    body.materials[1]=whiteMID;scheduled.SelectionChanged('EVE','Body',selection(white))
    step();assert(late.materials[1]==whiteMID and #delays==1)
    -- A face/accessory event must not stop a still-selected prepared body.
    scheduled.SelectionChanged('EVE','Face',{});step();assert(late.materials[1]==whiteMID)
    -- Original cancels work and restores immediately, even before a queued tick.
    scheduled.SelectionChanged('EVE','Body',{})
    assert(late.materials[1]==source)
    idleCalls=nativeCalls
    for _=1,10 do step() end
    assert(#delays==0 and #games==0 and nativeCalls==idleCalls,'no idle UObject work after restoration')
    -- Simple/unprepared outfits without advanced metadata get one event probe only.
    body.materials[1]=blueMID
    scheduled.SelectionChanged('EVE','Body',selection(blue));step()
    assert(late.materials[1]==blueMID)
    scheduled.CaptureMesh('EVE','Mesh',body,player)
    body.SkeletalMesh=object('SkeletalMesh','/Game/Test/Ordinary.Ordinary')
    step();assert(late.materials[1]==source and #delays==0)
    -- Body recreation wakes through CNS's normal lifecycle capture.
    body.alive=false
    local newBody=component('NewBody',mainMesh,{blueMID},player)
    local newTail=component('NewTail','/Game/Test/Aux.Aux',{source},player)
    newBody.AttachChildren=unrealArray({newTail})
    function player:GetSBSkeletalMeshComponent(i) if i==0 then return newBody end end
    scheduled.CaptureMesh('EVE','Mesh',newBody,player)
    step();assert(newTail.materials[1]==blueMID)
    scheduled.SelectionChanged('EVE','Body',{})
    for _=1,10 do step() end
    assert(newTail.materials[1]==source and #delays==0 and #games==0)
    assert(not LoopAsync and not FindAllOf and not RegisterHook and not StaticLoadObject)
    if mode == "direct" or mode == "both" then
        assert(directCalls > 8 and legacyCalls == 0 and gameCalls == 0, "expected direct timer only")
    else
        local expected = (mode == "legacy" or mode == "disabled") and 0 or mode == "switch" and 5 or 1
        assert(directCalls == expected and legacyCalls > 0 and gameCalls > 0, "expected legacy fallback")
    end

    -- Failed or incomplete legacy dispatch must never execute Tick off-thread.
    ExecuteInGameThreadWithDelay, ExecuteInGameThread = nil, nil
    local messages = {}
    local fallback = Accessory.new({prepared=prepared, log=function(msg) messages[#messages+1]=msg end})
    fallback.Start()
    fallback.CaptureMesh("EVE", "Mesh", newBody, player)
    assert(#messages == 1 and #delays == 0, "incomplete timer support must degrade safely")
    ExecuteWithDelay = function(_, fn) stale[#stale+1]=fn; return false end
    ExecuteInGameThread = function(fn) stale[#stale+1]=fn; error("no game thread") end
    fallback.Start()
    checkStale()
    ExecuteWithDelay = legacyDelay
    fallback.SelectionChanged("EVE", "Body", selection(blue))
    step()
    assert(#delays == 0 and newTail.materials[1] == source)
    ExecuteInGameThread = gameDispatch
    fallback.SelectionChanged("EVE", "Body", selection(blue))
    step()
    assert(newTail.materials[1] == blueMID and #delays == 1, "new selection should retry dispatch")
    fallback.SelectionChanged("EVE", "Body", {})
    step()
    assert(newTail.materials[1] == source and #delays == 0)
end

local modes = {"legacy", "direct", "both", "disabled", "throws", "nil", "false", "zero",
               "negative", "fraction", "string", "invalid", "inactive", "status error", "switch"}
for _, mode in ipairs(modes) do
    local ok, reason = pcall(run, mode)
    assert(ok, mode .. " / " .. tostring(reason))
end
print((jit and jit.version or _VERSION) .. " passed " .. #modes .. " accessory timer scenarios")
return true
