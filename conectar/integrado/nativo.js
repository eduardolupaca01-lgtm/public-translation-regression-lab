// NW.js. No crea elementos, no sustituye nodos y no registra pulsaciones.
(() => {
  'use strict';
  if (location.protocol !== 'file:' && location.protocol !== 'app:') return;
  if (typeof require !== 'function' || typeof process !== 'object') return;
  const fs = require('fs'), path = require('path');
  const dir = process.env.IA_JS_SESSION;
  if (!dir || !fs.existsSync(path.join(dir, 'ia-session-v3'))) return;
  const input = path.join(dir, 'requests'), output = path.join(dir, 'answers');
  const enc = str => Buffer.from(str, 'utf8').toString('base64');
  const dec = str => Buffer.from(str, 'base64').toString('utf8');
  const protectedArea = 'script,style,noscript,textarea,input,select,option,template,pre,code,svg,canvas,head,[contenteditable],[translate="no"],.notranslate,.speaker,.name,.actor,.character,.author,[data-speaker],[data-name],#name,#speaker,[hidden]';
  const choiceArea = 'button,[role="button"],[role="menuitem"],.option,.choice,.choices,.menu,.button,[data-choice]';
  const dialogueArea = '.dialogue,.dialog,.message,.description,.caption,.text,.narration,.help,.tooltip,.story,[data-dialogue],#message,#dialogue,#dialog,p';
  const pending = new Map(), current = new WeakMap(), delivered = new WeakMap();
  let request = 0, offset = 0, busy = false, outgoing = 'READY\n', carry = '';
  function queue(node) {
    if (!node || node.nodeType !== 3 || !node.isConnected) return;
    const el = node.parentElement;
    if (!el || el.closest(protectedArea) || el.isContentEditable || !el.getClientRects().length) return;
    const role = el.closest(choiceArea) ? 'choice' : el.closest(dialogueArea) ? 'dialogue' : '';
    const value = node.nodeValue, text = value.trim();
    if (!role || text.length < 2 || text.length > 1200 || delivered.get(node) === value || pending.size >= 1024) return;
    if (current.get(node)?.value === value) return;
    const record = {id: ++request, node, value, text, el, time: Date.now()};
    pending.set(request,record); current.set(node,record);
    outgoing += ['Q',request,role,enc(text)].join('\t') + '\n';
  }
  function visit(el) {
    if (el.nodeType === 3) return queue(el);
    if (el.nodeType !== 1 || el.closest(protectedArea)) return;
    const it = document.createTreeWalker(el,NodeFilter.SHOW_TEXT);
    let node;
    while ((node = it.nextNode())) queue(node);
  }
  function apply(line) {
    const [num,source,result] = line.split('\t'), row = pending.get(+num);
    if (!row || !source || !result) return;
    pending.delete(+num);
    const {node,value,el,text} = row;
    if (current.get(node) !== row || !node.isConnected || node.nodeValue !== value ||
        node.parentElement !== el || el.closest(protectedArea) || !el.getClientRects().length || dec(source)!==text) return;
    const translated = dec(result);
    if (!translated || translated===text || /[<>\0]/.test(translated)) return;
    const next = value.replace(text,()=>translated);
    const box = el.closest(choiceArea+','+dialogueArea) || el;
    const maxW = Math.max(box.scrollWidth,box.clientWidth), maxH = Math.max(box.scrollHeight,box.clientHeight);
    delivered.set(node,next); node.nodeValue=next;
    const clip = getComputedStyle(box);
    if (box.scrollWidth>maxW+2 || (clip.overflowY!=='visible' && box.scrollHeight>maxH+2)) {
       node.nodeValue=value;delivered.set(node,value);outgoing+='SKIP\t'+num+'\n';return;
    }
    if (node.nodeValue===next) outgoing+='A\t'+num+'\n';
  }
  function pump(){
    if (busy) return;
    busy=true;
    const payload=outgoing;outgoing='';
    for (const [id,row] of pending) if (!row.node.isConnected || Date.now()-row.time>60000) pending.delete(id);
    const read=()=>fs.open(output,'r',(err,fd)=>{
      if (err){busy=false;return;}
      fs.read(fd,Buffer.alloc(65536),0,65536,offset,(e,n,buf)=>{
        fs.close(fd,()=>{});busy=false;
        if (e || !n) return;
        offset+=n;
        const lines=(carry+buf.toString('ascii',0,n)).split('\n');
        carry=lines.pop();
        for (const line of lines) try{apply(line);}catch{}
      });
    });
    if (payload) fs.appendFile(input,payload,err=>{if(err) outgoing=payload+outgoing;read();});
    else read();
  }
  function start(){
    if (!document.body) return;
    new MutationObserver(changes=>{
      for(const c of changes) {
        if(c.type==='characterData')queue(c.target);
        else if(c.type==='attributes')visit(c.target);
        else c.addedNodes.forEach(visit);
      }
    }).observe(document.body,{subtree:true,childList:true,characterData:true,attributes:true,attributeFilter:['hidden','class']});
    visit(document.body);pump();setInterval(pump,85);
  }
  if(document.body)start();else document.addEventListener('DOMContentLoaded',start,{once:true});
})();
