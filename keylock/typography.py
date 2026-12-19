"""Local font registration and the single source of typography roles (logical px)."""
from pathlib import Path
import sys
from PySide6.QtGui import QFont,QFontDatabase
from PySide6.QtWidgets import QApplication

UI_FAMILY="Inter Variable"
CODE_FAMILY=UI_FAMILY
TYPE={
    "body":(13,400),"bodyLarge":(14,400),"secondary":(12,400),"small":(11,400),
    "button":(13,500),"navigation":(13,500),"page":(28,600),"heading":(24,600),
    "hero":(25,600),"service":(16,600),"brand":(19,600),"eyebrow":(10,500),
    "code":(28,500),"avatar":(26,500),"countdown":(12,500),"settingsTitle":(13,500),
}

def font_directory():
    base=Path(sys._MEIPASS) if getattr(sys,"frozen",False) else Path(__file__).resolve().parents[1]
    return base/"assets/fonts"

def load_fonts():
    app=QApplication.instance()
    if app is None:raise RuntimeError("Create QApplication before loading fonts")
    if getattr(app,"_keylock_font_ids",None):return
    ids=[]
    for filename,family in (("InterVariable.ttf",UI_FAMILY),):
        identifier=QFontDatabase.addApplicationFont(str(font_directory()/filename))
        if identifier<0 or family not in QFontDatabase.applicationFontFamilies(identifier):
            raise RuntimeError("Cannot load bundled font: "+filename)
        ids.append(identifier)
    app._keylock_font_ids=ids
    app.setFont(font("body"))

def font(role="body",size=None):
    pixels,weight=TYPE[role]
    result=QFont(CODE_FAMILY if role=="code" else UI_FAMILY)
    result.setPixelSize(pixels if size is None else size);result.setWeight(QFont.Weight(weight))
    if role=="code":
        result.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing,.6)
        result.setFeature(QFont.Tag('tnum'),1)
        result.setFeature(QFont.Tag('zero'),0)
    return result

def css(role):
    size,weight=TYPE[role]
    family=CODE_FAMILY if role=="code" else UI_FAMILY
    return f'font-family:"{family}";font-size:{size}px;font-weight:{weight};'+('letter-spacing:0.6px;' if role=="code" else '')

def stylesheet():
    roles={
        '*':'body','QLabel#brand':'brand','QLabel#heading, QLabel#modalTitle, QLabel#detailTitle':'heading',
        'QLabel#mainHeading':'page','QLabel#hero':'hero','QLabel#service':'service',
        'QLabel#muted, QLabel#accent, QLabel#error, QLabel#fieldLabel':'secondary',
        'QLabel#small, QLabel#badge, QLabel#shortcutKey':'small','QLabel#eyebrow':'eyebrow',
        'QLabel#code, QLabel#largeCode':'code','QPushButton, QCheckBox':'button',
        'QLabel#settingsTitle':'settingsTitle','QLabel#lockDescription, QLineEdit[passwordField="true"]':'bodyLarge',
    }
    return '\n'.join(selector+' { '+css(role)+' }' for selector,role in roles.items())
