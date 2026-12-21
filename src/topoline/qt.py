# -*- coding: utf-8 -*-
try:
    from PySide6 import QtCore as C, QtGui as G, QtWidgets as W
except ImportError:
    from PySide2 import QtCore as C, QtGui as G, QtWidgets as W

Q = C.Qt
DIGITS = {k:i for i,keys in enumerate(((Q.Key_1,Q.Key_Exclam),(Q.Key_2,Q.Key_At),
          (Q.Key_3,Q.Key_NumberSign),(Q.Key_4,Q.Key_Dollar),(Q.Key_5,Q.Key_Percent))) for k in keys}


class Confirmation(W.QMessageBox):
    """Only plugin confirmations have Y/C bindings. Ignore held keys across dialogs."""
    def setEscapeButton(self, button):
        W.QMessageBox.setEscapeButton(self,button)
        self.negative = button
        self.positive = next(b for b in self.buttons() if b!=button)
        self.positive.setText(self.positive.text()+' (Y)')
        button.setText(button.text()+' (C)')

    def event(self, event):
        if (C is not None and event.type() in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress,C.QEvent.KeyRelease)
                and event.modifiers()==Q.NoModifier and event.key() in (Q.Key_Y,Q.Key_C)):
            event.accept()
            if event.type()==C.QEvent.KeyPress and not event.isAutoRepeat():
                (self.positive if event.key()==Q.Key_Y else self.negative).click()
            return True
        return W.QMessageBox.event(self,event)


def question(parent,title,text,confirm,cancel):
    dialog = Confirmation(parent)
    dialog.setWindowTitle(title)
    dialog.setIcon(W.QMessageBox.Question)
    dialog.setTextFormat(Q.PlainText)
    dialog.setText(text)
    yes = dialog.addButton(confirm,W.QMessageBox.AcceptRole)
    no = dialog.addButton(cancel,W.QMessageBox.RejectRole)
    dialog.setDefaultButton(no)
    dialog.setEscapeButton(no)
    try:
        dialog.exec_()
        return dialog.clickedButton()==yes
    finally:
        dialog.deleteLater()



def shortcut(key, ctrl, shift):
    if key==Q.Key_Escape:
        return 'escape'
    if key==Q.Key_B and not ctrl:
        return 'wheel'
    if key==Q.Key_F and not ctrl:
        return 'face'
    if key==Q.Key_Shift:
        return 'shift'
    if key==Q.Key_Control:
        return 'control'
    if ctrl:
        if key == Q.Key_A and not shift:
            return 'all'
        if key == Q.Key_H and not shift:
            return 'merge'
        if key == Q.Key_Z:
            return 'redo' if shift else 'undo'
        if key == Q.Key_Y:
            return 'redo'
        if key == Q.Key_Tab:
            return 'tab'
    elif shift and key in DIGITS:
        return 'brush%d' % DIGITS[key]
    elif key in (Q.Key_BracketLeft,Q.Key_BraceLeft,Q.Key_BracketRight,Q.Key_BraceRight):
        return 'smaller' if key in (Q.Key_BracketLeft,Q.Key_BraceLeft) else 'larger'
    elif not shift:
        return {Q.Key_E:'extend', Q.Key_D:'extrude', Q.Key_R:'ring',
                Q.Key_C:'bridge', Q.Key_W:'join_weld',
                Q.Key_Return: 'finish', Q.Key_Enter: 'finish', Q.Key_Delete: 'delete',
                Q.Key_Backspace: 'back'}.get(key)
