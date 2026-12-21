# -*- coding: utf-8 -*-
"""Transactional advanced edits. Selection and previews live outside the active sketch."""
from __future__ import division, unicode_literals
from . import advanced, joins
from .refine import Relaxation
from .geometry import Problem, mean, mix
from .project import EDIT_PARAMS
from .qt import W, Q, Confirmation
from collections import Counter
from .interaction import (ADVANCED, BLUE, CLOSE, PINK, RING_ANCHOR, WHITE, YELLOW,
                          Preview, Tiles, distance2, trace)
from .network import drape

BRIDGE_FILL = (64, 152, 168)


def _irregular_vertices(grid):
    """Interior vertices of a quad grid whose valence is not 4 (3/5-poles)."""
    edge_faces = Counter()
    valence = Counter()
    for f in grid.faces:
        for i in range(4):
            u, v = f[i], f[(i+1)%4]
            edge_faces[(u, v) if u < v else (v, u)] += 1
            valence[u] += 1
    border = set()
    for (u, v), count in edge_faces.items():
        if count == 1:
            border.add(u)
            border.add(v)
    return [grid.vertices[i] for i, deg in valence.items() if i not in border and deg != 4]


def _split_edge_groups(edges):
    if len(edges) == 2:
        first, second = sorted(edges)
        return {first}, {second}
    parts = []
    for e in sorted(edges):
        group = {e}
        for part in parts[:]:
            if any(set(e).intersection(line) for line in part):
                group.update(part)
                parts.remove(part)
        parts.append(group)
    if len(parts) == 2:
        return parts[0], parts[1]
    return set(edges), set()


def two_edge_chains(s):
    """True when s.lines splits cleanly into two simple chains/loops (no stray points)."""
    if not s or s.selection_kind != 'guide' or s.chain or not s.lines:
        return False
    endpoints = {i for e in s.lines for i in e}
    if s.nodes - endpoints:
        return False
    left, right = _split_edge_groups(s.lines)
    if not left or not right:
        return False
    for group in (left, right):
        ids = {i for e in group for i in e}
        try:
            advanced.order(ids, group)
        except Problem:
            return False
    return True


class GroupDialog(W.QDialog):
    """Non-modal inspector for editing group A or B while picking in the viewport."""
    def __init__(self, ui, side):
        W.QDialog.__init__(self, ui, Q.Tool)
        self.setAttribute(Q.WA_DeleteOnClose)
        self.setModal(False)
        self.ui = ui
        self.side = side
        self._closing = False
        self.setMinimumWidth(260)
        self.resize(290, 270)
        layout = W.QVBoxLayout(self)
        layout.setContentsMargins(8, 8, 8, 8)
        layout.setSpacing(6)
        self.summary = W.QLabel()
        self.summary.setTextFormat(Q.PlainText)
        self.summary.setWordWrap(True)
        layout.addWidget(self.summary)
        self.listing = W.QPlainTextEdit()
        self.listing.setReadOnly(True)
        layout.addWidget(self.listing, 1)
        self.note = W.QLabel()
        self.note.setTextFormat(Q.PlainText)
        self.note.setWordWrap(True)
        self.note.setObjectName('brushHint')
        layout.addWidget(self.note)
        buttons = W.QHBoxLayout()
        layout.addLayout(buttons)
        self.confirm_btn = W.QPushButton()
        self.confirm_btn.setObjectName('primary')
        self.confirm_btn.clicked.connect(lambda: self.ui.close_group_dialog(True))
        self.clear_btn = W.QPushButton()
        self.clear_btn.clicked.connect(self.clear_current)
        self.cancel_btn = W.QPushButton()
        self.cancel_btn.clicked.connect(lambda: self.ui.close_group_dialog(False))
        buttons.addWidget(self.confirm_btn)
        buttons.addWidget(self.clear_btn)
        buttons.addWidget(self.cancel_btn)
        self.refresh()

    def clear_current(self):
        self.ui.clear_group_side(self.side)

    def group_items(self):
        op = self.ui.stage
        if not op:
            return set(), set()
        if self.ui.advanced_tool == 'join_weld':
            edges = set(op.left if self.side == 'a' else op.right)
            pts = set(op.first if self.side == 'a' else op.second)
            return edges, pts
        pts = set(op.first if self.side == 'a' else op.second)
        visible_edges = op.source.visible()[1]
        edges = {e for e in visible_edges if set(e) <= pts}
        return edges, pts

    def refresh(self):
        ui = self.ui
        self.setWindowTitle(ui.t('group_title_'+self.side))
        self.confirm_btn.setText(ui.t('group_confirm'))
        self.clear_btn.setText(ui.t('group_clear'))
        self.cancel_btn.setText(ui.t('cancel'))
        edges, pts = self.group_items()
        self.summary.setText(ui.t('group_summary').format(len(edges), len(pts)))
        lines = [ui.t('group_edge_item').format(a, b) for a, b in sorted(edges)]
        lines += [ui.t('group_point_item').format(i) for i in sorted(pts)]
        self.listing.setPlainText('\n'.join(lines) if lines else ui.t('group_empty'))
        error = None
        if not edges and not pts:
            error = 'group_need_selection'
        elif ui.advanced_tool == 'bridge' and not edges:
            error = 'group_need_edge'
        self.note.setText(ui.t(error) if error else ui.t('group_hint'))
        self.confirm_btn.setEnabled(error is None)

    def closeEvent(self, event):
        if not self._closing:
            self._closing = True
            self.ui.close_group_dialog(False, closing=True)
        event.accept()


class Stage(object):
    def __init__(self,s,tool):
        self.source = s
        self.first = set()
        self.second = advanced.selected(s) if tool!='auto_relax' else set(s.selected)
        self.trail = None
        self.relax = self.config = self.result = None
        self.error = None
        self.left,self.right = set(),set()
        self.fixed = False
        if tool=='join_weld' and s.lines:
            self.second = set()
            self.left,self.right = _split_edge_groups(s.lines)
            self.sync_edges()
        elif tool=='join_weld' and len(self.second)==1:
            self.first,self.second = self.second,set()
        elif tool=='join_weld' and len(self.second)==2:
            a,b = sorted(self.second)
            self.first,self.second = {a},{b}
        elif tool=='bridge' and s.lines:
            left,right = _split_edge_groups(s.lines)
            if right:
                self.first = {i for e in left for i in e}
                self.second = {i for e in right for i in e}

    def sync_edges(self):
        self.first,self.second = ({i for e in group for i in e} for group in (self.left,self.right))

    def target_pick(self,target,chosen,line,ctrl,box,tool,remove=False):
        self.error = None
        if tool=='join_weld':
            edges_me,pts_me = (self.left,self.first) if target=='a' else (self.right,self.second)
            edges_other,pts_other = (self.right,self.second) if target=='a' else (self.left,self.first)
            if not chosen:
                if not ctrl:
                    edges_me.clear()
                    pts_me.clear()
                return
            if pts_other and bool(edges_other)!=bool(line):
                raise Problem('weld_type')
            if line:
                if remove:
                    edges_me.discard(line)
                elif line in edges_other:
                    raise Problem('group_overlap')
                elif ctrl:
                    edges_me.add(line)
                else:
                    edges_me.clear()
                    edges_me.add(line)
                self.sync_edges()
            else:
                if edges_other:
                    raise Problem('weld_type')
                if edges_me and not ctrl:
                    edges_me.clear()
                    pts_me.clear()
                elif edges_me:
                    raise Problem('weld_type')
                if remove:
                    pts_me.difference_update(chosen)
                elif ctrl:
                    pts_me.update(chosen-pts_other)
                else:
                    pts_me.clear()
                    pts_me.update(chosen-pts_other)
            return
        pts_me = self.first if target=='a' else self.second
        pts_other = self.second if target=='a' else self.first
        if not chosen:
            if not ctrl:
                pts_me.clear()
            return
        if remove:
            pts_me.difference_update(chosen)
        elif ctrl:
            pts_me.update(chosen-pts_other)
        else:
            pts_me.clear()
            pts_me.update(chosen-pts_other)

    def weld_pick(self,chosen,line,ctrl,box,remove=False):
        self.error = None
        if not chosen:
            if not ctrl:
                self.right.clear()
                self.second.clear()
                if not self.fixed:
                    self.left.clear()
                    self.first.clear()
            return
        if self.first and bool(self.left)!=bool(line):
            raise Problem('weld_type')
        if line:
            if remove:
                if not self.fixed and line in self.left:
                    self.left.discard(line)
                else:
                    self.right.discard(line)
            elif not self.left:
                self.left = {line}
            elif ctrl and not self.fixed and not self.right and any(set(line)&set(e) for e in self.left):
                self.left.add(line)
            elif line in self.left:
                pass
            elif ctrl:
                self.right.add(line)
            else:
                self.right = {line}
            self.sync_edges()
        elif remove:
            if not self.fixed and not self.second:
                self.first.difference_update(chosen)
            else:
                self.second.difference_update(chosen)
                if not self.fixed and not self.second:
                    self.first.difference_update(chosen)
        elif not self.first:
            self.first,self.second = chosen,set()
        elif ctrl and not self.fixed and not self.second and (box or len(self.first)>1 or chosen<=self.first):
            self.first.update(chosen)
        elif ctrl:
            self.second.update(chosen-self.first)
        else:
            self.second = chosen-self.first

    def point(self,ref):
        return self.source.points[ref]

    def calculate(self,ui):
        s = self.source
        self.result = None
        self.error = None
        mode,limit,rule,spacing,rows,merge,amount,border,crease,seam = ui.values[EDIT_PARAMS]
        scale = getattr(s.surface,'unit_scale',1.)
        if ui.advanced_tool=='auto_relax':
            config = frozenset(self.second),border,crease,seam
            if self.config!=config:
                self.relax = Relaxation(s,*config)
                self.config = config
            result = joins.Result(self.relax.preview(amount))
        else:
            reverse,shift = ui.reverse.isChecked(),ui.shift_pair.value()
            if ui.advanced_tool=='join_weld':
                weld_merge = ui.weld_merge.isChecked()
                if self.left:
                    result = joins.weld_edges(s,self.left,self.right,mode,limit*scale,reverse,shift,merge=weld_merge)
                else:
                    result = joins.weld(s,self.first,self.second,mode,limit*scale,reverse,shift,merge=weld_merge)
            else:
                result = joins.bridge(s,self.first,self.second,rule,spacing*scale,rows,
                                      reverse,shift,merge,self.trail,ui.bridge_mode.currentIndex()==0)
        self.result = result

    def draw(self,ui,base):
        tool = ui.advanced_tool
        if self.result:
            draft = self.result.draft
            preview = Preview(draft)
            preview.wires = ui.preview.wires
            preview.tiles = ui.preview.tiles
            areas = tool=='auto_relax'
            base = ui.preview_groups(preview,areas,show_selection=areas)
            if tool=='join_weld' and self.result.pairs:
                dashes = [[mix(a,b,j/8),mix(a,b,(j+1)/8)] for a,b in self.result.pairs
                          for j in range(0,8,2) if a!=b]
                if dashes:
                    base.append((YELLOW,dashes,[]))
                # Highlight pair #0 so Reverse / Offset direction changes are obvious.
                if len(self.result.pairs) >= 2:
                    a0, b0 = self.result.pairs[0]
                    if a0 != b0:
                        first_dash = [[mix(a0,b0,j/8),mix(a0,b0,(j+1)/8)] for j in range(0,8,2)]
                        base.append((RING_ANCHOR, first_dash, [a0, b0]))
                targets = list(self.result.destinations) or [draft.points[i] for i in draft.nodes]
                if targets:
                    base.append((CLOSE, [], targets))
            elif tool=='bridge':
                grid = self.result.bridge_grid
                if grid is None and self.result.region_key:
                    region = draft.regions.get(self.result.region_key)
                    grid = region.grid if region else None
                if grid:
                    if ui.render_faces.isChecked():
                        base.append((BRIDGE_FILL, Tiles(draft.surface, grid), []))
                    wires = [drape(draft.surface, path) for path in trace(grid)]
                    base.append((YELLOW, wires, []))
                    if self.result.transitions:
                        poles = _irregular_vertices(grid)
                        if poles:
                            base.append((RING_ANCHOR, [], poles))
                if self.result.target and (self.trail or self.result.unused):
                    tpts = list(self.result.target)
                    if self.result.bridge_loop and len(tpts) >= 3 and tpts[0] != tpts[-1]:
                        tpts.append(tpts[0])
                    base.append((CLOSE, [tpts], tpts))
                if self.result.first_pair and not self.trail:
                    base.append((RING_ANCHOR, [self.result.first_pair], self.result.first_pair))
            elif self.result.pairs:
                dashes = [[mix(a,b,j/8),mix(a,b,(j+1)/8)] for a,b in self.result.pairs
                          for j in range(0,8,2) if a!=b]
                base.append((YELLOW,dashes,[draft.points[i] for i in draft.nodes]))
        if tool!='auto_relax':
            for group,color,explicit in ((self.first,BLUE,self.left),(self.second,WHITE,self.right)):
                if group:
                    lines = [path for e,path in ui.preview.guides.items()
                             if (e in explicit if explicit else set(e)<=group)]
                    base.append((color,lines,[self.point(i) for i in group]))
            if self.error and self.first and self.second:
                ca = mean([self.point(i) for i in self.first])
                cb = mean([self.point(i) for i in self.second])
                if ca != cb:
                    dashes = [[mix(ca,cb,j/8),mix(ca,cb,(j+1)/8)] for j in range(0,8,2)]
                    base.append((PINK, dashes, [ca, cb]))
                else:
                    base.append((PINK, [], [ca]))
        return base


class Editing(object):
    def make_edit_controls(self,page,forms):
        self.stage = None
        self.group_dialog = None
        self.group_snapshot = None
        def check(form,row,key):
            box = W.QCheckBox()
            box.setChecked(True)
            self.labels.append((box,key))
            form.addWidget(box,row,0,1,3)
            return box
        def combo(keys):
            box = W.QComboBox()
            box.addItems(['']*len(keys))
            self.edit_choices.append((box,keys))
            return box
        def distance(value):
            n = W.QDoubleSpinBox()
            n.setDecimals(4)
            n.setRange(.0001 if value else 0.,1.e8)
            n.setSingleStep(.1)
            n.setValue(value)
            return n
        self.edit_choices = []
        weld,bridge,relax = [forms[k] for k in advanced.EDIT_TOOLS]
        self.weld_where = combo(('weld_mid','weld_a','weld_b'))
        self.weld_limit = distance(0.)
        for j,(key,field) in enumerate((('weld_where',self.weld_where),('weld_limit',self.weld_limit)),1):
            weld.addWidget(self.label(key),j,0)
            weld.addWidget(field,j,1,1,2)
        self.weld_merge = check(weld,3,'weld_merge')
        self.bridge_rule = combo(('density_auto','bridge_step','bridge_rows'))
        self.bridge_size = distance(1.)
        self.bridge_rows = W.QSpinBox()
        self.bridge_rows.setRange(1,128)
        self.bridge_rows.setValue(8)
        bridge.addWidget(self.bridge_rule,1,0,1,2)
        bridge.addWidget(self.bridge_size,1,2)
        bridge.addWidget(self.bridge_rows,1,2)
        self.bridge_mode = combo(('adaptive','partial_bridge'))
        bridge.addWidget(self.label('unequal'),2,0)
        bridge.addWidget(self.bridge_mode,2,1,1,2)
        self.bridge_merge = check(bridge,3,'bridge_merge')
        self.degree = W.QSpinBox()
        self.degree.setRange(0,100)
        self.degree.setValue(50)
        self.slider_row(relax,1,'degree',self.degree,1)
        self.hold_border = check(relax,2,'hold_border')
        self.hold_crease = check(relax,3,'hold_crease')
        self.hold_seam = check(relax,4,'hold_seam')
        relax.setRowStretch(4,0)
        relax.setRowStretch(5,1)
        self.params.extend([self.weld_where,self.weld_limit,self.bridge_rule,self.bridge_size,
                            self.bridge_rows,self.bridge_merge,self.degree,self.hold_border,
                            self.hold_crease,self.hold_seam])
        self.controls_edit = W.QWidget()
        page.addWidget(self.controls_edit)
        layout = W.QVBoxLayout(self.controls_edit)
        layout.setContentsMargins(0,0,0,0)
        layout.setSpacing(4)
        self.pairing = W.QWidget()
        layout.addWidget(self.pairing)
        pair_layout = W.QVBoxLayout(self.pairing)
        pair_layout.setContentsMargins(0,0,0,0)
        pair_layout.setSpacing(4)
        group_row = W.QHBoxLayout()
        group_row.setContentsMargins(0,0,0,0)
        self.set_first = self.button(group_row,'set_a',lambda: self.safe(self.open_group_dialog,'a'))
        self.set_second = self.button(group_row,'set_b',lambda: self.safe(self.open_group_dialog,'b'))
        self.clear_groups = self.button(group_row,'clear_groups',lambda: self.safe(self.clear_edit_groups))
        pair_layout.addLayout(group_row)
        row = W.QHBoxLayout()
        row.setContentsMargins(0,0,0,0)
        self.reverse = W.QCheckBox()
        self.labels.append((self.reverse,'flip_pair'))
        row.addWidget(self.reverse)
        row.addWidget(self.label('pair_shift'))
        self.shift_pair = W.QSpinBox()
        self.shift_pair.setRange(-32768,32768)
        self.shift_pair.setKeyboardTracking(False)
        row.addWidget(self.shift_pair)
        pair_layout.addLayout(row)
        self.edit_status = W.QLabel()
        self.edit_status.setWordWrap(True)
        self.edit_status.setObjectName('brushHint')
        layout.addWidget(self.edit_status)
        actions = W.QHBoxLayout()
        layout.addLayout(actions)
        self.apply_edit = self.button(actions,None,self.commit_edit)
        self.apply_edit.setObjectName('primary')
        self.button(actions,'cancel',self.cancel_edit)
        self.reverse.toggled.connect(self.edit_options)
        self.shift_pair.valueChanged.connect(self.edit_options)
        self.bridge_mode.currentIndexChanged.connect(self.edit_options)

    def edit_layout(self):
        tool = self.advanced_tool
        active = tool in advanced.EDIT_TOOLS
        self.controls_edit.setVisible(active)
        self.pairing.setVisible(tool!='auto_relax')
        self.weld_limit.setSpecialValueText(self.t('unlimited'))
        fixed = self.bridge_rule.currentIndex()==2
        self.bridge_size.setVisible(not fixed)
        self.bridge_rows.setVisible(fixed)
        self.bridge_size.setToolTip(self.t('fallback' if not self.bridge_rule.currentIndex() else 'units'))
        self.bridge_mode.setToolTip(self.t('adaptive_hint'))
        if active:
            self.apply_edit.setText(self.t('apply_'+tool))
        if self.stage is None:
            self.apply_edit.setEnabled(False)
            self.edit_status.clear()
            if self.active_tool=='join_weld':
                self.edit_status.setText(self.t('weld_start'))

    def begin_edit(self):
        if not self.editing or not self.sketch:
            raise Problem('need_edit')
        if self.stage is None or self.stage.source is not self.sketch:
            self.stage = Stage(self.sketch,self.advanced_tool)
        return self.stage

    def reset_edit(self,keep=False):
        self.close_group_dialog(False,update=False)
        self.active_tool = None
        self.stage = None
        if not keep and self.advanced_tool in advanced.EDIT_TOOLS+('section',):
            self.advanced_group.setExclusive(False)
            self.advanced_buttons[self.advanced_tool].setChecked(False)
            self.advanced_group.setExclusive(True)
        for field,value in ((self.shift_pair,0),(self.reverse,False)):
            field.blockSignals(True)
            if field is self.reverse:
                field.setChecked(value)
            else:
                field.setValue(value)
            field.blockSignals(False)
        self.edit_layout()

    def cancel_edit(self):
        self.reset_edit()
        self.restore_return_tab()
        self.update_status()
        self.paint()

    def alert(self, title_key, text):
        dialog = W.QMessageBox(self)
        dialog.setWindowTitle(self.t(title_key))
        dialog.setIcon(W.QMessageBox.Warning)
        dialog.setTextFormat(Q.PlainText)
        dialog.setText(text)
        ok = dialog.addButton(self.t('ok'), W.QMessageBox.AcceptRole)
        dialog.setDefaultButton(ok)
        dialog.setEscapeButton(ok)
        try:
            dialog.exec_()
        finally:
            dialog.deleteLater()

    def open_group_dialog(self, side):
        op = self.begin_edit()
        if self.group_dialog is not None:
            if self.group_dialog.side == side:
                self.group_dialog.refresh()
                self.group_dialog.show()
                self.group_dialog.raise_()
                self.group_dialog.activateWindow()
                return self.group_dialog
            self.close_group_dialog(False)
        self.group_snapshot = (set(op.first), set(op.second), set(op.left), set(op.right), op.fixed, op.trail)
        if self.advanced_tool == 'bridge' and side == 'a' and not op.first and op.second:
            op.first, op.second, op.trail = op.second, set(), None
        dlg = GroupDialog(self, side)
        self.group_dialog = dlg
        self.update_edit()
        dlg.show()
        dlg.raise_()
        return dlg

    def refresh_group_dialog(self):
        if self.group_dialog is not None:
            self.group_dialog.refresh()

    def close_group_dialog(self, commit=False, closing=False, update=True):
        dlg, self.group_dialog = self.group_dialog, None
        snap, self.group_snapshot = self.group_snapshot, None
        if dlg is not None:
            side = dlg.side
            if not closing:
                dlg._closing = True
                dlg.close()
        else:
            side = None
        op = self.stage
        if op is not None and op.source is self.sketch:
            if commit:
                if self.advanced_tool == 'join_weld' and side == 'a' and op.first:
                    op.fixed = True
                elif self.advanced_tool == 'bridge':
                    op.trail = None
            elif snap is not None:
                op.first, op.second, op.left, op.right, op.fixed, op.trail = snap
            if update:
                self.update_edit()

    def clear_group_side(self, side):
        op = self.stage
        if not op:
            return
        if side == 'a':
            op.first.clear()
            op.left.clear()
            if self.advanced_tool == 'join_weld':
                op.fixed = False
        else:
            op.second.clear()
            op.right.clear()
        op.trail = None
        op.result = None
        op.error = None
        self.update_edit()

    def clear_edit_groups(self):
        if self.group_dialog is not None:
            self.close_group_dialog(False, update=False)
        op = self.stage
        if not op:
            return
        op.first.clear()
        op.second.clear()
        op.left.clear()
        op.right.clear()
        op.fixed = False
        op.trail = None
        op.result = None
        op.error = None
        self.update_edit()

    def store_group(self):
        return self.open_group_dialog('a')

    def edit_options(self,*args):
        if not self.sync:
            self.edit_layout()
            if self.stage:
                self.safe(self.update_edit)
            elif self.editing and self.tabs.currentIndex()==ADVANCED:
                self.safe(self.preview_existing)

    def preview_existing(self):
        if (self.editing and self.active_tool in advanced.EDIT_TOOLS and
                self.tabs.currentIndex()==ADVANCED):
            self.begin_edit()
            self.update_edit()

    def update_edit(self,popup_error=False):
        op = self.stage
        self.apply_edit.setEnabled(False)
        op.result = None
        op.error = None
        self.edit_status.clear()
        try:
            if not op.second and not op.trail:
                if self.advanced_tool=='join_weld':
                    self.edit_status.setText(self.t('weld_next' if op.first else 'weld_start'))
                elif op.first:
                    self.edit_status.setText(self.t('pick_b').format(len(op.first)))
                if popup_error:
                    self.alert(self.advanced_tool, self.t('groups_needed'))
                return
            op.calculate(self)
            res = op.result
            if self.advanced_tool=='auto_relax':
                changed = any(self.sketch.regions[k].grid is not res.draft.regions[k].grid
                              for k in op.second)
                if not changed:
                    self.edit_status.setText(self.t('unchanged'))
                    return
                message = self.t('relax_preview').format(len(op.second))
            elif res.transitions:
                _,m,n = res.transitions[0]
                message = self.t('transition_preview').format(m,n,res.rows)
                if (m+n)%2:
                    message += self.t('transition_extra')
            elif res.rows:
                message = self.t('strip_preview').format(res.columns,res.rows,res.unused)
            else:
                message = self.t('weld_preview').format(len(res.pairs))
            self.edit_status.setText(message)
            self.apply_edit.setEnabled(True)
        except Problem as exc:
            op.error = exc.args[0]
            text = self.message(exc.args[0],exc.args[1:])
            self.edit_status.setText(text)
            if popup_error:
                self.alert(self.advanced_tool, text)
        finally:
            self.refresh_group_dialog()
            self.paint()

    def confirm_transition(self,transitions,manual=False):
        if not self.confirm_adaptive.isChecked():
            return True
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('adaptive'))
        dialog.setIcon(W.QMessageBox.Question)
        dialog.setTextFormat(Q.PlainText)
        lines = [self.t('transition_counts').format(key,m,n) for key,m,n in transitions]
        dialog.setText(self.t('transition_question').format(' / '.join(lines)))
        detail = self.t('transition_guides' if manual else 'transition_bridge')
        if any((m+n)%2 for _,m,n in transitions):
            detail += self.t('transition_extra')
        dialog.setInformativeText(detail)
        accept = dialog.addButton(self.t('apply_transition'),W.QMessageBox.AcceptRole)
        cancel = dialog.addButton(self.t('cancel'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        try:
            dialog.exec_()
            return dialog.clickedButton()==accept
        finally:
            dialog.deleteLater()

    def confirm_merges(self,merges):
        dialog = Confirmation(self)
        dialog.setWindowTitle(self.t('merge_title'))
        dialog.setIcon(W.QMessageBox.Question)
        dialog.setTextFormat(Q.PlainText)
        dialog.setText(self.t('merge_question').format(self.t(self.advanced_tool)))
        def name(key):
            r = self.sketch.regions.get(key)
            if not r:
                return self.t('merge_new')+' '+key
            return key if r.name==key else key+' ('+r.name+')'
        sets = [' + '.join(name(k) for k in group) for group in merges]
        dialog.setInformativeText(self.t('merge_detail').format(' / '.join(sets)))
        join = dialog.addButton(self.t('merge'),W.QMessageBox.AcceptRole)
        cancel = dialog.addButton(self.t('cancel'),W.QMessageBox.RejectRole)
        dialog.setDefaultButton(cancel)
        dialog.setEscapeButton(cancel)
        try:
            dialog.exec_()
            return dialog.clickedButton()==join
        finally:
            dialog.deleteLater()

    def commit_edit(self):
        op = self.stage
        if not op or not op.result or op.source is not self.sketch or not self.apply_edit.isEnabled():
            return
        result = op.result
        if result.transitions and not self.confirm_transition(result.transitions):
            return
        if result.merges and not self.confirm_merges(result.merges):
            return
        if not self.sketch.surface.valid():
            raise Problem('lost')
        if self.stage is not op or result is not op.result or self.sketch is not op.source:
            raise Problem('conflict')
        before = self.frame()
        self.sketch = result.draft
        # Weld/bridge result handles belong to the preview. Never feed them
        # back into the next selection or a subsequent guide drag.
        self.sketch.faces.clear()
        self.sketch.selection_kind = 'guide'
        self.sketch.nodes.clear()
        self.sketch.lines.clear()
        self.sketch.continuation = None
        self.preview = Preview(self.sketch)
        self.reset_edit(keep=False)
        if not self.remember(before):
            return
        self.restore_return_tab()
        self.refresh()
        self.log('edit_done',self.advanced_tool)
