"""A small practice window for the live test. Writes what was entered to the file given as argument."""
import json
import pathlib
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import (QApplication, QFormLayout, QLabel, QLineEdit, QListWidget, QMenu, QPlainTextEdit, QPushButton,
                               QTableWidget, QTableWidgetItem, QWidget)

app = QApplication(sys.argv)
out = pathlib.Path(sys.argv[1])
window = QWidget()
window.setWindowTitle(next((a[6:] for a in sys.argv[2:] if a.startswith("title:")), "Kris Practice Form"))
window.resize(460, 280)
layout = QFormLayout(window)
name, email, password = QLineEdit(), QLineEdit(), QLineEdit()
password.setEchoMode(QLineEdit.EchoMode.Password)
password.setText("do-not-read-me")
for label, field in (("Name", name), ("Email", email), ("Password", password)):
    field.setAccessibleName(label)
    layout.addRow(label, field)
status = QLabel("Not saved")
save, send = QPushButton("Save"), QPushButton("Send")
log = {"saved": None, "sent": 0}

def on_save():
    log["saved"] = {"name": name.text(), "email": email.text()}
    status.setText("Saved")
    out.write_text(json.dumps(log))

def on_send():
    log["sent"] += 1
    out.write_text(json.dumps(log))

save.clicked.connect(on_save)
send.clicked.connect(on_send)
layout.addRow(save)
layout.addRow(send)
layout.addRow(status)
if "scroll" in sys.argv[2:]:
    rows = QListWidget()
    rows.setAccessibleName("Rows")
    rows.addItems([f"Row {n}" for n in range(1, 101)])

    def on_scroll(value):
        log["scrolled"] = value
        out.write_text(json.dumps(log))

    rows.verticalScrollBar().valueChanged.connect(on_scroll)
    layout.addRow(rows)
    window.resize(460, 520)
if "select" in sys.argv[2:]:
    notes = QPlainTextEdit("Please send the invoice by Friday.\nThank you.")
    notes.setAccessibleName("Notes")
    layout.addRow(notes)
    window.resize(460, 460)

    def on_edit():
        log["notes"] = notes.toPlainText()
        out.write_text(json.dumps(log))

    notes.textChanged.connect(on_edit)

if "grid" in sys.argv[2:]:                  # a small sheet, a list to double-click and a right-click menu
    def note(key, value):
        log[key] = value
        out.write_text(json.dumps(log))

    sheet = QTableWidget(2, 2)
    sheet.setAccessibleName("Sheet")
    sheet.setItem(0, 0, QTableWidgetItem("Rent 5000"))
    sheet.setItem(0, 1, QTableWidgetItem(""))
    sheet.cellChanged.connect(lambda r, c: note("cell", f"{r},{c}={sheet.item(r, c).text()}"))
    layout.addRow(sheet)
    files = QListWidget()
    files.setAccessibleName("Files")
    files.addItems(["Invoice", "Report"])
    files.itemDoubleClicked.connect(lambda item: note("opened", item.text()))
    files.setContextMenuPolicy(Qt.ContextMenuPolicy.CustomContextMenu)

    def menu(point):
        box = QMenu(window)
        box.addAction("Archive it", lambda: note("menu", "Archive it"))
        box.popup(files.mapToGlobal(point))

    files.customContextMenuRequested.connect(menu)
    layout.addRow(files)
    window.resize(460, 620)

twin = next((a[5:] for a in sys.argv[2:] if a.startswith("twin:")), "")
if twin:                                  # a second window of the same program, for two tasks in one app
    other = QWidget()
    other.setWindowTitle(twin)
    other.resize(460, 280)
    rows = QFormLayout(other)
    other_name, other_email = QLineEdit(), QLineEdit()
    other_log, other_out = {"saved": None, "sent": 0}, out.with_name(out.stem + "-twin.json")
    for label, field in (("Name", other_name), ("Email", other_email)):
        field.setAccessibleName(label)
        rows.addRow(label, field)

    def on_other_save():
        other_log["saved"] = {"name": other_name.text(), "email": other_email.text()}
        other_out.write_text(json.dumps(other_log))

    other_save = QPushButton("Save")
    other_save.clicked.connect(on_other_save)
    rows.addRow(other_save)
    other_out.write_text(json.dumps(other_log))
    other.move(900, 120)
    window.move(120, 120)
    other.show()

out.write_text(json.dumps(log))
if "quiet" in sys.argv:                  # appear without taking the keyboard from whoever is working
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
window.show()
if "select" in sys.argv[2:]:
    window.activateWindow()
    notes.setFocus()
    notes.selectAll()
sys.exit(app.exec())
