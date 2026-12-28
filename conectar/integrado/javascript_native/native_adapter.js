/* Local Electron renderer: only change existing text nodes, never replace UI/media. */
(function(){
  'use strict';
  if(window.__iaJavascriptNative)return;
  const ready=new Map(),pending=new Map(),sent=new Set(),tracked=new WeakMap(),scope='.dialog .text,.choices,#main-menu,.hidden_menu,#save_menu_container,.gallery,.gallery_container,[class*="gallery_menu"],[class*="gallery_item"],.inventory,.inventory_container,[class*="inventory_"],.save_menu_container,.save_slot,.swal-modal,.notification,.notifications,.warning-message,#warning-message,.spinner_hint,.rotate_text,.buttons_container,.title,.logline,.promo_feature,.preview_text,.main_menu_buttons,.chapter_button,.game_menu_item,.state_label,.coins_text,.credits_text,.roadmap_text,.title_menu,.log_in_text';
  const PIXI_FAMILY=false;
  let applied=0,refreshed=0,misses=0,expanded=false,info={};
  const canonical=s=>String(s).trim();
  function eligible(t){return t.length>1&&t.length<=3500&&/[A-Za-z\u3040-\u30ff\u3400-\u9fff]/.test(t)&&!/^https?:|^data:|^file:|^[\w.-]+\.(?:png|webp|jpg|mp3|ogg|webm|js|json)$/i.test(t)&&!/^\w+(?:_\w+)+$/.test(t);}
  function visible(el){if(!el||!el.isConnected||!el.getClientRects().length)return false;const st=getComputedStyle(el);return st.visibility!=='hidden'&&st.display!=='none'&&st.opacity!=='0';}
  function process(n){
    const el=n.parentElement;if(!el||!visible(el)||el.closest('script,style,textarea,input,select,code,pre,[contenteditable=true],.dialog .name,#ia-javascript-native-status'))return;
    let raw=n.nodeValue||'',old=tracked.get(n);
    if(old&&raw===old.output)return;
    const source=canonical(raw);if(!eligible(source))return;
    const target=ready.get(source);
    if(target&&target!==source){
      const p=raw.indexOf(source);const output=raw.slice(0,p)+target+raw.slice(p+source.length);
      tracked.set(n,{source,output});n.nodeValue=output;applied++;if(old&&old.source===source)refreshed++;return;
    }
    const now=performance.now();
    if(!old||old.source!==source){tracked.set(n,{source,output:null,at:now});return;}
    // Wait until text has stopped changing, so typewriter fragments are not queued.
    if(!sent.has(source)&&!pending.has(source)&&now-(old.at||0)>=320&&pending.size<200){pending.set(source,true);misses++;}
  }
  // Pixi renders into its own canvas/texture. Keep the game's source text,
  // object identity, event handlers and values unchanged between native calls.
  const pixiWrapped=new WeakSet(),pixiState=new WeakMap();
  function hookPixi(){
    if(!PIXI_FAMILY||!window.PIXI)return;
    for(const Klass of [window.PIXI.Text,window.PIXI.BitmapText]){
      const proto=Klass&&Klass.prototype;
      if(!proto||pixiWrapped.has(proto))continue;
      const desc=Object.getOwnPropertyDescriptor(proto,'updateText');
      if(!desc||typeof desc.value!=='function'||!desc.writable)continue;
      const original=desc.value;
      Object.defineProperty(proto,'updateText',{...desc,value:function(){
        const raw=this._text;
        if(typeof raw!=='string')return original.apply(this,arguments);
        const src=canonical(raw);
        if(!eligible(src))return original.apply(this,arguments);
        let st=pixiState.get(this),now=performance.now();
        if(!st||st.source!==src){st={source:src,at:now,output:null};pixiState.set(this,st);}
        const tr=ready.get(src);
        if(!tr||tr===src){
          if(!sent.has(src)&&!pending.has(src)&&pending.size<200&&now-st.at>=320){pending.set(src,true);misses++;}
          return original.apply(this,arguments);
        }
        const i=raw.indexOf(src),output=raw.slice(0,i)+tr+raw.slice(i+src.length);
        if(st.output!==output){if('dirty' in this)this.dirty=true;if('_dirty' in this)this._dirty=true;st.output=output;applied++;}
        // Native updateText sees translated content; all other game code
        // sees the unmodified source, including getters and save logic.
        this._text=output;
        try{return original.apply(this,arguments);}
        finally{this._text=raw;}
      }});
      pixiWrapped.add(proto);
    }
  }
  function scan(){
    hookPixi();
    let count=0;
    for(const root of document.querySelectorAll(scope)){
      if(!visible(root))continue;
      const walker=document.createTreeWalker(root,NodeFilter.SHOW_TEXT);let n;
      while((n=walker.nextNode())&&count++<1200)process(n);
      if(count>=1200)break;
    }
    // All other local HTML UI labels (excluding non-display or editable fields).
    for(const el of document.querySelectorAll('button,a,label,[role=button]')){
      if(!visible(el)||el.closest('.dialog .name,#ia-javascript-native-status'))continue;
      for(const n of el.childNodes)if(n.nodeType===3)process(n);
    }
  }
  function hud(){
    if(!document.body)return;let e=document.getElementById('ia-javascript-native-status');
    if(!e){e=document.createElement('div');e.id='ia-javascript-native-status';e.style.cssText='position:fixed;top:4px;right:4px;z-index:2147483647;background:#251b36e8;color:#fff;border-left:3px solid #9d65d2;padding:4px 8px;font:12px Arial;white-space:pre-line;pointer-events:none;text-align:left';document.body.appendChild(e);}
    e.textContent='IA Traductora | JAVASCRIPT | F10'+(expanded?'\n'+(PIXI_FAMILY?'Electron/PixiJS nativo':'Electron nativo')+' · EXE original\nCatálogo '+(info.catalog||0)+' · OPUS '+(info.opus||'preparando')+'\nListos '+ready.size+' · Aplicados '+applied+'\nPendientes '+(info.pending||0)+' · consultas '+misses+'\nSin copia · sin cuadros de traducción externos':'');
  }
  document.addEventListener('keydown',e=>{if(e.key==='F10'){expanded=!expanded;hud();e.preventDefault();}},true);
  window.__iaJavascriptNative={receive(rows){for(const [s,t] of rows){if(typeof s==='string'&&typeof t==='string'&&s&&t&&ready.size<40000)ready.set(s,t);}scan();},drain(){scan();const out=[];for(const s of pending.keys()){if(out.length>=40)break;out.push(s);pending.delete(s);sent.add(s);}return {requests:out,applied,refreshed,misses,ready:ready.size};},status(x){info=x||{};hud();}};
  setInterval(scan,250);hud();
})();

