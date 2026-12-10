"""Paint ledger time and decode recorded captures outside the GUI thread."""

import math

from PySide6.QtCore import QBuffer, QByteArray, QIODevice, QPointF, QRectF, QRunnable, Qt, Signal
from PySide6.QtGui import QColor, QImageReader, QPainter, QPen
from PySide6.QtWidgets import QWidget


TRACKS = (
    ("Run events", "#ae91f5"),
    ("App states", "#75d5c5"),
    ("Findings", "#f1829a"),
    ("Diagnostics", "#91a9f6"),
)
EVENT_TRACKS = {
    "observation": 1,
    "finding": 2,
    "verdict": 2,
    "heuristic": 3,
    "diagnostic": 3,
    "measurement": 3,
}
CAPTURE_LIMIT = 24 * 1024 * 1024


class CaptureDecode(QRunnable):
    def __init__(self, store, generation, digests, finished):
        super().__init__()
        self.store = store
        self.generation = generation
        self.digests = digests
        self.finished = finished

    def run(self):
        results = {}
        for digest in self.digests:
            try:
                source = QBuffer()
                source.setData(QByteArray(self.store.get(digest, max_bytes=CAPTURE_LIMIT)))
                source.open(QIODevice.OpenModeFlag.ReadOnly)
                reader = QImageReader(source, b"png")
                size = reader.size()
                if not size.isValid() or size.width() * size.height() > 24_000_000:
                    raise ValueError("Unreadable capture or image dimensions exceed the preview limit")
                image = reader.read()
                if image.isNull():
                    raise ValueError("Unreadable PNG")
                results[digest] = image
            except (OSError, ValueError) as exc:
                results[digest] = str(exc)
        self.finished.emit(self.generation, results)


class EventTracks(QWidget):
    """A pointer-selectable timeline with an equivalent native event list."""

    selected = Signal(int)
    LABEL = 102
    TOP = 22
    ROW = 22

    def __init__(self):
        super().__init__()
        self.setMinimumHeight(138)
        self.setAccessibleName("Recorded run timeline. Use the event list or slider for keyboard selection.")
        self.setToolTip("Click a time marker again to move through nearby events on the same track.")
        self.events = []
        self.positions = []
        self.current = -1
        self.filter = -1
        self.duration = 0
        self.uses_time = False

    def set_events(self, events):
        self.events = events
        self.current = -1
        stamps = [event.get("timestamp") for event in events]
        self.uses_time = bool(stamps) and all(
            isinstance(stamp, (int, float)) and math.isfinite(stamp) for stamp in stamps
        ) and all(a <= b for a, b in zip(stamps, stamps[1:]))
        self.duration = stamps[-1] - stamps[0] if self.uses_time else 0
        self.positions = ([(stamp - stamps[0]) / self.duration for stamp in stamps]
                          if self.duration > 0 else [i / max(1, len(events) - 1) for i in range(len(events))])
        self.update()

    def set_current(self, index):
        self.current = index
        self.update()

    def set_filter(self, index):
        self.filter = index - 1
        self.update()

    def points(self):
        width = max(1, self.width() - self.LABEL - 20)
        for index, (event, fraction) in enumerate(zip(self.events, self.positions)):
            track = EVENT_TRACKS.get(event["kind"], 0)
            if self.filter in (-1, track) or index == self.current:
                yield index, track, QPointF(self.LABEL + 5 + fraction * width, self.TOP + track * self.ROW + 11)

    def mousePressEvent(self, event):
        if event.button() != Qt.MouseButton.LeftButton:
            return super().mousePressEvent(event)
        pointer = event.position()
        points = [(index, track, point) for index, track, point in self.points()
                  if abs(pointer.y() - point.y()) < self.ROW / 2]
        if not points:
            return
        _, lane, nearest = min(points, key=lambda entry: abs(pointer.x() - entry[2].x()))
        if abs(pointer.x() - nearest.x()) > 9:
            return
        nearby = sorted(index for index, track, point in points
                        if track == lane and abs(point.x() - nearest.x()) <= 7)
        successor = next((index for index in nearby if index > self.current), nearby[0])
        self.selected.emit(successor if self.current in nearby else nearby[0])

    def paintEvent(self, event):
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.fillRect(self.rect(), QColor("#0c1221"))
        painter.setPen(QColor("#b0bad2"))
        label = "Ledger elapsed time" if self.uses_time else "Event sequence"
        painter.drawText(QRectF(8, 0, self.width() - 16, self.TOP),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, label)
        if self.events:
            last = f"{self.duration:.1f} s" if self.uses_time else f"{len(self.events)} events"
            painter.drawText(QRectF(8, 0, self.width() - 19, self.TOP),
                             Qt.AlignmentFlag.AlignRight | Qt.AlignmentFlag.AlignVCenter, last)
        for row, (name, color) in enumerate(TRACKS):
            y = self.TOP + row * self.ROW
            painter.fillRect(QRectF(1, y, self.width() - 2, self.ROW - 1), QColor("#151e33"))
            painter.setPen(QColor(color))
            painter.drawText(QRectF(8, y, self.LABEL - 10, self.ROW),
                             Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, name)
        for index, track, point in self.points():
            if index == self.current:
                painter.setPen(QPen(QColor("#bfa9ff"), 1))
                painter.drawLine(QPointF(point.x(), self.TOP), QPointF(point.x(), self.TOP + self.ROW * len(TRACKS)))
            painter.setPen(Qt.PenStyle.NoPen)
            painter.setBrush(QColor(TRACKS[track][1]))
            painter.drawRoundedRect(QRectF(point.x() - 3, point.y() - 6, 6, 12), 2, 2)
        painter.setPen(QColor("#a4abc5"))
        footer = "Network: unavailable" if self.events else "No recorded timeline"
        painter.drawText(QRectF(8, self.TOP + self.ROW * len(TRACKS), self.width() - 16, self.ROW),
                         Qt.AlignmentFlag.AlignLeft | Qt.AlignmentFlag.AlignVCenter, footer)
        painter.end()
