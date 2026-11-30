"""Neutral bilingual fixtures. Expected semantic anchors are fixed before inference.
This is a limited corpus, not a certification of all translations or native rendering.
"""
from dataclasses import dataclass
import re
@dataclass(frozen=True)
class Case:
    key:str
    surface:str
    lang:str
    source:str
    anchors:tuple
    exact:tuple=()
    counts:tuple=()

CASES=(
    Case("en-start","menu","en","Start game",("inici|comenz|empez|arranc","juego|partida")),
    Case("en-continue","option","en","Continue",("continu|seguir|sigue|prosigue",)),
    Case("en-save","menu","en","Save the game.",("guard|salv","juego|partida")),
    Case("en-door","dialogue","en","Open the door.",("abr","puerta")),
    Case("en-quest","notification","en","New quest available.",("nuev","misi[oó]n|b[uú]squeda|aventura|tarea")),
    Case("en-thanks","dialogue","en","Thank you for your help.",("gracias|agradezco|agradecemos","ayuda|asistencia")),
    Case("en-color","rich-text","en","<color=#f00>Open the door.</color>",("abr","puerta"),("<color=#f00>","</color>")),
    Case("en-key","tooltip","en","Press the button. [Enter]",("presion|pulsa|oprim|apriet","bot[oó]n"),("[Enter]",)),
    Case("en-inventory","inventory","en","Inventory",("inventario",)),
    Case("en-volume","settings","en","Music volume",("volumen","m[uú]sica")),
    Case("en-coins","quantity","en","You have 25 coins.",("monedas?",),("25",)),
    Case("en-sprite","animated-text","en","<b>Danger!</b> <sprite=1> [Enter]",("peligro",),("<b>","</b>","<sprite=1>","[Enter]")),
    Case("en-brackets","notification","en","[Quest started]",("misi[oó]n|b[uú]squeda|aventura|tarea","inici|comenz|empez"),("[","]")),
    Case("en-multiline","subtitle","en",'"Thank you for your help."\r\nOpen the door.\r\nSave the game.',("gracias|agrade","puerta","guard|salv"),('"',"\r\n"),(("\r\n",2),)),
    Case("en-long","dialogue","en",("Thank you for your help. Open the door. Save the game. ")*6+"Thank you for your help.",("gracias|agrade","puerta","guard|salv"),(),(("puerta",6),)),
    Case("ja-greeting","dialogue","ja","おはようございます。",("buenos|buen|d[ií]as|hola",)),
    Case("ja-start","menu","ja","ゲームを開始する。",("juego|partida","inici|comenz|empez|arranc")),
    Case("ja-door","option","ja","ドアを開ける。",("puerta","abr")),
    Case("ja-thanks","notification","ja","ありがとう。",("gracias|agrade",)),
    Case("ja-volume","settings","ja","音楽の音量",("volumen|sonido","m[uú]sica")),
    Case("ja-quotes","subtitle","ja","「おはようございます。」",("buenos|buen|d[ií]as|hola",),("「","」")),
    Case("ja-rich","animated-text","ja","<color=#00FF00>ドアを開ける。</color> [Enter]",("puerta","abr"),("<color=#00FF00>","</color>","[Enter]")),
    Case("ja-multiline","dialogue","ja","<b>おはようございます。</b>\r\nありがとう。",("buenos|buen|d[ií]as|hola","gracias|agrade"),("<b>","</b>","\r\n")),
    Case("ja-brackets","notification","ja","【ありがとう。】",("gracias|agrade",),("【","】")),
)
def semantic(case,answer):
    return (isinstance(answer,str) and all(re.search(x,answer,re.I) for x in case.anchors)
            and all(x in answer for x in case.exact)
            and all(answer.lower().count(x.lower())==count for x,count in case.counts))
