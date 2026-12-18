# -*- coding: utf-8 -*-
from __future__ import absolute_import, division
import uuid
import maya.cmds as cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaUI as apiui
from maya.OpenMayaUI import MQtUtil
from .geometry import Problem, sub, length, add
from .interaction import LARGE, pick
from .qt import C, Q, W, shortcut
try:
    from shiboken6 import wrapInstance, isValid
except ImportError:
    from shiboken2 import wrapInstance, isValid


def xyz(p):
    return p.x, p.y, p.z


def highlight(panel, enabled):
    # A display change must never cover the generated mesh's undo chunk.
    state = cmds.undoInfo(query=True, state=True)
    try:
        if state:
            cmds.undoInfo(stateWithoutFlush=False)
        cmds.modelEditor(panel, e=True, selectionHiliteDisplay=enabled)
    finally:
        if state:
            cmds.undoInfo(stateWithoutFlush=True)


def selected():
    selection = om.MGlobal.getActiveSelectionList()
    if not selection.length():
        raise Problem('missing')
    if selection.length() != 1:
        raise Problem('many')
    try:
        path = selection.getDagPath(0)
    except (TypeError, RuntimeError):
        raise Problem('mesh')
    if path.node().hasFn(om.MFn.kTransform):
        shapes = [i for i in range(path.numberOfShapesDirectlyBelow())
                  if not om.MFnDagNode(path.child(i)).isIntermediateObject]
        if len(shapes) != 1:
            raise Problem('mesh')
        path.extendToShape(shapes[0])
    if not path.node().hasFn(om.MFn.kMesh):
        raise Problem('mesh')
    mesh = om.MFnMesh(path)
    if (mesh.isIntermediateObject or mesh.isFromReferencedFile or mesh.isLocked or
            mesh.findPlug('inMesh', False).isDestination):
        raise Problem('editable')
    return path


class Surface(object):
    def __init__(self):
        path = selected()
        self.node = om.MObjectHandle(path.node())
        self.name = om.MFnDagNode(path.transform()).name()
        source = om.MFnMesh(path)
        if not source.numPolygons:
            raise Problem('invalid')
        # Detached world-space mesh, correct also under nonuniform scale.
        self.data = om.MFnMeshData().create()
        self.mesh = om.MFnMesh()
        self.mesh.copy(path.node(), self.data)
        points = source.getPoints(om.MSpace.kWorld)
        self.mesh.setPoints(points)
        bounds = om.MBoundingBox()
        for p in points:
            bounds.expand(p)
        self.center = xyz(bounds.center)
        self.size = max(bounds.width, bounds.height, bounds.depth)
        if not self.size > 0:
            raise Problem('invalid')
        self.tree = om.MMeshIntersector()
        self.tree.create(self.data, om.MMatrix())
        self.accel = self.mesh.autoUniformGridParams()

    def valid(self):
        return self.node.isValid() and self.node.isAlive()

    def closest(self, p):
        return xyz(self.tree.getClosestPoint(om.MPoint(*p)).point)

    def normal(self, p):
        face = self.tree.getClosestPoint(om.MPoint(*p)).face
        return xyz(self.mesh.getPolygonNormal(face))

    def ray(self, origin, direction):
        hit = self.mesh.closestIntersection(om.MFloatPoint(origin), om.MFloatVector(direction),
                                            om.MSpace.kObject, 1.e20, False, accelParams=self.accel)
        if hit and hit[2] >= 0:
            return xyz(hit[0])


class View(object):
    def __init__(self, port, widget, surface):
        self.port, self.widget, self.surface = port, widget, surface
        self.sx = port.portWidth()/max(1, widget.width())
        self.sy = port.portHeight()/max(1, widget.height())

    def global_point(self, xy):
        return self.widget.mapToGlobal(C.QPoint(*xy))

    def stamp(self):
        return (self.widget, self.port.portWidth(), self.port.portHeight(), self.sx, self.sy,
                tuple(self.port.modelViewMatrix()), tuple(self.port.projectionMatrix()))

    def ray(self, xy):
        p, d = om.MPoint(), om.MVector()
        self.port.viewToWorld(int(xy[0]*self.sx), self.port.portHeight()-1-int(xy[1]*self.sy), p, d)
        return p, d

    def project(self, p):
        x, y, ok = self.port.worldToView(om.MPoint(*p))
        if ok:
            return x/self.sx, (self.port.portHeight()-1-y)/self.sy

    def hit(self, xy):
        return self.surface.ray(*self.ray(xy))

    def visible(self, p):
        xy = self.project(p)
        if not xy:
            return False
        origin, direction = self.ray(xy)
        target = om.MPoint(*p)-origin
        if target*direction <= 0:
            return False
        hit = self.surface.ray(origin, target.normal())
        return hit is None or length(sub(hit, xyz(origin)))+self.surface.size*1.e-5 >= target.length()


def delete_temp(handle):
    if handle.isValid():
        edit = om.MDagModifier()
        edit.deleteNode(handle.object(), False)
        edit.doIt()


class Lines(object):
    """Unsaved world curves. Viewport 2.0 performs depth testing."""
    def __init__(self):
        fn = om.MFnTransform()
        self.node = om.MObjectHandle(fn.create())
        self.curves = []
        fn.setName('topoLinePreview#')
        fn.setDoNotWrite(True)
        fn.findPlug('hiddenInOutliner', False).setBool(True)
        fn.findPlug('overrideEnabled', False).setBool(True)
        fn.findPlug('overrideRGBColors', False).setBool(True)
        self.fn, self.color = fn, None
        self.saved = None

    def update(self, color, paths):
        if color != self.color:
            for k, v in zip('RGB', color):
                self.fn.findPlug('overrideColor'+k, False).setFloat(v/255)
            self.color = color
        for i, points in enumerate(paths):
            prev = self.curves[i] if i < len(self.curves) else None
            if prev and prev[0].isValid() and prev[2] == points:
                continue
            cvs = [om.MPoint(*p) for p in points]
            if prev and prev[0].isValid() and len(prev[2]) == len(points):
                handle, curve = prev[:2]
                curve.setCVPositions(cvs)
                curve.updateCurve()
            else:
                curve = om.MFnNurbsCurve()
                shape = curve.create(cvs, list(range(len(cvs))), 1, om.MFnNurbsCurve.kOpen,
                                     False, False, self.node.object())
                handle = om.MObjectHandle(shape)
                curve.setDoNotWrite(True)
                curve.findPlug('lineWidth', False).setFloat(2.)
                if prev:
                    delete_temp(prev[0])
            if prev:
                self.curves[i] = handle, curve, points
            else:
                self.curves.append((handle, curve, points))
        while len(self.curves) > len(paths):
            delete_temp(self.curves.pop()[0])


class Output(object):
    def __init__(self, vertices, faces):
        self.tag = 'TopoLine_'+uuid.uuid4().hex
        if not cmds.undoInfo(query=True, state=True):
            raise Problem('conflict')
        data, fn = om.MFnMeshData().create(), om.MFnMesh()
        fn.create([om.MPoint(*p) for p in vertices], [4]*len(faces),
                  [i for f in faces for i in f], parent=data)
        cmds.undoInfo(openChunk=True, chunkName=self.tag)
        self.name = None
        try:
            self.name = cmds.createNode('transform', name='TopoMesh#', skipSelect=True)
            obj = om.MSelectionList().add(self.name).getDependNode(0)
            self.node = om.MObjectHandle(obj)
            shape = om.MFnMesh()
            shape.copy(data, obj)
            shape.setName(self.name+'Shape')
            cmds.sets(shape.fullPathName(), edit=True, forceElement='initialShadingGroup')
        except Exception:
            if self.name:
                cmds.delete(self.name)
            raise
        finally:
            cmds.undoInfo(closeChunk=True)

    def undo(self):
        if not self.node.isValid() or cmds.undoInfo(query=True, undoName=True) != self.tag:
            raise Problem('conflict')
        cmds.undo()

    def redo(self):
        if self.node.isValid() or cmds.undoInfo(query=True, redoName=True) != self.tag:
            raise Problem('conflict')
        cmds.redo()


class Host(C.QObject):
    read = Surface
    create = Output

    def __init__(self):
        C.QObject.__init__(self)
        self.layers = []
        self.hilite = {}
        self.tracking = {}
        self.skip_right = False
        self.ui = self.capture = None
        self.timer = C.QTimer(self)
        self.timer.timeout.connect(self.check)

    def parent(self):
        return wrapInstance(int(MQtUtil.mainWindow()), W.QWidget)

    def views(self):
        for i in range(apiui.M3dView.numberOf3dViews()):
            port = apiui.M3dView.get3dView(i)
            ptr = port.widget()
            if ptr:
                w = wrapInstance(int(ptr), W.QWidget)
                if isValid(w) and w.isVisible():
                    yield View(port, w, self.ui.sketch.surface)

    def begin(self, ui):
        self.ui = ui
        if not list(self.views()):
            raise Problem('view')
        self.track()
        for panel in cmds.getPanel(type='modelPanel'):
            if cmds.modelEditor(panel, exists=True):
                self.hilite[panel] = cmds.modelEditor(panel, q=True, selectionHiliteDisplay=True)
                highlight(panel, False)
        W.QApplication.instance().installEventFilter(self)
        self.timer.start(350)

    def track(self):
        for view in self.views():
            w = view.widget
            if w not in self.tracking:
                self.tracking[w] = w.hasMouseTracking()
                w.setMouseTracking(True)

    def check(self):
        if self.ui and not self.ui.sketch.surface.valid():
            self.ui.log('lost')
            self.ui.stop()
        elif self.ui:
            self.track()

    def end(self):
        W.QApplication.instance().removeEventFilter(self)
        self.timer.stop()
        self.ui = self.capture = None
        self.skip_right = False
        for w, state in self.tracking.items():
            if isValid(w):
                w.setMouseTracking(state)
        self.tracking.clear()
        try:
            while self.layers:
                delete_temp(self.layers.pop().node)
        finally:
            for panel, flag in self.hilite.items():
                if cmds.modelEditor(panel, exists=True):
                    highlight(panel, flag)
            self.hilite.clear()
            cmds.refresh(force=True)

    def draw(self, groups):
        for i, (color, paths, dots) in enumerate(groups):
            if i == len(self.layers):
                self.layers.append(Lines())
            layer = self.layers[i]
            if layer.saved is groups[i] and layer.node.isValid():
                continue
            radius = self.ui.sketch.surface.size*(.010 if color in LARGE else .006)
            curves = paths[:]
            for p in dots:
                for j in range(3):
                    delta = [0., 0., 0.]
                    delta[j] = radius
                    curves.append([sub(p, delta), add(p, delta)])
            layer.update(color, curves)
            layer.saved = groups[i]
        while len(self.layers) > len(groups):
            delete_temp(self.layers.pop().node)
        if not cmds.about(batch=True):
            cmds.refresh(currentView=True)

    def eventFilter(self, obj, event):
        t, E = event.type(), C.QEvent
        if t == E.Leave and self.ui and isinstance(obj,W.QWidget) and obj in self.tracking:
            self.ui.clear_hover()
        if not self.ui or t not in (E.MouseButtonPress, E.MouseButtonDblClick, E.MouseButtonRelease,
                                    E.MouseMove, E.ShortcutOverride, E.KeyPress, E.KeyRelease):
            return False
        if W.QApplication.activeModalWidget() or W.QApplication.activePopupWidget():
            return False
        if obj == self.ui or (isinstance(obj, W.QWidget) and self.ui.isAncestorOf(obj)):
            return False
        key_event = t in (E.ShortcutOverride, E.KeyPress, E.KeyRelease)
        mod = event.modifiers()
        ctrl, shift, alt = [bool(mod & flag) for flag in (Q.ControlModifier, Q.ShiftModifier, Q.AltModifier)]
        if key_event:
            action = shortcut(event.key(), ctrl, shift)
            if not action or alt:
                return False
            focus = W.QApplication.focusWidget()
            if isinstance(focus, (W.QLineEdit, W.QTextEdit, W.QPlainTextEdit, W.QAbstractSpinBox)):
                return False
            event.accept()
            if t == E.KeyPress and not event.isAutoRepeat():
                self.ui.safe(self.ui.key, action)
            return True
        if t != E.MouseMove and event.button() not in (Q.LeftButton, Q.RightButton):
            return False
        if event.button() == Q.RightButton:
            if t == E.MouseButtonRelease and self.skip_right:
                self.skip_right = False
                return True
            if self.capture and t == E.MouseButtonPress:
                self.skip_right = True
                self.ui.safe(self.ui.cancel_gesture)
                return True
        if alt and event.button() == Q.RightButton and not self.capture:
            return False
        pos = event.globalPos()
        view = self.capture
        if view is None:
            if t == E.MouseButtonRelease:
                return False
            for candidate in self.views():
                w = candidate.widget
                if (w == obj or (isinstance(obj, W.QWidget) and w.isAncestorOf(obj)) or
                        obj == w.window().windowHandle() or obj == w.windowHandle()):
                    if w.rect().contains(w.mapFromGlobal(pos)):
                        view = candidate
                        break
        if view is None or not isValid(view.widget):
            return False
        local = view.widget.mapFromGlobal(pos)
        xy = local.x(), local.y()
        if t == E.MouseMove and not self.capture:
            if event.buttons() == Q.NoButton:
                self.ui.hover(view, xy, ctrl, shift, alt)
            else:
                self.ui.clear_hover()
            return False
        if t in (E.MouseButtonPress, E.MouseButtonDblClick):
            if alt and pick(self.ui.sketch, self.ui.preview, view, xy)[0] is None:
                return False
            if t == E.MouseButtonDblClick:
                self.capture = view
                event.accept()
                return True
            self.capture = view
            view.widget.setFocus()
            self.ui.pointer('press', view, xy, ctrl, shift, alt, event.button() == Q.RightButton)
        elif t == E.MouseButtonRelease:
            self.capture = None
            self.ui.pointer('release', view, xy)
        else:
            self.ui.pointer('move', view, xy)
        event.accept()
        return True
