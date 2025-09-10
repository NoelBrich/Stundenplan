"""
Stundenplan-Builder mit Drag & Drop in PyQt6

Funktionen (MVP):
- Linke Seitenleiste: Modul-Baum (Ordner). Unter jedem Modul: Termine (Karten-Vorlagen) mit Titel, Typ, Dauer.
- Buttons: Modul hinzufügen, Termin hinzufügen, Löschen.
- Drag & Drop: Termine aus dem Baum in den Stundenplan (Mo–Fr, 8–20 Uhr) ziehen.
- Karten werden als mehrzeilige Zellen (via setSpan) dargestellt; Rechtsklick > Löschen.
- Keine externen Abhängigkeiten außer PyQt6.

Start:
  pip install PyQt6
  python stundenplan.py
"""
from __future__ import annotations
from PyQt6 import QtCore, QtGui, QtWidgets
from dataclasses import dataclass
import json

# --------- Konfiguration ---------
DAYS = ["Mo", "Di", "Mi", "Do", "Fr"]
# Start-/Endzeit des Rasters
START_HOUR = 8
START_MIN = 0
END_HOUR = 20  # exklusiv
END_MIN = 0
# Slot-Länge in Minuten (z.B. 90 für 1,5 Stunden)
SLOT_MINUTES = 90
MIME_EVENT = "application/x-event"

# ---- Zeit-Helfer ----
def minutes_total(h: int, m: int) -> int:
    return h * 60 + m

def slot_count() -> int:
    total = minutes_total(END_HOUR, END_MIN) - minutes_total(START_HOUR, START_MIN)
    return max(1, total // SLOT_MINUTES)

def slot_label(i: int) -> str:
    base = minutes_total(START_HOUR, START_MIN) + i * SLOT_MINUTES
    h = base // 60
    m = base % 60
    return f"{h:02d}:{m:02d}"

@dataclass
class EventDef:
    title: str
    kind: str  # Praktikum, Übung, Seminar, Vorlesung, …
    duration: int  # in Stunden (Anzahl Zeilen)
    module: str
    color: str  # Hex, z.B. "#8ecae6"

    def to_mime(self) -> bytes:
        return json.dumps(self.__dict__).encode("utf-8")

    @staticmethod
    def from_mime(data: bytes) -> "EventDef":
        d = json.loads(data.decode("utf-8"))
        return EventDef(**d)

# --------- Widgets ---------
class ModuleTree(QtWidgets.QTreeWidget):
    def __init__(self, parent=None):
        super().__init__(parent)
        self.setHeaderHidden(True)
        self.setDragEnabled(True)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.SingleSelection)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)

    def _context_menu(self, pos):
        item = self.itemAt(pos)
        menu = QtWidgets.QMenu(self)
        act_mod = menu.addAction("Modul hinzufügen…")
        act_term = menu.addAction("Termin hinzufügen…")
        act_del  = menu.addAction("Ausgewähltes löschen")
        action = menu.exec(self.mapToGlobal(pos))
        if action == act_mod:
            self.parent().add_module()
        elif action == act_term:
            self.parent().add_appointment()
        elif action == act_del and item:
            parent = item.parent()
            if parent:
                parent.removeChild(item)
            else:
                idx = self.indexOfTopLevelItem(item)
                self.takeTopLevelItem(idx)

    def startDrag(self, actions):
        item = self.currentItem()
        if not item:
            return
        # Nur Blätter (Termine) sind ziehbar; Module (Ordner) nicht
        if item.childCount() > 0:
            return
        ev = item.data(0, QtCore.Qt.ItemDataRole.UserRole)
        if not isinstance(ev, EventDef):
            return
        md = QtCore.QMimeData()
        md.setData(MIME_EVENT, ev.to_mime())
        drag = QtGui.QDrag(self)
        drag.setMimeData(md)
        # Pixmap für hübsches Drag-Preview
        pix = QtGui.QPixmap(180, 36)
        pix.fill(QtGui.QColor(ev.color))
        p = QtGui.QPainter(pix)
        p.setPen(QtGui.QColor("black"))
        p.drawText(pix.rect().adjusted(6, 0, -6, 0), QtCore.Qt.AlignmentFlag.AlignVCenter | QtCore.Qt.AlignmentFlag.AlignLeft, f"{ev.title} ({ev.kind})")
        p.end()
        drag.setPixmap(pix)
        drag.exec()

class Timetable(QtWidgets.QTableWidget):
    def __init__(self, parent=None):
        super().__init__(slot_count(), len(DAYS), parent)
        self.setHorizontalHeaderLabels(DAYS)
        self.setVerticalHeaderLabels([slot_label(i) for i in range(self.rowCount())])
        self.verticalHeader().setDefaultSectionSize(44)
        self.horizontalHeader().setDefaultSectionSize(140)
        self.setEditTriggers(QtWidgets.QAbstractItemView.EditTrigger.NoEditTriggers)
        self.setSelectionMode(QtWidgets.QAbstractItemView.SelectionMode.NoSelection)
        self.setAcceptDrops(True)
        self.setDragDropMode(QtWidgets.QAbstractItemView.DragDropMode.DropOnly)
        self.setContextMenuPolicy(QtCore.Qt.ContextMenuPolicy.CustomContextMenu)
        self.customContextMenuRequested.connect(self._context_menu)
        # Leere Items für Drop-Target
        for r in range(self.rowCount()):
            for c in range(self.columnCount()):
                self.setItem(r, c, QtWidgets.QTableWidgetItem(""))

    # ---- Drag & Drop ----
    def dragEnterEvent(self, e: QtGui.QDragEnterEvent):
        if e.mimeData().hasFormat(MIME_EVENT):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dragMoveEvent(self, e: QtGui.QDragMoveEvent):
        if e.mimeData().hasFormat(MIME_EVENT):
            e.acceptProposedAction()
        else:
            e.ignore()

    def dropEvent(self, e: QtGui.QDropEvent):
        if not e.mimeData().hasFormat(MIME_EVENT):
            e.ignore()
            return
        # PyQt6: position() liefert QPointF
        pos = e.position().toPoint()
        idx = self.indexAt(pos)
        if not idx.isValid():
            e.ignore()
            return
        # QByteArray -> bytes
        ev = EventDef.from_mime(bytes(e.mimeData().data(MIME_EVENT)))
        row = idx.row()
        col = idx.column()
        # Check: passt die Dauer bis END_HOUR?
        if row + ev.duration > self.rowCount():
            QtWidgets.QMessageBox.warning(self, "Außerhalb des Plans", "Die Dauer überschreitet das Ende des Tages.")
            e.ignore()
            return
        # Platzprüfung: belegt, inkl. Spans die oberhalb beginnen
        for r in range(row, row + ev.duration):
            if self._event_top_left(r, col) is not None:
                QtWidgets.QMessageBox.warning(self, "Belegt", "In diesem Zeitfenster liegt bereits ein Termin.")
                e.ignore()
                return
        self._place_event(row, col, ev)
        e.acceptProposedAction()

    def _place_event(self, row: int, col: int, ev: EventDef):
        self.setSpan(row, col, ev.duration, 1)
        card = EventCard(ev, parent=self)
        self.setCellWidget(row, col, card)

    def _context_menu(self, pos: QtCore.QPoint):
        idx = self.indexAt(pos)
        if not idx.isValid():
            return
        r, c = idx.row(), idx.column()
        top_left = self._event_top_left(r, c)
        if top_left is None:
            return
        r0, c0 = top_left
        widget = self.cellWidget(r0, c0)
        if widget is None:
            return
        menu = QtWidgets.QMenu(self)
        act_del = menu.addAction("Termin entfernen")
        act = menu.exec(self.viewport().mapToGlobal(pos))
        if act == act_del:
            span_rows = max(1, self.rowSpan(r0, c0))
            self.removeCellWidget(r0, c0)
            self.setSpan(r0, c0, 1, 1)
            for rr in range(r0, r0 + span_rows):
                if not self.item(rr, c0):
                    self.setItem(rr, c0, QtWidgets.QTableWidgetItem(""))

    def _event_top_left(self, row: int, col: int):
        """Wenn eine Karte (Widget) die Zelle (row,col) bedeckt, gib deren Startzelle (r0,col) zurück, sonst None."""
        # 1) Beginnt genau hier eine Karte?
        if self.cellWidget(row, col) is not None:
            return (row, col)
        # 2) Suche oberhalb nach einem Start, dessen Span bis hierhin reicht
        for r0 in range(row - 1, -1, -1):
            w0 = self.cellWidget(r0, col)
            if w0 is None:
                continue
            span = self.rowSpan(r0, col)
            if span < 1:
                span = 1
            if r0 <= row < r0 + span:
                return (r0, col)
        return None

class EventCard(QtWidgets.QFrame):
    def __init__(self, ev: EventDef, parent=None):
        super().__init__(parent)
        self.ev = ev
        self.setFrameShape(QtWidgets.QFrame.Shape.StyledPanel)
        self.setStyleSheet(f"background-color: {ev.color}; border-radius: 8px;")
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(8, 6, 8, 6)
        title = QtWidgets.QLabel(f"<b>{ev.title}</b>")
        title.setTextFormat(QtCore.Qt.TextFormat.RichText)
        meta = QtWidgets.QLabel(f"{ev.kind} · {ev.module}")
        meta.setWordWrap(True)
        layout.addWidget(title)
        layout.addWidget(meta)
        # Dauer hübsch formatiert (Slots -> hh:mm)
        mins = max(1, int(ev.duration)) * SLOT_MINUTES
        hh, mm = mins // 60, mins % 60
        dur_txt = f"{hh}h" if mm == 0 else f"{hh}h {mm}m" if hh > 0 else f"{mm}m"
        self.setToolTip(f"{ev.title} ({ev.kind}) – {dur_txt}\nModul: {ev.module}")


# --------- Hauptfenster ---------
class MainWindow(QtWidgets.QMainWindow):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Stundenplan-Builder (PyQt6)")
        self.resize(1100, 700)

        splitter = QtWidgets.QSplitter()
        splitter.setChildrenCollapsible(False)
        self.setCentralWidget(splitter)

        # Linke Leiste (Module/Termine)
        left = QtWidgets.QWidget()
        left_layout = QtWidgets.QVBoxLayout(left)
        left_layout.setContentsMargins(8, 8, 8, 8)

        self.tree = ModuleTree()
        left_layout.addWidget(self.tree, 1)

        btns = QtWidgets.QHBoxLayout()
        self.btn_add_mod = QtWidgets.QPushButton("Modul +")
        self.btn_add_term = QtWidgets.QPushButton("Termin +")
        self.btn_del = QtWidgets.QPushButton("Löschen")
        self.btn_add_mod.clicked.connect(self.add_module)
        self.btn_add_term.clicked.connect(self.add_appointment)
        self.btn_del.clicked.connect(self.delete_selected)
        btns.addWidget(self.btn_add_mod)
        btns.addWidget(self.btn_add_term)
        btns.addWidget(self.btn_del)
        left_layout.addLayout(btns)

        splitter.addWidget(left)

        # Stundenplan
        self.table = Timetable()
        splitter.addWidget(self.table)
        splitter.setStretchFactor(1, 1)

        # Menü
        self._setup_menu()

        self._seed_demo()

    # ---- Aktionen ----
    def add_module(self):
        name, ok = QtWidgets.QInputDialog.getText(self, "Neues Modul", "Modulname:")
        if not ok or not name.strip():
            return
        color = QtWidgets.QColorDialog.getColor(QtGui.QColor("#cde8ff"), self, "Modulfarbe wählen")
        if not color.isValid():
            color = QtGui.QColor("#cde8ff")
        mod_item = QtWidgets.QTreeWidgetItem([name.strip()])
        mod_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"color": color.name()})
        mod_item.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DirIcon))
        self.tree.addTopLevelItem(mod_item)
        self.tree.expandAll()

    def add_appointment(self):
        try:
            item = self.tree.currentItem()
            if not item:
                QtWidgets.QMessageBox.information(self, "Kein Modul gewählt", "Bitte zuerst ein Modul auswählen.")
                return
            module_item = item.parent() if item.parent() else item
            module = module_item.text(0)
            data = module_item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            if not isinstance(data, dict):
                data = {"color": "#cde8ff"}
            module_color = data.get("color", "#cde8ff")

            title, ok1 = QtWidgets.QInputDialog.getText(self, "Neuer Termin", "Titel (z.B. Lineare Algebra):")
            if not ok1 or not title.strip():
                return
            kinds = ["Vorlesung", "Übung", "Praktikum", "Seminar", "Sprechstunde"]
            kind, ok2 = QtWidgets.QInputDialog.getItem(self, "Typ", "Art:", kinds, 0, False)
            if not ok2:
                return
            max_slots = self.table.rowCount()
            duration, ok3 = QtWidgets.QInputDialog.getInt(self, "Dauer", f"Dauer (in Slots à {SLOT_MINUTES} Minuten):", 1, 1, max_slots)
            if not ok3:
                return

            ev = EventDef(title=title.strip(), kind=kind, duration=duration, module=module, color=module_color)
            child = QtWidgets.QTreeWidgetItem([f"{title} ({kind}, {duration}h)"])
            child.setData(0, QtCore.Qt.ItemDataRole.UserRole, ev)
            child.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileIcon))
            module_item.addChild(child)
            module_item.setExpanded(True)
        except Exception as ex:
            import traceback
            QtWidgets.QMessageBox.critical(self, "Fehler beim Hinzufügen", f"{ex}{traceback.format_exc()}")
            raise

    def delete_selected(self):
        item = self.tree.currentItem()
        if not item:
            return
        parent = item.parent()
        if parent:
            parent.removeChild(item)
        else:
            idx = self.tree.indexOfTopLevelItem(item)
            self.tree.takeTopLevelItem(idx)

    def _setup_menu(self):
        bar = self.menuBar()
        filem = bar.addMenu("Datei")
        act_save = QtGui.QAction("Speichern…", self)
        act_load = QtGui.QAction("Öffnen…", self)
        act_export = QtGui.QAction("Als PNG exportieren…", self)
        act_new = QtGui.QAction("Neu", self)
        act_save.triggered.connect(self.save_plan)
        act_load.triggered.connect(self.load_plan)
        act_export.triggered.connect(self.export_png)
        act_new.triggered.connect(self.new_plan)
        filem.addAction(act_new)
        filem.addSeparator()
        filem.addAction(act_save)
        filem.addAction(act_load)
        filem.addSeparator()
        filem.addAction(act_export)

    def new_plan(self):
        # alles zurücksetzen
        self.tree.clear()
        self._clear_timetable()

    def save_plan(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Stundenplan speichern", "stundenplan.json", "JSON (*.json)")
        if not path:
            return
        data = {
            "days": DAYS,
            "start_hour": START_HOUR,
            "end_hour": END_HOUR,
            "modules": self._serialize_modules(),
            "placements": self._collect_placements(),
        }
        try:
            with open(path, "w", encoding="utf-8") as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
        except Exception as ex:
            QtWidgets.QMessageBox.critical(self, "Speichern fehlgeschlagen", str(ex))

    def load_plan(self):
        path, _ = QtWidgets.QFileDialog.getOpenFileName(self, "Stundenplan öffnen", "", "JSON (*.json)")
        if not path:
            return
        try:
            with open(path, "r", encoding="utf-8") as f:
                data = json.load(f)
        except Exception as ex:
            QtWidgets.QMessageBox.critical(self, "Öffnen fehlgeschlagen", str(ex))
            return
        # optional: prüfen, ob Grid passt
        if data.get("start_hour") != START_HOUR or data.get("end_hour") != END_HOUR or data.get("days") != DAYS:
            QtWidgets.QMessageBox.warning(self, "Hinweis", "Die Datei hat andere Rasterdaten (Tage/Zeiten). Ich lade trotzdem – Positionen werden relativ gesetzt.")
        # Baum aufbauen
        self.tree.clear()
        mod_index = {}
        for m in data.get("modules", []):
            name = m.get("name", "Modul")
            color = m.get("color", "#cde8ff")
            mod_item = QtWidgets.QTreeWidgetItem([name])
            mod_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"color": color})
            mod_item.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DirIcon))
            self.tree.addTopLevelItem(mod_item)
            mod_index[name] = mod_item
            for evd in m.get("events", []):
                ev = EventDef(
                    title=evd.get("title", ""),
                    kind=evd.get("kind", "Vorlesung"),
                    duration=int(evd.get("duration", 1)),
                    module=name,
                    color=color,
                )
                child = QtWidgets.QTreeWidgetItem([f"{ev.title} ({ev.kind}, {ev.duration}h)"])
                child.setData(0, QtCore.Qt.ItemDataRole.UserRole, ev)
                child.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileIcon))
                mod_item.addChild(child)
        self.tree.expandAll()
        # Plan setzen
        self._clear_timetable()
        for p in data.get("placements", []):
            day = int(p.get("day", 0))
            start_row = int(p.get("row", 0))
            evd = p.get("event", {})
            ev = EventDef(
                title=evd.get("title", ""),
                kind=evd.get("kind", "Vorlesung"),
                duration=int(evd.get("duration", 1)),
                module=evd.get("module", ""),
                color=evd.get("color", "#cde8ff"),
            )
            # Grenzen prüfen
            if 0 <= day < len(DAYS) and 0 <= start_row < (END_HOUR - START_HOUR):
                self.table._place_event(start_row, day, ev)

    def export_png(self):
        path, _ = QtWidgets.QFileDialog.getSaveFileName(self, "Als PNG exportieren", "stundenplan.png", "PNG (*.png)")
        if not path:
            return
        # Tabelle rendern
        pix = self.table.grab()
        pix.save(path, "PNG")

    def _serialize_modules(self):
        modules = []
        for i in range(self.tree.topLevelItemCount()):
            mod_item = self.tree.topLevelItem(i)
            name = mod_item.text(0)
            data = mod_item.data(0, QtCore.Qt.ItemDataRole.UserRole)
            color = (data or {}).get("color", "#cde8ff")
            events = []
            for j in range(mod_item.childCount()):
                ch = mod_item.child(j)
                ev: EventDef = ch.data(0, QtCore.Qt.ItemDataRole.UserRole)
                if isinstance(ev, EventDef):
                    events.append({
                        "title": ev.title,
                        "kind": ev.kind,
                        "duration": int(ev.duration),
                    })
            modules.append({"name": name, "color": color, "events": events})
        return modules

    def _collect_placements(self):
        placements = []
        r = 0
        while r < self.table.rowCount():
            for c in range(self.table.columnCount()):
                w = self.table.cellWidget(r, c)
                if w is not None and isinstance(w, EventCard):
                    span = max(1, self.table.rowSpan(r, c))
                    ev = w.ev
                    placements.append({
                        "day": c,
                        "row": r,
                        "event": {
                            "title": ev.title,
                            "kind": ev.kind,
                            "duration": int(span),
                            "module": ev.module,
                            "color": ev.color,
                        },
                    })
            r += 1
        return placements

    def _clear_timetable(self):
        # remove all widgets and spans
        for r in range(self.table.rowCount()):
            for c in range(self.table.columnCount()):
                if self.table.cellWidget(r, c) is not None:
                    self.table.removeCellWidget(r, c)
                if self.table.rowSpan(r, c) != 1 or self.table.columnSpan(r, c) != 1:
                    self.table.setSpan(r, c, 1, 1)
                if not self.table.item(r, c):
                    self.table.setItem(r, c, QtWidgets.QTableWidgetItem(""))

    def _seed_demo(self):
        # Beispielmodule + Termine
        def add_mod(name: str, color: str):
            mod_item = QtWidgets.QTreeWidgetItem([name])
            mod_item.setData(0, QtCore.Qt.ItemDataRole.UserRole, {"color": color})
            mod_item.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_DirIcon))
            self.tree.addTopLevelItem(mod_item)
            return mod_item
        def add_term(mod_item: QtWidgets.QTreeWidgetItem, title: str, kind: str, dur: int):
            ev = EventDef(title=title, kind=kind, duration=dur, module=mod_item.text(0), color=mod_item.data(0, QtCore.Qt.ItemDataRole.UserRole)["color"])
            child = QtWidgets.QTreeWidgetItem([f"{title} ({kind}, {dur}h)"])
            child.setData(0, QtCore.Qt.ItemDataRole.UserRole, ev)
            child.setIcon(0, self.style().standardIcon(QtWidgets.QStyle.StandardPixmap.SP_FileIcon))
            mod_item.addChild(child)
        m1 = add_mod("Informatik I", "#caf0f8")
        add_term(m1, "Programmieren", "Übung", 1)   # 1 Slot = 90min
        add_term(m1, "Projekt", "Praktikum", 2)
        m2 = add_mod("Mathe A", "#ffd6a5")
        add_term(m2, "Lineare Algebra", "Vorlesung", 1)
        add_term(m2, "Tutorium", "Übung", 1)
        self.tree.expandAll()

if __name__ == "__main__":
    app = QtWidgets.QApplication([])
    w = MainWindow()
    w.show()
    app.exec()

