/* Servidor SRPG RA01. Original ES3-compatible native display adapter.
   Only exact approved cache entries are substituted. No eval, input mutation,
   arbitrary host methods, executable patching or external network. */
(function () {
    if (typeof TextRenderer === 'undefined' || typeof TextRenderer.drawText !== 'function') return;
    var nativeDraw = TextRenderer.drawText;
    if (nativeDraw.__servidorSRPG) return;
    var cache = {}, lastRead = 0, maxBytes = 8388608;
    var own = Object.prototype.hasOwnProperty;
    function key(text) { return '$' + text; }
    function decode(raw) {
        if (typeof raw !== 'string' || raw.length > maxBytes) return null;
        var lines = raw.split(/\r?\n/), header = lines[0].split('\t'), result = {}, i, pair, source, output, count;
        if (header.length !== 2 || header[0] !== 'SERVIDOR_SRPG_RA01' || !/^[0-9]{1,5}$/.test(header[1])) return null;
        count = Number(header[1]);
        if (count > 20000 || lines.length !== count + 2 || lines[lines.length-1] !== '') return null;
        for (i=1; i<=count; i++) {
            pair=lines[i].split('\t');
            if (pair.length !== 2) return null;
            try { source=decodeURIComponent(pair[0]); output=decodeURIComponent(pair[1]); } catch(e) { return null; }
            if (!source || !output || source.length>4800 || output.length>12000 || own.call(result,key(source))) return null;
            result[key(source)]=output;
        }
        return result;
    }
    function refresh() {
        var now=(new Date()).getTime(), parsed;
        if (lastRead && now-lastRead<1500) return;
        lastRead=now;
        try {
            parsed=decode(root.getMaterialManager().getText('ServidorSRPG','cache.txt'));
            if (parsed !== null) cache=parsed;
        } catch(e) { /* The game continues with its last valid snapshot. */ }
    }
    function translated(text,limit,font) {
        if (typeof text!=='string' || !text || text.length>4800) return text;
        refresh();
        var k=key(text), out;
        if (!own.call(cache,k)) return text;
        out=cache[k];
        // Preserve the game's native clipping/measurement contract. No fit
        // override is attempted for draw calls with an explicit pixel limit.
        if (typeof limit==='number' && limit>=0) {
            try {
                if (root.getGraphicsManager().getTextWidth(out,font)>limit) return text;
            } catch(e) { return text; }
        }
        return out;
    }
    var wrapped=function(x,y,text,length,color,font) {
        if (arguments.length!==6) return nativeDraw.apply(this,arguments);
        return nativeDraw.call(this,x,y,translated(text,length,font),length,color,font);
    };
    wrapped.__servidorSRPG=true;
    TextRenderer.drawText=wrapped;
})();
