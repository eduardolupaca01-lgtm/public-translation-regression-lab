"""Bounded WOLF metadata inventory; optional signature-only read of unselected files."""
import os, stat, time, hashlib, json
from collections import Counter
from pathlib import Path

EXTENSIONS=frozenset(('.txt','.json','.csv','.tsv','.xml','.dat','.project','.mps','.wolf','.data'))
# Filename-only ancillary categories. These are not translation candidates.
MEDIA_EXTENSIONS=frozenset(('.png','.bmp','.jpg','.jpeg','.webp','.gif','.tga','.dds','.wav','.ogg','.mp3','.mid','.mp4','.avi','.webm','.wmv'))
OTHER_DATA_EXTENSIONS=frozenset(('.ini','.cfg','.toml','.yaml','.yml','.lua','.js','.rb','.script','.bin','.pak','.arc','.zip'))
EXCLUDE=frozenset(('save','saves','ia traductora','.git','.local'))
def ordinary(path):
    try:
        info=path.lstat()
        return not (stat.S_ISLNK(info.st_mode) or getattr(info,'st_file_attributes',0)&getattr(stat,'FILE_ATTRIBUTE_REPARSE_POINT',0x400))
    except OSError:return False

def header_hint(header,ext,has_schema=False):
    # A signature is a lead, never a validated reader or permission to rewrite.
    if header.startswith(b'\0'*10+b'WOLFM\0'):
        return 'wolf_map_family'
    if len(header)>=11 and header[:6]==b'\0W\0\0OL':
        if header[7:10]==b'FC\0':
            return 'wolf_common_family'
        if header[7:10]==b'FM\0':
            if header[10] not in (193,194,195,196):
                return 'wolf_fm_unknown_variant'
            return 'wolf_db_family_with_schema' if has_schema else 'wolf_db_family_missing_schema'
        return 'wolf_unknown_variant'
    if header.startswith(b'DX\x08\0'):return 'dx8_family'
    if header.startswith(b'PK\x03\x04'):return 'zip_family'
    if header.startswith(b'\xef\xbb\xbf'):return 'utf8_bom'
    if header.startswith((b'\xff\xfe',b'\xfe\xff')):return 'utf16_bom'
    if not header:return 'empty'
    if ext=='.json':
        prefix=header.lstrip()
        if prefix.startswith(b'{'):return 'json_object_prefix'
        if prefix.startswith(b'['):return 'json_array_prefix'
    if ext in ('.txt','.csv','.tsv','.json','.xml','.ini','.cfg'):
        return 'text_family_unknown_encoding'
    return 'unrecognized_header'

def bounded_header(path):
    # Refuse symlinks, junctions, special files, races, and read only the
    # signature. No filenames, bytes or game text are returned in the report.
    if not ordinary(path):raise OSError('link')
    before=path.stat()
    if not stat.S_ISREG(before.st_mode):raise OSError('not regular')
    with path.open('rb') as f:
        opened=os.fstat(f.fileno())
        if not stat.S_ISREG(opened.st_mode) or (before.st_dev,before.st_ino)!=(opened.st_dev,opened.st_ino):
            raise OSError('changed')
        return f.read(64)

def map_location(relative):
    parts=Path(relative).parts
    if len(parts)>=3 and tuple(t.casefold() for t in parts[:2])==('data','mapdata'):
        return 'direct_map_folder' if len(parts)==3 else 'nested_map_folder'
    return 'outside_map_folder'

def audit_unselected_map(path, byte_limit):
    # Analyze only an ordinary, open native map with a small bounded size.
    # Never pass its strings to a translator, writer, or runtime probe.
    if byte_limit<=0 or not ordinary(path):raise ValueError('LIMITE')
    before=path.stat()
    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=byte_limit:raise ValueError('LIMITE')
    with path.open('rb') as f:
        info=os.fstat(f.fileno())
        if (before.st_dev,before.st_ino,before.st_size)!=(info.st_dev,info.st_ino,info.st_size):
            raise OSError('changed')
        data=f.read(byte_limit+1)
    if len(data)!=before.st_size:raise OSError('changed')
    if header_hint(data[:64],'.mps')!='wolf_map_family':raise ValueError('MAPA_VERSION')
    if len(data)>=29 and data[24] in (103,105) and int.from_bytes(data[25:29],'little')>byte_limit:
        raise ValueError('LIMITE')
    from wolf_text import Resource
    doc=Resource(data)
    return {'bytes':len(data),'presentation_slots':len(doc.slots),
            'parsed_string_fields':doc.field_inventory['parsed_string_fields'],
            'metadata_fields':doc.metadata_fields.get('empty',0)+doc.metadata_fields.get('nonempty',0),
            'audit_only':True,'presentation_verified':False}

def audit_unselected_json(path, byte_limit, node_limit=8192):
    """Read-only JSON shape audit. Never return keys, values or text.
    JSON presence alone does not establish a WOLF display contract."""
    if byte_limit<=0 or not ordinary(path):raise ValueError('LIMITE')
    before=path.stat()
    if not stat.S_ISREG(before.st_mode) or not 0<before.st_size<=byte_limit:raise ValueError('LIMITE')
    with path.open('rb') as f:
        info=os.fstat(f.fileno())
        if (before.st_dev,before.st_ino,before.st_size)!=(info.st_dev,info.st_ino,info.st_size):
            raise OSError('changed')
        data=f.read(byte_limit+1)
    if len(data)!=before.st_size:raise OSError('changed')
    try:
        def unique(pairs):
            out={}
            for k,v in pairs:
                if k in out:raise ValueError('duplicate')
                out[k]=v
            return out
        def invalid(value):raise ValueError('nonstandard')
        obj=json.loads(data,object_pairs_hook=unique,parse_constant=invalid)
    except (ValueError,UnicodeError,RecursionError):raise ValueError('JSON_FORMAT') from None
    shape='object' if isinstance(obj,dict) else 'array' if isinstance(obj,list) else 'scalar'
    stack=[(obj,0)];counts=Counter();max_depth=0
    while stack:
        value,depth=stack.pop();counts['nodes']+=1;max_depth=max(max_depth,depth)
        if counts['nodes']>node_limit or depth>32:raise ValueError('LIMITE')
        if isinstance(value,dict):
            counts['objects']+=1;counts['keys']+=len(value)
            if len(value)+len(stack)+counts['nodes']>node_limit:raise ValueError('LIMITE')
            stack.extend((v,depth+1) for v in value.values())
        elif isinstance(value,list):
            counts['arrays']+=1
            if len(value)+len(stack)+counts['nodes']>node_limit:raise ValueError('LIMITE')
            stack.extend((v,depth+1) for v in value)
        elif isinstance(value,str):counts['string_values']+=1
        else:counts['scalar_values']+=1
    return {'shape':shape,'bytes':len(data),**dict(counts),'max_depth':max_depth,
            'audit_only':True,'presentation_verified':False}

def metadata_inventory(root, selected, max_entries=50000, max_seconds=2.0, probe_unselected=False, max_headers=512, audit_maps=False, max_map_bytes=8<<20, audit_json=False, max_json_bytes=12<<20):
    """Counts only existing filename types and selection by the structural reader.
    Files not selected may be config, documentation, data, archives, or text;
    never infer that they are dialogue. Opt-in 64-byte signature probes use
    the same overall deadline and a separate cap; no raw contents returned.
    """
    root=Path(root)
    selected={str(p).replace('\\','/').casefold() for p in selected}
    report={'selected_files':0,'not_selected_files':0,'not_selected_extensions':{},'limited':False,'entries_examined':0,'enumeration_errors':0,
            'ancillary_extensions':{},'media_extensions':{},'unselected_header_hints':{},'unselected_header_records':[],
            'header_probe_enabled':bool(probe_unselected),'header_probe_limited':False,'header_probe_errors':0,
            'map_audit_enabled':bool(audit_maps),'map_audit_limited':False,'map_audit_failures':0,
            'map_audit_totals':{},'json_audit_enabled':bool(audit_json),'json_audit_limited':False,'json_audit_failures':0,'json_audit_totals':{},'json_audit_bounds':{}}
    if not ordinary(root) or not root.is_dir():report['limited']=True;return report
    counts=Counter();media=Counter();ancillary=Counter();hints=Counter();map_totals=Counter();json_totals=Counter();json_bounds=Counter();unselected=[];start=time.monotonic();limit=max(0,int(max_entries))
    def onerror(error):
        report['enumeration_errors']+=1
    for base, dirs, files in os.walk(root,followlinks=False,onerror=onerror):
        if report['entries_examined']>=limit or time.monotonic()-start>max_seconds:report['limited']=True;break
        parent=Path(base);remaining=limit-report['entries_examined'];report['entries_examined']+=min(len(dirs),remaining)
        if len(dirs)>remaining:report['limited']=True;break
        dirs[:]=[n for n in dirs if n.casefold() not in EXCLUDE and not n.casefold().startswith(('.instalar-','.git')) and ordinary(parent/n)]
        for name in files:
            if report['entries_examined']>=limit or time.monotonic()-start>max_seconds:report['limited']=True;break
            report['entries_examined']+=1
            p=parent/name;ext=p.suffix.casefold()
            # Count directory entries by media/ancillary extension without
            # opening them; these counts aren't OCR or verified presentation.
            if ext in MEDIA_EXTENSIONS:media[ext]+=1
            if ext in OTHER_DATA_EXTENSIONS:ancillary[ext]+=1
            if ext not in EXTENSIONS or not ordinary(p) or not p.is_file():continue
            rel=p.relative_to(root).as_posix()
            if rel.casefold() in selected:report['selected_files']+=1
            else:
                counts[ext]+=1;report['not_selected_files']+=1
                if probe_unselected:
                    if len(unselected)<max(0,min(512,int(max_headers))):unselected.append((p,rel,ext))
                    else:report['header_probe_limited']=True
        if report['limited']:break
    report['not_selected_extensions']=dict(counts)
    report['media_extensions']=dict(media);report['ancillary_extensions']=dict(ancillary)
    for p,rel,ext in unselected:
        if time.monotonic()-start>max_seconds:
            report['header_probe_limited']=True
            if audit_maps:report['map_audit_limited']=True
            if audit_json:report['json_audit_limited']=True
            break
        try:
            has_schema=ext=='.dat' and ordinary(p.with_suffix('.project')) and p.with_suffix('.project').is_file()
            hint=header_hint(bounded_header(p),ext,has_schema)
        except OSError:
            hint='unreadable';report['header_probe_errors']+=1
        hints[hint]+=1
        record={'path_id':hashlib.sha256(rel.encode('utf-8',errors='surrogatepass')).hexdigest()[:16],
                'extension':ext,'hint':hint}
        if ext=='.mps':
            location=map_location(rel);record['location']=location
            if location!='outside_map_folder':
                from wolf_text import registered_map_id
                ident=registered_map_id('/'.join(Path(rel).parts[2:]))
                if ident:record['map_id']=ident
            if audit_maps and hint=='wolf_map_family' and location!='outside_map_folder':
                if map_totals['maps']>=32 or time.monotonic()-start>max_seconds:
                    report['map_audit_limited']=True;record['map_audit_state']='bounded'
                else:
                    try:
                        result=audit_unselected_map(p,min(2<<20,max(0,int(max_map_bytes))-map_totals['bytes']))
                    except (OSError,ValueError,IndexError) as exc:
                        if isinstance(exc,ValueError) and str(exc)=='LIMITE':
                            report['map_audit_limited']=True;record['map_audit_state']='bounded'
                        else:
                            report['map_audit_failures']+=1;record['map_audit_state']='unparsed'
                    else:
                        record['map_audit_state']='parsed_audit_only';record['map_audit']=result
                        map_totals['maps']+=1
                        for k in ('bytes','presentation_slots','parsed_string_fields','metadata_fields'):map_totals[k]+=result[k]
        if ext=='.json' and audit_json:
            remaining=max(0,int(max_json_bytes)-json_totals['probed_bytes'])
            per_file=128<<10
            reason=None
            if time.monotonic()-start>max_seconds:reason='deadline'
            elif remaining<=0:reason='total_bytes'
            else:
                try:
                    length=p.stat().st_size
                    if length>per_file:reason='per_file_bytes'
                    elif length>remaining:reason='total_bytes'
                    elif length<=0:raise ValueError('JSON_FORMAT')
                    else:
                        json_totals['probed_bytes']+=length
                        result=audit_unselected_json(p,length)
                        record['json_audit_state']='parsed_audit_only';record['json_audit']=result
                        json_totals['files']+=1
                        json_totals['shape_'+result['shape']]+=1
                        for k in ('bytes','nodes','objects','arrays','keys','string_values','scalar_values'):
                            json_totals[k]+=result.get(k,0)
                except (OSError,ValueError) as exc:
                    if isinstance(exc,ValueError) and str(exc)=='LIMITE':reason='structural_bound'
                    else:
                        report['json_audit_failures']+=1;record['json_audit_state']='unparsed'
            if reason:
                report['json_audit_limited']=True;record['json_audit_state']='bounded'
                record['json_audit_bound']=reason;json_bounds[reason]+=1
        report['unselected_header_records'].append(record)
    report['map_audit_totals']=dict(map_totals)
    report['json_audit_totals']=dict(json_totals)
    if audit_json:
        # Distinguish unexamined files from a parsed but unverified JSON
        # structure. No string content or paths enter this summary.
        unseen=max(0,counts['.json']-json_totals['files']-report['json_audit_failures']-sum(json_bounds.values()))
        if unseen:
            report['json_audit_limited']=True;json_bounds['not_probed']=unseen
        report['json_audit_bounds']=dict(json_bounds)
    report['unselected_header_hints']=dict(hints)
    if report['enumeration_errors']:report['limited']=True
    return report



def summarize_resource_kinds(resources):
    # Resource occurrences and lookups, not unique translations or evidence
    # of presentation. Aggregate only already-computed coverage metadata.
    groups={}
    for row in resources:
        kind=str(row.get('kind','resource'))
        bucket=groups.setdefault(kind,Counter())
        bucket['resources']+=1
        for key in ('slots','applied','choices'):
            bucket[key]+=int(row.get(key,0))
        bucket['audit_only']+=int(bool(row.get('audit_only',False)))
        bucket['disk_verified']+=int(bool(row.get('disk_verified',False)))
        reasons=row.get('lookup_reasons',{})
        for key in ('pending','rejected','filtered','ambiguous','protected','assembly','mixed_language'):
            bucket['lookup_'+key]+=int(reasons.get(key,0))
    return {k:dict(v) for k,v in groups.items()}

def summarize_catalog_families(resources):
    """Counts of observed replacements, not translation or runtime coverage.
    Names are a fixed family enumeration; arbitrary paths/text never enter.
    """
    groups={}
    for row in resources:
        if row.get('kind')!='catalog':continue
        family=row.get('catalog_family','other')
        if family not in ('evtext','evtext2'):family='other'
        bucket=groups.setdefault(family,Counter())
        slots=int(row.get('slots',0));applied=int(row.get('applied',0))
        bucket['files']+=1;bucket['slots']+=slots;bucket['applied']+=applied
        verified=bool(row.get('disk_verified'))
        bucket['disk_verified']+=int(verified)
        bucket['unverified_files']+=int(not verified)
        if verified:
            bucket['zero_applied_files']+=int(applied==0)
            bucket['partial_applied_files']+=int(0<applied<slots)
            bucket['all_slots_changed_files']+=int(slots>0 and applied==slots)
        for key in ('pending','rejected','filtered','ambiguous','protected','assembly','mixed_language'):
            bucket['lookup_'+key]+=int(row.get('lookup_reasons',{}).get(key,0))
        for key in ('incomplete_page','incomplete_dialogue','encoding','control','fit'):
            bucket['unmodified_'+key]+=int(row.get('unmodified',{}).get(key,0))
    return {k:dict(v) for k,v in groups.items()}

WORKER_STATUS_BUDGET=60*1024
# The Windows panel accepts worker.json up to 65536 bytes. Keep the full
# per-resource detail in wolf-coverage-v1.json; the status file is a compact
# summary and must be safe to read after a large metadata audit.
def compact_worker_report(data,budget=WORKER_STATUS_BUDGET):
    def size(value):
        return len(json.dumps(value,ensure_ascii=False,separators=(',',':')).encode('utf-8'))
    report=dict(data)
    meta=report.get('metadata_inventory')
    if isinstance(meta,dict):
        meta=dict(meta);records=meta.pop('unselected_header_records',None)
        if isinstance(records,list):
            meta['unselected_header_record_count']=len(records)
            meta['unselected_header_records_omitted']=max(0,len(records)-8)
            meta['unselected_header_records']=records[:8]
            meta['detail_report']='wolf-coverage-v1.json'
        report['metadata_inventory']=meta
    if size(report)<=budget:return report
    # Optional details must never prevent access to session identity,
    # progress, coverage counters or known error fields.
    report['worker_status_trimmed']=True
    if isinstance(meta,dict) and isinstance(meta.get('unselected_header_records'),list):
        meta['unselected_header_records_omitted']=meta.get('unselected_header_record_count',len(meta['unselected_header_records']))
        meta['unselected_header_records']=[]
    if size(report)<=budget:return report
    essential=('schema','revision','motor','profile','game_sha','started_unix','build_revision',
               'state','reason','last_error','messages','choices','indexed','pending','files',
               'candidate_keys','resolved_keys','unresolved_keys','rejected_keys','static_pending',
               'prelaunch_applied','prelaunch_pending','background_applied','postexit_applied','next_open_applied',
               'preparation_complete','presentation_verified','coverage_report','coverage_status',
               'coverage_signals','field_inventory','map_registry','metadata_inventory','coverage_by_kind','coverage_by_catalog_family',
               'diagnostic_bundle_file','diagnostic_bundle_state','diagnostic_bundle_bytes',
               'postexit_state','game_window_ready_ms')
    result={'worker_status_trimmed':True}
    for key in essential:
        if key not in report:continue
        value=report[key]
        candidate={**result,key:value}
        if size(candidate)<=budget:result[key]=value
    for key,value in report.items():
        if key in result or key in essential:continue
        if isinstance(value,(str,int,float,bool)) or value is None:
            candidate={**result,key:value}
            if size(candidate)<=budget:result[key]=value
    return result

def summarize_map_registry(counts,registered,parsed,metadata):
    """Compare only hashed MapData-relative identities. Registration and
    successful static parsing are not evidence that a map ran on screen.
    """
    if not counts.get('schema_verified'):return {'state':'schema_unverified','runtime_verified':False}
    registered=set(registered);parsed=set(parsed)
    audited={row.get('map_id') for row in metadata.get('unselected_header_records',())
             if row.get('map_audit_state')=='parsed_audit_only' and row.get('map_id')}
    return {'state':'typed_sysdb_type0','runtime_verified':False,
            'rows':counts.get('rows',0),'empty_rows':counts.get('empty',0),
            'unrecognized_rows':counts.get('unrecognized_rows',0),
            'registered_unique':len(registered),'registered_parsed':len(registered&parsed),
            'registered_not_parsed':len(registered-parsed),
            'parsed_unregistered':len(parsed-registered),
            'audit_only_registered':len((registered&audited)-parsed),
            'audit_only_unregistered':len(audited-registered-parsed)}
