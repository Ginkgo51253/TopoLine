# -*- coding: utf-8 -*-
from __future__ import absolute_import, division
import uuid
import maya.cmds as cmds
import maya.api.OpenMaya as om
import maya.api.OpenMayaUI as apiui
from maya.OpenMayaUI import MQtUtil
from .geometry import Problem, sub, length, add, mul, dot, unit
from .interaction import Tiles, style, PINK, WHITE, pick
import maya.api.OpenMayaRender as render
from .qt import C, Q, W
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
    preview_density = 128

    def __init__(self):
        path = selected()
        self.node = om.MObjectHandle(path.node())
        self.name = om.MFnDagNode(path.transform()).name()
        self.unit_scale = om.MDistance(1.,om.MDistance.uiUnit()).asCentimeters()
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

    def triangles(self):
        points = [xyz(p) for p in self.mesh.getPoints()]
        ids = list(self.mesh.getTriangles()[1])
        return points, [tuple(ids[i:i+3]) for i in range(0, len(ids), 3)]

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
        self.fn, self.color, self.width = fn, None, None
        self.saved = None

    def update(self, color, paths, line_width=None):
        if line_width is None:
            width = 4. if color == PINK else 3. if color == WHITE else 2.
        else:
            width = 4. if (color == PINK and line_width >= 3.) else (3. if line_width >= 3. else 2.)
        if color != self.color or width != self.width:
            if width != self.width or color in (WHITE,PINK) or self.color in (WHITE,PINK):
                for handle,curve,points in self.curves:
                    if handle.isValid():
                        curve.findPlug('lineWidth', False).setFloat(width)
            for k, v in zip('RGB', color):
                self.fn.findPlug('overrideColor'+k, False).setFloat(v/255)
            self.color, self.width = color, width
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
                curve.findPlug('lineWidth', False).setFloat(width)
                if prev:
                    delete_temp(prev[0])
            if prev:
                self.curves[i] = handle, curve, points
            else:
                self.curves.append((handle, curve, points))
        while len(self.curves) > len(paths):
            delete_temp(self.curves.pop()[0])


class OverlayNode(apiui.MPxLocatorNode):
    def isBounded(self):
        return False


class OverlayDraw(render.MPxDrawOverride):
    def __init__(self,obj):
        render.MPxDrawOverride.__init__(self,obj,None,True)

    def supportedDrawAPIs(self):
        return render.MRenderer.kAllDevices

    def isBounded(self,*args):
        return False

    def hasUIDrawables(self):
        return True

    def prepareForDraw(self,path,camera,context,old):
        return None

    def addUIDrawables(self,path,manager,context,data):
        overlay = getattr(W.QApplication.instance(),'_topoline_overlay',None)
        if overlay is None or not overlay.ui:
            return
        manager.beginDrawable(render.MUIDrawManager.kNonSelectable)
        try:
            for color,kind,vertices,width in overlay.batches:
                manager.setColor(color)
                if kind=='dots':
                    # Keep markers round in every panel, even in perspective.
                    matrix = context.getMatrix(render.MFrameContext.kViewProjMtx)
                    x,y,w,h = context.getViewportDimensions()
                    inverse = matrix.inverse()
                    for p in vertices:
                        clip = p*matrix
                        if clip.w<=0:
                            continue
                        clip.cartesianize()
                        near = om.MPoint(clip.x,clip.y,-1.)*inverse
                        near.cartesianize()
                        ray = p-near
                        if not ray.length():
                            continue
                        surface = overlay.ui.sketch.surface
                        view_dir = xyz(ray.normal())
                        n = unit(surface.normal(xyz(p)))
                        if dot(n, view_dir) > 0:
                            n = mul(n, -1.)
                        tol = surface.size * 0.0005
                        probe = add(xyz(p), mul(n, tol))
                        hit = surface.ray(near, ray.normal())
                        if hit and length(sub(hit, xyz(near))) + tol < length(sub(probe, xyz(near))):
                            continue
                        manager.circle2d(om.MPoint(x+(clip.x+1)*w/2,y+(clip.y+1)*h/2),width,True)
                else:
                    if kind==manager.kLines:
                        manager.setLineWidth(width)
                    manager.mesh(kind,vertices)
        finally:
            manager.endDrawable()


NODE = 'topoLineViewportPreview'
TYPE_ID = om.MTypeId(0x0012ef91)
CLASSIFY = 'drawdb/geometry/'+NODE


def register(plugin):
    fn = om.MFnPlugin(plugin,'TopoLine','1.1','Any')
    fn.registerNode(NODE,TYPE_ID,OverlayNode,lambda:None,om.MPxNode.kLocatorNode,CLASSIFY)
    try:
        render.MDrawRegistry.registerDrawOverrideCreator(CLASSIFY,NODE,OverlayDraw)
    except Exception:
        fn.deregisterNode(TYPE_ID)
        raise


def unregister(plugin):
    render.MDrawRegistry.deregisterDrawOverrideCreator(CLASSIFY,NODE)
    om.MFnPlugin(plugin).deregisterNode(TYPE_ID)


def create_overlay():
    # Maya needs an actual plug-in entry file even for a script editor launch.
    # Use an isolated temporary entry, never the user's plug-ins directory.
    import os, sys, tempfile
    app = W.QApplication.instance()
    if not getattr(app,'_topoline_registered',False):
        folder = tempfile.mkdtemp(prefix='topoline_')
        entry = os.path.join(folder,'topoLineViewport.py')
        try:
            with open(entry,'wb') as f:
                f.write(('from %s import register as initializePlugin, unregister as uninitializePlugin\n'
                         'def maya_useNewAPI(): pass\n' % __name__).encode('ascii'))
            cmds.loadPlugin(entry.decode('mbcs') if isinstance(entry,bytes) else entry,quiet=True)
            app._topoline_registered = True
        finally:
            entries = [entry,entry+'c']
            if sys.version_info >= (3,4):
                from importlib.util import cache_from_source
                entries.append(cache_from_source(entry))
            for file in entries:
                try:
                    if os.path.isfile(file):
                        os.remove(file)
                except OSError:
                    pass
            try:
                if len(entries)>2 and os.path.isdir(os.path.dirname(entries[-1])):
                    os.rmdir(os.path.dirname(entries[-1]))
                os.rmdir(folder)
            except OSError:
                pass
    transform = om.MFnTransform()
    obj = transform.create()
    handle = om.MObjectHandle(obj)
    try:
        transform.setName('topoLinePreview#')
        transform.setDoNotWrite(True)
        transform.findPlug('hiddenInOutliner',False).setBool(True)
        shape = om.MFnDagNode()
        shape.create(NODE,'topoLineDisplay#',obj)
        shape.setDoNotWrite(True)
        return handle
    except Exception:
        delete_temp(handle)
        raise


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
    settings_name = 'Maya'
    face_selection_fill = True
    read = Surface
    create = Output

    def __init__(self):
        C.QObject.__init__(self)
        self.layers = []
        self.batches,self.cache,self.overlay = [],{},None
        self.hilite = {}
        self.tracking = {}
        self.skip_right = False
        self.skip_left = False
        self.skip_middle = False
        self.capture_button = None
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
        try:
            self.overlay = create_overlay()
        except (RuntimeError,IOError,OSError) as error:
            self.overlay = None
            ui.log('vp2_fallback',type(error).__name__)
        W.QApplication.instance()._topoline_overlay = self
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
        self.capture_button = None
        self.skip_right = False
        self.skip_left = False
        self.skip_middle = False
        for w, state in self.tracking.items():
            if isValid(w):
                w.setMouseTracking(state)
        self.tracking.clear()
        try:
            W.QApplication.instance()._topoline_overlay = None
            self.batches,self.cache = [],{}
            if self.overlay:
                delete_temp(self.overlay)
                self.overlay = None
            while self.layers:
                delete_temp(self.layers.pop().node)
        finally:
            for panel, flag in self.hilite.items():
                if cmds.modelEditor(panel, exists=True):
                    highlight(panel, flag)
            self.hilite.clear()
            cmds.refresh(force=True)

    def draw_curves(self, groups):
        size = self.ui.sketch.surface.size
        used = 0
        for group in groups:
            color, paths, dots = group
            if isinstance(paths,Tiles):
                continue
            dot_r, line_w = style(group)
            lines = list(paths)
            for point in dots:
                for axis in range(3):
                    delta = [0.,0.,0.]
                    delta[axis] = size*dot_r*.001
                    lines.append([sub(point,delta),add(point,delta)])
            if not lines:
                continue
            if used==len(self.layers):
                self.layers.append(Lines())
            self.layers[used].update(color,lines,line_w)
            used += 1
        while len(self.layers)>used:
            delete_temp(self.layers.pop().node)

    def draw(self, groups):
        if self.overlay is None:
            self.draw_curves(groups)
            if not cmds.about(batch=True):
                cmds.refresh(force=True)
            return
        surface = self.ui.sketch.surface
        batches,cache = [],{}
        for group in groups:
            color, paths, dots = group
            dot_r, line_w = style(group)
            tiles = isinstance(paths,Tiles)
            alpha = getattr(paths, 'alpha', 0.82) if tiles else 1.
            # VP2 colors are specified in linear space.
            tint = om.MColor(tuple((v/255.)**2.2 for v in color)+(alpha,))
            if paths:
                old = self.cache.get(id(paths))
                if old and old[0] is paths:
                    verts = old[1]
                else:
                    offset = surface.size*(.00085 if tiles else .00135)
                    lifted = {}
                    verts = om.MPointArray()
                    for line in paths:
                        for p in (line if tiles else [v for pair in zip(line,line[1:]) for v in pair]):
                            if p not in lifted:
                                lifted[p] = om.MPoint(*add(p,mul(surface.normal(p),offset)))
                            verts.append(lifted[p])
                cache[id(paths)] = paths,verts
                kind = render.MUIDrawManager.kTriangles if tiles else render.MUIDrawManager.kLines
                batches.append((tint,kind,verts,line_w))
            if dots:
                batches.append((tint,'dots',[om.MPoint(*p) for p in dots],dot_r))
        self.batches,self.cache = batches,cache
        if not cmds.about(batch=True):
            cmds.refresh(force=True)

    def eventFilter(self, obj, event):
        t, E = event.type(), C.QEvent
        if self.ui and (t==E.ApplicationDeactivate or
                (self.capture and t==E.WindowDeactivate and obj==self.capture.widget.window())):
            self.ui.reset_keys()
            if self.capture and self.ui.pending:
                self.capture = None
                self.ui.safe(self.ui.cancel_gesture)
        if t == E.Leave and self.ui and isinstance(obj,W.QWidget) and obj in self.tracking:
            self.ui.clear_hover()
        if not self.ui or t not in (E.MouseButtonPress, E.MouseButtonDblClick, E.MouseButtonRelease,
                                    E.MouseMove, E.Wheel, E.ShortcutOverride, E.KeyPress, E.KeyRelease):
            return False
        if W.QApplication.activeModalWidget() or W.QApplication.activePopupWidget():
            return False
        if obj == self.ui or (isinstance(obj, W.QWidget) and self.ui.isAncestorOf(obj)):
            return False
        key_event = t in (E.ShortcutOverride, E.KeyPress, E.KeyRelease)
        mod = event.modifiers()
        ctrl, shift, alt = [bool(mod & flag) for flag in (Q.ControlModifier, Q.ShiftModifier, Q.AltModifier)]
        if key_event:
            focus = W.QApplication.focusWidget()
            if isinstance(focus,(W.QLineEdit,W.QTextEdit,W.QPlainTextEdit,W.QAbstractSpinBox)):
                return False
            if self.ui.key_event(event):
                return True
            # Suppress competing Maya hotkeys in the editing viewport only.
            if not alt and (focus in self.tracking or obj in self.tracking):
                event.accept()
                return True
            return False
        if t == E.Wheel:
            delta = event.angleDelta().y() if hasattr(event, 'angleDelta') else event.delta()
            if shift and not alt and delta and self.ui.accepts('smaller'):
                pos = event.globalPos()
                for candidate in self.views():
                    w = candidate.widget
                    if (w == obj or (isinstance(obj, W.QWidget) and w.isAncestorOf(obj)) or
                            obj == w.window().windowHandle() or obj == w.windowHandle()):
                        if w.rect().contains(w.mapFromGlobal(pos)):
                            self.ui.safe(self.ui.key, 'larger' if delta > 0 else 'smaller')
                            event.accept()
                            return True
            return False
        if t != E.MouseMove:
            btn = event.button()
            if btn not in (Q.LeftButton, Q.RightButton, Q.MiddleButton):
                return False
            if btn == Q.MiddleButton and self.capture_button != Q.MiddleButton and self.ui.held != 'extrude':
                return False
        if event.button() == Q.RightButton and t == E.MouseButtonRelease and self.skip_right:
            self.skip_right = False
            return True
        if event.button() == Q.LeftButton and t == E.MouseButtonRelease and self.skip_left:
            self.skip_left = False
            return True
        if event.button() == Q.MiddleButton and t == E.MouseButtonRelease and self.skip_middle:
            self.skip_middle = False
            return True
        if self.capture and t in (E.MouseButtonPress, E.MouseButtonDblClick):
            other = event.button() != self.capture_button
            if other:
                if event.button() == Q.RightButton:
                    self.skip_right = True
                elif event.button() == Q.MiddleButton:
                    self.skip_middle = True
                else:
                    self.skip_left = True
                self.capture = None
                self.capture_button = None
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
            if alt and (self.ui.active_tool or pick(self.ui.sketch, self.ui.preview, view, xy) == (None,None)):
                return False
            self.capture = view
            self.capture_button = event.button()
            view.widget.setFocus()
            self.ui.pointer('press', view, xy, ctrl, shift, alt, event.button() == Q.RightButton,
                            t == E.MouseButtonDblClick, event.button() == Q.MiddleButton)
        elif t == E.MouseButtonRelease:
            if event.button() == self.capture_button:
                self.capture = None
                self.capture_button = None
                self.ui.pointer('release', view, xy)
        else:
            self.ui.pointer('move', view, xy)
        event.accept()
        return True
