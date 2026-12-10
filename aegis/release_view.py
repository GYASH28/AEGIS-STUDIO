"""Native release review backed by the local evidence policy."""

import time

from PySide6.QtCore import QRunnable, QThreadPool, Qt, Signal, Slot
from PySide6.QtGui import QColor
from PySide6.QtWidgets import (
    QAbstractItemView, QDialog, QDialogButtonBox, QFileDialog, QFormLayout, QFrame,
    QHeaderView, QHBoxLayout, QLabel, QLineEdit, QMessageBox, QPlainTextEdit, QPushButton,
    QSpinBox, QSplitter, QTableWidget, QTableWidgetItem, QVBoxLayout, QWidget,
)

from .release import evaluate, export_assessment, record_exception, timestamp_text

COLORS = {"verified": "#79ddca", "failed": "#ff9bac", "unverified": "#f2bc82"}


def text(value="", style=None):
    label = QLabel(value)
    label.setTextFormat(Qt.TextFormat.PlainText)
    label.setWordWrap(True)
    if style:
        label.setObjectName(style)
    return label


def section(title):
    panel = QFrame()
    panel.setObjectName("panel")
    layout = QVBoxLayout(panel)
    layout.setContentsMargins(16, 12, 16, 12)
    layout.setSpacing(7)
    layout.addWidget(text(title, "section"))
    return panel, layout


class _ReviewTask(QRunnable):
    def __init__(self, generation, action, ready):
        super().__init__()
        self.generation = generation
        self.action = action
        self.ready = ready

    def run(self):
        try:
            answer = self.action()
        except Exception as exc:
            answer = str(exc)
        self.ready.emit(self.generation, answer)


class ReleaseCockpit(QWidget):
    review_ready = Signal(int, object)

    def __init__(self, store, inspect_apk, import_junit, open_event):
        super().__init__()
        self.store = store
        self.open_event = open_event
        self.generation = 0
        self.review = None
        self.run = None
        self.pool = QThreadPool(self)
        self.pool.setMaxThreadCount(1)
        self.write_pool = QThreadPool(self)
        self.write_pool.setMaxThreadCount(1)
        self.review_ready.connect(self._show_review)
        self.setStyleSheet("""
            QTableWidget#releaseGates { background:#0e172a; border:1px solid #394762;
                gridline-color:#28364e; selection-background-color:#3d315e; }
            QTableWidget#releaseGates::item { padding:4px; }
            QTableWidget#releaseGates:focus { border:2px solid #ab9cff; }
            QFrame#releaseDecision { background:#192238; border:1px solid #475674;
                border-left:3px solid #ba9bff; border-radius:7px; }
            QHeaderView::section { background:#192238; color:#ced6ed; padding:5px;
                border-right:1px solid #34405a; border-bottom:1px solid #34405a; }
        """)
        body = QVBoxLayout(self)
        body.setContentsMargins(18, 12, 18, 13)
        body.setSpacing(9)

        hero = QFrame()
        hero.setObjectName("releaseDecision")
        headline = QHBoxLayout(hero)
        headline.setContentsMargins(13, 7, 13, 7)
        self.decision = text("NOT CERTIFIED", "caution")
        self.context = text("Select a recorded campaign to review its release evidence.", "muted")
        self.context.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        headline.addWidget(self.decision)
        headline.addWidget(self.context, 1)
        self.export_button = QPushButton("Export assessment")
        self.export_button.clicked.connect(self._export)
        headline.addWidget(self.export_button)
        body.addWidget(hero)

        split = QSplitter(Qt.Orientation.Horizontal)
        split.setChildrenCollapsible(False)
        split.setMinimumHeight(277)
        gates, ledger = section("Required gates")
        self.table = QTableWidget(0, 3)
        self.table.setObjectName("releaseGates")
        self.table.setAccessibleName("Release policy gates and evidence")
        self.table.setHorizontalHeaderLabels(["Requirement", "State", "Evidence"])
        self.table.setSelectionBehavior(QAbstractItemView.SelectionBehavior.SelectRows)
        self.table.setSelectionMode(QAbstractItemView.SelectionMode.SingleSelection)
        self.table.setEditTriggers(QAbstractItemView.EditTrigger.NoEditTriggers)
        self.table.verticalHeader().setVisible(False)
        self.table.verticalHeader().setDefaultSectionSize(29)
        self.table.horizontalHeader().setSectionResizeMode(0, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(1, QHeaderView.ResizeMode.ResizeToContents)
        self.table.horizontalHeader().setSectionResizeMode(2, QHeaderView.ResizeMode.Stretch)
        self.table.currentCellChanged.connect(self._show_gate)
        ledger.addWidget(self.table, 1)
        split.addWidget(gates)

        panel, inspector = section("Gate evidence")
        self.gate_title = text("Select a gate", "eyebrow")
        self.gate_detail = text("", "muted")
        self.gate_detail.setTextInteractionFlags(Qt.TextInteractionFlag.TextSelectableByMouse)
        self.exceptions = QPlainTextEdit()
        self.exceptions.setReadOnly(True)
        self.exceptions.setAccessibleName("Recorded exception history for the selected gate")
        self.exceptions.setMinimumHeight(76)
        self.event_button = QPushButton("Open linked evidence")
        self.event_button.clicked.connect(self._open_event)
        self.exception_button = QPushButton("Record exception")
        self.exception_button.clicked.connect(self._record)
        inspector.addWidget(self.gate_title)
        inspector.addWidget(self.gate_detail)
        inspector.addWidget(self.exceptions, 1)
        inspector.addWidget(self.event_button)
        inspector.addWidget(self.exception_button)
        split.addWidget(panel)
        split.setStretchFactor(0, 65)
        split.setStretchFactor(1, 35)
        split.setSizes([648, 350])
        body.addWidget(split, 1)

        reports, supporting = section("Supporting reports")
        self.audit_text = QPlainTextEdit()
        self.audit_text.setReadOnly(True)
        self.audit_text.setPlaceholderText("Local APK screening and imported JUnit results appear here.")
        self.audit_text.setAccessibleName("Supporting report details")
        self.audit_text.setMinimumHeight(56)
        self.audit_text.setMaximumHeight(112)
        self.audit_text.hide()
        self.audit_text.textChanged.connect(lambda: self.audit_text.setVisible(bool(self.audit_text.toPlainText())))
        actions = QHBoxLayout()
        apk_button = QPushButton("Inspect APK signature and manifest")
        apk_button.clicked.connect(inspect_apk)
        junit_button = QPushButton("Import JUnit XML")
        junit_button.clicked.connect(import_junit)
        actions.addWidget(apk_button)
        actions.addWidget(junit_button)
        actions.addStretch()
        supporting.addLayout(actions)
        supporting.addWidget(self.audit_text)
        body.addWidget(reports)
        self._show_review(0, evaluate(store))

    def load(self, run):
        previous = self._selected_gate()
        self.preferred_gate = previous["id"] if previous and run == self.run else None
        self.run = run
        if run is None:
            self.generation += 1
            self.pool.clear()
            self._show_review(self.generation, evaluate(self.store))
        else:
            self._load_task(lambda: evaluate(self.store, run))

    def _load_task(self, action, *, write=False):
        self.generation += 1
        self.pool.clear()
        self.review = None
        self.table.setRowCount(0)
        self.context.setText("Checking the selected campaign and its evidence…")
        self.decision.setText("CHECKING")
        self.export_button.setEnabled(False)
        self._show_gate()
        work = _ReviewTask(self.generation, action, self.review_ready)
        (self.write_pool if write else self.pool).start(work)

    @Slot(int, object)
    def _show_review(self, generation, result):
        if self.generation != generation:
            return
        if isinstance(result, str):
            self.decision.setText("NOT CERTIFIED")
            self.context.setText("Assessment unavailable. " + result)
            return
        self.review = result
        candidate = result["candidate"]
        if candidate:
            blockers = len(result["blockers"])
            self.decision.setText("RELEASE HELD" if blockers else "POLICY SATISFIED")
            identity = candidate["apk_sha256"]
            self.context.setText(f'{candidate["package"]} · {candidate["run"][:12]} · '
                                 f'APK {identity[:12] if identity else "unavailable"} · {blockers} required gates unresolved')
            self.context.setToolTip(f'Run {candidate["run"]}\nAPK SHA-256 {identity or "unavailable"}')
        else:
            self.decision.setText("NOT CERTIFIED")
            self.context.setText("Select a recorded campaign to review its release evidence.")
            self.context.setToolTip("")
        self.export_button.setEnabled(candidate is not None)
        self.table.setRowCount(len(result["gates"]))
        preferred = getattr(self, "preferred_gate", None)
        index = next((i for i, row in enumerate(result["gates"]) if row["id"] == preferred),
                     next((i for i, row in enumerate(result["gates"]) if row["state"] != "verified"), 0))
        for i, row in enumerate(result["gates"]):
            evidence = ", ".join(f'#{sequence}' for sequence in row["sequences"]) or "Evidence required"
            for col, value in enumerate((row["title"], row["state"].capitalize(), evidence)):
                item = QTableWidgetItem(value)
                item.setToolTip(row["detail"])
                if col == 1:
                    item.setForeground(QColor(COLORS[row["state"]]))
                self.table.setItem(i, col, item)
        self.table.setCurrentCell(index, 0)
        self._show_gate()

    def _selected_gate(self):
        if self.review and 0 <= self.table.currentRow() < len(self.review["gates"]):
            return self.review["gates"][self.table.currentRow()]
        return None

    def _show_gate(self, *_):
        row = self._selected_gate()
        self.gate_title.setText(row["title"] if row else "Select a gate")
        self.gate_detail.setText(row["detail"] if row else "")
        attached = [item for item in self.review["exceptions"] if row and item["gate_id"] == row["id"]] if self.review else []
        self.exceptions.setPlainText("\n\n".join(f'{item["status"].capitalize()} · {item["owner"]}\n'
                                                f'Expires {timestamp_text(item["expires"])}\n{item["reason"]}'
                                                for item in attached) if attached else "No exception recorded.")
        self.event_button.setEnabled(bool(row and row["sequences"]))
        self.exception_button.setEnabled(bool(row and row["id"] != "integrity" and row["state"] != "verified"
                                              and self.review["gates"][0]["state"] == "verified"))

    def _open_event(self):
        row = self._selected_gate()
        if row and row["sequences"]:
            self.open_event(self.run, row["sequences"][-1])

    def _export(self):
        if not self.review or not self.review["candidate"]:
            return
        path, _ = QFileDialog.getSaveFileName(self, "Export release assessment", "aegis-release-assessment.json", "JSON (*.json)")
        if path:
            try:
                export_assessment(self.review, path)
            except OSError as exc:
                QMessageBox.warning(self, "Export unavailable", str(exc))

    def _record(self):
        row = self._selected_gate()
        if not row or not self.exception_button.isEnabled():
            return
        run, key = self.run, row["id"]
        dialog = QDialog(self)
        dialog.setWindowTitle("Record exception")
        form = QFormLayout(dialog)
        owner = QLineEdit()
        owner.setMaxLength(120)
        reason = QPlainTextEdit()
        reason.setAccessibleName("Exception reason")
        days = QSpinBox()
        days.setRange(1, 365)
        days.setValue(7)
        form.addRow("Gate", text(row["title"]))
        form.addRow("Owner", owner)
        form.addRow("Reason", reason)
        form.addRow("Expires in days", days)
        form.addRow(text("The original gate remains unresolved. The record is scoped to this run and APK.", "muted"))
        buttons = QDialogButtonBox(QDialogButtonBox.StandardButton.Save | QDialogButtonBox.StandardButton.Cancel)
        buttons.accepted.connect(dialog.accept)
        buttons.rejected.connect(dialog.reject)
        form.addRow(buttons)
        if dialog.exec():
            explanation = reason.toPlainText().strip()
            reviewer = owner.text().strip()
            if not reviewer or not 1 <= len(explanation) <= 2000:
                QMessageBox.warning(self, "Exception unavailable", "Enter an owner and a reason of up to 2000 characters.")
                return
            self.preferred_gate = key
            expires = time.time() + days.value() * 86400

            def save():
                record_exception(self.store, run, key, reviewer, explanation, expires)
                return evaluate(self.store, run)

            self._load_task(save, write=True)
