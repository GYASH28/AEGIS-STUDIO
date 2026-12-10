"""Native desktop workbench. All displayed run values come from the ledger."""
import json
import os
import sys
import threading
from pathlib import Path
from PySide6.QtCore import Qt, QThread, Signal, Slot, QTimer, QSize
from PySide6.QtGui import QPixmap, QFont, QPainter, QColor, QLinearGradient, QPen
from PySide6.QtWidgets import (QApplication, QMainWindow, QWidget, QVBoxLayout, QHBoxLayout,
    QLabel, QPushButton, QStackedWidget, QFrame, QComboBox, QLineEdit, QSpinBox, QCheckBox,
    QFileDialog, QListWidget, QListWidgetItem, QPlainTextEdit, QSplitter, QMessageBox,
    QScrollArea, QGridLayout, QProgressBar)
from .adb import Bridge, inspect_apk
from .engine import RunSpec, execute
from .store import Store
from .bundle import export_bundle

STYLE = """
QWidget { background: #0c1020; color: #e8eafa; font-family: 'Segoe UI'; font-size: 13px; }
QMainWindow { background: #0c1020; }
QFrame#rail { background:#101422; border-right:1px solid #25283d; }
QFrame#panel { background:#141a2b; border:1px solid #30364d; border-radius:12px; }
QLabel { background:transparent; }
QLabel#muted { color:#a4abc5; font-size:12px; }
QLabel#eyebrow { color:#a99aff; font-size:11px; font-weight:600; }
QLabel#title { font-size:27px; font-weight:600; }
QLabel#metric { font-size:34px; font-weight:600; }
QLabel#section { font-size:17px; font-weight:600; }
QPushButton { background:#20263b; border:1px solid #343b56; border-radius:7px; padding:10px 13px; text-align:left; }
QPushButton:hover { background:#303951; border-color:#8270dd; }
QPushButton:focus { border:2px solid #ab9cff; }
QPushButton:disabled { background:#161b2b; color:#707990; border-color:#252b3d; }
QPushButton#primary { background:#7149e8; border:1px solid #a087ff; color:#fff; font-weight:600; }
QPushButton#primary:hover { background:#8463ed; }
QPushButton#nav { background:transparent; border:1px solid transparent; color:#bfc5dc; }
QPushButton#nav:hover { background:#1d243a; }
QPushButton#nav:checked { background:#302452; border:1px solid #7761b6; color:#fff; }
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

class Banner(QWidget):
    def __init__(self):
        super().__init__();self.setMinimumHeight(210)
    def paintEvent(self,event):
        p=QPainter(self);p.setRenderHint(QPainter.RenderHint.Antialiasing)
        w,h=self.width(),self.height()
        grad=QLinearGradient(0,0,w,h)
        grad.setColorAt(0,QColor("#14182b"));grad.setColorAt(.55,QColor("#171a35"));grad.setColorAt(1,QColor("#483368"))
        p.setPen(Qt.PenStyle.NoPen);p.setBrush(grad);p.drawRoundedRect(self.rect(),14,14)
        for j in range(8):
            p.setPen(QPen(QColor(164,139,255,25+j*4),1))
            p.drawEllipse(int(w*.56+j*15),int(-h*.45+j*9),int(w*.65),int(h*1.45))
        p.setPen(QColor("#b6a9ff"));p.setFont(QFont("Segoe UI",10,QFont.Weight.DemiBold))
        p.drawText(24,36,"A E G I S   /   A N D R O I D   L A B")
        p.setPen(QColor("#f5f1ff"));p.setFont(QFont("Georgia",27))
        p.drawText(24,88,"Engineering certainty.")
        p.setPen(QColor("#bac2d9"));p.setFont(QFont("Segoe UI",11))
        p.drawText(24,125,"Observe real behavior. Investigate with evidence.")
        p.drawText(24,149,"Ship only what has been verified.")
        p.setPen(QColor("#6be0cf"));p.drawText(24,183,"LOCAL WORKSPACE  /  EARLY ACCESS")

class Studio(QMainWindow):
    def __init__(self, root=None):
        super().__init__()
        self.store=Store(root or Path.home()/".aegis")
        self.bridge=Bridge();self.worker=None;self.selected_run=None;self.observations=[];self.completion=None
        self.setWindowTitle("AEGIS Studio — Android Quality Intelligence")
        self.resize(1440,900);self.setMinimumSize(1024,650)
        self.setStyleSheet(STYLE)
        outer=QWidget();self.setCentralWidget(outer)
        layout=QHBoxLayout(outer);layout.setContentsMargins(0,0,0,0);layout.setSpacing(0)
        rail=QFrame();rail.setObjectName("rail");rail.setFixedWidth(208)
        r=QVBoxLayout(rail);r.setContentsMargins(14,20,14,16);r.setSpacing(8)
        brand=label("◈  AEGIS Studio","section");r.addWidget(brand);r.addWidget(label("ANDROID QUALITY INTELLIGENCE","eyebrow"));r.addSpacing(24)
        self.nav={};self.stack=QStackedWidget()
        for name in ["Launchpad","Run Builder","Live Laboratory","Evidence Theater","Application Universe","Contract Studio","Defect Inbox","Device Lab","Release Cockpit"]:
            b=button(name,lambda _,n=name:self.go(n));b.setObjectName("nav");b.setCheckable(True)
            self.nav[name]=b;r.addWidget(b)
        r.addStretch()
        r.addWidget(label("ENGINE  /  LOCAL","eyebrow"))
        self.engine_state=label("No active campaign","muted");r.addWidget(self.engine_state)
        r.addWidget(label("v0.1  •  experimental","muted"))
        layout.addWidget(rail)
        content=QWidget();c=QVBoxLayout(content);c.setContentsMargins(26,20,26,20);c.setSpacing(16)
        top=QHBoxLayout();top.addWidget(label("WORKSPACE  /  LOCAL PROJECT","eyebrow"));top.addStretch()
        top.addWidget(button("Refresh",self.refresh));top.addWidget(button("New campaign",lambda:self.go("Run Builder"),True));c.addLayout(top)
        c.addWidget(self.stack,1);layout.addWidget(content,1)
        self.pages={}
        self.build_home();self.build_builder();self.build_live();self.build_evidence()
        self.build_graph();self.build_contracts();self.build_defects();self.build_devices();self.build_release()
        self.go("Launchpad");self.refresh()

    def page(self,name,subtitle):
        w=QWidget();l=QVBoxLayout(w);l.setContentsMargins(0,0,0,0);l.setSpacing(14)
        l.addWidget(label(name,"title"));l.addWidget(label(subtitle,"muted"))
        self.pages[name]=self.stack.addWidget(w)
        return l

    def go(self,name):
        self.stack.setCurrentIndex(self.pages[name])
        for n,b in self.nav.items():b.setChecked(n==name)
        if name=="Evidence Theater" or name=="Application Universe":self.load_selected()
        if name=="Release Cockpit":self.update_release()
        if name in ("Contract Studio","Defect Inbox"):self.load_selected()

    def build_home(self):
        l=self.page("Launchpad","Your local Android quality command center")
        l.addWidget(Banner())
        row=QHBoxLayout()
        self.metrics=[]
        for t in ("Recorded campaigns","Observed sessions","Confirmed crashes","Unresolved sessions"):
            p,pl=panel();pl.addWidget(label(t,"muted"));v=label("—","metric");pl.addWidget(v);self.metrics.append(v);row.addWidget(p)
        l.addLayout(row)
        p,pl=panel("Recent campaigns")
        self.history=QListWidget();self.history.itemDoubleClicked.connect(self.open_history)
        pl.addWidget(self.history,1)
        pl.addWidget(button("Open selected evidence",self.open_history))
        l.addWidget(p,1)

    def build_builder(self):
        l=self.page("Run Builder","Configure an authorized, bounded Android campaign")
        p,pl=panel("01   Target and environment")
        self.device_select=QComboBox();pl.addWidget(label("Connected test device"));pl.addWidget(self.device_select)
        pl.addWidget(button("Discover devices",self.discover))
        self.apk=QLineEdit();self.apk.setReadOnly(True);self.apk.setPlaceholderText("Optional fresh-install APK")
        row=QHBoxLayout();row.addWidget(self.apk,1);row.addWidget(button("Choose APK",self.choose_apk));row.addWidget(button("Clear",self.apk.clear));pl.addLayout(row)
        self.package=QLineEdit();self.package.setPlaceholderText("com.example.app");pl.addWidget(label("Package identity"));pl.addWidget(self.package)
        l.addWidget(p)
        p,pl=panel("02   Exploration policy")
        self.steps=QSpinBox();self.steps.setRange(0,25);self.steps.setValue(0)
        self.seed=QSpinBox();self.seed.setRange(0,2147483647);self.seed.setValue(42)
        grid=QGridLayout();grid.addWidget(label("Action budget (0 = smoke only)"),0,0);grid.addWidget(self.steps,0,1);grid.addWidget(label("Deterministic seed"),1,0);grid.addWidget(self.seed,1,1);pl.addLayout(grid)
        self.expected=QLineEdit();self.expected.setMaxLength(256);self.expected.setPlaceholderText("Optional exact text after final requested step")
        pl.addWidget(label("Explicit functional assertion"));pl.addWidget(self.expected)
        self.consent=QCheckBox("I authorize testing on a dedicated test device with synthetic data.")
        pl.addWidget(self.consent)
        pl.addWidget(label("Automated taps are emulator-only. Fresh install refuses existing packages. Device isolation is your responsibility. Captures remain local.","muted"))
        self.start_btn=button("Start campaign  →",self.start,True);pl.addWidget(self.start_btn)
        l.addWidget(p);l.addStretch()

    def build_live(self):
        l=self.page("Live Laboratory","Actual worker events and captured device evidence")
        split=QSplitter(Qt.Orientation.Horizontal)
        p,pl=panel("Device observation")
        self.live_shot=label("Waiting for a captured screenshot","muted");self.live_shot.setAlignment(Qt.AlignmentFlag.AlignCenter);self.live_shot.setMinimumSize(200,300);pl.addWidget(self.live_shot,1)
        split.addWidget(p)
        p,pl=panel("Execution stream")
        self.live_status=label("Idle","section");pl.addWidget(self.live_status)
        self.live_log=QPlainTextEdit();self.live_log.setReadOnly(True);pl.addWidget(self.live_log,1)
        self.cancel_btn=button("Request cancellation",self.cancel);self.cancel_btn.setEnabled(False);pl.addWidget(self.cancel_btn)
        split.addWidget(p);split.setSizes([440,650]);l.addWidget(split,1)

    def build_evidence(self):
        l=self.page("Evidence Theater","Select a recorded campaign, then inspect its synchronized observations")
        self.run_select=QComboBox();self.run_select.currentIndexChanged.connect(self.run_changed)
        l.addWidget(self.run_select)
        split=QSplitter(Qt.Orientation.Horizontal)
        p,pl=panel("Timeline")
        self.timeline=QListWidget();self.timeline.currentRowChanged.connect(self.select_event);pl.addWidget(self.timeline,1);split.addWidget(p)
        p,pl=panel("Captured device")
        self.shot=label("No evidence selected","muted");self.shot.setAlignment(Qt.AlignmentFlag.AlignCenter);self.shot.setMinimumSize(180,240);pl.addWidget(self.shot,1);split.addWidget(p)
        p,pl=panel("Evidence inspector")
        self.inspector=QPlainTextEdit();self.inspector.setReadOnly(True);pl.addWidget(self.inspector,1)
        pl.addWidget(button("Export report JSON",self.export));pl.addWidget(button("Export evidence bundle",self.export_bundle));split.addWidget(p)
        split.setSizes([240,380,410]);l.addWidget(split,1)

    def build_graph(self):
        l=self.page("Application Universe","Observed state transitions, not a claim of complete coverage")
        p,pl=panel("Observed paths")
        self.graph=QListWidget();pl.addWidget(self.graph,1)
        self.graph_note=label("No observations yet.","muted");pl.addWidget(self.graph_note);l.addWidget(p,1)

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

    def build_devices(self):
        l=self.page("Device Lab","Real ADB inventory, authorization and availability")
        p,pl=panel("Connected devices")
        self.device_list=QListWidget();pl.addWidget(self.device_list,1)
        self.adb_note=label("Discover devices to check the Android SDK.","muted");pl.addWidget(self.adb_note)
        pl.addWidget(button("Refresh device inventory",self.discover,True));l.addWidget(p,1)

    def build_release(self):
        l=self.page("Release Cockpit","Evidence-based gates • no synthetic quality score")
        p,pl=panel("Release decision")
        self.release_state=label("NOT CERTIFIED","metric");pl.addWidget(self.release_state)
        self.release_detail=label("A bounded smoke or exploration run cannot establish release readiness.","muted");pl.addWidget(self.release_detail)
        for name in ("Semantic correctness","Physical-device performance","Accessibility","Security verification","Full regression coverage"):
            pl.addWidget(label("○  "+name+" — not verified"))
        l.addWidget(p);l.addStretch()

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
            for d in devices:
                self.device_list.addItem(d.serial+"  •  "+d.state+"  "+d.detail)
                if d.state=="device":self.device_select.addItem(d.serial,d.serial)
            self.adb_note.setText(str(len(devices))+" device(s) reported by ADB")
        self.task(lambda cancel,emit:self.bridge.devices(),done)

    def choose_apk(self):
        path,_=QFileDialog.getOpenFileName(self,"Choose authorized APK","","Android APK (*.apk)")
        if not path:return
        def done(pkg):self.apk.setText(path);self.package.setText(pkg)
        self.task(lambda cancel,emit:inspect_apk(path),done)

    def start(self):
        spec=RunSpec(self.device_select.currentData() or "",self.package.text().strip(),
                     self.apk.text() or None,self.steps.value(),self.seed.value(),self.consent.isChecked(),self.expected.text() or None)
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
            target.setPixmap(image.scaled(max(1,target.width()-8),max(1,target.height()-8),
                                          Qt.AspectRatioMode.KeepAspectRatio,Qt.TransformationMode.SmoothTransformation))
        except Exception as exc:
            target.clear();target.setText("Evidence unavailable: "+str(exc))

    def refresh(self):
        runs=self.store.runs()
        values=[len(runs),sum(r["state"]=="observed" for r in runs),sum(r["state"]=="failed" for r in runs),
                sum(r["state"] in ("inconclusive","running","interrupted","cancelled") for r in runs)]
        for w,v in zip(self.metrics,values):w.setText(str(v))
        self.history.clear();self.run_select.blockSignals(True);self.run_select.clear()
        for r in runs:
            desc=r["package"]+"    /    "+r["state"].upper()+"    /    "+r["id"][:8]
            item=QListWidgetItem(desc);item.setData(Qt.ItemDataRole.UserRole,r["id"]);self.history.addItem(item)
            self.run_select.addItem(desc,r["id"])
        if self.selected_run:
            i=self.run_select.findData(self.selected_run)
            if i>=0:self.run_select.setCurrentIndex(i)
        self.run_select.blockSignals(False)
        self.selected_run=self.run_select.currentData()
        self.update_release()

    def open_history(self,*args):
        item=self.history.currentItem()
        if item:
            self.selected_run=item.data(Qt.ItemDataRole.UserRole)
            self.run_select.setCurrentIndex(self.run_select.findData(self.selected_run))
            self.go("Evidence Theater")

    def run_changed(self,*args):
        self.selected_run=self.run_select.currentData();self.load_selected()

    def load_selected(self):
        self.timeline.clear();self.graph.clear();self.inspector.clear();self.shot.clear()
        self.shot.setText("Select an observation")
        self.observations=[];self.contracts.clear();self.findings.clear()
        if not self.selected_run:
            self.graph_note.setText("No observations yet.");return
        self.observations=self.store.events(self.selected_run)
        states=[]
        for index,e in enumerate(self.observations):
            self.timeline.addItem(f'{e["seq"]:03d}  {e["kind"]}')
            if e["kind"]=="verdict":
                self.contracts.addItem(e["payload"]["outcome"].upper()+"  •  "+e["payload"]["expected"]+"  /  "+e["payload"]["reason"])
            if e["kind"]=="finding":
                item=QListWidgetItem(e["payload"]["severity"].upper()+"  •  "+e["payload"]["detail"])
                item.setData(Qt.ItemDataRole.UserRole,index);self.findings.addItem(item)
            if e["kind"]=="observation":
                state=e["payload"]["state"];states.append(state)
                self.graph.addItem(f'{len(states):02d}   {state}   •   {e["payload"]["nodes"]} visible nodes')
        self.graph_note.setText(f"{len(set(states))} distinct observed fingerprints / {len(states)} observations. Unknown states are not counted as covered.")
        for i,e in enumerate(self.observations):
            if e["kind"]=="observation":self.timeline.setCurrentRow(i);break
        self.update_release()

    def select_event(self,index):
        if not 0<=index<len(self.observations):return
        e=self.observations[index];self.inspector.setPlainText(json.dumps(e,indent=2,ensure_ascii=False))
        if e["kind"]=="observation":self.show_image(self.shot,e["payload"]["screenshot"])
        else:self.shot.clear();self.shot.setText("No screenshot for this event")

    def update_release(self):
        if self.selected_run:
            r=self.store.report(self.selected_run)
            self.release_detail.setText("Selected campaign: "+r["run"]["state"]+" • evidence integrity: "+
                                        ("verified" if r["evidence_integrity"] else "failed")+
                                        ". Unverified domains prevent certification.")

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
        else:event.accept()

def main():
    app=QApplication(sys.argv);app.setApplicationName("AEGIS Studio")
    w=Studio();w.show()
    if "--smoke" in sys.argv:QTimer.singleShot(300,app.quit)
    return app.exec()

if __name__=="__main__":
    raise SystemExit(main())
