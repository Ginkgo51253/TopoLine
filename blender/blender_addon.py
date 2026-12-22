# -*- coding: utf-8 -*-
"""Blender 3.6 - 5.3+ UI panel, PropertyGroup, Operators, and Modal Event Loop."""
import time
import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    IntProperty,
    StringProperty,
)
from bpy_extras.io_utils import ExportHelper, ImportHelper

from . import __version__, advanced, joins, paving, project
from .brushes import TOOLS as BRUSH_TOOLS
from .geometry import Problem
from .history import clone, same
from .interaction import ADVANCED, AREAS, BRUSHES, FILES, GUIDES, Preview, SETTINGS
from .labels import KEYS
from .blender_core import Session, rule_index
from .blender_host import View

_SESSION = None
_MODAL_INSTANCE = None
_DBLCLICK_SEC = 0.35


def get_session():
    global _SESSION
    if _SESSION is None:
        _SESSION = Session()
    return _SESSION


def _reset_session():
    global _SESSION, _MODAL_INSTANCE
    _MODAL_INSTANCE = None
    if _SESSION is not None:
        try:
            _SESSION.stop_editing()
        except Exception:
            pass
        try:
            _SESSION.host.remove_handlers()
        except Exception:
            pass
    _SESSION = None


def _props_to_values(props):
    return (
        int(props.rule),
        int(props.count),
        float(props.spacing),
        float(props.angle),
        float(props.relax_radius),
        float(props.relax_strength),
        float(props.density_radius),
        float(props.density_strength),
        float(props.grab_radius),
        float(props.grab_strength),
        float(props.push_radius),
        float(props.push_strength),
        int(props.density_dir),
        int(props.push_dir),
        float(props.vertex_step),
        bool(props.snap_nodes),
        bool(props.snap_edges),
        bool(props.fill),
        float(props.turn_limit),
        float(props.join_radius),
        bool(props.extend_fill),
        int(props.copy_rows),
        int(props.ring_method),
        int(props.loop_count),
        False,
        int(props.weld_where),
        float(props.weld_limit),
        int(props.bridge_rule),
        float(props.bridge_size),
        int(props.bridge_rows),
        bool(props.bridge_merge),
        int(props.relax_degree),
        bool(props.hold_border),
        bool(props.hold_crease),
        bool(props.hold_seam),
        bool(props.ring_mirror),
        int(props.axis_snap),
        bool(props.weld_merge),
    )


def _on_prop_update(which):
    def _cb(props, context):
        ui = get_session()
        if ui.sync:
            return
        new_vals = _props_to_values(props)
        if which in ('rule', 'count', 'spacing', 'angle', 'copy_rows'):
            ui.safe(ui.apply_guide_param, which, new_vals)
        elif which == 'ring_rows':
            ui.sync = True
            try:
                props.copy_rows = int(props.ring_rows)
            finally:
                ui.sync = False
            new_vals = _props_to_values(props)
            ui.values = new_vals
            session = ui.ring_session
            if session and session.last_band_editable:
                try:
                    if session.update_last_rows(int(props.ring_rows), joins.bridge):
                        ui.update_ring_ui()
                        ui.update_status()
                        ui.paint()
                except Problem as exc:
                    ui.log(*exc.args)
            elif ui.sketch and ui.last_extrude is not None:
                ui.safe(ui.apply_guide_param, 'copy_rows', new_vals)
        elif which == 'edit':
            ui.values = new_vals
            ui.reverse_flag = bool(props.flip_pair)
            ui.shift_pair_val = int(props.pair_shift)
            ui.bridge_mode_val = int(props.bridge_mode)
            if ui.stage and ui.editing:
                ui.safe(ui.update_edit)
            ui.host.tag_redraw()
        elif which == 'lang':
            ui.lang = int(props.lang)
            ui.set_pref('lang', ui.lang)
            ui.sync_props(props)
            ui.update_status()
            ui.host.tag_redraw()
        elif which == 'tab':
            ui.set_tab(int(props.tab))
        elif which == 'pref_through':
            ui.set_pref('through', bool(props.through))
        elif which == 'pref_render_faces':
            ui.set_pref('renderFaces', bool(props.render_faces))
        elif which == 'pref_confirm_adaptive':
            ui.set_pref('confirmAdaptive', bool(props.confirm_adaptive))
        elif which == 'pref_confirm_weld_snap':
            ui.set_pref('confirmWeldSnap', bool(props.confirm_weld_snap))
        elif which == 'pref_loop_angle':
            ui.set_pref('loopAngle', int(props.loop_angle))
        else:
            ui.values = new_vals
            if ui.sketch:
                ui.sketch.settings = ui.grid_settings(new_vals, ui.sketch.surface)
    return _cb


def _on_region_name(item, context):
    ui = get_session()
    if ui.sync or not ui.sketch:
        return
    r = ui.sketch.regions.get(item.key)
    if r is None:
        return
    cleaned = item.name.strip() or r.key
    if r.name == cleaned:
        return
    before = ui.frame()
    r.name = cleaned
    ui.remember(before)
    ui.log('changed', r.key)
    ui.sync_props()


def _on_region_visible(item, context):
    ui = get_session()
    if ui.sync or not ui.sketch:
        return
    r = ui.sketch.regions.get(item.key)
    if r is None or bool(r.visible) == bool(item.visible):
        return
    before = ui.frame()
    ui.sketch.set_visible([r], bool(item.visible))
    ui.remember(before)
    ui.log('changed', r.key)
    ui.paint()


def _on_region_locked(item, context):
    ui = get_session()
    if ui.sync or not ui.sketch:
        return
    r = ui.sketch.regions.get(item.key)
    if r is None or bool(r.locked) == bool(item.locked):
        return
    before = ui.frame()
    r.locked = bool(item.locked)
    ui.remember(before)
    ui.log('changed', r.key)
    ui.paint()


def _on_region_selected(item, context):
    ui = get_session()
    if ui.sync or not ui.sketch:
        return
    r = ui.sketch.regions.get(item.key)
    if r is None:
        return
    new_sel = set(ui.sketch.selected) if ui.sketch.selection_kind == 'region' else set()
    if item.selected:
        new_sel.add(r.key)
    else:
        new_sel.discard(r.key)
    before = ui.frame()
    ui.sketch.select_regions(new_sel)
    if item.selected:
        ui.select_latest_region(r.key)
    else:
        ui.region_order = [k for k in ui.region_order if k in new_sel]
        if ui.active_region not in new_sel:
            ui.active_region = ui.region_order[-1] if ui.region_order else None
    ui.remember(before)
    ui.update_status()
    ui.paint()


def _t(key):
    return get_session().t(key)


_ENUM_CACHE = {}


def _enum_items(cache_key, builder):
    lang = get_session().lang
    key = (cache_key, lang)
    cached = _ENUM_CACHE.get(key)
    if cached is None:
        cached = tuple(builder())
        _ENUM_CACHE[key] = cached
    return cached


def _reveal_panel():
    """Auto-open the 3D Viewport N-sidebar and focus the TopoLine tab."""
    if getattr(bpy.app, 'background', False):
        return
    try:
        if getattr(bpy.context, 'window', None) is None:
            return
        wm = getattr(bpy.context, 'window_manager', None)
        if not wm:
            return
        for win in wm.windows:
            if getattr(win, 'workspace', None) is None:
                continue
            screen = win.screen
            if not screen:
                continue
            for area in screen.areas:
                if area.type != 'VIEW_3D':
                    continue
                space = area.spaces.active
                if space is not None and hasattr(space, 'show_region_ui'):
                    with bpy.context.temp_override(window=win, screen=screen, area=area):
                        space.show_region_ui = True
                for region in area.regions:
                    if region.type == 'UI' and hasattr(region, 'active_panel_category'):
                        try:
                            region.active_panel_category = 'TopoLine'
                        except Exception:
                            pass
                area.tag_redraw()
    except Exception:
        pass


class TopoLineRegionItem(bpy.types.PropertyGroup):
    key: StringProperty(name='ID')
    name: StringProperty(name='Name', update=_on_region_name)
    status: StringProperty(name='Status')
    rule_text: StringProperty(name='Rule')
    visible: BoolProperty(name='Visible', default=True, update=_on_region_visible)
    locked: BoolProperty(name='Locked', default=False, update=_on_region_locked)
    selected: BoolProperty(name='Selected', default=False, update=_on_region_selected)
    has_issue: BoolProperty(name='Issue', default=False)


class TopoLineProps(bpy.types.PropertyGroup):
    lang: EnumProperty(
        name='Language',
        items=[('0', '中文', ''), ('1', 'English', '')],
        default='0',
        update=_on_prop_update('lang'),
    )
    tab: EnumProperty(
        name='Tab',
        items=lambda self, ctx: _enum_items('tab', lambda: [
            ('0', _t('pen'), ''),
            ('1', _t('brushes'), ''),
            ('2', _t('areas'), ''),
            ('3', _t('advanced'), ''),
            ('4', '按键' if get_session().lang == 0 else 'Keys', ''),
            ('5', _t('files'), ''),
            ('6', _t('settings'), ''),
        ]),
        update=_on_prop_update('tab'),
    )
    # Guides
    rule: EnumProperty(
        name='Rule',
        items=lambda self, ctx: _enum_items('rule', lambda: [
            ('0', _t('auto_rule'), ''),
            ('1', _t('fixed'), ''),
            ('2', _t('equal'), ''),
        ]),
        update=_on_prop_update('rule'),
    )
    count: IntProperty(name='Segments', min=1, max=128, default=8, update=_on_prop_update('count'))
    spacing: FloatProperty(name='Length', min=0.0001, max=1.0e8, default=1.0, step=10, precision=4, update=_on_prop_update('spacing'))
    angle: FloatProperty(name='Angle', min=0.0, max=180.0, default=35.0, step=100, precision=1, update=_on_prop_update('angle'))

    # Brushes
    brush_tool: StringProperty(default='relax')
    relax_radius: FloatProperty(name='Size %', min=0.1, max=100.0, default=5.0, step=50, precision=1, update=_on_prop_update('brush'))
    relax_strength: FloatProperty(name='Strength', min=0.0, max=1.0, default=0.3, step=5, precision=2, update=_on_prop_update('brush'))
    density_radius: FloatProperty(name='Size %', min=0.1, max=100.0, default=5.0, step=50, precision=1, update=_on_prop_update('brush'))
    density_strength: FloatProperty(name='Strength', min=0.0, max=1.0, default=0.3, step=5, precision=2, update=_on_prop_update('brush'))
    density_dir: EnumProperty(
        name='Direction',
        items=lambda self, ctx: _enum_items('density_dir', lambda: [('0', _t('inward'), ''), ('1', _t('outward'), '')]),
        update=_on_prop_update('brush'),
    )
    grab_radius: FloatProperty(name='Size %', min=0.1, max=100.0, default=5.0, step=50, precision=1, update=_on_prop_update('brush'))
    grab_strength: FloatProperty(name='Strength', min=0.0, max=1.0, default=0.3, step=5, precision=2, update=_on_prop_update('brush'))
    push_radius: FloatProperty(name='Size %', min=0.1, max=100.0, default=5.0, step=50, precision=1, update=_on_prop_update('brush'))
    push_strength: FloatProperty(name='Strength', min=0.0, max=1.0, default=0.3, step=5, precision=2, update=_on_prop_update('brush'))
    push_dir: EnumProperty(
        name='Direction',
        items=lambda self, ctx: _enum_items('push_dir', lambda: [('0', _t('repel'), ''), ('1', _t('attract'), '')]),
        update=_on_prop_update('brush'),
    )
    vertex_step: FloatProperty(name='Spacing', min=0.0001, max=1.0e8, default=1.0, step=10, precision=4, update=_on_prop_update('brush'))
    snap_nodes: BoolProperty(name='Snap to points', default=True, update=_on_prop_update('brush'))
    snap_edges: BoolProperty(name='Snap to edges', default=True, update=_on_prop_update('brush'))
    fill: BoolProperty(name='Fill loops', default=True, update=_on_prop_update('brush'))

    # Regions
    regions: CollectionProperty(type=TopoLineRegionItem)
    active_region_index: IntProperty(default=0)

    # Advanced
    advanced_tool: StringProperty(default='extend')
    turn_limit: FloatProperty(name='Max turn', min=0.0, max=180.0, default=0.0, step=100, precision=1, update=_on_prop_update('adv'))
    join_radius: FloatProperty(name='Snap range %', min=0.0, max=50.0, default=30.0, step=100, precision=1, update=_on_prop_update('adv'))
    extend_fill: BoolProperty(name='Fill loops', default=True, update=_on_prop_update('adv'))
    copy_rows: IntProperty(name='Rows', min=1, max=128, default=1, update=_on_prop_update('copy_rows'))
    axis_snap: EnumProperty(
        name='Axis snap',
        items=lambda self, ctx: _enum_items('axis_snap', lambda: [
            ('0', _t('axis_off'), ''),
            ('4', _t('axis_smart'), ''),
            ('1', _t('snap_x'), ''),
            ('2', _t('snap_y'), ''),
            ('3', _t('snap_z'), ''),
        ]),
        update=_on_prop_update('adv'),
    )
    ring_method: EnumProperty(
        name='Section',
        items=lambda self, ctx: _enum_items('ring_method', lambda: [(str(i), _t(k), '') for i, k in enumerate(advanced.METHODS)]),
        update=_on_prop_update('adv'),
    )
    loop_count: IntProperty(name='Points', min=3, max=256, default=12, update=_on_prop_update('adv'))
    ring_rows: IntProperty(name='Rows', min=1, max=128, default=1, update=_on_prop_update('ring_rows'))
    ring_mirror: BoolProperty(name='Mirror optimization', default=True, update=_on_prop_update('adv'))

    # Weld / Bridge / Auto Relax
    weld_where: EnumProperty(
        name='Target',
        items=lambda self, ctx: _enum_items('weld_where', lambda: [
            ('0', _t('weld_mid'), ''),
            ('1', _t('weld_a'), ''),
            ('2', _t('weld_b'), ''),
        ]),
        update=_on_prop_update('edit'),
    )
    weld_limit: FloatProperty(name='Max distance', min=0.0, max=1.0e8, default=0.0, step=10, precision=4, update=_on_prop_update('edit'))
    weld_merge: BoolProperty(name='Merge after weld', default=True, update=_on_prop_update('edit'))
    bridge_rule: EnumProperty(
        name='Density',
        items=lambda self, ctx: _enum_items('bridge_rule', lambda: [
            ('0', _t('density_auto'), ''),
            ('1', _t('bridge_step'), ''),
            ('2', _t('bridge_rows'), ''),
        ]),
        update=_on_prop_update('edit'),
    )
    bridge_size: FloatProperty(name='Edge length', min=0.0001, max=1.0e8, default=1.0, step=10, precision=4, update=_on_prop_update('edit'))
    bridge_rows: IntProperty(name='Rows', min=1, max=128, default=8, update=_on_prop_update('edit'))
    bridge_mode: EnumProperty(
        name='Unequal',
        items=lambda self, ctx: _enum_items('bridge_mode', lambda: [
            ('0', _t('adaptive'), ''),
            ('1', _t('partial_bridge'), ''),
        ]),
        update=_on_prop_update('edit'),
    )
    bridge_merge: BoolProperty(name='Merge after bridge', default=True, update=_on_prop_update('edit'))
    relax_degree: IntProperty(name='Relax amount', min=0, max=100, default=50, subtype='PERCENTAGE', update=_on_prop_update('edit'))
    hold_border: BoolProperty(name='Pin border', default=True, update=_on_prop_update('edit'))
    hold_crease: BoolProperty(name='Pin creases', default=True, update=_on_prop_update('edit'))
    hold_seam: BoolProperty(name='Pin internal guides', default=True, update=_on_prop_update('edit'))
    flip_pair: BoolProperty(name='Reverse', default=False, update=_on_prop_update('edit'))
    pair_shift: IntProperty(name='Offset', min=-32768, max=32768, default=0, update=_on_prop_update('edit'))

    # Settings
    through: BoolProperty(name='Select through', default=False, update=_on_prop_update('pref_through'))
    render_faces: BoolProperty(name='Render faces', default=True, update=_on_prop_update('pref_render_faces'))
    confirm_adaptive: BoolProperty(name='Confirm transitions', default=True, update=_on_prop_update('pref_confirm_adaptive'))
    confirm_weld_snap: BoolProperty(name='Confirm vertex snap merge', default=True, update=_on_prop_update('pref_confirm_weld_snap'))
    loop_angle: IntProperty(name='Edge loop angle', min=1, max=180, default=45, update=_on_prop_update('pref_loop_angle'))


class TOPOLINE_UL_regions(bpy.types.UIList):
    def draw_item(self, context, layout, data, item, icon, active_data, active_propname, index):
        row = layout.row(align=True)
        row.prop(item, 'selected', text='', emboss=False,
                 icon='CHECKBOX_HLT' if item.selected else 'CHECKBOX_DEHLT')
        row.label(text=item.key)
        row.prop(item, 'name', text='', emboss=False)
        sub = row.row(align=True)
        sub.scale_x = 0.72
        sub.label(text=item.status, icon='ERROR' if item.has_issue else 'NONE')
        row.prop(item, 'visible', text='', emboss=False,
                 icon='HIDE_OFF' if item.visible else 'HIDE_ON')
        row.prop(item, 'locked', text='', emboss=False,
                 icon='LOCKED' if item.locked else 'UNLOCKED')


def _find_view3d_region(context, event):
    """Find the View3D WINDOW region containing (event.mouse_x, event.mouse_y).

    With Blender's default Region Overlap enabled, non-WINDOW regions (UI sidebar,
    TOOLS toolbar, HEADER, TOOL_HEADER, HUD, ASSET_SHELF, FOOTER) overlap the
    WINDOW region. Check all visible non-WINDOW regions FIRST so clicks on panel
    buttons like 'Exit editing' are never intercepted by the viewport tool.
    """
    window = getattr(context, 'window', None)
    screen = window.screen if window else getattr(context, 'screen', None)
    if screen is None:
        return None, None, None
    mx, my = event.mouse_x, event.mouse_y
    for a in screen.areas:
        if a.type != 'VIEW_3D':
            continue
        if not (a.x <= mx < a.x + a.width and a.y <= my < a.y + a.height):
            continue
        # Pass 1: exclude every visible non-WINDOW region (handles Region Overlap!).
        for r in a.regions:
            if r.type == 'WINDOW':
                continue
            if r.width <= 0 or r.height <= 0:
                continue
            if r.x <= mx < r.x + r.width and r.y <= my < r.y + r.height:
                return None, None, None
        # Pass 2: only now accept the unobstructed 3D WINDOW region.
        rv3d = a.spaces.active.region_3d if a.spaces and a.spaces.active else None
        for r in a.regions:
            if r.type == 'WINDOW' and r.width > 0 and r.height > 0:
                if r.x <= mx < r.x + r.width and r.y <= my < r.y + r.height:
                    return r, rv3d, (float(mx - r.x), float(my - r.y))
                return None, None, None
    return None, None, None


def _key_to_action(event):
    t = event.type
    ctrl = bool(event.ctrl)
    shift = bool(event.shift)
    alt = bool(event.alt)
    if alt and event.value == 'PRESS':
        return None
    if t == 'ESC':
        return 'escape'
    if t == 'B' and not ctrl:
        return 'wheel'
    if t == 'F' and not ctrl:
        return 'face'
    if ctrl:
        if t == 'A' and not shift:
            return 'all'
        if t == 'H' and not shift:
            return 'merge'
        if t == 'Z':
            return 'redo' if shift else 'undo'
        if t == 'Y':
            return 'redo'
        if t == 'TAB':
            return 'tab'
        return None
    if shift and t in ('ONE', 'TWO', 'THREE', 'FOUR', 'FIVE'):
        return 'brush%d' % ('ONE', 'TWO', 'THREE', 'FOUR', 'FIVE').index(t)
    if t == 'LEFT_BRACKET':
        return 'smaller'
    if t == 'RIGHT_BRACKET':
        return 'larger'
    if not shift:
        return {
            'E': 'extend',
            'D': 'extrude',
            'R': 'ring',
            'C': 'bridge',
            'W': 'join_weld',
            'RET': 'finish',
            'NUMPAD_ENTER': 'finish',
            'DEL': 'delete',
            'X': 'delete',
            'BACK_SPACE': 'back',
        }.get(t)
    return None


class TOPOLINE_OT_modal(bpy.types.Operator):
    bl_idname = 'topoline.modal'
    bl_label = 'TopoLine Edit Mode'
    bl_options = {'INTERNAL'}

    def invoke(self, context, event):
        global _MODAL_INSTANCE
        ui = get_session()
        if not ui.editing:
            try:
                ui.start_editing()
            except Problem as exc:
                ui.log(*exc.args)
                self.report({'WARNING'}, ui.message(exc.args[0], exc.args[1:]))
                return {'CANCELLED'}
            except Exception as exc:
                ui.log('failed', type(exc).__name__)
                self.report({'ERROR'}, str(exc))
                return {'CANCELLED'}
        _MODAL_INSTANCE = self
        ui.modal_running = True
        self._timer = context.window_manager.event_timer_add(0.012, window=context.window)
        self._capture_btn = None
        self._capture_view = None
        self._last_click_btn = None
        self._last_click_time = 0.0
        self._last_click_xy = (0.0, 0.0)
        self._last_hover_target = None  # (region, rv3d, xy)
        self._last_view_stamp = None
        self._last_mods = (False, False, False)
        self._skip_release = set()
        context.window_manager.modal_handler_add(self)
        return {'RUNNING_MODAL'}

    def _finish(self, context):
        global _MODAL_INSTANCE
        ui = get_session()
        self._capture_btn = None
        self._capture_view = None
        self._last_hover_target = None
        self._last_view_stamp = None
        self._skip_release.clear()
        if self._timer is not None:
            try:
                context.window_manager.event_timer_remove(self._timer)
            except Exception:
                pass
            self._timer = None
        ui.modal_running = False
        if _MODAL_INSTANCE is self:
            _MODAL_INSTANCE = None
        ui.reset_keys()
        if ui.editing:
            ui.stop_editing()
        else:
            ui.host.end()
        return {'FINISHED'}

    def _refresh_static_hover(self, ui, ctrl, shift, alt, force=False):
        if self._capture_btn is not None or ui._wheel_active or not self._last_hover_target:
            return
        region, rv3d, xy = self._last_hover_target
        try:
            view = View(region, rv3d, ui.sketch.surface)
            stamp = view.stamp()
        except Exception:
            self._last_hover_target = None
            return
        mods = (ctrl, shift, alt)
        if force or mods != self._last_mods or stamp != self._last_view_stamp:
            self._last_mods = mods
            self._last_view_stamp = stamp
            ui.hover(view, xy, ctrl, shift, alt, force_draw=True)

    def modal(self, context, event):
        ui = get_session()
        if not ui.editing or ui.sketch is None or not ui.sketch.surface.valid():
            if ui.sketch and not ui.sketch.surface.valid():
                ui.log('lost')
            return self._finish(context)

        # Auto-release immediately if user switches into Blender Edit/Sculpt/Pose mode (e.g. Tab).
        if getattr(context, 'mode', 'OBJECT') != 'OBJECT':
            ui.log('stopped')
            return self._finish(context)
        src_obj = ui.sketch.surface.node
        try:
            if src_obj is not None and src_obj.mode != 'OBJECT':
                ui.log('stopped')
                return self._finish(context)
        except Exception:
            return self._finish(context)

        # Auto-refresh empty sketch or cleanly exit if reference object moved/changed underneath.
        if hasattr(ui.sketch.surface, 'transform_changed') and ui.sketch.surface.transform_changed():
            if not ui.sketch.points and not ui.sketch.regions:
                try:
                    surf = ui.host.read()
                    ui.sketch = type(ui.sketch)(surf, ui.sketch.settings)
                    ui.preview = Preview(ui.sketch)
                    ui.refresh()
                except Exception:
                    return self._finish(context)
            else:
                ui.log('failed', '模型位置/变换或几何已改变，已退出编辑。请重新点击「加载模型」。')
                return self._finish(context)

        ctrl = bool(event.ctrl)
        shift = bool(event.shift)
        alt = bool(event.alt)

        if event.type == 'TIMER':
            self._refresh_static_hover(ui, ctrl, shift, alt)
            ui.tick()
            return {'RUNNING_MODAL'}

        # Track modifier / wheel mouse moves even outside View3D if currently capturing
        region, rv3d, xy = _find_view3d_region(context, event)

        # Refresh preview immediately when Shift/Ctrl/Alt is toggled while mouse is stationary.
        if event.type in ('LEFT_SHIFT', 'RIGHT_SHIFT', 'LEFT_CTRL', 'RIGHT_CTRL', 'LEFT_ALT', 'RIGHT_ALT'):
            new_ctrl = ctrl if event.type not in ('LEFT_CTRL', 'RIGHT_CTRL') else (event.value == 'PRESS')
            new_shift = shift if event.type not in ('LEFT_SHIFT', 'RIGHT_SHIFT') else (event.value == 'PRESS')
            new_alt = alt if event.type not in ('LEFT_ALT', 'RIGHT_ALT') else (event.value == 'PRESS')
            if region is not None and rv3d is not None and xy is not None:
                self._last_hover_target = (region, rv3d, xy)
            self._refresh_static_hover(ui, new_ctrl, new_shift, new_alt, force=True)
            return {'PASS_THROUGH'}

        # Always pass through pure navigation keys (Numpad / Space / Alt+MMB)
        if event.type.startswith('NUMPAD_') and event.type != 'NUMPAD_ENTER':
            return {'PASS_THROUGH'}

        # Handle radial wheel active state
        if ui._wheel_active:
            if event.type == 'MOUSEMOVE' and xy is not None:
                ui.wheel_track(xy)
                return {'RUNNING_MODAL'}
            if event.type == 'B' and event.value == 'RELEASE':
                ui.wheel_finish(commit=True, xy=xy)
                return {'RUNNING_MODAL'}
            if event.type in ('ESC', 'RIGHTMOUSE') and event.value == 'PRESS':
                ui.wheel_finish(commit=False)
                return {'RUNNING_MODAL'}
            return {'RUNNING_MODAL'}

        # Handle active drag capture (move / release / cancel with other button)
        if self._capture_btn is not None:
            view = self._capture_view
            if view is None:
                self._capture_btn = None
                return {'RUNNING_MODAL'}
            if xy is None:
                # Compute clamped region coordinates while dragging outside viewport edge
                xy = (float(event.mouse_x - view.region.x), float(event.mouse_y - view.region.y))
            if event.type == 'MOUSEMOVE':
                ui.pointer('move', view, xy)
                return {'RUNNING_MODAL'}
            if event.type in ('LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE') and event.value == 'PRESS':
                if event.type != self._capture_btn:
                    self._skip_release.add(event.type)
                    self._capture_btn = None
                    self._capture_view = None
                    ui.safe(ui.cancel_gesture)
                    return {'RUNNING_MODAL'}
            if event.type == self._capture_btn and event.value == 'RELEASE':
                self._capture_btn = None
                self._capture_view = None
                ui.pointer('release', view, xy)
                return {'RUNNING_MODAL'}
            if event.type == 'ESC' and event.value == 'PRESS':
                self._capture_btn = None
                self._capture_view = None
                ui.safe(ui.key, 'escape')
                return {'RUNNING_MODAL'}
            # Allow brush size keys while hovering
            return {'RUNNING_MODAL'}

        if event.type in self._skip_release and event.value == 'RELEASE':
            self._skip_release.discard(event.type)
            return {'RUNNING_MODAL'}

        # Keyboard events inside View3D (or while holding E/D/B)
        if event.type not in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE', 'LEFTMOUSE', 'RIGHTMOUSE',
                              'MIDDLEMOUSE', 'WHEELUPMOUSE', 'WHEELDOWNMOUSE'):
            action = _key_to_action(event)
            if action is not None and ui.accepts(action):
                is_release = (event.value == 'RELEASE')
                if is_release and action not in ('wheel', 'extend', 'extrude'):
                    return {'PASS_THROUGH'}
                if not is_release and event.is_repeat:
                    return {'RUNNING_MODAL'}
                if region is not None or action in ('escape', 'wheel', 'extend', 'extrude', 'undo', 'redo'):
                    # Fallback cursor position for B wheel if outside region
                    wxy = xy if xy is not None else (400.0, 300.0)
                    ui.dispatch(action, release=is_release, ctrl=ctrl, shift=shift, xy=wxy)
                    return {'RUNNING_MODAL'}
            return {'PASS_THROUGH'}

        # Outside 3D viewport window region -> pass through so N-panel / menus work normally!
        if region is None or rv3d is None or xy is None:
            if event.type == 'MOUSEMOVE':
                self._last_hover_target = None
                if ui.last_hover is not None:
                    ui.clear_hover()
            return {'PASS_THROUGH'}

        # Shift+Wheel resizes brush
        if event.type in ('WHEELUPMOUSE', 'WHEELDOWNMOUSE') and shift and not alt and ui.accepts('smaller'):
            ui.safe(ui.key, 'larger' if event.type == 'WHEELUPMOUSE' else 'smaller')
            return {'RUNNING_MODAL'}
        if event.type in ('WHEELUPMOUSE', 'WHEELDOWNMOUSE'):
            self._last_hover_target = (region, rv3d, xy)
            self._last_view_stamp = None  # Force hover refresh on next tick after zoom!
            return {'PASS_THROUGH'}

        view = View(region, rv3d, ui.sketch.surface)

        # Pure hover (fixed-interval ~60 Hz throttle inside ui.hover)
        if event.type in ('MOUSEMOVE', 'INBETWEEN_MOUSEMOVE'):
            self._last_hover_target = (region, rv3d, xy)
            self._last_mods = (ctrl, shift, alt)
            self._last_view_stamp = view.stamp()
            ui.hover(view, xy, ctrl, shift, alt)
            return {'PASS_THROUGH'}

        # Mouse button press
        if event.type in ('LEFTMOUSE', 'RIGHTMOUSE', 'MIDDLEMOUSE') and event.value == 'PRESS':
            # Normal Blender MMB viewport orbit / Shift+MMB pan passes through unless D is held!
            if event.type == 'MIDDLEMOUSE' and ui.held != 'extrude':
                return {'PASS_THROUGH'}
            # Alt+LMB/RMB viewport orbit when not hitting a guide to delete
            if alt and event.type == 'RIGHTMOUSE':
                return {'PASS_THROUGH'}
            if alt and event.type == 'LEFTMOUSE':
                from .interaction import pick
                if ui.active_tool or pick(ui.sketch, ui.preview, view, xy) == (None, None):
                    return {'PASS_THROUGH'}
            # Plain RMB when idle and no chain/continuation/active tool -> pass through for Blender context menu
            if (event.type == 'RIGHTMOUSE' and not ctrl and not shift and not alt
                    and not ui.active_tool and not ui.sketch.chain and not ui.sketch.continuation):
                return {'PASS_THROUGH'}

            now = time.monotonic()
            is_double = (
                event.type == self._last_click_btn
                and (now - self._last_click_time) <= _DBLCLICK_SEC
                and (xy[0] - self._last_click_xy[0]) ** 2 + (xy[1] - self._last_click_xy[1]) ** 2 <= 25.0
            )
            self._last_click_btn = event.type
            self._last_click_time = now
            self._last_click_xy = xy

            is_right = (event.type == 'RIGHTMOUSE')
            is_middle = (event.type == 'MIDDLEMOUSE')
            self._capture_btn = event.type
            self._capture_view = view
            ui.pointer('press', view, xy, ctrl, shift, alt, is_right, is_double, is_middle)
            return {'RUNNING_MODAL'}

        return {'PASS_THROUGH'}


class TOPOLINE_OT_load(bpy.types.Operator):
    bl_idname = 'topoline.load'
    bl_label = 'Load Model'

    def execute(self, context):
        ui = get_session()
        ui.safe(ui.load)
        ui.sync_props()
        return {'FINISHED'}


class TOPOLINE_OT_toggle(bpy.types.Operator):
    bl_idname = 'topoline.toggle'
    bl_label = 'Start / Stop Editing'

    def execute(self, context):
        ui = get_session()
        if ui.editing:
            ui.stop_editing()
            return {'FINISHED'}
        try:
            ui.start_editing()
        except Problem as exc:
            ui.log(*exc.args)
            self.report({'WARNING'}, ui.message(exc.args[0], exc.args[1:]))
            return {'CANCELLED'}
        except Exception as exc:
            ui.log('failed', type(exc).__name__)
            self.report({'ERROR'}, str(exc))
            return {'CANCELLED'}
        bpy.ops.topoline.modal('INVOKE_DEFAULT')
        return {'FINISHED'}


class TOPOLINE_OT_generate(bpy.types.Operator):
    bl_idname = 'topoline.generate'
    bl_label = 'Generate Mesh'

    def execute(self, context):
        ui = get_session()
        ui.safe(ui.generate)
        return {'FINISHED'}


class TOPOLINE_OT_undo(bpy.types.Operator):
    bl_idname = 'topoline.undo'
    bl_label = 'Undo'

    def execute(self, context):
        get_session().safe(get_session().travel, False)
        return {'FINISHED'}


class TOPOLINE_OT_redo(bpy.types.Operator):
    bl_idname = 'topoline.redo'
    bl_label = 'Redo'

    def execute(self, context):
        get_session().safe(get_session().travel, True)
        return {'FINISHED'}


class TOPOLINE_OT_brush(bpy.types.Operator):
    bl_idname = 'topoline.brush'
    bl_label = 'Choose Brush'
    tool: StringProperty()

    def execute(self, context):
        get_session().choose_brush(self.tool)
        return {'FINISHED'}


class TOPOLINE_OT_advanced(bpy.types.Operator):
    bl_idname = 'topoline.advanced'
    bl_label = 'Choose Advanced Tool'
    tool: StringProperty()

    def execute(self, context):
        get_session().choose_advanced(self.tool)
        return {'FINISHED'}


class TOPOLINE_OT_edit_commit(bpy.types.Operator):
    bl_idname = 'topoline.edit_commit'
    bl_label = 'Apply'

    def execute(self, context):
        get_session().safe(get_session().commit_edit)
        return {'FINISHED'}


class TOPOLINE_OT_edit_cancel(bpy.types.Operator):
    bl_idname = 'topoline.edit_cancel'
    bl_label = 'Cancel'

    def execute(self, context):
        get_session().safe(get_session().cancel_edit)
        return {'FINISHED'}


class TOPOLINE_OT_ring_commit(bpy.types.Operator):
    bl_idname = 'topoline.ring_commit'
    bl_label = 'Finish Ring'

    def execute(self, context):
        get_session().safe(get_session().commit_ring)
        return {'FINISHED'}


class TOPOLINE_OT_group_edit(bpy.types.Operator):
    bl_idname = 'topoline.group_edit'
    bl_label = 'Group Edit'
    action: StringProperty()  # open_a, open_b, confirm, clear_side, clear_all, cancel

    def execute(self, context):
        ui = get_session()
        a = self.action
        if a == 'open_a':
            ui.safe(ui.open_group_dialog, 'a')
        elif a == 'open_b':
            ui.safe(ui.open_group_dialog, 'b')
        elif a == 'confirm':
            ui.safe(ui.close_group_dialog, True)
        elif a == 'cancel':
            ui.safe(ui.close_group_dialog, False)
        elif a == 'clear_side' and ui.group_dialog is not None:
            ui.safe(ui.clear_group_side, ui.group_dialog.side)
        elif a == 'clear_all':
            ui.safe(ui.clear_edit_groups)
        ui.sync_props()
        return {'FINISHED'}


class TOPOLINE_OT_region_action(bpy.types.Operator):
    bl_idname = 'topoline.region_action'
    bl_label = 'Region Action'
    action: StringProperty()

    def execute(self, context):
        ui = get_session()
        ui.safe(ui.region_action, self.action)
        return {'FINISHED'}


class TOPOLINE_OT_mirror(bpy.types.Operator):
    bl_idname = 'topoline.mirror'
    bl_label = 'Mirror Regions'
    axis: EnumProperty(
        name='Axis',
        items=[('0', 'X', ''), ('1', 'Y', ''), ('2', 'Z', '')],
        default='0',
    )

    def invoke(self, context, event):
        return context.window_manager.invoke_props_dialog(self)

    def draw(self, context):
        layout = self.layout
        layout.label(text=_t('axis'))
        layout.row().prop(self, 'axis', expand=True)

    def execute(self, context):
        ui = get_session()
        ui.safe(ui.region_action, 'mirror', int(self.axis))
        return {'FINISHED'}


class TOPOLINE_OT_region_rule(bpy.types.Operator):
    bl_idname = 'topoline.region_rule'
    bl_label = 'Region Spacing'

    scope: EnumProperty(
        name='Action',
        items=lambda self, ctx: _enum_items('rule_scope', lambda: [
            ('0', _t('independent'), ''),
            ('1', _t('coordinate_rules'), ''),
        ]),
    )
    method: EnumProperty(
        name='Rule',
        items=lambda self, ctx: _enum_items('rule_method', lambda: [
            ('0', _t('auto_rule'), ''),
            ('1', _t('fixed'), ''),
            ('2', _t('equal'), ''),
        ]),
    )
    count: IntProperty(name='Segments', min=1, max=128, default=8)
    spacing: FloatProperty(name='Length', min=0.0001, max=1.0e8, default=1.0, precision=4)
    angle: FloatProperty(name='Angle', min=0.0, max=180.0, default=35.0, precision=1)
    mode: EnumProperty(
        name='Shared edge',
        items=lambda self, ctx: _enum_items('rule_mode', lambda: [
            ('0', _t('adaptive'), ''),
            ('1', _t('fixed_rim'), ''),
            ('2', _t('strict'), ''),
        ]),
    )
    rows: IntProperty(name='Transition rows (0=Auto)', min=0, max=128, default=0)

    def invoke(self, context, event):
        ui = get_session()
        if not ui.sketch:
            ui.log('select')
            return {'CANCELLED'}
        try:
            group = ui.sketch.chosen()
        except Problem as exc:
            ui.log(*exc.args)
            return {'CANCELLED'}
        self._original = clone(ui.sketch)
        self._source = ui.sketch
        self._multi = len(group) > 1
        choices = {rule for r in group for rule in r.rules}
        rule = (group[0].rules[0] if len(choices) == 1 else None) or paving.default(self._original.settings)
        self.scope = '0'
        self.method = str(rule_index(rule))
        self.count = int(rule.amount) if rule.fixed else int(ui.values[1])
        self.spacing = float(ui.values[2]) if rule.fixed else float(rule.amount)
        self.angle = float(rule.angle)
        self.mode = str(rule.mode)
        self.rows = int(rule.rows)
        return context.window_manager.invoke_props_dialog(self, width=340)

    def draw(self, context):
        layout = self.layout
        if self._multi:
            layout.prop(self, 'scope', text=_t('scope_rule'))
        custom = (self.scope == '0')
        col = layout.column()
        col.enabled = custom
        col.prop(self, 'method', text=_t('rule'))
        is_auto = (self.method == '0')
        if self.method != '2':
            col.prop(self, 'count', text=_t('segments'))
        else:
            col.prop(self, 'spacing', text=_t('length'))
        col.prop(self, 'angle', text=_t('angle'))
        sub = col.column()
        sub.enabled = custom and not is_auto
        sub.prop(self, 'mode', text=_t('seam_mode'))
        if not is_auto and self.mode == str(paving.AUTO):
            sub.prop(self, 'rows', text=_t('rows_rule'))

    def execute(self, context):
        ui = get_session()
        try:
            if (ui.sketch is not self._source or not same(ui.sketch, self._original)
                    or not ui.sketch.surface.valid()):
                raise Problem('conflict')
            before = ui.frame()
            s = clone(self._original)
            kind = int(self.method)
            is_auto = (kind == 0)
            fixed = (kind != 2)
            amount = self.count if fixed else self.spacing
            mode = paving.FIXED_RIM if is_auto else int(self.mode)
            rows = int(self.rows) if (not is_auto and mode == paving.AUTO) else 0
            rule = paving.Rule(amount, fixed, float(self.angle), mode, rows)
            s.set_rules(rule, coordinate=(self.scope == '1' and self._multi))
            ui.sketch.__dict__.update(s.__dict__)
            ui.preview = Preview(ui.sketch)
            if not ui.remember(before):
                return {'CANCELLED'}
            ui.refresh()
            ui.log('done', 'region_rule', ', '.join(r.key for r in ui.sketch.chosen()))
            return {'FINISHED'}
        except Problem as exc:
            ui.log(*exc.args)
            self.report({'WARNING'}, ui.message(exc.args[0], exc.args[1:]))
            return {'CANCELLED'}


class TOPOLINE_OT_export(bpy.types.Operator, ExportHelper):
    bl_idname = 'topoline.export_sketch'
    bl_label = 'Export Sketch'
    filename_ext = '.topoline'
    filter_glob: StringProperty(default='*.topoline', options={'HIDDEN'})

    def execute(self, context):
        ui = get_session()
        try:
            ui.save_file(self.filepath)
            return {'FINISHED'}
        except Problem as exc:
            ui.log(*exc.args)
            self.report({'WARNING'}, ui.message(exc.args[0], exc.args[1:]))
            return {'CANCELLED'}


class TOPOLINE_OT_import(bpy.types.Operator, ImportHelper):
    bl_idname = 'topoline.import_sketch'
    bl_label = 'Import Sketch'
    filename_ext = '.topoline'
    filter_glob: StringProperty(default='*.topoline', options={'HIDDEN'})

    def execute(self, context):
        ui = get_session()
        try:
            ui.open_file(self.filepath)
            return {'FINISHED'}
        except Problem as exc:
            ui.log(*exc.args)
            self.report({'WARNING'}, ui.message(exc.args[0], exc.args[1:]))
            return {'CANCELLED'}


BLENDER_VERSION = 'v1.3.2'


class TOPOLINE_PT_main(bpy.types.Panel):
    bl_label = 'TopoLine ' + BLENDER_VERSION
    bl_idname = 'TOPOLINE_PT_main'
    bl_space_type = 'VIEW_3D'
    bl_region_type = 'UI'
    bl_category = 'TopoLine'

    def draw(self, context):
        layout = self.layout
        props = context.scene.topoline_props
        ui = get_session()

        # Header row: Undo / Redo / Language
        row = layout.row(align=True)
        sub = row.row(align=True)
        sub.enabled = bool(ui.history.past)
        sub.operator('topoline.undo', text='', icon='LOOP_BACK')
        sub = row.row(align=True)
        sub.enabled = bool(ui.history.future)
        sub.operator('topoline.redo', text='', icon='LOOP_FORWARDS')
        row.prop(props, 'lang', text='')

        # Model row: Load / Start or Stop editing
        model_name = ui.sketch.surface.name if ui.sketch else ui.t('none')
        layout.label(text=model_name, icon='MESH_DATA')
        row = layout.row(align=True)
        row.operator('topoline.load', text=ui.t('load'),
                     depress=bool(ui.sketch and ui.sketch.surface.valid()))
        row.operator('topoline.toggle', text=ui.t('stop' if ui.editing else 'start'),
                     depress=bool(ui.editing))

        # Status box
        box = layout.box()
        box.label(text=ui.status_text or ui.t('status_no_model'))

        # Tab bar
        layout.row(align=True).prop(props, 'tab', expand=True)
        tab = int(props.tab)

        if tab == GUIDES:
            col = layout.column(align=True)
            col.prop(props, 'rule', text=ui.t('default_rule'))
            if props.rule != '2':
                col.prop(props, 'count', text=ui.t('segments'))
            else:
                col.prop(props, 'spacing', text=ui.t('length'))
            col.prop(props, 'angle', text=ui.t('angle'))

        elif tab == BRUSHES:
            grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
            for tool in BRUSH_TOOLS:
                op = grid.operator('topoline.brush', text=ui.t(tool), depress=(ui.tool == tool))
                op.tool = tool
            box = layout.box()
            box.label(text=ui.t(ui.tool + '_hint'))
            if ui.tool == 'vertex':
                box.prop(props, 'vertex_step', text=ui.t('vertex_step'))
                row = box.row(align=True)
                row.prop(props, 'snap_nodes', text=ui.t('snap_nodes'))
                row.prop(props, 'snap_edges', text=ui.t('snap_edges'))
                box.prop(props, 'fill', text=ui.t('fill'))
            else:
                box.prop(props, ui.tool + '_radius', text=ui.t('size'))
                box.prop(props, ui.tool + '_strength', text=ui.t('strength'))
                if ui.tool == 'density':
                    box.prop(props, 'density_dir', text=ui.t('direction'))
                elif ui.tool == 'push':
                    box.prop(props, 'push_dir', text=ui.t('direction'))

        elif tab == AREAS:
            layout.template_list(
                'TOPOLINE_UL_regions', '', props, 'regions',
                props, 'active_region_index', rows=5,
            )
            selected = [r for r in ui.sketch.regions.values() if r.key in ui.sketch.selected] if ui.sketch else []
            has_locked = any(r.locked for r in selected)
            row = layout.row()
            row.enabled = bool(selected) and not has_locked
            row.operator('topoline.region_rule', text=ui.t('region_rule'))
            row = layout.row(align=True)
            row.operator('topoline.mirror', text=ui.t('mirror'))
            op = row.operator('topoline.region_action', text=ui.t('remove'))
            op.action = 'remove'
            row = layout.row(align=True)
            op = row.operator('topoline.region_action', text=ui.t('merge'))
            op.action = 'merge'
            op = row.operator('topoline.region_action', text=ui.t('rebuild'))
            op.action = 'rebuild'

        elif tab == ADVANCED:
            grid = layout.grid_flow(row_major=True, columns=3, even_columns=True, align=True)
            for tool in advanced.TOOLS:
                op = grid.operator('topoline.advanced', text=ui.t(tool), depress=(ui.advanced_tool == tool))
                op.tool = tool
            box = layout.box()
            box.label(text=ui.t(ui.advanced_tool + '_hint'))
            at = ui.advanced_tool
            if at == 'extend':
                box.prop(props, 'turn_limit', text=ui.t('turn_limit'))
                box.prop(props, 'join_radius', text=ui.t('join_radius'))
                box.prop(props, 'extend_fill', text=ui.t('fill'))
            elif at == 'extrude':
                box.prop(props, 'copy_rows', text=ui.t('copy_rows'))
                box.prop(props, 'axis_snap', text=ui.t('axis_snap'))
            elif at == 'section':
                box.prop(props, 'ring_method', text=ui.t('search'))
                box.prop(props, 'loop_count', text=ui.t('loop_count'))
                box.prop(props, 'ring_rows', text=ui.t('copy_rows'))
                sub = box.row()
                sub.enabled = (int(props.ring_method) in (0, 2, 3, 4))
                sub.prop(props, 'ring_mirror', text=ui.t('ring_mirror'))
                if ui.ring_status_text:
                    box.label(text=ui.ring_status_text)
                box.operator('topoline.ring_commit', text=ui.t('ring_finish'))
            elif at == 'join_weld':
                box.prop(props, 'weld_where', text=ui.t('weld_where'))
                box.prop(props, 'weld_limit', text=ui.t('weld_limit'))
                box.prop(props, 'weld_merge', text=ui.t('weld_merge'))
            elif at == 'bridge':
                box.prop(props, 'bridge_rule', text=ui.t('rule'))
                if props.bridge_rule == '2':
                    box.prop(props, 'bridge_rows', text=ui.t('copy_rows'))
                else:
                    box.prop(props, 'bridge_size', text=ui.t('length'))
                box.prop(props, 'bridge_mode', text=ui.t('unequal'))
                box.prop(props, 'bridge_merge', text=ui.t('bridge_merge'))
            elif at == 'auto_relax':
                box.prop(props, 'relax_degree', text=ui.t('degree'))
                box.prop(props, 'hold_border', text=ui.t('hold_border'))
                box.prop(props, 'hold_crease', text=ui.t('hold_crease'))
                box.prop(props, 'hold_seam', text=ui.t('hold_seam'))

            if at in advanced.EDIT_TOOLS:
                if at != 'auto_relax':
                    row = box.row(align=True)
                    op = row.operator('topoline.group_edit', text=ui.t('set_a'),
                                      depress=(ui.group_dialog is not None and ui.group_dialog.side == 'a'))
                    op.action = 'open_a'
                    op = row.operator('topoline.group_edit', text=ui.t('set_b'),
                                      depress=(ui.group_dialog is not None and ui.group_dialog.side == 'b'))
                    op.action = 'open_b'
                    op = row.operator('topoline.group_edit', text=ui.t('clear_groups'))
                    op.action = 'clear_all'

                    if ui.group_dialog is not None:
                        gb = box.box()
                        gb.label(text=ui.t('group_title_' + ui.group_dialog.side))
                        gb.label(text=ui.group_dialog.summary)
                        for line in ui.group_dialog.lines[:12]:
                            gb.label(text=line)
                        if len(ui.group_dialog.lines) > 12:
                            gb.label(text='…')
                        gb.label(text=ui.group_dialog.note)
                        gr = gb.row(align=True)
                        s = gr.row(align=True)
                        s.enabled = ui.group_dialog.can_confirm
                        op = s.operator('topoline.group_edit', text=ui.t('group_confirm'))
                        op.action = 'confirm'
                        op = gr.operator('topoline.group_edit', text=ui.t('group_clear'))
                        op.action = 'clear_side'
                        op = gr.operator('topoline.group_edit', text=ui.t('cancel'))
                        op.action = 'cancel'

                    row = box.row(align=True)
                    row.prop(props, 'flip_pair', text=ui.t('flip_pair'))
                    row.prop(props, 'pair_shift', text=ui.t('pair_shift'))

                if ui.edit_status.text():
                    box.label(text=ui.edit_status.text())
                row = box.row(align=True)
                s = row.row(align=True)
                s.enabled = ui.apply_edit.isEnabled()
                s.operator('topoline.edit_commit', text=ui.t('apply_' + at))
                row.operator('topoline.edit_cancel', text=ui.t('cancel'))

        elif tab == 4:  # KEYS
            col = layout.column(align=True)
            for gesture, action, _scope in KEYS:
                row = col.row()
                split = row.split(factor=0.38)
                split.label(text=gesture[ui.lang])
                split.label(text=action[ui.lang])

        elif tab == FILES:
            col = layout.column(align=True)
            col.operator('topoline.export_sketch', text=ui.t('save_sketch'), icon='EXPORT')
            col.label(text=ui.t('save_sketch_hint'))
            col.separator()
            col.operator('topoline.import_sketch', text=ui.t('open_sketch'), icon='IMPORT')
            col.label(text=ui.t('open_sketch_hint'))

        elif tab == SETTINGS:
            col = layout.column(align=True)
            col.prop(props, 'through', text=ui.t('through'))
            col.prop(props, 'render_faces', text=ui.t('render_faces'))
            col.prop(props, 'confirm_adaptive', text=ui.t('confirm_adaptive'))
            col.prop(props, 'confirm_weld_snap', text=ui.t('confirm_weld_snap'))
            col.prop(props, 'loop_angle', text=ui.t('loop_angle'))

        # Generate button + recent logs
        layout.separator()
        row = layout.row()
        row.scale_y = 1.3
        row.operator('topoline.generate', text=ui.t('generate'), icon='MOD_REMESH')
        log_box = layout.box()
        for line in ui.last_logs(4):
            log_box.label(text=line)


_CLASSES = (
    TopoLineRegionItem,
    TopoLineProps,
    TOPOLINE_UL_regions,
    TOPOLINE_OT_modal,
    TOPOLINE_OT_load,
    TOPOLINE_OT_toggle,
    TOPOLINE_OT_generate,
    TOPOLINE_OT_undo,
    TOPOLINE_OT_redo,
    TOPOLINE_OT_brush,
    TOPOLINE_OT_advanced,
    TOPOLINE_OT_edit_commit,
    TOPOLINE_OT_edit_cancel,
    TOPOLINE_OT_ring_commit,
    TOPOLINE_OT_group_edit,
    TOPOLINE_OT_region_action,
    TOPOLINE_OT_mirror,
    TOPOLINE_OT_region_rule,
    TOPOLINE_OT_export,
    TOPOLINE_OT_import,
    TOPOLINE_PT_main,
)


def register():
    from . import blender_creases
    blender_creases.install()
    for cls in _CLASSES:
        bpy.utils.register_class(cls)
    bpy.types.Scene.topoline_props = bpy.props.PointerProperty(type=TopoLineProps)
    ui = get_session()
    if getattr(bpy.context, 'scene', None) is not None:
        ui.sync_props(bpy.context.scene.topoline_props)
    _reveal_panel()


def unregister():
    _reset_session()
    if hasattr(bpy.types.Scene, 'topoline_props'):
        del bpy.types.Scene.topoline_props
    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
