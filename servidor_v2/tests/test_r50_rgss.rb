# encoding: UTF-8
require File.expand_path('../vxace/IATraductoraVXACE.rb',File.dirname(__FILE__))
require File.expand_path('../rpgxp/IATraductoraXP.rb',File.dirname(__FILE__))
def check(v,label);raise label unless v;end
vx=IATraductoraVXACE;xp=IATraductoraXPUI
check(vx.ui_local_term('下っ端兵士たち')=='Soldados rasos','VX Ace plural role')
check(xp.value('山賊サモナーおじさん')=='Bandido invocador adulto','XP composed role')
check(vx.ui_local_term('補正なし。')=='Sin modificadores.','VX Ace term')
check(xp.value('補正なし。')=='Sin modificadores.','XP term')
check(vx.r50_role_label('未知の名前')==nil,'VX Ace unknown name')
check(xp.r50_role_label('未知の名前')==nil,'XP unknown name')
puts 'R50_RGSS_TYPED_JAPANESE_LABELS_PASS'
