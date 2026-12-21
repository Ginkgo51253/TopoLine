# -*- coding: utf-8 -*-
"""Transient viewport UI. Never steal the host's mouse capture or keyboard focus."""
from __future__ import division, unicode_literals
from math import atan2, sin, cos, pi
from .qt import Q, C, W, G, shortcut
from .brushes import TOOLS
from .geometry import Problem
from . import advanced


def _escape_html(text):
    return text.replace('&', '&amp;').replace('<', '&lt;').replace('>', '&gt;')


def overlay(widget):
    widget.setAttribute(Q.WA_ShowWithoutActivating)
    widget.setAttribute(Q.WA_TransparentForMouseEvents)
    widget.setAttribute(Q.WA_TranslucentBackground)


WHEEL_INNER = 45


class Wheel(W.QWidget):
    def __init__(self, ui):
        W.QWidget.__init__(self,ui,Q.ToolTip | Q.FramelessWindowHint | Q.WindowTransparentForInput)
        overlay(self)
        self.ui = ui
        self.setFixedSize(268,268)
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.track)
        self.index = None

    def begin(self):
        self.origin = G.QCursor.pos()
        self.index = None
        pos = self.origin-C.QPoint(134,134)
        screens = W.QApplication.screens()
        for screen in screens:
            area = screen.availableGeometry()
            if area.contains(self.origin):
                pos.setX(max(area.left(),min(pos.x(),area.right()-267)))
                pos.setY(max(area.top(),min(pos.y(),area.bottom()-267)))
                break
        self.move(pos)
        self.show()
        self.timer.start(16)

    def track(self):
        offset = G.QCursor.pos()-self.origin
        x,y = offset.x(),offset.y()
        i = None if x*x+y*y<WHEEL_INNER*WHEEL_INNER else int((atan2(x,-y)*5/(2*pi)+5.5)%5)
        if self.index!=i:
            self.index = i
            self.update()

    def finish(self, commit=False):
        self.timer.stop()
        if commit:
            self.track()
        self.hide()
        if commit and self.index is not None:
            self.ui.choose_brush(TOOLS[self.index])

    def paintEvent(self,event):
        painter = G.QPainter(self)
        try:
            painter.setRenderHint(G.QPainter.Antialiasing)
            rect = C.QRect(3,3,262,262)
            for i,tool in enumerate(TOOLS):
                accent = '#84cdff' if i<3 else '#ffb66a'
                hot = i==self.index
                painter.setPen(G.QPen(G.QColor('#20242a'),2))
                painter.setBrush(G.QColor(accent if hot else ('#24384e' if i<3 else '#493725')))
                painter.drawPie(rect,(54-i*72)*16,72*16)
                t = 2*pi*i/5
                x,y = 134+int(86*sin(t)),134-int(86*cos(t))
                painter.setPen(G.QColor('#16222c' if hot else accent))
                text = str(i+1)+'\n'+self.ui.t(tool)
                painter.drawText(C.QRect(x-41,y-22,82,44),Q.AlignCenter,text)
            painter.setBrush(G.QColor('#22262e'))
            painter.setPen(G.QColor('#657485'))
            painter.drawEllipse(C.QPoint(134,134),WHEEL_INNER,WHEEL_INNER)
            painter.setPen(G.QColor('#ffffff'))
            painter.drawText(C.QRect(93,107,82,54),Q.AlignCenter,'B\n'+self.ui.t(self.ui.tool))
        finally:
            painter.end()


class Controls(object):
    def make_controls(self, layout):
        self.held = self.active_tool = None
        self.wheel = Wheel(self)
        self.tip = W.QLabel(self,Q.ToolTip | Q.FramelessWindowHint | Q.WindowTransparentForInput)
        overlay(self.tip)
        self.tip.setTextFormat(Q.PlainText)
        self.tip.setStyleSheet('background:#202630;color:#f2f6ff;border:1px solid #59697f;padding:4px')
        self.status = W.QLabel()
        self.status.setTextFormat(Q.RichText)
        self.status.setWordWrap(True)
        self.status.setAlignment(Q.AlignLeft | Q.AlignVCenter)
        self.status.setMinimumHeight(self.status.fontMetrics().lineSpacing() * 2 + 12)
        self.status.setStyleSheet('color:#f2c94c;background:#21252b;padding:5px 6px')
        layout.addWidget(self.status)

    def brush_label(self,ctrl=False):
        if self.tool=='vertex':
            return self.t('step_hint').format(self.t(self.tool),self.vertex_step.value())
        size,power,reverse = self.brush_options(self.tool)
        label = self.t(self.tool)
        if self.tool in self.directions:
            label += ' · '+self.directions[self.tool].itemText(int(reverse!=ctrl))
        return '{}  {:g}%  {:.2f}'.format(label,size,power)

    def brush_keys(self):
        if self.tool=='vertex':
            return self.t('vertex_keys')
        keys = self.t('brush_keys')
        return keys+'  '+self.t('ctrl_reverse') if self.tool in self.directions else keys

    def advanced_availability(self):
        s = self.sketch
        active = self.active_tool
        held = self.held
        avail = {
            'extend': held == 'extend',
            'extrude': held == 'extrude',
            'ring': active == 'section',
            'weld': active == 'join_weld',
            'bridge': active == 'bridge',
        }
        if not s or not self.editing or self.wheel.isVisible():
            return avail
        if s.selection_kind == 'guide' and not s.chain and not active:
            for validate, key in ((advanced.reference, 'extend'), (advanced.front, 'extrude')):
                try:
                    validate(s)
                    avail[key] = True
                except Problem:
                    pass
            from .editing import two_edge_chains
            if two_edge_chains(s):
                avail['bridge'] = True
                avail['weld'] = True
            elif len(s.nodes) == 2 and not s.lines:
                avail['weld'] = True
        return avail

    def advanced_keys_html(self):
        avail = self.advanced_availability()
        items = (
            ('extend', 'adv_key_extend'),
            ('extrude', 'adv_key_extrude'),
            ('ring', 'adv_key_ring'),
            ('weld', 'adv_key_weld'),
            ('bridge', 'adv_key_bridge'),
        )
        parts = []
        for flag, key in items:
            label = _escape_html(self.t(key))
            if avail.get(flag):
                parts.append('<b style="color:#ffd966">' + label + '</b>')
            else:
                parts.append('<span style="color:#b89b4a">' + label + '</span>')
        return ' &middot; '.join(parts)

    def update_status(self):
        self.status.show()
        s = self.sketch
        if not self.editing or not s:
            text = self.t('status_stopped' if s else 'status_no_model')
        elif self.wheel.isVisible():
            text = self.t('wheel_hint')
        elif self.active_tool:
            if self.active_tool=='section' and self.ring_session:
                session = self.ring_session
                if session.ring_count:
                    text = self.t('ring_next_status').format(
                        session.ring_count, session.band_count, session.face_count)
                else:
                    text = self.t('ring_first_status')
            else:
                text = self.t(self.active_tool)+'  ·  '+self.t('cancel_hint')
        elif self.held in ('extend','extrude'):
            text = self.t(self.held)+'  ·  '+self.t('drag_hint')
            if self.held=='extrude':
                text += '  '+self.t('rows_hint').format(self.copy_rows.value())
            try:
                (advanced.reference if self.held=='extend' else advanced.front)(s)
            except Problem as exc:
                text = self.message(exc.args[0],exc.args[1:])
        elif self.gesture.mode=='brush' or (self.last_hover and self.last_hover[3]):
            text = self.brush_label(False)
        elif s.chain:
            text = self.t('drawing_keys')
        elif s.selection_kind!='guide':
            text = self.t('area_count' if s.selection_kind=='region' else 'face_count').format(
                len(s.selected) if s.selection_kind=='region' else len(s.faces))
            if self.box_cache and len(self.box_cache['items'])>1:
                text += '  ·  '+self.t('cycle_hint')
        elif s.nodes or s.lines:
            text = self.t('selected_guides').format(len(s.nodes),len(s.lines))
            if self.box_cache and len(self.box_cache['items'])>1:
                text += '  ·  '+self.t('cycle_hint')
        else:
            text = self.t('ready_keys')
        top = '<span style="color:#f2c94c">' + _escape_html(text) + '</span>'
        self.status.setText(top + '<br>' + self.advanced_keys_html())

    def reset_keys(self):
        self.held = None
        self.wheel.finish()
        self.tip.hide()

    def key_event(self,event):
        mod = event.modifiers()
        ctrl,shift = bool(mod & Q.ControlModifier),bool(mod & Q.ShiftModifier)
        release = event.type()==C.QEvent.KeyRelease
        action = shortcut(event.key(),ctrl,shift)
        if release and not action:
            action = shortcut(event.key(),False,False)
        if not action or not self.accepts(action) or (mod & Q.AltModifier and not release):
            return False
        event.accept()
        if event.type()!=C.QEvent.ShortcutOverride and not event.isAutoRepeat():
            if action=='escape' and hasattr(self.host,'defer_escape'):
                if not release:
                    self.safe(self.host.defer_escape)
            else:
                self.safe(self.dispatch,action,release,ctrl,shift)
        return True

    def dispatch(self,action,release=False,ctrl=False,shift=False):
        if self.wheel.isVisible() and action not in ('escape','wheel'):
            return
        if action in ('control','shift'):
            if action=='control':
                ctrl = not release
            else:
                shift = not release
        elif action=='wheel':
            if release:
                if self.wheel.isVisible():
                    self.wheel.finish(True)
            elif not self.pending and not self.active_tool:
                self.held = None
                self.tip.hide()
                self.wheel.begin()
        elif action in ('extend','extrude'):
            if release:
                if self.held==action:
                    self.held = None
                    if (action == 'extrude' and not self.pending and self.sketch
                            and self.sketch.continuation == 'extrude'):
                        self.sketch.clear_continuation()
                        self.paint()
            elif not self.pending and not self.active_tool and not self.wheel.isVisible():
                self.held = action
        elif release:
            return
        elif action in ('ring','bridge','join_weld'):
            if not self.pending and not self.wheel.isVisible():
                self.key(action)
                return
        elif action=='face':
            if not self.pending and not self.active_tool and not self.wheel.isVisible():
                self.key('face')
                return
        elif action.startswith('brush'):
            if not self.pending and not self.active_tool:
                self.wheel.finish()
                self.choose_brush(TOOLS[int(action[-1])])
        else:
            return self.key(action)
        if self.last_hover and not self.pending:
            view,xy,_,_,alt = self.last_hover
            self.hover(view,xy,ctrl,shift,alt)
        self.update_status()
