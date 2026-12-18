# -*- coding: utf-8 -*-
try:
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
    from shiboken6 import wrapInstance, isValid
except ImportError:
    from PySide2 import QtCore as C, QtGui as G, QtWidgets as W
    from shiboken2 import wrapInstance, isValid

Q = C.Qt


def shortcut(key, ctrl, shift):
    if ctrl:
        if key == Q.Key_Z:
            return 'redo' if shift else 'undo'
        if key == Q.Key_Y:
            return 'redo'
        if key == Q.Key_Tab:
            return 'tab'
    elif not shift:
        return {Q.Key_Return: 'finish', Q.Key_Enter: 'finish', Q.Key_Delete: 'delete',
                Q.Key_Backspace: 'back', Q.Key_Escape: 'escape'}.get(key)
