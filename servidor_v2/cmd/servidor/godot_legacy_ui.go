package main

import "path/filepath"

// UI availability is not a launch authorization. The R8 installer and
// launcher re-detect the original, check the actual package and verify all
// original and worker hashes on every operation. This cheap check only
// prevents offering mutually exclusive actions or foreign activations.
func godotLegacyUIActions(d godotDetection) (install, play bool) {
 if !godotLegacyCandidate(d)||d.Root==""||d.Launcher==""||d.PackPath==""||!godotDir(d.Root){return false,false}
 if !godotAbsent(filepath.Join(d.Root,".ia-godot-install.lock")){return false,false}
 side:=filepath.Join(d.Root,godotSide)
 cfg:=filepath.Join(d.Root,"override.cfg")
 hook:=filepath.Join(d.Root,godotHook)
 absent:=godotAbsent(cfg)&&godotAbsent(hook)
 if godotAbsent(side){return absent,false}
 m,e:=godotOwnerAt(side)
 if e!=nil||!godotLegacyBridgeSHA(m.Bridge)||!godotTargetNamesMatch(m.Target,d)||godotIdle(side)!=nil{return false,false}
 if absent{return true,false}
 // The historical activation must be restored before upgrading; never launch it.
 if m.Bridge!=hash(godotBridgeLegacy12){return false,false}
 a,e:=godotRead(cfg,4096);if e!=nil||hash(a)!=m.Override{return false,false}
 b,e:=godotRead(filepath.Join(hook,"bridge.gd"),256<<10);if e!=nil||hash(b)!=m.Bridge{return false,false}
 return false,true
}
