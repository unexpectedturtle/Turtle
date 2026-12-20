"""report_window.py - a plain window for the full report of a security check."""

from PySide6.QtGui import QFont
from PySide6.QtWidgets import QPlainTextEdit


class ReportWindow(QPlainTextEdit):
    def __init__(self):
        super().__init__()
        self.setReadOnly(True)                     # plain text only: nothing in a report can be a link or a script
        self.setFont(QFont("Consolas", 10))
        self.setStyleSheet("QPlainTextEdit { background: #06101a; color: #e8f4ff; border: none; padding: 12px; }")
        self.resize(880, 620)

    def show_report(self, title: str, text: str):
        self.setWindowTitle(title)
        self.setPlainText(text)
        self.showNormal()
        self.raise_()
        self.activateWindow()
