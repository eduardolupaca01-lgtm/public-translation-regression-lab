"""Optional built-in WOLF clipboard transport. The native game is never patched."""
import re
def settings(raw):
    # Existing keys only, no insertion, no change to other bytes or line endings.
    for key in (b'ClipBoard_Use',b'MainText_to_ClipBoard',b'SelectedText_to_ClipBoard_F2'):
        raw,n=re.subn(rb'(?m)^('+key+rb'=[ \t]*)[01](?=[ \t]*\r?$)',rb'\g<1>1',raw)
        if n!=1:raise ValueError('WOLF_CLIPBOARD_CONFIG')
    return raw
def sample(processes,previous):
    # Windows only, and only a new clipboard event from the foreground game.
    import ctypes,win32clipboard,win32gui,win32process
    user=ctypes.windll.user32
    user.GetClipboardOwner.restype=ctypes.c_void_p
    user.GetClipboardSequenceNumber.restype=ctypes.c_uint
    seq=user.GetClipboardSequenceNumber()
    if seq==previous:return previous,None
    owner=user.GetClipboardOwner();foreground=win32gui.GetForegroundWindow()
    if not owner or not foreground:return seq,None
    try:
        if any(win32process.GetWindowThreadProcessId(h)[1] not in processes for h in (owner,foreground)):return seq,None
        win32clipboard.OpenClipboard()
        try:
            if user.GetClipboardSequenceNumber()!=seq or user.GetClipboardOwner()!=owner:return seq,None
            if not win32clipboard.IsClipboardFormatAvailable(13):return seq,None
            text=win32clipboard.GetClipboardData(13)
        finally:win32clipboard.CloseClipboard()
        if isinstance(text,str) and 1<len(text)<=1000 and '\0' not in text:return seq,text
    except Exception:pass
    return seq,None
