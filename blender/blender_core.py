# -*- coding: utf-8 -*-
"""Headless TopoLine session controller for Blender. Reuses 100% of core modules."""
from collections import Counter, deque
import json
import math
import os
import time
import traceback

import bpy

from . import __version__, advanced, joins, paving, project
from .brushes import TOOLS as BRUSH_TOOLS
from .geometry import Problem, mean, mix
from .history import Frame, History, clone, same
from .interaction import (
    ADVANCED, AREAS, BLUE, BRUSHES, CLOSE, FILES, GUIDES,
    PINK, RING_ANCHOR, SETTINGS, WHITE, YELLOW,
    Gesture, Preview, Tiles, brush_hint, distance2, guide_edit, style, trace,
)
from .network import drape
from .labels import KEYS, TEXT
from .model import Sketch
from .refine import Relaxation
from .blender_host import Host, alert_dialog, confirm_dialog

BRIDGE_FILL = (64, 152, 168)
WHEEL_INNER = 45.0
SETTINGS_PATH = None


def _prefs_file():
    global SETTINGS_PATH
    if SETTINGS_PATH is not None:
        return SETTINGS_PATH
    try:
        cfg = bpy.utils.user_resource('CONFIG', create=True)
        SETTINGS_PATH = os.path.join(cfg, 'topoline_blender_prefs.json')
    except Exception:
        SETTINGS_PATH = ''
    return SETTINGS_PATH


def _load_prefs():
    path = _prefs_file()
    if path and os.path.exists(path):
        try:
            with open(path, 'r', encoding='utf-8') as f:
                data = json.load(f)
            if isinstance(data, dict):
                return data
        except Exception:
            pass
    return {}


def _save_prefs(data):
    path = _prefs_file()
    if not path:
        return
    try:
        with open(path, 'w', encoding='utf-8') as f:
            json.dump(data, f, ensure_ascii=False, indent=2)
    except Exception:
        pass


def _irregular_vertices(grid):
    edge_faces = Counter()
    valence = Counter()
    for f in grid.faces:
        for i in range(4):
            u, v = f[i], f[(i + 1) % 4]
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


def rule_index(rule):
    if not rule.fixed:
        return 2
    return 0 if rule.mode == paving.FIXED_RIM else 1


def rule_caption(ui, r):
    items = set(r.rules)
    if len(items) > 1:
        return ui.t('mixed_rules')
    rule = r.rules[0]
    if rule is None:
        rule = paving.default(ui.sketch.settings)
    if not rule.fixed:
        return ui.t('size_short').format(rule.amount / getattr(ui.sketch.surface, 'unit_scale', 1.))
    if rule.mode == paving.FIXED_RIM:
        return ui.t('auto_short').format(int(rule.amount))
    return ui.t('fixed_short').format(int(rule.amount))


# Tiny adapter shims matching the tiny attribute surface read by interaction.py / editing.py.
class _ValueShim(object):
    def __init__(self, getter, setter=None):
        self._getter = getter
        self._setter = setter

    def value(self):
        return self._getter()

    def setValue(self, v):
        if self._setter is not None:
            self._setter(v)


class _CheckShim(object):
    def __init__(self, getter, setter=None):
        self._getter = getter
        self._setter = setter

    def isChecked(self):
        return bool(self._getter())

    def setChecked(self, v):
        if self._setter is not None:
            self._setter(bool(v))


class _ComboShim(object):
    def __init__(self, getter, setter=None):
        self._getter = getter
        self._setter = setter

    def currentIndex(self):
        return int(self._getter())

    def setCurrentIndex(self, v):
        if self._setter is not None:
            self._setter(int(v))


class _AxisShim(object):
    def __init__(self, getter, setter=None):
        self._getter = getter
        self._setter = setter

    def checkedId(self):
        return int(self._getter())

    def button(self, idx):
        outer = self

        class _Btn(object):
            def setChecked(self, flag):
                if flag and outer._setter is not None:
                    outer._setter(int(idx))

        return _Btn()


class _LabelShim(object):
    def __init__(self):
        self._text = ''
        self._enabled = False

    def setText(self, t):
        self._text = str(t)

    def text(self):
        return self._text

    def clear(self):
        self._text = ''

    def setEnabled(self, flag):
        self._enabled = bool(flag)

    def isEnabled(self):
        return self._enabled


class Stage(object):
    def __init__(self, s, tool):
        self.source = s
        self.first = set()
        self.second = advanced.selected(s) if tool != 'auto_relax' else set(s.selected)
        self.trail = None
        self.relax = self.config = self.result = None
        self.error = None
        self.left, self.right = set(), set()
        self.fixed = False
        if tool == 'join_weld' and s.lines:
            self.second = set()
            self.left, self.right = _split_edge_groups(s.lines)
            self.sync_edges()
        elif tool == 'join_weld' and len(self.second) == 1:
            self.first, self.second = self.second, set()
        elif tool == 'join_weld' and len(self.second) == 2:
            a, b = sorted(self.second)
            self.first, self.second = {a}, {b}
        elif tool == 'bridge' and s.lines:
            left, right = _split_edge_groups(s.lines)
            if right:
                self.first = {i for e in left for i in e}
                self.second = {i for e in right for i in e}

    def sync_edges(self):
        self.first, self.second = ({i for e in group for i in e} for group in (self.left, self.right))

    def target_pick(self, target, chosen, line, ctrl, box, tool, remove=False):
        self.error = None
        if tool == 'join_weld':
            edges_me, pts_me = (self.left, self.first) if target == 'a' else (self.right, self.second)
            edges_other, pts_other = (self.right, self.second) if target == 'a' else (self.left, self.first)
            if not chosen:
                if not ctrl:
                    edges_me.clear()
                    pts_me.clear()
                return
            if pts_other and bool(edges_other) != bool(line):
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
                    pts_me.update(chosen - pts_other)
                else:
                    pts_me.clear()
                    pts_me.update(chosen - pts_other)
            return
        pts_me = self.first if target == 'a' else self.second
        pts_other = self.second if target == 'a' else self.first
        if not chosen:
            if not ctrl:
                pts_me.clear()
            return
        if remove:
            pts_me.difference_update(chosen)
        elif ctrl:
            pts_me.update(chosen - pts_other)
        else:
            pts_me.clear()
            pts_me.update(chosen - pts_other)

    def weld_pick(self, chosen, line, ctrl, box, remove=False):
        self.error = None
        if not chosen:
            if not ctrl:
                self.right.clear()
                self.second.clear()
                if not self.fixed:
                    self.left.clear()
                    self.first.clear()
            return
        if self.first and bool(self.left) != bool(line):
            raise Problem('weld_type')
        if line:
            if remove:
                if not self.fixed and line in self.left:
                    self.left.discard(line)
                else:
                    self.right.discard(line)
            elif not self.left:
                self.left = {line}
            elif ctrl and not self.fixed and not self.right and any(set(line) & set(e) for e in self.left):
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
            self.first, self.second = chosen, set()
        elif ctrl and not self.fixed and not self.second and (box or len(self.first) > 1 or chosen <= self.first):
            self.first.update(chosen)
        elif ctrl:
            self.second.update(chosen - self.first)
        else:
            self.second = chosen - self.first

    def point(self, ref):
        return self.source.points[ref]

    def calculate(self, ui):
        s = self.source
        self.result = None
        self.error = None
        mode, limit, rule, spacing, rows, merge, amount, border, crease, seam = ui.values[project.EDIT_PARAMS]
        scale = getattr(s.surface, 'unit_scale', 1.)
        if ui.advanced_tool == 'auto_relax':
            config = frozenset(self.second), border, crease, seam
            if self.config != config:
                self.relax = Relaxation(s, *config)
                self.config = config
            result = joins.Result(self.relax.preview(amount))
        else:
            reverse, shift = ui.reverse.isChecked(), ui.shift_pair.value()
            if ui.advanced_tool == 'join_weld':
                weld_merge = ui.weld_merge.isChecked()
                if self.left:
                    result = joins.weld_edges(s, self.left, self.right, mode, limit * scale, reverse, shift, merge=weld_merge)
                else:
                    result = joins.weld(s, self.first, self.second, mode, limit * scale, reverse, shift, merge=weld_merge)
            else:
                result = joins.bridge(
                    s, self.first, self.second, rule, spacing * scale, rows,
                    reverse, shift, merge, self.trail, ui.bridge_mode.currentIndex() == 0
                )
        self.result = result

    def draw(self, ui, base):
        tool = ui.advanced_tool
        if self.result:
            draft = self.result.draft
            preview = Preview(draft)
            preview.wires = ui.preview.wires
            preview.tiles = ui.preview.tiles
            areas = (tool == 'auto_relax')
            base = ui.preview_groups(preview, areas, show_selection=areas)
            if tool == 'join_weld' and self.result.pairs:
                dashes = [[mix(a, b, j / 8), mix(a, b, (j + 1) / 8)]
                          for a, b in self.result.pairs for j in range(0, 8, 2) if a != b]
                if dashes:
                    base.append((YELLOW, dashes, []))
                if len(self.result.pairs) >= 2:
                    a0, b0 = self.result.pairs[0]
                    if a0 != b0:
                        first_dash = [[mix(a0, b0, j / 8), mix(a0, b0, (j + 1) / 8)] for j in range(0, 8, 2)]
                        base.append((RING_ANCHOR, first_dash, [a0, b0]))
                targets = list(self.result.destinations) or [draft.points[i] for i in draft.nodes]
                if targets:
                    base.append((CLOSE, [], targets))
            elif tool == 'bridge':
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
                dashes = [[mix(a, b, j / 8), mix(a, b, (j + 1) / 8)]
                          for a, b in self.result.pairs for j in range(0, 8, 2) if a != b]
                base.append((YELLOW, dashes, [draft.points[i] for i in draft.nodes]))
        if tool != 'auto_relax':
            for group, color, explicit in ((self.first, BLUE, self.left), (self.second, WHITE, self.right)):
                if group:
                    lines = [path for e, path in ui.preview.guides.items()
                             if (e in explicit if explicit else set(e) <= group)]
                    base.append((color, lines, [self.point(i) for i in group]))
            if self.error and self.first and self.second:
                ca = mean([self.point(i) for i in self.first])
                cb = mean([self.point(i) for i in self.second])
                if ca != cb:
                    dashes = [[mix(ca, cb, j / 8), mix(ca, cb, (j + 1) / 8)] for j in range(0, 8, 2)]
                    base.append((PINK, dashes, [ca, cb]))
                else:
                    base.append((PINK, [], [ca]))
        return base


class _GroupDialogState(object):
    """Non-modal A/B group picker state embedded in the Blender N-Panel."""
    def __init__(self, ui, side):
        self.ui = ui
        self.side = side
        self.summary = ''
        self.lines = []
        self.note = ''
        self.can_confirm = False
        self.refresh()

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
        edges, pts = self.group_items()
        self.summary = ui.t('group_summary').format(len(edges), len(pts))
        lines = [ui.t('group_edge_item').format(a, b) for a, b in sorted(edges)]
        lines += [ui.t('group_point_item').format(i) for i in sorted(pts)]
        self.lines = lines
        error = None
        if not edges and not pts:
            error = 'group_need_selection'
        elif ui.advanced_tool == 'bridge' and not edges:
            error = 'group_need_edge'
        self.note = ui.t(error) if error else ui.t('group_hint')
        self.can_confirm = (error is None)


DEFAULT_VALUES = (
    0,      # 0 rule: AUTO
    8,      # 1 count
    1.0,    # 2 spacing
    35.0,   # 3 angle
    5.0,    # 4 relax radius
    0.3,    # 5 relax power
    5.0,    # 6 density radius
    0.3,    # 7 density power
    5.0,    # 8 grab radius
    0.3,    # 9 grab power
    5.0,    # 10 push radius
    0.3,    # 11 push power
    0,      # 12 density dir
    0,      # 13 push dir
    1.0,    # 14 vertex_step
    True,   # 15 snap_nodes
    True,   # 16 snap_edges
    True,   # 17 fill
    0.0,    # 18 turn_limit
    30.0,   # 19 join_radius
    True,   # 20 extend_fill
    1,      # 21 copy_rows
    0,      # 22 method
    12,     # 23 loop_count
    False,  # 24 auto_copy
    0,      # 25 weld_where
    0.0,    # 26 weld_limit
    0,      # 27 bridge_rule
    1.0,    # 28 bridge_size
    8,      # 29 bridge_rows
    True,   # 30 bridge_merge
    50,     # 31 degree
    True,   # 32 hold_border
    True,   # 33 hold_crease
    True,   # 34 hold_seam
    True,   # 35 ring_mirror
    4,      # 36 axis_snap (smart)
    True,   # 37 weld_merge
)


class Session(object):
    """Blender-native equivalent of Panel + Editing + Controls without Qt."""
    def __init__(self):
        self.host = Host()
        self.prefs = _load_prefs()
        self.values = DEFAULT_VALUES
        self.defaults = DEFAULT_VALUES
        self.sync = False
        self.editing = False
        self.sketch = None
        self.preview = None
        self.pending = None
        self.stage = None
        self.group_dialog = None
        self.group_snapshot = None
        self.active_tool = None
        self.advanced_tool = 'extend'
        self.tool = 'relax'
        self.held = None
        self.ring_session = None
        self.last_extrude = None
        self.active_region = None
        self.region_order = []
        self.box_cache = None
        self.single_pick = None
        self.pick_xy = (0, 0)
        self.pick_time = 0.0
        self.last_hover = None
        self.hint_pos = None
        self.brush_view = None
        self.brush_next_time = 0.0
        self.hover_last_draw = 0.0
        self._keep_tip = False
        self._keep_extrude = False
        self._return_tab = None
        self.tab = GUIDES
        self.lang = int(self.prefs.get('lang', 0)) if self.prefs.get('lang', 0) in (0, 1) else 0
        self.logs = deque(maxlen=100)
        self.history = History()
        self.status_text = ''
        self.ring_status_text = ''
        self.edit_status = _LabelShim()
        self.apply_edit = _LabelShim()
        self.reverse_flag = False
        self.shift_pair_val = 0
        self.bridge_mode_val = 0
        self.modal_running = False
        self._wheel_active = False
        self._wheel_origin = (0, 0)
        self._wheel_index = None

        # Wire shims backed by self.values & self.prefs so Gesture/Stage work verbatim.
        self._wire_shims()
        self.gesture = Gesture(self)
        self.log('hint')
        self.update_status()

    def _get_val(self, idx):
        return self.values[idx]

    def _set_val(self, idx, v):
        vals = list(self.values)
        vals[idx] = v
        self.values = tuple(vals)

    def _wire_shims(self):
        self.vertex_step = _ValueShim(lambda: float(self._get_val(14)), lambda v: self._set_val(14, float(v)))
        self.snap_nodes = _CheckShim(lambda: self._get_val(15), lambda v: self._set_val(15, bool(v)))
        self.snap_edges = _CheckShim(lambda: self._get_val(16), lambda v: self._set_val(16, bool(v)))
        self.fill = _CheckShim(lambda: self._get_val(17), lambda v: self._set_val(17, bool(v)))
        self.turn_limit = _ValueShim(lambda: float(self._get_val(18)), lambda v: self._set_val(18, float(v)))
        self.join_radius = _ValueShim(lambda: float(self._get_val(19)), lambda v: self._set_val(19, float(v)))
        self.extend_fill = _CheckShim(lambda: self._get_val(20), lambda v: self._set_val(20, bool(v)))
        self.copy_rows = _ValueShim(lambda: int(self._get_val(21)), lambda v: self._set_val(21, int(v)))
        self.method = _ComboShim(lambda: int(self._get_val(22)), lambda v: self._set_val(22, int(v)))
        self.loop_count = _ValueShim(lambda: int(self._get_val(23)), lambda v: self._set_val(23, int(v)))
        self.auto_copy = _CheckShim(lambda: self._get_val(24), lambda v: self._set_val(24, bool(v)))
        self.ring_rows = _ValueShim(lambda: int(self._get_val(21)), lambda v: self._set_val(21, int(v)))
        self.ring_mirror = _CheckShim(lambda: self._get_val(35), lambda v: self._set_val(35, bool(v)))
        self.axis_snap = _AxisShim(lambda: int(self._get_val(36)), lambda v: self._set_val(36, int(v)))
        self.weld_merge = _CheckShim(lambda: self._get_val(37), lambda v: self._set_val(37, bool(v)))
        self.reverse = _CheckShim(lambda: self.reverse_flag, lambda v: setattr(self, 'reverse_flag', bool(v)))
        self.shift_pair = _ValueShim(lambda: self.shift_pair_val, lambda v: setattr(self, 'shift_pair_val', int(v)))
        self.bridge_mode = _ComboShim(lambda: self.bridge_mode_val, lambda v: setattr(self, 'bridge_mode_val', int(v)))

        self.through = _CheckShim(lambda: bool(self.prefs.get('through', False)),
                                  lambda v: self.set_pref('through', bool(v)))
        self.render_faces = _CheckShim(lambda: self.prefs.get('renderFaces', True) is not False,
                                       lambda v: self.set_pref('renderFaces', bool(v)))
        self.confirm_adaptive = _CheckShim(lambda: self.prefs.get('confirmAdaptive', True) is not False,
                                           lambda v: self.set_pref('confirmAdaptive', bool(v)))
        self.confirm_weld_snap = _CheckShim(lambda: self.prefs.get('confirmWeldSnap', True) is not False,
                                            lambda v: self.set_pref('confirmWeldSnap', bool(v)))

    def set_pref(self, key, value):
        self.prefs[key] = value
        _save_prefs(self.prefs)
        if key == 'renderFaces':
            self.safe(self.paint)

    def loop_angle_value(self):
        try:
            return float(max(1, min(180, int(round(float(self.prefs.get('loopAngle', 45)))))))
        except (TypeError, ValueError):
            return 45.0

    def t(self, key):
        return TEXT[key][self.lang]

    def message(self, key, args):
        if key in ('history', 'unavailable', 'done', 'unfilled', 'edit_done'):
            args = (self.t(args[0]),) + args[1:]
        return self.t(key).format(*args)

    def log(self, key, *args):
        self.logs.append((key, args))

    def last_logs(self, count=5):
        items = list(self.logs)[-count:]
        return [self.message(k, a) for k, a in items]

    def safe(self, fn, *args):
        try:
            return fn(*args)
        except Problem as exc:
            self.log(*exc.args)
        except Exception as exc:
            tb = traceback.extract_tb(__import__('sys').exc_info()[2])
            if tb:
                frame = tb[-1]
                self.log('failed', '%s · %s L%d' % (type(exc).__name__, frame[2], frame[1]))
            else:
                self.log('failed', type(exc).__name__)
        return None

    def sync_props(self, props=None):
        """Push self.values and region rows into Blender Scene PropertyGroup."""
        if props is None:
            scene = getattr(bpy.context, 'scene', None)
            props = getattr(scene, 'topoline_props', None) if scene else None
        if props is None:
            return
        self.sync = True
        try:
            v = self.values
            props.lang = str(self.lang)
            props.tab = str(self.tab)
            props.rule = str(v[0])
            props.count = int(v[1])
            props.spacing = float(v[2])
            props.angle = float(v[3])
            props.brush_tool = self.tool
            props.relax_radius = float(v[4])
            props.relax_strength = float(v[5])
            props.density_radius = float(v[6])
            props.density_strength = float(v[7])
            props.grab_radius = float(v[8])
            props.grab_strength = float(v[9])
            props.push_radius = float(v[10])
            props.push_strength = float(v[11])
            props.density_dir = str(v[12])
            props.push_dir = str(v[13])
            props.vertex_step = float(v[14])
            props.snap_nodes = bool(v[15])
            props.snap_edges = bool(v[16])
            props.fill = bool(v[17])
            props.advanced_tool = self.advanced_tool
            props.turn_limit = float(v[18])
            props.join_radius = float(v[19])
            props.extend_fill = bool(v[20])
            props.copy_rows = int(v[21])
            props.ring_method = str(v[22])
            props.loop_count = int(v[23])
            props.ring_rows = int(v[21])
            props.ring_mirror = bool(v[35])
            props.axis_snap = str(v[36])
            props.weld_where = str(v[25])
            props.weld_limit = float(v[26])
            props.weld_merge = bool(v[37])
            props.bridge_rule = str(v[27])
            props.bridge_size = float(v[28])
            props.bridge_rows = int(v[29])
            props.bridge_mode = str(self.bridge_mode_val)
            props.bridge_merge = bool(v[30])
            props.relax_degree = int(v[31])
            props.hold_border = bool(v[32])
            props.hold_crease = bool(v[33])
            props.hold_seam = bool(v[34])
            props.flip_pair = bool(self.reverse_flag)
            props.pair_shift = int(self.shift_pair_val)
            props.through = bool(self.prefs.get('through', False))
            props.render_faces = bool(self.prefs.get('renderFaces', True) is not False)
            props.confirm_adaptive = bool(self.prefs.get('confirmAdaptive', True) is not False)
            props.confirm_weld_snap = bool(self.prefs.get('confirmWeldSnap', True) is not False)
            props.loop_angle = int(round(self.loop_angle_value()))

            # Sync region list
            s = self.sketch
            props.regions.clear()
            if s:
                for r in s.regions.values():
                    item = props.regions.add()
                    item.key = r.key
                    item.name = r.name
                    item.status = self.t('count').format(len(r.grid.faces)) if r.grid else self.t('draft')
                    item.visible = bool(r.visible)
                    item.locked = bool(r.locked)
                    item.selected = (r.key in s.selected)
                    item.rule_text = rule_caption(self, r)
                    item.has_issue = bool(r.issue)
                if props.active_region_index >= len(props.regions):
                    props.active_region_index = max(0, len(props.regions) - 1)
            else:
                props.active_region_index = 0
        except Exception:
            pass
        finally:
            self.sync = False

    def tag_ui_redraw(self):
        self.host.tag_redraw()

    def brush_options(self, tool):
        idx_map = {'relax': (4, 5), 'density': (6, 7), 'grab': (8, 9), 'push': (10, 11)}
        ri, pi = idx_map[tool]
        radius = float(self.values[ri])
        power = float(self.values[pi])
        reverse = False
        if tool == 'density':
            reverse = (int(self.values[12]) == 1)
        elif tool == 'push':
            reverse = (int(self.values[13]) == 1)
        return radius, power, reverse

    def step_brush_size(self, delta):
        if self.tool == 'vertex':
            return
        idx_map = {'relax': 4, 'density': 6, 'grab': 8, 'push': 10}
        ri = idx_map[self.tool]
        val = max(0.1, min(100.0, float(self.values[ri]) + delta * 0.5))
        self._set_val(ri, round(val, 2))
        self.sync_props()

    def brush_label(self, ctrl=False):
        if self.tool == 'vertex':
            return self.t('step_hint').format(self.t(self.tool), self.vertex_step.value())
        size, power, reverse = self.brush_options(self.tool)
        label = self.t(self.tool)
        if self.tool == 'density':
            keys = ('inward', 'outward')
            label += ' · ' + self.t(keys[int(reverse != ctrl)])
        elif self.tool == 'push':
            keys = ('repel', 'attract')
            label += ' · ' + self.t(keys[int(reverse != ctrl)])
        return '{}  {:g}%  {:.2f}'.format(label, size, power)

    def brush_keys(self):
        if self.tool == 'vertex':
            return self.t('vertex_keys')
        keys = self.t('brush_keys')
        return keys + '  ' + self.t('ctrl_reverse') if self.tool in ('density', 'push') else keys

    def uses_face_fill(self):
        return bool(getattr(self.host, 'face_selection_fill', False)
                    and self.render_faces.isChecked()
                    and getattr(self.host, 'overlay', True) is not None)

    def preview_groups(self, preview, areas, show_selection=True):
        return preview.groups(
            areas, show_selection,
            render_faces=self.render_faces.isChecked(),
            face_fill=self.uses_face_fill(),
        )

    def paint(self, brush=None):
        if not self.editing or not self.sketch:
            return
        self.clear_hover(False, keep_tip=self._keep_tip)
        session = self.ring_session if self.active_tool == 'section' else None
        if session and session.steps:
            active = session.active_draft
            groups = self.preview_groups(Preview(active), active.selection_kind == 'region', show_selection=True)
            self.preview.base = groups
        else:
            groups = self.preview_groups(self.preview, self.sketch.selection_kind == 'region',
                                         show_selection=not self.stage)
            if session:
                self.preview.base = groups
        if self.stage and self.stage.source is self.sketch:
            groups = self.stage.draw(self, groups)
            self.preview.base = groups
        if brush is not None and self.gesture.stroke is not None:
            stroke = self.gesture.stroke
            self.preview.extra = brush_hint(self.sketch, stroke.tool, brush, getattr(stroke, 'percent', 0))
            groups = groups + self.preview.extra
        self.host.draw(groups)

    def refresh(self):
        s = self.sketch
        if not s or s.selection_kind != 'region' or self.active_region not in s.selected:
            self.active_region = None
        self.update_status()
        self.sync_props()
        self.paint()

    def update_status(self):
        s = self.sketch
        if not self.editing or not s:
            text = self.t('status_stopped' if s else 'status_no_model')
        elif self._wheel_active:
            text = self.t('wheel_hint')
        elif self.active_tool:
            if self.active_tool == 'section' and self.ring_session:
                session = self.ring_session
                if session.ring_count:
                    text = self.t('ring_next_status').format(
                        session.ring_count, session.band_count, session.face_count)
                else:
                    text = self.t('ring_first_status')
            else:
                text = self.t(self.active_tool) + '  ·  ' + self.t('cancel_hint')
        elif self.held in ('extend', 'extrude'):
            text = self.t(self.held) + '  ·  ' + self.t('drag_hint')
            if self.held == 'extrude':
                text += '  ' + self.t('rows_hint').format(self.copy_rows.value())
            try:
                (advanced.reference if self.held == 'extend' else advanced.front)(s)
            except Problem as exc:
                text = self.message(exc.args[0], exc.args[1:])
        elif self.gesture.mode == 'brush' or (self.last_hover and self.last_hover[3]):
            text = self.brush_label(False)
        elif s.chain:
            text = self.t('drawing_keys')
        elif s.selection_kind != 'guide':
            text = self.t('area_count' if s.selection_kind == 'region' else 'face_count').format(
                len(s.selected) if s.selection_kind == 'region' else len(s.faces))
            if self.box_cache and len(self.box_cache['items']) > 1:
                text += '  ·  ' + self.t('cycle_hint')
        elif s.nodes or s.lines:
            text = self.t('selected_guides').format(len(s.nodes), len(s.lines))
            if self.box_cache and len(self.box_cache['items']) > 1:
                text += '  ·  ' + self.t('cycle_hint')
        else:
            text = self.t('ready_keys')
        self.status_text = text
        self.host.banner_text = (text + '\n' + self._adv_keys_line()) if self.editing else None

    def _adv_keys_line(self):
        return '  ·  '.join(
            self.t(k) for k in ('adv_key_extend', 'adv_key_extrude', 'adv_key_ring', 'adv_key_weld', 'adv_key_bridge')
        )

    def update_ring_ui(self):
        session = self.ring_session
        if session and session.ring_count:
            self.ring_status_text = self.t('ring_session_count').format(
                session.ring_count, session.band_count, session.face_count)
        else:
            self.ring_status_text = self.t('ring_session_empty')

    def frame(self):
        return Frame(self.sketch, self.values)

    def set_values(self, values):
        if len(values) < len(self.defaults):
            values = values + self.defaults[len(values):]
        self.values = tuple(values)
        self.sync_props()

    grid_settings = staticmethod(project.settings)

    def remember(self, before, command=None, replacing=False, keep_extrude=False):
        keep = keep_extrude or getattr(self, '_keep_extrude', False)
        self._keep_extrude = False
        if not keep:
            self.last_extrude = None
        old, s = before.sketch, self.sketch
        if not replacing and old and s and old.surface is s.surface:
            changed = []
            for k, r in old.regions.items():
                if not r.grid or not r.grid.cut:
                    continue
                target = s.regions.get(k)
                if target is None:
                    target = next((v for v in s.regions.values()
                                   if any(part in v.parts for part in r.parts)), None)
                if target and (not target.grid or not target.grid.cut):
                    changed.append(k)
            if changed:
                values = self.values
                self.sketch, previous = before.restore()
                self.preview = Preview(self.sketch)
                self.set_values(previous)
                self.refresh()
                self.host.tag_redraw(force=True)
                if not self.confirm_rebuild(changed):
                    return False
                self.sketch, self.preview = s, Preview(s)
                self.set_values(values)
            if s.faces and any(
                k not in s.regions or not s.regions[k].grid or
                (k in old.regions and old.regions[k].grid and
                 old.regions[k].grid.faces is not s.regions[k].grid.faces)
                for k, i in s.faces
            ):
                s.clear_selection()
            if changed:
                self.refresh()
        self.history.push(before, self.frame(), command)
        self.update_status()
        self.sync_props()
        return True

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
        self.sketch = Sketch(surface, self.grid_settings(self.values, surface))
        self.preview = Preview(self.sketch)
        self.remember(before)
        self.refresh()
        self.log('loaded', surface.name)

    def start_editing(self):
        if self.editing:
            return
        if self.sketch is None:
            self.load()
        elif not self.sketch.surface.valid():
            raise Problem('lost')
        elif hasattr(self.sketch.surface, 'transform_changed') and self.sketch.surface.transform_changed():
            if not self.sketch.points and not self.sketch.regions:
                # Empty sketch: silently refresh snapshot at the object's new transform.
                self.load()
            else:
                self.log('failed', '模型位置/变换或几何已改变，请先点击「加载模型」重新快照。')
                raise Problem('lost')
        self.editing = True
        try:
            self.host.begin(self)
            self.update_status()
            self.paint()
            self.sync_props()
        except Exception:
            self.stop()
            raise
        self.log('editing')

    def stop_editing(self):
        if not self.editing:
            return
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
        if self.active_tool == 'section' and self.ring_session:
            self.commit_ring()
        elif self.active_tool or self.stage:
            self.cancel_edit()
        if self.sketch and (self.sketch.chain or self.sketch.continuation or self.sketch.ring_guide):
            self.key('escape')
        self.stop()

    def stop(self):
        if self.editing:
            if self.active_tool == 'section' and self.ring_session:
                self.ring_session = None
            self.reset_edit()
            self.reset_keys()
            self.box_cache = None
            self.last_extrude = None
            self.clear_hover(False)
            self.editing = False
            self.end_gesture()
            if self.sketch:
                self.sketch.clear_continuation()
            self.host.end()
            self.preview = Preview(self.sketch) if self.sketch else None
            self.update_status()
            self.sync_props()
            self.log('stopped')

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

    def travel(self, redo):
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
            return
        if self.active_tool == 'section':
            if not redo and self.ring_back():
                return
            if self.ring_session and self.ring_session.ring_count:
                self.commit_ring()
        if self.stage or self.active_tool == 'join_weld':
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
        if self.editing and (not sketch or (self.sketch and sketch.surface is not self.sketch.surface)):
            self.stop()
        self.sketch = sketch
        if not sketch or sketch.selection_kind != 'region':
            self.active_region = None
            self.region_order = []
        else:
            self.region_order = [k for k in self.region_order if k in sketch.selected]
            if self.active_region not in sketch.selected:
                self.active_region = next(iter(sketch.selected)) if len(sketch.selected) == 1 else None
        self.preview = Preview(sketch) if sketch else None
        self.set_values(values)
        self.refresh()
        self.log('history', key)

    def added(self, region):
        if region and region.grid:
            self.log('added', region.key, len(region.grid.faces))
        elif region:
            self.log('unfilled', region.issue, region.key)

    def finish(self):
        guide_edit(self, 'finish')
        self.refresh()

    # ---------- Radial Wheel (B key) ----------
    def wheel_begin(self, xy):
        self._wheel_active = True
        self._wheel_origin = (float(xy[0]), float(xy[1]))
        self._wheel_index = None
        self.held = None
        self.host.tip_state = None
        self._wheel_sync()
        self.update_status()
        self.host.tag_redraw()

    def wheel_track(self, xy):
        if not self._wheel_active:
            return
        ox, oy = self._wheel_origin
        dx = float(xy[0]) - ox
        dy = float(xy[1]) - oy
        if dx * dx + dy * dy < WHEEL_INNER * WHEEL_INNER:
            idx = None
        else:
            # Blender Y points up, so atan2(dx, dy) puts index 0 at top and goes clockwise!
            idx = int((math.atan2(dx, dy) * 5.0 / (2.0 * math.pi) + 5.5) % 5)
        if idx != self._wheel_index:
            self._wheel_index = idx
            self._wheel_sync()
            self.host.tag_redraw()

    def wheel_finish(self, commit=False, xy=None):
        if not self._wheel_active:
            return
        if commit and xy is not None:
            self.wheel_track(xy)
        idx = self._wheel_index
        self._wheel_active = False
        self._wheel_index = None
        self.host.wheel_state = None
        if commit and idx is not None:
            self.choose_brush(BRUSH_TOOLS[idx])
        self.update_status()
        self.host.tag_redraw()

    def _wheel_sync(self):
        labels = [self.t(tool) for tool in BRUSH_TOOLS]
        cur = self.t(self.tool)
        self.host.wheel_state = (self._wheel_origin[0], self._wheel_origin[1], self._wheel_index, labels, cur)

    def reset_keys(self):
        self.held = None
        self.wheel_finish(commit=False)
        self.host.tip_state = None
        self.host.minus_pos = None

    # ---------- Hover & Tooltip ----------
    def hover(self, view, xy, ctrl, shift, alt, force_draw=False):
        if not self.editing or not self.sketch:
            return
        prev = self.last_hover
        self.last_hover = (view, xy, ctrl, shift, alt)
        self.hint_pos = self.last_hover
        if alt and not self.active_tool and not self.held:
            self.host.minus_pos = (float(xy[0]), float(xy[1]))
        else:
            self.host.minus_pos = None
        if prev is None or prev[2:5] != (ctrl, shift, alt):
            self.update_status()
        # Fixed-interval throttle (never debounce!) so continuous 125-1000 Hz
        # mouse movement keeps updating at ~60 Hz.
        now = time.monotonic()
        if force_draw or (now - self.hover_last_draw) >= 0.015:
            self.draw_hover()

    def draw_hover(self):
        if not self.editing or not self.hint_pos:
            return
        hint, self.hint_pos = self.hint_pos, None
        self.hover_last_draw = time.monotonic()
        preview = self.preview
        if not preview:
            return
        extra = self.safe(self.hover_groups, *hint) or []
        prev = preview.extra
        changed = (len(extra) != len(prev) or
                   any(a != b or style(a) != style(b) for a, b in zip(extra, prev)))
        if changed:
            preview.extra = extra
            self.safe(self.host.draw, preview.base + extra)
        else:
            self.host.tag_redraw()

    def hover_groups(self, view, xy, ctrl, shift, alt):
        if self._wheel_active:
            self.host.tip_state = None
            return []
        if self.active_tool:
            self.host.tip_state = None
            return [] if alt else self.gesture.advanced_hint(view, xy)
        if self.held:
            self.host.tip_state = None
            return self.preview.hover(view, xy, True, False, False, 0, allow_faces=False)
        if shift and not alt:
            text = self.brush_label(False) + '   ' + self.brush_keys()
            self.host.tip_state = (float(xy[0]), float(xy[1]), text)
            if self.tool == 'vertex':
                return self.gesture.vertex_hint(view, xy)
            hit = view.hit(xy)
            return brush_hint(self.sketch, self.tool, hit, self.brush_options(self.tool)[0]) if hit else []
        self.host.tip_state = None
        s = self.sketch
        has_sel = bool(s and not s.chain and (
            s.nodes or s.lines or
            (s.selection_kind == 'face' and s.faces) or
            (s.selection_kind == 'region' and s.selected)))
        return self.preview.hover(view, xy, ctrl, False, alt, 0,
                                  allow_create=not has_sel,
                                  face_fill=self.uses_face_fill())

    def clear_hover(self, redraw=True, keep_tip=False):
        self.hint_pos = self.last_hover = None
        self.host.minus_pos = None
        if not keep_tip:
            self.host.tip_state = None
        if self.preview and self.preview.extra:
            self.preview.extra = []
            if redraw and self.editing:
                self.safe(self.host.draw, self.preview.base)

    # ---------- Marquee Box ----------
    def box(self, view, a=None, b=None):
        if not view or a is None or b is None:
            self.host.box_rect = None
        else:
            self.host.box_rect = ((float(a[0]), float(a[1])), (float(b[0]), float(b[1])))
        self.host.tag_redraw()

    # ---------- Continuous Brush Repeat ----------
    def pause_brush(self):
        self.brush_view = None
        self.brush_next_time = 0.0

    def schedule_brush(self, view):
        stroke = self.gesture.stroke
        if (self.editing and self.pending and self.gesture.mode == 'brush' and
                stroke and stroke.tool in ('relax', 'density', 'push') and
                stroke.strength and stroke.last is not None):
            self.brush_view = view
            self.brush_next_time = time.monotonic() + 0.090

    def tick(self):
        """Called on modal TIMER event."""
        now = time.monotonic()
        if self.hint_pos and (now - self.hover_last_draw) >= 0.015:
            self.draw_hover()
        if self.brush_view is not None and now >= self.brush_next_time:
            view = self.brush_view
            self.pause_brush()
            self.safe(self.handle_pointer, 'repeat', view, None)

    # ---------- Gesture Lifecycle ----------
    def end_gesture(self):
        self.pause_brush()
        if self.gesture.mode in ('brush', 'advanced', 'face_drag', 'face_pending', 'face_pick'):
            return self.cancel_gesture()
        self.gesture.mode = None
        self.gesture.stroke = None
        self.gesture.operation = None
        self.gesture.extrude_snaps = []
        self.gesture.pending_extend_target = None
        self.box(None)
        before, self.pending = self.pending, None
        if before:
            past = self.history.past
            if (self.gesture.double and self.single_pick and past and
                    past[-1][0] is self.single_pick and not self.gesture.ctrl and
                    not self.held and not self.active_tool and
                    (self.sketch.chain or self.sketch.points != before.sketch.points)):
                before = self.single_pick
                self.history.cost -= past.pop()[3]
            self.remember(before)
            if past and past[-1][0] is before:
                self.single_pick = before if self.gesture.pick_only else None
                if self.single_pick:
                    self.pick_xy = self.gesture.anchor
                    self.pick_time = time.monotonic()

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

    def pointer(self, event, view, xy, *flags):
        if not self.editing:
            return
        if self._wheel_active:
            if event == 'move':
                self.wheel_track(xy)
            elif event == 'press' and flags[3]:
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
            if self.single_pick and (distance2(self.pick_xy, xy) > 25 or (time.monotonic() - self.pick_time) > 0.45):
                self.single_pick = None
            self.pending = self.frame()
        try:
            self.safe(self.handle_pointer, event, view, xy, *flags)
        finally:
            if event == 'release':
                self.end_gesture()
                if self.editing:
                    self.last_hover = (view, xy, False, False, False)

    def handle_pointer(self, event, view, xy, *flags):
        if event == 'move' and self.brush_view is not None and self.gesture.path_xy == xy:
            return
        self.pause_brush()
        try:
            if event == 'repeat':
                self.gesture.repeat(view)
            else:
                getattr(self.gesture, event)(view, xy, *flags)
            self.schedule_brush(view)
        except Exception:
            if self.gesture.mode in ('brush', 'advanced', 'face_drag', 'face_pick') or self.gesture.stroke is not None:
                self.cancel_gesture()
            raise

    # ---------- Box Cycling & Selection ----------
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

    def selected_region_order(self):
        s = self.sketch
        if not s or s.selection_kind != 'region':
            return []
        ordered = [k for k in self.region_order if k in s.selected and k in s.regions]
        extra = sorted(k for k in s.selected if k in s.regions and k not in ordered)
        return ordered + extra

    def select_latest_region(self, key):
        if (key and self.sketch and self.sketch.selection_kind == 'region'
                and key in self.sketch.selected and key in self.sketch.regions):
            self.active_region = key
            ordered = self.selected_region_order()
            if key not in ordered:
                ordered.append(key)
            self.region_order = ordered
        else:
            self.active_region = None
            if not self.sketch or self.sketch.selection_kind != 'region':
                self.region_order = []

    def rule_from_values(self, values, surface, existing=None):
        kind, count, spacing, angle = values[:4]
        scale = getattr(surface, 'unit_scale', 1.)
        if kind == project.RULE_AUTO:
            return paving.Rule(count, True, angle, paving.FIXED_RIM, 0)
        if kind == project.RULE_COUNT:
            if existing and existing.fixed and existing.mode != paving.FIXED_RIM:
                return paving.Rule(count, True, angle, existing.mode, existing.rows)
            return paving.Rule(count, True, angle, paving.AUTO, 0)
        if existing and not existing.fixed:
            return paving.Rule(spacing * scale, False, angle, existing.mode, existing.rows)
        return paving.Rule(spacing * scale, False, angle, paving.AUTO, 0)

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

    def apply_guide_param(self, which, new_values):
        before = self.frame()
        keep_extrude = False
        try:
            if self.sketch:
                settings = self.grid_settings(new_values, self.sketch.surface)
                if which == 'copy_rows':
                    if self.ring_session and self.ring_session.last_band_editable:
                        if self.ring_session.update_last_rows(int(new_values[21]), joins.bridge):
                            self.values = new_values
                            self.update_ring_ui()
                            self.update_status()
                            self.paint()
                        return
                    if self.last_extrude is not None:
                        keep_extrude = self.update_last_extrude(int(new_values[21]))
                elif (self.sketch.selection_kind == 'region' and self.sketch.selected
                      and which in ('rule', 'count', 'spacing', 'angle')):
                    scale = getattr(self.sketch.surface, 'unit_scale', 1.)
                    keys = self.selected_region_order()
                    targets = [self.sketch.regions[k] for k in keys if not self.sketch.regions[k].locked]
                    if targets:
                        updates = {}
                        for r in targets:
                            cur = r.rules[0] or paving.default(self.sketch.settings)
                            if which == 'rule':
                                new_rule = self.rule_from_values(new_values, self.sketch.surface, cur)
                            elif which == 'count':
                                mode = cur.mode if cur.fixed else paving.AUTO
                                rows = cur.rows if cur.fixed else 0
                                new_rule = paving.Rule(int(new_values[1]), True, cur.angle, mode, rows)
                            elif which == 'spacing':
                                mode = cur.mode if not cur.fixed else paving.AUTO
                                rows = cur.rows if not cur.fixed else 0
                                new_rule = paving.Rule(new_values[2] * scale, False, cur.angle, mode, rows)
                            else:
                                new_rule = paving.Rule(cur.amount, cur.fixed, new_values[3], cur.mode, cur.rows)
                            if any(old != new_rule for old in r.rules):
                                updates[r] = (new_rule,) * len(r.parts)
                        if updates:
                            changes = [(r, r.parts) for r in updates]
                            self.sketch._update(changes, rules=updates, rebuilding=True)
                self.sketch.settings = settings
        except Exception as exc:
            self.sync_props()
            if isinstance(exc, Problem):
                self.log(*exc.args)
            else:
                self.log('failed', type(exc).__name__)
            return
        self.values = new_values
        self.remember(before, keep_extrude=keep_extrude)
        self.refresh()

    # ---------- Brushes / Advanced / Ring / Editing ----------
    def choose_brush(self, tool):
        if tool not in BRUSH_TOOLS:
            return
        if self.gesture.mode == 'brush':
            self.cancel_gesture()
        hint = self.last_hover
        self.clear_hover()
        self.last_hover = hint
        self.tool = tool
        self.update_status()
        self.sync_props()

    def begin_ring(self):
        if not self.editing or not self.sketch:
            raise Problem('need_edit')
        if self.ring_session is None or self.ring_session.base is not self.sketch:
            self.ring_session = advanced.RingSession(self.sketch)
        return self.ring_session

    def ring_back(self):
        session = self.ring_session
        if not session or not session.pop():
            return False
        self.update_ring_ui()
        self.update_status()
        self.paint()
        return True

    def handoff_ring(self):
        self.update_ring_ui()
        self.update_status()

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
        self.update_ring_ui()
        self.restore_return_tab()
        self.update_status()
        if committed:
            self.refresh()
        else:
            self.safe(self.paint)
            self.sync_props()

    def choose_advanced(self, tool):
        if self.editing and self.active_tool == 'section' and tool == 'section' and self.ring_session:
            self.update_ring_ui()
            self.update_status()
            return
        if self.gesture.mode == 'advanced':
            self.cancel_gesture()
        if self.active_tool == 'section' and tool != 'section' and self.ring_session:
            self.commit_ring()
        self.clear_hover()
        self.advanced_tool = tool
        self.reset_edit(keep=True)
        if self.editing and tool in advanced.EDIT_TOOLS + ('section',):
            self.active_tool = tool
        if self.editing and tool == 'section':
            self.ring_session = advanced.RingSession(self.sketch)
        elif tool != 'section':
            self.ring_session = None
        if self.editing and tool in advanced.EDIT_TOOLS:
            self.begin_edit()
            self.update_edit()
        self.update_ring_ui()
        self.update_status()
        self.sync_props()

    def restore_return_tab(self):
        idx = getattr(self, '_return_tab', None)
        self._return_tab = None
        if idx is not None and self.tab == ADVANCED and idx != ADVANCED:
            self.tab = idx

    def begin_edit(self):
        if not self.editing or not self.sketch:
            raise Problem('need_edit')
        if self.stage is None or self.stage.source is not self.sketch:
            self.stage = Stage(self.sketch, self.advanced_tool)
        return self.stage

    def reset_edit(self, keep=False):
        self.close_group_dialog(False, update=False)
        self.active_tool = None
        self.stage = None
        self.reverse_flag = False
        self.shift_pair_val = 0
        self.apply_edit.setEnabled(False)
        self.edit_status.clear()
        if not keep and self.advanced_tool == 'join_weld':
            self.edit_status.setText(self.t('weld_start'))

    def cancel_edit(self):
        self.reset_edit()
        self.restore_return_tab()
        self.update_status()
        self.sync_props()
        self.paint()

    def open_group_dialog(self, side):
        op = self.begin_edit()
        if self.group_dialog is not None:
            if self.group_dialog.side == side:
                self.group_dialog.refresh()
                return self.group_dialog
            self.close_group_dialog(False)
        self.group_snapshot = (set(op.first), set(op.second), set(op.left), set(op.right), op.fixed, op.trail)
        if self.advanced_tool == 'bridge' and side == 'a' and not op.first and op.second:
            op.first, op.second, op.trail = op.second, set(), None
        self.group_dialog = _GroupDialogState(self, side)
        self.update_edit()
        return self.group_dialog

    def refresh_group_dialog(self):
        if self.group_dialog is not None:
            self.group_dialog.refresh()

    def close_group_dialog(self, commit=False, update=True):
        dlg, self.group_dialog = self.group_dialog, None
        snap, self.group_snapshot = self.group_snapshot, None
        side = dlg.side if dlg is not None else None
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

    def update_edit(self, popup_error=False):
        op = self.stage
        if op is None:
            return
        self.apply_edit.setEnabled(False)
        op.result = None
        op.error = None
        self.edit_status.clear()
        try:
            if not op.second and not op.trail:
                if self.advanced_tool == 'join_weld':
                    self.edit_status.setText(self.t('weld_next' if op.first else 'weld_start'))
                elif op.first:
                    self.edit_status.setText(self.t('pick_b').format(len(op.first)))
                if popup_error:
                    self.alert(self.advanced_tool, self.t('groups_needed'))
                return
            op.calculate(self)
            res = op.result
            if self.advanced_tool == 'auto_relax':
                changed = any(self.sketch.regions[k].grid is not res.draft.regions[k].grid for k in op.second)
                if not changed:
                    self.edit_status.setText(self.t('unchanged'))
                    return
                message = self.t('relax_preview').format(len(op.second))
            elif res.transitions:
                _, m, n = res.transitions[0]
                message = self.t('transition_preview').format(m, n, res.rows)
                if (m + n) % 2:
                    message += self.t('transition_extra')
            elif res.rows:
                message = self.t('strip_preview').format(res.columns, res.rows, res.unused)
            else:
                message = self.t('weld_preview').format(len(res.pairs))
            self.edit_status.setText(message)
            self.apply_edit.setEnabled(True)
        except Problem as exc:
            op.error = exc.args[0]
            text = self.message(exc.args[0], exc.args[1:])
            self.edit_status.setText(text)
            if popup_error:
                self.alert(self.advanced_tool, text)
        finally:
            self.refresh_group_dialog()
            self.paint()
            self.sync_props()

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
        self.log('edit_done', self.advanced_tool)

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
        if tool == 'bridge':
            ok = two_edge_chains(s)
        else:
            ok = (len(s.nodes) == 2 and not s.lines) or two_edge_chains(s)
        if not ok:
            self.alert(tool, self.t('bridge_key_need' if tool == 'bridge' else 'weld_key_need'))
            return
        prev_tab = self.tab
        self.tab = ADVANCED
        self._return_tab = prev_tab if prev_tab != ADVANCED else None
        self.choose_advanced(tool)
        self.begin_edit()
        self.update_edit(popup_error=True)
        if self.stage and self.stage.error:
            self.reset_edit(keep=False)
            self.restore_return_tab()
            self.paint()
        self.update_status()
        self.sync_props()

    def set_tab(self, index):
        if self.pending and self.gesture.mode:
            self.cancel_gesture()
        self.clear_hover()
        self.tab = int(index)
        if index != ADVANCED:
            self._return_tab = None
        if index != ADVANCED and self.active_tool:
            if self.gesture.mode == 'advanced':
                self.cancel_gesture()
            if self.active_tool == 'section':
                self.commit_ring()
            else:
                self.reset_edit()
        self.update_status()
        self.safe(self.paint)
        if index == ADVANCED and self.editing and self.active_tool in advanced.EDIT_TOOLS:
            self.begin_edit()
            self.safe(self.update_edit)
        self.sync_props()

    # ---------- Confirmations (synchronous matching Gesture contract) ----------
    def alert(self, title_key, text):
        alert_dialog(self.t(title_key), text)

    def confirm_weld(self, source, target):
        if not self.confirm_weld_snap.isChecked():
            return True
        if self.preview and self.sketch and target in self.sketch.points:
            self.host.draw(self.preview.base + [(CLOSE, [], [self.sketch.points[target]])])
            self.host.tag_redraw(force=True)
        if source is None:
            point = self.t('stroke_end')
        elif isinstance(source, int):
            point = self.t('guide_id').format(source)
        else:
            point = self.t(source)
        try:
            return confirm_dialog(
                self.t('weld'),
                self.t('weld_prompt').format(point, target),
                self.t('weld_note'),
            )
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None

    def confirm_weld_batch(self, pairs_list, kind='drag'):
        pairs_list = list(pairs_list)
        if not pairs_list:
            return False
        if not self.confirm_weld_snap.isChecked():
            return True
        if len(pairs_list) == 1:
            return self.confirm_weld(pairs_list[0][0], pairs_list[0][1])
        targets = [self.sketch.points[t] for _, t in pairs_list if t in self.sketch.points]
        if self.preview:
            self.host.draw(self.preview.base + [(CLOSE, [], targets)])
            self.host.tag_redraw(force=True)
        items = []
        for src, tgt in pairs_list[:8]:
            if src is None:
                label = self.t('stroke_end')
            elif isinstance(src, int):
                label = self.t('guide_id').format(src)
            else:
                label = self.t(src)
            items.append(self.t('weld_batch_item').format(label, tgt))
        summary = ', '.join(items) + (' …' if len(pairs_list) > 8 else '')
        try:
            return confirm_dialog(
                self.t('weld'),
                self.t('weld_batch_prompt').format(len(pairs_list)),
                summary + '\n' + self.t('weld_batch_note'),
            )
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None

    def confirm_join(self, regions, target):
        names = ', '.join(r.key for r in regions)
        if isinstance(target, tuple):
            message = self.t('split_prompt').format(names, *target)
        else:
            message = self.t('join_prompt').format(names, target)
        try:
            return confirm_dialog(self.t('join'), message, self.t('join_note'))
        finally:
            if self.held in ('extend', 'extrude'):
                self.held = None

    def confirm_remove(self, group):
        ids = ', '.join(r.key for r in group[:8])
        if len(group) > 8:
            ids += ' …'
        return confirm_dialog(
            self.t('remove_title'),
            self.t('remove_prompt').format(len(group)),
            ids + '\n' + self.t('remove_note'),
        )

    def confirm_rebuild(self, keys):
        return confirm_dialog(
            self.t('rebuild'),
            self.t('cut_warning').format(', '.join(keys)),
        )

    def confirm_transition(self, transitions, manual=False):
        if not self.confirm_adaptive.isChecked():
            return True
        lines = [self.t('transition_counts').format(key, m, n) for key, m, n in transitions]
        detail = self.t('transition_guides' if manual else 'transition_bridge')
        if any((m + n) % 2 for _, m, n in transitions):
            detail += self.t('transition_extra')
        return confirm_dialog(
            self.t('adaptive'),
            self.t('transition_question').format(' / '.join(lines)),
            detail,
        )

    def confirm_merges(self, merges):
        def name(key):
            r = self.sketch.regions.get(key)
            if not r:
                return self.t('merge_new') + ' ' + key
            return key if r.name == key else key + ' (' + r.name + ')'
        sets = [' + '.join(name(k) for k in group) for group in merges]
        return confirm_dialog(
            self.t('merge_title'),
            self.t('merge_question').format(self.t(self.advanced_tool)),
            self.t('merge_detail').format(' / '.join(sets)),
        )

    # ---------- Regions ----------
    def region_action(self, action, axis_index=None):
        s = self.sketch
        if not s:
            raise Problem('select')
        group = s.chosen(locked=action in ('mirror', 'hide', 'show', 'lock', 'unlock'))
        if action == 'remove' and not self.confirm_remove(group):
            return
        before = self.frame()
        if action in ('hide', 'show'):
            s.set_visible(group, action == 'show')
        elif action in ('lock', 'unlock'):
            for r in group:
                r.locked = (action == 'lock')
        elif action == 'mirror':
            if axis_index not in (0, 1, 2):
                return
            group = s.mirror(axis_index)
        elif action == 'merge':
            total = sum(len(r.grid.faces) for r in group if r.grid)
            duplicates = [r.key for r in group if not r.grid]
            try:
                merged = s.merge()
            except Problem as exc:
                if exc.args[0] != 'seam':
                    raise
                if not confirm_dialog(self.t('merge'), self.t('merge_retry')):
                    return
                merged = s.merge(remesh=True)
            if duplicates:
                self.log('covered', ', '.join(duplicates))
            if len(merged.grid.faces) != total:
                self.log('remeshed', total, len(merged.grid.faces))
        else:
            getattr(s, action)()
        if not self.remember(before):
            return
        self.refresh()
        self.log('done', action, ', '.join(r.key for r in group))

    # ---------- Keyboard Dispatch ----------
    def accepts(self, action):
        if action in ('smaller', 'larger'):
            return self.editing and self.tool != 'vertex'
        if action == 'merge':
            return bool(self.editing or (self.sketch and self.sketch.selection_kind == 'region' and len(self.sketch.selected) > 1))
        return self.editing or action in ('undo', 'redo')

    def dispatch(self, action, release=False, ctrl=False, shift=False, xy=(0, 0)):
        if self._wheel_active and action not in ('escape', 'wheel'):
            return
        if action in ('control', 'shift'):
            return
        if action == 'wheel':
            if release:
                if self._wheel_active:
                    self.wheel_finish(commit=True, xy=xy)
            elif not self.pending and not self.active_tool:
                self.wheel_begin(xy)
        elif action in ('extend', 'extrude'):
            if release:
                if self.held == action:
                    self.held = None
                    if (action == 'extrude' and not self.pending and self.sketch
                            and self.sketch.continuation == 'extrude'):
                        self.sketch.clear_continuation()
                        self.paint()
                    self.update_status()
            elif not self.pending and not self.active_tool and not self._wheel_active:
                self.held = action
                self.update_status()
        elif release:
            return
        elif action.startswith('brush'):
            if not self.pending:
                self.choose_brush(BRUSH_TOOLS[int(action[5:])])
        else:
            self.safe(self.key, action)

    def key(self, action):
        if action in ('undo', 'redo'):
            return self.travel(action == 'redo')
        if not self.accepts(action):
            return
        if action in ('smaller', 'larger'):
            if self.gesture.mode is None:
                hint = self.last_hover
                self._keep_tip = bool(hint and hint[3] and not hint[4])
                try:
                    self.step_brush_size(1 if action == 'larger' else -1)
                finally:
                    self._keep_tip = False
                if hint:
                    self.hover(*hint)
                    if hint[3] and not hint[4]:
                        self.draw_hover()
            return
        if action == 'ring':
            if self.active_tool == 'section':
                self.commit_ring()
            else:
                prev_tab = self.tab
                self.tab = ADVANCED
                self._return_tab = prev_tab if prev_tab != ADVANCED else None
                self.choose_advanced('section')
            return
        if action in ('bridge', 'join_weld'):
            return self.shortcut_edit(action)
        if action == 'escape':
            wheel = self._wheel_active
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
            if action in ('delete', 'all'):
                return
        elif self.active_tool and action in ('finish', 'back', 'delete', 'all'):
            return
        self.end_gesture()
        before = self.frame()
        s = self.sketch
        if not s:
            return
        if action == 'escape':
            self.clear_hover(False)
            had_state = bool(s.chain or s.continuation or s.ring_guide)
            s.continuation = None
            s.ring_guide = None
            s.end_stroke()
            if not had_state and (s.nodes or s.lines or s.faces or s.selected):
                self.box_cache = None
                s.clear_selection()
            elif not had_state:
                # Completely idle: Esc cleanly exits edit mode (unified cleanup).
                self.stop_editing()
                return
        elif action == 'face':
            if not self.cycle_box():
                return
        elif action == 'finish':
            self.box_cache = None
            self.finish()
        elif action == 'merge':
            if not self.sketch or self.sketch.selection_kind != 'region' or len(self.sketch.selected) < 2:
                return
            self.box_cache = None
            return self.region_action('merge')
        elif action == 'delete':
            self.box_cache = None
            if s.selection_kind == 'region':
                return self.region_action('remove')
            if s.selection_kind == 'face':
                full = s.full_faces()
                if full and not self.confirm_remove([s.regions[k] for k in sorted(full)]):
                    return
                s.delete_faces()
            else:
                s.erase(s.nodes, s.lines)
        elif action == 'all':
            self.box_cache = None
            if s.selection_kind == 'face':
                s.select_faces(s.region_faces(s.regions))
            elif s.selection_kind == 'region':
                s.select_regions(k for k, r in s.regions.items() if r.visible)
            else:
                if len(s.chain) == 1:
                    s.end_stroke()
                s.clear_continuation()
                s.nodes = s.visible()[0]
                s.lines.clear()
        elif action == 'back':
            self.box_cache = None
            s.back()
        elif action == 'tab':
            self.set_tab((self.tab + 1) % 7)
            return
        self.remember(before)
        self.refresh()

    # ---------- File I/O (.topoline v1) ----------
    def save_file(self, path):
        if not self.sketch or not self.sketch.points:
            raise Problem('no_sketch')
        raw = project.encode(self.sketch, self.values)
        try:
            tmp = path + '.tmp'
            with open(tmp, 'wb') as out:
                out.write(raw)
            os.replace(tmp, path)
        except (IOError, OSError):
            raise Problem('file_write')
        self.log('saved', path)

    def open_file(self, path):
        surface = self.sketch.surface if self.sketch else self.host.read()
        if not surface.valid():
            raise Problem('lost')
        try:
            with open(path, 'rb') as src:
                raw = src.read(project.LIMIT + 1)
        except (IOError, OSError):
            raise Problem('file_read')
        sketch, values = project.decode(raw, surface)
        self.ring_session = None
        self.reset_edit()
        self.end_gesture()
        before = self.frame()
        self.active_region = None
        self.region_order = []
        self.last_extrude = None
        self.box_cache = None
        self.sketch, self.preview = sketch, Preview(sketch)
        self.set_values(values)
        self.remember(before, replacing=True)
        self.refresh()
        self.log('opened', len(sketch.points), len(sketch.regions))
