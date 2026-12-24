"""Private WOLF-only diagnostics. Paths and field locators, never payloads."""
import bisect,json,os,re,tempfile,time
from collections import Counter
from pathlib import Path
from wolf_inventory import ordinary,header_hint,bounded_header,MEDIA_EXTENSIONS,EXTENSIONS,OTHER_DATA_EXTENSIONS

MAX_FILES=50000
MAX_FIELDS=160000
MAX_SECONDS=3.0
def code(value):
    value=str(value)
    return value if re.fullmatch(r'[A-Za-z0-9_:.\-]{1,100}',value) else 'other'
def local_directory(ad):
    side=Path(ad.side)
    if side.name!='WOLF' or side.parent.name!='.local' or not re.fullmatch(r'[a-f0-9]{64}',ad.sha):return None
    root=side.parent.parent
    if not ordinary(root) or not ordinary(side.parent) or not ordinary(side):return None
    for part in ('Fallos','WOLF',ad.sha[:12]):
        root=root/part
        if not root.exists() and not root.is_symlink():root.mkdir()
        if not ordinary(root) or not root.is_dir():raise ValueError('DIAGNOSTICO_RUTA')
    if not root.resolve().is_relative_to(side.parent.parent.resolve()):raise ValueError('DIAGNOSTICO_RUTA')
    return root
def rel(target,copy):
    return target.relative_to(copy).as_posix()
def atomic(path,writer):
    if path.exists() or path.is_symlink():
        if not ordinary(path) or not path.is_file():raise ValueError('DIAGNOSTICO_RUTA')
    with tempfile.NamedTemporaryFile(mode='w',encoding='utf8',newline='\n',dir=path.parent,delete=False) as f:
        tmp=Path(f.name)
        try:writer(f)
        except BaseException:
            f.close();tmp.unlink(missing_ok=True);raise
    try:tmp.replace(path)
    finally:tmp.unlink(missing_ok=True)
def inventory(ad,selected):
    roots=[('original',ad.home),('extracted',getattr(ad,'wolf_source',ad.home))]
    roots.extend(('locale:'+str(k),p) for k,p in getattr(ad,'wolf_locale_sources',{}).items())
    if getattr(ad,'wolf_catalog_source',None):roots.append(('catalog_import',ad.wolf_catalog_source))
    roots.append(('private_game',ad.copy))
    seen=set();resources=[];deadline=time.monotonic()+MAX_SECONDS;limited=False;errors=0;probed=0
    for label,base in roots:
        base=Path(base)
        if base in seen:continue
        seen.add(base);root=base/'Data'
        if not ordinary(root) or not root.is_dir():continue
        for directory,folders,files in os.walk(root,followlinks=False):
            if time.monotonic()>deadline or len(resources)>=MAX_FILES:limited=True;break
            at=Path(directory)
            folders[:]=[n for n in folders if n.casefold() not in ('save','saves','.local','ia traductora') and ordinary(at/n)]
            for name in files:
                if len(resources)>=MAX_FILES or time.monotonic()>deadline:limited=True;break
                p=at/name
                if not ordinary(p) or not p.is_file():continue
                try:
                    relative=rel(p,base);ext=p.suffix.casefold();stat=p.stat()
                    target=ad.copy/relative
                    record={'origin':label,'path':relative,'extension':ext,'bytes':stat.st_size}
                    # Match the exact source, or its corresponding private
                    # target, not all same-named files from independent locales.
                    if (base,p) in selected or (base==ad.copy and target in ad.docs):status='selected'
                    elif ext=='.project' and ((base,p.with_suffix('.dat')) in selected or base==ad.copy and p.with_suffix('.dat') in ad.docs):status='schema_companion'
                    elif ext in MEDIA_EXTENSIONS:status='media_not_text_inspected'
                    elif ext=='.wolf':
                        folder=p.stem
                        imp=ad.worker.get('catalog_imports',{}).get(folder,{})
                        status='archive_materialized' if (imp.get('state')=='loose_verified' or label=='original' and folder in ('BasicData','MapData') and ad.worker.get('archive_phase')=='private_resources') else 'archive_internal_format_not_verified'
                    elif ext in EXTENSIONS or ext in OTHER_DATA_EXTENSIONS:status='unselected_format_or_reader'
                    else:status='other_file_not_classified'
                    record['status']=status
                    if status in ('unselected_format_or_reader','archive_internal_format_not_verified') and probed<2048:
                        try:record['signature']=header_hint(bounded_header(p),ext,p.with_suffix('.project').is_file());probed+=1
                        except (OSError,ValueError,TypeError):record['signature']='unavailable'
                    resources.append(record)
                except (OSError,ValueError):errors+=1
            if limited:break
        if limited:break
    return resources,{'inventory_limited':limited,'inventory_errors':errors,'headers_probed':probed}
def write_session_fallos(ad):
    folder=local_directory(ad)
    if folder is None:return False
    session=getattr(ad.s,'session',{});opus=getattr(ad.s,'opus',{});w=ad.worker
    active=getattr(ad,'wolf_active_target',None)
    active_path=rel(active,ad.copy) if active is not None and active in ad.docs and active.is_relative_to(ad.copy) else None
    info={'schema':'ia-wolf-local-session-v1','generated_unix':int(time.time()),
          'revision':code(w.get('build_revision','unknown')),
          'session':{k:session.get(k) for k in ('state','duration_ms','window_ready','private_copy','exit_code','mode','pid')},
          'opus':{k:opus.get(k) for k in ('state','ready','translated','cached','rejected','dictionary','errors','bulk_batches','bulk_items')},
          'worker':{k:w.get(k) for k in ('state','reason','background_start','startup_policy','indirect_display_contract','indirect_display_dialogues','npc_script_fields','npc_script_pages','npc_script_pages_applied','mixed_prepared_v35','mixed_merges','offline_phase','offline_initial','offline_remaining','offline_applied','offline_rejected','prelaunch_applied','background_applied','postexit_applied','process_started_ms','game_window_ready_ms','candidate_keys','unresolved_keys','page_primary_pending','page_alternate_pending','static_pending','deferred_static_files','verified_unchanged_catalogs','prior_coverage_preserved','active_resource_kind','active_resource_pending','active_resource_applied','active_observation','evtext_observer_state','evtext_observations','native_route_requested','native_executable_profile','native_presentation_state','native_legacy_lab_profile','native_legacy_lab_modes','native_legacy_live_bridge_enabled','evtext_sample_counts','evtext_pid_changes','legacy_live_map_queue','legacy_live_map_targets','evtext_observer_error','native_memory_probe','native_memory_observations','disk_readback_failures','resource_write_errors','resource_lock_retries','catalog_imports')},
          'disk_applied':ad.live.get('resource_replacements',0),'native_replacements':ad.live.get('native_replacements',0),
          'active_resource':active_path,'presentation_verified':False}
    atomic(folder/'Sesion.json',lambda f:json.dump(info,f,ensure_ascii=True,separators=(',',':')))
    return True

def write_fallos(ad):
    folder=local_directory(ad)
    if folder is None:return False
    w=ad.worker;selected=set(getattr(ad,'wolf_diag_sources',{}).values())
    resources,limits=inventory(ad,selected)
    bank=getattr(ad,'bank',None);known=getattr(bank,'known',{});rejected=getattr(bank,'rejected',set());reject_reasons=getattr(bank,'rejected_reasons',{})
    verified=getattr(ad,'wolf_disk_verified',set());deferred=getattr(ad,'wolf_deferred',set())
    applied=ad.ready;keys_map=getattr(ad,'wolf_diag_keys',{});retired=getattr(ad,'wolf_retired_alts',set())
    errors=getattr(ad,'wolf_diag_errors',{});writes=getattr(ad,'wolf_diag_writes',{})
    audited=getattr(ad,'wolf_diag_audits',{})
    totals=Counter();resource_rows=[];field_count=0;limited=False
    def put(f,row):
        nonlocal field_count,limited
        if field_count>=MAX_FIELDS:limited=True;return
        f.write(json.dumps(row,ensure_ascii=True,separators=(',',':'))+'\n');field_count+=1
    def emit(f):
        for target in sorted(set(ad.docs)|set(audited)|set(errors)|set(writes),key=lambda p:p.as_posix().casefold()):
            path=rel(target,ad.copy);doc=ad.docs.get(target);counts=Counter();locators=getattr(ad,'wolf_diag_sources',{}).get(target)
            row={'path':path,'origin':'private_game','indexed_fields':len(doc.slots) if doc else 0,
                 'disk_verified':target in verified,'applied_count':applied.get(target,(0,0))[0],'choices_applied':applied.get(target,(0,0))[1],
                 'deferred':target in deferred,'reason_counts':{},'parse_error':errors.get(target),'write_history':writes.get(target)}
            if locators:row['source_path']=rel(locators[1],locators[0])
            if doc:
                offsets=getattr(doc,'applied_offsets',None)
                is_catalog=hasattr(doc,'body') and isinstance(doc.body,str)
                line_starts=[0]+[m.end() for m in re.finditer(r'\r\n|\r|\n',doc.body)] if is_catalog else []
                for offset,end,role,_ in doc.slots:
                    slotkeys=keys_map.get(target,{}).get(offset,())
                    reasons=[]
                    if target in verified and offsets is not None and offset in offsets:
                        counts['applied_on_disk']+=1;continue
                    if not slotkeys:reasons.append('filtered_or_protected')
                    else:
                        active=[k for k in slotkeys if k not in retired]
                        pending=[k for k in active if not known.get(k) and k not in rejected]
                        rejects=[k for k in active if not known.get(k) and k in rejected]
                        if pending:reasons.append('translation_pending')
                        if rejects:reasons.extend('rejected:'+code(reject_reasons.get(k,'other')) for k in rejects)
                        if not pending and not rejects:reasons.append('result_known_not_verified_at_field')
                    if target in deferred:reasons.append('static_loaded_deferred')
                    if target not in verified:reasons.append('disk_not_verified')
                    if target in writes and not writes[target].get('recovered'):reasons.append('write_issue:'+code(writes[target]['last']))
                    if not reasons:continue
                    reasons=sorted(set(reasons));counts.update(reasons)
                    loc={'character_offset':offset,'line':bisect.bisect_right(line_starts,offset)} if is_catalog else {'logical_byte_offset':offset}
                    event=getattr(doc.slots,'events',{}).get(offset)
                    if event is not None:loc['event']=event
                    page=getattr(doc.slots,'slot_pages',{}).get(offset)
                    if page is not None:loc['page']=page
                    put(f,dict(path=path,role=role,locator=loc,reasons=reasons))
                for n in getattr(doc,'bad_lines',()):
                    counts['encoding_invalid_line_preserved']+=1;put(f,dict(path=path,locator={'line':n},reasons=['encoding_invalid_line_preserved']))
                row['lookup_reasons']=dict(ad.wolf_doc_lookup.get(target,{}))
                row['build_misses']=dict(ad.wolf_doc_misses.get(target,{}))
                chosen={a for a,_,_,_ in doc.slots}
                audit=getattr(doc.slots,'audit_fields',{})
            else:
                chosen=set();audit=audited.get(target,{})
            for offset,kind in audit.items():
                if offset in chosen:continue
                counts['unclassified_candidate']+=1
                put(f,dict(path=path,locator={'logical_byte_offset':offset,'field_pattern':list(kind)},reasons=['unclassified_candidate_not_proven_display']))
            if target in errors:counts['resource_parse_error']+=1
            if target in writes and not writes[target].get('recovered'):counts['resource_write_issue']+=1
            if target in deferred:counts['resource_deferred']+=1
            row['reason_counts']=dict(counts);totals.update(counts);resource_rows.append(row)
    atomic(folder/'Campos.jsonl',emit)
    snapshots={'schema':'ia-wolf-local-diagnostics-v1','notice':'No source text. Counts are not a presentation verification. Unclassified fields may be internal.','scope':{'resource_inventory':limits,'field_records':field_count,'field_records_limited':limited},'generated_unix':int(time.time()),'runtime':{'game_running':bool(ad.wolf_running),'presentation_verified':False,'native_replacements':ad.live.get('native_replacements',0),'native_choices':ad.live.get('native_choices',0)},'stats':{k:w.get(k) for k in ('state','reason','archive_error','build_revision','indirect_display_contract','indirect_display_dialogues','npc_script_fields','npc_script_pages','npc_script_pages_applied','mixed_merges','candidate_keys','unresolved_keys','rejected_keys','static_pending','deferred_static_files','external_catalog_files','external_catalog_slots','verified_evtext_files','verified_evtext_slots','evtext_encoding_lines_isolated','archive_phase','catalog_imports','native_core_validation')},'reason_counts':dict(totals),'resources':resource_rows,'inventory':resources}
    atomic(folder/'Recursos.json',lambda f:json.dump(snapshots,f,ensure_ascii=True,separators=(',',':')))
    def summary(f):
        f.write('IA Traductora | WOLF | Diagnostico local\n')
        f.write('Campos.jsonl: localizar por archivo, evento, pagina, linea o desplazamiento logico.\nRecursos.json: inventario y causas multiples por recurso.\n')
        f.write('No incluye textos originales ni traducciones. La escritura en disco no confirma presentacion nativa. Sesion.json distingue instalacion y partida, ruta activa, procesamiento OPUS y escrituras.\n')
        f.write('Estado: '+('juego en ejecucion' if ad.wolf_running else 'sin proceso de juego')+'\n')
        for k,v in snapshots['stats'].items():f.write(f'{k}: {v}\n')
        f.write(f'Campos detallados: {field_count}; limite alcanzado: {limited}\n')
        f.write(f'Inventario: {len(resources)}; limite alcanzado: {limits["inventory_limited"]}\n')
        for k,v in totals.most_common():f.write(f'{k}: {v}\n')
    atomic(folder/'Resumen.txt',summary)
    write_session_fallos(ad)
    w.update(local_diagnostics='Fallos/WOLF/'+ad.sha[:12],local_diagnostics_fields=field_count,local_diagnostics_limited=limited or limits['inventory_limited'])
    return True
