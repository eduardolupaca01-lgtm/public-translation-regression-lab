"""Experimental late-binding command plan for neutral WOLF 2.x tests.

Not enabled by the game adapter. No commercial resources are modified.
A native Windows test must prove the exact reader and rendering contract
before any production event can use this plan.
"""
import hashlib,re,struct
from pathlib import Path
from wolf_text import ESCAPE,display_encoding,visible_payload,width,require
from wolf_native_startup import cmd

def plan_plain_message(source,variable,nonce,codec='cp932'):
    """Return a native one-message reader plan. The initial file is always
    populated with the original visible text. Do not accept controls, paths,
    code, multiple lines or arbitrary variable IDs.
    """
    require(codec=='cp932' and 5<=variable<=9,'LEGACY_PLAN_PROFILE')
    require(re.fullmatch(r'[a-f0-9]{32}',nonce),'LEGACY_PLAN_NONCE')
    require(isinstance(source,str) and 1<=len(source)<=240 and visible_payload(source)
            and not ESCAPE.search(source) and not re.search(r'[\\/\x00-\x1f<>|{}]',source),'LEGACY_PLAN_TEXT')
    original=source.encode(codec)
    require(original.decode(codec)==source and len(original)<=4095,'LEGACY_PLAN_ENCODING')
    key=hashlib.sha256(original).hexdigest()[:32]
    relative=f'Data/IaWolfLegacyLive/{nonce}/{key}.txt'
    # This is the same documented file-read operation as the legacy reader
    # uses: read into a local *string* variable, render that variable.
    # A caller must independently prove the scratch variable is unused and
    # the event has no conflicting data-flow before ever enabling this.
    read=cmd(122,[1600000+variable,1280],[relative.encode('ascii')])
    show=cmd(101,[],[('\\cself['+str(variable)+']').encode('ascii')])
    return {'relative':relative,'source':source,'initial':original,'commands':(read,show),'codec':codec}

def payload(plan,translated):
    """Validate the replacement independently of the already-loaded event.
    A rejected result leaves the last safe bytes unchanged.
    """
    source=plan['source'];codec=plan['codec']
    if not isinstance(translated,str) or not translated or translated==source:return None
    if ESCAPE.search(translated) or re.search(r'[\\/\x00-\x1f<>|{}]',translated):return None
    if not visible_payload(translated):return None
    try:translated,_=display_encoding(translated,codec)
    except UnicodeError:return None
    if width(translated)>max(24,int(width(source)*1.35)):return None
    raw=translated.encode(codec)
    return raw if 0<len(raw)<=4095 else None
