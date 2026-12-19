# Third-party component

QCustomGlassFrame from Qt Custom Widgets 2.6.1, SPINN Design Code, https://customwidgets.org/. GPL-3.0-only. Source included as keylock/vendor/qcustomglassframe.py. Upstream adaptations: three QtPy imports use PySide6; the original paint stack is exposed as paintMaterial(target) so the integration can cache its output. Integration safeguards and caching live in keylock/glass.py. Changes dated 2026-10-23.

Wheel SHA-256: 72040903833695a73e048c121fd3e2dd3f877edecb2f570268af46328e426a93

## Runtime notices

Unmodified notices supplied by the pinned installed distributions and their project/source URLs are included in `licenses/INDEX.json` and the adjacent package directories. The runtime uses dynamically linked Qt / PySide6 6.12.0, with the local Russian `qtbase_ru.qm` translation copied from that same official PySide6 distribution. Qt source: https://code.qt.io/cgit/qt/qtbase.git/ and https://code.qt.io/cgit/qt/qttranslations.git/ (6.12.0); PySide source: https://code.qt.io/cgit/pyside/pyside-setup.git/ (6.12.0). Qt for Python offers LGPL-3.0-only OR GPL-2.0-only OR GPL-3.0-only; the commercial license notice supplied by the wheel does not indicate that Keylock holds a commercial Qt license. The GPL v3 text is also included as LICENSE. Application source and build instructions accompany this installer.

## Bundled fonts

Inter Variable, Rasmus Andersson / Inter Project: https://github.com/rsms/inter. JetBrains Mono Medium, JetBrains: https://github.com/JetBrains/JetBrainsMono. Both use SIL Open Font License 1.1 and are included unmodified. Their full copyright notices and licenses are in assets/fonts/LICENSE-Inter.txt and assets/fonts/LICENSE-JetBrainsMono.txt. Pinned official download URLs and SHA-256 hashes are in assets/fonts/MANIFEST.json. Fonts are loaded locally with QFontDatabase; no runtime network download or Windows font installation is used.
