"""Keylock Glass: local semantic tokens shared by Qt styles and painters."""
from string import Template
from .typography import stylesheet,UI_FAMILY,CODE_FAMILY

TOKENS = {
    "canvas": "#080D18", "list": "#111B30", "raised": "#172540",
    "sidebar": "rgba(13,22,43,175)", "selected": "#233e70", "border": "#354764",
    "text": "#F4F7FF", "muted": "#B5C0D5", "dim": "#98A6BE", "disabled": "#69768e",
    "action": "#55C3FF", "action_bottom": "#386BFF", "on_action": "#ffffff",
    "button_start": "#176AC2", "button_end": "#3258DD",
    "success": "#87daba", "danger": "#f09ba8", "focus": "#69C5FF", "progress": "#69C5FF",
    "radius": 14, "sidebar_width": 250, "space_unit": 4, "control_height": 44, "motion_ms": 150,
    "font": UI_FAMILY, "mono": CODE_FAMILY,
}

STYLE = Template("""
* { font-family: ${font}; color: ${text}; }
QWidget { background: transparent; }
QMainWindow, QWidget#root, QWidget#chromeRoot { background: transparent; }
QWidget#lockCanvas { background: transparent; }
QDialog { background: transparent; }
QMessageBox { background: #1b2430; }
QFrame#sidebar, QFrame#modalShell, QFrame#setupCard, QFrame#settingsSection,
QFrame#accountRow, QFrame#summary, QFrame#toast { background: transparent; border: 0; }
QFrame#modalHeader { border: 0; }
QFrame#modalFooter { border-top: 1px solid rgba(255,255,255,18); }
QFrame#listPane { background: transparent; border: 0; }
QFrame#detailPane { background: transparent; }
QFrame#detailBar { border-bottom: 1px solid rgba(255,255,255,18); }
QLabel#brand { }
QLabel#heading, QLabel#modalTitle { }
QLabel#mainHeading { }
QLabel#hero { }
QLabel#service { }
QLabel#detailTitle { }
QLabel#muted { color: ${muted}; }
QLabel#small { color: ${dim}; }
QLabel#eyebrow { color: ${dim}; }
QLabel#accent { color: ${muted}; }
QLabel#error { color: ${danger}; }
QLabel#fieldLabel { color: ${muted}; }
QLabel#code { font-family: ${mono}; }
QLabel#largeCode { font-family: ${mono}; color: ${text}; }
QLabel#badge { color: ${success}; background: rgba(137,214,179,18); border: 1px solid rgba(137,214,179,40); border-radius: 9px; padding: 3px 8px; }
QLabel#avatar { }
QToolButton#visibilityToggle { border: 1px solid transparent; border-radius: 10px; padding: 0; background: transparent; }
QToolButton#visibilityToggle:hover { background: rgba(165,195,255,24); }
QToolButton#visibilityToggle:checked { background: rgba(65,148,255,37); }
QToolButton#visibilityToggle:checked:hover { background: rgba(65,148,255,52); }
QToolButton#visibilityToggle:pressed { background: rgba(65,148,255,70); }
QToolButton#visibilityToggle:focus { border-color: ${focus}; }
QLineEdit, QPlainTextEdit, QComboBox, QSpinBox {
 background: rgba(9,15,29,130);
 border: 1px solid rgba(170,200,255,65); border-radius: 13px; padding: 10px 13px;
 selection-background-color: #315999; min-height: 20px;
}
QLineEdit:hover, QPlainTextEdit:hover, QComboBox:hover, QSpinBox:hover { border-color: rgba(170,200,255,115); }
QLineEdit:focus, QPlainTextEdit:focus, QComboBox:focus, QSpinBox:focus { border-color: ${focus}; }
QLineEdit[invalid="true"], QPlainTextEdit[invalid="true"] { border-color: ${danger}; }
QLineEdit:disabled, QComboBox:disabled, QSpinBox:disabled { color: ${disabled}; border-color: rgba(255,255,255,18); }
QSpinBox { padding-right: 36px; }
QSpinBox QLineEdit { background: transparent; border: 0; padding: 0; }
QSpinBox::up-button { subcontrol-origin: border; subcontrol-position: top right; width: 31px; height: 21px; border: 0; background: transparent; }
QSpinBox::down-button { subcontrol-origin: border; subcontrol-position: bottom right; width: 31px; height: 21px; border: 0; background: transparent; }
QSpinBox::up-arrow, QSpinBox::down-arrow { image: none; width: 0; height: 0; }
QComboBox { padding-right: 36px; combobox-popup: 0; }
QComboBox#sortControl { padding: 6px 36px 6px 12px; min-height: 0px; }
QComboBox::drop-down { border: 0; width: 31px; }
QComboBox::down-arrow { image: none; width: 0; height: 0; }
QComboBox QAbstractItemView { background: transparent; border: 0; padding: 6px; outline: 0; }
QFrame#selectPopup { background: transparent; border: 0; }
QPushButton { background: transparent; border: 1px solid transparent; border-radius: 14px; padding: 10px 16px; min-height: 20px; }
QPushButton:focus { border-color: ${focus}; }
QPushButton#primary, QPushButton#filter:checked { color: ${on_action}; }
QPushButton:disabled, QPushButton#primary:disabled { color: ${disabled}; }
QPushButton[compact="true"] { padding: 6px 12px; min-height: 0px; }
QPushButton#quiet { text-align: left; color: ${muted}; }
QPushButton#quiet:hover { color: ${text}; }
QPushButton#iconButton, QPushButton#copyButton, QPushButton#favoriteButton { padding: 6px; min-height: 0; }
QPushButton#filter { padding: 7px 15px; min-height: 18px; }
QPushButton#danger { color: ${danger}; }
QPushButton#sourceButton { padding: 11px 12px; min-height: 22px; }
QPushButton#captionButton, QPushButton#captionClose { border: 0; background: transparent; padding: 0; min-height: 0; }
QLabel#settingsTitle { }
QLabel#shortcutKey { background: rgba(255,255,255,9); border: 1px solid rgba(255,255,255,26); border-radius: 6px; padding: 3px 7px; color: ${muted}; }
QCheckBox { color: ${muted}; spacing: 10px; min-height: 24px; padding: 2px 0; }
QCheckBox::indicator { width: 18px; height: 18px; }
QListWidget { background: transparent; border: none; outline: none; }
QListWidget#previewList { background: rgba(4,9,16,95); border: 1px solid rgba(255,255,255,24); border-radius: 12px; padding: 6px; }
QListWidget#previewList::item { padding: 9px 10px; color: ${muted}; border-radius: 7px; }
QListWidget#previewList::item:selected { background: rgba(255,255,255,19); color: ${text}; }
QScrollArea { border: 0; background: transparent; }
QScrollBar:vertical { background: transparent; width: 7px; margin: 3px 0; }
QScrollBar::handle:vertical { background: rgba(214,230,245,55); border-radius: 3px; min-height: 25px; }
QScrollBar::handle:vertical:hover { background: rgba(214,230,245,95); }
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical { height: 0; }
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical { background: transparent; }
QScrollBar:horizontal { background: transparent; height: 7px; }
QScrollBar::handle:horizontal { background: rgba(214,230,245,55); border-radius: 3px; min-width: 25px; }
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal { width: 0; }
QProgressBar { background: rgba(112,151,220,46); border: none; border-radius: 2px; }
QProgressBar::chunk { background: qlineargradient(x1:0,y1:0,x2:1,y2:0,stop:0 #9ae7ff,stop:1 #599aff); border-radius: 2px; }
QFrame#rule { background: rgba(255,255,255,18); border: 0; max-height: 1px; }
QFrame#securityPolicy { background: rgba(8,13,22,95); border: 1px solid rgba(155,180,215,24); border-radius: 12px; }
QWidget#statusBar { background: rgba(16,22,32,235); border-top: 1px solid rgba(155,180,215,18); border-bottom-left-radius: 23px; border-bottom-right-radius: 23px; }
QMenu { background: transparent; border: 0; border-radius: 14px; padding: 10px; }
QMenu::item { padding: 9px 14px 9px 42px; border: 1px solid transparent; border-radius: 8px; }
QMenu::item:selected { background: rgba(135,160,210,24); border-color: rgba(150,190,255,30); }
QMenu::item:disabled { color: ${disabled}; }
QMenu::separator { height: 1px; background: rgba(255,255,255,20); margin: 5px 8px; }
""").substitute(TOKENS)+"\n"+stylesheet()
