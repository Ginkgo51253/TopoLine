# -*- coding: utf-8 -*-
"""Blender 3.6 - 5.3+ host adapter: BVH surface snapshot, View3D projection, GPU overlay."""
import math
import sys
import bpy
import bmesh
import gpu
from gpu_extras.batch import batch_for_shader
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from bpy_extras import view3d_utils
import blf

from .geometry import Problem, add, mul, sub, length
from .interaction import Tiles, style, PINK, WHITE

try:
    import ctypes
except ImportError:
    ctypes = None


def _xyz(v):
    return float(v[0]), float(v[1]), float(v[2])


def _srgb_to_linear(rgb, alpha=1.0):
    return (
        (rgb[0] / 255.0) ** 2.2,
        (rgb[1] / 255.0) ** 2.2,
        (rgb[2] / 255.0) ** 2.2,
        float(alpha),
    )


def _get_shader(name):
    try:
        return gpu.shader.from_builtin(name)
    except Exception:
        return None


def _active_mesh_object():
    context = bpy.context
    selected = [o for o in context.selected_objects if o]
    if not selected:
        raise Problem('missing')
    if len(selected) != 1:
        raise Problem('many')
    obj = selected[0]
    if obj.type != 'MESH' or obj.data is None:
        raise Problem('mesh')
    if obj.library is not None or obj.override_library is not None:
        raise Problem('editable')
    if len(obj.modifiers) > 0:
        raise Problem('editable')
    if obj.mode != 'OBJECT':
        raise Problem('editable')
    return obj


class Surface(object):
    preview_density = 128

    def __init__(self, obj=None):
        if obj is None:
            obj = _active_mesh_object()
        self.node = obj
        self.name = obj.name
        # Keep Blender world units directly (matching Max system units behavior).
        self.unit_scale = 1.0
        self._matrix_world = tuple(tuple(float(x) for x in row) for row in obj.matrix_world)
        self._mesh_counts = (len(obj.data.vertices), len(obj.data.polygons))
        bm = bmesh.new()
        try:
            bm.from_mesh(obj.data)
            if not bm.faces:
                raise Problem('invalid')
            bm.transform(obj.matrix_world)
            bm.normal_update()
            bmesh.ops.triangulate(bm, faces=bm.faces[:])
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            bm.normal_update()
            self._points = [_xyz(v.co) for v in bm.verts]
            self._faces = [tuple(v.index for v in f.verts) for f in bm.faces]
            self._normals = [_xyz(f.normal) for f in bm.faces]
            xs = [p[0] for p in self._points]
            ys = [p[1] for p in self._points]
            zs = [p[2] for p in self._points]
            lo = (min(xs), min(ys), min(zs))
            hi = (max(xs), max(ys), max(zs))
            self.center = tuple((a + b) * 0.5 for a, b in zip(lo, hi))
            self.size = max(hi[0] - lo[0], hi[1] - lo[1], hi[2] - lo[2])
            if not self.size > 0:
                raise Problem('invalid')
            self._bvh = BVHTree.FromBMesh(bm)
        finally:
            bm.free()

    def valid(self):
        obj = self.node
        if obj is None:
            return False
        try:
            return obj.name in bpy.data.objects and bpy.data.objects[obj.name] is obj and obj.type == 'MESH'
        except ReferenceError:
            return False

    def transform_changed(self):
        obj = self.node
        if not self.valid():
            return True
        try:
            for r0, r1 in zip(self._matrix_world, obj.matrix_world):
                for a, b in zip(r0, r1):
                    if abs(a - float(b)) > 1.0e-5:
                        return True
            if (len(obj.data.vertices), len(obj.data.polygons)) != self._mesh_counts:
                return True
        except Exception:
            return True
        return False

    def triangles(self):
        return list(self._points), list(self._faces)

    def _nearest(self, p):
        if not all(abs(v) < 1.0e30 for v in p):
            raise Problem('project')
        loc, norm, index, dist = self._bvh.find_nearest(Vector(p))
        if loc is None or index is None:
            raise Problem('project')
        return loc, norm, index

    def closest(self, p):
        loc, _, _ = self._nearest(p)
        return _xyz(loc)

    def normal(self, p):
        _, norm, index = self._nearest(p)
        if 0 <= index < len(self._normals):
            return self._normals[index]
        return _xyz(norm)

    def ray(self, origin, direction):
        o = Vector(origin)
        d = Vector(direction)
        if d.length_squared <= 1.0e-24:
            return None
        d.normalize()
        loc, _, index, dist = self._bvh.ray_cast(o, d)
        if loc is not None and index is not None and dist is not None and dist >= 0:
            pt = _xyz(loc)
            if all(abs(v) < 1.0e30 for v in pt):
                return pt
        # Check back-facing hits by ray-casting with flipped triangle order fallback.
        return None


class View(object):
    def __init__(self, region, rv3d, surface):
        self.region = region
        self.rv3d = rv3d
        self.surface = surface

    def stamp(self):
        return (
            self.region.width,
            self.region.height,
            tuple(tuple(row) for row in self.rv3d.view_matrix),
            tuple(tuple(row) for row in self.rv3d.perspective_matrix),
        )

    def ray(self, xy):
        coord = (float(xy[0]), float(xy[1]))
        origin = view3d_utils.region_2d_to_origin_3d(self.region, self.rv3d, coord)
        direction = view3d_utils.region_2d_to_vector_3d(self.region, self.rv3d, coord)
        return _xyz(origin), _xyz(direction)

    def project(self, p):
        pos = view3d_utils.location_3d_to_region_2d(self.region, self.rv3d, Vector(p))
        if pos is not None:
            return float(pos.x), float(pos.y)
        return None

    def hit(self, xy):
        origin, direction = self.ray(xy)
        return self.surface.ray(origin, direction)

    def visible(self, p):
        xy = self.project(p)
        if not xy:
            return False
        origin, direction = self.ray(xy)
        delta = sub(p, origin)
        if delta[0] * direction[0] + delta[1] * direction[1] + delta[2] * direction[2] <= 0:
            return False
        dist = length(delta)
        if dist <= 1.0e-12:
            return True
        nearest = self.surface.ray(origin, delta)
        if nearest is None:
            return True
        return length(sub(nearest, origin)) + self.surface.size * 1.0e-4 >= dist


class Output(object):
    def __init__(self, vertices, faces):
        mesh = bpy.data.meshes.new('TopoMesh')
        mesh.from_pydata([tuple(v) for v in vertices], [], [tuple(f) for f in faces])
        mesh.update()
        obj = bpy.data.objects.new('TopoMesh', mesh)
        col = bpy.context.collection or bpy.context.scene.collection
        col.objects.link(obj)
        self.obj = obj
        self.mesh = mesh
        self.collection = col
        self.name = obj.name

    def undo(self):
        try:
            if self.obj and self.obj.name in bpy.data.objects:
                self.collection.objects.unlink(self.obj)
        except Exception:
            pass

    def redo(self):
        try:
            if self.obj and self.obj.name not in self.collection.objects:
                self.collection.objects.link(self.obj)
        except Exception:
            pass


def _find_font_id():
    return 0


def _draw_2d_rect(shader, x0, y0, x1, y1, color):
    verts = [(x0, y0), (x1, y0), (x1, y1), (x0, y1)]
    batch = batch_for_shader(shader, 'TRIS', {'pos': verts}, indices=[(0, 1, 2), (0, 2, 3)])
    shader.bind()
    shader.uniform_float('color', color)
    batch.draw(shader)


def _draw_2d_rect_outline(shader, x0, y0, x1, y1, color):
    verts = [(x0, y0), (x1, y0), (x1, y0), (x1, y1), (x1, y1), (x0, y1), (x0, y1), (x0, y0)]
    batch = batch_for_shader(shader, 'LINES', {'pos': verts})
    shader.bind()
    shader.uniform_float('color', color)
    batch.draw(shader)


def _draw_2d_circle_fan(shader, cx, cy, r_in, r_out, a0, a1, color, steps=20):
    verts = []
    indices = []
    for i in range(steps + 1):
        t = a0 + (a1 - a0) * (i / float(steps))
        sx, sy = math.sin(t), math.cos(t)
        verts.append((cx + r_in * sx, cy + r_in * sy))
        verts.append((cx + r_out * sx, cy + r_out * sy))
    for i in range(steps):
        k = i * 2
        indices.append((k, k + 1, k + 3))
        indices.append((k, k + 3, k + 2))
    batch = batch_for_shader(shader, 'TRIS', {'pos': verts}, indices=indices)
    shader.bind()
    shader.uniform_float('color', color)
    batch.draw(shader)


def _draw_2d_disc(shader, cx, cy, r, color, steps=28):
    verts = [(cx, cy)]
    indices = []
    for i in range(steps + 1):
        t = 2.0 * math.pi * i / float(steps)
        verts.append((cx + r * math.sin(t), cy + r * math.cos(t)))
    for i in range(1, steps + 1):
        indices.append((0, i, i + 1))
    batch = batch_for_shader(shader, 'TRIS', {'pos': verts}, indices=indices)
    shader.bind()
    shader.uniform_float('color', color)
    batch.draw(shader)


def _draw_text(font_id, x, y, size, text, color=(1.0, 1.0, 1.0, 1.0)):
    blf.size(font_id, int(size))
    blf.color(font_id, color[0], color[1], color[2], color[3])
    blf.position(font_id, float(x), float(y), 0.0)
    blf.draw(font_id, text)


def _text_dim(font_id, size, text):
    blf.size(font_id, int(size))
    return blf.dimensions(font_id, text)


class Host(object):
    settings_name = 'Blender'
    face_selection_fill = True
    overlay = True

    def __init__(self):
        self.ui = None
        self.batches = []
        self.cache = {}
        self.box_rect = None
        self.wheel_state = None
        self.tip_state = None
        self.minus_pos = None
        self.banner_text = None
        self._handle_3d = None
        self._handle_2d = None
        self._shader_uniform = None
        self._shader_polyline = None
        self._shader_point = None

    def read(self):
        return Surface()

    def create(self, vertices, faces):
        return Output(vertices, faces)

    def begin(self, ui):
        self.ui = ui
        self.batches = []
        self.cache = {}
        self.box_rect = None
        self.wheel_state = None
        self.tip_state = None
        self.minus_pos = None
        self.install_handlers()
        self.tag_redraw()

    def end(self):
        self.remove_handlers()
        self.batches = []
        self.cache = {}
        self.box_rect = None
        self.wheel_state = None
        self.tip_state = None
        self.minus_pos = None
        self.banner_text = None
        self.ui = None
        self.tag_redraw()

    def install_handlers(self):
        self.remove_handlers()
        self._handle_3d = bpy.types.SpaceView3D.draw_handler_add(
            self._draw_3d, (), 'WINDOW', 'POST_VIEW'
        )
        self._handle_2d = bpy.types.SpaceView3D.draw_handler_add(
            self._draw_2d, (), 'WINDOW', 'POST_PIXEL'
        )

    def remove_handlers(self):
        if self._handle_3d is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._handle_3d, 'WINDOW')
            except Exception:
                pass
            self._handle_3d = None
        if self._handle_2d is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._handle_2d, 'WINDOW')
            except Exception:
                pass
            self._handle_2d = None

    def tag_redraw(self, force=False):
        try:
            wm = bpy.context.window_manager
            if wm:
                for win in wm.windows:
                    screen = win.screen
                    if not screen:
                        continue
                    for area in screen.areas:
                        if area.type == 'VIEW_3D':
                            area.tag_redraw()
            if force and not bpy.app.background:
                bpy.ops.wm.redraw_timer(type='DRAW_WIN_SWAP', iterations=1)
        except Exception:
            pass

    def draw(self, groups):
        if not self.ui or not self.ui.sketch:
            self.batches = []
            self.cache = {}
            self.tag_redraw()
            return
        surface = self.ui.sketch.surface
        batches = []
        cache = {}
        for group in groups:
            color, paths, dots = group
            dot_r, line_w = style(group)
            tiles = isinstance(paths, Tiles)
            alpha = getattr(paths, 'alpha', 0.82) if tiles else 1.0
            rgba = _srgb_to_linear(color, alpha)
            if paths:
                old = self.cache.get(id(paths))
                if old and old[0] is paths:
                    verts = old[1]
                else:
                    offset = surface.size * (0.00085 if tiles else 0.0014)
                    lifted = {}
                    verts = []
                    for line in paths:
                        if tiles:
                            for p in line:
                                if p not in lifted:
                                    n = surface.normal(p)
                                    lifted[p] = add(p, mul(n, offset))
                                verts.append(lifted[p])
                        else:
                            for a, b in zip(line, line[1:]):
                                for p in (a, b):
                                    if p not in lifted:
                                        n = surface.normal(p)
                                        lifted[p] = add(p, mul(n, offset))
                                    verts.append(lifted[p])
                cache[id(paths)] = (paths, verts)
                if verts:
                    batches.append(('tris' if tiles else 'lines', rgba, verts, float(line_w)))
            if dots:
                offset = surface.size * 0.0020
                dverts = []
                for p in dots:
                    try:
                        n = surface.normal(p)
                        dverts.append(add(p, mul(n, offset)))
                    except Exception:
                        dverts.append(p)
                if dverts:
                    batches.append(('points', rgba, dverts, float(dot_r)))
        self.batches = batches
        self.cache = cache
        self.tag_redraw()

    def _ensure_shaders(self):
        if self._shader_uniform is None:
            self._shader_uniform = _get_shader('UNIFORM_COLOR')
        if self._shader_polyline is None:
            self._shader_polyline = _get_shader('POLYLINE_UNIFORM_COLOR')
        if self._shader_point is None:
            self._shader_point = _get_shader('POINT_UNIFORM_COLOR')

    def _draw_3d(self):
        if not self.batches:
            return
        self._ensure_shaders()
        shader_u = self._shader_uniform
        if shader_u is None:
            return
        shader_line = self._shader_polyline
        shader_pt = self._shader_point
        region = bpy.context.region
        viewport = (region.width, region.height) if region else (1, 1)

        prev_blend = gpu.state.blend_get()
        prev_depth = gpu.state.depth_test_get()
        prev_mask = gpu.state.depth_mask_get()
        try:
            gpu.state.blend_set('ALPHA')
            gpu.state.depth_test_set('LESS_EQUAL')
            # Pass 1: filled tiles
            gpu.state.depth_mask_set(False)
            for kind, rgba, verts, size in self.batches:
                if kind == 'tris':
                    batch = batch_for_shader(shader_u, 'TRIS', {'pos': verts})
                    shader_u.bind()
                    shader_u.uniform_float('color', rgba)
                    batch.draw(shader_u)
            # Pass 2: lines
            for kind, rgba, verts, size in self.batches:
                if kind == 'lines':
                    w = max(1.0, float(size))
                    if shader_line is not None:
                        batch = batch_for_shader(shader_line, 'LINES', {'pos': verts})
                        shader_line.bind()
                        shader_line.uniform_float('viewportSize', viewport)
                        shader_line.uniform_float('lineWidth', w)
                        shader_line.uniform_float('color', rgba)
                        batch.draw(shader_line)
                    else:
                        gpu.state.line_width_set(w)
                        batch = batch_for_shader(shader_u, 'LINES', {'pos': verts})
                        shader_u.bind()
                        shader_u.uniform_float('color', rgba)
                        batch.draw(shader_u)
            # Pass 3: dots
            for kind, rgba, verts, size in self.batches:
                if kind == 'points':
                    ps = max(3.0, float(size) * 2.0)
                    if shader_pt is not None:
                        gpu.state.point_size_set(ps)
                        batch = batch_for_shader(shader_pt, 'POINTS', {'pos': verts})
                        shader_pt.bind()
                        shader_pt.uniform_float('color', rgba)
                        batch.draw(shader_pt)
                    else:
                        gpu.state.point_size_set(ps)
                        batch = batch_for_shader(shader_u, 'POINTS', {'pos': verts})
                        shader_u.bind()
                        shader_u.uniform_float('color', rgba)
                        batch.draw(shader_u)
        except Exception:
            pass
        finally:
            gpu.state.depth_mask_set(prev_mask)
            gpu.state.depth_test_set(prev_depth)
            gpu.state.blend_set(prev_blend)

    def _draw_2d(self):
        self._ensure_shaders()
        shader = self._shader_uniform
        if shader is None:
            return
        region = bpy.context.region
        if region is None:
            return
        font_id = _find_font_id()
        prev_blend = gpu.state.blend_get()
        prev_depth = gpu.state.depth_test_get()
        try:
            gpu.state.blend_set('ALPHA')
            gpu.state.depth_test_set('NONE')

            # 1. Marquee box select
            if self.box_rect is not None:
                (ax, ay), (bx, by) = self.box_rect
                x0, x1 = min(ax, bx), max(ax, bx)
                y0, y1 = min(ay, by), max(ay, by)
                _draw_2d_rect(shader, x0, y0, x1, y1, (0.38, 0.84, 0.74, 0.14))
                _draw_2d_rect_outline(shader, x0, y0, x1, y1, (0.38, 0.84, 0.74, 0.90))

            # 2. Alt delete minus badge
            if self.minus_pos is not None:
                mx, my = self.minus_pos
                _draw_2d_disc(shader, mx + 12, my - 12, 9, (0.12, 0.13, 0.16, 0.92), steps=20)
                _draw_2d_rect(shader, mx + 7, my - 13.5, mx + 17, my - 10.5, (1.0, 0.56, 0.72, 1.0))

            # 3. Brush tooltip next to cursor
            if self.tip_state is not None:
                tx, ty, text = self.tip_state
                tw, th = _text_dim(font_id, 13, text)
                bx = tx + 18
                by = ty - 28
                if bx + tw + 12 > region.width:
                    bx = max(8, tx - tw - 22)
                if by < 8:
                    by = ty + 18
                _draw_2d_rect(shader, bx, by, bx + tw + 12, by + th + 10, (0.04, 0.05, 0.07, 0.88))
                _draw_2d_rect_outline(shader, bx, by, bx + tw + 12, by + th + 10, (0.35, 0.41, 0.50, 0.95))
                _draw_text(font_id, bx + 6, by + 5, 13, text, (0.95, 0.97, 1.0, 1.0))

            # 4. B radial brush wheel
            if self.wheel_state is not None:
                cx, cy, hot_index, labels, current_label = self.wheel_state
                r_in, r_out = 45.0, 131.0
                for i in range(5):
                    a_center = 2.0 * math.pi * i / 5.0
                    a0 = a_center - math.pi / 5.0 + 0.025
                    a1 = a_center + math.pi / 5.0 - 0.025
                    hot = (i == hot_index)
                    if i < 3:
                        fill = _srgb_to_linear((132, 205, 255), 0.95) if hot else _srgb_to_linear((36, 56, 78), 0.90)
                        txt_col = (0.06, 0.11, 0.16, 1.0) if hot else (0.52, 0.80, 1.0, 1.0)
                    else:
                        fill = _srgb_to_linear((255, 182, 106), 0.95) if hot else _srgb_to_linear((73, 55, 37), 0.90)
                        txt_col = (0.14, 0.08, 0.04, 1.0) if hot else (1.0, 0.71, 0.42, 1.0)
                    _draw_2d_circle_fan(shader, cx, cy, r_in, r_out, a0, a1, fill, steps=22)
                    lx = cx + 88.0 * math.sin(a_center)
                    ly = cy + 88.0 * math.cos(a_center)
                    num_txt = str(i + 1)
                    lbl_txt = labels[i]
                    nw, nh = _text_dim(font_id, 13, num_txt)
                    lw, lh = _text_dim(font_id, 13, lbl_txt)
                    _draw_text(font_id, lx - nw * 0.5, ly + 3, 13, num_txt, txt_col)
                    _draw_text(font_id, lx - lw * 0.5, ly - lh - 2, 13, lbl_txt, txt_col)
                _draw_2d_disc(shader, cx, cy, r_in - 2, _srgb_to_linear((34, 38, 46), 0.95), steps=32)
                bw, bh = _text_dim(font_id, 13, 'B')
                cw, ch = _text_dim(font_id, 12, current_label)
                _draw_text(font_id, cx - bw * 0.5, cy + 4, 13, 'B', (1.0, 1.0, 1.0, 1.0))
                _draw_text(font_id, cx - cw * 0.5, cy - ch - 3, 12, current_label, (0.90, 0.94, 1.0, 1.0))

            # 5. Subtle bottom viewport status hint bar
            if self.banner_text:
                lines = [ln for ln in self.banner_text.split('\n') if ln]
                if lines:
                    pad_x, pad_y = 12, 8
                    max_w = 0
                    total_h = 0
                    dims = []
                    for ln in lines:
                        w, h = _text_dim(font_id, 13, ln)
                        dims.append((w, h))
                        max_w = max(max_w, w)
                        total_h += h + 5
                    total_h += pad_y * 2 - 5
                    box_w = max_w + pad_x * 2
                    x0 = max(12, (region.width - box_w) * 0.5)
                    y0 = 18
                    _draw_2d_rect(shader, x0, y0, x0 + box_w, y0 + total_h, (0.04, 0.05, 0.07, 0.80))
                    _draw_2d_rect_outline(shader, x0, y0, x0 + box_w, y0 + total_h, (0.30, 0.35, 0.42, 0.85))
                    cy_line = y0 + total_h - pad_y
                    for idx, (ln, (w, h)) in enumerate(zip(lines, dims)):
                        cy_line -= h
                        col = (0.95, 0.79, 0.30, 1.0) if idx == 0 else (0.78, 0.83, 0.90, 1.0)
                        _draw_text(font_id, x0 + (box_w - w) * 0.5, cy_line, 13, ln, col)
                        cy_line -= 5
        except Exception:
            pass
        finally:
            gpu.state.depth_test_set(prev_depth)
            gpu.state.blend_set(prev_blend)


def confirm_dialog(title, message, detail=''):
    """Synchronous Yes/No confirmation matching Gesture's blocking contract."""
    full_text = message if not detail else (message + '\n\n' + detail)
    if sys.platform == 'win32' and ctypes is not None:
        MB_YESNO = 0x00000004
        MB_ICONQUESTION = 0x00000020
        MB_DEFBUTTON2 = 0x00000100
        MB_TOPMOST = 0x00040000
        IDYES = 6
        hwnd = 0
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetActiveWindow() or 0
            ret = user32.MessageBoxW(
                hwnd,
                str(full_text),
                str(title),
                MB_YESNO | MB_ICONQUESTION | MB_DEFBUTTON2 | MB_TOPMOST,
            )
            return ret == IDYES
        except Exception:
            return False
    return False


def alert_dialog(title, message):
    """Synchronous OK warning dialog."""
    if sys.platform == 'win32' and ctypes is not None:
        MB_OK = 0x00000000
        MB_ICONWARNING = 0x00000030
        MB_TOPMOST = 0x00040000
        try:
            user32 = ctypes.windll.user32
            hwnd = user32.GetActiveWindow() or 0
            user32.MessageBoxW(hwnd, str(message), str(title), MB_OK | MB_ICONWARNING | MB_TOPMOST)
            return
        except Exception:
            pass
