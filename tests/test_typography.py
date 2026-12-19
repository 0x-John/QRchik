from PySide6.QtGui import QFontInfo,QFontMetricsF,QRawFont
from keylock.typography import load_fonts,font,UI_FAMILY,CODE_FAMILY,font_directory
from test_ui import app,window,seed_redesign

def test_bundled_inter_covers_cyrillic_and_real_weights(app):
    load_fonts()
    assert (font_directory()/"InterVariable.ttf").is_file()
    for role,weight in (("body",400),("button",500),("page",600)):
        resolved=QFontInfo(font(role))
        assert resolved.family()==UI_FAMILY and resolved.weight()==weight
        raw=QRawFont.fromFont(font(role))
        assert all(raw.supportsCharacter(ord(ch)) for ch in "Все записиИзбранныеРаботаФинансыЁёй0123456789")

def test_totp_digits_use_local_mono_without_width_jumps(window,app):
    seed_redesign(window);window.show();app.processEvents()
    code=window.cards[0].code.font();info=QFontInfo(code)
    assert info.family()==CODE_FAMILY and code.pixelSize()==28 and code.weight()==500
    from PySide6.QtGui import QFont
    assert code.featureValue(QFont.Tag('tnum'))==1
    assert code.featureValue(QFont.Tag('zero'))==0
    metrics=QFontMetricsF(code)
    assert abs(metrics.horizontalAdvance("111 111")-metrics.horizontalAdvance("888 888"))<.01
    assert 0<code.letterSpacing()<1.1
    assert QFontInfo(window.cards[0].title.font()).family()==UI_FAMILY
    assert window.cards[0].title.font().pixelSize()==16
    assert window.heading.font().pixelSize()==28 and window.heading.font().weight()==600

def test_typography_change_keeps_card_geometry(window,app):
    seed_redesign(window);window.resize(1440,900);window.show();app.processEvents()
    row=window.cards[0]
    assert row.height()==98 and window.sidebar.width()==250 and window.search.height()==42
    assert window.lock_card.width()==520
