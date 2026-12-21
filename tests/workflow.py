# -*- coding: utf-8 -*-
"""Integration suite. Launched only by run_host.ps1 in a new, empty host."""
from __future__ import division
import os
import sys
import traceback
from PySide2 import QtCore as C, QtGui as G, QtWidgets as W
from time import time

root = os.environ['TOPOLINE_RUN']
if sys.version_info[0] < 3 and isinstance(root, str):
    root = root.decode('mbcs')
target = os.environ['TOPOLINE_HOST']
is_maya = target == 'maya'
base = os.path.join(root, 'build', target)
app = W.QApplication.instance()
Q = C.Qt


def note(text):
    with open(base+'.txt', 'ab') as f:
        f.write((repr(text)+'\n').encode('ascii','backslashreplace'))


def load_obj():
    points, tris = [], []
    with open(os.path.join(root, '..', u'参考', 'models', 'JadeToad.obj'), 'rb') as src:
        for line in src:
            if line.startswith(b'v '):
                points.append(tuple(float(c) for c in line.split()[1:4]))
            if line.startswith(b'f '):
                tris.append(tuple(int(t.split(b'/')[0])-1 for t in line.split()[1:]))
    assert all(len(f) == 3 for f in tris)
    return points, tris


if is_maya:
    import maya.cmds as mc
    import maya.api.OpenMaya as om
    from maya.app.general.executeDroppedPythonFile import executeDroppedPythonFile
    from PySide2.QtTest import QTest

    def launch():
        assert not mc.file(q=True, sn=True) and not mc.ls(type='mesh')
        assert 'topoline_' in os.environ['MAYA_APP_DIR']
        sys.dont_write_bytecode = True
        script = os.path.join(root, u'交付物', 'TopoLine_Maya.py')
        assert executeDroppedPythonFile(script, '')
        p = app._topoline
        assert executeDroppedPythonFile(script, '') and p is app._topoline
        return p

    def setup(complex_model):
        global source
        if complex_model:
            points, tris = load_obj()
            mesh = om.MFnMesh()
            transform = mesh.create([om.MPoint(*p) for p in points], [3]*len(tris),
                                    [i for f in tris for i in f])
            source = om.MFnDagNode(transform).fullPathName()
            mc.sets(source, edit=True, forceElement='initialShadingGroup')
        else:
            source = mc.polyCube(w=20,h=20,d=10,ch=False)[0]
        mc.select(source, r=True)
        panel = next(k for k in mc.getPanel(visiblePanels=True) if mc.getPanel(typeOf=k)=='modelPanel')
        global model_panel, original_hilite
        model_panel = panel
        original_hilite = mc.modelEditor(panel, q=True, selectionHiliteDisplay=True)
        mc.lookThru(panel, 'front')
        mc.modelEditor(panel, edit=True, displayAppearance='smoothShaded', grid=False)
        mc.viewFit('front', all=True, fitFactor=.80)
        mc.refresh(force=True)
        app.processEvents()

    def activate():
        global view, window, center, span, main
        view = next(p.host.views())
        widget = view.widget
        main = widget.window()
        window = main.windowHandle()
        center = window.mapFromGlobal(widget.mapToGlobal(widget.rect().center()))
        span = int(min(widget.width(), widget.height())*.12)
        note('view '+repr((widget.size(), center, span)))

    def mouse(kind, x, y, mod=Q.NoModifier, button=Q.LeftButton):
        pt = center+C.QPoint(int(x),int(y))
        if kind == 'move':
            QTest.mouseMove(window, pt, 5)
        else:
            getattr(QTest,'mouse'+kind)(window, button, mod, pt, 5)
        app.processEvents()

    def key(k, mod=Q.NoModifier):
        QTest.keyClick(window, k, mod, 5)
        app.processEvents()

    def snap(label):
        mc.refresh(force=True)
        img = om.MImage()
        view.port.readColorBuffer(img, True)
        img.writeToFile(base+label+'.png', 'png')

    def output_count(name):
        return mc.polyEvaluate(name, face=True) if mc.objExists(name) else 0

    def total():
        return len(mc.ls(type='mesh'))

    def clean():
        assert not mc.ls(type='nurbsCurve')
        assert mc.modelEditor(model_panel,q=True,selectionHiliteDisplay=True) == original_hilite

    def depth():
        back = mc.camera(orthographic=True, position=(0,0,-100),rotation=(0,180,0))[0]
        mc.lookThru(model_panel, back)
        mc.viewFit(back,all=True,fitFactor=.80)
        mc.refresh(force=True)
        assert not any(view.visible(v) for v in p.sketch.points.values())
        snap('back')
        box_back()
        mc.lookThru(model_panel,'front')
        mc.refresh(force=True)
        mc.delete(back)
        assert all(view.visible(v) for v in p.sketch.points.values())

    def discard():
        mc.delete(source)
else:
    import ctypes as ct
    from pymxs import runtime as rt
    user = ct.WinDLL('user32')
    user.SendMessageW.argtypes = [ct.c_void_p,ct.c_uint,ct.c_size_t,ct.c_ssize_t]
    user.SendMessageW.restype = ct.c_ssize_t

    def launch():
        global accelerators
        assert not rt.objects.count and not rt.maxFileName
        accelerators = rt.enableAccelerators
        file = os.path.join(root,u'交付物','TopoLine_Max.ms')
        rt.fileIn(file)
        ui = app._topoline
        rt.fileIn(file)
        assert ui is app._topoline
        return ui

    def setup(complex_model):
        global source
        if complex_model:
            points, tris = load_obj()
            array = sys.modules['_topoline_2.maxhost'].array
            source = rt.mesh(vertices=array(rt.point3(*v) for v in points),
                             faces=array(rt.point3(a+1,b+1,c+1) for a,b,c in tris))
        else:
            source = rt.box(width=20,length=20,height=10)
        rt.convertToPoly(source)
        rt.select(source)
        rt.viewport.activeViewport = 1
        rt.viewport.setType(rt.Name('view_top'))
        rt.execute('max zoomext sel')
        rt.completeRedraw()
        app.processEvents()

    def activate():
        global hwnd, center, span, view
        hwnd = int(rt.viewport.getHWnd())
        size = rt.execute('getViewSize()')
        center = int(size.x/2), int(size.y/2)
        span = int(min(size.x,size.y)*.12)
        assert hwnd in p.host.listener.views
        view = sys.modules['_topoline_2.maxhost'].View(hwnd,p.sketch.surface,user)
        note('view '+repr((center,span,view.hit(center))))

    def mouse(kind,x,y,mod=Q.NoModifier,button=Q.LeftButton):
        pos = (center[0]+int(x)) | ((center[1]+int(y)) << 16)
        flag = 8 if mod == Q.ControlModifier else 4 if mod == Q.ShiftModifier else 0
        right = button == Q.RightButton
        if kind in ('Click','Press'):
            user.SendMessageW(hwnd,0x204 if right else 0x201,flag+(2 if right else 1),pos)
        if kind == 'move':
            user.SendMessageW(hwnd,0x200,flag+int(bool(p.host.listener.active)),pos)
        if kind in ('Click','Release'):
            user.SendMessageW(hwnd,0x205 if right else 0x202,flag,pos)
        app.processEvents()

    def key(k, mod=Q.NoModifier):
        if mod == Q.ControlModifier:
            app.sendEvent(p, G.QKeyEvent(C.QEvent.KeyPress, k, mod))
        else:
            vk = {Q.Key_Return:13,Q.Key_Escape:27,Q.Key_Backspace:8,Q.Key_Delete:46}[k]
            user.SendMessageW(hwnd,0x100,vk,0)
            user.SendMessageW(hwnd,0x101,vk,0)
        app.processEvents()

    def snap(label):
        rt.completeRedraw()
        image = rt.gw.getViewportDib()
        image.filename = base+label+'.png'
        rt.save(image)
        rt.close(image)

    def total():
        return rt.objects.count

    def output_count(name):
        obj = rt.getNodeByName(name)
        return rt.polyop.getNumFaces(obj) if obj else 0

    def clean():
        note('accelerators '+repr((accelerators,rt.enableAccelerators)))
        assert rt.enableAccelerators == accelerators
        assert not rt.topoLineData.count

    def depth():
        rt.viewport.setType(rt.Name('view_bottom'))
        rt.execute('max zoomext sel')
        rt.completeRedraw()
        assert not any(view.visible(v) for v in p.sketch.points.values())
        snap('back')
        box_back()
        rt.viewport.setType(rt.Name('view_top'))
        rt.execute('max zoomext sel')
        rt.completeRedraw()
        assert all(view.visible(v) for v in p.sketch.points.values())

    def discard():
        rt.delete(source)

    def open_stroke_escape(h):
        start = len(p.history.past)
        click(-h,-h)
        click(h,-h)
        click(h,h)
        mouse('move',-h,h)
        p.draw_hover()
        chain = list(p.sketch.chain)
        points = p.sketch.points.copy()
        edges = p.sketch.all_edges()
        assert len(chain) == 3 and len(edges) == 2 and p.preview.extra
        listener = p.host.listener
        host = sys.modules['_topoline_2.maxhost']
        calls = []
        class Guard(object):
            def __getattr__(self, name):
                calls.append(name)
                raise AssertionError(name)

        # SendMessage alone does not change the physical keyboard state.
        # Model a held key without injecting keyboard input into other apps.
        physical = listener.user.GetAsyncKeyState
        logs = list(p.logs)
        try:
            listener.user.GetAsyncKeyState = lambda vk: -32768 if vk == 27 else physical(vk)
            host.mx = Guard()
            user.SendMessageW(hwnd,0x100,27,0x10001)
            user.SendMessageW(hwnd,0x102,27,0x10001)
            user.SendMessageW(hwnd,0x100,27,0x40010001)
            mouse('move',0,0)
            listener.scan()
            assert not calls and list(p.logs) == logs, (calls,p.logs)
            assert p.sketch.chain == chain and not p.hover_timer.isActive()
            assert listener.escape_timer.isActive()
        finally:
            host.mx = rt
            listener.user.GetAsyncKeyState = physical
        user.SendMessageW(hwnd,0x101,27,0xc0010001)
        assert p.sketch.chain == chain  # No host work on the key-up stack either.
        app.processEvents()
        assert p.editing and not p.sketch.chain and not p.preview.extra
        assert p.sketch.points == points and p.sketch.edges == edges and not p.sketch.regions
        assert len(p.history.past) == start+4 and not listener.escape_timer.isActive()
        snap('escape')
        p.undo.click()
        assert p.sketch.chain == chain
        p.redo.click()
        assert not p.sketch.chain and p.sketch.edges == edges
        click(-h,h)
        assert len(p.sketch.chain) == 1 and p.sketch.all_edges() == edges
        p.undo.click()
        logs = list(p.logs)
        mouse('Press',h,h)
        mouse('move',0,h)
        assert p.gesture.mode == 'drag' and p.sketch.points != points
        user.SendMessageW(hwnd,0x100,27,0x10001)
        mouse('Release',0,h)  # No key-up delivered after losing focus.
        assert not p.pending and not listener.active and p.sketch.points == points
        assert len(p.history.past) == start+4 and list(p.logs) == logs, repr(p.logs)
        p.undo.click()
        app.sendEvent(p,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_Escape,Q.NoModifier))
        assert p.sketch.chain == chain
        app.processEvents()
        assert not p.sketch.chain and p.sketch.edges == edges and not p.sketch.regions
        while len(p.history.past) > start:
            p.travel(False)
        assert not p.sketch.points
        note('Esc: no pymxs on hold, 3 points, 2 open edges, undo/redo, new stroke and drag cancel OK')


def hold(k,down):
    if is_maya:
        (QTest.keyPress if down else QTest.keyRelease)(window,k,Q.NoModifier,5)
    else:
        user.SendMessageW(hwnd,0x100 if down else 0x101,int(k),0)
    app.processEvents()


def tool_drag(k,a,b):
    hold(k,True)
    try:
        assert p.held==('extend' if k==Q.Key_E else 'extrude'),repr((p.held,p.logs))
        drag(a,b)
    finally:
        hold(k,False)


def click(x,y,mod=Q.NoModifier, button=Q.LeftButton):
    start = (mod==Q.NoModifier and button==Q.LeftButton and not p.sketch.chain and
             not p.held and not p.active_tool)
    if start and is_maya:
        mouse('DClick',x,y)
        return
    mouse('Click', x,y,mod,button)
    if start:
        pos = (center[0]+int(x)) | ((center[1]+int(y)) << 16)
        user.SendMessageW(hwnd,0x203,1,pos)
        user.SendMessageW(hwnd,0x202,0,pos)
        app.processEvents()


def drag(a,b,mod=Q.NoModifier):
    mouse('Press', a[0],a[1],mod)
    for i in range(1, 6):
        mouse('move', a[0]+(b[0]-a[0])*i/5, a[1]+(b[1]-a[1])*i/5,mod)
    mouse('Release', b[0],b[1],mod)


def check():
    global p
    path = os.path.join(root, 'tests', 'exercises.py')
    with open(path, 'rb') as fd:
        eval(compile(fd.read(), '<exercises>', 'exec'), globals())
    prefs = C.QTemporaryDir(base+'-prefs-XXXXXX')
    assert prefs.isValid()
    C.QSettings.setPath(C.QSettings.IniFormat,C.QSettings.UserScope,prefs.path())
    p = launch()
    note('window '+repr((p.size(),p.values)))
    assert p.tabs.count() == 7 and p.render_faces.isChecked()
    assert p.values[:6] == (0,8,1.,35.,5.,.3)
    p.toggle.click()
    if p.editing or p.logs[-1][0] != 'missing':
        p.host.read()
        raise AssertionError('missing selection')
    setup(False)
    pristine = original()
    p.switch()
    assert p.editing, repr(p.logs)
    assert p.loader.objectName() == 'loaded' and p.toggle.objectName() == 'editing'
    cube_crease()
    closed_cube()
    activate()
    h = span
    region_spacing(p,W,C,click,h,shot=base)
    if not is_maya:
        open_stroke_escape(h)
    advanced_tools(h)
    edit_tools(h)
    check_transitions(p,W,C,click,h,shot=base)
    note('Adaptive 8/6 bridge and manual guides: cancel, apply, undo and redo OK')
    repair_outline(h)
    click(-h,-h)
    assert len(p.sketch.chain) == 1, repr(p.logs)
    click(0,-h)
    assert len(p.sketch.chain) == 2, ('second click', p.sketch.chain, p.held, p.active_tool, p.logs)
    key(Q.Key_Backspace)
    assert len(p.sketch.chain) == 1, ('backspace', p.sketch.chain, p.held, p.active_tool, p.logs)
    click(h,-h)
    click(h,h)
    click(-h,h)
    mouse('move',-h//2,0)
    key(Q.Key_Escape)
    assert p.editing and not p.sketch.chain and len(p.sketch.edges) == 3
    assert not p.sketch.regions and len(p.sketch.points)==4
    p.undo.click()
    assert len(p.sketch.chain)==4
    key(Q.Key_Return)
    assert len(p.sketch.regions) == 1, repr(p.logs)
    note('click, backspace, close OK '+repr(p.sketch.points))
    p.grab().save(base+'ui.png')
    snap('front')
    viewport_keys(h)
    sketch_files(h)
    layouts(h)
    brush_tools(h)
    brush_sweeps_and_weld(h)
    p.language.setCurrentIndex(1)
    p.tabs.setCurrentIndex(2)
    app.processEvents()
    p.grab().save(base+'en.png')
    p.tabs.setCurrentIndex(0)
    additional(h)
    interactions(h)
    click(0,-h)
    assert len(p.sketch.points) == 5, repr(p.logs)
    key(Q.Key_Z,Q.ControlModifier)
    assert len(p.sketch.points) == 4
    key(Q.Key_Y,Q.ControlModifier)
    assert len(p.sketch.points) == 5
    p.undo.click()
    drag((-h,-h),(-h-12,-h+8))
    new = p.sketch.points[1]
    p.undo.click()
    assert len(p.sketch.regions) == 1 and p.sketch.points[1] != new
    before = p.sketch.output()[0]
    drag((0,-h),(6,-h+4),Q.ShiftModifier)
    assert p.sketch.output()[0] != before, repr(p.logs)
    p.undo.click()
    assert p.sketch.output()[0] == before
    p.redo.click()
    assert p.sketch.output()[0] != before
    note('split, drag, brush, undo, redo OK')
    p.table.selectAll()
    p.region('rebuild')
    p.table.item(0, 1).setText('Cap')
    p.table.item(0, 4).setCheckState(Q.Checked)
    p.safe(p.region,'remove')
    assert p.logs[-1][0] == 'locked'
    p.undo.click()
    assert not p.sketch.regions['A1'].locked
    p.table.clearSelection()
    click(h,-h)
    click(2*h,-h)
    click(2*h,h)
    hover(h,h,'CLOSE')
    snap('hover')
    click(h,h)
    assert len(p.sketch.regions) == 2, repr((p.logs,p.sketch.chain))
    assert not p.sketch.chain
    p.undo.click()
    assert len(p.sketch.regions) == 1 and len(p.sketch.chain) == 3
    p.redo.click()
    assert len(p.sketch.regions) == 2 and not p.sketch.chain
    note('borrowed boundary auto-fill, history OK')
    snap('joined')
    p.table.item(1, 3).setCheckState(Q.Unchecked)
    assert len(p.sketch.output()[1]) == 64
    p.generate()
    name = p.logs[-1][1][0]
    assert output_count(name) == 64
    p.undo.click()
    assert not output_count(name), repr(p.logs)
    p.redo.click()
    assert output_count(name) == 64
    p.undo.click()
    p.undo.click()
    assert all(r.visible for r in p.sketch.regions.values())
    region_controls(p,W,G,C,base)
    note('Region list context menu, multi-select, confirmation, cancel and undo OK')
    p.table.selectAll()
    old_faces = len(p.sketch.output()[1])
    p.region('merge')
    assert len(p.sketch.regions) == 1 and len(p.sketch.output()[1]) == old_faces
    assert len(p.sketch.regions['A1'].grid.seams) == 1
    button = next(b for b in p.findChildren(W.QPushButton) if b.text()==p.t('remove') and
                  not isinstance(b.parentWidget(),W.QMessageBox))
    check_delete_dialog(p,W,G,C,button.click,True)
    assert not p.sketch.regions and not p.sketch.edges and not p.sketch.points
    p.undo.click()
    assert p.sketch.regions['A1'].name == 'Cap'
    note('lock, visibility, generation, merge, delete OK')
    invalid_selection()
    depth()
    note('Depth and picking OK')
    assert pristine == original()
    key(Q.Key_Escape)
    assert p.editing
    p.toggle.click()
    assert not p.editing and not p.toggle.objectName() and p.loader.objectName() == 'loaded'
    clean()
    discard()
    if not is_maya and os.getenv('TOPOLINE_CYLINDER_CASE'):
        cylinder_case(os.environ['TOPOLINE_CYLINDER_CASE'])
    setup(True)
    pristine = original()
    p.load()
    p.rule.setCurrentIndex(0)
    p.switch()
    activate()
    h = span//2
    for xy in ((-h,-h), (h,-h), (h,h), (-h,h)):
        click(*xy)
    click(-h,h,button=Q.RightButton)
    assert p.sketch.regions, repr((p.logs, p.sketch.chain))
    snap('toad')
    endurance()
    curved_join(h)
    vertices, faces = p.sketch.output()
    error = max(sum((i-j)**2 for i,j in zip(v,p.sketch.surface.closest(v)))**.5 for v in vertices)
    assert error < p.sketch.surface.size*.0001, error
    note('JadeToad quads %d, max surface error %g' % (len(faces),error))
    p.generate()
    assert total() == 2
    p.toggle.click()
    assert not p.editing
    p.undo.click()
    assert total() == 1, repr(p.logs)
    p.redo.click()
    assert total() == 2
    assert original() == pristine
    note('source vertices and polygon indices unchanged')
    conflict()
    p.toggle.click()
    assert p.editing
    if not is_maya:
        exiting = p.host.listener
        user.SendMessageW(hwnd,0x100,27,0x10001)
        assert exiting.escape_timer.isActive()
    p.close()
    if not is_maya:
        assert not exiting.escape_timer.isActive()
    clean()
    assert app._topoline is None
    reopened = launch_from_script()
    assert reopened is not p and not reopened.sketch and not reopened.editing
    app.processEvents()
    assert app._topoline is reopened and not reopened.sketch
    reopened.close()
    assert app._topoline is None
    note('PASS')


def launch_from_script():
    if is_maya:
        assert executeDroppedPythonFile(os.path.join(root, u'交付物', 'TopoLine_Maya.py'), '')
    else:
        rt.fileIn(os.path.join(root,u'交付物','TopoLine_Max.ms'))
    return app._topoline


def test():
    note('start')
    mode = os.getenv('TOPOLINE_MODE','regression')
    try:
        if mode=='regression':
            check()
        else:
            script = os.path.join(root,'tests','jade.py')
            with open(script,'rb') as src:
                eval(compile(src.read(),'<jade>','exec'),globals())
            jade(mode)
    except Exception:
        note(traceback.format_exc())
        if getattr(app, '_topoline', None):
            note(repr(list(app._topoline.logs)[-4:]))
            app._topoline.close()
    finally:
        if mode=='interactive':
            return
        if is_maya and 'topoline_' in os.environ['MAYA_APP_DIR']:
            mc.quit(force=True)
        if not is_maya and not rt.maxFileName:
            C.QTimer.singleShot(50, lambda: rt.execute('quitMAX #noPrompt'))


C.QTimer.singleShot(2200 if is_maya else 6000, test)
