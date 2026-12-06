# encoding: UTF-8
# Authored contract fixtures for both independent Ruby adapters.
require File.expand_path('../vxace/IATraductoraVXACE.rb',File.dirname(__FILE__))
require File.expand_path('../rpgxp/IATraductoraXP.rb',File.dirname(__FILE__))
def check(v,label);raise label unless v;end
first='こんにちは。'
second='明日は晴れます。'
vx=IATraductoraVXACE
vx.remember(['ja',first],'Hola.')
p=vx.plan([first,second])
check(vx.result(p)==[first,second],'VX Ace partial Japanese page escaped')
check(!vx.valid_translation?('Hay 3 monedas.',['ja','2枚のコイン']),'VX Ace accepted wrong quantity')
check(vx.valid_translation?('Hay 2 monedas.',['ja','２枚のコイン']),'VX Ace rejected equal fullwidth quantity')
check(vx.ui_local_term('ギャラリー')=='Galería','VX Ace Japanese UI term')
vx.remember(['ja',second],'Mañana hará sol.')
check(vx.result(vx.plan([first,second]))==['Hola.','Mañana hará sol.'],'VX Ace warm complete page')
class R49Fix2Transport
  def poll(lang,text);nil;end
end
xp=IATraductoraXP
xp.attach(R49Fix2Transport.new)
xp.remember(['ja',first],'Hola.')
raw=first+"\n"+second+"\n"
plan=xp.plan(raw)
check(xp.render(plan,raw)==raw,'XP partial Japanese page escaped')
xp.remember(['ja',second],'Mañana hará sol.')
check(xp.render(xp.plan(raw),raw)=="Hola.\nMañana hará sol.\n",'XP warm complete page')
check(IATraductoraXPUI.value('ギャラリー')=='Galería','XP Japanese UI term')
# Independent choice group must retain native index and label order.
choice="進む"
raw2=raw+choice+"\n"
check(xp.render(xp.plan(raw2),raw2,2)=="Hola.\nMañana hará sol.\n"+choice+"\n",'XP choice group not independent')
puts 'R49_FIX2_RGSS_JAPANESE_ATOMIC_QUANTITY_AND_UI_PASS'
