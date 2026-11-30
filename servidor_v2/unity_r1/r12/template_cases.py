"""R12 stable authored template cases; no personal/runtime values are submitted."""
import sys
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/"r11"))
from corpus import Case,semantic
CASES=(
    Case("en-hud-coins","inventory","en","<color=red>Coins:</color> {count}",("monedas?",),("<color=red>","</color>","{count}")),
    Case("en-hud-volume","settings","en","Music volume: {volume}%",("volumen","m[uú]sica|musical"),("{volume}%",)),
    Case("en-name","dialogue","en","Welcome, {player}!",("bienvenid|bienvenida",),("{player}",)),
    Case("en-singular","inventory-singular","en","{count} coin",("moneda",),("{count}",)),
    Case("en-plural","inventory-plural","en","{count} coins",("monedas",),("{count}",)),
    Case("en-hud-level","hud","en","Level: {level}",("nivel",),("{level}",)),
    Case("ja-hud-volume","settings","ja","音楽の音量：{volume}%",("volumen|sonido","m[uú]sica|musical"),("{volume}%",)),
    Case("ja-inventory","inventory","ja","<b>コイン</b>：{count}",("moneda|ficha",),("<b>","</b>","{count}")),
    Case("ja-items","inventory","ja","アイテム: {count}",("art[ií]cul|element|objeto|[ií]tem",),("{count}",)),
    Case("ja-tickets","inventory","ja","<color=red>チケット</color>：{count}",("entrada|boleto|billete|ticket",),("<color=red>","</color>","{count}")),
    Case("ja-dialogue","dialogue","ja","「ありがとう。」\r\n{player}",("gracias|agrade",),("「","」","\r\n","{player}")),
)
