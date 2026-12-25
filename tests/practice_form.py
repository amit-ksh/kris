"""A small practice window for the live test. Writes what was entered to the file given as argument."""
import json
import pathlib
import sys

from PySide6.QtCore import Qt
from PySide6.QtWidgets import QApplication, QFormLayout, QLabel, QLineEdit, QListWidget, QPlainTextEdit, QPushButton, QWidget

app = QApplication(sys.argv)
out = pathlib.Path(sys.argv[1])
window = QWidget()
window.setWindowTitle("Kris Practice Form")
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

out.write_text(json.dumps(log))
if "quiet" in sys.argv:                  # appear without taking the keyboard from whoever is working
    window.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
window.show()
if "select" in sys.argv[2:]:
    window.activateWindow()
    notes.setFocus()
    notes.selectAll()
sys.exit(app.exec())
