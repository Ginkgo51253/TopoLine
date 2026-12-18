# -*- coding: utf-8 -*-
"""Extra checks on the same two dedicated viewport fixtures."""


def invalid_selection():
    old = p.sketch
    if is_maya:
        light = mc.spaceLocator()[0]
        mc.select(source, light)
        p.safe(p.load)
        assert p.logs[-1][0] == 'many'
        mc.select(light)
        p.safe(p.load)
        assert p.logs[-1][0] == 'mesh'
        mc.delete(light)
        construction = mc.polyCube(ch=True)[0]
        mc.select(construction)
        p.safe(p.load)
        assert p.logs[-1][0] == 'editable'
        mc.delete(construction)
        mc.select(source)
    else:
        helper = rt.point()
        rt.select(rt.Array(source,helper))
        p.safe(p.load)
        assert p.logs[-1][0] == 'many'
        rt.select(helper)
        p.safe(p.load)
        assert p.logs[-1][0] == 'mesh'
        rt.delete(helper)
        other = rt.box()
        rt.convertToPoly(other)
        rt.addModifier(other,rt.Bend())
        rt.select(other)
        p.safe(p.load)
        assert p.logs[-1][0] == 'editable'
        rt.delete(other)
        rt.select(source)
    assert old is p.sketch and p.editing
    note('invalid loads preserved sketch')


def additional(h):
    def choose_axis():
        dialog = W.QApplication.activeModalWidget()
        next(b for b in dialog.buttons() if b.text() == 'X').click()
    C.QTimer.singleShot(100, choose_axis)
    p.region('mirror')
    assert len(p.sketch.regions) == 2
    p.undo.click()
    assert len(p.sketch.regions) == 1
    key(Q.Key_Tab, Q.ControlModifier)
    assert p.tabs.currentIndex() == 1
    p.table.clearSelection()
    note('guide visibility '+repr([(view.project(pt),view.visible(pt)) for pt in p.sketch.points.values()]))
    click(0,0)
    assert p.sketch.selected == {'A1'}, repr((p.sketch.selected,p.sketch.chain,view.hit(center) if not is_maya else None))
    p.tabs.setCurrentIndex(0)
    p.count.setValue(4)
    assert len(p.sketch.output()[1]) == 16
    p.undo.click()
    assert p.count.value() == 8
    click(-h,-h, Q.ControlModifier)
    assert len(p.sketch.nodes) == 1
    key(Q.Key_Delete)
    assert len(p.sketch.points) == 3 and total() == 1
    p.undo.click()
    assert len(p.sketch.points) == 4
    if is_maya:
        click(-h,-h,Q.AltModifier)
    else:
        # Keep global keyboard state untouched while exercising the Alt gesture.
        xy = center[0]-h,center[1]-h
        p.pointer('press',view,xy,False,False,True,False)
        p.pointer('release',view,xy)
    assert len(p.sketch.points) == 3 and len(p.sketch.edges) == 3
    p.undo.click()
    assert len(p.sketch.points) == 4
    drag((-h-15,-h-12),(h+15,h+12))
    assert len(p.sketch.nodes) == 4
    key(Q.Key_Delete)
    assert not p.sketch.points
    p.undo.click()
    assert len(p.sketch.points) == 4
    note('mirror, tab, viewport selection, box, Ctrl, Alt, Delete, params OK')


def original():
    if is_maya:
        obj = om.MSelectionList().add(source).getDagPath(0)
        if obj.node().hasFn(om.MFn.kTransform):
            obj.extendToShape()
        mesh = om.MFnMesh(obj)
        return (tuple((v.x,v.y,v.z) for v in mesh.getPoints(om.MSpace.kWorld)),
                tuple(mesh.getVertices()[0]),tuple(mesh.getVertices()[1]))
    result = rt.execute("""(fn topoTestState obj = in coordsys world (
        #(polyop.getVerts obj #all, polyop.getFacesVerts obj #all)
    ))""")(source)
    return (tuple((v.x,v.y,v.z) for v in result[0]),tuple(tuple(f) for f in result[1]))


def conflict():
    # The test owns both the original output and its same-name replacement.
    name = p.history.past[-1][2].name
    if is_maya:
        mc.delete(name)
        new = mc.polyCube(name=name, ch=False)[0]
        assert new == name
    else:
        rt.delete(rt.getNodeByName(name))
        new = rt.box(name=name)
    p.undo.click()
    assert p.logs[-1][0] == 'conflict' and total() == 2
    assert mc.objExists(new) if is_maya else rt.isValidNode(new)
    note('same-name replacement protected')


def endurance():
    # One checkpoint per stroke, retaining the original high mesh and
    # every editable guide while grids are replaced.
    points = dict(p.sketch.points)
    model = p.sketch.surface
    before = p.sketch.output()
    start = time()
    for j in range(30):
        p.count.setValue(7 if j%2 == 0 else 8)
    elapsed = time()-start
    assert p.sketch.output() == before
    for j in range(30):
        p.travel(False)
    assert p.sketch.output() == before
    for j in range(30):
        p.travel(True)
    assert p.sketch.output() == before and points == p.sketch.points
    assert model is p.sketch.surface
    note('JadeToad 30 rebuilds %.3fs, 30 undo + 30 redo %.3fs' % (elapsed,time()-start-elapsed))
