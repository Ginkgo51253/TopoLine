# -*- coding: utf-8 -*-
from __future__ import division
import ctypes as ct
from pymxs import runtime as mx
from .geometry import Problem, length, sub, unit
from .interaction import Tiles, style, PINK, WHITE
from .qt import W, C, Q, shortcut
try:
    import qtmax
    parent_window = qtmax.GetQMaxMainWindow
except ImportError:
    import MaxPlus
    parent_window = MaxPlus.GetQMaxMainWindow


def xyz(p):
    return p.x, p.y, p.z


class Surface(object):
    def __init__(self):
        if not mx.selection.count:
            raise Problem('missing')
        if mx.selection.count != 1:
            raise Problem('many')
        node = mx.selection[0]
        if mx.superClassOf(node) != mx.GeometryClass:
            raise Problem('mesh')
        if node.modifiers.count or mx.classOf(node) not in (mx.Editable_Poly, mx.Editable_Mesh):
            raise Problem('editable')
        self.node, self.name = node, node.name
        self.snap = mx.snapshotAsMesh(node)
        if not self.snap.numfaces:
            raise Problem('invalid')
        lo, hi = mx.nodeGetBoundingBox(node, mx.matrix3(1))
        self.center = xyz((lo+hi)*.5)
        self.size = max(xyz(hi-lo))
        if not self.size > 0:
            raise Problem('invalid')
        self.projector = mx.MeshProjIntersect()
        self.projector.setNode(node)
        self.projector.build()
        self.projector.intersectRay(lo, mx.Point3(0,0,1), doubleSided=True)
        self.grid = mx.RayMeshGridIntersect()
        self.grid.initialize(min(96, max(8, int(self.snap.numfaces**(1/3)))))
        self.grid.addNode(node)
        self.grid.buildGrid()

    def valid(self):
        return bool(mx.isValidNode(self.node))

    def triangles(self):
        mesh = self.snap
        points = [xyz(mx.getVert(mesh, i+1)) for i in range(mesh.numverts)]
        faces = [tuple(int(v)-1 for v in xyz(mx.getFace(mesh, i+1)))
                 for i in range(mesh.numfaces)]
        return points, faces

    def project(self, p):
        if not all(abs(v) < 1.e30 for v in p):
            raise Problem('project')
        if not self.projector.closestFace(mx.Point3(*p), doubleSided=True):
            raise Problem('project')
        return self.projector

    def closest(self, p):
        return xyz(self.project(p).getHitPos())

    def normal(self, p):
        return xyz(mx.getFaceNormal(self.snap, self.project(p).getHitFace()+1))

    def ray(self, origin, direction):
        d = mx.normalize(direction)
        if self.grid.intersectRay(origin, d, True):
            point = xyz(origin+d*self.grid.getHitDist(self.grid.getClosestHit()))
            if all(abs(v)<1.e30 for v in point):
                return point


class View(object):
    def __init__(self, hwnd, surface, user):
        self.hwnd, self.surface, self.user = hwnd, surface, user

    def global_point(self, xy):
        pt = (ct.c_long*2)(*xy)
        self.user.ClientToScreen(self.hwnd, pt)
        return C.QPoint(pt[0], pt[1])

    def hit(self, xy):
        ray = mx.mapScreenToWorldRay(mx.Point2(*xy))
        return self.surface.ray(ray.pos, ray.dir)

    def stamp(self):
        tm = mx.getViewTM()
        size = mx.getViewSize()
        return (self.hwnd, size.x, size.y, mx.viewport.getFOV(),
                xyz(tm.row1), xyz(tm.row2), xyz(tm.row3), xyz(tm.row4))

    def project(self, p):
        mx.gw.setTransform(mx.matrix3(1))
        pos = mx.gw.wTransPoint(mx.Point3(*p))
        return pos.x, pos.y

    def visible(self, p):
        ray = mx.mapScreenToWorldRay(mx.Point2(*self.project(p)))
        delta = mx.Point3(*p)-ray.pos
        if mx.dot(delta, ray.dir) <= 0:
            return False
        nearest = self.surface.ray(ray.pos, delta)
        return nearest is None or length(sub(nearest, xyz(ray.pos)))+self.surface.size*1e-5 >= mx.length(delta)


# Keep redraw entirely on the Max side. Clip the surface samples against
# the target even when the current Nitrous style ignores z-buffer flags.
DRAW = """
global topoLineData = #()
fn topoLineSpan tri width height = (
    local a = gw.wTransPoint tri[1], b = gw.wTransPoint tri[2], c = gw.wTransPoint tri[3]
    if a.y>b.y do swap a b
    if b.y>c.y do swap b c
    if a.y>b.y do swap a b
    if a.y<c.y do (
        local slope = (c.x-a.x)/(c.y-a.y)
        local mid = if a.y<b.y then (b.x-a.x)/(b.y-a.y) else 0.0
        local last = if b.y<c.y then (c.x-b.x)/(c.y-b.y) else 0.0
        for y=(amax 0 a.y) to (amin height (c.y-1)) do (
            local x1 = a.x+(y-a.y)*slope
            local x2 = if y<b.y then a.x+(y-a.y)*mid else b.x+(y-b.y)*last
            if x1>x2 do swap x1 x2
            if x2>=0 and x1<width do (
                gw.wPolyline #([(amax 0 (floor x1)),y,0],[(amin width ((ceil x2)+1)),y,0]) false
            )
        )
    )
)
fn topoLineDraw = (
    if topoLineData.count != 3 do return false
    local grid = topoLineData[1], size = topoLineData[2]
    local tm = inverse (getViewTM())
    local ortho = not (gw.isPerspectiveView())
    local tol = size * 0.0005
    local towardEye = normalize tm.row3
    gw.setTransform (matrix3 1)
    for layer in topoLineData[3] do (
        gw.setColor #line layer[1]
        local cached = undefined
        for entry in layer[4] where entry[1] == tm and entry[2] == ortho do cached = entry
        if cached == undefined do (
            local runs = #(), dots = #()
            local normals = if layer.count >= 8 then layer[8] else #()
            if layer[7] then (
                for tri in layer[2] do (
                    local visible = true
                    for p in tri while visible do (
                        local dir = if ortho then towardEye else normalize (tm.row4 - p)
                        local dest = if ortho then p + dir*size*3 else tm.row4
                        if (grid.intersectSegment (p + dir*tol) dest true) != 0 do visible = false
                    )
                    if visible do append runs tri
                )
            ) else for path in layer[2] do (
                local run = #()
                for p in path do (
                    local dir = if ortho then towardEye else normalize (tm.row4 - p)
                    local dest = if ortho then p + dir*size*3 else tm.row4
                    if (grid.intersectSegment (p + dir*tol) dest true) == 0 then (
                        append run p
                    ) else (
                        if run.count > 1 do append runs run
                        run = #()
                    )
                    if run.count >= 28 do (append runs run; run = #(p))
                )
                if run.count > 1 do append runs run
            )
            for i = 1 to layer[3].count do (
                local p = layer[3][i]
                local dir = if ortho then towardEye else normalize (tm.row4 - p)
                local dest = if ortho then p + dir*size*3 else tm.row4
                local n = if i <= normals.count then normals[i] else [0,0,0]
                if (dot n dir) < 0 do n = -n
                if (grid.intersectSegment (p + n*tol + dir*tol) dest true) == 0 do append dots p
            )
            cached = #(tm,ortho,runs,dots)
            if layer[4].count >= 4 do deleteItem layer[4] 1
            append layer[4] cached
        )
        if layer[7] then (
            local dimensions = getViewSize()
            for tri in cached[3] do topoLineSpan tri dimensions.x dimensions.y
        ) else for seg in cached[3] do (
            gw.polyline seg false
            if layer[6] do (
                local pts = for p in seg collect (gw.wTransPoint p)
                for delta in #([0,1,0],[0,-1,0],[1,0,0],[-1,0,0]) do (
                    gw.wPolyline (for p in pts collect ([p.x,p.y,0]+delta)) false
                )
            )
        )
        for p in cached[4] do (
            local screenPos = gw.wTransPoint p
            local rad = layer[5]
            for dy = (-rad) to rad do (
                local dx = floor (sqrt (rad*rad+1-dy*dy))
                gw.wPolyline #([screenPos.x-dx,screenPos.y+dy,0],[screenPos.x+dx+1,screenPos.y+dy,0]) false
            )
        )
    )
    gw.enlargeUpdateRect #whole
    gw.updateScreen()
)
"""

CREATE = """
(fn newTopoLineMesh label points quads = (
    local obj
    undo "TopoLine" on with animate off in coordsys world (
        try (
            obj = editable_mesh name:(uniqueName label)
            convertToPoly obj
            local poly = obj.baseObject
            for pos in points do polyop.createVert poly pos
            for face in quads do if (polyop.createPolygon poly face) == undefined do throw "quad"
            update obj
            if polyop.getNumFaces poly != quads.count do throw "count"
            obj
        ) catch (
            if isValidNode obj do delete obj
            throw()
        )
    )
))
"""

CHECK = """
(fn canRemoveTopoLine obj positions quads = (
    if not isValidNode obj or classof obj != Editable_Poly or obj.modifiers.count != 0 or
        obj.children.count != 0 or obj.parent != undefined do return false
    if polyop.getNumVerts obj != positions.count or polyop.getNumFaces obj != quads.count do return false
    in coordsys world (
        for i = 1 to positions.count where (polyop.getVert obj i) != positions[i] do return false
        for i = 1 to quads.count do (
            local actual = polyop.getFaceVerts obj i
            if actual.count != 4 do return false
            for j=1 to 4 where actual[j] != quads[i][j] do return false
        )
    )
    true
))
"""


def array(values):
    result = mx.Array()
    block = []
    for item in values:
        block.append(item)
        if len(block) == 256:
            mx.join(result, mx.Array(*block))
            block = []
    if block:
        mx.join(result, mx.Array(*block))
    return result


class Output(object):
    def __init__(self, vertices, faces):
        self.points = array(mx.Point3(*v) for v in vertices)
        self.faces = array(mx.Array(*(i+1 for i in face)) for face in faces)
        self.node = None
        self.name = None
        self.redo()

    def redo(self):
        if self.node is not None and mx.isValidNode(self.node):
            raise Problem('conflict')
        self.node = mx.execute(CREATE)('TopoMesh', self.points, self.faces)
        self.name = self.node.name
        mx.redrawViews()

    def undo(self):
        if (not mx.isValidNode(self.node) or self.node.name != self.name or
                not mx.execute(CHECK)(self.node, self.points, self.faces)):
            raise Problem('conflict')
        mx.execute('(fn removeTopoLine obj = (undo off (delete obj)))')(self.node)
        mx.redrawViews()


class Host(object):
    settings_name = '3dsMax'
    face_selection_fill = False
    parent = staticmethod(parent_window)
    read = Surface
    create = Output

    def __init__(self):
        self.listener = None
        self.cache = {}
        # Max can temporarily disable accelerators as the floating panel
        # receives focus. Capture their state before showing any Qt widget.
        self.accelerators = mx.enableAccelerators

    def begin(self, ui):
        mx.execute(DRAW)
        self.listener = Listener(ui)
        self.listener.attach()
        mx.execute('registerRedrawViewsCallback topoLineDraw')

    def defer_escape(self):
        self.listener.defer_escape()

    def end(self):
        if self.listener:
            self.listener.detach()
            self.listener = None
        else:
            return
        self.cache.clear()
        mx.execute('unregisterRedrawViewsCallback topoLineDraw; topoLineData = #()')
        mx.redrawViews()

    def draw(self, groups):
        surface = self.listener.ui.sketch.surface
        cache, layers = {}, []
        for group in groups:
            color, paths, dots = group
            dot_r, line_w = style(group)
            key = id(paths), color, dot_r, line_w
            old = self.cache.get(key)
            if old and old[0] == paths and old[1] == dots:
                layer = old[2]
            else:
                lines = array(array(mx.Point3(*p) for p in path) for path in paths)
                normals = array(mx.Point3(*unit(surface.normal(p))) for p in dots)
                layer = mx.Array(mx.Color(*color), lines, array(mx.Point3(*p) for p in dots),
                                 mx.Array(), dot_r, line_w >= 3., isinstance(paths,Tiles), normals)
            cache[key] = paths, dots, layer
            layers.append(layer)
        self.cache = cache
        mx.topoLineData = mx.Array(surface.grid, surface.size, array(layers))
        mx.redrawViews()


# Max 2020 uses native child HWNDs, outside the Qt event hierarchy.
HWND, UINT, WORD, SIGNED = ct.c_void_p, ct.c_uint, ct.c_size_t, ct.c_ssize_t
PROC = ct.WINFUNCTYPE(SIGNED, HWND, UINT, WORD, SIGNED, WORD, WORD)


class Track(ct.Structure):
    _fields_ = [('size', UINT), ('flags', UINT), ('hwnd', HWND), ('timeout', UINT)]


class Listener(object):
    def __init__(self, ui):
        self.ui, self.views, self.active = ui, {}, None
        self.styles = {}
        self.user = u = ct.WinDLL('user32')
        self.api = a = ct.WinDLL('comctl32')
        a.SetWindowSubclass.argtypes = [HWND, PROC, WORD, WORD]
        a.RemoveWindowSubclass.argtypes = [HWND, PROC, WORD]
        a.DefSubclassProc.argtypes = [HWND, UINT, WORD, SIGNED]
        a.DefSubclassProc.restype = SIGNED
        u.GetKeyState.restype = ct.c_short
        u.GetAsyncKeyState.restype = ct.c_short
        u.ClientToScreen.argtypes = [HWND, ct.POINTER(ct.c_long)]
        u.WindowFromPoint.argtypes = [ct.c_longlong]
        u.WindowFromPoint.restype = HWND
        for f in (u.SetFocus, u.SetCapture, u.GetCapture):
            f.restype = HWND
            f.argtypes = [] if f == u.GetCapture else [HWND]
        self.proc = PROC(self.route)
        self.timer = C.QTimer()
        self.timer.timeout.connect(self.scan)
        self.escape_timer = C.QTimer()
        self.escape_timer.timeout.connect(self.finish_escape)
        self.accels = ui.host.accelerators
        self.attached = False
        self.skip_up = None
        self.drag_button = 0
        self.tracked = None

    def attach(self):
        self.attached = True
        self.scan()
        if not self.views:
            raise Problem('view')
        self.timer.start(300)
        W.QApplication.instance().aboutToQuit.connect(self.detach)

    def scan(self):
        if not self.attached or self.escape_timer.isActive():
            return
        if not self.ui.sketch.surface.valid():
            self.ui.log('lost')
            self.ui.stop()
            return
        if mx.enableAccelerators:
            mx.enableAccelerators = False
        current = {}
        for i in range(1, mx.viewport.numViews+1):
            hwnd = mx.viewport.getHWnd(index=i)
            if hwnd:
                key = int(hwnd)
                if key in self.views or self.api.SetWindowSubclass(key, self.proc, id(self), 0):
                    current[key] = i
                    if key not in self.styles:
                        self.style(key, i, True)
        for hwnd in set(self.views)-set(current):
            self.api.RemoveWindowSubclass(hwnd, self.proc, id(self))
            self.styles.pop(hwnd, None)
        self.views = current

    def style(self, hwnd, index, enable):
        try:
            if int(mx.viewport.getHWnd(index=index)) != hwnd:
                return
            prefs = mx.NitrousGraphicsManager.GetViewportSetting(index)
            if enable:
                style = prefs.VisualStyleMode
                self.styles[hwnd] = (style, prefs.SelectedEdgedFacesEnabled, prefs.ShowEdgedFacesEnabled)
                if str(style).lower().strip('#') in ('wireframe','boundingbox','hiddenline'):
                    prefs.VisualStyleMode = mx.Name('Shaded')
                prefs.SelectedEdgedFacesEnabled = False
                prefs.ShowEdgedFacesEnabled = False
            elif hwnd in self.styles:
                style, selected, edges = self.styles.pop(hwnd)
                prefs.VisualStyleMode = style
                prefs.SelectedEdgedFacesEnabled = selected
                prefs.ShowEdgedFacesEnabled = edges
        except (RuntimeError, TypeError, AttributeError):
            # Non-model / replaced windows have no editable Nitrous state.
            return

    def detach(self):
        if not self.attached:
            return
        self.attached = False
        self.escape_timer.stop()
        self.timer.stop()
        if self.active and self.user.GetCapture() == self.active.hwnd:
            self.user.ReleaseCapture()
        self.active = None
        self.drag_button = 0
        for hwnd in self.views:
            self.api.RemoveWindowSubclass(hwnd, self.proc, id(self))
            self.style(hwnd, self.views[hwnd], False)
        self.views.clear()
        self.styles.clear()
        mx.enableAccelerators = self.accels
        try:
            W.QApplication.instance().aboutToQuit.disconnect(self.detach)
        except (RuntimeError, TypeError):
            pass

    def defer_escape(self):
        # A pymxs call inside VK_ESCAPE can raise a native SignalException
        # through the window subclass. Even clearing a hint normally redraws.
        if not self.attached or self.escape_timer.isActive():
            return
        self.escape_timer.start(0)
        self.ui.clear_hover(False)
        self.ui.pause_brush()
        if self.active:
            view, self.active = self.active, None
            self.skip_up = {1: 0x202, 2: 0x205, 3: 0x208}.get(self.drag_button, 0x202)
            self.drag_button = 0
            if self.user.GetCapture() == view.hwnd:
                self.user.ReleaseCapture()

    def finish_escape(self):
        # Poll the physical key so focus changes cannot strand a missing key-up.
        if self.user.GetAsyncKeyState(27) < 0:
            self.escape_timer.start(16)
            return
        self.escape_timer.stop()
        if self.attached and self.ui.editing:
            self.ui.safe(self.ui.key, 'escape')

    def route(self, hwnd, msg, w, l, token, ref):
        try:
            if self.attached and hwnd in self.views and self.event(hwnd, msg, w, l):
                return 0
        except Exception as exc:
            self.ui.log('failed', type(exc).__name__)
            return 0
        return self.api.DefSubclassProc(hwnd, msg, w, l)

    def event(self, hwnd, msg, w, l):
        if w == 27 and msg in (0x100, 0x101, 0x102):  # key down, up, translated char
            if msg == 0x100 and not (l & 0x40000000):
                self.defer_escape()
            elif msg == 0x101 and self.escape_timer.isActive():
                self.escape_timer.start(0)
            return True
        if self.escape_timer.isActive():
            if msg in (8, 0x2a3) and self.tracked == hwnd:
                self.tracked = None
            return 0x200 <= msg <= 0x206 or msg in (0x100, 0x101)
        if msg in (8, 0x2a3) and self.tracked == hwnd:
            self.tracked = None
            self.ui.clear_hover()
        if msg==0x102:
            return True  # translated WM_CHAR must not reach a host command
        if msg in (0x100, 0x101):
            ctrl = self.user.GetKeyState(17)<0
            shift = self.user.GetKeyState(16)<0
            key = {8:Q.Key_Backspace,9:Q.Key_Tab,13:Q.Key_Return,16:Q.Key_Shift,
                   17:Q.Key_Control,46:Q.Key_Delete,219:Q.Key_BracketLeft,
                   221:Q.Key_BracketRight}.get(w,w)
            release = msg==0x101
            action = shortcut(key,ctrl,shift)
            if release and not action:
                action = shortcut(key,False,False)
            if action and self.ui.accepts(action):
                if release or not (l & 0x40000000):
                    self.ui.safe(self.ui.dispatch,action,release,ctrl,shift)
                return True
            return 32<=w<=90 or 112<=w<=123
        if msg==8:
            self.ui.reset_keys()
        if msg in (8, 0x215) and self.active:
            self.active = None
            self.drag_button = 0
            self.ui.cancel_gesture()
        if msg == 0x20A:
            delta = ct.c_short(w >> 16).value
            if (self.user.GetKeyState(16)<0 and self.user.GetKeyState(18)>=0
                    and delta and self.ui.accepts('smaller')):
                self.ui.safe(self.ui.key, 'larger' if delta > 0 else 'smaller')
                return True
            return False
        if not 0x200 <= msg <= 0x209:
            return False
        xy = ct.c_short(l & 0xffff).value, ct.c_short(l >> 16).value
        if msg == 0x200 and not self.active:
            # An inactive child can post WM_MOUSEMOVE on redraw. Only the
            # owner may clear a queued hint. WM_MOUSELEAVE handles real exits.
            if mx.viewport.activeViewport != self.views[hwnd]:
                if self.ui.last_hover and self.ui.last_hover[0].hwnd == hwnd:
                    self.ui.clear_hover()
                return False
            if w & 19:
                self.ui.clear_hover()
            else:
                pt = ct.c_longlong()
                if (self.tracked != hwnd and self.user.GetCursorPos(ct.byref(pt))
                        and self.user.WindowFromPoint(pt) == hwnd):
                    track = Track(ct.sizeof(Track), 2, hwnd, 0)
                    if self.user.TrackMouseEvent(ct.byref(track)):
                        self.tracked = hwnd
                view = View(hwnd, self.ui.sketch.surface, self.user)
                self.ui.hover(view, xy, bool(w&8), bool(w&4), self.user.GetKeyState(18)<0)
            return False
        if msg == self.skip_up:
            self.skip_up = None
            return True
        if msg in (0x207, 0x209) and not self.active and self.ui.held != 'extrude':
            return False
        if msg in (0x201, 0x203, 0x204, 0x206, 0x207, 0x209):
            self.skip_up = None
            is_right = msg in (0x204, 0x206)
            is_middle = msg in (0x207, 0x209)
            is_double = msg in (0x203, 0x206, 0x209)
            btn = 3 if is_middle else (2 if is_right else 1)
            if self.active:
                if self.drag_button != btn:
                    self.skip_up = {1: 0x202, 2: 0x205, 3: 0x208}[btn]
                    self.active = None
                    self.drag_button = 0
                    self.user.ReleaseCapture()
                    self.ui.safe(self.ui.cancel_gesture)
                return True
            if mx.viewport.activeViewport != self.views[hwnd]:
                mx.viewport.activeViewport = self.views[hwnd]
            self.user.SetFocus(hwnd)
            self.user.SetCapture(hwnd)
            self.drag_button = btn
            self.active = View(hwnd, self.ui.sketch.surface, self.user)
            self.ui.pointer('press', self.active, xy, bool(w&8), bool(w&4),
                            self.user.GetKeyState(18)<0, is_right, is_double, is_middle)
            return True
        if self.active:
            if msg == 0x200:
                # Capturing a window can enqueue a buttonless move at the
                # system cursor position. Never sweep from there on release.
                flag = {1: 1, 2: 2, 3: 16}.get(self.drag_button, 1)
                if w & flag:
                    self.ui.pointer('move', self.active, xy)
            elif ((msg == 0x202 and self.drag_button == 1) or
                  (msg == 0x205 and self.drag_button == 2) or
                  (msg == 0x208 and self.drag_button == 3)):
                view, self.active = self.active, None
                self.drag_button = 0
                self.user.ReleaseCapture()
                self.ui.pointer('release', view, xy)
            return True
        return False
