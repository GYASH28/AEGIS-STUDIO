"""Initialize the Qt font source and verify it can paint distinct glyphs."""

import os
from pathlib import Path
import sys

from PySide6.QtGui import QColor, QFont, QImage, QPainter, QRawFont
from PySide6.QtWidgets import QApplication


def create_application(arguments):
    # Qt 6.8's Windows offscreen plugin uses FreeType and does not discover
    # installed Windows fonts through DirectWrite or the Windows font registry.
    if sys.platform == "win32" and os.environ.get("QT_QPA_PLATFORM") == "offscreen":
        system_root = os.environ.get("SystemRoot")
        if system_root:
            os.environ.setdefault("QT_QPA_FONTDIR", str(Path(system_root) / "Fonts"))
    app = QApplication(arguments)
    app.setApplicationName("AEGIS Studio")
    return app


def verify_text_rendering(font):
    """Reject absent glyphs and uniformly rendered fallback boxes."""
    probe = QFont(font)
    probe.setPixelSize(28)
    raw = QRawFont.fromFont(probe)
    letters = "AEGIS023"
    if not raw.isValid() or 0 in raw.glyphIndexesForString(letters):
        raise RuntimeError(f"Qt cannot resolve the AEGIS text glyphs for {font.family()}")

    samples = set()
    for glyph in letters:
        image = QImage(48, 48, QImage.Format.Format_RGB32)
        background = QColor("#0b1120")
        image.fill(background)
        painter = QPainter(image)
        painter.setPen(QColor("#edf0fa"))
        painter.setFont(probe)
        painter.drawText(4, 35, glyph)
        painter.end()
        if not any(image.pixel(x, y) != background.rgb() for x in range(48) for y in range(48)):
            raise RuntimeError(f"Qt did not paint {glyph!r} in {font.family()}")
        samples.add(bytes(image.constBits()))
    if len(samples) != len(letters):
        raise RuntimeError(f"Qt painted repeated glyph shapes in {font.family()}")
