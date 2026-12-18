# -*- coding: utf-8 -*-
import os
import sys
sys.path.insert(0, os.path.dirname(__file__))
from test_history import Surface
from topoline.panel import W, Q, show, Problem
from test_interaction import View
from topoline.qt import G, C


class Mock(object):
    error = False

    def parent(self):
        return None

    def read(self):
        if self.error:
            raise Problem('many')
        return Surface()

    def begin(self, ui):
        self.active = True

    def end(self):
        self.active = False

    def draw(self, groups):
        self.groups = groups


def run():
    app = W.QApplication.instance() or W.QApplication([])
    host = Mock()
    p = show(host)
    assert show(host) is p
    app.processEvents()
    assert p.tabs.count() == 3 and p.values == (8, 0, 35., 5., .3)
    p.toggle.click()
    assert p.editing
    view = View()
    def click(x, y):
        p.pointer('press', view, (x,y), False, False, False, False)
        p.pointer('release', view, (x,y))
    for xy in ((0,0), (100,0), (100,100), (0,100)):
        click(*xy)
    p.key('finish')
    assert len(p.sketch.regions) == 1, repr(p.logs)
    click(0,0)
    count = len(p.history.past)
    before = p.sketch.output()
    p.hover(view, (-20,20), False,False,False)
    p.draw_hover()
    assert p.preview.extra and len(p.history.past) == count
    p.pointer('press',view,(0,0),False,False,False,False)
    p.pointer('move',view,(-25,5))
    assert p.sketch.output() != before
    p.pointer('press',view,(-25,5),False,False,False,True)
    p.pointer('release',view,(-25,5))
    assert p.sketch.output() == before and len(p.history.past) == count
    assert p.sketch.chain == [1]
    p.undo.click()
    assert not p.sketch.chain
    count = len(p.history.past)
    p.pointer('press',view,(0,0),False,False,False,False)
    p.pointer('move',view,(-10,0))
    p.pointer('move',view,(100,100))
    p.pointer('release',view,(100,100))
    assert len(p.history.past) == count and p.sketch.output() == before
    p.pointer('press',view,(0,0),False,True,False,False)
    p.pointer('move',view,(1,0))
    assert len(p.preview.extra[0][1][0]) == 33
    p.pointer('press',view,(1,0),False,True,False,True)
    p.pointer('release',view,(1,0))
    assert len(p.history.past) == count and p.sketch.output() == before
    p.table.item(0,1).setText('Lid')
    p.table.item(0,3).setCheckState(Q.Unchecked)
    assert not p.sketch.regions['A1'].visible
    assert not host.groups
    p.undo.click()
    assert p.sketch.regions['A1'].visible
    p.undo.click()
    assert p.sketch.regions['A1'].name == 'A1'
    p.redo.click()
    p.count.setValue(6)
    assert len(p.sketch.output()[1]) == 36
    p.language.setCurrentIndex(1)
    host.error = True
    p.safe(p.load)
    assert p.sketch.regions['A1'].name == 'Lid'
    assert 'only one' in p.console.toPlainText()
    assert not any(u'\u4e00' <= c <= u'\u9fff' for c in p.console.toPlainText())
    assert p.keys.editTriggers() == W.QAbstractItemView.NoEditTriggers
    p.tabs.setCurrentIndex(1)
    app.processEvents()
    if os.getenv('TOPO_UI_IMAGE'):
        p.grab().save(os.getenv('TOPO_UI_IMAGE'))
    p.key('escape')
    assert not p.editing and not host.active
    app.sendEvent(p, G.QKeyEvent(C.QEvent.KeyPress, Q.Key_Z, Q.ControlModifier))
    assert p.count.value() == 8
    host.error = False
    p.load()
    assert not p.sketch.regions
    p.undo.click()
    assert p.sketch.regions['A1'].name == 'Lid'
    p.close()
    assert app._topoline is None
    print('UI PASS')


if __name__ == '__main__':
    run()
