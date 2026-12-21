# -*- coding: utf-8 -*-
from __future__ import unicode_literals
from collections import deque
from .qt import Q, C, W, G, Confirmation, question
from .controls import Controls
from .model import Sketch
from . import __version__, advanced, joins, paving, project, rule_ui
from .interaction import Gesture, Preview, brush_hint, GUIDES, BRUSHES, AREAS, ADVANCED, FILES, SETTINGS, CLOSE, guide_edit
from .interaction import face_index, face_marks, YELLOW, PINK, distance2, style
from .brushes import TOOLS
from .geometry import Problem
from .history import History, Frame
from .labels import TEXT, KEYS
from .editing import Editing


class MixedDisplay(object):
    """Show '(x1,x2,x3)' when multi-selected regions differ; step from x1."""
    def set_mixed(self, values_text, base_value, tooltip=''):
        self._mixed = values_text
        self.blockSignals(True)
        try:
            self.setValue(base_value)
        finally:
            self.blockSignals(False)
        self.setToolTip(tooltip)
        self.lineEdit().setText(values_text)

    def clear_mixed(self):
        if getattr(self, '_mixed', None) is not None:
            self._mixed = None
            self.setToolTip('')

    def textFromValue(self, value):
        mixed = getattr(self, '_mixed', None)
        if mixed is not None:
            return mixed
        return self._base_text(value)

    def valueFromText(self, text):
        mixed = getattr(self, '_mixed', None)
        if mixed is not None:
            if text.strip() == mixed:
                return self.value()
            self._mixed = None
            self._commit_mixed = True
            self.setToolTip('')
        return self._base_val(text)

    def validate(self, text, pos):
        mixed = getattr(self, '_mixed', None)
        if mixed is not None and text == mixed:
            return (G.QValidator.Acceptable, text, pos)
        return self._base_validate(text, pos)

    def stepBy(self, steps):
        if getattr(self, '_mixed', None) is not None:
            self._mixed = None
            self.setToolTip('')
            target = max(self.minimum(), min(self.maximum(), self.value() + steps * self.singleStep()))
            if isinstance(self, W.QSpinBox):
                target = int(target)
            if target == self.value():
                self.lineEdit().setText(self._base_text(target))
                self.valueChanged.emit(target)
            else:
                self.setValue(target)
            return
        self._base_step(steps)

    def finish_mixed_edit(self):
        if getattr(self, '_commit_mixed', False):
            self._commit_mixed = False
            self.valueChanged.emit(self.value())


class MixedSpinBox(MixedDisplay, W.QSpinBox):
    def __init__(self, *args):
        W.QSpinBox.__init__(self, *args)
        self._mixed = None
        self._commit_mixed = False
        self.editingFinished.connect(self.finish_mixed_edit)

    def _base_text(self, value):
        return W.QSpinBox.textFromValue(self, value)

    def _base_val(self, text):
        return W.QSpinBox.valueFromText(self, text)

    def _base_validate(self, text, pos):
        return W.QSpinBox.validate(self, text, pos)

    def _base_step(self, steps):
        W.QSpinBox.stepBy(self, steps)


class MixedDoubleSpinBox(MixedDisplay, W.QDoubleSpinBox):
    def __init__(self, *args):
        W.QDoubleSpinBox.__init__(self, *args)
        self._mixed = None
        self._commit_mixed = False
        self.editingFinished.connect(self.finish_mixed_edit)

    def _base_text(self, value):
        return W.QDoubleSpinBox.textFromValue(self, value)

    def _base_val(self, text):
        return W.QDoubleSpinBox.valueFromText(self, text)

    def _base_validate(self, text, pos):
        return W.QDoubleSpinBox.validate(self, text, pos)

    def _base_step(self, steps):
        W.QDoubleSpinBox.stepBy(self, steps)


class Minus(W.QWidget):
    """A single outlined dash beside the host's own cursor."""
    def __init__(self, parent):
        W.QWidget.__init__(self, parent, Q.ToolTip | Q.FramelessWindowHint | Q.WindowTransparentForInput)
        self.setAttribute(Q.WA_ShowWithoutActivating)
        self.setAttribute(Q.WA_TransparentForMouseEvents)
        self.setAttribute(Q.WA_TranslucentBackground)
        self.setFixedSize(12,4)

    def paintEvent(self, event):
        painter = G.QPainter(self)
        painter.fillRect(self.rect(),G.QColor('#292929'))
        painter.fillRect(1,1,10,2,G.QColor('#ffffff'))
        painter.end()


class Tabs(W.QTabWidget):
    """Ignore stacked pages' word-wrap heightForWidth so fit_page controls height."""
    def hasHeightForWidth(self):
        return False


class Panel(W.QWidget, Editing, Controls):
    def __init__(self, host):
        W.QWidget.__init__(self, host.parent(), Q.Tool)
        self.setAttribute(Q.WA_DeleteOnClose)
        self.setAttribute(Q.WA_StyledBackground, True)
        self.host = host
        self.editing = self.sync = False
        self.sketch = self.preview = self.pending = self.rubber = None
        self.active_region = None
        self.region_order = []
        self.last_extrude = None
        self.ring_session = None
        self.box_cache = None
        self.gesture = Gesture(self)
        self.single_pick = None
        self.brush_timer = C.QTimer(self)
        self.brush_timer.setSingleShot(True)
        self.brush_timer.timeout.connect(self.repeat_brush)
        self.brush_view = None
        self.hover_timer = C.QTimer(self)
        self.hover_timer.setSingleShot(True)
        self.hover_timer.timeout.connect(self.draw_hover)
        self.hint_pos = None
        self.last_hover = None
        self.minus = Minus(self)
        self.alt_timer = C.QTimer(self)
        self.alt_timer.timeout.connect(self.check_alt)
        self.lang = 0
        self.logs = deque(maxlen=100)
        self.history = History()
        self.labels = []
        self.setObjectName('TopoLine')
        self.setStyleSheet("""
        #TopoLine, #TopoLine * {font-family:"Microsoft YaHei UI"; font-size:12px;}
        QWidget#TopoLine { background:#282c32; }
        #TopoLine QLabel, #TopoLine QCheckBox { color:#e1e6ed; }
        #TopoLine QCheckBox::indicator:unchecked {background:#383e46; border:1px solid #89929c; border-radius:2px;}
        #TopoLine QCheckBox::indicator:unchecked:hover {border-color:#61d6bc;}
        #TopoLine QLabel#brand {font-size:14px; font-weight:bold;}
        #TopoLine QPushButton, #TopoLine QComboBox, #TopoLine QAbstractSpinBox {
            border:1px solid #515861; border-radius:4px; min-height:20px;
            color:#eef2f5; background:#383e46; padding:0 4px;}
        #TopoLine QPushButton:hover {background:#49535d;}
        #TopoLine QPushButton#loaded {background:#236654; color:#eafff8; border-color:#48b79b;}
        #TopoLine QPushButton#loaded:hover {background:#2c806a;}
        #TopoLine QPushButton#editing {background:#ffba63; color:#352107; border-color:#ffcd8c; font-weight:bold;}
        #TopoLine QPushButton#editing:hover {background:#ffce85;}
        #TopoLine QPushButton:disabled {color:#868e98;}
        #TopoLine QPushButton#primary {background:#61d6bc; color:#132e2a; font-weight:bold; min-height:24px;}
        #TopoLine QPushButton#primary:hover {background:#80e4cd;}
        #TopoLine QPushButton#primary:disabled {background:#333b44; color:#848f9b; border-color:#454d57;}
        #TopoLine QScrollBar:vertical {background:#23272e; width:12px; margin:0;}
        #TopoLine QScrollBar::handle:vertical {background:#56606d; min-height:18px; border-radius:4px;}
        #TopoLine QScrollBar::handle:vertical:hover {background:#758291;}
        #TopoLine QScrollBar::add-line:vertical, #TopoLine QScrollBar::sub-line:vertical {height:0;}
        #TopoLine QScrollBar::add-page:vertical, #TopoLine QScrollBar::sub-page:vertical {background:transparent;}
        #TopoLine QTabBar::tab {padding:2px 5px; background:#30353c; color:#bdc7d3;}
        #TopoLine QTabBar::tab:selected {color:#82e1cb; border-bottom:2px solid #61d6bc;}
        #TopoLine QTabWidget::pane {border:1px solid #444b54;}
        #TopoLine QPushButton#meshBrush {background:#263e56; border-color:#4779a5; color:#b9dfff; min-height:25px;}
        #TopoLine QPushButton#meshBrush:hover {background:#365b7c;}
        #TopoLine QPushButton#meshBrush:checked {background:#83caff; border-color:#d8efff; color:#102941; font-weight:bold;}
        #TopoLine QPushButton#guideBrush {background:#503923; border-color:#a67342; color:#ffd3a4; min-height:25px;}
        #TopoLine QPushButton#guideBrush:hover {background:#704d2d;}
        #TopoLine QPushButton#guideBrush:checked {background:#ffb66a; border-color:#ffe4bd; color:#321c0d; font-weight:bold;}
        #TopoLine QLabel#brushHint {color:#bdc7d3; padding:2px 0;}
        #TopoLine QSlider::groove:horizontal {height:4px; background:#4c5560; border-radius:2px;}
        #TopoLine QSlider::sub-page:horizontal {background:#61d6bc; border-radius:2px;}
        #TopoLine QSlider::handle:horizontal {width:12px; margin:-4px 0; border-radius:6px; background:#c7f5eb;}
        #TopoLine QTableWidget, #TopoLine QPlainTextEdit {color:#e1e6ed; background:#21252b;
            border:1px solid #414850; selection-background-color:#30665e;}
        #TopoLine QHeaderView::section {background:#393f48; color:#dbe2e9; border:0; padding:4px;}
        #TopoLine QMenu {background:#282c32; color:#eef2f5; border:1px solid #515861; padding:3px;}
        #TopoLine QMenu::item {padding:5px 22px 5px 12px;}
        #TopoLine QMenu::item:selected {background:#30665e;}
        #TopoLine QMenu::item:disabled {color:#868e98;}
        #TopoLine QMenu::separator {height:1px; background:#515861; margin:3px 6px;}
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
        self.loader = self.button(model, 'load', self.load)
        self.toggle = self.button(model, 'start', self.switch)
        self.make_controls(layout)
        self.tabs = Tabs()
        self.tabs.tabBar().setExpanding(True)
        layout.addWidget(self.tabs, 1)
        form = self.page(W.QGridLayout)
        self.count = MixedSpinBox()
        self.count.setRange(1, 128)
        self.count.setValue(8)
        self.rule = W.QComboBox()
        self.rule.addItems(['', '', ''])
        self.spacing = MixedDoubleSpinBox()
        self.spacing.setDecimals(4)
        self.spacing.setRange(.0001,100000000.)
        self.spacing.setSingleStep(.1)
        self.spacing.setValue(1.)
        self.angle = self.number(35, 0, 180, 1, '°', cls=MixedDoubleSpinBox)
        self.params = [self.rule, self.count, self.spacing, self.angle]
        form.addWidget(self.label('default_rule'),0,0)
        form.addWidget(self.rule,0,1)
        self.amount_label = W.QLabel()
        form.addWidget(self.amount_label,1,0)
        form.addWidget(self.count,1,1)
        form.addWidget(self.spacing,1,1)
        form.addWidget(self.label('angle'),2,0)
        form.addWidget(self.angle,2,1)
        form.setColumnStretch(1, 1)
        form.setRowStretch(3, 1)
        self.make_brush_page()
        area = self.page(W.QVBoxLayout)
        self.table = self.table_widget(area, 6)
        self.table.setSelectionBehavior(W.QAbstractItemView.SelectRows)
        self.table.setSelectionMode(W.QAbstractItemView.ExtendedSelection)
        self.table.setEditTriggers(W.QAbstractItemView.DoubleClicked)
        self.table.itemChanged.connect(self.cell)
        self.table.itemSelectionChanged.connect(self.choose)
        self.table.cellClicked.connect(self.activate_row)
        self.table.viewport().installEventFilter(self)
        self.table.installEventFilter(self)
        self.rule_button = self.button(area,'region_rule',lambda:self.region('region_rule'))
        for actions in (('mirror','remove'),('merge','rebuild')):
            row = W.QHBoxLayout()
            area.addLayout(row)
            for key in actions:
                self.button(row, key, lambda action=key: self.region(action))
        self.make_advanced_page()
        for i,field in enumerate(self.params):
            change = self.edit_parameter if (project.EDIT_PARAMS.start <= i < project.EDIT_PARAMS.stop or field is self.weld_merge) else self.parameters
            if field is self.axis_snap:
                field.buttonClicked.connect(change)
            elif isinstance(field,W.QComboBox):
                field.currentIndexChanged.connect(change)
            elif isinstance(field,W.QCheckBox):
                field.toggled.connect(change)
            else:
                field.setKeyboardTracking(False)
                field.valueChanged.connect(change)
        self.values = self.read_values()
        self.defaults = self.values
        self.keys = self.table_widget(self.page(W.QVBoxLayout), 3)
        self.keys.setEditTriggers(W.QAbstractItemView.NoEditTriggers)
        self.keys.setSelectionMode(W.QAbstractItemView.NoSelection)
        files = self.page(W.QVBoxLayout)
        for key,action in (('save_sketch',self.export_sketch),('open_sketch',self.import_sketch)):
            self.button(files,key,action)
            hint = self.label(key+'_hint')
            hint.setWordWrap(True)
            files.addWidget(hint)
            files.addSpacing(5)
        files.addStretch(1)
        self.make_settings_page()
        self.button(layout, 'generate', self.generate).setObjectName('primary')
        self.console = W.QPlainTextEdit()
        self.console.setReadOnly(True)
        self.console.setFixedHeight(58)
        layout.addWidget(self.console)
        self.language.currentIndexChanged.connect(self.translate)
        self.translate(0)
        self.log('hint')
        self.tabs.setSizePolicy(W.QSizePolicy.Expanding, W.QSizePolicy.Ignored)
        self.tabs.setMinimumHeight(213)
        self.tabs.currentChanged.connect(self.fit_page)
        self.resize(336, 620)
        self.fit_page(0)

    def fit_page(self, index):
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
        self.clear_hover()
        if index!=ADVANCED:
            self._return_tab = None
        if index!=ADVANCED and self.active_tool:
            if self.gesture.mode=='advanced':
                self.cancel_gesture()
            if self.active_tool=='section':
                self.commit_ring()
            else:
                self.reset_edit()
        self.update_status()
        self.update()
        self.safe(self.paint)
        if index==ADVANCED:
            self.safe(self.preview_existing)

    def restore_return_tab(self):
        idx = getattr(self, '_return_tab', None)
        self._return_tab = None
        if idx is not None and self.tabs.currentIndex() == ADVANCED and idx != ADVANCED:
            self.tabs.setCurrentIndex(idx)

    def loop_angle_value(self):
        return float(self.loop_angle.value()) if hasattr(self, 'loop_angle') else 45.

    def make_settings_page(self):
        page = self.page(W.QVBoxLayout)
        self._return_tab = None
        self.preferences = C.QSettings(C.QSettings.IniFormat, C.QSettings.UserScope,
                                       'TopoLine', self.host.settings_name)
        self.through = W.QCheckBox()
        self.labels.append((self.through,'through'))
        page.addWidget(self.through)
        through_hint = self.label('through_hint')
        through_hint.setWordWrap(True)
        through_hint.setIndent(18)
        page.addWidget(through_hint)
        page.addSpacing(8)
        self.render_faces = W.QCheckBox()
        # PySide2 in 2020 hosts can return None for stored false/zero values.
        self.render_faces.setChecked(self.preferences.value('renderFaces', 'on') != 'off')
        self.render_faces.toggled.connect(self.set_render_faces)
        self.labels.append((self.render_faces,'render_faces'))
        page.addWidget(self.render_faces)
        hint = self.label('render_faces_hint')
        hint.setWordWrap(True)
        hint.setIndent(18)
        page.addWidget(hint)
        page.addSpacing(8)
        self.confirm_adaptive = W.QCheckBox()
        self.confirm_adaptive.setChecked(self.preferences.value('confirmAdaptive', 'on') != 'off')
        self.confirm_adaptive.toggled.connect(self.set_confirm_adaptive)
        self.labels.append((self.confirm_adaptive,'confirm_adaptive'))
        page.addWidget(self.confirm_adaptive)
        confirm_hint = self.label('confirm_adaptive_hint')
        confirm_hint.setWordWrap(True)
        confirm_hint.setIndent(18)
        page.addWidget(confirm_hint)
        page.addSpacing(8)
        self.confirm_weld_snap = W.QCheckBox()
        self.confirm_weld_snap.setChecked(self.preferences.value('confirmWeldSnap', 'on') != 'off')
        self.confirm_weld_snap.toggled.connect(self.set_confirm_weld_snap)
        self.labels.append((self.confirm_weld_snap,'confirm_weld_snap'))
        page.addWidget(self.confirm_weld_snap)
        weld_hint = self.label('confirm_weld_snap_hint')
        weld_hint.setWordWrap(True)
        weld_hint.setIndent(18)
        page.addWidget(weld_hint)
        page.addSpacing(8)
        loop_row = W.QHBoxLayout()
        loop_row.setContentsMargins(0,0,0,0)
        loop_row.addWidget(self.label('loop_angle'))
        self.loop_angle = W.QSpinBox()
        self.loop_angle.setRange(1, 180)
        self.loop_angle.setSuffix('°')
        try:
            stored_angle = int(round(float(self.preferences.value('loopAngle', 45))))
        except (TypeError, ValueError):
            stored_angle = 45
        self.loop_angle.setValue(max(1, min(180, stored_angle)))
        self.loop_angle.valueChanged.connect(self.set_loop_angle)
        loop_row.addWidget(self.loop_angle)
        loop_row.addStretch(1)
        page.addLayout(loop_row)
        loop_hint = self.label('loop_angle_hint')
        loop_hint.setWordWrap(True)
        loop_hint.setIndent(18)
        page.addWidget(loop_hint)
        page.addStretch(1)

    def save_preference(self, key, enabled):
        self.preferences.setValue(key, 'on' if enabled else 'off')
        self.preferences.sync()
        if self.preferences.status() != C.QSettings.NoError:
            self.log('preferences_failed')

    def save_preference_value(self, key, value):
        self.preferences.setValue(key, value)
        self.preferences.sync()
        if self.preferences.status() != C.QSettings.NoError:
            self.log('preferences_failed')

    def set_render_faces(self, enabled):
        self.safe(self.paint)
        self.save_preference('renderFaces', enabled)

    def set_confirm_adaptive(self, enabled):
        self.save_preference('confirmAdaptive', enabled)

    def set_confirm_weld_snap(self, enabled):
        self.save_preference('confirmWeldSnap', enabled)

    def set_loop_angle(self, value):
        self.save_preference_value('loopAngle', int(value))

    def make_advanced_page(self):
        outer = self.page(W.QVBoxLayout)
        outer.setContentsMargins(0,0,0,0)
        scroll = W.QScrollArea()
        scroll.setWidgetResizable(True)
        scroll.setFrameShape(W.QFrame.NoFrame)
        scroll.setHorizontalScrollBarPolicy(Q.ScrollBarAlwaysOff)
        scroll.setSizePolicy(W.QSizePolicy.Ignored, W.QSizePolicy.Expanding)
        scroll.setStyleSheet('QScrollArea, QScrollArea > QWidget > QWidget { background: #282c32; }')
        inner = W.QWidget()
        page = W.QVBoxLayout(inner)
        page.setContentsMargins(6,6,6,6)
        page.setSpacing(4)
        scroll.setWidget(inner)
        outer.addWidget(scroll)
        grid = W.QGridLayout()
        grid.setSpacing(4)
        page.addLayout(grid)
        self.advanced_group = W.QButtonGroup(self)
        self.advanced_buttons = {}
        self.advanced_options = W.QStackedWidget()
        page.addWidget(self.advanced_options)
        forms = {}
        for i,key in enumerate(advanced.TOOLS):
            button = W.QPushButton()
            button.setCheckable(True)
            button.setFocusPolicy(Q.NoFocus)
            button.setObjectName('meshBrush' if key in advanced.EDIT_TOOLS else 'guideBrush')
            button.clicked.connect(lambda checked=False,tool=key: self.choose_advanced(tool))
            self.labels.append((button,key))
            self.advanced_group.addButton(button)
            self.advanced_buttons[key] = button
            grid.addWidget(button,i//3,i%3)
            grid.setColumnStretch(i%3,1)
            widget = W.QWidget()
            self.advanced_options.addWidget(widget)
            form = forms[key] = W.QGridLayout(widget)
            form.setContentsMargins(1,2,1,0)
            form.setSpacing(4)
            hint = self.label(key+'_hint')
            hint.setObjectName('brushHint')
            hint.setWordWrap(True)
            form.addWidget(hint,0,0,1,3)
            form.setColumnStretch(1,1)
            form.setRowStretch(4,1)
        self.turn_limit = self.number(0,0,180,1,'°')
        self.join_radius = self.number(30,0,50,1,'%')
        self.slider_row(forms['extend'],1,'turn_limit',self.turn_limit,10)
        self.slider_row(forms['extend'],2,'join_radius',self.join_radius,10)
        self.copy_rows = W.QSpinBox()
        self.copy_rows.setRange(1,128)
        self.slider_row(forms['extrude'],1,'copy_rows',self.copy_rows,1)
        self.axis_snap = W.QButtonGroup(self)
        self.axis_snap.setExclusive(True)
        axes = W.QHBoxLayout()
        forms['extrude'].addWidget(self.label('axis_snap'),2,0)
        forms['extrude'].addLayout(axes,2,1,1,2)
        for index,key in ((0,'axis_off'),(4,'axis_smart'),(1,'snap_x'),(2,'snap_y'),(3,'snap_z')):
            box = W.QCheckBox()
            self.axis_snap.addButton(box,index)
            self.labels.append((box,key))
            axes.addWidget(box)
        self.axis_snap.button(4).setChecked(True)
        self.method = W.QComboBox()
        self.method.addItems(['']*len(advanced.METHODS))
        forms['section'].addWidget(self.label('search'),1,0)
        forms['section'].addWidget(self.method,1,1,1,2)
        self.loop_count = W.QSpinBox()
        self.loop_count.setRange(3,256)
        self.loop_count.setValue(12)
        self.slider_row(forms['section'],2,'loop_count',self.loop_count,1)
        self.ring_rows = W.QSpinBox()
        self.ring_rows.setRange(1,128)
        self.ring_rows.setValue(1)
        self.slider_row(forms['section'],3,'copy_rows',self.ring_rows,1)
        self.ring_rows.valueChanged.connect(self.ring_rows_changed)
        self.extend_fill,self.auto_copy = W.QCheckBox(),W.QCheckBox()
        self.ring_mirror = W.QCheckBox()
        self.method.currentIndexChanged.connect(self.ring_method)
        self.extend_fill.setChecked(True)
        self.labels.append((self.extend_fill,'fill'))
        forms['extend'].addWidget(self.extend_fill,3,0,1,3)
        self.ring_mirror.setChecked(True)
        self.labels.append((self.ring_mirror,'ring_mirror'))
        forms['section'].addWidget(self.ring_mirror,4,0,1,3)
        self.auto_copy.setChecked(False)
        self.auto_copy.hide()
        self.ring_status = W.QLabel()
        self.ring_status.setWordWrap(True)
        self.ring_status.setObjectName('brushHint')
        forms['section'].addWidget(self.ring_status,5,0,1,3)
        ring_actions = W.QHBoxLayout()
        forms['section'].addLayout(ring_actions,6,0,1,3)
        self.finish_ring_btn = self.button(ring_actions,'ring_finish',self.commit_ring)
        self.finish_ring_btn.setObjectName('primary')
        forms['section'].setRowStretch(4,0)
        forms['section'].setRowStretch(7,1)
        self.params.extend((self.turn_limit,self.join_radius,self.extend_fill,self.copy_rows,
                            self.method,self.loop_count,self.auto_copy))
        self.make_edit_controls(page,forms)
        self.params.extend((self.ring_mirror,self.axis_snap,self.weld_merge))
        self.choose_advanced('extend')

    def ring_rows_changed(self, value):
        if self.sync:
            return
        self.sync = True
        try:
            self.copy_rows.setValue(value)
        finally:
            self.sync = False
        self.values = self.read_values()
        session = self.ring_session
        if session and session.last_band_editable:
            try:
                if session.update_last_rows(value, joins.bridge):
                    self.update_ring_ui()
                    self.update_status()
                    self.paint()
            except Problem as exc:
                self.log(exc.args[0], *exc.args[1:])
        elif self.sketch and self.last_extrude is not None:
            self.safe(self.apply_params_rows, value)

    def apply_params_rows(self, value):
        before = self.frame()
        keep_extrude = self.update_last_extrude(value)
        self.remember(before, keep_extrude=keep_extrude)
        self.refresh()

    def begin_ring(self):
        if not self.editing or not self.sketch:
            raise Problem('need_edit')
        if self.ring_session is None or self.ring_session.base is not self.sketch:
            self.ring_session = advanced.RingSession(self.sketch)
        return self.ring_session

    def update_ring_ui(self):
        if not hasattr(self, 'ring_status'):
            return
        session = self.ring_session
        if session and session.ring_count:
            self.ring_status.setText(self.t('ring_session_count').format(
                session.ring_count, session.band_count, session.face_count))
            self.finish_ring_btn.setEnabled(True)
        else:
            self.ring_status.setText(self.t('ring_session_empty'))
            self.finish_ring_btn.setEnabled(bool(self.active_tool=='section'))

    def ring_back(self):
        session = self.ring_session
        if not session or not session.pop():
            return False
        self.update_ring_ui()
        self.update_status()
        self.paint()
        return True

    def commit_ring(self, discard=False):
        session = self.ring_session
        self.ring_session = None
        if self.gesture.mode == 'advanced':
            self.cancel_gesture()
        self.clear_hover(False)
        committed = False
        if not discard and session and session.ring_count:
            draft = session.commit()
            if draft is not None:
                before = self.frame()
                self.pending = None
                self.sketch = draft
                self.last_extrude = None
                self.box_cache = None
                if draft.selection_kind == 'region' and draft.selected:
                    key = next(iter(draft.selected))
                    self.region_order = [key]
                    self.active_region = key
                    face_count = len(draft.regions[key].grid.faces) if draft.regions[key].grid else 0
                    self.log('ring_done', key, face_count)
                else:
                    self.region_order = []
                    self.active_region = None
                    self.log('ring_single_done', len(draft.nodes))
                self.preview = Preview(draft)
                self.remember(before)
                committed = True
        if self.active_tool == 'section':
            self.active_tool = None
        if self.advanced_tool == 'section':
            self.advanced_group.setExclusive(False)
            self.advanced_buttons['section'].setChecked(False)
            self.advanced_group.setExclusive(True)
        self.update_ring_ui()
        self.restore_return_tab()
        self.update_status()
        if committed:
            self.refresh()
            if self.active_region:
                self.load_region_params(self.active_region)
        else:
            self.safe(self.paint)

    def ring_method(self,index):
        self.ring_mirror.setEnabled(index in (0,2,3,4))

    def handoff_ring(self):
        # Kept for compatibility; ring sessions now stay inside Ring tool.
        self.update_ring_ui()
        self.update_status()

    def choose_advanced(self, tool):
        if self.editing and self.active_tool == 'section' and tool == 'section' and self.ring_session:
            self.advanced_buttons[tool].setChecked(True)
            self.advanced_options.setCurrentIndex(advanced.TOOLS.index(tool))
            self.update_ring_ui()
            self.update_status()
            return
        if self.gesture.mode == 'advanced':
            self.cancel_gesture()
        if self.active_tool == 'section' and tool != 'section' and self.ring_session:
            self.commit_ring()
        self.clear_hover()
        self.advanced_tool = tool
        self.advanced_buttons[tool].setChecked(True)
        self.advanced_options.setCurrentIndex(advanced.TOOLS.index(tool))
        self.reset_edit(keep=True)
        if self.editing and tool in advanced.EDIT_TOOLS+('section',):
            self.active_tool = tool
        if self.editing and tool == 'section':
            self.ring_session = advanced.RingSession(self.sketch)
        elif tool != 'section':
            self.ring_session = None
        self.update_ring_ui()
        if self.tabs.currentIndex()==ADVANCED:
            self.fit_page(ADVANCED)

    def make_brush_page(self):
        page = self.page(W.QVBoxLayout)
        grid = W.QGridLayout()
        grid.setSpacing(4)
        page.addLayout(grid)
        self.brush_group = W.QButtonGroup(self)
        self.brush_group.setExclusive(True)
        self.brush_buttons, self.controls, self.directions = {}, {}, {}
        self.tools = W.QStackedWidget()
        page.addWidget(self.tools)
        for index,tool in enumerate(TOOLS):
            button = W.QPushButton()
            button.setCheckable(True)
            button.setFocusPolicy(Q.NoFocus)
            button.setObjectName('meshBrush' if index < 3 else 'guideBrush')
            button.clicked.connect(lambda checked=False, key=tool: self.choose_brush(key))
            self.labels.append((button,tool))
            self.brush_buttons[tool] = button
            self.brush_group.addButton(button)
            grid.addWidget(button,index//3,index%3)
            grid.setColumnStretch(index%3,1)
            widget = W.QWidget()
            self.tools.addWidget(widget)
            form = W.QGridLayout(widget)
            form.setContentsMargins(1,2,1,0)
            form.setSpacing(4)
            hint = self.label(tool+'_hint')
            hint.setObjectName('brushHint')
            form.addWidget(hint,0,0,1,3)
            form.setRowStretch(4,1)
            form.setColumnStretch(1,1)
            if tool == 'vertex':
                self.vertex_step = self.number(1.,.0001,1.e8,.1,'')
                self.vertex_step.setDecimals(4)
                self.vertex_step.setMinimum(.0001)
                form.addWidget(self.label('vertex_step'),1,0)
                form.addWidget(self.vertex_step,1,1,1,2)
                self.snap_nodes,self.snap_edges,self.fill = [W.QCheckBox() for _ in range(3)]
                for box,key in ((self.snap_nodes,'snap_nodes'),(self.snap_edges,'snap_edges'),(self.fill,'fill')):
                    box.setChecked(True)
                    self.labels.append((box,key))
                form.addWidget(self.snap_nodes,2,0)
                form.addWidget(self.snap_edges,2,1,1,2)
                form.addWidget(self.fill,3,0,1,3)
                continue
            radius = self.number(5,.1,100,.5,'%')
            power = self.number(.3,0,1,.05,'')
            self.controls[tool] = radius,power
            self.params.extend((radius,power))
            self.slider_row(form,1,'size',radius,10)
            self.slider_row(form,2,'strength',power,100)
            if tool in ('density','push'):
                direction = W.QComboBox()
                direction.addItems(['',''])
                self.directions[tool] = direction
                form.addWidget(self.label('direction'),3,0)
                form.addWidget(direction,3,1,1,2)
        self.params.extend((self.directions['density'],self.directions['push'],
                            self.vertex_step,self.snap_nodes,self.snap_edges,self.fill))
        self.choose_brush('relax')

    def slider_row(self, form, row, key, field, scale):
        slider = W.QSlider(Q.Horizontal)
        slider.setRange(int(field.minimum()*scale),int(field.maximum()*scale))
        slider.setValue(int(round(field.value()*scale)))
        slider.setTracking(key=='degree')
        slider.valueChanged.connect(lambda n: field.setValue(n if scale == 1 else float(n)/scale))
        field.valueChanged.connect(lambda n: slider.setValue(int(round(n*scale))))
        field.setFixedWidth(82)
        form.addWidget(self.label(key),row,0)
        form.addWidget(slider,row,1)
        form.addWidget(field,row,2)

    def choose_brush(self, tool):
        if self.gesture.mode == 'brush':
            self.cancel_gesture()
        hint = self.last_hover
        self.clear_hover()
        self.last_hover = hint
        self.tool = tool
        self.brush_buttons[tool].setChecked(True)
        self.tools.setCurrentIndex(TOOLS.index(tool))
        self.update_status()

    def brush_options(self, tool):
        radius,power = self.controls[tool]
        reverse = tool in self.directions and self.directions[tool].currentIndex() == 1
        return radius.value(),power.value(),reverse

    def label(self, key):
        obj = W.QLabel()
        self.labels.append((obj, key))
        return obj

    def button(self, row, key, action):
        button = W.QPushButton()
        button.setFocusPolicy(Q.NoFocus)
        button.clicked.connect(lambda checked=False: self.safe(action))
        if key:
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
    def number(value, low, high, step, suffix, cls=None):
        box = (cls or W.QDoubleSpinBox)()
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
        self.setWindowTitle(self.t('title')+' '+__version__)
        for obj, key in self.labels:
            obj.setText(self.t(key))
        for i, key in enumerate(('pen', 'brushes', 'areas', 'advanced', 'keys', 'files', 'settings')):
            self.tabs.setTabText(i, self.t(key))
        self.tabs.setMinimumWidth(self.tabs.tabBar().sizeHint().width()+2)
        for i,key in enumerate(advanced.METHODS):
            self.method.setItemText(i,self.t(key))
        self.ring_mirror.setToolTip(self.t('ring_mirror_hint'))
        if hasattr(self, 'ring_rows'):
            self.ring_rows.setToolTip(self.t('ring_rows_hint'))
        self.update_ring_ui()
        for box in self.axis_snap.buttons():
            box.setToolTip(self.t('axis_snap_hint'))
        for box,keys in self.edit_choices:
            for i,key in enumerate(keys):
                box.setItemText(i,self.t(key))
        self.edit_layout()
        if self.stage:
            self.safe(self.update_edit)
        else:
            self.refresh_group_dialog()
        for tool,items in (('density',('inward','outward')),('push',('repel','attract'))):
            for i,key in enumerate(items):
                self.directions[tool].setItemText(i,self.t(key))
        self.vertex_step.setToolTip(self.t('units'))
        self.rule.setItemText(0, self.t('auto_rule'))
        self.rule.setItemText(1, self.t('fixed'))
        self.rule.setItemText(2, self.t('equal'))
        self.show_rule()
        self.table.setHorizontalHeaderLabels([self.t(k) for k in ('id','name','status','visible','lock','rule_col')])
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
        self.update_status()
        self.refresh()

    def message(self, key, args):
        if key in ('history', 'unavailable', 'done', 'unfilled','edit_done'):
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
            self.log(*exc.args)
        except Exception as exc:
            import traceback
            line = traceback.extract_tb(__import__('sys').exc_info()[2])[-1]
            self.log('failed', '%s · %s L%d' % (type(exc).__name__, line[2], line[1]))

    def frame(self):
        return Frame(self.sketch, self.values)

    def remember(self, before, command=None, replacing=False, keep_extrude=False):
        keep = keep_extrude or getattr(self, '_keep_extrude', False)
        self._keep_extrude = False
        if not keep:
            self.last_extrude = None
        old,s = before.sketch,self.sketch
        if not replacing and old and s and old.surface is s.surface:
            changed = []
            for k,r in old.regions.items():
                if not r.grid or not r.grid.cut:
                    continue
                target = s.regions.get(k)
                if target is None:
                    # A merge may change region ownership. Deleting an entire
                    # region has its own prompt and does not count as repaving.
                    target = next((v for v in s.regions.values()
                                   if any(part in v.parts for part in r.parts)),None)
                if target and (not target.grid or not target.grid.cut):
                    changed.append(k)
            if changed:
                # Park the candidate until explicit confirmation. Cancellation
                # leaves all original parameters, selection and history in place.
                values = self.values
                self.sketch,previous = before.restore()
                self.preview = Preview(self.sketch)
                self.set_values(previous)
                self.refresh()
                if not self.confirm_rebuild(changed):
                    return False
                self.sketch,self.preview = s,Preview(s)
                self.set_values(values)
            if s.faces and any(k not in s.regions or not s.regions[k].grid or
                    (k in old.regions and old.regions[k].grid and
                     old.regions[k].grid.faces is not s.regions[k].grid.faces) for k,i in s.faces):
                s.clear_selection()
            if changed:
                self.refresh()
        self.history.push(before, self.frame(), command)
        self.buttons()
        return True

    def confirm_rebuild(self,keys):
        return question(self,self.t('rebuild'),self.t('cut_warning').format(', '.join(keys)),
                        self.t('rebuild'),self.t('cancel'))

    def buttons(self):
        selected = [r for r in self.sketch.regions.values() if r.key in self.sketch.selected] if self.sketch else []
        self.rule_button.setEnabled(bool(selected) and not any(r.locked for r in selected))
        self.update_status()
        self.undo.setEnabled(bool(self.history.past))
        self.redo.setEnabled(bool(self.history.future))
        self.toggle.setText(self.t('stop' if self.editing else 'start'))
        loaded = self.sketch and self.sketch.surface.valid()
        for button, state in ((self.loader, 'loaded' if loaded else ''),
                              (self.toggle, 'editing' if self.editing else '')):
            if button.objectName() != state:
                button.setObjectName(state)
                button.style().unpolish(button)
                button.style().polish(button)
                button.update()

    def travel(self, redo):
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
            return
        if self.active_tool == 'section':
            if not redo and self.ring_back():
                return
            if self.ring_session and self.ring_session.ring_count:
                self.commit_ring()
        if self.stage or self.active_tool=='join_weld':
            self.reset_edit()
        self.end_gesture()
        self.single_pick = None
        self.box_cache = None
        self.last_extrude = None
        state = self.history.step(redo)
        key = 'redo' if redo else 'undo'
        if state is None:
            self.log('unavailable', key)
            return
        sketch, values = state
        if self.editing and (not sketch or sketch.surface is not self.sketch.surface):
            self.stop()
        self.sketch = sketch
        if not sketch or sketch.selection_kind!='region':
            self.active_region = None
            self.region_order = []
        else:
            self.region_order = [k for k in self.region_order if k in sketch.selected]
            if self.active_region not in sketch.selected:
                self.active_region = next(iter(sketch.selected)) if len(sketch.selected)==1 else None
        self.preview = Preview(sketch) if sketch else None
        self.set_values(values)
        self.refresh()
        self.log('history', key)

    def read_values(self):
        return tuple(f.checkedId() if f is self.axis_snap else
                     (self.values[0] if f is self.rule and f.currentIndex() >= 3 else f.currentIndex()) if isinstance(f,W.QComboBox) else
                     f.isChecked() if isinstance(f,W.QCheckBox) else f.value() for f in self.params)

    def show_rule(self):
        idx = self.rule.currentIndex()
        kind = self.values[0] if idx >= 3 else idx
        fixed = kind != 2
        self.amount_label.setText(self.t('segments' if fixed else 'length'))
        self.count.setVisible(fixed)
        self.spacing.setVisible(not fixed)
        self.spacing.setToolTip(self.t('units'))

    grid_settings = staticmethod(project.settings)

    def set_values(self, values):
        if len(values) < len(self.defaults):
            values = values+self.defaults[len(values):]
        self.sync = True
        try:
            if self.rule.count() > 3:
                self.rule.removeItem(3)
            for field in (self.count, self.spacing, self.angle):
                field.clear_mixed()
            for field, value in zip(self.params, values):
                if field is self.axis_snap:
                    field.button(value).setChecked(True)
                elif isinstance(field,W.QComboBox):
                    field.setCurrentIndex(value)
                elif isinstance(field,W.QCheckBox):
                    field.setChecked(value)
                else:
                    field.setValue(value)
            self.values = values
            if hasattr(self, 'ring_rows'):
                self.ring_rows.setValue(self.copy_rows.value())
            self.show_rule()
            self.edit_layout()
        finally:
            self.sync = False

    def edit_parameter(self,value):
        if not self.sync:
            self.values = self.read_values()
            self.edit_options()

    def parameters(self, value):
        if self.sync:
            return
        self.safe(self.apply_params)

    def selected_region_order(self):
        s = self.sketch
        if not s or s.selection_kind!='region':
            return []
        ordered = [k for k in self.region_order if k in s.selected and k in s.regions]
        extra = sorted(k for k in s.selected if k in s.regions and k not in ordered)
        return ordered+extra

    def select_latest_region(self, key):
        if (key and self.sketch and self.sketch.selection_kind=='region'
                and key in self.sketch.selected and key in self.sketch.regions):
            self.active_region = key
            ordered = self.selected_region_order()
            if key not in ordered:
                ordered.append(key)
            self.region_order = ordered
            self.load_region_params(key)
        else:
            self.active_region = None
            if not self.sketch or self.sketch.selection_kind!='region':
                self.region_order = []
                self.sync = True
                try:
                    if self.rule.count() > 3:
                        self.rule.removeItem(3)
                    for field in (self.count, self.spacing, self.angle):
                        field.clear_mixed()
                    self.rule.setCurrentIndex(self.values[0])
                    self.show_rule()
                finally:
                    self.sync = False

    def load_region_params(self, key=None):
        s = self.sketch
        if not s:
            return
        keys = self.selected_region_order()
        if not keys and key and key in s.regions:
            keys = [key]
        regions = [s.regions[k] for k in keys if s.regions[k].rules]
        if not regions:
            return
        rules = [r.rules[0] or paving.default(s.settings) for r in regions]
        scale = getattr(s.surface,'unit_scale',1.)
        kinds = [rule_ui.rule_index(r) for r in rules]
        counts = [int(r.amount) for r in rules if r.fixed]
        spacings = [r.amount/scale for r in rules if not r.fixed]
        angles = [r.angle for r in rules]
        values = list(self.values)
        values[0] = kinds[0]
        if counts:
            values[1] = counts[0]
        if spacings:
            values[2] = spacings[0]
        values[3] = angles[0]
        self.set_values(tuple(values))
        def fmt_list(items, suffix=''):
            parts = [('%g' % v)+suffix for v in items]
            full = '(' + ','.join(parts) + ')'
            short = full if len(parts) <= 6 else '(' + ','.join(parts[:6]) + ',...)'
            return short, full
        self.sync = True
        try:
            if len(set(kinds)) > 1:
                if self.rule.count() <= 3:
                    self.rule.addItem(self.t('mixed_rules'))
                else:
                    self.rule.setItemText(3, self.t('mixed_rules'))
                self.rule.setCurrentIndex(3)
                self.rule.setToolTip(', '.join(self.rule.itemText(k) for k in kinds))
            else:
                self.rule.setToolTip('')
            if len(set(counts)) > 1:
                text, full = fmt_list(counts)
                self.count.set_mixed(text, counts[0], full)
            if len(set(spacings)) > 1:
                text, full = fmt_list(spacings)
                self.spacing.set_mixed(text, spacings[0], full)
            if len(set(angles)) > 1:
                text, full = fmt_list(angles, '°')
                self.angle.set_mixed(text, angles[0], full)
            self.show_rule()
        finally:
            self.sync = False

    def rule_from_values(self, values, surface, existing=None):
        kind, count, spacing, angle = values[:4]
        scale = getattr(surface,'unit_scale',1.)
        if kind == project.RULE_AUTO:
            return paving.Rule(count,True,angle,paving.FIXED_RIM,0)
        if kind == project.RULE_COUNT:
            if existing and existing.fixed and existing.mode != paving.FIXED_RIM:
                return paving.Rule(count,True,angle,existing.mode,existing.rows)
            return paving.Rule(count,True,angle,paving.AUTO,0)
        if existing and not existing.fixed:
            return paving.Rule(spacing*scale,False,angle,existing.mode,existing.rows)
        return paving.Rule(spacing*scale,False,angle,paving.AUTO,0)

    def update_last_extrude(self, new_rows):
        rec = self.last_extrude
        if not rec or not self.editing or not self.sketch:
            return False
        s = self.sketch
        region = s.regions.get(rec['region'])
        if (s.continuation != 'extrude' or region is None or region.locked or
                s.surface is not rec['source'].surface or region.grid is not rec['grid']):
            self.last_extrude = None
            return False
        op = advanced.Extrusion(rec['source'], int(new_rows), rec['axis'])
        draft = op.build(rec['source'], rec['offset'], snaps=rec.get('snaps'))
        draft.continuation = 'extrude'
        new_key = 'A%d' % draft.serial
        rec['region'] = new_key
        rec['rows'] = int(new_rows)
        rec['grid'] = draft.regions[new_key].grid
        self.sketch = draft
        self.preview = Preview(draft)
        return True

    def apply_params(self):
        sender = self.sender()
        before = self.frame()
        if sender is self.rule and self.rule.currentIndex() >= 3:
            return
        values = self.read_values()
        keep_extrude = False
        had_locked = False
        try:
            if self.sketch:
                settings = self.grid_settings(values,self.sketch.surface)
                if sender is self.copy_rows:
                    self.sync = True
                    try:
                        self.ring_rows.setValue(self.copy_rows.value())
                    finally:
                        self.sync = False
                    if self.ring_session and self.ring_session.last_band_editable:
                        if self.ring_session.update_last_rows(self.copy_rows.value(), joins.bridge):
                            self.values = values
                            self.update_ring_ui()
                            self.update_status()
                            self.paint()
                        return
                    if self.last_extrude is not None:
                        keep_extrude = self.update_last_extrude(self.copy_rows.value())
                elif (self.sketch.selection_kind=='region' and self.sketch.selected
                        and sender in (self.rule, self.count, self.spacing, self.angle)):
                    scale = getattr(self.sketch.surface,'unit_scale',1.)
                    keys = self.selected_region_order()
                    had_locked = any(self.sketch.regions[k].locked for k in keys)
                    targets = [self.sketch.regions[k] for k in keys if not self.sketch.regions[k].locked]
                    if targets:
                        updates = {}
                        for r in targets:
                            cur = r.rules[0] or paving.default(self.sketch.settings)
                            if sender is self.rule:
                                new_rule = self.rule_from_values(values, self.sketch.surface, cur)
                            elif sender is self.count:
                                mode = cur.mode if cur.fixed else paving.AUTO
                                rows = cur.rows if cur.fixed else 0
                                new_rule = paving.Rule(int(values[1]), True, cur.angle, mode, rows)
                            elif sender is self.spacing:
                                mode = cur.mode if not cur.fixed else paving.AUTO
                                rows = cur.rows if not cur.fixed else 0
                                new_rule = paving.Rule(values[2]*scale, False, cur.angle, mode, rows)
                            else:
                                new_rule = paving.Rule(cur.amount, cur.fixed, values[3], cur.mode, cur.rows)
                            if any(old != new_rule for old in r.rules):
                                updates[r] = (new_rule,)*len(r.parts)
                        if updates:
                            changes = [(r, r.parts) for r in updates]
                            self.sketch._update(changes, rules=updates, rebuilding=True)
                self.sketch.settings = settings
        except Exception:
            self.set_values(self.values)
            raise
        self.values = values
        if sender is self.rule and self.rule.count() > 3:
            self.sync = True
            try:
                self.rule.removeItem(3)
                self.rule.setToolTip('')
            finally:
                self.sync = False
        if sender in (self.count, self.spacing, self.angle):
            sender.clear_mixed()
        self.show_rule()
        self.remember(before, keep_extrude=keep_extrude)
        if had_locked and self.sketch.selection_kind=='region' and self.sketch.selected:
            self.load_region_params()
        self.refresh()

    def load(self):
        surface = self.host.read()
        self.end_gesture()
        before = self.frame()
        self.stop()
        self.active_region = None
        self.region_order = []
        self.last_extrude = None
        self.ring_session = None
        self.box_cache = None
        self.sketch = Sketch(surface, self.grid_settings(self.values,surface))
        self.preview = Preview(self.sketch)
        self.remember(before)
        self.refresh()
        self.log('loaded', surface.name)

    def export_sketch(self):
        if not self.sketch or not self.sketch.points:
            raise Problem('no_sketch')
        dialog = W.QFileDialog(self,self.t('save_sketch'))
        dialog.setAcceptMode(W.QFileDialog.AcceptSave)
        dialog.setNameFilter(self.t('file_filter'))
        dialog.setDefaultSuffix('topoline')
        dialog.selectFile('Sketch.topoline')
        if dialog.exec_():
            self.save_file(dialog.selectedFiles()[0])

    def save_file(self, path):
        raw = project.encode(self.sketch,self.values)
        out = C.QSaveFile(path)
        if not out.open(C.QIODevice.WriteOnly):
            raise Problem('file_write')
        if out.write(raw) != len(raw):
            out.cancelWriting()
            raise Problem('file_write')
        if not out.commit():
            raise Problem('file_write')
        self.log('saved',path)

    def import_sketch(self):
        path = W.QFileDialog.getOpenFileName(self,self.t('open_sketch'),'',self.t('file_filter'))[0]
        if path:
            self.open_file(path)

    def open_file(self, path):
        surface = self.sketch.surface if self.sketch else self.host.read()
        if not surface.valid():
            raise Problem('lost')
        try:
            with open(path,'rb') as src:
                raw = src.read(project.LIMIT+1)
        except (IOError,OSError):
            raise Problem('file_read')
        sketch,values = project.decode(raw,surface)
        self.ring_session = None
        self.reset_edit()
        self.end_gesture()
        before = self.frame()
        self.active_region = None
        self.region_order = []
        self.last_extrude = None
        self.ring_session = None
        self.box_cache = None
        self.sketch,self.preview = sketch,Preview(sketch)
        self.set_values(values)
        self.remember(before,replacing=True)
        self.refresh()
        self.log('opened',len(sketch.points),len(sketch.regions))

    def switch(self):
        if self.editing:
            if self.pending and self.gesture.mode:
                self.cancel_gesture()
            if self.active_tool=='section' and self.ring_session:
                self.commit_ring()
            elif self.active_tool or self.stage:
                self.cancel_edit()
            if self.sketch.chain or self.sketch.continuation or self.sketch.ring_guide:
                self.key('escape')
            self.stop()
            return
        if self.sketch is None:
            self.load()
        if not self.sketch.surface.valid():
            raise Problem('lost')
        self.editing = True
        try:
            self.host.begin(self)
            self.fit_page(self.tabs.currentIndex())
        except Exception:
            self.stop()
            raise
        self.buttons()
        self.log('editing')

    def stop(self):
        if self.editing:
            if self.active_tool=='section' and self.ring_session:
                self.ring_session = None
            self.reset_edit()
            self.reset_keys()
            self.box_cache = None
            self.last_extrude = None
            self.clear_hover(False)
            self.editing = False
            self.end_gesture()
            self.sketch.clear_continuation()
            self.host.end()
            self.preview = Preview(self.sketch)
            self.buttons()
            self.log('stopped')

    def uses_face_fill(self):
        return bool(getattr(self.host, 'face_selection_fill', False)
                    and self.render_faces.isChecked()
                    and getattr(self.host, 'overlay', True) is not None)

    def preview_groups(self, preview, areas, show_selection=True):
        return preview.groups(areas, show_selection,
                              render_faces=self.render_faces.isChecked(),
                              face_fill=self.uses_face_fill())

    def paint(self, brush=None):
        if self.editing:
            self.clear_hover(False, keep_tip=getattr(self, '_keep_tip', False))
            session = self.ring_session if self.active_tool=='section' else None
            if session and session.steps:
                active = session.active_draft
                groups = self.preview_groups(Preview(active), active.selection_kind=='region',
                                             show_selection=True)
                self.preview.base = groups
            else:
                groups = self.preview_groups(self.preview, self.sketch.selection_kind=='region',
                                             show_selection=not self.stage)
                if session:
                    self.preview.base = groups
            if self.stage and self.stage.source is self.sketch:
                groups = self.stage.draw(self,groups)
                self.preview.base = groups
            if brush is not None:
                stroke = self.gesture.stroke
                self.preview.extra = brush_hint(self.sketch,stroke.tool,brush,getattr(stroke,'percent',0))
                groups = groups+self.preview.extra
            self.host.draw(groups)

    def hover(self, view, xy, ctrl, shift, alt):
        if self.editing:
            previous = self.last_hover
            self.hint_pos = (view, xy, ctrl, shift, alt)
            self.last_hover = self.hint_pos
            if (previous and previous[3]!=shift) or (shift and (not previous or previous[2]!=ctrl)):
                self.update_status()
            if not self.alt_timer.isActive():
                self.alt_timer.start(40)
            if alt and not self.active_tool and not self.held:
                self.minus.move(view.global_point(xy)+C.QPoint(12,14))
                self.minus.show()
            else:
                self.minus.hide()
            if not self.hover_timer.isActive():
                self.hover_timer.start(20)

    def check_alt(self):
        # The keyboard focus may still be on a panel control. Poll only while
        # hovering the viewport, so a stationary pointer also responds to
        # Alt / Ctrl / Shift changes.
        if not self.last_hover or not self.editing:
            return
        view, xy, old_ctrl, old_shift, old_alt = self.last_hover
        mods = W.QApplication.queryKeyboardModifiers()
        ctrl = bool(mods & Q.ControlModifier)
        shift = bool(mods & Q.ShiftModifier)
        alt = bool(mods & Q.AltModifier)
        if (ctrl, shift, alt) != (old_ctrl, old_shift, old_alt):
            near = (G.QCursor.pos()-view.global_point(xy)).manhattanLength() <= 4
            blocked = bool(W.QApplication.activeModalWidget() or W.QApplication.activePopupWidget())
            if not near or blocked:
                if alt != old_alt and alt:
                    self.clear_hover()
                return
            self.safe(self.hover, view, xy, ctrl, shift, alt)

    def draw_hover(self):
        if not self.editing or not self.hint_pos:
            return
        hint, self.hint_pos = self.hint_pos, None
        preview = self.preview
        extra = self.safe(self.hover_groups,*hint) or []
        prev = preview.extra
        changed = (len(extra) != len(prev) or
                   any(a != b or style(a) != style(b) for a, b in zip(extra, prev)))
        if changed:
            preview.extra = extra
            self.safe(self.host.draw, preview.base+extra)

    def hover_groups(self, view, xy, ctrl, shift, alt):
        if self.wheel.isVisible():
            self.tip.hide()
            return []
        if self.active_tool:
            self.tip.hide()
            return [] if alt else self.gesture.advanced_hint(view,xy)
        if self.held:
            self.tip.hide()
            return self.preview.hover(view,xy,True,False,False,0,allow_faces=False)
        if shift and not alt:
            tool = self.tool
            if hasattr(view,'global_point'):
                text = self.brush_label(False)+'   '+self.brush_keys()
                pos = view.global_point(xy)+C.QPoint(18,22)
                if self.tip.text() != text:
                    self.tip.setText(text)
                    self.tip.adjustSize()
                if self.tip.pos() != pos:
                    self.tip.move(pos)
                if not self.tip.isVisible():
                    self.tip.show()
            else:
                self.tip.hide()
            if tool=='vertex':
                return self.gesture.vertex_hint(view,xy)
            return brush_hint(self.sketch,tool,view.hit(xy),self.brush_options(tool)[0])
        self.tip.hide()
        s = self.sketch
        has_sel = bool(s and not s.chain and (
            s.nodes or s.lines or
            (s.selection_kind=='face' and s.faces) or
            (s.selection_kind=='region' and s.selected)))
        return self.preview.hover(view,xy,ctrl,False,alt,0,
                                  allow_create=not has_sel,
                                  face_fill=self.uses_face_fill())

    def clear_hover(self, redraw=True, keep_tip=False):
        self.hover_timer.stop()
        self.alt_timer.stop()
        self.minus.hide()
        if not keep_tip:
            self.tip.hide()
        self.hint_pos = self.last_hover = None
        if self.preview and self.preview.extra:
            self.preview.extra = []
            if redraw and self.editing:
                self.safe(self.host.draw, self.preview.base)

    def refresh(self):
        s = self.sketch
        if not s or s.selection_kind!='region' or self.active_region not in s.selected:
            self.active_region = None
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
                count = self.t('count').format(len(r.grid.faces)) if r.grid else self.t('draft')
                values = (r.key, r.name, count, '', '',rule_ui.caption(self,r))
                for col, text in enumerate(values):
                    cell = W.QTableWidgetItem(text)
                    flags = Q.ItemIsEnabled | Q.ItemIsSelectable
                    if col == 1:
                        flags |= Q.ItemIsEditable
                    if col == 2 and r.issue:
                        cell.setToolTip(self.t(r.issue))
                        cell.setForeground(G.QColor('#ffba63'))
                    if col==5:
                        detail = [text]
                        if r.grid and r.grid.adaptive:
                            detail.append(self.t('adaptive'))
                        cell.setToolTip(' · '.join(detail))
                    if col in (3,4):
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

    def activate_row(self,row,col):
        # A newly filled patch may already be highlighted in the table.
        if self.sketch and col<3:
            if self.sketch.selection_kind!='region':
                self.choose()
            elif 0 <= row < self.table.rowCount():
                key = self.table.item(row,0).text()
                if key in self.sketch.selected and key != self.active_region:
                    self.select_latest_region(key)

    def choose(self):
        if self.sync or not self.sketch:
            return
        before = self.frame()
        old = set(self.sketch.selected)
        rows = sorted(index.row() for index in self.table.selectionModel().selectedRows())
        new = {self.table.item(row, 0).text() for row in rows}
        added = new - old
        self.sketch.select_regions(new)
        if added:
            self.region_order = [k for k in self.region_order if k in new]
            for row in rows:
                rk = self.table.item(row,0).text()
                if rk in added and rk not in self.region_order:
                    self.region_order.append(rk)
            current_row = self.table.currentRow()
            current_key = self.table.item(current_row, 0).text() if 0 <= current_row < self.table.rowCount() else None
            if len(added) == 1:
                latest = next(iter(added))
            elif current_key in added:
                latest = current_key
            else:
                latest = next(self.table.item(row, 0).text() for row in reversed(rows)
                              if self.table.item(row, 0).text() in added)
            self.select_latest_region(latest)
        elif len(new) == 1:
            latest = next(iter(new))
            self.region_order = [latest]
            if latest != self.active_region:
                self.select_latest_region(latest)
        else:
            self.region_order = [k for k in self.region_order if k in new]
            if self.active_region not in new:
                self.active_region = None
            if new:
                self.load_region_params(self.region_order[-1] if self.region_order else None)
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
            self.sketch.set_visible([r],item.checkState() == Q.Checked)
        if item.column() == 4:
            r.locked = item.checkState() == Q.Checked
        self.remember(before)
        self.log('changed', r.key)
        self.safe(self.paint)

    def eventFilter(self, obj, event):
        if C is None:  # Python 2 cleared the previous module on script reload.
            return False
        kind = event.type()
        if obj is self.table:
            if (kind in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress) and
                    event.key() == Q.Key_Delete and event.modifiers() == Q.NoModifier and
                    self.table.state() != W.QAbstractItemView.EditingState):
                event.accept()
                if kind == C.QEvent.KeyPress and not event.isAutoRepeat():
                    self.safe(self.region,'remove')
                return True
            if (kind in (C.QEvent.ShortcutOverride,C.QEvent.KeyPress) and
                    event.key() == Q.Key_H and event.modifiers() == Q.ControlModifier and
                    self.table.state() != W.QAbstractItemView.EditingState):
                event.accept()
                if kind == C.QEvent.KeyPress and not event.isAutoRepeat():
                    self.safe(self.key,'merge')
                return True
        elif obj is self.table.viewport():
            # Keep the native right-button press from collapsing a multi-selection
            # or toggling a checkbox before the context menu event arrives.
            if kind in (C.QEvent.MouseButtonPress,C.QEvent.MouseButtonRelease,C.QEvent.MouseButtonDblClick):
                if event.button() == Q.RightButton:
                    return True
            if kind == C.QEvent.ContextMenu:
                self.safe(self.region_menu,event.pos())
                return True
        return False

    def region_menu(self, pos):
        table = self.table
        item = table.itemAt(pos)
        if not item or not self.sketch:
            return
        if not item.isSelected():
            table.setCurrentCell(item.row(),0,C.QItemSelectionModel.ClearAndSelect | C.QItemSelectionModel.Rows)
        group = self.sketch.chosen(locked=True)
        locked = any(r.locked for r in group)
        menu = W.QMenu(self)

        def add(key, enabled=True):
            entry = menu.addAction(self.t(key))
            entry.setData(key)
            entry.setEnabled(enabled)

        if any(r.visible for r in group):
            add('hide')
        if any(not r.visible for r in group):
            add('show')
        if any(not r.locked for r in group):
            add('lock')
        if locked:
            add('unlock')
        menu.addSeparator()
        if len(group) > 1:
            add('merge',not locked)
        add('mirror')
        add('region_rule',not locked)
        add('rebuild',not locked)
        menu.addSeparator()
        add('remove',not locked)
        try:
            choice = menu.exec_(table.viewport().mapToGlobal(pos))
            if choice:
                self.region(choice.data())
        finally:
            menu.deleteLater()

    def confirm_weld(self, source, target):
        if hasattr(self, 'confirm_weld_snap') and not self.confirm_weld_snap.isChecked():
            return True
        self.host.draw(self.preview.base+[(CLOSE,[],[self.sketch.points[target]])])
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('weld'))
        dialog.setIcon(W.QMessageBox.Question)
        dialog.setTextFormat(Q.PlainText)
        if source is None:
            point = self.t('stroke_end')
        elif isinstance(source, int):
            point = self.t('guide_id').format(source)
        else:
            point = self.t(source)
        dialog.setText(self.t('weld_prompt').format(point,target))
        dialog.setInformativeText(self.t('weld_note'))
        weld = dialog.addButton(self.t('weld'),W.QMessageBox.AcceptRole)
        separate = dialog.addButton(self.t('separate'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(separate)
        dialog.setEscapeButton(separate)
        try:
            dialog.exec_()
            return dialog.clickedButton() == weld
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None
            dialog.deleteLater()

    def confirm_weld_batch(self, pairs_list, kind='drag'):
        pairs_list = list(pairs_list)
        if not pairs_list:
            return False
        if hasattr(self, 'confirm_weld_snap') and not self.confirm_weld_snap.isChecked():
            return True
        if len(pairs_list) == 1:
            return self.confirm_weld(pairs_list[0][0], pairs_list[0][1])
        targets = [self.sketch.points[t] for _, t in pairs_list if t in self.sketch.points]
        self.host.draw(self.preview.base+[(CLOSE,[],targets)])
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('weld'))
        dialog.setIcon(W.QMessageBox.Question)
        dialog.setTextFormat(Q.PlainText)
        items = []
        for src, tgt in pairs_list[:8]:
            if src is None:
                label = self.t('stroke_end')
            elif isinstance(src, int):
                label = self.t('guide_id').format(src)
            else:
                label = self.t(src)
            items.append(self.t('weld_batch_item').format(label, tgt))
        summary = ', '.join(items)+(' …' if len(pairs_list) > 8 else '')
        dialog.setText(self.t('weld_batch_prompt').format(len(pairs_list)))
        dialog.setInformativeText(summary+'\n'+self.t('weld_batch_note'))
        weld = dialog.addButton(self.t('weld_all'),W.QMessageBox.AcceptRole)
        separate = dialog.addButton(self.t('separate'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(separate)
        dialog.setEscapeButton(separate)
        try:
            dialog.exec_()
            return dialog.clickedButton() == weld
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None
            dialog.deleteLater()

    def confirm_join(self, regions, target):
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('join'))
        dialog.setIcon(W.QMessageBox.Question)
        dialog.setTextFormat(Q.PlainText)
        names = ', '.join(r.key for r in regions)
        if isinstance(target,tuple):
            message = self.t('split_prompt').format(names,*target)
        else:
            message = self.t('join_prompt').format(names,target)
        dialog.setText(message)
        dialog.setInformativeText(self.t('join_note'))
        join = dialog.addButton(self.t('join'),W.QMessageBox.AcceptRole)
        separate = dialog.addButton(self.t('separate'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(separate)
        dialog.setEscapeButton(separate)
        try:
            dialog.exec_()
            return dialog.clickedButton() == join
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None
            dialog.deleteLater()

    def confirm_remove(self, group):
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('remove_title'))
        dialog.setIcon(W.QMessageBox.Warning)
        dialog.setTextFormat(Q.PlainText)
        dialog.setText(self.t('remove_prompt').format(len(group)))
        ids = ', '.join(r.key for r in group[:8])
        if len(group) > 8:
            ids += ' …'
        dialog.setInformativeText(ids+'\n'+self.t('remove_note'))
        remove = dialog.addButton(self.t('remove'),W.QMessageBox.DestructiveRole)
        cancel = dialog.addButton(self.t('cancel'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        try:
            dialog.exec_()
            return dialog.clickedButton() == remove
        finally:
            dialog.deleteLater()

    def region(self, action):
        s = self.sketch
        if not s:
            raise Problem('select')
        group = s.chosen(locked=action in ('mirror','hide','show','lock','unlock'))
        if action == 'remove' and not self.confirm_remove(group):
            return
        before = self.frame()
        if action == 'region_rule':
            if not rule_ui.edit(self):
                return
        elif action in ('hide','show'):
            s.set_visible(group,action == 'show')
        elif action in ('lock','unlock'):
            for r in group:
                r.locked = action == 'lock'
        elif action == 'mirror':
            dialog = W.QMessageBox(self)
            dialog.setWindowTitle(self.t('mirror'))
            dialog.setText(self.t('axis'))
            axes = [dialog.addButton(k, W.QMessageBox.ActionRole) for k in 'XYZ']
            dialog.addButton(self.t('cancel'), W.QMessageBox.RejectRole)
            dialog.exec_()
            if dialog.clickedButton() not in axes:
                return
            group = s.mirror(axes.index(dialog.clickedButton()))
        elif action == 'merge':
            total = sum(len(r.grid.faces) for r in group if r.grid)
            duplicates = [r.key for r in group if not r.grid]
            try:
                merged = s.merge()
            except Problem as exc:
                if exc.args[0] != 'seam':
                    raise
                if not question(self,self.t('merge'),self.t('merge_retry'),self.t('merge'),self.t('cancel')):
                    return
                merged = s.merge(remesh=True)
            if duplicates:
                self.log('covered',', '.join(duplicates))
            if len(merged.grid.faces) != total:
                self.log('remeshed',total,len(merged.grid.faces))
        else:
            getattr(s, action)()
        if not self.remember(before):
            return
        self.refresh()
        self.log('done', action, ', '.join(r.key for r in group))

    def generate(self):
        if self.ring_session and self.ring_session.ring_count:
            raise Problem('finish_ring')
        if self.stage and self.stage.result and self.apply_edit.isEnabled():
            raise Problem('finish_edit')
        if not self.sketch:
            raise Problem('empty')
        if not self.sketch.surface.valid():
            raise Problem('lost')
        vertices, faces = self.sketch.output()
        command = self.host.create(vertices, faces)
        self.remember(self.frame(), command)
        self.log('created', command.name, len(faces))

    def added(self, region):
        if region and region.grid:
            self.log('added', region.key, len(region.grid.faces))
        elif region:
            self.log('unfilled', region.issue, region.key)

    def finish(self):
        guide_edit(self,'finish')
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

    def pause_brush(self):
        self.brush_timer.stop()
        self.brush_view = None

    def schedule_brush(self, view):
        stroke = self.gesture.stroke
        if (self.editing and self.pending and self.gesture.mode == 'brush' and
                stroke.tool in ('relax','density','push') and stroke.strength and stroke.last is not None):
            self.brush_view = view
            self.brush_timer.start(90)

    def repeat_brush(self):
        view = self.brush_view
        if view is None:
            return
        self.pause_brush()
        if W.QApplication.activeModalWidget() or W.QApplication.activePopupWidget():
            self.safe(self.cancel_gesture)
            return
        self.safe(self.handle_pointer,'repeat',view,None)

    def end_gesture(self):
        self.pause_brush()
        if self.gesture.mode in ('brush','advanced','face_drag','face_pending','face_pick'):
            return self.cancel_gesture()
        self.gesture.mode = None
        self.gesture.stroke = None
        self.gesture.operation = None
        self.gesture.extrude_snaps = []
        self.gesture.pending_extend_target = None
        self.box(None)
        before, self.pending = self.pending, None
        if before:
            # Merge only the first selection click of this same double click.
            past = self.history.past
            if (self.gesture.double and self.single_pick and past and
                    past[-1][0] is self.single_pick and not self.gesture.ctrl and
                    not self.held and not self.active_tool and
                    (self.sketch.chain or self.sketch.points!=before.sketch.points)):
                before = self.single_pick
                self.history.cost -= past.pop()[3]
            self.remember(before)
            if past and past[-1][0] is before:
                self.single_pick = before if self.gesture.pick_only else None
                if self.single_pick:
                    self.pick_xy = self.gesture.anchor
                    self.pick_timer = C.QElapsedTimer()
                    self.pick_timer.start()

    def cancel_gesture(self):
        self.pause_brush()
        if self.stage:
            self.reset_edit()
        before, self.pending = self.pending, None
        self.gesture.mode = None
        self.gesture.stroke = None
        self.gesture.operation = None
        self.gesture.extrude_snaps = []
        self.gesture.pending_extend_target = None
        self.box(None)
        if before:
            if (self.active_tool == 'section' and self.ring_session is not None
                    and self.ring_session.base is self.sketch):
                self.preview = Preview(self.sketch)
                self.set_values(before.params)
                self.update_ring_ui()
                self.update_status()
                self.safe(self.paint)
            else:
                self.sketch, values = before.restore()
                self.preview = Preview(self.sketch)
                self.set_values(values)
                self.refresh()

    def apply_box_choice(self, cache):
        kind, items = cache['items'][cache['index']]
        s = self.sketch
        s.clear_selection()
        if kind == 'node':
            s.nodes = set(items)
        elif kind == 'line':
            s.lines = set(items)
        elif kind == 'region':
            s.select_regions(items)
            self.region_order = sorted(items)
            self.select_latest_region(self.region_order[-1] if self.region_order else None)
        else:
            s.faces = set(items)
            s.selection_kind = 'face'

    def cycle_box(self):
        cache = self.box_cache
        if not cache or len(cache['items']) < 2:
            return False
        cache['index'] = (cache['index'] + 1) % len(cache['items'])
        self.apply_box_choice(cache)
        return True

    def pointer(self, event, view, xy, *flags):
        if not self.editing:
            return
        if self.wheel.isVisible():
            if event=='press' and flags[3]:
                self.reset_keys()
                self.update_status()
            return
        if event == 'press':
            self.clear_hover()
            ctrl_edit_rmb = flags[3] and flags[0] and self.active_tool in advanced.EDIT_TOOLS
            if flags[3] and self.active_tool == 'section':
                if self.pending and self.gesture.mode and not self.gesture.right:
                    self.safe(self.cancel_gesture)
                self.safe(self.commit_ring)
                return
            if flags[3] and self.stage and not ctrl_edit_rmb:
                self.safe(self.cancel_edit)
                if self.pending:
                    self.safe(self.cancel_gesture)
                return
            if flags[3] and self.pending and self.gesture.mode and not self.gesture.right:
                self.safe(self.cancel_gesture)
                return
            self.end_gesture()
            # Maya can deliver an extra ordinary press at the same position
            # before MouseButtonDblClick. Retain only this click sequence.
            if self.single_pick and (distance2(self.pick_xy,xy)>25 or
                    self.pick_timer.elapsed()>W.QApplication.doubleClickInterval()):
                self.single_pick = None
            self.pending = self.frame()
        try:
            self.safe(self.handle_pointer, event, view, xy, *flags)
        finally:
            if event == 'release':
                self.end_gesture()
                if self.editing:
                    self.last_hover = (view,xy,False,False,False)
                    self.alt_timer.start(40)

    def handle_pointer(self, event, view, xy, *flags):
        if event == 'move' and self.brush_view is not None and self.gesture.path_xy == xy:
            return
        self.pause_brush()
        try:
            if event == 'repeat':
                self.gesture.repeat(view)
            else:
                getattr(self.gesture, event)(view,xy,*flags)
            self.schedule_brush(view)
        except Exception:
            if self.gesture.mode in ('brush','advanced','face_drag','face_pick') or self.gesture.stroke is not None:
                self.cancel_gesture()
            raise

    def shortcut_edit(self, tool):
        if self.active_tool == tool and self.stage is not None:
            if self.stage.result and self.apply_edit.isEnabled():
                self.commit_edit()
            else:
                text = self.edit_status.text() or self.t('groups_needed')
                self.alert(tool, text)
            return
        s = self.sketch
        if not s or s.selection_kind != 'guide' or s.chain:
            self.alert(tool, self.t('bridge_key_need' if tool == 'bridge' else 'weld_key_need'))
            return
        from .editing import two_edge_chains
        if tool == 'bridge':
            ok = two_edge_chains(s)
        else:
            ok = (len(s.nodes) == 2 and not s.lines) or two_edge_chains(s)
        if not ok:
            self.alert(tool, self.t('bridge_key_need' if tool == 'bridge' else 'weld_key_need'))
            return
        prev_tab = self.tabs.currentIndex()
        self.tabs.setCurrentIndex(ADVANCED)
        self._return_tab = prev_tab if prev_tab != ADVANCED else None
        self.choose_advanced(tool)
        self.begin_edit()
        self.update_edit(popup_error=True)
        if self.stage and self.stage.error:
            self.reset_edit(keep=False)
            self.restore_return_tab()
            self.paint()
        self.update_status()

    def key(self, action):
        if action in ('undo', 'redo'):
            return self.travel(action == 'redo')
        if not self.accepts(action):
            return
        if action in ('smaller','larger'):
            if self.gesture.mode is None:
                hint = self.last_hover
                field = self.controls[self.tool][0]
                self._keep_tip = bool(hint and hint[3] and not hint[4])
                try:
                    field.stepBy(1 if action == 'larger' else -1)
                finally:
                    self._keep_tip = False
                if hint:
                    self.hover(*hint)
                    if hint[3] and not hint[4]:
                        self.draw_hover()
            return
        if action=='ring':
            if self.active_tool=='section':
                self.commit_ring()
            else:
                prev_tab = self.tabs.currentIndex()
                self.tabs.setCurrentIndex(ADVANCED)
                self._return_tab = prev_tab if prev_tab != ADVANCED else None
                self.choose_advanced('section')
            return
        if action in ('bridge','join_weld'):
            return self.shortcut_edit(action)
        if action=='escape':
            wheel = self.wheel.isVisible()
            self.reset_keys()
            if wheel:
                self.clear_hover()
                self.update_status()
                return
            if self.pending and self.gesture.mode:
                self.cancel_gesture()
                if self.active_tool == 'section':
                    if not (self.ring_session and self.ring_session.ring_count):
                        self.commit_ring()
                elif self.active_tool:
                    self.cancel_edit()
                return
            if self.active_tool == 'section':
                self.commit_ring()
                return
            if self.active_tool or self.stage:
                self.cancel_edit()
                return
        elif self.active_tool == 'section':
            if action == 'finish':
                self.commit_ring()
                return
            if action == 'back':
                self.ring_back()
                return
            if action in ('delete','all'):
                return
        elif self.active_tool and action in ('finish','back','delete','all'):
            return
        self.end_gesture()
        before = self.frame()
        s = self.sketch
        if action=='escape':
            self.clear_hover(False)
            had_state = bool(s.chain or s.continuation or s.ring_guide)
            s.continuation = None
            s.ring_guide = None
            s.end_stroke()
            if not had_state and (s.nodes or s.lines or s.faces or s.selected):
                self.box_cache = None
                s.clear_selection()
        elif action == 'face':
            if not self.cycle_box():
                return
        elif action == 'finish':
            self.box_cache = None
            self.finish()
        elif action == 'merge':
            if not self.sketch or self.sketch.selection_kind!='region' or len(self.sketch.selected) < 2:
                return
            self.box_cache = None
            return self.region('merge')
        elif action == 'delete':
            self.box_cache = None
            if s.selection_kind=='region':
                return self.region('remove')
            if s.selection_kind=='face':
                full = s.full_faces()
                if full and not self.confirm_remove([s.regions[k] for k in sorted(full)]):
                    return
                s.delete_faces()
            else:
                s.erase(s.nodes,s.lines)
        elif action == 'all':
            self.box_cache = None
            if s.selection_kind=='face':
                s.select_faces(s.region_faces(s.regions))
            elif s.selection_kind=='region':
                s.select_regions(k for k,r in s.regions.items() if r.visible)
            else:
                if len(s.chain)==1:
                    s.end_stroke()
                s.clear_continuation()
                s.nodes = s.visible()[0]
                s.lines.clear()
        elif action == 'back':
            self.box_cache = None
            s.back()
        elif action == 'tab':
            self.tabs.setCurrentIndex((self.tabs.currentIndex()+1) % self.tabs.count())
            return
        self.remember(before)
        self.refresh()

    def accepts(self, action):
        if action in ('smaller','larger'):
            return self.editing and self.tool != 'vertex'
        if action == 'merge':
            return bool(self.editing or (self.sketch and self.sketch.selection_kind=='region' and len(self.sketch.selected)>1))
        return self.editing or action in ('undo','redo')

    def event(self, event, widget_event=W.QWidget.event):
        # Qt can still deliver DeferredDelete after the module globals are gone.
        if C is not None and event.type() in (C.QEvent.KeyPress,C.QEvent.KeyRelease,C.QEvent.ShortcutOverride):
            if self.key_event(event):
                return True
        return widget_event(self, event)

    def closeEvent(self, event):
        if self.active_tool=='section':
            self.ring_session = None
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
