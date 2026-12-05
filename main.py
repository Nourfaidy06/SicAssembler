import sys

from PySide6.QtCore import Qt, QTimer
from PySide6.QtGui import QColor, QFont, QPainter, QPen, QPixmap
from PySide6.QtWidgets import QApplication, QSplashScreen
from gui import SICAssemblerWindow


def create_splash():
    pixmap = QPixmap(560, 320)
    pixmap.fill(QColor("#080d18"))
    painter = QPainter(pixmap)
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    painter.setPen(QPen(QColor("#23324b"), 1))
    painter.setBrush(QColor("#0e1729"))
    painter.drawRoundedRect(22, 22, 516, 276, 24, 24)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(QColor("#162a43"))
    painter.drawRoundedRect(58, 72, 68, 68, 18, 18)
    painter.setBrush(QColor("#38bdf8"))
    painter.drawRoundedRect(72, 88, 40, 5, 2, 2)
    painter.drawRoundedRect(72, 101, 31, 5, 2, 2)
    painter.drawRoundedRect(72, 114, 36, 5, 2, 2)
    painter.setPen(QColor("#f8fafc"))
    painter.setFont(QFont("Segoe UI", 26, QFont.Weight.Bold))
    painter.drawText(148, 104, "SIC Studio")
    painter.setPen(QColor("#91a4be"))
    painter.setFont(QFont("Segoe UI", 11))
    painter.drawText(150, 132, "SIC  /  SIC-XE assembler")
    painter.setPen(QColor("#65d5c4"))
    painter.setFont(QFont("Segoe UI", 9, QFont.Weight.Bold))
    painter.drawText(60, 208, "TWO-PASS ASSEMBLY WORKSPACE")
    painter.setPen(QColor("#71829a"))
    painter.setFont(QFont("Segoe UI", 10))
    painter.drawText(60, 244, "Preparing your workspace")
    painter.end()
    return pixmap


class AnimatedSplash(QSplashScreen):
    """Branded splash with a subtle moving progress highlight."""

    def __init__(self):
        super().__init__(create_splash())
        self.phase = 0
        self.animation = QTimer(self)
        self.animation.timeout.connect(self.advance_animation)
        self.animation.start(45)

    def advance_animation(self):
        self.phase = (self.phase + 5) % 440
        self.update()

    def paintEvent(self, event):
        super().paintEvent(event)
        painter = QPainter(self)
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.setBrush(QColor("#172338"))
        painter.drawRoundedRect(60, 264, 440, 4, 2, 2)
        x = 60 + self.phase - 56
        painter.setBrush(QColor("#38bdf8"))
        painter.drawRoundedRect(x, 264, 56, 4, 2, 2)


def main():
    app = QApplication(sys.argv)
    app.setApplicationName("SIC Studio")
    splash = AnimatedSplash()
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
