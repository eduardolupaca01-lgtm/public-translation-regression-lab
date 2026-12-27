"""Original synthetic font and text: prove glyph outlines and native word wrapping."""
from pathlib import Path
import tempfile
from fontTools.fontBuilder import FontBuilder
from fontTools.pens.ttGlyphPen import TTGlyphPen
import fontfix,layout
def glyph(rects):
 p=TTGlyphPen(None)
 for x,y,w,h in rects:
  p.moveTo((x,y));p.lineTo((x+w,y));p.lineTo((x+w,y+h));p.lineTo((x,y+h));p.closePath()
 return p.glyph()
def synthetic(p):
 chars=set('aeiouAEIOUnNuU?!~´¨'+fontfix.ES);names={a:'uni%04X'%ord(a) for a in chars}
 g={'.notdef':glyph([])}
 for a,n in names.items():
  g[n]=glyph([] if a in fontfix.ES else [(120,0,320,500), (180,640,160,100)] if a=='i' else [(100,0,400,500)])
 b=FontBuilder(1000,isTTF=True);b.setupGlyphOrder(list(g));b.setupCharacterMap({ord(a):n for a,n in names.items()});b.setupGlyf(g);b.setupHorizontalMetrics({n:(600,0) for n in g});b.setupHorizontalHeader(ascent=900,descent=-200);b.setupNameTable({'familyName':'Neutral Test','styleName':'Regular'});b.setupOS2(sTypoAscender=900,sTypoDescender=-200,usWinAscent=1000,usWinDescent=200);b.setupPost();b.save(p)
def main():
 with tempfile.TemporaryDirectory() as d:
  p=Path(d);src=p/'source.ttf';dst=p/'fixed.ttf';synthetic(src);h=fontfix.digest(src)
  assert len(fontfix.metrics(src)['missing'])==16
  assert len(fontfix.repair(src,dst))==16
  assert fontfix.metrics(dst)['missing']==[] and fontfix.digest(src)==h
  m=fontfix.metrics(dst);c={'screen_width':1280,'screen_height':720,'font_specs':{'1':{'name':'neutral','size':32}}}
  txt='María me quiere pero no me quiere, y después regresará mañana.'
  row={'font_id':1,'group':'ADV','width':380,'height':250,'letter_spacing':1,'line_spacing':0,'text':'An original message'}
  s,changed,over,folded=layout.format_text(row['text'],txt,[row],c,{'neutral':m})
  assert changed and '\n' in s and not over and s.replace('\n',' ')==txt,(s,over)
  sp=layout.spec_for(row,c,{'neutral':m})
  assert all(layout.get_width(a,32,sp)[0]<=380 for a in s.splitlines())
  assert not folded
  # Glyphs are declared but original outlines are empty. The V0.3 display
  # fallback is independent of an unobserved font hook and keeps letters.
  original=fontfix.metrics(src)
  s,changed,over,folded=layout.format_text(row['text'],txt,[row],c,{'neutral':original})
  assert folded and 'Maria' in s and 'despues' in s and 'manana' in s and 'í' not in s
  assert s.replace('\n',' ')=='Maria me quiere pero no me quiere, y despues regresara manana.'
  assert layout.safe_glyphs('¿Quién? ¡Sí! Niño',set(fontfix.ES))=='Quien? Si! Nino'
  assert layout.safe_glyphs('\\C[á]María\\C[]',set(fontfix.ES))=='\\C[á]Maria\\C[]'
  # Short names and notifications also receive glyph fallback even when
  # they have no box geometry; good fonts keep accents in all contexts.
  short={'font_id':1,'group':'names','text':'A name'}
  assert layout.format_text('A name','María',[short],c,{'neutral':original})[0]=='Maria'
  assert layout.format_text('A name','María',[short],c,{'neutral':m})[0]=='María'
  # Scene-relative width permits more words; do not preserve the original
  # English single line-breaks, keep paragraph boundaries.
  adv={'font_id':1,'group':'ADV','text':'A short line','plugin_width':982}
  txt2='Una oración.\nContinuamos por el sendero,\ny llegamos al destino.'
  s,changed,over,folded=layout.format_text(adv['text'],txt2,[adv],c,{'neutral':original})
  assert 'oracion' in s and 'sendero, y' in s and not over,(s,over)
  assert layout.format_text('Text','Uno.\n\nDos.',[adv],c,{'neutral':original})[0]=='Uno.\n\nDos.'
  assert layout.spec_for(adv,c,{'neutral':original})['width']==982
  tagged='\\C[#fff]María me quiere pero no me quiere.\\C[]'
  s,_,_,_=layout.format_text('A message',tagged,[row],c,{'neutral':m})
  assert layout.CONTROLS(tagged)==layout.CONTROLS(s) and '\n' in s
 print('GAME_MAKER_V03_VISIBLE_GLYPHS_AND_FULL_WIDTH_OK')
if __name__=='__main__':main()
