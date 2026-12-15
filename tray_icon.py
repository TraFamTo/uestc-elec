"""Shared icon and Windows application identity."""
import sys
from PySide6.QtCore import Qt, QPointF
from PySide6.QtGui import QIcon, QPixmap, QPainter, QPolygonF, QColor
from PySide6.QtWidgets import QApplication

def icon():
    pix=QPixmap(128,128)
    pix.fill(Qt.transparent)
    p=QPainter(pix)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    p.setBrush(QColor('#106658'))
    p.drawRoundedRect(2,2,124,124,32,32)
    p.setBrush(QColor('#d2ff86'))
    p.drawPolygon(QPolygonF([QPointF(x,y) for x,y in [(74,9),(23,74),(60,74),(48,119),(106,50),(69,50)]]))
    p.end()
    return QIcon(pix)


def application():
    app=QApplication(sys.argv)
    app.setApplicationName('UestcElec')
    app.setOrganizationName('UestcElec')
    app.setQuitOnLastWindowClosed(False)
    app.setWindowIcon(icon())
    return app
