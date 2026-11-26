import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen
from gui import SICAssemblerWindow


def create_splash():
    pixmap = QPixmap(560, 320)
    pixmap.fill(QColor("#0b1220"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#172554"))
    painter.drawRoundedRect(34, 34, 492, 252, 28, 28)
    painter.setBrush(QColor("#38bdf8"))
    painter.drawRoundedRect(70, 88, 62, 62, 16, 16)
    painter.setPen(QPen(QColor("#0b1220"), 4))
    painter.drawLine(82, 104, 120, 104)
    painter.drawLine(82, 119, 120, 119)
    painter.drawLine(82, 134, 120, 134)
    painter.setPen(QColor("#f8fafc"))
    painter.setFont(QFont("Segoe UI", 25, QFont.Weight.Bold))
    painter.drawText(151, 118, "SIC STUDIO")
    painter.setPen(QColor("#94a3b8"))
    painter.setFont(QFont("Segoe UI", 11))
    painter.drawText(153, 148, "Assembler · SIC / SIC-XE")
    painter.setPen(QColor("#38bdf8"))
    painter.drawText(71, 231, "TWO-PASS ASSEMBLY ENVIRONMENT")
    painter.setPen(QColor("#64748b"))
    painter.drawText(71, 256, "Preparing your workspace…")
    painter.end()
    return pixmap


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SIC Studio")
    splash = QSplashScreen(create_splash())
    splash.show()

    def launch_main_window():
        window = SICAssemblerWindow()
        window.show()
        splash.finish(window)
        app.main_window = window

    QTimer.singleShot(1000, launch_main_window)

    return app.exec()


if __name__ == "__main__":
    raise SystemExit(main())
