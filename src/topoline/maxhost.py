# -*- coding: utf-8 -*-
from __future__ import division
import ctypes as ct
from pymxs import runtime as mx
from .geometry import Problem, length, sub
from .interaction import LARGE
from .qt import W, C, Q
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
            return xyz(origin+d*self.grid.getHitDist(self.grid.getClosestHit()))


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
fn topoLineDraw = (
    if topoLineData.count != 3 do return false
    local grid = topoLineData[1], size = topoLineData[2]
    local tm = inverse (getViewTM())
    local ortho = not (gw.isPerspectiveView())
    local tol = size * 0.00001
    local towardEye = normalize tm.row3
    gw.setTransform (matrix3 1)
    for layer in topoLineData[3] do (
        gw.setColor #line layer[1]
        local cached = undefined
        for entry in layer[4] where entry[1] == tm and entry[2] == ortho do cached = entry
        if cached == undefined do (
            local runs = #(), dots = #()
            for path in layer[2] do (
                local run = #()
                for p in path do (
                    local dir = if ortho then towardEye else normalize (tm.row4 - p)
                    local dest = if ortho then p + dir*size*2 else tm.row4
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
            for p in layer[3] do (
                local dir = if ortho then towardEye else normalize (tm.row4 - p)
                local dest = if ortho then p + dir*size*2 else tm.row4
                if (grid.intersectSegment (p + dir*tol) dest true) == 0 do append dots p
            )
            cached = #(tm,ortho,runs,dots)
            if layer[4].count >= 4 do deleteItem layer[4] 1
            append layer[4] cached
        )
        for seg in cached[3] do gw.polyline seg false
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
        for color, paths, dots in groups:
            key = id(paths), color
            old = self.cache.get(key)
            if old and old[0] == paths and old[1] == dots:
                layer = old[2]
            else:
                lines = array(array(mx.Point3(*p) for p in path) for path in paths)
                layer = mx.Array(mx.Color(*color), lines, array(mx.Point3(*p) for p in dots),
                                 mx.Array(), 7 if color in LARGE else 4)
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
        u.ClientToScreen.argtypes = [HWND, ct.POINTER(ct.c_long)]
        u.WindowFromPoint.argtypes = [ct.c_longlong]
        u.WindowFromPoint.restype = HWND
        for f in (u.SetFocus, u.SetCapture, u.GetCapture):
            f.restype = HWND
            f.argtypes = [] if f == u.GetCapture else [HWND]
        self.proc = PROC(self.route)
        self.timer = C.QTimer()
        self.timer.timeout.connect(self.scan)
        self.accels = ui.host.accelerators
        self.attached = False
        self.skip_up = None
        self.tracked = None

    def attach(self):
        self.attached = True
        self.scan()
        if not self.views:
            raise Problem('view')
        self.timer.start(300)
        W.QApplication.instance().aboutToQuit.connect(self.detach)

    def scan(self):
        if not self.attached:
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
        self.timer.stop()
        if self.active and self.user.GetCapture() == self.active.hwnd:
            self.user.ReleaseCapture()
        self.active = None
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

    def route(self, hwnd, msg, w, l, token, ref):
        try:
            if self.attached and hwnd in self.views and self.event(hwnd, msg, w, l):
                return 0
        except Exception as exc:
            self.ui.log('failed', type(exc).__name__)
            return 0
        return self.api.DefSubclassProc(hwnd, msg, w, l)

    def event(self, hwnd, msg, w, l):
        if msg in (8, 0x2a3) and self.tracked == hwnd:
            self.tracked = None
            self.ui.clear_hover()
        if msg in (0x100, 0x101):
            ctrl = self.user.GetKeyState(17) < 0
            shift = self.user.GetKeyState(16) < 0
            actions = ({90:'redo' if shift else 'undo', 89:'redo', 9:'tab'} if ctrl
                       else {27:'escape', 8:'back', 46:'delete', 13:'finish'})
            if w in actions:
                if msg == 0x100 and not (l & 0x40000000):
                    self.ui.safe(self.ui.key, actions[w])
                return True
        if msg in (8, 0x215) and self.active:
            self.active = None
            self.ui.end_gesture()
        if not 0x200 <= msg <= 0x206:
            return False
        xy = ct.c_short(l & 0xffff).value, ct.c_short(l >> 16).value
        if msg == 0x200 and not self.active:
            if w & 19 or mx.viewport.activeViewport != self.views[hwnd]:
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
        if msg in (0x203, 0x206):
            self.skip_up = msg-1
            return True
        if msg == self.skip_up:
            self.skip_up = None
            return True
        if msg in (0x201, 0x204):
            self.skip_up = None
            if self.active:
                if msg == 0x204:
                    self.skip_up = 0x205
                    self.ui.safe(self.ui.cancel_gesture)
                return True
            if mx.viewport.activeViewport != self.views[hwnd]:
                mx.viewport.activeViewport = self.views[hwnd]
            self.user.SetFocus(hwnd)
            self.user.SetCapture(hwnd)
            self.active = View(hwnd, self.ui.sketch.surface, self.user)
            self.ui.pointer('press', self.active, xy, bool(w&8), bool(w&4),
                            self.user.GetKeyState(18)<0, msg in (0x204,0x206))
            return True
        if self.active:
            if msg == 0x200:
                self.ui.pointer('move', self.active, xy)
            elif msg in (0x202, 0x205):
                view, self.active = self.active, None
                self.user.ReleaseCapture()
                self.ui.pointer('release', view, xy)
            return True
        return False
