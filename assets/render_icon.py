"""Regenerate the Windows and PNG icons from the approved QRchik vector."""
from pathlib import Path
import struct
from PySide6.QtCore import Qt, QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

ROOT = Path(__file__).resolve().parent
SIZES = (16, 20, 24, 28, 32, 36, 38, 40, 44, 48, 56, 60, 64, 72, 80, 84,
         96, 112, 128, 144, 168, 192, 256)


def render(size):
    source = (ROOT / 'qrchik.svg').read_text(encoding='utf-8')
    if size <= 24:
        # Keep the eye and wing legible at notification-area sizes.
        source = source.replace('r="15"', 'r="18"').replace('r="4.3"', 'r="0"')
        source = source.replace('height="18" width="19"', 'height="20" width="21"')
    svg = QSvgRenderer(source.encode())
    if not svg.isValid():
        raise ValueError('Invalid icon SVG')
    image = QImage(size * 4, size * 4, QImage.Format.Format_ARGB32_Premultiplied)
    image.fill(Qt.GlobalColor.transparent)
    with QPainter(image) as painter:
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        svg.render(painter)
    return image.scaled(size, size, Qt.AspectRatioMode.KeepAspectRatio,
                        Qt.TransformationMode.SmoothTransformation)


def generate():
    data = bytearray()
    header = bytearray(struct.pack('<HHH', 0, 1, len(SIZES)))
    for size in SIZES:
        buffer = QBuffer()
        buffer.open(QIODevice.OpenModeFlag.WriteOnly)
        if not render(size).save(buffer, 'PNG'):
            raise OSError('Failed to encode icon')
        frame = bytes(buffer.data())
        header.extend(struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0,
                                  1, 32, len(frame), 6 + 16 * len(SIZES) + len(data)))
        data.extend(frame)
    (ROOT / 'keylock.ico').write_bytes(header + data)
    if not render(512).save(str(ROOT / 'keylock.png')):
        raise OSError('Failed to write PNG')


if __name__ == '__main__':
    generate()
