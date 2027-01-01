"""Render Windows icon sizes from the editable vector with the development venv."""
from pathlib import Path
import struct

from PySide6.QtCore import QBuffer, QIODevice
from PySide6.QtGui import QImage, QPainter
from PySide6.QtSvg import QSvgRenderer

source = Path(__file__).with_name('drop.svg')
svg = QSvgRenderer(str(source))
assert svg.isValid()
sizes = [16, 20, 24, 32, 40, 48, 64, 128, 256]
header = struct.pack('<HHH', 0, 1, len(sizes))
data = bytearray()
for size in sizes:
    image = QImage(size, size, QImage.Format_ARGB32)
    image.fill(0)
    painter = QPainter(image)
    svg.render(painter)
    painter.end()
    out = QBuffer()
    out.open(QIODevice.WriteOnly)
    assert image.save(out, 'PNG')
    header += struct.pack('<BBBBHHII', size % 256, size % 256, 0, 0, 1, 32,
                          out.size(), 6 + 16 * len(sizes) + len(data))
    data.extend(bytes(out.data()))
source.with_suffix('.ico').write_bytes(header + data)
