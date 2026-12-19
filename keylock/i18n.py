"""Local RU/EN messages. Language preference contains no vault or account data."""
from __future__ import annotations
import json
import re
import sys
from pathlib import Path
from .translations import EN

_language = 'ru'
_qt_translator = None
_patterns = []
for _source, _target in EN.items():
    if re.search(r'\{\d+\}', _source):
        _parts=re.split(r'(\{\d+\})',_source)
        _regex=''.join('(.+?)' if re.fullmatch(r'\{\d+\}',p) else re.escape(p) for p in _parts)
        _indices=[int(p[1:-1]) for p in _parts if re.fullmatch(r'\{\d+\}',p)]
        _patterns.append((re.compile(_regex, re.DOTALL),_target,_indices))

def get_language():return _language

def set_language(language):
    global _language, _qt_translator
    if language not in ('ru','en'):raise ValueError('Unsupported language')
    _language=language
    # Standard Qt edit menus and non-native dialogs follow the selected language.
    from PySide6.QtCore import QCoreApplication,QTranslator,QLocale
    QLocale.setDefault(QLocale('ru_RU' if language=='ru' else 'en_US'))
    app=QCoreApplication.instance()
    if app is not None:
        if _qt_translator is not None:app.removeTranslator(_qt_translator)
        _qt_translator=None
        if language=='ru':
            base=Path(sys._MEIPASS) if getattr(sys,'frozen',False) else Path(__file__).resolve().parents[1]
            translator=QTranslator(app)
            if translator.load(str(base/'assets/translations/qtbase_ru.qm')):
                app.installTranslator(translator);_qt_translator=translator

def tr(source,*args):
    """Translate explicit UI messages only; never call this on account/group names."""
    target=EN.get(source,source) if _language=='en' else source
    if not args and target==source and _language=='en':
        for pattern,template,indices in _patterns:
            match=pattern.fullmatch(source)
            if match:
                values={str(i):v for i,v in zip(indices,match.groups())}
                return re.sub(r'\{(\d+)\}',lambda m:values[m[1]],template)
    return target.format(*args) if args else target

def language_path(vault_path):return Path(str(vault_path)+'.language.json')

def load_language(vault_path):
    try:
        with language_path(vault_path).open('rb') as stream:data=stream.read(257)
        if len(data)>256:raise ValueError('Language file too large')
        payload=json.loads(data)
        if not isinstance(payload,dict) or set(payload)!={'language'}:raise ValueError('Invalid language file')
        set_language(payload['language'])
    except (OSError,ValueError,TypeError):set_language('ru')
    return get_language()

def save_language(vault_path,language):
    if language not in ('ru','en'):raise ValueError('Unsupported language')
    from .vault import atomic_write
    atomic_write(language_path(vault_path),json.dumps({'language':language}).encode('utf-8'))
    set_language(language)
