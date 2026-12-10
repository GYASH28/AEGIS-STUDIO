"""Native desktop workbench. All displayed run values come from the ledger."""
import json
import os
import sys
import threading
from pathlib import Path
from tempfile import TemporaryDirectory
from PySide6.QtCore import Qt, QThread, QThreadPool, Signal, Slot, QTimer, QSize, QPointF, QRectF, QUrl
from PySide6.QtGui import QPixmap, QFont, QPainter, QColor, QLinearGradient, QRadialGradient, QPen, QPainterPath, QBrush, QShortcut, QKeySequence, QIcon, QDesktopServices
from PySide6.QtWidgets import (QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QComboBox, QLineEdit, QSpinBox, QCheckBox, QBoxLayout, QTabWidget,
    QFileDialog, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter, QMessageBox,
    QScrollArea, QGridLayout, QProgressBar, QDialog, QListView, QGraphicsScene, QGraphicsView, QSlider, QSizePolicy, QInputDialog)
from .adb import Bridge, inspect_apk, doctor
from .engine import RunSpec, execute
from .evidence_view import CaptureDecode, EventTracks, TRACKS
from .store import Store
from .bundle import export_bundle, verify_bundle
from .investigation import reproduction_plan, inspect_git
from .visual import compare_png
from .replay import replay
from .security import audit
from .repair import verify_candidate,check_patch
from .flows import load_flow
from .external import capture_perfetto,export_trace,import_junit
from .baselines import Baselines
from .snapshots import snapshot_campaign
from .typography import create_application, verify_text_rendering
from .launchpad import Atmosphere, BrandMark, EvidenceChart, ReadinessRing, font
from datetime import datetime

STYLE = """
QWidget { background: #0b1120; color: #edf0fa; font-family: 'Segoe UI'; font-size: 13px; }
QWidget#transparent { background:transparent; }
QFrame#glass { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 rgba(39,42,72,220),stop:0.5 rgba(19,29,48,240),stop:1 rgba(23,30,49,235)); border:1px solid #44465e; border-radius:12px; }
QFrame#glassSoft { background:rgba(24,34,54,224); border:1px solid #39455c; border-radius:9px; }
QLabel#display { color:#f8f6ff; font-family:Georgia; font-size:45px; font-weight:500; }
QLabel#displaySmall { color:#f8f6ff; font-family:Georgia; font-size:29px; font-weight:500; }
QLabel#homeMetric { font-family:Georgia; font-size:29px; color:#f7f4ff; }
QLabel#homeEyebrow { color:#c4cce2; font-size:11px; font-weight:600; letter-spacing:2px; }
QLabel#homeMeta { color:#b4bed1; font-size:11px; }
QPushButton#quiet { background:rgba(30,40,63,205); border:1px solid #424b65; border-radius:8px; padding:8px 11px; }
QPushButton#quiet:hover { background:#333958; border-color:#a28ddd; }
QWidget#atmosphere QPushButton#quiet { padding:6px 9px; }
QWidget#atmosphere QPushButton#feature { background:rgba(27,35,57,218); border:1px solid #555879;
    border-radius:9px; padding:6px 10px; font-size:12px; }
QWidget#atmosphere QPushButton#feature:hover,QWidget#atmosphere QPushButton#feature:focus {
    background:#332b53; border-color:#bba5fc; }
QWidget#atmosphere QLabel#homeMeta { font-size:12px; }
QWidget#evidenceTheater { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #10182c,stop:1 #0a0f1c); }
QFrame#evidencePanel { background:#131b2e; border:1px solid #3b4362; border-radius:9px; }
QLabel#evidenceHeading { color:#f3efff; font-size:16px; font-weight:600; }
QLabel#eventTitle { color:#f4f1ff; font-size:22px; font-weight:600; }
QWidget#evidenceTheater QPushButton { padding:5px 9px; }
QWidget#evidenceTheater QLineEdit,QWidget#evidenceTheater QComboBox { padding:5px 8px; }
QTabWidget::pane { background:#0e1628; border:1px solid #394365; }
QTabBar::tab { background:#1d253c; padding:7px 11px; color:#c6cde5; }
QTabBar::tab:selected { background:#433465; color:#fff; }
QTabBar::tab:focus { border:1px solid #ad98f6; }
QListWidget#recentRuns { background:transparent; border:none; padding:0; }
QListWidget#recentRuns::item { padding:2px; border-bottom:1px solid #303a50; }
QListWidget#recentRuns::item:selected { background:#352a58; }
QMainWindow { background: #0c1020; }
QFrame#rail { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #090e19,stop:.75 #10172b,stop:1 #19172f); border-right:1px solid #34394e; }
QFrame#panel { background:#141a2b; border:1px solid #2c3248; border-radius:12px; }
QLabel#capture { background:#090d17; border:1px solid #242b40; border-radius:8px; }
QScrollBar:vertical { background:#101422; width:8px; margin:0; }
QScrollBar::handle:vertical { background:#414760; border-radius:4px; min-height:28px; }
QScrollBar::add-line:vertical,QScrollBar::sub-line:vertical { height:0; }
QSlider::groove:horizontal { height:4px; background:#343952; border-radius:2px; }
QSlider::handle:horizontal { background:#b29aff; width:13px; margin:-5px 0; border-radius:6px; }
QLabel { background:transparent; }
QLabel#muted { color:#a4abc5; font-size:12px; }
QLabel#eyebrow { color:#a99aff; font-size:11px; font-weight:600; }
QLabel#title { font-size:27px; font-weight:600; }
QLabel#metric { font-size:34px; font-weight:600; }
QLabel#section { font-size:17px; font-weight:600; }
QLabel#positive { color:#6be0cf; font-weight:600; }
QLabel#caution { color:#f3c17d; font-weight:600; }
QFrame#divider { background:#2a3047; max-height:1px; }
QGraphicsView { background:#0d1220; border:1px solid #30364d; border-radius:9px; }
QPushButton { background:#20263b; border:1px solid #343b56; border-radius:7px; padding:10px 13px; text-align:left; }
QPushButton:hover { background:#303951; border-color:#8270dd; }
QPushButton:focus { border:2px solid #ab9cff; }
QPushButton:disabled { background:#161b2b; color:#707990; border-color:#252b3d; }
QPushButton#primary { background:#7149e8; border:1px solid #a087ff; color:#fff; font-weight:600; }
QPushButton#primary:hover { background:#8463ed; }
QPushButton#primary:disabled { background:#191d30; color:#777f96; border-color:#2e354d; }
QListWidget#recordedEvents { padding:2px; }
QListWidget#recordedEvents::item { padding:4px 9px; }

QPushButton#nav { background:transparent; border:1px solid transparent; color:#bfc5dc; }
QPushButton#nav:hover { background:#1d243a; }
QPushButton#nav:checked { background:qlineargradient(x1:0,y1:0,x2:1,y2:1,stop:0 #5841a0,stop:1 #30294f); border:1px solid #8d79c1; color:#fff; }
QLineEdit,QComboBox,QSpinBox,QPlainTextEdit,QListWidget { background:#101626; border:1px solid #343b54; border-radius:7px; padding:8px; selection-background-color:#6246c7; }
QLineEdit:focus,QComboBox:focus,QSpinBox:focus,QListWidget:focus { border:2px solid #ab9cff; }
QListWidget::item { padding:9px; border-radius:5px; }
QListWidget::item:selected { background:#3b3068; color:white; }
QCheckBox { spacing:8px; background:transparent; }
QSplitter::handle { background:#252b40; width:4px; height:4px; }
QScrollArea { border:none; }
QProgressBar { background:#22283b; border:0; border-radius:4px; height:6px; color:transparent; }
QProgressBar::chunk { background:#8d70ff; border-radius:4px; }
QToolTip { background:#22283b; color:#fff; padding:5px; border:1px solid #555; }
"""

def label(text="", name=None):
    w=QLabel(text)
    w.setTextFormat(Qt.TextFormat.PlainText)
    w.setWordWrap(True)
    if name: w.setObjectName(name)
    return w

class LaunchpadScroll(QScrollArea):
    def resizeEvent(self, event):
        super().resizeEvent(event)
        home = self.widget()
        if home is None:
            return
        narrow = self.viewport().width() < 1150
        home.layout().setDirection(QBoxLayout.Direction.TopToBottom if narrow else QBoxLayout.Direction.LeftToRight)
        home.setMinimumHeight(1340 if narrow else 0)


class CaptureViewport(QLabel):
    def __init__(self,text):
        super().__init__(text);self.original=None
        self.setObjectName("capture");self.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.setWordWrap(True);self.setMinimumSize(140,120)
        self.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Ignored)
        self.setAccessibleName(text)
    def set_capture(self,image):
        self.original=image
        self.rescale()
    def rescale(self):
        if self.original is not None:
            super().setPixmap(self.original.scaled(max(1,self.width()-20),max(1,self.height()-20),
                Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
    def clear(self):
        self.original=None;super().clear()
    def resizeEvent(self,event):
        super().resizeEvent(event);self.rescale()

class DeviceReplayViewport(CaptureViewport):
    def rescale(self):
        # Paint the device frame and original capture in one pass at the current DPI.
        self.update()

    def paintEvent(self, event):
        if self.original is None:
            super().paintEvent(event)
            return
        painter = QPainter(self)
        painter.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        bounds = QRectF(self.rect())
        painter.fillRect(bounds, QColor("#090e1b"))
        light = QRadialGradient(bounds.center(), bounds.width() * .56)
        light.setColorAt(0, QColor("#382a58"))
        light.setColorAt(1, QColor(9, 14, 27, 0))
        painter.fillRect(bounds, light)
        available = QSize(max(1, self.width() - 32), max(1, self.height() - 32))
        size = self.original.size().scaled(available, Qt.AspectRatioMode.KeepAspectRatio)
        screen = QRectF((self.width() - size.width()) / 2, (self.height() - size.height()) / 2,
                        size.width(), size.height())
        frame = screen.adjusted(-7, -7, 7, 7)
        stroke = QLinearGradient(frame.topLeft(), frame.bottomRight())
        stroke.setColorAt(0, QColor("#8791bd"))
        stroke.setColorAt(.45, QColor("#9f75e6"))
        stroke.setColorAt(1, QColor("#4a5b7c"))
        painter.setPen(QPen(QBrush(stroke), 1.7))
        painter.setBrush(QColor("#090a13"))
        painter.drawRoundedRect(frame, 12, 12)
        painter.drawPixmap(screen, self.original, QRectF(self.original.rect()))
        painter.end()


class RunHistoryStrip(QWidget):
    def __init__(self):
        super().__init__();self.runs=[];self.setMinimumHeight(85)
    def set_runs(self,runs):
        self.runs=list(reversed(runs[:24]));self.setAccessibleName("Recent campaign outcomes: "+", ".join(r["state"] for r in self.runs));self.update()
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height()
        p.fillRect(self.rect(),QColor("#101626"))
        p.setPen(QColor("#a4abc5"));p.setFont(QFont("Segoe UI",9));p.drawText(10,17,"RECENT CAMPAIGN OUTCOMES")
        colors={"observed":"#64caba","failed":"#f08096","running":"#a38af8"}
        if self.runs:
            bw=min(26,max(2,(w-22)/len(self.runs)-4))
            for i,r in enumerate(self.runs):
                x=11+i*(bw+4);p.setBrush(QColor(colors.get(r["state"],"#c6a171")));p.setPen(Qt.PenStyle.NoPen)
                p.drawRoundedRect(QRectF(x,32,bw,30),4,4)
            p.setPen(QColor("#a4abc5"));p.drawText(10,h-7,"Oldest → newest / teal observed · coral failed · amber unresolved")
        else:p.drawText(10,49,"No recorded campaigns")
        p.end()

def panel(title=None):
    f=QFrame();f.setObjectName("panel")
    l=QVBoxLayout(f);l.setContentsMargins(18,16,18,16);l.setSpacing(12)
    if title: l.addWidget(label(title,"section"))
    return f,l

def button(text, callback, primary=False):
    b=QPushButton(text)
    if primary:b.setObjectName("primary")
    b.clicked.connect(callback)
    return b

class Worker(QThread):
    event=Signal(object)
    result=Signal(object)
    error=Signal(str)
    def __init__(self, task):
        super().__init__();self.task=task;self.cancel=threading.Event()
    def run(self):
        try:self.result.emit(self.task(self.cancel,self.event.emit))
        except Exception as exc:self.error.emit(str(exc))

def nav_icon(index):
    pix=QPixmap(20,20);pix.fill(Qt.GlobalColor.transparent)
    p=QPainter(pix);p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.setPen(QPen(QColor("#a9accf"),1.45,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
    if index==0:
        p.drawRoundedRect(3,3,6,6,1,1);p.drawRoundedRect(11,3,6,6,1,1)
        p.drawRoundedRect(3,11,6,6,1,1);p.drawRoundedRect(11,11,6,6,1,1)
    elif index==1:
        for y,x in [(5,7),(10,13),(15,9)]:
            p.drawLine(3,y,17,y);p.setBrush(QColor("#141a2b"));p.drawEllipse(QPointF(x,y),2,2)
    elif index in (2,7):
        p.drawRoundedRect(5,2,10,16,2,2);p.drawLine(8,15,12,15)
    elif index==3:
        p.drawRoundedRect(2,4,16,12,2,2);p.drawLine(5,8,15,8);p.drawLine(5,12,11,12)
    elif index==4:
        p.drawLine(5,5,15,5);p.drawLine(5,5,10,15);p.drawLine(15,5,10,15)
        for x,y in [(5,5),(15,5),(10,15)]:p.setBrush(QColor("#141a2b"));p.drawEllipse(QPointF(x,y),2.7,2.7)
    elif index in (5,8):
        path=QPainterPath(QPointF(10,2));path.lineTo(17,5);path.lineTo(16,12);path.lineTo(10,18);path.lineTo(4,12);path.lineTo(3,5);path.closeSubpath();p.drawPath(path)
        p.drawLine(7,10,9,12);p.drawLine(9,12,13,8)
    else:
        p.drawRoundedRect(3,4,14,13,2,2);p.drawLine(7,8,13,8);p.drawLine(7,12,13,12)
    p.end()
    return QIcon(pix)

class Banner(QWidget):
    """Original vector illustration, not an image of the reference interface."""
    def __init__(self):
        super().__init__();self.setMinimumHeight(232)
        self.setAccessibleName("AEGIS: Engineering certainty. Android quality command center.")
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height()
        clip=QPainterPath();clip.addRoundedRect(QRectF(0,0,w,h),12,12);p.setClipPath(clip)
        base=QLinearGradient(0,0,w,h);base.setColorAt(0,QColor("#11172a"));base.setColorAt(.57,QColor("#202041"));base.setColorAt(1,QColor("#3e355d"))
        p.fillRect(self.rect(),base)
        # Layered landscape silhouettes; all shapes are generated from vector geometry.
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(QColor("#bd8bde"));p.setOpacity(.23)
        p.drawEllipse(QRectF(w*.74,-h*.33,h*.94,h*.94));p.setOpacity(1)
        layers=[("#655180",[(.39,1),(.57,.58),(.63,.48),(.68,.60),(.79,.20),(.87,.43),(.94,.30),(1,.51),(1,1)]),
                ("#363656",[(.30,1),(.50,.76),(.59,.59),(.65,.69),(.77,.42),(.81,.51),(.90,.24),(1,.61),(1,1)]),
                ("#1c2945",[(.37,1),(.57,.81),(.68,.64),(.73,.73),(.85,.51),(.90,.61),(1,.44),(1,1)]),
                ("#131c31",[(.37,1),(.56,.89),(.69,.77),(.80,.83),(.92,.68),(1,.77),(1,1)])]
        for color,pts in layers:
            path=QPainterPath(QPointF(pts[0][0]*w,pts[0][1]*h))
            for x,y in pts[1:]:path.lineTo(x*w,y*h)
            path.closeSubpath();p.fillPath(path,QColor(color))
        ridge=QPainterPath(QPointF(w*.65,h*.69));ridge.lineTo(w*.77,h*.42);ridge.lineTo(w*.81,h*.51);ridge.lineTo(w*.90,h*.24);ridge.lineTo(w*.94,h*.40)
        p.setPen(QPen(QColor(224,165,227,125),1.3));p.drawPath(ridge)
        veil=QLinearGradient(0,0,w,0);veil.setColorAt(0,QColor("#11172a"));veil.setColorAt(.48,QColor(17,23,42,235));veil.setColorAt(.80,QColor(17,23,42,0))
        p.fillRect(self.rect(),veil)
        p.setPen(QColor("#c2b5ff"));p.setFont(QFont("Segoe UI",9,QFont.Weight.DemiBold))
        p.drawText(24,34,"A E G I S   /   P R O J E C T   L A U N C H P A D")
        p.setPen(QColor("#f5f1ff"));p.setFont(QFont("Georgia",25 if w>=620 else 20))
        p.drawText(24,83,"Your Android quality")
        p.drawText(24,122,"command center.")
        p.setPen(QColor("#c5cde0"));p.setFont(QFont("Segoe UI",10))
        p.drawText(24,156,"Observe real behavior. Investigate with evidence.")
        p.drawText(24,177,"Ship only what has been verified.")
        p.setPen(QColor("#6be0cf"));p.drawText(24,208,"LOCAL LABORATORY  /  EARLY ACCESS")

class GateDial(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(132)
        self.setAccessibleName("Release not certified. Required verification lanes are not complete.")
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        size=min(120,self.height()-10,self.width()-12);x=(self.width()-size)/2;y=5
        rect=QRectF(x,y,size,size)
        for i in range(5):
            p.setPen(QPen(QColor("#4b4568"),7,Qt.PenStyle.SolidLine,Qt.PenCapStyle.RoundCap))
            p.drawArc(rect.adjusted(7,7,-7,-7),(220-i*52)*16, -41*16)
        p.setPen(QColor("#f0e5ff"));p.setFont(QFont("Segoe UI",23,QFont.Weight.DemiBold))
        p.drawText(rect,Qt.AlignmentFlag.AlignCenter,"—")
        p.setFont(QFont("Segoe UI",9));p.setPen(QColor("#c9bedc"))
        p.drawText(QRectF(x,y+size*.60,size,size*.3),Qt.AlignmentFlag.AlignCenter,"Unverified")
        p.end()

class StateCanvas(QGraphicsView):
    """Observed transitions with an equivalent native path list."""

    state_chosen = Signal(str)

    def __init__(self, columns=4):
        self.graph_scene = QGraphicsScene()
        super().__init__(self.graph_scene)
        self.columns = columns
        self.nodes = {}
        self.setRenderHint(QPainter.RenderHint.Antialiasing)
        self.setAccessibleName("Observed transition graph. The path list contains equivalent selections.")
        self.setMinimumHeight(100)
        self.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)

    def set_states(self, states):
        scene = self.graph_scene
        self.nodes.clear()
        scene.clear()
        if not states:
            text = scene.addText("No observed states")
            text.setDefaultTextColor(QColor("#a4abc5"))
            text.setPos(16, 12)
            scene.setSceneRect(0, 0, 158, 54)
            return
        unique = list(dict.fromkeys(states))
        positions = {state: (18 + i % self.columns * 132, 21 + i // self.columns * 84)
                     for i, state in enumerate(unique)}
        edge = QPen(QColor("#9e84db"), 1.5)
        for previous, current in dict.fromkeys(zip(states, states[1:])):
            x, y = positions[previous]
            xx, yy = positions[current]
            if previous == current:
                scene.addEllipse(x + 74, y - 8, 32, 26, edge)
                continue
            path = QPainterPath(QPointF(x + 50, y + 19))
            path.cubicTo(x + 50, (y + yy) / 2 + 19, xx + 50, (y + yy) / 2 + 19, xx + 50, yy + 19)
            scene.addPath(path, edge)
        for index, state in enumerate(unique):
            x, y = positions[state]
            box = scene.addRect(x, y, 105, 42, QPen(QColor("#7862b8"), 1.3), QBrush(QColor("#211e39")))
            self.nodes[state] = box
            text = scene.addText(f"State {index + 1}\n{state[:8]}")
            text.setDefaultTextColor(QColor("#efebff"))
            text.setPos(x + 8, y)
            for target in (box, text):
                target.setData(0, state)
        scene.setSceneRect(scene.itemsBoundingRect().adjusted(-16, -16, 16, 16))

    def highlight(self, active):
        for state, node in self.nodes.items():
            node.setPen(QPen(QColor("#d6beff" if state == active else "#7862b8"), 1.8 if state == active else 1.2))
            node.setBrush(QColor("#45346c" if state == active else "#211e39"))

    def fit(self):
        self.resetTransform()
        if self.sceneRect().width() > self.viewport().width() or self.sceneRect().height() > self.viewport().height():
            self.fitInView(self.sceneRect(), Qt.AspectRatioMode.KeepAspectRatio)

    def mousePressEvent(self, event):
        item = self.itemAt(event.position().toPoint())
        if event.button() == Qt.MouseButton.LeftButton and item and item.data(0):
            self.state_chosen.emit(item.data(0))
            return
        super().mousePressEvent(event)


class Studio(QMainWindow):
    captures_decoded = Signal(int, object)

    def __init__(self, root=None):
        super().__init__()
        self.store=Store(root or Path.home()/".aegis")
        self.bridge=Bridge();self.worker=None;self.selected_run=None;self.observations=[];self.completion=None
        self.capture_pool = QThreadPool(self)
        self.capture_pool.setMaxThreadCount(1)
        self.capture_generation = 0
        self.capture_targets = {}
        self.captures_decoded.connect(self.apply_capture_previews)
        self.setWindowTitle("AEGIS Studio — Android Quality Intelligence")
        self.resize(1672,941);self.setMinimumSize(1120,690)
        self.setStyleSheet(STYLE)
        outer=QWidget();self.setCentralWidget(outer)
        layout=QHBoxLayout(outer);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        rail=QFrame();rail.setObjectName("rail");rail.setFixedWidth(238)
        r=QVBoxLayout(rail);r.setContentsMargins(11,12,11,12);r.setSpacing(7)
        brandrow=QHBoxLayout();brandrow.setContentsMargins(10,0,0,0);brandrow.addWidget(BrandMark())
        brandcol=QVBoxLayout();brandcol.setSpacing(1);brandcol.addWidget(label("AEGIS Studio","section"));brandcol.addWidget(label("Android Quality Intelligence","homeMeta"));brandrow.addLayout(brandcol,1);r.addLayout(brandrow);r.addSpacing(8)
        self.nav={};self.stack=QStackedWidget()
        nav_scroll=QScrollArea();nav_scroll.setWidgetResizable(True)
        nav_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        nav_content=QWidget();nav_content.setObjectName("transparent");nav_scroll.setStyleSheet("QScrollArea{background:transparent;border:0;}");nl=QVBoxLayout(nav_content);nl.setContentsMargins(0,0,0,0);nl.setSpacing(3)
        names=["Launchpad","Release Cockpit","Run Builder","Live Laboratory","Application Universe","Evidence Theater",
               "Visual Atelier","Motion Microscope","Contract Studio","Defect Inbox","Reproduction Studio",
               "Repair Review","Device Lab","Rulebook","Settings"]
        icon_order=[0,8,1,2,4,3,5,6,5,6,4,6,7,6,1]
        for index,name in enumerate(names):
            b=button(name,lambda _,n=name:self.go(n));b.setObjectName("nav");b.setCheckable(True)
            b.setStyleSheet("padding:9px 13px;font-size:13px;");b.setMinimumHeight(37);b.setIcon(nav_icon(icon_order[index]));b.setIconSize(QSize(19,19))
            self.nav[name]=b;nl.addWidget(b)
        nl.addStretch();nav_scroll.setWidget(nav_content);r.addWidget(nav_scroll,1)
        engine=QFrame();engine.setObjectName("glassSoft");el=QVBoxLayout(engine);el.setContentsMargins(12,10,12,10);el.setSpacing(5)
        el.addWidget(label("Execution engine","section"));self.engine_state=label("No active campaign","muted");el.addWidget(self.engine_state)
        el.addWidget(label("Local workspace  ·  v0.1 alpha","homeMeta"));r.addWidget(engine)
        layout.addWidget(rail)
        content=QWidget();c=QVBoxLayout(content);c.setContentsMargins(0,0,0,0);c.setSpacing(0)
        header=QFrame();header.setStyleSheet("QFrame{background:#101728;border-bottom:1px solid #323a51;}");top=QHBoxLayout(header);top.setContentsMargins(20,10,18,10);top.setSpacing(10)
        search=button("⌕  Search workspaces, runs…   Ctrl+K",self.command_palette);search.setObjectName("quiet");search.setMinimumWidth(278);top.addWidget(search);top.addStretch()
        self.global_run=QComboBox();self.global_run.setMinimumWidth(160);self.global_run.setMaximumWidth(280);self.global_run.setAccessibleName("Selected campaign for all workspaces");self.global_run.currentIndexChanged.connect(self.global_run_changed);top.addWidget(self.global_run)
        top.addWidget(button("Refresh",self.refresh));top.addWidget(button("New campaign",lambda:self.go("Run Builder"),True));top.addWidget(button("Settings",lambda:self.go("Settings")));c.addWidget(header)
        c.addWidget(self.stack,1);layout.addWidget(content,1)
        self.pages={}
        self.build_home();self.build_builder();self.build_live();self.build_evidence()
        self.build_graph();self.build_contracts();self.build_defects();self.build_devices();self.build_release()
        self.build_visual();self.build_motion();self.build_reproduction();self.build_repair();self.build_rules();self.build_settings()
        self.go("Launchpad");self.refresh()
        shortcut=QShortcut(QKeySequence("Ctrl+K"),self);shortcut.activated.connect(self.command_palette);self.command_shortcut=shortcut

    def command_palette(self):
        d=QDialog(self);d.setWindowTitle("AEGIS / Open workspace");d.resize(480,420)
        l=QVBoxLayout(d);q=QLineEdit();q.setPlaceholderText("Type a workspace name…");l.addWidget(q)
        items=QListWidget();l.addWidget(items,1)
        def populate(text):
            items.clear()
            for name in self.pages:
                if text.casefold() in name.casefold():items.addItem(name)
            if items.count():items.setCurrentRow(0)
        def launch():
            if items.currentItem():self.go(items.currentItem().text());d.accept()
        q.textChanged.connect(populate);q.returnPressed.connect(launch);items.itemDoubleClicked.connect(lambda _:launch())
        l.addWidget(button("Open selected workspace",launch,True));populate("");q.setFocus();d.exec()

    def page(self,name,subtitle):
        w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(20,18,20,18);l.setSpacing(14)
        l.addWidget(label(name,"title"));l.addWidget(label(subtitle,"muted"))
        self.pages[name]=self.stack.addWidget(w)
        return l

    def go(self,name):
        if hasattr(self,"play_timer") and name!="Evidence Theater":self.stop_playback()
        self.stack.setCurrentIndex(self.pages[name])
        for n,b in self.nav.items():b.setChecked(n==name)
        if name=="Evidence Theater" or name=="Application Universe":self.load_selected()
        if name=="Release Cockpit":self.update_release()
        if name in ("Contract Studio","Defect Inbox","Visual Atelier","Motion Microscope","Reproduction Studio"):self.load_selected()
        if name=="Rulebook":self.refresh_rules()

    def build_home(self):
        scroll = LaunchpadScroll()
        scroll.setWidgetResizable(True)
        scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        home = Atmosphere()
        self.launchpad_surface = home
        self.launchpad_scroll = scroll
        scroll.setWidget(home)
        self.pages["Launchpad"] = self.stack.addWidget(scroll)
        columns = QBoxLayout(QBoxLayout.Direction.LeftToRight, home)
        columns.setContentsMargins(17, 10, 17, 11)
        columns.setSpacing(13)

        def glass(title=None,soft=False):
            p=QFrame();p.setObjectName("glassSoft" if soft else "glass")
            l=QVBoxLayout(p);l.setContentsMargins(13,11,13,11);l.setSpacing(7)
            if title:l.addWidget(label(title,"section"))
            return p,l
        def quick(text,action):
            b=button(text,lambda:self.go(action));b.setObjectName("quiet");return b
        def line():
            f=QFrame();f.setObjectName("divider");f.setFixedHeight(1);return f
        left=QWidget();left.setObjectName("transparent");ll=QVBoxLayout(left);ll.setContentsMargins(0,0,0,0);ll.setSpacing(10)
        hero=QWidget();hero.setObjectName("transparent");hl=QVBoxLayout(hero);hl.setContentsMargins(10,9,0,0);hl.setSpacing(6)
        hl.addWidget(label("P R O J E C T   L A U N C H P A D","homeEyebrow"))
        heading=label("Your Android Quality\nCommand Center","display");hl.addWidget(heading)
        sub=label("Test Android apps and review the evidence behind each run.","muted");sub.setStyleSheet("font-size:14px;color:#c3cbe0;");hl.addWidget(sub)
        hl.addStretch()
        features=QHBoxLayout();features.setSpacing(10)
        for text, target, icon in [
            ("Full-Spectrum Testing\nFunctional · UI · Performance", "Run Builder", 1),
            ("Guided Exploration\nObserved screens and actions", "Application Universe", 4),
            ("Evidence-Backed Releases\nInspect release requirements", "Release Cockpit", 8),
        ]:
            feature = button(text, lambda _, page=target: self.go(page))
            feature.setObjectName("feature")
            feature.setIcon(nav_icon(icon))
            feature.setIconSize(QSize(24, 24))
            feature.setMinimumHeight(53)
            features.addWidget(feature, 1)
        hl.addLayout(features)
        hero.setMinimumHeight(221)
        ll.addWidget(hero, 28)
        project, pl = glass()
        top = QHBoxLayout()
        mark = QLabel()
        mark.setPixmap(nav_icon(7).pixmap(24, 24))
        mark.setAlignment(Qt.AlignmentFlag.AlignCenter)
        mark.setFixedSize(40, 40)
        mark.setStyleSheet("background:#245752;border:1px solid #39817e;border-radius:9px;")
        top.addWidget(mark)
        projectcol=QVBoxLayout();projectcol.setSpacing(2);self.home_project=label("No project selected","section");self.home_project_meta=label("Choose an APK or a recorded campaign","homeMeta");projectcol.addWidget(self.home_project);projectcol.addWidget(self.home_project_meta);top.addLayout(projectcol,1)
        top.addWidget(quick("Device Lab","Device Lab"));top.addWidget(quick("Test profiles","Run Builder"));pl.addLayout(top);pl.addWidget(line())
        row=QHBoxLayout();row.setSpacing(10)
        latest=QVBoxLayout();latest.setSpacing(3);latest.addWidget(label("Latest run","homeMeta"));self.home_latest=label("—","homeMetric");latest.addWidget(self.home_latest);self.home_latest_status=label("No recorded runs","homeMeta");latest.addWidget(self.home_latest_status);row.addLayout(latest,2)
        self.metrics=[]
        for title in ("Campaigns","Observed","Failed","Unresolved"):
            col=QVBoxLayout();col.setSpacing(4);col.addWidget(label(title,"homeMeta"));v=label("0","homeMetric");col.addWidget(v);self.metrics.append(v);row.addLayout(col,1)
        pl.addLayout(row);project.setMinimumHeight(142);ll.addWidget(project,19)
        graphs=QHBoxLayout();graphs.setSpacing(10)
        a,al=glass("Observation Trend");al.addWidget(label("Captured observations · last 14 campaigns","homeMeta"));self.observation_chart=EvidenceChart("observations");al.addWidget(self.observation_chart,1);self.home_obs_note=label("No measurements yet","homeMeta");al.addWidget(self.home_obs_note)
        b,bl=glass("Defect Trend by Severity");bl.addWidget(label("Recorded findings · critical / high / medium / low","homeMeta"));self.defect_chart=EvidenceChart("defects");bl.addWidget(self.defect_chart,1);self.home_defect_note=label("No recorded findings","homeMeta");bl.addWidget(self.home_defect_note)
        graphs.addWidget(a,1);graphs.addWidget(b,1);ll.addLayout(graphs,25)
        recent,rl=glass();rh=QHBoxLayout();rh.addWidget(label("Recent Runs","section"),1);self.open_btn=button("Open evidence  →",self.open_history);self.open_btn.setObjectName("quiet");rh.addWidget(self.open_btn);rl.addLayout(rh)
        headings=QHBoxLayout();headings.setContentsMargins(5,0,5,0)
        for name,stretch in [("Run",2),("Package",4),("Device",3),("Result",2)]:
            headings.addWidget(label(name,"homeMeta"),stretch)
        rl.addLayout(headings)
        self.history_empty=label("No runs yet. Configure a campaign to record real evidence.","homeMeta");rl.addWidget(self.history_empty)
        self.history=QListWidget();self.history.setObjectName("recentRuns");self.history.itemDoubleClicked.connect(self.open_history);self.history.itemActivated.connect(self.open_history);self.history.setMinimumHeight(50);self.history.setMaximumHeight(108);rl.addWidget(self.history);rl.addStretch(1)
        recent.setMinimumHeight(140);ll.addWidget(recent,23)
        columns.addWidget(left,60)
        right,r=glass();r.setContentsMargins(16,13,16,12);r.setSpacing(8)
        r.addWidget(label("R E L E A S E   C O C K P I T","homeEyebrow"));r.addWidget(label("Release Readiness","displaySmall"))
        self.home_release_context=label("Evidence-backed decision for selected campaign","muted");r.addWidget(self.home_release_context)
        readiness=QHBoxLayout();readiness.setSpacing(10);readiness.addWidget(ReadinessRing(),42)
        checks=QVBoxLayout();checks.setSpacing(5);checks.addStretch()
        for name in ("Functional tests","UI & visual checks","Performance","Security (MASVS)","Stability / soak"):
            cell,cl=glass(soft=True);cl.setContentsMargins(8,5,8,5);cr=QHBoxLayout();cr.addWidget(label(name,"homeMeta"),1);cr.addWidget(label("Unverified","caution"));cl.addLayout(cr);checks.addWidget(cell)
        checks.addStretch()
        readiness.addLayout(checks, 58)
        readout = QWidget()
        readout.setObjectName("transparent")
        readout.setLayout(readiness)
        readout.setMaximumHeight(238)
        r.addWidget(readout)
        r.addWidget(line())
        title=QHBoxLayout();title.addWidget(label("Release Gates","section"),1);title.addWidget(label("Not certified","homeMeta"));r.addLayout(title)
        gates=QHBoxLayout();gates.setSpacing(6)
        for name in ("Contracts","Coverage","Critical\ndefects","Performance","Security"):
            box,bo=glass(soft=True);bo.setContentsMargins(3,7,3,7);bo.setSpacing(3);sym=label("○","caution");sym.setAlignment(Qt.AlignmentFlag.AlignCenter);bo.addWidget(sym)
            t=label(name,"homeMeta");t.setAlignment(Qt.AlignmentFlag.AlignCenter);bo.addWidget(t);gates.addWidget(box,1)
        r.addLayout(gates);r.addWidget(quick("Inspect release requirements  →","Release Cockpit"));r.addWidget(line())
        r.addWidget(label("Evidence Summary","section"))
        tiles=QHBoxLayout();tiles.setSpacing(6);self.home_evidence=[]
        for name,target in [("Assertions","Evidence Theater"),("Replay route","Reproduction Studio"),("Captures","Visual Atelier"),("Traces","Motion Microscope")]:
            box,bo=glass(soft=True);bo.setContentsMargins(6,7,6,7);bo.setSpacing(5);bo.addWidget(quick(name,target));v=label("—","homeMeta");v.setAlignment(Qt.AlignmentFlag.AlignCenter);bo.addWidget(v);self.home_evidence.append(v);tiles.addWidget(box,1)
        r.addLayout(tiles);r.addWidget(line())
        dh=QHBoxLayout();dh.addWidget(label("Device Health","section"),1);dh.addWidget(quick("Device Lab","Device Lab"));r.addLayout(dh)
        self.home_devices=label("Inventory not scanned","homeMetric");r.addWidget(self.home_devices)
        info=doctor();self.setup_state=label("ADB "+("detected" if info["adb"] else "not detected")+"  ·  Build-Tools "+("detected" if info["aapt"] else "not detected"),"homeMeta");r.addWidget(self.setup_state)
        r.addWidget(label("Discover authorized devices to see their ADB status.","muted"))
        scan=button("Discover connected devices",self.discover);scan.setObjectName("quiet");r.addWidget(scan);r.addStretch();columns.addWidget(right,40)

    def update_home_context(self):
        rid=self.selected_run
        if not rid:
            self.home_project.setText("No project selected");self.home_project_meta.setText("Choose an APK or a recorded campaign");self.home_release_context.setText("No campaign selected")
            for v in self.home_evidence:v.setText("—")
            return
        record=next((row for row in self.store.runs() if row["id"]==rid),None)
        if not record:return
        events=self.store.events(rid)
        self.home_project.setText(record["package"]);self.home_project_meta.setText("Local project  /  "+record["serial"])
        self.home_release_context.setText("Campaign "+rid[:8]+"  ·  "+record["state"])
        counts = (
            (sum(e["kind"] == "verdict" for e in events), "verdict"),
            (sum(e["kind"] == "action" for e in events), "action"),
            (sum(e["kind"] == "observation" for e in events), "capture"),
            (sum(e["kind"] == "measurement" and e["payload"].get("kind") == "perfetto_trace" for e in events), "trace"),
        )
        for widget, (count, noun) in zip(self.home_evidence, counts):
            widget.setText(f"{count} {noun}{'' if count == 1 else 's'}")

    def refresh_home_history(self,runs):
        self.home_latest.setText(runs[0]["id"][:8] if runs else "—")
        self.home_latest_status.setText(runs[0]["state"].upper() if runs else "No recorded runs")
        rows=[]
        for run in reversed(runs[:14]):
            events=self.store.events(run["id"])
            row={"label":datetime.fromtimestamp(run["created"]).strftime("%b %d"),"observations":sum(e["kind"]=="observation" for e in events),"low":0,"medium":0,"high":0,"critical":0,"other":0}
            for e in events:
                if e["kind"]=="finding":
                    severity=e["payload"].get("severity","other")
                    row[severity if severity in ("low","medium","high","critical") else "other"]+=1
            rows.append(row)
        self.observation_chart.set_rows(rows);self.defect_chart.set_rows(rows)
        self.home_obs_note.setText(str(sum(r["observations"] for r in rows))+" captured observations" if rows else "No measurements yet")
        self.home_defect_note.setText(str(sum(sum(r[k] for k in ("low","medium","high","critical","other")) for r in rows))+" recorded findings" if rows else "No recorded findings")

    def build_builder(self):
        l=self.page("Run Builder","Design a bounded, authorized campaign before execution")
        split=QSplitter(Qt.Orientation.Horizontal)
        p,pl=panel("01   Target and environment")
        self.device_select=QComboBox();pl.addWidget(label("Connected test device","eyebrow"));pl.addWidget(self.device_select)
        pl.addWidget(button("Discover devices",self.discover))
        self.apk=QLineEdit();self.apk.setReadOnly(True);self.apk.setPlaceholderText("Optional fresh-install APK")
        pl.addWidget(label("Build artifact","eyebrow"));pl.addWidget(self.apk)
        row=QHBoxLayout();row.addWidget(button("Choose APK",self.choose_apk,True),1);row.addWidget(button("Clear",self.apk.clear));pl.addLayout(row)
        self.package=QLineEdit();self.package.setPlaceholderText("com.example.app");pl.addWidget(label("Package identity","eyebrow"));pl.addWidget(self.package)
        pl.addStretch();pl.addWidget(label("Fresh install refuses existing packages. Automated taps are restricted to disposable emulators.","muted"))
        split.addWidget(p)
        p,pl=panel("02   Exploration policy")
        self.steps=QSpinBox();self.steps.setRange(0,25);self.steps.setValue(0)
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42)
        self.scenario=QComboBox();self.scenario.addItems(["baseline","background_resume","process_restart"])
        self.strategy=QComboBox();self.strategy.addItems(["novelty","seeded","local_model"])
        self.model_name=QLineEdit();self.model_name.setPlaceholderText("Installed local model")
        self.model_name.setEnabled(False);self.strategy.currentTextChanged.connect(lambda s:self.model_name.setEnabled(s=="local_model"))
        grid=QGridLayout()
        for i,(name,control) in enumerate([("Action budget",self.steps),("Deterministic seed",self.seed),("Lifecycle scenario",self.scenario),("Exploration strategy",self.strategy),("Optional local model",self.model_name)]):
            grid.addWidget(label(name),i,0);grid.addWidget(control,i,1)
        pl.addLayout(grid)
        self.expected=QLineEdit();self.expected.setMaxLength(256);self.expected.setPlaceholderText("Exact text after final step (optional)")
        pl.addWidget(label("Explicit functional contract","eyebrow"));pl.addWidget(self.expected)
        self.flow=None;self.flow_note=label("No authored flow selected","muted");pl.addWidget(self.flow_note)
        row=QHBoxLayout();row.addWidget(button("Load authored JSON flow",self.choose_flow),1);row.addWidget(button("Clear flow",self.clear_flow));pl.addLayout(row)
        self.diagnostics=QCheckBox("Collect frame history, memory and accessibility screening");self.diagnostics.setChecked(True);pl.addWidget(self.diagnostics)
        pl.addStretch();pl.addWidget(label("Local model receives sanitized control identifiers only; if unavailable, novelty exploration continues.","muted"));split.addWidget(p)
        split.setSizes([430,600]);l.addWidget(split,1)
        p,pl=panel("03   Review and authorize")
        self.consent=QCheckBox("I authorize testing on a dedicated test device with synthetic data.");pl.addWidget(self.consent)
        row=QHBoxLayout();row.addWidget(label("All evidence stays local. Device isolation is an operator prerequisite.","muted"),1)
        self.start_btn=button("Start campaign  →",self.start,True);row.addWidget(button("Snapshot branches",self.start_snapshot_campaign));row.addWidget(self.start_btn);pl.addLayout(row);l.addWidget(p)

    def build_live(self):
        l=self.page("Live Laboratory","Actual worker events and captured device evidence")
        split=QSplitter(Qt.Orientation.Horizontal)
        p,pl=panel("Device observation")
        self.live_shot=CaptureViewport("Waiting for a captured screenshot");self.live_shot.setAlignment(Qt.AlignmentFlag.AlignCenter);self.live_shot.setMinimumSize(200,300);pl.addWidget(self.live_shot,1)
        split.addWidget(p)
        p,pl=panel("Execution stream")
        self.live_status=label("Idle","section");pl.addWidget(self.live_status)
        self.live_log=QPlainTextEdit();self.live_log.setReadOnly(True);pl.addWidget(self.live_log,1)
        self.cancel_btn=button("Request cancellation",self.cancel);self.cancel_btn.setEnabled(False);pl.addWidget(self.cancel_btn)
        split.addWidget(p);split.setSizes([440,650]);l.addWidget(split,1)

    def build_evidence(self):
        page = QWidget()
        page.setObjectName("evidenceTheater")
        layout = QVBoxLayout(page)
        layout.setContentsMargins(15, 12, 15, 12)
        layout.setSpacing(9)
        self.pages["Evidence Theater"] = self.stack.addWidget(page)

        def section(title):
            frame = QFrame()
            frame.setObjectName("evidencePanel")
            body = QVBoxLayout(frame)
            body.setContentsMargins(10, 9, 10, 9)
            body.setSpacing(6)
            body.addWidget(label(title, "evidenceHeading"))
            return frame, body

        heading = QHBoxLayout()
        title = QVBoxLayout()
        title.setSpacing(1)
        title.addWidget(label("Evidence Theater", "title"))
        self.evidence_context = label("Select a recorded campaign", "homeMeta")
        title.addWidget(self.evidence_context)
        heading.addLayout(title, 1)
        self.run_select = QComboBox()
        self.run_select.setAccessibleName("Evidence campaign")
        self.run_select.setPlaceholderText("No recorded campaigns")
        self.run_select.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.run_select.setMinimumContentsLength(22)
        self.run_select.setMaximumWidth(340)
        self.run_select.currentIndexChanged.connect(self.run_changed)
        heading.addWidget(self.run_select, 1)
        self.report_btn = button("Report JSON", self.export)
        self.bundle_btn = button("Export evidence", self.export_bundle, True)
        heading.addWidget(self.report_btn)
        heading.addWidget(self.bundle_btn)
        layout.addLayout(heading)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        self.evidence_split = split
        frame, body = section("Observed state graph")
        self.evidence_graph = StateCanvas(columns=2)
        self.evidence_graph.state_chosen.connect(self.select_state)
        tools = QHBoxLayout()
        tools.addWidget(button("Zoom +", lambda: self.evidence_graph.scale(1.2, 1.2)))
        tools.addWidget(button("Zoom −", lambda: self.evidence_graph.scale(1 / 1.2, 1 / 1.2)))
        tools.addWidget(button("Fit", self.evidence_graph.fit))
        tools.addStretch()
        body.addLayout(tools)
        body.addWidget(self.evidence_graph, 1)
        self.evidence_path = QListWidget()
        self.evidence_path.setAccessibleName("Observed steps")
        self.evidence_path.setMaximumHeight(100)
        self.evidence_path.currentItemChanged.connect(
            lambda item, _: self.timeline.setCurrentRow(item.data(Qt.ItemDataRole.UserRole)) if item else None)
        body.addWidget(self.evidence_path)
        split.addWidget(frame)

        frame, body = section("Device replay")
        self.capture_caption = label("Recorded screenshots", "homeMeta")
        body.addWidget(self.capture_caption)
        self.shot = DeviceReplayViewport("No capture selected")
        self.shot.setMinimumSize(160, 128)
        body.addWidget(self.shot, 1)
        self.play_timer = QTimer(self)
        self.play_timer.setInterval(850)
        self.play_timer.timeout.connect(self.advance_playback)
        controls = QHBoxLayout()
        self.play_btn = button("Play sequence", self.toggle_playback)
        self.previous_btn = button("Previous", lambda: self.step_event(-1))
        self.next_btn = button("Next", lambda: self.step_event(1))
        for control in (self.play_btn, self.previous_btn, self.next_btn):
            controls.addWidget(control)
        controls.addStretch()
        self.event_position = label("0 / 0", "homeMeta")
        controls.addWidget(self.event_position)
        body.addLayout(controls)
        self.timeline_slider = QSlider(Qt.Orientation.Horizontal)
        self.timeline_slider.setRange(0, 0)
        self.timeline_slider.setAccessibleName("Event sequence position")
        self.timeline_slider.valueChanged.connect(lambda index: self.timeline.setCurrentRow(index))
        body.addWidget(self.timeline_slider)
        split.addWidget(frame)

        frame, body = section("Evidence inspector")
        tabs = QTabWidget()
        tabs.setAccessibleName("Evidence inspector")
        summary = QWidget()
        summary_layout = QVBoxLayout(summary)
        self.event_type = label("No event selected", "eventTitle")
        self.event_meta = label("", "homeMeta")
        self.event_summary = label("")
        for widget in (self.event_type, self.event_meta, self.event_summary):
            summary_layout.addWidget(widget)
        summary_layout.addStretch(1)
        inline_compare = QFrame()
        inline_compare.setObjectName("glassSoft")
        preview = QVBoxLayout(inline_compare)
        preview.setContentsMargins(7, 5, 7, 6)
        preview.setSpacing(4)
        preview.addWidget(label("Recorded captures", "evidenceHeading"))
        thumbnail_row = QHBoxLayout()
        self.before_thumbnail = CaptureViewport("Previous observation")
        self.after_thumbnail = CaptureViewport("Selected observation")
        for title_text, capture in (("Previous", self.before_thumbnail), ("Selected", self.after_thumbnail)):
            column = QVBoxLayout()
            column.setSpacing(3)
            column.addWidget(label(title_text, "homeMeta"))
            capture.setMinimumSize(74, 64)
            capture.setMaximumHeight(118)
            column.addWidget(capture, 1)
            thumbnail_row.addLayout(column, 1)
        preview.addLayout(thumbnail_row, 1)
        summary_layout.addWidget(inline_compare, 3)
        self.trace_summary = label("Diagnostics: unavailable", "homeMeta")
        summary_layout.addWidget(self.trace_summary)
        summary_layout.addWidget(button("Open Motion Microscope", lambda: self.go("Motion Microscope")))
        summary_scroll = QScrollArea()
        summary_scroll.setWidgetResizable(True)
        summary_scroll.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        summary_scroll.setWidget(summary)
        tabs.addTab(summary_scroll, "Summary")
        comparison = QWidget()
        compare = QVBoxLayout(comparison)
        compare.setContentsMargins(7, 7, 7, 7)
        plates = QHBoxLayout()
        self.before_capture = CaptureViewport("No earlier capture")
        self.after_capture = CaptureViewport("No selected capture")
        for title_text, capture in (("Previous observation", self.before_capture),
                                    ("Selected observation", self.after_capture)):
            column = QVBoxLayout()
            column.addWidget(label(title_text, "homeMeta"))
            column.addWidget(capture, 1)
            plates.addLayout(column, 1)
        compare.addLayout(plates, 1)
        compare.addWidget(button("Open Visual Atelier", lambda: self.go("Visual Atelier")))
        tabs.addTab(comparison, "Compare")
        self.inspector = QPlainTextEdit()
        self.inspector.setReadOnly(True)
        self.inspector.setAccessibleName("Raw ledger event")
        tabs.addTab(self.inspector, "Raw event")
        body.addWidget(tabs, 1)
        split.addWidget(frame)
        split.setStretchFactor(0, 3)
        split.setStretchFactor(1, 4)
        split.setStretchFactor(2, 4)
        layout.addWidget(split, 1)

        frame, body = section("Synchronized timeline")
        self.event_tracks = EventTracks()
        self.event_tracks.selected.connect(lambda index: self.timeline.setCurrentRow(index))
        track_filter = QComboBox()
        track_filter.setAccessibleName("Timeline track filter")
        track_filter.addItems(["All tracks", *(name for name, _ in TRACKS)])
        track_filter.currentIndexChanged.connect(self.event_tracks.set_filter)
        row = QHBoxLayout()
        row.addWidget(track_filter)
        row.addStretch()
        row.addWidget(label("Host timestamps · recorded events", "homeMeta"))
        body.addLayout(row)
        body.addWidget(self.event_tracks)
        self.timeline = QListWidget()
        self.timeline.setObjectName("recordedEvents")
        self.timeline.setAccessibleName("Recorded events")
        self.timeline.setFlow(QListView.Flow.LeftToRight)
        self.timeline.setWrapping(False)
        self.timeline.setHorizontalScrollMode(QListView.ScrollMode.ScrollPerPixel)
        self.timeline.setFixedHeight(51)
        self.timeline.currentRowChanged.connect(self.select_event)
        body.addWidget(self.timeline)
        layout.addWidget(frame)

    def step_event(self,delta):
        if self.timeline.count():self.timeline.setCurrentRow(max(0,min(self.timeline.count()-1,self.timeline.currentRow()+delta)))
    def toggle_playback(self):
        if self.play_timer.isActive():self.stop_playback();return
        if not self.timeline.count():return
        if self.timeline.currentRow()>=self.timeline.count()-1:self.timeline.setCurrentRow(0)
        self.play_btn.setText("Pause sequence");self.play_timer.start()
    def stop_playback(self):
        self.play_timer.stop();self.play_btn.setText("Play sequence")
    def advance_playback(self):
        if self.timeline.currentRow()>=self.timeline.count()-1:self.stop_playback()
        else:self.step_event(1)

    def build_graph(self):
        l=self.page("Application Universe","Explore observed transitions without claiming full application coverage")
        split=QSplitter(Qt.Orientation.Horizontal);p,pl=panel("State map")
        self.graph_canvas=StateCanvas();self.graph_canvas.setDragMode(QGraphicsView.DragMode.ScrollHandDrag)
        tools=QHBoxLayout();tools.addWidget(button("Zoom +",lambda:self.graph_canvas.scale(1.2,1.2)));tools.addWidget(button("Zoom −",lambda:self.graph_canvas.scale(1/1.2,1/1.2)));tools.addWidget(button("Fit map",lambda:self.graph_canvas.fitInView(self.graph_canvas.sceneRect(),Qt.AspectRatioMode.KeepAspectRatio)));tools.addStretch();pl.addLayout(tools)
        pl.addWidget(self.graph_canvas,1);split.addWidget(p)
        p,pl=panel("Path index");self.graph=QListWidget();pl.addWidget(self.graph,1)
        self.graph_note=label("No observations yet.","muted");pl.addWidget(self.graph_note);split.addWidget(p)
        split.setSizes([720,300]);l.addWidget(split,1)

    def build_contracts(self):
        l=self.page("Contract Studio","Deterministic assertions, independent of exploration")
        p,pl=panel("Selected campaign / recorded verdicts")
        self.contracts=QListWidget();pl.addWidget(self.contracts,1)
        pl.addWidget(label("An explicit exact-text check can be authored in Run Builder. If its requested observation is not reached, it is not counted as a pass.","muted"))
        pl.addWidget(button("Author a new campaign assertion",lambda:self.go("Run Builder"),True));l.addWidget(p,1)

    def build_defects(self):
        l=self.page("Defect Inbox","Recorded findings only • select one to inspect evidence")
        p,pl=panel("Selected campaign")
        self.findings=QListWidget()
        self.findings.itemDoubleClicked.connect(self.open_finding)
        pl.addWidget(self.findings,1);l.addWidget(p,1)

    def open_finding(self,item):
        row=item.data(Qt.ItemDataRole.UserRole)
        self.go("Evidence Theater")
        self.timeline.setCurrentRow(row)

    def build_visual(self):
        l=self.page("Visual Atelier","Compare two real observations from the selected run")
        p,pl=panel("Observed pixels / comparison")
        row=QHBoxLayout();self.visual_a=QComboBox();self.visual_b=QComboBox()
        row.addWidget(label("Baseline"));row.addWidget(self.visual_a,1);row.addWidget(label("Compare"));row.addWidget(self.visual_b,1)
        row.addWidget(button("Compare captures",self.compare_visual,True));pl.addLayout(row)
        row=QHBoxLayout();self.baseline_pick=QComboBox();row.addWidget(label("Approved baseline"));row.addWidget(self.baseline_pick,1)
        row.addWidget(button("Approve selected capture",self.approve_baseline));row.addWidget(button("Compare against approved",self.compare_baseline,True));pl.addLayout(row)
        shots=QHBoxLayout()
        self.visual_left=CaptureViewport("No baseline capture");self.visual_right=CaptureViewport("No comparison capture");self.visual_mask=CaptureViewport("Run comparison to generate mask")
        for name,shot in (("BASELINE",self.visual_left),("COMPARISON",self.visual_right),("PIXEL MASK",self.visual_mask)):
            box,bl=panel(name);shot.setAlignment(Qt.AlignmentFlag.AlignCenter);shot.setMinimumHeight(180);bl.addWidget(shot,1);shots.addWidget(box,1)
        pl.addLayout(shots,1)
        self.diff_status=label("Pixel differences alone do not establish a defect.","muted");pl.addWidget(self.diff_status)
        l.addWidget(p,1)

    def refresh_baselines(self):
        previous=self.baseline_pick.currentData()
        self.baseline_pick.clear()
        for item in Baselines(self.store).list():
            self.baseline_pick.addItem(item["name"]+" / r"+str(item["revision"]),(item["name"],item["revision"]))
        index=self.baseline_pick.findData(previous)
        if index>=0:self.baseline_pick.setCurrentIndex(index)

    def approve_baseline(self):
        if not self.selected_run or self.visual_a.currentIndex()<0:return
        name,ok=QInputDialog.getText(self,"Approve reference capture","Name this visual contract")
        if not ok or not name.strip():return
        threshold,ok=QInputDialog.getDouble(self,"Comparison threshold","Maximum changed pixels (%); dynamic content is included",0,0,100,4)
        if not ok:return
        if QMessageBox.question(self,"Confirm approval","Approve this observed capture as a new immutable baseline revision?")!=QMessageBox.StandardButton.Yes:return
        source=self.selected_run;step=self.visual_a.currentIndex()
        def done(result):
            self.refresh_baselines();self.diff_status.setText("Approved "+result["name"]+" / revision "+str(result["revision"]))
        self.task(lambda cancel,emit:Baselines(self.store).approve(name,source,step,threshold,True),done)

    def compare_baseline(self):
        key=self.baseline_pick.currentData()
        if not key or not self.selected_run or self.visual_b.currentIndex()<0:return
        source=self.selected_run;step=self.visual_b.currentIndex()
        def done(result):
            if self.selected_run!=source:return
            self.show_image(self.visual_left,result["baseline"]["screenshot"])
            self.show_image(self.visual_right,result["candidate"]["screenshot"])
            self.show_image(self.visual_mask,result["mask"])
            self.diff_status.setText(result["outcome"].upper()+" / "+str(result["stats"]["percentage"])+"% changed; approved threshold "+str(result["baseline"]["threshold"])+"%")
        self.task(lambda cancel,emit:Baselines(self.store).compare(key[0],key[1],source,step),done)

    def compare_visual(self):
        a=self.visual_a.currentData();b=self.visual_b.currentData()
        if not a or not b:return
        self.show_image(self.visual_left,a);self.show_image(self.visual_right,b)
        def done(result):
            pix=QPixmap()
            if pix.loadFromData(result["mask_png"]):self.visual_mask.set_capture(pix)
            self.diff_status.setText(f'{result["changed"]:,} / {result["pixels"]:,} pixels changed ({result["percentage"]:.4f}%). Pink = changed pixel; not a design verdict.')
        self.task(lambda cancel,emit:compare_png(self.store.get(a),self.store.get(b),include_mask=True),done)

    def build_motion(self):
        l=self.page("Motion Microscope","Actual optional HWUI frame history and memory measurements")
        p,pl=panel("Frame timing / observed history")
        self.frame_summary=label("No recorded measurements","section");pl.addWidget(self.frame_summary)
        self.frame_scene=QGraphicsScene();self.frame_view=QGraphicsView(self.frame_scene);self.frame_view.setMinimumHeight(180);pl.addWidget(self.frame_view,1)
        self.memory_summary=label("Memory PSS: unavailable","muted");pl.addWidget(self.memory_summary)
        pl.addWidget(label("Frame history is not presentation FPS; history can include earlier activity. Emulator data cannot certify physical performance.","muted"));l.addWidget(p,1)
        self.frame_list=QPlainTextEdit();self.frame_list.setReadOnly(True);self.frame_list.setMaximumHeight(190);l.addWidget(self.frame_list)
        row=QHBoxLayout();row.addWidget(button("Record 5s Perfetto system trace",self.record_trace,True));row.addWidget(button("Export selected raw trace",self.save_trace));l.addLayout(row)

    def record_trace(self):
        serial=self.device_select.currentData();pkg=self.package.text().strip()
        if not serial or not pkg:
            QMessageBox.warning(self,"Configure device","Select an emulator and package in Run Builder; put the app in foreground.");return
        if QMessageBox.question(self,"Record system trace","Confirm dedicated synthetic-data emulator. System trace may contain other process names. Capture for five seconds?")!=QMessageBox.StandardButton.Yes:return
        def done(run):
            self.selected_run=run;self.refresh();self.load_selected()
            self.frame_list.setPlainText(json.dumps(self.store.report(run),indent=2))
        self.task(lambda cancel,emit:capture_perfetto(self.store,self.bridge,serial,pkg,True),done)

    def save_trace(self):
        if not self.selected_run:return
        path,_=QFileDialog.getSaveFileName(self,"Export raw Perfetto trace","capture.perfetto-trace","Perfetto trace (*.perfetto-trace)")
        if path:
            try:export_trace(self.store,self.selected_run,path)
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Trace unavailable",str(exc))

    def build_reproduction(self):
        l=self.page("Reproduction Studio","Inspect and export the observed action sequence")
        p,pl=panel("Manual replay plan")
        self.reproduction_text=QPlainTextEdit();self.reproduction_text.setReadOnly(True);pl.addWidget(self.reproduction_text,1)
        pl.addWidget(label("Guarded replay requires a matching APK, a fresh dedicated emulator, and an unchanged device build. It stops on divergence.","muted"))
        pl.addWidget(button("Replay on configured test emulator",self.start_replay,True))
        pl.addWidget(button("Export reproduction plan",self.export_reproduction,True));l.addWidget(p,1)

    def start_replay(self):
        if not self.selected_run:
            QMessageBox.information(self,"No source run","Choose a completed source run first.");return
        if self.worker and self.worker.isRunning():return
        serial=self.device_select.currentData()
        if not serial or not serial.startswith("emulator-"):
            QMessageBox.warning(self,"Configure emulator","Discover a disposable emulator in Run Builder first.");return
        path,_=QFileDialog.getOpenFileName(self,"Choose exact source APK","","Android APK (*.apk)")
        if not path:return
        if QMessageBox.question(self,"Authorize guarded replay","Confirm this is a dedicated disposable emulator, the package is absent and synthetic data is used. Proceed?")!=QMessageBox.StandardButton.Yes:return
        source=self.selected_run
        self.live_log.clear();self.live_status.setText("Replaying");self.cancel_btn.setEnabled(True)
        self.go("Live Laboratory")
        def done(run):
            self.selected_run=run;self.refresh();self.load_selected()
            self.live_status.setText(self.store.report(run)["run"]["state"].upper())
        self.task(lambda cancel,emit:replay(self.store,self.bridge,source,serial,path,True,cancel,emit),done)

    def export_reproduction(self):
        if not self.selected_run:return
        path,_=QFileDialog.getSaveFileName(self,"Export manual reproduction plan","aegis-reproduction.json","JSON (*.json)")
        if path:
            try:
                with Path(path).open("x",encoding="utf-8") as out:json.dump(reproduction_plan(self.store.report(self.selected_run)),out,indent=2)
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Export failed",str(exc))

    def build_repair(self):
        l=self.page("Repair Review","Read-only review of a trusted local Git working tree")
        p,pl=panel("Source change inspection")
        self.repair_path=label("No repository selected","muted");pl.addWidget(self.repair_path)
        controls=QHBoxLayout();controls.addWidget(button("Choose local Git repository",self.choose_repo,True));controls.addWidget(button("Check patch applicability",self.check_local_patch));pl.addLayout(controls)
        self.repair_repo=None
        self.repair_text=QPlainTextEdit();self.repair_text.setReadOnly(True);pl.addWidget(self.repair_text,1)
        pl.addWidget(label("Source inspection and patch checks are read-only. Candidate APK verification is separate and requires a fresh emulator.","muted"))
        pl.addWidget(button("Verify corrected APK against selected failure",self.verify_repair,True));l.addWidget(p,1)

    def choose_repo(self):
        path=QFileDialog.getExistingDirectory(self,"Choose your trusted local repository")
        if not path:return
        self.repair_repo=path;self.repair_path.setText(path)
        def done(result):
            self.repair_text.setPlainText("STATUS\n"+result["status"]+"\nUNSTAGED DIFF\n"+result["unstaged"]+"\nSTAGED DIFF\n"+result["staged"])
        self.task(lambda cancel,emit:inspect_git(path),done)

    def check_local_patch(self):
        if not self.repair_repo:
            QMessageBox.information(self,"Select repository","Choose a trusted local Git repository first.");return
        path,_=QFileDialog.getOpenFileName(self,"Select local patch","","Patch (*.patch *.diff)")
        if path:self.task(lambda cancel,emit:check_patch(self.repair_repo,path),lambda result:self.repair_text.setPlainText(json.dumps(result,indent=2)))

    def verify_repair(self):
        if self.worker and self.worker.isRunning():return
        source=self.selected_run;serial=self.device_select.currentData()
        if not source or not serial or not serial.startswith("emulator-"):
            QMessageBox.warning(self,"Configure verification","Select an explicit contract failure in Evidence Theater and a dedicated emulator in Run Builder.");return
        path,_=QFileDialog.getOpenFileName(self,"Choose candidate APK","","Android APK (*.apk)")
        if not path:return
        if QMessageBox.question(self,"Authorize candidate verification","Confirm a fresh disposable emulator without the package, and synthetic data. Proceed?")!=QMessageBox.StandardButton.Yes:return
        self.live_log.clear();self.live_status.setText("Verifying candidate");self.cancel_btn.setEnabled(True);self.go("Live Laboratory")
        def done(result):
            self.selected_run=result["candidate"];self.refresh();self.load_selected()
            self.repair_text.setPlainText(json.dumps(result,indent=2));self.go("Repair Review")
        self.task(lambda cancel,emit:verify_candidate(self.store,self.bridge,source,serial,path,True,cancel,emit),done)

    def build_rules(self):
        l=self.page("Rulebook","Persistent, human-reviewed local testing guidance")
        split=QSplitter(Qt.Orientation.Horizontal)
        p,pl=panel("Rule library");self.rule_list=QListWidget();self.rule_list.currentItemChanged.connect(self.show_rule);pl.addWidget(self.rule_list,1)
        pl.addWidget(button("Mark selected draft reviewed",self.review_rule));split.addWidget(p)
        p,pl=panel("Author rule")
        self.rule_title=QLineEdit();self.rule_title.setMaxLength(100);self.rule_title.setPlaceholderText("Rule title");pl.addWidget(self.rule_title)
        self.rule_body=QPlainTextEdit();self.rule_body.setPlaceholderText("Describe the requirement, evidence and exceptions");pl.addWidget(self.rule_body,1)
        pl.addWidget(button("Save new draft",self.save_rule,True));pl.addWidget(label("Reviewed rules are guidance, not automatically enforced release policies.","muted"));split.addWidget(p);split.setSizes([410,580]);l.addWidget(split,1)

    def refresh_rules(self):
        self.rule_list.clear()
        for rule in self.store.rules():
            item=QListWidgetItem(rule["status"].upper()+" / "+rule["title"])
            item.setData(Qt.ItemDataRole.UserRole,rule);self.rule_list.addItem(item)

    def show_rule(self,item,previous):
        if item:
            rule=item.data(Qt.ItemDataRole.UserRole)
            self.rule_title.setText(rule["title"]);self.rule_body.setPlainText(rule["body"])

    def save_rule(self):
        try:self.store.save_rule(self.rule_title.text(),self.rule_body.toPlainText());self.refresh_rules()
        except ValueError as exc:QMessageBox.warning(self,"Invalid rule",str(exc))

    def review_rule(self):
        item=self.rule_list.currentItem()
        if not item:return
        rule=item.data(Qt.ItemDataRole.UserRole)
        if QMessageBox.question(self,"Review rule","Mark this saved draft reviewed? This does not enable an automated gate.")!=QMessageBox.StandardButton.Yes:return
        try:self.store.review_rule(rule["id"]);self.refresh_rules()
        except ValueError as exc:QMessageBox.warning(self,"Review unavailable",str(exc))

    def build_settings(self):
        l=self.page("Settings","Local storage and toolchain visibility")
        p,pl=panel("Workspace data");pl.addWidget(label(str(self.store.root),"section"))
        pl.addWidget(label("Screenshots, raw diagnostics and rulebook entries are stored locally. Review evidence before sharing it.","muted"))
        pl.addWidget(button("Open workspace folder",lambda:QDesktopServices.openUrl(QUrl.fromLocalFile(str(self.store.root))),True))
        pl.addWidget(button("Verify portable evidence bundle",self.verify_archive))
        self.archive_status=label("No archive checked.","muted");pl.addWidget(self.archive_status)
        pl.addWidget(label("No cloud synchronization. Optional local Ollama inference requires a separately installed model and only receives sanitized control IDs.","muted"));l.addWidget(p)
        p,pl=panel("Environment");pl.addWidget(label("\n".join(name+" / "+(path or "Not found") for name,path in doctor().items()),"muted"))
        pl.addWidget(button("Open Device Lab",lambda:self.go("Device Lab")));l.addWidget(p);l.addStretch()

    def verify_archive(self):
        path,_=QFileDialog.getOpenFileName(self,"Verify local evidence","","ZIP (*.zip)")
        if path:self.task(lambda cancel,emit:verify_bundle(path),lambda result:self.archive_status.setText(json.dumps(result,indent=2)))

    def update_investigation_views(self):
        captures=[e["payload"] for e in self.observations if e["kind"]=="observation"]
        self.visual_a.clear();self.visual_b.clear();self.refresh_baselines()
        self.visual_left.clear();self.visual_left.setText("No baseline capture");self.visual_right.clear();self.visual_right.setText("No comparison capture");self.visual_mask.clear();self.visual_mask.setText("Run comparison to generate mask")
        self.diff_status.setText("Pixel differences alone do not establish a defect.")
        for cap in captures:
            for control in (self.visual_a,self.visual_b):control.addItem("Step "+str(cap["step"]),cap["screenshot"])
        if captures:
            self.visual_b.setCurrentIndex(len(captures)-1)
            self.show_image(self.visual_left,captures[0]["screenshot"]);self.show_image(self.visual_right,captures[-1]["screenshot"])
        measures={e["payload"]["kind"]:e["payload"] for e in self.observations if e["kind"]=="measurement"}
        frame=measures.get("frame_stats",{});memory=measures.get("memory",{})
        frames=frame.get("frames",[])
        self.frame_summary.setText(f'{frame.get("sampled_count",0)} eligible sampled frames / p50 {frame.get("p50_ms")} ms / p95 {frame.get("p95_ms")} ms' if frames else "Frame data unavailable")
        self.memory_summary.setText("Memory PSS: "+str(memory.get("pss_kib"))+" KiB" if memory.get("pss_kib") is not None else "Memory PSS: unavailable")
        trace=measures.get("perfetto_trace")
        self.frame_list.setPlainText(json.dumps(trace if trace else {k:v for k,v in frame.items() if k!="frames"},indent=2))
        self.frame_scene.clear()
        if frames:
            subset=frames[-80:];maximum=max(16.67,max(x["ms"] for x in subset))
            for i,x in enumerate(subset):
                h=160*x["ms"]/maximum;col="#f19a95" if x["deadline_missed"] is True else "#83b6be" if x["deadline_missed"] is False else "#8d80ba"
                self.frame_scene.addRect(8+i*8,185-h,6,h,QPen(Qt.PenStyle.NoPen),QBrush(QColor(col)))
            self.frame_scene.setSceneRect(0,0,max(220,len(subset)*8+16),205)
        else:
            t=self.frame_scene.addText("Run with diagnostics enabled to collect frame history.");t.setDefaultTextColor(QColor("#a4abc5"));self.frame_scene.setSceneRect(0,0,540,205)
        if self.selected_run and self.observations:self.reproduction_text.setPlainText(json.dumps(reproduction_plan(self.store.report(self.selected_run)),indent=2))
        else:self.reproduction_text.setPlainText("No run selected.")

    def build_devices(self):
        l=self.page("Device Lab","Real ADB inventory, authorization and availability")
        p,pl=panel("Connected devices")
        self.device_list=QListWidget();pl.addWidget(self.device_list,1)
        self.adb_note=label("Discover devices to check the Android SDK.","muted");pl.addWidget(self.adb_note)
        self.tool_status=label("\n".join(name+"  /  "+(path or "Not found") for name,path in doctor().items()),"muted");pl.addWidget(self.tool_status)
        pl.addWidget(button("Refresh device inventory",self.discover,True));l.addWidget(p,1)

    def build_release(self):
        l=self.page("Release Cockpit","Evidence-based gates • no synthetic quality score")
        p,pl=panel("Release decision")
        self.release_state=label("NOT CERTIFIED","metric");pl.addWidget(self.release_state)
        self.release_detail=label("A bounded smoke or exploration run cannot establish release readiness.","muted");pl.addWidget(self.release_detail)
        for name in ("Semantic correctness","Physical-device performance","Accessibility","Security verification","Full regression coverage"):
            pl.addWidget(label("○  "+name+" — not verified"))
        l.addWidget(p)
        p,pl=panel("APK security screening")
        self.audit_text=QPlainTextEdit();self.audit_text.setReadOnly(True);self.audit_text.setPlaceholderText("Choose an authorized APK for local manifest and signature inspection.");pl.addWidget(self.audit_text,1)
        row=QHBoxLayout();row.addWidget(button("Inspect APK signature & manifest",self.audit_apk,True));row.addWidget(button("Import external JUnit XML",self.import_tests));pl.addLayout(row);l.addWidget(p,1)

    def import_tests(self):
        path,_=QFileDialog.getOpenFileName(self,"Import external Android or Gradle test report","","JUnit XML (*.xml)")
        if path:self.task(lambda cancel,emit:import_junit(self.store,path),lambda result:self.audit_text.setPlainText(json.dumps(result,indent=2)))

    def audit_apk(self):
        path,_=QFileDialog.getOpenFileName(self,"Select authorized APK","","Android APK (*.apk)")
        if path:self.task(lambda cancel,emit:audit(path),lambda result:self.audit_text.setPlainText(json.dumps(result,indent=2)))

    def task(self,fn,done):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,"Busy","A worker is already active.");return
        self.completion=done
        self.worker=Worker(fn);self.worker.result.connect(self.worker_result);self.worker.error.connect(self.worker_error)
        self.worker.event.connect(self.on_event);self.worker.finished.connect(self.worker_finished)
        self.start_btn.setEnabled(False);self.worker.start()

    @Slot(object)
    def worker_result(self,result):
        if self.completion:self.completion(result)

    @Slot(str)
    def worker_error(self,message):
        self.live_status.setText("Worker error");self.live_log.appendPlainText(message)
        QMessageBox.warning(self,"Operation incomplete",message)

    @Slot()
    def worker_finished(self):
        self.start_btn.setEnabled(True);self.cancel_btn.setEnabled(False)
        self.engine_state.setText("No active campaign")

    def discover(self):
        def done(devices):
            self.device_list.clear();self.device_select.clear()
            self.tool_status.setText("\n".join(name+"  /  "+(path or "Not found") for name,path in doctor().items()))
            for d in devices:
                self.device_list.addItem(d.serial+"  •  "+d.state+"  "+d.detail)
                if d.state=="device":self.device_select.addItem(d.serial,d.serial)
            self.adb_note.setText(str(len(devices))+" device(s) reported by ADB")
            self.home_devices.setText(str(sum(d.state=="device" for d in devices))+" / "+str(len(devices))+" online")
        self.task(lambda cancel,emit:self.bridge.devices(),done)

    def choose_apk(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose authorized APK","","Android APK (*.apk)")
        if not path:return
        def done(pkg):self.apk.setText(path);self.package.setText(pkg)
        self.task(lambda cancel,emit:inspect_apk(path),done)

    def start_snapshot_campaign(self):
        if self.worker and self.worker.isRunning():return
        serial=self.device_select.currentData();apk=self.apk.text()
        if not serial or not apk:
            QMessageBox.warning(self,"Choose target","Select a dedicated emulator and fresh-install APK.");return
        path,_=QFileDialog.getOpenFileName(self,"Choose snapshot branch manifest","","JSON (*.json)")
        if not path:return
        if QMessageBox.question(self,"Destructive AVD restoration","Use only a disposable emulator. Guest settings and data will be restored to a checkpoint repeatedly. Confirm the target is absent, no personal data is present, and you authorize restoration?")!=QMessageBox.StandardButton.Yes:return
        try:
            manifest=Path(path)
            if manifest.stat().st_size>65536:raise ValueError("Branch manifest too large")
            branches=json.loads(manifest.read_text(encoding="utf-8"))
        except (OSError,ValueError) as exc:QMessageBox.warning(self,"Invalid branches",str(exc));return
        self.live_log.clear();self.live_status.setText("Checkpoint campaign");self.cancel_btn.setEnabled(True);self.go("Live Laboratory")
        def done(result):
            self.refresh();self.live_status.setText(result["state"].upper())
            self.live_log.appendPlainText(json.dumps(result,indent=2))
        self.task(lambda cancel,emit:snapshot_campaign(self.store,self.bridge,serial,apk,branches,True,cancel,emit),done)

    def choose_flow(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose authored UI contract","","JSON (*.json)")
        if not path:return
        try:
            self.flow=load_flow(path);self.steps.setValue(len(self.flow["steps"]));self.scenario.setCurrentText("baseline");self.flow_note.setText(Path(path).name+" / "+str(len(self.flow["steps"]))+" steps")
        except (OSError,ValueError) as exc:QMessageBox.warning(self,"Invalid flow",str(exc))

    def clear_flow(self):
        self.flow=None;self.flow_note.setText("No authored flow selected")

    def start(self):
        spec=RunSpec(self.device_select.currentData() or "",self.package.text().strip(),
                     self.apk.text() or None,self.steps.value(),self.seed.value(),self.consent.isChecked(),self.expected.text() or None,self.diagnostics.isChecked(),self.scenario.currentText(),self.strategy.currentText(),self.model_name.text() or None,self.flow)
        try:spec.validate()
        except ValueError as exc:QMessageBox.warning(self,"Check campaign",str(exc));return
        self.live_log.clear();self.live_shot.clear();self.live_shot.setText("Waiting for first observation")
        self.live_status.setText("Running");self.engine_state.setText("Campaign active");self.cancel_btn.setEnabled(True)
        self.go("Live Laboratory")
        def done(run):
            self.selected_run=run;self.refresh();self.load_selected()
            self.live_status.setText(self.store.report(run)["run"]["state"].upper())
        self.task(lambda cancel,emit:execute(spec,self.store,self.bridge,cancel,emit),done)

    def cancel(self):
        if self.worker and self.worker.isRunning():
            self.worker.cancel.set();self.live_status.setText("Cancellation requested");self.cancel_btn.setEnabled(False)

    @Slot(object)
    def on_event(self,e):
        self.live_log.appendPlainText(e["kind"]+"  "+json.dumps(e["payload"],ensure_ascii=False))
        if e["kind"]=="observation":self.show_image(self.live_shot,e["payload"]["screenshot"])

    def show_image(self,target,digest):
        try:
            data=self.store.get(digest);image=QPixmap()
            if not image.loadFromData(data):raise ValueError("Unreadable image")
            if isinstance(target,CaptureViewport):target.set_capture(image)
            else:target.setPixmap(image.scaled(max(1,target.width()-8),max(1,target.height()-8),Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        except Exception as exc:
            target.clear();target.setText("Evidence unavailable: "+str(exc))

    def refresh(self):
        runs=self.store.runs()
        values=[len(runs),sum(r["state"]=="observed" for r in runs),sum(r["state"]=="failed" for r in runs),
                sum(r["state"] in ("inconclusive","running","interrupted","cancelled") for r in runs)]
        for w,v in zip(self.metrics,values):w.setText(str(v))
        self.refresh_home_history(runs)
        self.global_run.blockSignals(True);self.global_run.clear()
        self.history.clear();self.history.setVisible(bool(runs));self.history_empty.setVisible(not runs);self.open_btn.setEnabled(bool(runs));self.run_select.blockSignals(True);self.run_select.clear()
        for r in runs:
            desc=r["package"]+"    /    "+r["state"].upper()+"    /    "+r["id"][:8]
            item=QListWidgetItem();item.setData(Qt.ItemDataRole.UserRole,r["id"]);item.setSizeHint(QSize(0,28));self.history.addItem(item)
            cell=QWidget();cell.setObjectName("transparent");cl=QHBoxLayout(cell);cl.setContentsMargins(5,0,5,0);cl.setSpacing(5)
            for value,stretch in [(r["id"][:8],2),(r["package"],4),(r["serial"],3),(r["state"].upper(),2)]:
                t=label(value,"homeMeta");t.setWordWrap(False);t.setSizePolicy(QSizePolicy.Policy.Ignored,QSizePolicy.Policy.Preferred);cl.addWidget(t,stretch)
            item.setText("");self.history.setItemWidget(item,cell);item.setData(Qt.ItemDataRole.AccessibleTextRole,desc)
            self.run_select.addItem(desc,r["id"]);self.global_run.addItem(desc,r["id"])
        previous = self.run_select.findData(self.selected_run)
        self.run_select.setCurrentIndex(previous if previous >= 0 else (0 if runs else -1))
        self.run_select.blockSignals(False)
        self.selected_run=self.run_select.currentData()
        self.global_run.setCurrentIndex(self.global_run.findData(self.selected_run));self.global_run.blockSignals(False)
        if self.history.count():self.history.setCurrentRow(0)
        if self.stack.currentIndex() == self.pages["Release Cockpit"]:
            self.update_release()
        self.update_home_context()

    def open_history(self,*args):
        item=self.history.currentItem()
        if item:
            self.selected_run=item.data(Qt.ItemDataRole.UserRole)
            self.run_select.setCurrentIndex(self.run_select.findData(self.selected_run))
            self.go("Evidence Theater")

    def global_run_changed(self,*args):
        rid=self.global_run.currentData()
        if rid and hasattr(self,"run_select"):self.run_select.setCurrentIndex(self.run_select.findData(rid))

    def run_changed(self,*args):
        self.selected_run=self.run_select.currentData();self.global_run.blockSignals(True);self.global_run.setCurrentIndex(self.global_run.findData(self.selected_run));self.global_run.blockSignals(False);self.load_selected();self.update_home_context()

    def load_selected(self):
        self.stop_playback()
        show_evidence = self.stack.currentIndex() == self.pages["Evidence Theater"]
        previous = self.timeline.currentRow() if getattr(self, "loaded_evidence_run", None) == self.selected_run else -1
        self.loaded_evidence_run = self.selected_run
        self.timeline.blockSignals(True)
        self.timeline_slider.blockSignals(True)
        self.evidence_path.blockSignals(True)
        self.timeline.clear()
        self.graph.clear()
        self.evidence_path.clear()
        self.contracts.clear()
        self.findings.clear()
        self.inspector.clear()
        self.observations = self.store.events(self.selected_run) if self.selected_run else []
        self.observation_rows = []
        self.state_rows = {}
        states = []
        for index, event in enumerate(self.observations):
            kind, payload = event["kind"], event["payload"]
            self.timeline.addItem(f'{event["seq"]:03d}  {kind.replace("_", " ")}')
            if kind == "verdict":
                self.contracts.addItem(f'{payload.get("outcome", "unknown").upper()}  ·  '
                                       f'{payload.get("expected", "")}  /  {payload.get("reason", "")}')
            if kind == "heuristic":
                for hint in payload.get("hints", []):
                    item = QListWidgetItem("SCREENING  ·  " + hint["detail"])
                    item.setData(Qt.ItemDataRole.UserRole, index)
                    self.findings.addItem(item)
            if kind == "finding":
                item = QListWidgetItem(f'{payload["severity"].upper()}  ·  {payload["detail"]}')
                item.setData(Qt.ItemDataRole.UserRole, index)
                self.findings.addItem(item)
            if kind == "observation":
                state = payload["state"]
                states.append(state)
                self.observation_rows.append(index)
                self.state_rows.setdefault(state, index)
                item = QListWidgetItem(f'Step {payload["step"]}  /  {state[:8]}')
                item.setData(Qt.ItemDataRole.UserRole, index)
                self.evidence_path.addItem(item)
                self.graph.addItem(f'{len(states):02d}   {state}   ·   {payload["nodes"]} visible nodes')
        self.evidence_path.blockSignals(False)
        self.graph_canvas.set_states(states)
        self.evidence_graph.set_states(states)
        if show_evidence:
            self.evidence_graph.fit()
        self.graph_note.setText(f"{len(set(states))} distinct observed fingerprints / {len(states)} observations.")
        self.event_tracks.set_events(self.observations)
        self.timeline_slider.setRange(0, max(0, len(self.observations) - 1))
        self.timeline_slider.blockSignals(False)
        self.timeline.blockSignals(False)
        self.evidence_context.setText(f"{self.selected_run[:8]}  ·  {len(self.observations)} recorded events"
                                      if self.selected_run else "Select a recorded campaign")
        measures = {e["payload"].get("kind") for e in self.observations if e["kind"] == "measurement"}
        available = [title for key, title in (("perfetto_trace", "Perfetto trace"), ("frame_stats", "HWUI"),
                     ("memory", "memory PSS")) if key in measures]
        self.trace_summary.setText("Diagnostics: " + (", ".join(available) if available else "unavailable"))
        self.report_btn.setEnabled(bool(self.selected_run))
        self.bundle_btn.setEnabled(bool(self.selected_run))
        if self.stack.currentIndex() in {self.pages[name] for name in
                                         ("Visual Atelier", "Motion Microscope", "Reproduction Studio")}:
            self.update_investigation_views()
        if self.observations:
            decisive = next((i for i, event in enumerate(self.observations) if
                             event["kind"] == "finding" or
                             (event["kind"] == "verdict" and event["payload"].get("outcome") == "fail")), None)
            initial = decisive if decisive is not None else (self.observation_rows[0] if self.observation_rows else 0)
            self.timeline.setCurrentRow(previous if 0 <= previous < len(self.observations) else initial)
        else:
            self.select_event(-1)

    def select_state(self, state):
        if state in self.state_rows:
            self.timeline.setCurrentRow(self.state_rows[state])

    def select_event(self, index):
        has_event = 0 <= index < len(self.observations)
        self.event_tracks.set_current(index)
        self.play_btn.setEnabled(len(self.observations) > 1)
        self.previous_btn.setEnabled(index > 0)
        self.next_btn.setEnabled(has_event and index < len(self.observations) - 1)
        self.timeline_slider.setEnabled(bool(self.observations))
        self.capture_generation += 1
        self.capture_pool.clear()
        self.capture_targets = {}
        for view in (self.shot, self.before_capture, self.after_capture, self.before_thumbnail, self.after_thumbnail):
            view.clear()
            view.setText("No capture for this event" if has_event else "No capture selected")
        self.evidence_path.blockSignals(True)
        self.evidence_path.setCurrentRow(-1)
        self.evidence_path.blockSignals(False)
        self.evidence_graph.highlight(None)
        if not has_event:
            self.event_position.setText("0 / 0")
            self.event_type.setText("No event selected")
            self.event_meta.clear()
            self.event_summary.clear()
            self.capture_caption.setText("Recorded screenshots")
            return

        event = self.observations[index]
        kind, payload = event["kind"], event["payload"]
        self.timeline_slider.blockSignals(True)
        self.timeline_slider.setValue(index)
        self.timeline_slider.blockSignals(False)
        self.event_position.setText(f"{index + 1} / {len(self.observations)}")
        self.inspector.setPlainText(json.dumps(event, indent=2, ensure_ascii=False))
        title = kind.replace("_", " ").capitalize()
        if kind == "verdict":
            title = "Contract " + payload.get("outcome", "unknown").replace("_", " ")
        if kind == "finding":
            title = payload.get("severity", "").title() + " finding"
        self.event_type.setText(title)
        try:
            stamp = datetime.fromtimestamp(event["timestamp"]).astimezone().strftime("%H:%M:%S.%f")[:-3]
            time_label = f"{stamp} local host time"
        except (KeyError, TypeError, ValueError, OverflowError, OSError):
            time_label = "Host timestamp unavailable"
        self.event_meta.setText(f'Event {event["seq"]:03d}  ·  {time_label}')
        details = []
        for key, caption in (("expected", "Expected"), ("actual", "Observed"), ("detail", "Finding"),
                             ("reason", "Reason"), ("type", "Action or finding"), ("step", "Step")):
            if key in payload:
                value = str(payload[key])
                details.append(f"{caption}  {value[:450]}{'…' if len(value) > 450 else ''}")
        self.event_summary.setText("\n\n".join(details) if details else "Open Raw event to inspect the ledger payload.")

        capture_row = index if kind == "observation" else next(
            (row for row in reversed(self.observation_rows) if row < index and
             self.observations[row]["payload"].get("hierarchy") == payload.get("evidence")), None
        ) if payload.get("evidence") else None
        if capture_row is None:
            self.capture_caption.setText("This event has no linked screenshot")
            return
        observation = self.observations[capture_row]["payload"]
        path_row = self.observation_rows.index(capture_row)
        self.evidence_path.blockSignals(True)
        self.evidence_path.setCurrentRow(path_row)
        self.evidence_path.blockSignals(False)
        self.evidence_graph.highlight(observation["state"])
        self.capture_caption.setText(f'Recorded step {observation["step"]}  ·  state {observation["state"][:8]}')
        if self.stack.currentIndex() != self.pages["Evidence Theater"]:
            return
        earlier = self.observations[self.observation_rows[path_row - 1]]["payload"] if path_row else {}
        selected_digest = observation.get("screenshot")
        previous_digest = earlier.get("screenshot")
        for view, digest in ((self.shot, selected_digest), (self.after_capture, selected_digest),
                             (self.after_thumbnail, selected_digest), (self.before_capture, previous_digest),
                             (self.before_thumbnail, previous_digest)):
            if digest:
                self.capture_targets.setdefault(digest, []).append(view)
                view.setText("Loading recorded capture…")
        if self.capture_targets:
            self.capture_pool.start(CaptureDecode(self.store, self.capture_generation, tuple(self.capture_targets),
                                                  self.captures_decoded))

    @Slot(int, object)
    def apply_capture_previews(self, generation, results):
        if generation != self.capture_generation:
            return
        for digest, result in results.items():
            for target in self.capture_targets.get(digest, ()):
                if isinstance(result, str):
                    target.setText("Evidence unavailable: " + result)
                else:
                    target.set_capture(QPixmap.fromImage(result))

    def update_release(self):
        if self.selected_run:
            r=self.store.report(self.selected_run)
            self.release_detail.setText("Selected campaign: "+r["run"]["state"]+" • evidence integrity: "+
                                        ("verified" if r["evidence_integrity"] else "failed")+
                                        " • ledger "+r.get("ledger_integrity","unsealed")+". Unverified domains prevent certification.")

    def export(self):
        if not self.selected_run:return
        path,_=QFileDialog.getSaveFileName(self,"Save local report","aegis-report.json","JSON (*.json)")
        if path:
            try:Path(path).write_text(json.dumps(self.store.report(self.selected_run),indent=2),encoding="utf-8")
            except OSError as exc:QMessageBox.warning(self,"Export failed",str(exc))

    def export_bundle(self):
        if not self.selected_run:return
        answer=QMessageBox.question(self,"Sensitive local evidence","The archive can contain private screenshots and UI text. Export locally?")
        if answer!=QMessageBox.StandardButton.Yes:return
        path,_=QFileDialog.getSaveFileName(self,"Export evidence bundle","aegis-evidence.zip","ZIP (*.zip)")
        if path:
            try:export_bundle(self.store,self.selected_run,path)
            except (OSError,ValueError) as exc:QMessageBox.warning(self,"Export failed",str(exc))

    def closeEvent(self,event):
        if self.worker and self.worker.isRunning():
            QMessageBox.information(self,"Worker active","Request cancellation and wait for the current bounded command to finish before closing.")
            event.ignore()
        else:
            self.capture_pool.clear()
            if self.capture_pool.activeThreadCount():
                event.ignore()
                QTimer.singleShot(40, self.close)
            else:
                event.accept()

def main():
    app = create_application(sys.argv)
    if "--smoke" not in sys.argv:
        window = Studio()
        window.show()
        return app.exec()

    with TemporaryDirectory(prefix="aegis-smoke-") as workspace:
        window = Studio(workspace)
        window.show()
        app.processEvents()
        if window.launchpad_surface.art.isNull():
            raise RuntimeError("Launchpad artwork is missing from the desktop package")
        for widget in (window.nav["Launchpad"], window.home_latest):
            widget.ensurePolished()
            verify_text_rendering(widget.font())
        capture_directory = os.environ.get("AEGIS_SMOKE_CAPTURE")
        if capture_directory:
            output = Path(capture_directory)
            output.mkdir(parents=True, exist_ok=True)
            for page in ("Launchpad", "Evidence Theater"):
                window.go(page)
                app.processEvents()
                name = page.lower().replace(" ", "-") + ".png"
                if not window.grab().save(str(output / name)):
                    raise RuntimeError(f"Could not save smoke capture {name}")
        QTimer.singleShot(300, app.quit)
        return app.exec()


if __name__=="__main__":
    raise SystemExit(main())
