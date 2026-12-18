# -*- coding: utf-8 -*-
from __future__ import unicode_literals
from collections import deque
from .qt import Q, C, W, shortcut
from .model import Sketch
from .interaction import Gesture, Preview, FOCUS, ring
from .geometry import Problem
from .history import History, Frame
from .labels import TEXT, KEYS


class Panel(W.QWidget):
    def __init__(self, host):
        W.QWidget.__init__(self, host.parent(), Q.Tool)
        self.setAttribute(Q.WA_DeleteOnClose)
        self.host = host
        self.editing = self.sync = False
        self.sketch = self.preview = self.pending = self.rubber = None
        self.gesture = Gesture(self)
        self.hover_timer = C.QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self.draw_hover)
        self.hint_pos = None
        self.lang = 0
        self.logs = deque(maxlen=100)
        self.history = History()
        self.labels = []
        self.setObjectName('TopoLine')
        self.setStyleSheet("""
        #TopoLine, #TopoLine * {font-family:"Microsoft YaHei UI"; font-size:12px;}
        QWidget#TopoLine { background:#282c32; }
        #TopoLine QLabel { color:#e1e6ed; }
        #TopoLine QLabel#brand {font-size:14px; font-weight:bold;}
        #TopoLine QPushButton, #TopoLine QComboBox, #TopoLine QAbstractSpinBox {
            border:1px solid #515861; border-radius:4px; min-height:20px;
            color:#eef2f5; background:#383e46; padding:0 4px;}
        #TopoLine QPushButton:hover {background:#49535d;}
        #TopoLine QPushButton:disabled {color:#868e98;}
        #TopoLine QPushButton#primary {background:#61d6bc; color:#132e2a; font-weight:bold; min-height:24px;}
        #TopoLine QPushButton#primary:hover {background:#80e4cd;}
        #TopoLine QTabBar::tab {padding:2px 7px; background:#30353c; color:#bdc7d3;}
        #TopoLine QTabBar::tab:selected {color:#82e1cb; border-bottom:2px solid #61d6bc;}
        #TopoLine QTabWidget::pane {border:1px solid #444b54;}
        #TopoLine QTableWidget, #TopoLine QPlainTextEdit {color:#e1e6ed; background:#21252b;
            border:1px solid #414850; selection-background-color:#30665e;}
        #TopoLine QHeaderView::section {background:#393f48; color:#dbe2e9; border:0; padding:4px;}
        """)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(7, 6, 7, 6)
        layout.setSpacing(4)
        header = W.QHBoxLayout()
        layout.addLayout(header)
        title = self.label('title')
        title.setObjectName('brand')
        header.addWidget(title, 1)
        self.undo = self.button(header, 'undo', lambda: self.travel(False))
        self.redo = self.button(header, 'redo', lambda: self.travel(True))
        self.language = W.QComboBox()
        self.language.addItems(['中文', 'English'])
        self.language.setFixedWidth(78)
        self.undo.setFixedWidth(46)
        self.redo.setFixedWidth(46)
        header.addWidget(self.language)
        model = W.QHBoxLayout()
        layout.addLayout(model)
        self.model = W.QLabel()
        self.model.setTextFormat(Q.PlainText)
        self.model.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Preferred)
        model.addWidget(self.model, 1)
        self.button(model, 'load', self.load)
        self.toggle = self.button(model, 'start', self.switch)
        self.tabs = W.QTabWidget()
        self.tabs.tabBar().setExpanding(True)
        layout.addWidget(self.tabs, 1)
        form = self.page(W.QGridLayout)
        self.count = W.QSpinBox()
        self.count.setRange(1, 128)
        self.count.setValue(8)
        self.rule = W.QComboBox()
        self.rule.addItems(['', ''])
        self.angle = self.number(35, 0, 180, 1, '°')
        self.radius = self.number(5, .1, 100, .5, '%')
        self.power = self.number(.3, 0, 1, .05, '')
        self.params = [self.count, self.rule, self.angle, self.radius, self.power]
        for i, key in enumerate(('segments', 'rule', 'angle', 'size', 'strength')):
            field = self.params[i]
            form.addWidget(self.label(key), i, 0)
            form.addWidget(field, i, 1)
            if field == self.rule:
                field.currentIndexChanged.connect(self.parameters)
            else:
                field.setKeyboardTracking(False)
                field.valueChanged.connect(self.parameters)
        form.setColumnStretch(1, 1)
        form.setRowStretch(5, 1)
        self.values = self.read_values()
        area = self.page(W.QVBoxLayout)
        self.table = self.table_widget(area, 5)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(W.QAbstractItemView.DoubleClicked)
        self.table.itemChanged.connect(self.cell)
        self.table.itemSelectionChanged.connect(self.choose)
        for key in ('mirror', 'remove', 'merge', 'rebuild'):
            self.button(area, key, lambda action=key: self.region(action))
        self.keys = self.table_widget(self.page(W.QVBoxLayout), 3)
        self.keys.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.keys.setSelectionMode(W.QAbstractItemView.NoSelection)
        self.button(layout, 'generate', self.generate).setObjectName('primary')
        self.console = W.QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setFixedHeight(58)
        layout.addWidget(self.console)
        self.language.currentIndexChanged.connect(self.translate)
        self.translate(0)
        self.log('hint')
        self.tabs.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Ignored)
        self.tabs.currentChanged.connect(self.fit_page)
        self.resize(322, 316)
        self.fit_page(0)

    def fit_page(self, index):
        self.clear_hover()
        height = 316 if index == 0 else 377
        self.tabs.setMinimumHeight(154 if index == 0 else 213)
        if self.height() <= 388:
            self.resize(self.width(), height)

    def label(self, key):
        obj = W.QLabel()
        self.labels.append((obj, key))
        return obj

    def button(self, row, key, action):
        button = W.QPushButton()
        button.setFocusPolicy(Q.NoFocus)
        button.clicked.connect(lambda checked=False: self.safe(action))
        self.labels.append((button, key))
        row.addWidget(button)
        return button

    def page(self, kind):
        widget = W.QWidget()
        self.tabs.addTab(widget, '')
        layout = kind(widget)
        layout.setContentsMargins(5, 5, 5, 5)
        layout.setSpacing(3)
        return layout

    @staticmethod
    def number(value, low, high, step, suffix):
        box = W.QDoubleSpinBox()
        box.setRange(low, high)
        box.setSingleStep(step)
        box.setDecimals(2 if step < .1 else 1)
        box.setValue(value)
        box.setSuffix(suffix)
        return box

    @staticmethod
    def table_widget(layout, columns):
        table = W.QTableWidget(0, columns)
        table.verticalHeader().hide()
        table.verticalHeader().setDefaultSectionSize(21)
        table.setShowGrid(False)
        head = table.horizontalHeader()
        head.setSectionResizeMode(W.QHeaderView.ResizeToContents)
        head.setSectionResizeMode(1, W.QHeaderView.Stretch)
        table.setMinimumHeight(84)
        layout.addWidget(table, 1)
        return table

    def t(self, key):
        return TEXT[key][self.lang]

    def translate(self, index):
        self.lang = index
        self.setWindowTitle(self.t('title'))
        for obj, key in self.labels:
            obj.setText(self.t(key))
        for i, key in enumerate(('pen', 'areas', 'keys')):
            self.tabs.setTabText(i, self.t(key))
        self.rule.setItemText(0, self.t('equal'))
        self.rule.setItemText(1, self.t('fixed'))
        self.table.setHorizontalHeaderLabels([self.t(k) for k in ('id','name','status','visible','lock')])
        self.keys.setHorizontalHeaderLabels([self.t(k) for k in ('keys','action','scope')])
        self.keys.setRowCount(len(KEYS))
        for row, (gesture, action, scope) in enumerate(KEYS):
            for c, text in enumerate((gesture[index], action[index], self.t(scope))):
                item = W.QTableWidgetItem(text)
                item.setFlags(Q.ItemIsEnabled)
                self.keys.setItem(row, c, item)
        self.keys.horizontalHeader().setSectionResizeMode(0, W.QHeaderView.Fixed)
        self.keys.setColumnWidth(0, 97)
        self.keys.resizeRowsToContents()
        self.console.setPlainText('')
        for record in self.logs:
            self.console.appendPlainText(self.message(*record))
        self.refresh()

    def message(self, key, args):
        if key in ('history', 'unavailable', 'done'):
            args = (self.t(args[0]),)+args[1:]
        return self.t(key).format(*args)

    def log(self, key, *args):
        self.logs.append((key, args))
        if self.console.document().blockCount() > 100:
            self.console.clear()
            for record in self.logs:
                self.console.appendPlainText(self.message(*record))
        else:
            self.console.appendPlainText(self.message(key, args))

    def safe(self, fn, *args):
        try:
            return fn(*args)
        except Problem as exc:
            self.log(exc.args[0])
        except Exception as exc:
            import traceback
            line = traceback.extract_tb(__import__('sys').exc_info()[2])[-1]
            self.log('failed', '%s · %s L%d' % (type(exc).__name__, line[2], line[1]))

    def frame(self):
        return Frame(self.sketch, self.values)

    def remember(self, before, command=None):
        self.history.push(before, self.frame(), command)
        self.buttons()

    def buttons(self):
        self.undo.setEnabled(bool(self.history.past))
        self.redo.setEnabled(bool(self.history.future))
        self.toggle.setText(self.t('stop' if self.editing else 'start'))

    def travel(self, redo):
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
            return
        self.end_gesture()
        state = self.history.step(redo)
        key = 'redo' if redo else 'undo'
        if state is None:
            self.log('unavailable', key)
            return
        sketch, values = state
        if self.editing and (not sketch or sketch.surface is not self.sketch.surface):
            self.stop()
        self.sketch = sketch
        self.preview = Preview(sketch) if sketch else None
        self.set_values(values)
        self.refresh()
        self.log('history', key)

    def read_values(self):
        return tuple(f.currentIndex() if f == self.rule else f.value() for f in self.params)

    def set_values(self, values):
        self.sync = True
        try:
            for field, value in zip(self.params, values):
                if field == self.rule:
                    field.setCurrentIndex(value)
                else:
                    field.setValue(value)
            self.values = values
        finally:
            self.sync = False

    def parameters(self, value):
        if self.sync:
            return
        self.safe(self.apply_params)

    def apply_params(self):
        before = self.frame()
        values = self.read_values()
        try:
            if self.sketch and self.values[:3] != values[:3]:
                self.sketch.rebuild(values[:3])
        except Exception:
            self.set_values(self.values)
            raise
        self.values = values
        self.remember(before)
        self.refresh()

    def load(self):
        surface = self.host.read()
        self.end_gesture()
        before = self.frame()
        self.stop()
        self.sketch = Sketch(surface, self.values[:3])
        self.preview = Preview(self.sketch)
        self.remember(before)
        self.refresh()
        self.log('loaded', surface.name)

    def switch(self):
        if self.editing:
            self.key('escape')
            return
        if self.sketch is None:
            self.load()
        if not self.sketch.surface.valid():
            raise Problem('lost')
        self.editing = True
        try:
            self.host.begin(self)
            self.paint()
        except Exception:
            self.stop()
            raise
        self.buttons()
        self.log('editing')

    def stop(self):
        if self.editing:
            self.clear_hover(False)
            self.editing = False
            self.end_gesture()
            self.host.end()
            self.preview = Preview(self.sketch)
            self.buttons()
            self.log('stopped')

    def paint(self, brush=None):
        if self.editing:
            self.clear_hover(False)
            groups = self.preview.groups()
            if brush is not None:
                path = ring(self.sketch.surface, brush, self.radius.value())
                self.preview.extra = [(FOCUS,[path],[])]
                groups = groups+self.preview.extra
            self.host.draw(groups)

    def hover(self, view, xy, ctrl, shift, alt):
        if self.editing:
            self.hint_pos = (view, xy, ctrl, shift, alt)
            if not self.hover_timer.isActive():
                self.hover_timer.start(20)

    def draw_hover(self):
        if not self.editing or not self.hint_pos:
            return
        hint, self.hint_pos = self.hint_pos, None
        preview = self.preview
        extra = self.safe(preview.hover, *(hint+(self.radius.value(),))) or []
        if extra != preview.extra:
            preview.extra = extra
            self.safe(self.host.draw, preview.base+extra)

    def clear_hover(self, redraw=True):
        self.hover_timer.stop()
        self.hint_pos = None
        if self.preview and self.preview.extra:
            self.preview.extra = []
            if redraw and self.editing:
                self.safe(self.host.draw, self.preview.base)

    def refresh(self):
        s = self.sketch
        name = s.surface.name if s else self.t('none')
        self.model.setText(self.model.fontMetrics().elidedText(name, Q.ElideMiddle, max(100,self.model.width())))
        self.model.setToolTip(name)
        self.buttons()
        table = self.table
        self.sync = True
        table.setUpdatesEnabled(False)
        try:
            table.clearSelection()
            table.setRowCount(len(s.regions) if s else 0)
            for row, r in enumerate(s.regions.values() if s else ()):
                values = (r.key, r.name, self.t('count').format(len(r.grid.faces)), '', '')
                for col, text in enumerate(values):
                    cell = W.QTableWidgetItem(text)
                    flags = Q.ItemIsEnabled | Q.ItemIsSelectable
                    if col == 1:
                        flags |= Q.ItemIsEditable
                    if col >= 3:
                        flags |= Q.ItemIsUserCheckable
                        on = r.visible if col == 3 else r.locked
                        cell.setCheckState(Q.Checked if on else Q.Unchecked)
                        cell.setToolTip(self.t('visible' if col == 3 else 'lock'))
                    cell.setFlags(flags)
                    table.setItem(row, col, cell)
                    cell.setSelected(r.key in s.selected)
        finally:
            table.setUpdatesEnabled(True)
            self.sync = False
        self.paint()

    def choose(self):
        if self.sync or not self.sketch:
            return
        before = self.frame()
        self.sketch.selected = {self.table.item(index.row(), 0).text()
                                for index in self.table.selectionModel().selectedRows()}
        self.remember(before)
        self.safe(self.paint)

    def cell(self, item):
        if self.sync or not self.sketch:
            return
        before = self.frame()
        r = self.sketch.regions[self.table.item(item.row(), 0).text()]
        if item.column() == 1:
            r.name = item.text().strip() or r.key
            if item.text() != r.name:
                self.sync = True
                item.setText(r.name)
                self.sync = False
        if item.column() == 3:
            r.visible = item.checkState() == Q.Checked
            ids, lines = self.sketch.visible()
            self.sketch.nodes.intersection_update(ids)
            self.sketch.lines.intersection_update(lines)
        if item.column() == 4:
            r.locked = item.checkState() == Q.Checked
        self.remember(before)
        self.log('changed', r.key)
        self.safe(self.paint)

    def region(self, action):
        s = self.sketch
        if not s:
            raise Problem('select')
        group = s.chosen(locked=action == 'mirror')
        before = self.frame()
        if action == 'mirror':
            dialog = W.QMessageBox(self)
            dialog.setWindowTitle(self.t('mirror'))
            dialog.setText(self.t('axis'))
            axes = [dialog.addButton(k, W.QMessageBox.ActionRole) for k in 'XYZ']
            dialog.addButton(self.t('cancel'), W.QMessageBox.RejectRole)
            dialog.exec_()
            if dialog.clickedButton() not in axes:
                return
            group = s.mirror(axes.index(dialog.clickedButton()))
        else:
            getattr(s, action)()
        self.remember(before)
        self.refresh()
        self.log('done', action, ', '.join(r.key for r in group))

    def generate(self):
        if not self.sketch:
            raise Problem('empty')
        if not self.sketch.surface.valid():
            raise Problem('lost')
        vertices, faces = self.sketch.output()
        command = self.host.create(vertices, faces)
        self.remember(self.frame(), command)
        self.log('created', command.name, len(faces))

    def added(self, region):
        if region:
            self.log('added', region.key, len(region.grid.faces))

    def finish(self):
        self.added(self.sketch.finish())
        self.refresh()

    def box(self, view, a=None, b=None):
        if not view:
            if self.rubber:
                self.rubber.hide()
                self.rubber.deleteLater()
                self.rubber = None
            return
        if not self.rubber:
            self.rubber = W.QRubberBand(W.QRubberBand.Rectangle)
            self.rubber.setAttribute(Q.WA_TransparentForMouseEvents)
            self.rubber.setAttribute(Q.WA_ShowWithoutActivating)
        self.rubber.setGeometry(C.QRect(view.global_point(a), view.global_point(b)).normalized())
        self.rubber.show()

    def end_gesture(self):
        self.gesture.mode = None
        self.box(None)
        before, self.pending = self.pending, None
        if before:
            self.remember(before)

    def cancel_gesture(self):
        before, self.pending = self.pending, None
        self.gesture.mode = None
        self.box(None)
        if before:
            self.sketch, values = before.restore()
            self.preview = Preview(self.sketch)
            self.set_values(values)
            self.refresh()

    def pointer(self, event, view, xy, *flags):
        if not self.editing:
            return
        if event == 'press':
            self.clear_hover()
            if flags[-1] and self.pending and self.gesture.mode:
                self.safe(self.cancel_gesture)
                return
            self.end_gesture()
            self.pending = self.frame()
        try:
            self.safe(getattr(self.gesture, event), view, xy, *flags)
        finally:
            if event == 'release':
                self.end_gesture()

    def key(self, action):
        if action in ('undo', 'redo'):
            return self.travel(action == 'redo')
        if not self.editing:
            return
        self.end_gesture()
        before = self.frame()
        s = self.sketch
        if action == 'escape':
            s.cancel()
            self.stop()
        elif action == 'finish':
            self.finish()
        elif action == 'delete':
            s.erase(s.nodes, s.lines)
        elif action == 'back':
            s.back()
        elif action == 'tab':
            self.tabs.setCurrentIndex((self.tabs.currentIndex()+1) % 3)
            return
        self.remember(before)
        self.refresh()

    def event(self, event):
        if event.type() in (C.QEvent.KeyPress, C.QEvent.ShortcutOverride):
            mod = event.modifiers()
            action = shortcut(event.key(), bool(mod & Q.ControlModifier), bool(mod & Q.ShiftModifier))
            if action and (self.editing or action in ('undo', 'redo')):
                event.accept()
                if event.type() == C.QEvent.KeyPress and not event.isAutoRepeat():
                    self.safe(self.key, action)
                return True
        return W.QWidget.event(self, event)

    def closeEvent(self, event):
        self.safe(self.stop)
        self.history = History()
        self.sketch = self.preview = None
        app = W.QApplication.instance()
        if getattr(app, '_topoline', None) is self:
            app._topoline = None
        event.accept()


def show(host):
    app = W.QApplication.instance()
    panel = getattr(app, '_topoline', None)
    if panel is None:
        panel = Panel(host)
        app._topoline = panel
    panel.showNormal()
    panel.raise_()
    panel.activateWindow()
    return panel
