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
  s,changed,over=layout.format_text(row['text'],txt,[row],c,{'neutral':m})
  assert changed and '\n' in s and not over and s.replace('\n',' ')==txt,(s,over)
  sp=layout.spec_for(row,c,{'neutral':m})
  assert all(layout.get_width(a,32,sp)[0]<=380 for a in s.splitlines())
  tagged='\\C[#fff]María me quiere pero no me quiere.\\C[]'
  s,_,_=layout.format_text('A message',tagged,[row],c,{'neutral':m})
  assert layout.CONTROLS(tagged)==layout.CONTROLS(s) and '\n' in s
 print('GAME_MAKER_ES_GLYPHS_AND_WORD_WRAP_OK')
if __name__=='__main__':main()
