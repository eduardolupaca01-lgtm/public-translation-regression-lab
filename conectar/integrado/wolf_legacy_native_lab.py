"""WOLF 2.x native reader proof (neutral laboratory only).

This module is NOT used by the installer or game adapter. It exercises the
documented native file-reading operation on an official, free editor sample
in a temporary directory. No commercial game, game hashes or game text.
A successful memory readback proves native consumption of a changed file in
the same process, not that a text picture was rendered correctly.
"""
import collections
import os
import re
import struct
import subprocess
import sys
import tempfile
import time
import uuid
import zipfile
from pathlib import Path, PurePosixPath

from wolf_text import Reader, Resource, commands, require
from wolf_native_startup import META, cmd, S, U
from wolf_runtime import executable_profile, probe

def legacy_map_layout(raw):
    """Only the fully parsed, uncompressed WOLF 2.x map record variants."""
    doc=Resource(raw)
    require(raw[:16]==b'\0'*10+b'WOLFM\0' and not doc.compressed,'LEGACY_MAP_FORMAT')
    r=Reader(raw);r.take(16)
    fmt,version,mode=r.u(),r.u(),r.one()
    require(fmt in (0,85) and version==100 and mode in (101,102),'LEGACY_MAP_FORMAT')
    r.string();r.u();w,h=r.count(8192),r.count(8192)
    count_at=r.p;num=r.count(10000)
    require(w>1 and h>1 and r.b[r.p:]!=b'\xa0','LEGACY_MAP_EMPTY')
    if r.u()!=0xffffffff:r.take(w*h*12-4)
    ids=set();used=set()
    for _ in range(num):
        r.expect(b'o9\x30\0\0');idx=r.u();r.string();x,y=r.u(),r.u()
        require(idx not in ids and 0<=x<w and 0<=y<h,'LEGACY_EVENT_LAYOUT')
        ids.add(idx);used.add((x,y));pages=r.count(500);r.expect(bytes(4))
        for _ in range(pages):
            r.expect(b'y');r.u();r.string();r.take(47)
            for _ in range(r.count(65536)):
                r.one();r.take(r.one()*4);r.expect(b'\x01\0')
            commands(r,collections.Counter(),'utf8' if fmt else 'cp932')
            width=r.u();require(width in (3,4),'LEGACY_PAGE_WIDTH')
            r.take(width);r.expect(b'z')
        r.expect(b'p')
    require(r.b[r.p:]==b'f','LEGACY_MAP_TAIL')
    return doc,count_at,num,max(ids,default=-1)+1,used,w,h

def native_read_command(relative,variable=3000000):
    # The native operation is exactly string-read 1280. Restrict both the
    # reserved laboratory path and scratch variable. No arbitrary paths.
    require(variable in (3000000,1600005),'LEGACY_LAB_VARIABLE')
    require(re.fullmatch(r'Data/IaWolfLegacyLab/[a-f0-9]{32}\.txt',relative),'LEGACY_LAB_PATH')
    return cmd(122,[variable,1280],[relative.encode('ascii')])

def append_neutral_reader(raw,relative,trigger=3,common_id=None,visual=False):
    """Create one new, visible-only test event in a laboratory map.
    Never use this for a commercial or user-supplied game. Validate the
    original event bytes by exact reversal before returning.
    """
    require(trigger in (2,3),'LEGACY_LAB_TRIGGER')
    doc,at,n,event,used,w,h=legacy_map_layout(raw)
    require(n<10000 and event<=9999,'LEGACY_EVENT_COUNT')
    x,y=next(((x,y) for y in range(h) for x in range(w) if (x,y)!=(0,0) and (x,y) not in used),(-1,-1))
    require(x>=0,'LEGACY_LAB_POSITION')
    if common_id is None:
        field=br'\f[28]\E\s[0]' if visual else br'\s[0]'
        args=[32,9000,0,1,1,1,255,16,48,100,0] if visual else [32,9000,0,1,1,1,255,0,0,100,0]
        script=(native_read_command(relative),cmd(150,args,[field]),cmd(0))
    else:
        require(0<=common_id<10000,'LEGACY_LAB_COMMON_ID')
        script=(cmd(210,[500000+common_id,0]),cmd(0))
    meta=bytearray(META);meta[4]=trigger
    page=b'y'+U(0xffffffff)+S(b'')+bytes(meta)+U(0)+U(len(script))+b''.join(script)+U(3)+b'\0'*3+b'z'
    event_raw=b'o9\x30\0\0'+U(event)+S(b'IA WOLF Legacy Neutral Lab')+U(x)+U(y)+U(1)+U(0)+page+b'p'
    out=raw[:at]+U(n+1)+raw[at+4:-1]+event_raw+b'f'
    changed=Resource(out)
    require(changed.counts['map_events']==doc.counts['map_events']+1,'LEGACY_LAB_EVENT_READBACK')
    require(changed.counts['commands']==doc.counts['commands']+len(script),'LEGACY_LAB_COMMAND_READBACK')
    require(out[:at]+U(n)+out[at+4:-(len(event_raw)+1)]+b'f'==raw,'LEGACY_LAB_ORIGINAL_CHANGED')
    return out

def append_neutral_common_reader(raw,relative,visual=False,dialogue=False):
    """A dedicated neutral common event has its own string variable. This
    tests local scope separately from the global-string map reader. No
    existing event or metadata field is modified.
    """
    doc=Resource(raw)
    require(raw[:6]==b'\0W\0\0OL' and not doc.compressed and raw[10] in (143,144,145,201,202),'LEGACY_LAB_COMMON_FORMAT')
    n=struct.unpack_from('<I',raw,11)[0];require(n<10000,'LEGACY_LAB_COMMON_COUNT')
    require(not dialogue or visual,'LEGACY_LAB_DIALOGUE_MODE')
    field=br'\f[28]\E\cself[5]' if visual else br'\cself[5]'
    args=[32,9000,0,1,1,1,255,16,48,100,0] if visual else [32,9000,0,1,1,1,255,0,0,100,0]
    display=cmd(101,[],[br'\cself[5]']) if dialogue else cmd(150,args,[field])
    read=native_read_command(relative,1600005)
    # For the dialogue test, two explicit sequential reads/messages in the
    # same event distinguish a native reader problem from a trigger-repeat
    # or parallel event scheduling problem.
    script=(read,display,read,display,cmd(0)) if dialogue else (read,display,cmd(0))
    event=b'\x8e'+U(n)+bytes(11)+S(b'IA WOLF Neutral Local Reader')+U(len(script))+b''.join(script)+b'\x01'+U(0)+S(b'')+b'\x8f'+U(0)*5+b'\x90'+U(0)+S(b'')*100+b'\x91'+S(b'')+b'\x91'
    out=raw[:11]+U(n+1)+raw[15:-1]+event+raw[-1:]
    verified=Resource(out)
    require(verified.counts['events']==doc.counts['events']+1 and verified.counts['commands']==doc.counts['commands']+len(script),'LEGACY_LAB_COMMON_READBACK')
    require(out[:11]+U(n)+out[15:-(len(event)+1)]+out[-1:]==raw,'LEGACY_LAB_COMMON_ORIGINAL')
    return out,n

def safe_unzip(archive,root):
    with zipfile.ZipFile(archive,metadata_encoding='cp932') as z:
        entries=z.infolist()
        require(len(entries)<=20000 and sum(x.file_size for x in entries)<=256<<20,'LEGACY_LAB_ARCHIVE_LIMIT')
        for entry in entries:
            name=entry.filename.replace('\\','/');p=PurePosixPath(name)
            require(not p.is_absolute() and '..' not in p.parts and ':' not in name,'LEGACY_LAB_ARCHIVE_PATH')
            require((entry.external_attr>>16)&0o170000 not in (0o120000,0o060000,0o020000),'LEGACY_LAB_ARCHIVE_LINK')
        z.extractall(root)

def write_marker(path,value):
    from wolf_launch import atomic_resource_replace
    attempts=[]
    atomic_resource_replace(path,value.encode('ascii'),seconds=4,onretry=attempts.append)
    if attempts:print('WOLF_LEGACY_LAB_SHARING_RETRIES',len(attempts),flush=True)

def marker_seen(process,game,profile,first,second,want,timeout):
    cursor={};deadline=time.monotonic()+timeout
    while process.poll() is None and time.monotonic()<deadline:
        report=probe(process.pid,game,[(first,second)],byte_limit=96<<20,seconds=1.5,cursor=cursor,profile=profile)
        if report.get(want):return True
        time.sleep(.2)
    return False

def run(archive,visual=False):
    require(os.name=='nt','LEGACY_LAB_WINDOWS_REQUIRED')
    with tempfile.TemporaryDirectory(prefix='ia-wolf-legacy-neutral-') as tmp:
        root=Path(tmp).resolve();safe_unzip(archive,root)
        games=[x for x in root.rglob('Game.exe') if (x.parent/'Data/MapData').is_dir() and (x.parent/'Data/BasicData').is_dir()]
        require(len(games)==1,'LEGACY_LAB_GAME_ROOT')
        game=games[0];profile=executable_profile(game)
        require(profile['architecture']=='x86' and profile['family']=='wolf_2x','LEGACY_LAB_ENGINE_VERSION')
        print('WOLF_LEGACY_OFFICIAL_PROFILE',profile['file_version'],profile['architecture'],flush=True)
        nonce=uuid.uuid4().hex;rel='Data/IaWolfLegacyLab/'+nonce+'.txt';target=game.parent/rel;target.parent.mkdir()
        first='IA Legacy Native Source '+uuid.uuid4().hex
        second='IA Legacy Native Target '+uuid.uuid4().hex
        maps=list(sorted((game.parent/'Data/MapData').glob('*.mps')))
        require(0<len(maps)<=100,'LEGACY_LAB_MAP_COUNT')
        previous={p:p.read_bytes() for p in maps if p.stat().st_size<=16<<20}
        # Each trigger is a fresh neutral trial. No changes to the editor
        # executable, original archive or files outside this temporary root.
        passed=False
        for trigger in (2,):
            patched=0
            for path,raw in previous.items():
                try:out=append_neutral_reader(raw,rel,trigger)
                except (OSError,ValueError,IndexError,struct.error):path.write_bytes(raw);continue
                path.write_bytes(out);patched+=1
            print('WOLF_LEGACY_LAB_MAPS',patched,'trigger',trigger,flush=True)
            require(patched>0,'LEGACY_LAB_NO_MAP')
            write_marker(target,first)
            process=subprocess.Popen([str(game)],cwd=game.parent)
            try:
                if marker_seen(process,game,profile,first,second,'source',18):
                    write_marker(target,second)
                    if marker_seen(process,game,profile,first,second,'target',18):
                        print('WOLF_LEGACY_NATIVE_SAME_PROCESS_READBACK_OK',flush=True)
                        passed=True;break
                print('WOLF_LEGACY_LAB_TRIGGER_UNCONFIRMED',trigger,flush=True)
            finally:
                if process.poll() is None:
                    process.terminate()
                    try:process.wait(5)
                    except subprocess.TimeoutExpired:process.kill();process.wait(5)
        require(passed,'LEGACY_LAB_MAP_READER_UNCONFIRMED')
        # Completely new local-context experiment; distinct markers and
        # process. The map only calls the appended event by its numeric ID.
        common=game.parent/'Data/BasicData/CommonEvent.dat'
        common_raw=common.read_bytes()
        changed,id_=append_neutral_common_reader(common_raw,rel)
        common.write_bytes(changed)
        patched=0
        for path,raw in previous.items():
            try:out=append_neutral_reader(raw,rel,2,common_id=id_)
            except (OSError,ValueError,IndexError,struct.error):path.write_bytes(raw);continue
            path.write_bytes(out);patched+=1
        require(patched>0,'LEGACY_LAB_NO_COMMON_MAP')
        first='IA Legacy Local Source '+uuid.uuid4().hex
        second='IA Legacy Local Target '+uuid.uuid4().hex
        write_marker(target,first)
        process=subprocess.Popen([str(game)],cwd=game.parent)
        try:
            require(marker_seen(process,game,profile,first,second,'source',18),'LEGACY_LAB_LOCAL_SOURCE_UNCONFIRMED')
            write_marker(target,second)
            require(marker_seen(process,game,profile,first,second,'target',18),'LEGACY_LAB_LOCAL_TARGET_UNCONFIRMED')
            print('WOLF_LEGACY_NATIVE_LOCAL_COMMON_SAME_PROCESS_READBACK_OK',flush=True)
            if not visual:print('WOLF_LEGACY_PRESENTATION_NOT_VERIFIED',flush=True)
        finally:
            if process.poll() is None:
                process.terminate()
                try:process.wait(5)
                except subprocess.TimeoutExpired:process.kill();process.wait(5)

        if visual:
            from wolf_legacy_visual_lab import NativeWindowLab
            visual_lab=NativeWindowLab()
            # First marker and its target are intentionally different readable
            # neutral phrases. OCR must observe each inside the same native
            # window. The test never feeds the target to Game.exe except by
            # replacing the text file after the initial visual confirmation.
            for mode in ('map_picture','local_picture','local_dialogue'):
                common.write_bytes(common_raw)
                cid=None
                if mode.startswith('local'):
                    changed,cid=append_neutral_common_reader(common_raw,rel,visual=True,dialogue=mode=='local_dialogue')
                    common.write_bytes(changed)
                patched=0
                for path,raw in previous.items():
                    try:out=append_neutral_reader(raw,rel,2,common_id=cid,visual=True)
                    except (OSError,ValueError,IndexError,struct.error):path.write_bytes(raw);continue
                    path.write_bytes(out);patched+=1
                require(patched>0,'LEGACY_VISUAL_MAP_MISSING')
                source='GREEN GARDEN OPEN';target_text='JARDIN AZUL LISTO'
                write_marker(target,source)
                process=subprocess.Popen([str(game)],cwd=game.parent)
                try:
                    require(visual_lab.visible(process,source),'LEGACY_VISUAL_SOURCE_'+mode.upper())
                    write_marker(target,target_text)
                    if mode=='local_dialogue':
                        # Advance the neutral message, not the whole game;
                        # verify the new native message at its next appearance.
                        for attempt,key in enumerate((0x5a,0x0d,0x20,0x5a,0x0d,0x20),1):
                            advanced=visual_lab.advance(process,key)
                            print('WOLF_LEGACY_LAB_ADVANCE',attempt,hex(key),advanced,flush=True)
                            if visual_lab.visible(process,target_text,source,timeout=4):break
                        else:
                            consumed=marker_seen(process,game,profile,source,target_text,'target',3)
                            print('WOLF_LEGACY_DIALOGUE_TARGET_RESIDENCY',consumed,flush=True)
                            raise ValueError('LEGACY_VISUAL_DIALOGUE_TARGET')
                    else:
                        require(visual_lab.visible(process,target_text,source),'LEGACY_VISUAL_TARGET_'+mode.upper())
                    print('WOLF_LEGACY_NATIVE_PRESENTATION_OK',mode,'same_pid',process.pid,flush=True)
                finally:
                    if process.poll() is None:
                        process.terminate()
                        try:process.wait(5)
                        except subprocess.TimeoutExpired:process.kill();process.wait(5)

if __name__=='__main__':
    if len(sys.argv) not in (2,3) or len(sys.argv)==3 and sys.argv[2]!='--visual':raise SystemExit('Usage: wolf_legacy_native_lab.py official-sample.zip [--visual]')
    run(Path(sys.argv[1]).resolve(),visual=len(sys.argv)==3)
