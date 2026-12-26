"""Lancarse-only controller guidance. Ordinary control terminology, never story text."""
import translate as opus
from lpkg import CONTROL,candidate

# Short generic phrases are safe only in a controller hint, where the preceding
# private-use glyph is a button/direction and not a person or a dialogue line.
CONTROLS={
 "In dungeons,":"En las mazmorras,",
 "moves forward.":"avanza.",
 "moves back.":"retrocede.",
 "changes orientation.":"cambia la orientación.",
 "strafes left or right.":"desplaza a los lados.",
 "Hold":"Mantén pulsado",
 "to speed up.":"para acelerar.",
 "Press":"Pulsa",
 "to confirm.":"para confirmar.",
 "to cancel.":"para cancelar.",
 "to open the menu.":"para abrir el menú.",
}
TUTORIAL_BUNDLES={0x504169c39640a096,0x5968111a567badf9}
INTRO_BUNDLE=0x452b9bfde195d1ab

def button_hint(s):
    return any(0xe080<=ord(c)<=0xe0af for c in s)

def control_lookup(s):
    return {f:CONTROLS[f] for f in opus.fragments(s) if f in CONTROLS} if button_hint(s) else {}

def variants(s):
    # The text setter can receive the line separator as a real newline.
    # Only exact, reversible variants of a known controller hint are allowed.
    if button_hint(s) and "\ue001" in s:
        return (s.replace("\ue001","\n"),s.replace("\ue001","\r\n"))
    return ()

def queue_rank(part,key,s):
    # Menus, all tutorials and essential item/skill labels precede the bulk
    # encyclopaedia, but opening story always receives the first OPUS batch.
    if key==INTRO_BUNDLE:return 0
    if part==11 and (key in TUTORIAL_BUNDLES or button_hint(s)):return 1
    if part==11:return 2
    if part==8 and len(s)<=60:return 3
    if part==16:return 4
    return 5
