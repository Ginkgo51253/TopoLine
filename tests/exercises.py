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


def sketch_files(h):
    original_grid = p.sketch.output()
    for cancel in (False,True):
        click(-h,-h)
        assert p.sketch.nodes == {1} and p.sketch.chain == [1]
        if cancel:
            click(0,0,button=Q.RightButton)
            assert p.sketch.nodes == {1} and not p.sketch.chain
        key(Q.Key_Delete)
        assert 1 not in p.sketch.points and not p.sketch.chain
        p.undo.click()
        assert p.sketch.nodes == {1} and p.sketch.output() == original_grid
        if cancel:
            p.undo.click()
        p.undo.click()
    assert not p.sketch.chain and not p.sketch.nodes,repr((p.sketch.chain,p.sketch.nodes,len(p.history.past)))
    click(-h,-h)
    for i in range(1,6):
        key(Q.Key_Tab,Q.ControlModifier)
        assert p.tabs.currentIndex() == i
    app.processEvents()
    p.grab().save(base+'files.png')
    path = base+u'草图.topoline'
    count = len(p.history.past)
    p.save_file(path)
    assert count == len(p.history.past)
    key(Q.Key_Tab,Q.ControlModifier)
    assert p.tabs.currentIndex() == 6 and p.render_faces.isVisible()
    key(Q.Key_Tab,Q.ControlModifier)
    assert p.tabs.currentIndex() == 0
    key(Q.Key_Delete)
    p.open_file(path)
    assert p.sketch.output()==original_grid and p.sketch.chain==[1] and p.sketch.nodes=={1}
    p.undo.click()
    assert len(p.sketch.points)==3
    p.redo.click()
    assert p.sketch.output() == original_grid
    for i in range(3):
        p.undo.click()
    assert not p.sketch.chain and not p.sketch.nodes and p.sketch.output()==original_grid
    note('Select, RMB, Delete, sketch file, undo/redo, tab cycle OK')


def cylinder_case(stem):
    """Optional local regression pair in build/ for a dedicated Max test process."""
    import json
    import math
    from collections import Counter
    assert not total() and os.path.basename(stem)==stem
    path = os.path.join(root,'build',stem)
    with open(path+'.source.json','rb') as f:
        data = json.load(f)
    array = sys.modules['_topoline_2.maxhost'].array
    obj = rt.mesh(vertices=array(rt.point3(*v) for v in data['vertices']),
                  faces=array(rt.point3(a+1,b+1,c+1) for a,b,c in data['faces']))
    rt.convertToPoly(obj)
    rt.select(obj)
    p.load()
    p.open_file(path+'.before.topoline')
    surface = p.sketch.surface
    geo = sys.modules['_topoline_2.geometry']
    p.tabs.setCurrentIndex(2)
    p.sketch.selected = {'A28','A29'}
    p.region('rebuild')
    for sector in p.sketch.chosen():
        g = sector.grid
        worst = min(geo.quad_quality([g.vertices[i] for i in f]) for f in g.faces)
        note(('Rebuilt cylinder sector',sector.key,[len(run)-1 for run in g.rims],worst))
        assert worst>.5 and min(map(len,g.rims))>=3
    p.undo.click()
    if len(p.sketch.selected)==7:
        p.region('merge')
        assert len(p.sketch.chosen()[0].parts)==7
        note(('Partial cylinder merge',len(p.sketch.chosen()[0].grid.faces)))
        p.undo.click()
    p.table.selectAll()
    count = len(p.sketch.regions)
    points = p.sketch.points.copy()
    p.region('merge')
    r, = p.sketch.regions.values()
    grid = r.grid
    assert len(r.parts)==count-1 and points==p.sketch.points
    edges = Counter(geo.edge(a,b) for face in grid.faces for a,b in geo.pairs(face))
    assert set(edges.values())=={1,2}
    assert len(grid.vertices)-len(edges)+len(grid.faces)==1
    assert len(r.loops)==1 and len(grid.seams)==36
    worst = min(geo.quad_quality([grid.vertices[i] for i in face]) for face in grid.faces)
    note(('Cylinder worst corner quality',worst))
    assert worst > .4
    assert all(geo.dot(geo.normal([grid.vertices[i] for i in face]),
                       surface.normal(geo.mean([grid.vertices[i] for i in face])))>0
               for face in grid.faces)
    note(('Cylinder merge',count,len(r.parts),len(grid.vertices),len(grid.faces),len(grid.pinned)))
    p.save_file(path+'.merged.topoline')
    p.undo.click()
    assert len(p.sketch.regions)==count
    p.open_file(path+'.merged.topoline')
    assert p.sketch.output()==(grid.vertices,grid.faces)
    p.generate()
    assert output_count(p.logs[-1][1][0])==len(grid.faces)
    p.undo.click()
    assert total()==1
    p.sketch.rebuild()
    assert len(p.sketch.output()[1])==len(grid.faces)
    p.tabs.setCurrentIndex(0)
    rt.viewport.setType(rt.Name('view_top'))
    rt.execute('max zoomext sel')
    rt.completeRedraw()
    p.switch()
    snap('cylinder')
    p.switch()
    for span in (25,65,90,120):
        def pt(angle,z,radius):
            a = math.radians(angle)
            return surface.closest((radius*math.cos(a),radius*math.sin(a),z))
        a,b = -span*.5,span*.5
        loop = [pt(a,50,5.7),pt(a,46.5,10),pt(b,46.5,10),pt(b,50,5.7)]
        g = geo.build(loop,surface,(8,True,35))
        note(('Max cylinder span',span,len(g.pinned),len(g.faces)))
        assert len(g.pinned)==9 and len(g.faces)==128
        assert len([v for v in g.vertices if v[2]<49.9999])==72
    rt.delete(obj)
    note('Cylinder save, merge, reload, generate, undo, rebuild, curved creases OK')


def check_delete_dialog(p,W,G,C,trigger,confirm=False,base=None):
    """Wait for this panel's dialog even if selection triggers a nested repaint."""
    result = []
    timer = C.QTimer(p)
    def respond():
        box = next((b for b in p.findChildren(W.QMessageBox)
                    if b.isVisible() and b.windowTitle()==p.t('remove_title')),None)
        if box is None:
            return
        timer.stop()
        result.append((box.text(),box.informativeText(),box.defaultButton().text().split(' (')[0]))
        if base:
            box.grab().save(base+'confirm.png')
        if confirm:
            next(b for b in box.buttons() if b.text().split(' (')[0]==p.t('remove')).click()
        else:
            W.QApplication.sendEvent(box,G.QKeyEvent(C.QEvent.KeyPress,C.Qt.Key_Escape,C.Qt.NoModifier))
    timer.timeout.connect(respond)
    timer.start(40)
    try:
        trigger()
    finally:
        timer.stop()
        timer.deleteLater()
    assert len(result)==1,repr(p.logs)
    return result[0]


def region_controls(p,W,G,C,base=None,modal=True):
    """Send native Qt context events to the list, including checkbox cells."""
    app,Q = W.QApplication.instance(),C.Qt
    table = p.table
    p.tabs.setCurrentWidget(table.parentWidget())
    app.processEvents()
    keys = set(p.sketch.regions)
    assert len(keys)==2

    def menu(row, action=None, col=1):
        app.processEvents()
        table.scrollToItem(table.item(row,col))
        pos = table.visualItemRect(table.item(row,col)).center()
        view = table.viewport()
        assert table.itemAt(pos) is table.item(row,col),repr((row,col,pos))
        items = {}
        timer = C.QTimer(p)
        def choose():
            # Selecting a different row may run the host event loop before
            # QMenu.exec_ opens. Wait for our own visible menu.
            popup = next((m for m in p.findChildren(W.QMenu) if m.isVisible()),None)
            if popup is None:
                return
            timer.stop()
            entries = {a.data():a for a in popup.actions() if not a.isSeparator()}
            items.update((k,v.isEnabled()) for k,v in entries.items())
            if base and action=='hide':
                popup.grab().save(base+'menu.png')
            if action is None or not items.get(action):
                popup.close()
                return
            popup.setActiveAction(entries[action])
            app.sendEvent(popup,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_Return,Q.NoModifier))
        for kind,buttons in ((C.QEvent.MouseButtonPress,Q.RightButton),(C.QEvent.MouseButtonRelease,Q.NoButton)):
            app.sendEvent(view,G.QMouseEvent(kind,C.QPointF(pos),Q.RightButton,buttons,Q.NoModifier))
        timer.timeout.connect(choose)
        timer.start(40)
        try:
            app.sendEvent(view,G.QContextMenuEvent(G.QContextMenuEvent.Mouse,pos,view.mapToGlobal(pos)))
        finally:
            timer.stop()
            timer.deleteLater()
        assert items and (not action or items.get(action)), repr((items,p.logs))
        return items

    table.selectRow(1)
    assert set(menu(0)) == {'hide','lock','mirror','remove','rebuild','region_rule'}
    assert p.sketch.selected == {table.item(0,0).text()}
    table.selectAll()
    before = len(p.history.past)
    assert menu(1,'hide',3)['merge']
    assert p.sketch.selected==keys and all(not r.visible for r in p.sketch.chosen())
    assert len(p.history.past)==before+1 and not p.sketch.visible()[0]
    p.undo.click()
    assert all(r.visible for r in p.sketch.chosen())
    p.redo.click()
    menu(0,'show')
    menu(1,'lock',4)
    assert all(r.locked for r in p.sketch.chosen(locked=True))
    locked = menu(0,'unlock')
    assert not any(locked[k] for k in ('merge','remove','rebuild','region_rule'))
    assert all(not r.locked for r in p.sketch.chosen())
    table.item(0,3).setCheckState(Q.Unchecked)
    table.item(0,4).setCheckState(Q.Checked)
    assert {'hide','show','lock','unlock'} <= set(menu(1))
    menu(1,'unlock')
    menu(0,'show')
    old = [r.grid for r in p.sketch.chosen()]
    menu(0,'rebuild')
    assert all(r.grid is not g for r,g in zip(p.sketch.chosen(),old))
    p.undo.click()
    if not modal:
        p.tabs.setCurrentIndex(0)
        return
    before = len(p.history.past)
    def delete_key():
        app.sendEvent(table,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_Delete,Q.NoModifier))
    prompt = check_delete_dialog(p,W,G,C,delete_key)
    assert prompt[2]==p.t('cancel') and all(k in prompt[1] for k in keys)
    check_delete_dialog(p,W,G,C,lambda:p.key('delete'))
    assert len(p.history.past)==before and p.sketch.selected==keys
    check_delete_dialog(p,W,G,C,lambda:menu(0,'remove'),True,base)
    assert not p.sketch.regions and not p.sketch.edges and not p.sketch.points
    assert len(p.history.past)==before+1
    p.undo.click()
    assert p.sketch.selected==keys and set(p.sketch.regions)==keys
    menu(1,'merge')
    assert len(p.sketch.regions)==1
    p.undo.click()
    p.tabs.setCurrentIndex(0)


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
    key(Q.Key_Tab, Q.ControlModifier)
    assert p.tabs.currentIndex() == 2
    p.table.clearSelection()
    note('guide visibility '+repr([(view.project(pt),view.visible(pt)) for pt in p.sketch.points.values()]))
    p.table.selectAll()
    assert p.sketch.selected == {'A1'}, repr((p.sketch.selected,p.sketch.chain,view.hit(center) if not is_maya else None))
    white = sys.modules['_topoline_2.interaction'].WHITE
    assert any(c == white and len(lines)==len(dots)==4 for c,lines,dots in p.preview.base)
    snap('selected')
    p.tabs.setCurrentIndex(0)
    assert any(c == white for c,lines,dots in p.preview.base)
    p.table.clearSelection()
    key(Q.Key_A,Q.ControlModifier)
    assert p.sketch.nodes == set(p.sketch.points) and not p.sketch.lines
    saved = p.sketch.points.copy()
    before = len(p.history.past)
    drag((0,-h),(12,-h+8),Q.ControlModifier)
    moved = p.sketch.points.copy()
    assert set(moved)==set(saved) and all(moved[i]!=q for i,q in saved.items()), repr((moved,saved,p.logs))
    assert p.sketch.selection()==(set(saved),set()) and not p.sketch.chain
    assert len(p.history.past)==before+1 and len(p.sketch.output()[1])==64
    p.undo.click()
    assert p.sketch.points==saved and p.sketch.nodes==set(saved)
    p.redo.click()
    assert p.sketch.points==moved and p.sketch.nodes==set(saved)
    p.undo.click()
    p.undo.click()
    assert not p.sketch.nodes
    click(-h,h,Q.ControlModifier)
    click(0,-h,Q.ControlModifier)
    a,b,c,d = sorted(saved)
    mixed = {d},{(a,b)}
    assert p.sketch.selection()==mixed, repr(p.sketch.selection())
    drag((-h,-h),(-h+9,-h+6))
    assert {i for i,q in saved.items() if p.sketch.points[i]!=q}=={a,b,d}
    assert p.sketch.selection()==mixed and not p.sketch.chain
    p.undo.click()
    assert p.sketch.points==saved and p.sketch.selection()==mixed
    p.undo.click()
    p.undo.click()
    note('Ctrl+A, Ctrl drag across a selected span, mixed point/edge endpoint drag, undo and redo OK')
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
        xy = view.widget.rect().center()+C.QPoint(0,-h)
        xy = xy.x(),xy.y()
    else:
        xy = center[0],center[1]-h
    p.hover(view,xy,False,False,True)
    p.draw_hover()
    assert p.minus.isVisible() and p.preview.extra and p.preview.extra[0][1] and not p.preview.extra[0][2], (
        p.minus.isVisible(),p.tabs.currentIndex(),xy,p.preview.extra,p.last_hover)
    snap('alt')
    if is_maya:
        click(0,-h,Q.AltModifier)
    else:
        p.pointer('press',view,xy,False,False,True,False)
        p.pointer('release',view,xy)
    assert not p.sketch.regions and len(p.sketch.edges)==3 and len(p.sketch.points)==4
    p.undo.click()
    assert len(p.sketch.regions)==1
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


def repair_outline(h):
    for x,y in ((-h,-h),(h,h),(-h,h),(h,-h),(-h,-h)):
        click(x,y)
    assert 'A1' in p.sketch.regions and not p.sketch.chain and not p.sketch.regions['A1'].grid, (
        p.sketch.chain,p.sketch.points,list(p.sketch.regions),p.logs)
    drag((h,h),(-h-h//2,0))
    assert p.sketch.regions['A1'].grid and p.sketch.output()[1], repr(p.logs)
    p.undo.click()
    assert not p.sketch.regions['A1'].grid
    p.redo.click()
    assert p.sketch.regions['A1'].grid
    for _ in range(6):
        p.undo.click()
    assert not p.sketch.points and not p.sketch.regions and p.editing
    note('Closed unfilled loop, repaired by dragging, undo/redo OK')


def viewport_keys(h):
    count = len(p.history.past)
    original = p.sketch.output()
    p.tabs.setCurrentIndex(6)
    tiles = sys.modules['_topoline_2.interaction'].Tiles
    def filled():
        return any(isinstance(entry[0],tiles) for entry in p.host.cache.values())
    assert p.preview.tiles and filled()
    p.render_faces.click()
    app.processEvents()
    assert p.host.cache and not filled() and not p.preview.tiles
    assert p.sketch.output()==original and len(p.history.past)==count
    p.grab().save(base+'settings.png')
    snap('wire')
    x = max(4,h//8)
    hold(Q.Key_F,True)
    click(x,x)
    hold(Q.Key_F,False)
    assert len(p.sketch.faces)==1 and not p.held,repr((p.held,p.sketch.faces,p.logs))
    key(Q.Key_Escape)
    assert len(p.sketch.faces)==1
    snap('face')
    assert not filled()
    p.render_faces.click()
    assert filled() and len(p.sketch.faces)==1
    note('Settings: wire preview, face picking and fill restoration OK')
    drag((x,x),(x+5,x))
    assert p.sketch.output()!=original,repr(p.logs)
    p.undo.click()
    key(Q.Key_Delete)
    assert len(p.sketch.output()[1])==63
    p.table.selectAll()
    cut = p.sketch.output()
    for k in (Q.Key_C,Q.Key_Y):
        seen = []
        timer = C.QTimer(p)
        def respond():
            dialog = next((w for w in p.findChildren(W.QMessageBox) if w.isVisible()),None)
            if dialog is None:
                return
            timer.stop()
            seen.append(dialog.text())
            dialog.grab().save(base+'-repave.png')
            app.sendEvent(dialog.focusWidget() or dialog,G.QKeyEvent(C.QEvent.KeyPress,k,Q.NoModifier))
            if dialog.isVisible():
                dialog.reject()
                seen.append('ignored')
        timer.timeout.connect(respond)
        timer.start(40)
        try:
            p.region('rebuild')
        finally:
            timer.stop()
            timer.deleteLater()
        assert len(seen)==1 and 'A1' in seen[0],repr(seen)
        if k==Q.Key_C:
            assert p.sketch.output()==cut
        else:
            assert len(p.sketch.output()[1])==64
    p.undo.click()
    assert p.sketch.output()==cut
    p.undo.click()
    p.undo.click()
    p.undo.click()
    assert len(p.history.past)==count and p.sketch.output()==original
    hold(Q.Key_B,True)
    assert p.wheel.isVisible()
    p.wheel.grab().save(base+'wheel.png')
    hold(Q.Key_B,False)
    assert not p.wheel.isVisible()
    p.choose_brush('relax')
    p.tabs.setCurrentIndex(0)
    note('F face, Esc keeps selection, move/delete/undo, C/Y repave protection, B menu OK')


def brush_tools(h):
    original = p.sketch.output()
    points = p.sketch.points.copy()
    p.tabs.setCurrentIndex(1)
    for tool,x,y in (('relax',0,-h),('density',h//8,0),('grab',0,-h),
                     ('push',-h+max(2,h//9),-h),('vertex',-h,2*h)):
        p.brush_buttons[tool].click()
        app.processEvents()
        assert p.tool == tool and sum(b.isChecked() for b in p.brush_buttons.values()) == 1
        if tool in ('density','vertex'):
            p.grab().save(base+tool+'.png')
        before = len(p.history.past)
        if tool == 'vertex':
            drag((x,y),(h,y),Q.ShiftModifier)
            assert not p.sketch.chain and len(p.sketch.points)>6
            assert len(p.sketch.edges)==len(p.sketch.points)-1
        elif tool == 'push':
            click(x,y,Q.ShiftModifier)
            assert points != p.sketch.points and p.sketch.output() != original, repr((tool,p.logs))
        else:
            if tool == 'grab':
                drag((x,y),(x,y+max(3,h//9)),Q.ShiftModifier)
            else:
                click(x,y,Q.ShiftModifier)
            assert points == p.sketch.points and p.sketch.output() != original, repr((tool,p.logs))
        assert len(p.history.past) == before+1, repr((tool,p.logs))
        p.undo.click()
        assert p.sketch.output() == original and p.sketch.points == points
        note('Brush '+tool+' and single-step undo OK')
    p.brush_buttons['relax'].click()
    p.tabs.setCurrentIndex(0)


def advanced_tools(h):
    before = len(p.history.past)
    def restore():
        while len(p.history.past) > before:
            p.travel(False)
        assert not p.sketch.points

    click(-h,0)
    click(0,0)
    key(Q.Key_Escape)
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['extend'].click()
    click(-h,0)
    click(0,0,Q.ControlModifier)
    assert p.sketch.nodes == {1,2}, repr((p.sketch.nodes,p.logs))
    tool_drag(Q.Key_E,(-h,0),(h,0))
    assert len(p.sketch.points)==4 and p.sketch.nodes=={3,4}, repr((p.sketch.points,p.logs))
    p.undo.click()
    assert len(p.sketch.points)==2 and p.sketch.nodes=={1,2}
    p.advanced_buttons['extrude'].click()
    p.copy_rows.setValue(3)
    tool_drag(Q.Key_D,(0,0),(0,h))
    assert len(p.sketch.output()[1])==3 and p.sketch.nodes=={3,4}
    tool_drag(Q.Key_D,(0,0),(0,h))
    assert len(p.sketch.output()[1])==6 and p.sketch.nodes=={5,6}
    note('Advanced selection, continuous extend and two 3-row strips OK')
    restore()
    p.tabs.setCurrentIndex(0)
    for pt in ((0,-h),(h,-h),(h,h),(0,h),(0,-h),(-2*h,0),(-3*h//4,0)):
        click(*pt)
    key(Q.Key_Escape)
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['extend'].click()
    click(-2*h,0)
    click(-3*h//4,0,Q.ControlModifier)
    assert p.sketch.nodes=={5,6},repr((p.sketch.points,p.logs))
    start = p.sketch.output()
    for answer in ('separate','join'):
        replies = []
        timer = C.QTimer(p)
        def reply():
            box = next((w for w in p.findChildren(W.QMessageBox) if w.isVisible()
                        and w.windowTitle()==p.t('join')),None)
            if not box:
                return
            timer.stop()
            replies.append((box.defaultButton().text().split(' (')[0],'A1' in box.text()))
            box.grab().save(base+'join.png')
            next(b for b in box.buttons() if b.text().split(' (')[0]==p.t(answer)).click()
        timer.timeout.connect(reply)
        timer.start(50)
        try:
            tool_drag(Q.Key_E,(-h,0),(h,0))
        finally:
            timer.stop()
            timer.deleteLater()
        assert replies==[(p.t('separate'),True)],repr((replies,p.logs))
        if answer=='join':
            assert p.sketch.nodes=={6,7} and 7 in p.sketch.regions['A1'].nodes,repr(p.logs)
        else:
            assert 7 in p.sketch.points and 7 not in p.sketch.regions['A1'].nodes,repr(p.logs)
        p.undo.click()
        assert p.sketch.nodes=={5,6} and p.sketch.output()==start
    note('Region boundary insertion dialog, keep separate, confirm, undo OK')
    restore()
    p.advanced_buttons['section'].click()
    p.method.setCurrentIndex(3)
    p.loop_count.setValue(12)
    p.ring_rows.setValue(3)
    assert p.ring_mirror.isEnabled() and p.ring_mirror.isChecked()
    app.processEvents()
    p.grab().save(base+'ring-mirror.png')
    click(h//3,0)
    assert p.ring_session is not None and p.ring_session.ring_count==1
    ring = list(p.ring_session.active_draft.points.values())
    assert len(ring)==12 and all(sum(abs(q[i]-p.sketch.surface.center[i])<1.e-5
                                    for q in ring)==2 for i in (0,2)),repr((ring,p.logs))
    assert not p.sketch.regions and p.active_tool=='section'
    app.processEvents()
    p.grab().save(base+'axis-snap.png')
    for bands in (1,2):
        drag((0,0),(h,h))
        assert p.ring_session is not None and p.ring_session.band_count==bands,repr((p.logs,p.ring_session.ring_count))
        draft = p.ring_session.active_draft
        grid = draft.regions['A%d'%draft.serial].grid
        assert len(grid.faces)==36
        levels = set(round(q[1],4) for q in grid.vertices)
        assert len(levels)==4,repr(levels)
        for level in levels:
            band = [q for q in grid.vertices if round(q[1],4)==level]
            assert len(band)==12 and all(sum(abs(q[i]-p.sketch.surface.center[i])<1.e-5
                                            for q in band)==2 for i in (0,2)),repr(band)
    p.ring_back()
    assert p.ring_session.band_count==1
    p.ring_back()
    assert p.ring_session.band_count==0 and p.ring_session.ring_count==1
    drag((0,0),(h,h))
    assert p.ring_session.band_count==1
    p.commit_ring()
    assert len(p.sketch.regions)==1 and len(p.sketch.output()[1])==36
    p.undo.click()
    assert not p.sketch.regions and not p.sketch.points
    p.redo.click()
    assert len(p.sketch.regions)==1
    restore()
    note('Ring session Y mirror, diagonal drags, step back, commit, undo/redo OK')
    for method in (3,5):
        p.advanced_buttons['section'].click()
        p.method.setCurrentIndex(method)
        p.loop_count.setValue(10)
        p.ring_rows.setValue(1)
        app.processEvents()
        p.grab().save(base+'advanced.png')
        if method == 5:
            drag((h//3,0),(h//3,h))
        else:
            click(h//3,0)
        assert p.ring_session is not None and p.ring_session.ring_count==1
        assert len(p.ring_session.active_draft.nodes)==10 and not p.sketch.regions
        p.commit_ring()
        assert len(p.sketch.nodes)==10 and not p.sketch.regions, repr((p.sketch.nodes,p.logs))
        tool_drag(Q.Key_D,(0,0),(0,h))
        assert len(p.sketch.regions)==1 and len(p.sketch.output()[1])==10, repr(p.logs)
        assert len(p.sketch.nodes)==10
        restore()
    p.tabs.setCurrentIndex(0)
    note('Fixed and manual ring sessions, commit, 10-quad belt, undo OK')


def region_spacing(panel,widgets,core,click_at,h,modal=True,shot=None):
    before = len(panel.history.past)
    panel.tabs.setCurrentIndex(0)
    panel.rule.setCurrentIndex(1)
    assert not panel.sketch.points
    for pt in ((-h,-h),(0,-h),(0,h),(-h,h),(-h,-h),(0,-h),(h,-h),(h,h),(0,h)):
        click_at(*pt)
    panel.tabs.setCurrentIndex(2)
    panel.table.selectRow(1)
    s = panel.sketch
    assert s.selected=={'A2'} and len(s.regions)==2,repr((panel.logs,s.chain))
    a,b = s.regions['A1'].grid,s.regions['A2'].grid
    count = len(panel.history.past)
    def show_rule(accept,coordinate=False):
        info = []
        timer = core.QTimer(panel)
        def reply():
            dlg = next((w for w in panel.findChildren(widgets.QDialog)
                        if w.isVisible() and hasattr(w,'candidate')),None)
            if not dlg:
                return
            timer.stop()
            try:
                if coordinate:
                    dlg.action.setCurrentIndex(1)
                else:
                    dlg.method.setCurrentIndex(1)
                    dlg.count.setValue(12)
                dlg.preview.click()
                info.append((dlg.status.text(),dlg.candidate is not None))
                if shot and not coordinate and len(panel.sketch.regions)==2:
                    dlg.grab().save(shot+'-region-rule.png')
                if accept and dlg.candidate:
                    dlg.apply.click()
                else:
                    dlg.cancel.click()
            finally:
                if dlg.isVisible():
                    dlg.reject()
        timer.timeout.connect(reply)
        timer.start(50)
        try:
            panel.region('region_rule')
        finally:
            timer.stop()
            timer.deleteLater()
        assert len(info)==1 and info[0][1],repr(info)
    if modal:
        show_rule(False)
        assert len(panel.history.past)==count and s.regions['A2'].grid is b
        show_rule(True)
    else:
        from topoline.rule_ui import RuleDialog
        dlg = RuleDialog(panel)
        dlg.method.setCurrentIndex(1)
        dlg.count.setValue(12)
        assert dlg.calculate() and s.regions['A2'].grid is b
        frame = panel.frame()
        s.__dict__.update(dlg.candidate.__dict__)
        dlg.deleteLater()
        panel.remember(frame)
        panel.refresh()
    assert len(panel.history.past)==count+1 and s.regions['A1'].grid is a
    assert s.regions['A2'].rules[0].amount==12
    g = s.regions['A2'].grid
    assert len(g.faces)==118 and g.adaptive and sorted(len(p)-1 for p in g.rims)==[8,12,12,12]
    panel.undo.click()
    assert panel.sketch.regions['A2'].grid is b and panel.sketch.regions['A2'].rules[0].amount==8
    panel.redo.click()
    if shot:
        panel.grab().save(shot+'-region-list.png')
        panel.save_file(shot+'-rules.topoline')
        panel.open_file(shot+'-rules.topoline')
        a = panel.sketch.regions['A1'].grid
    panel.region('rebuild')
    s = panel.sketch
    assert s.regions['A1'].grid is a and s.regions['A2'].grid.faces==g.faces
    assert s.regions['A2'].grid.adaptive and s.regions['A2'].rules[0].amount==12
    if shot:
        snap('-region-grid')
    panel.table.selectAll()
    if modal:
        show_rule(True,True)
        assert all(r.grid.adaptive for r in s.regions.values())
        panel.undo.click()
    panel.region('merge')
    assert len(panel.sketch.regions)==1 and len(panel.sketch.output()[1])==182
    if shot:
        panel.generate()
        name = panel.logs[-1][1][0]
        assert output_count(name)==182
        panel.undo.click()
        assert output_count(name)==0
        note('Region 8/12: cancel, apply, rebuild, reload, coordinate, merge, output 182 quads, undo OK')
    while len(panel.history.past)>before:
        panel.travel(False)
    assert not panel.sketch.points
    panel.tabs.setCurrentIndex(0)
    if modal:
        for pt in ((-h,-h),(h,-h),(h,h),(-h,h),(-h,-h),
                   (h,-h),(2*h,-h),(2*h,h),(h,h),(-h,h),(-2*h,h),(-2*h,-h),(-h,-h)):
            click_at(*pt)
        for extra,faces in (((),116),(((h,h),(h,2*h),(-h,2*h),(-h,h),
                                      (-h,-h),(-h,-2*h),(h,-2*h),(h,-h)),128)):
            for pt in extra:
                click_at(*pt)
            panel.tabs.setCurrentIndex(2)
            panel.table.selectRow(0)
            s = panel.sketch
            others = [r.grid for r in s.regions.values() if r.key!='A1']
            show_rule(True)
            center = s.regions['A1'].grid
            assert len(center.faces)==faces and center.adaptive,repr((panel.logs,len(center.faces)))
            assert others==[r.grid for r in s.regions.values() if r.key!='A1']
            if shot:
                snap('-region-'+str(faces))
            panel.undo.click()
            panel.tabs.setCurrentIndex(0)
        while len(panel.history.past)>before:
            panel.travel(False)
        if shot:
            note('Opposite rims and four fixed rims: 116 and 128 quads, neighbors untouched OK')


def check_transitions(panel,widgets,core,click_at,h,modal=True,shot=None):
    before = len(panel.history.past)
    panel.tabs.setCurrentIndex(0)
    panel.rule.setCurrentIndex(1)
    assert not panel.sketch.points
    for a,b in ((-2*h,-h//2),(h//2,2*h)):
        for pt in ((a,-h),(b,-h),(b,h),(a,h),(a,-h)):
            click_at(*pt)
    panel.sketch.regions['A1'].locked = True
    panel.sketch.select_regions({'A2'})
    panel.select_latest_region('A2')
    panel.count.setValue(6)
    panel.sketch.select_regions(set())
    panel.active_region = None
    panel.sketch.regions['A1'].locked = False
    original = panel.sketch.output()
    assert len(original[1])==100,repr(panel.logs)
    def respond(action,allow,manual):
        records = []
        timer = core.QTimer(panel)
        def reply():
            box = next((w for w in panel.findChildren(widgets.QMessageBox) if w.isVisible()),None)
            if not box:
                return
            timer.stop()
            records.append((box.defaultButton().text().split(' (')[0],box.text()))
            if shot:
                box.grab().save(shot+('-guide-confirm.png' if manual else '-adaptive-confirm.png'))
            choice = panel.t('apply_transition' if allow else 'cancel')
            next((b for b in box.buttons() if b.text().split(' (')[0]==choice),box.defaultButton()).click()
        if modal:
            timer.timeout.connect(reply)
            timer.start(30)
        else:
            def choose(changes,manual=False):
                records.append((panel.t('cancel'),repr(changes)))
                return allow
            panel.confirm_transition = choose
        try:
            action()
        finally:
            timer.stop()
            timer.deleteLater()
            if not modal:
                del panel.confirm_transition
        assert len(records)==1 and records[0][0]==panel.t('cancel'),repr((records,panel.logs))
        assert '6' in records[0][1] and '8' in records[0][1],repr(records)
    panel.tabs.setCurrentIndex(3)
    panel.advanced_buttons['bridge'].click()
    panel.bridge_merge.setChecked(False)
    click_at(-h//2,0)
    panel.set_first.click()
    panel.group_dialog.confirm_btn.click()
    click_at(h//2,0)
    assert panel.stage.result and panel.stage.result.transitions,repr(panel.edit_status.text())
    panel.bridge_mode.setCurrentIndex(1)
    assert panel.stage.result.unused==2 and not panel.stage.result.transitions
    panel.bridge_mode.setCurrentIndex(0)
    assert panel.stage.result.unused==0
    if shot:
        panel.grab().save(shot+'-adaptive.png')
    saved = len(panel.history.past)
    respond(panel.apply_edit.click,False,False)
    assert panel.stage.result and panel.sketch.output()==original and len(panel.history.past)==saved
    respond(panel.apply_edit.click,True,False)
    assert len(panel.sketch.regions)==3 and len(panel.history.past)==saved+1
    panel.undo.click()
    assert panel.sketch.output()==original
    panel.bridge_merge.setChecked(True)
    panel.tabs.setCurrentIndex(0)
    for pt in ((-h//2,-h),(h//2,-h),(-h//2,h)):
        click_at(*pt)
    saved = len(panel.history.past)
    pending = list(panel.sketch.chain)
    last = lambda:click_at(h//2,h)
    respond(last,False,True)
    assert panel.sketch.chain==pending and panel.sketch.output()==original
    assert len(panel.history.past)==saved
    respond(last,True,True)
    assert len(panel.sketch.regions)==3 and len(panel.history.past)==saved+1
    assert sorted(len(r)-1 for r in panel.sketch.regions['A3'].grid.rims)==[6,6,6,8]
    after = panel.sketch.output()
    panel.undo.click()
    assert panel.sketch.output()==original and panel.sketch.chain==pending
    panel.redo.click()
    assert panel.sketch.output()==after
    while len(panel.history.past)>before:
        panel.travel(False)
    assert not panel.sketch.points and panel.count.value()==8


def edit_tools(h):
    before = len(p.history.past)
    for a,b in ((-2*h,-h//2),(h//2,2*h)):
        for pt in ((a,-h),(b,-h),(b,h),(a,h),(a,-h)):
            click(*pt)
    assert len(p.sketch.regions)==2,repr(p.logs)
    original = p.sketch.output()
    p.tabs.setCurrentIndex(3)
    for tool in ('join_weld','bridge'):
        p.advanced_buttons[tool].click()
        click(-h//2,0)
        if tool=='bridge':
            p.set_first.click()
            p.group_dialog.confirm_btn.click()
        else:
            assert not p.apply_edit.isEnabled() and p.stage.first
        click(h//2,0)
        assert p.apply_edit.isEnabled(), repr((p.edit_status.text(),p.logs))
        app.processEvents()
        p.grab().save(base+tool+'.png')
        saved = len(p.history.past)
        for answer in ('cancel','merge'):
            replies = []
            timer = C.QTimer(p)
            def reply():
                box = next((w for w in p.findChildren(W.QMessageBox) if w.isVisible()),None)
                if not box:
                    return
                timer.stop()
                replies.append((box.defaultButton().text().split(' (')[0],box.informativeText()))
                box.grab().save(base+tool+'-question.png')
                next(b for b in box.buttons() if b.text().split(' (')[0]==p.t(answer)).click()
            timer.timeout.connect(reply)
            timer.start(50)
            try:
                p.apply_edit.click()
            finally:
                timer.stop()
                timer.deleteLater()
            assert len(replies)==1 and replies[0][0]==p.t('cancel'),repr(replies)
            assert all(k in replies[0][1] for k in ('A1','A2')),repr(replies)
            if answer=='merge':
                assert len(p.sketch.regions)==1 and len(p.history.past)==saved+1
                assert not p.sketch.nodes and not p.sketch.lines
                verts,faces = p.sketch.output()
                assert len(verts)==(153 if tool=='join_weld' else 153+9*((len(faces)-128)//8))
                p.generate()
                name = p.logs[-1][1][0]
                actual = (mc.polyEvaluate(name,vertex=True) if is_maya else
                          rt.polyop.getNumVerts(rt.getNodeByName(name)))
                assert actual==len(verts) and output_count(name)==len(faces)
                note((tool,'generated V/F',actual,len(faces)))
                p.undo.click()
                assert output_count(name)==0
                p.undo.click()
            else:
                assert p.stage and p.stage.result and len(p.history.past)==saved
            assert p.sketch.output()==original
        note(tool+' merge prompt cancel, apply, undo OK')
    p.advanced_buttons['bridge'].click()
    click(-h//2,0)
    p.bridge_merge.setChecked(False)
    drag((-h//2,0),(h//2,0),Q.ShiftModifier)
    assert p.stage.result and p.stage.second=={5,8},repr((p.logs,p.edit_status.text()))
    assert not p.stage.result.merges
    p.apply_edit.click()
    assert len(p.sketch.regions)==3
    assert not p.sketch.nodes and not p.sketch.lines
    p.undo.click()
    assert p.sketch.output()==original
    p.bridge_merge.setChecked(True)
    note('Drag snap, keep regions, undo OK')
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['grab'].click()
    drag((-5*h//4,0),(-5*h//4,h//5),Q.ShiftModifier)
    disturbed = p.sketch.output()
    assert original!=disturbed
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['auto_relax'].click()
    click(-h,0)
    p.degree.setValue(0)
    assert p.stage.result.draft.output()==disturbed
    p.degree.setValue(65)
    relaxed = p.stage.result.draft.output()
    assert relaxed!=disturbed and p.sketch.output()==disturbed
    app.processEvents()
    p.grab().save(base+'relax-area.png')
    key(Q.Key_Escape)
    assert not p.stage and p.sketch.output()==disturbed
    p.advanced_buttons['auto_relax'].click()
    click(-h,0)
    p.apply_edit.click()
    assert p.sketch.output()==relaxed
    assert not p.sketch.nodes and not p.sketch.lines
    p.undo.click()
    assert p.sketch.output()==disturbed
    p.set_values(p.defaults)
    p.tabs.setCurrentIndex(0)
    while len(p.history.past)>before:
        p.travel(False)
    assert not p.sketch.points
    note('Whole-region preview, cancel, apply, undo OK')


def brush_sweeps_and_weld(h):
    original = p.sketch.output()
    points = p.sketch.points.copy()
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['grab'].click()
    mouse('Press',-h,0,Q.ShiftModifier)
    assert p.gesture.mode=='brush' and p.gesture.stroke.tool=='grab', repr((p.held,p.gesture.mode,p.logs))
    if not is_maya:
        # A synthetic buttonless move after capture must not change the stroke.
        start = p.gesture.path_xy
        user.SendMessageW(hwnd,0x200,0,center[0] | ((center[1]+2*h)<<16))
        assert p.gesture.path_xy==start
    mouse('Release',h,0,Q.ShiftModifier)
    before = original[0]
    after = p.sketch.output()[0]
    middle = min(range(len(before)),key=lambda i:sum((x-y)**2 for x,y in
                 zip(before[i],tuple(sum(axis)/4. for axis in zip(*points.values())))))
    assert before[middle] != after[middle], repr((before[middle],after[middle],p.logs))
    p.undo.click()
    assert p.sketch.output() == original
    p.brush_buttons['relax'].click()
    mouse('Press',0,-h,Q.ShiftModifier)
    first = p.sketch.output()
    loop = C.QEventLoop()
    C.QTimer.singleShot(280,loop.quit)
    loop.exec_()
    assert p.sketch.output() != first and p.brush_timer.isActive()
    mouse('Release',0,-h)
    assert not p.brush_timer.isActive()
    p.undo.click()
    assert p.sketch.output() == original
    note('Fast sweep, stationary repeat, release and undo OK')

    def release_near(x,y,answer):
        replies = []
        timer = C.QTimer(p)
        def reply():
            box = next((w for w in p.findChildren(W.QMessageBox) if w.isVisible()
                        and w.windowTitle()==p.t('weld')),None)
            if box is None:
                return
            timer.stop()
            replies.append(box.defaultButton().text().split(' (')[0])
            box.grab().save(base+'weld.png')
            next(b for b in box.buttons() if b.text().split(' (')[0]==p.t(answer)).click()
        timer.timeout.connect(reply)
        timer.start(50)
        try:
            mouse('Release',x,y)
        finally:
            timer.stop()
            timer.deleteLater()
        assert replies == [p.t('separate')], repr((replies,p.logs))

    p.tabs.setCurrentIndex(0)
    mouse('Press',-h,-h)
    mouse('move',-h,h)
    release_near(-h,h,'weld')
    assert len(p.sketch.points) == 3 and len(p.sketch.edges) == 3
    p.undo.click()
    assert p.sketch.points == points and p.sketch.output() == original
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['vertex'].click()
    for answer in ('separate','weld'):
        mouse('Press',-h,h,Q.ShiftModifier)
        mouse('move',-h,2*h)
        mouse('move',h,2*h)
        release_near(h,h+3,answer)
        assert len(p.sketch.regions) == (2 if answer == 'weld' else 1), repr(p.logs)
        p.undo.click()
        assert p.sketch.points == points and p.sketch.output() == original
    p.brush_buttons['relax'].click()
    p.tabs.setCurrentIndex(0)
    note('Drag and vertex stroke merge dialogs, separate, merge and undo OK')


def layouts(h):
    old = p.sketch.regions['A1'].grid
    p.rule.setCurrentIndex(1)
    assert p.spacing.isVisible() and not p.count.isVisible()
    p.spacing.setValue(.73)
    app.processEvents()
    p.grab().save(base+'size.png')
    assert p.sketch.settings[1] is False
    width = max(pt[0] for pt in p.sketch.points.values())-min(pt[0] for pt in p.sketch.points.values())
    steps = int(width/p.sketch.settings[0]+.5)
    assert len(p.sketch.output()[1])==steps*steps, (width,p.sketch.settings,steps,len(p.sketch.output()[1]))
    p.undo.click()
    p.undo.click()
    assert p.count.isVisible() and p.sketch.regions['A1'].grid is old
    k = h//2
    for x,y in ((-k,-k),(k,-k),(k,k),(-k,k)):
        click(x,y)
        assert p.sketch.regions['A1'].grid is old
    click(-k,-k)
    outer = p.sketch.regions['A1']
    assert len(outer.loops)==2 and p.sketch.regions['A2'].grid, repr(p.logs)
    snap('inset')
    p.undo.click()
    assert p.sketch.regions['A1'].grid is old and len(p.sketch.chain)==4
    for _ in range(4):
        p.undo.click()
    assert len(p.sketch.points)==4 and not p.sketch.chain
    note('World spacing, closed inner loop, surrounding ring and undo OK')


def box_back():
    for through in (False,True):
        p.through.setChecked(through)
        drag((-3*span,-2*span),(3*span,2*span))
        assert len(p.sketch.nodes)==(len(p.sketch.points) if through else 0), repr((through,p.sketch.nodes))
    p.through.setChecked(False)
    p.undo.click()
    note('Back-side box selection off/on OK')


def closed_cube():
    sketch = sys.modules['_topoline_2.model'].Sketch(p.sketch.surface,(2,True,35))
    top = 5. if is_maya else 10.
    for z in (top-10.,top):
        for x,y in ((-10.,-10.),(10.,-10.),(10.,10.),(-10.,10.)):
            sketch.new_point((x,y,z))
    loops = [[4,3,2,1],[5,6,7,8],[1,2,6,5],[2,3,7,6],[3,4,8,7],[4,1,5,8]]
    for loop,(grid,issue) in zip(loops,sketch.meshes([[part] for part in loops])):
        sketch._add(loop,grid)
    sketch.selected = {'A3','A4','A5','A6'}
    belt = sketch.merge()
    assert len(belt.loops)==2 and len(belt.grid.faces)==16
    sketch.selected = set(sketch.regions)
    cube = sketch.merge()
    assert not cube.loops and len(cube.grid.seams)==12
    assert tuple(map(len,sketch.output()))==(26,24)
    cmd = p.host.create(*sketch.output())
    assert output_count(cmd.name)==24
    cmd.undo()
    assert total()==1
    note('Merged belt and closed shell, 26 vertices, 24 quads, output/undo OK')


def cube_crease():
    sketch = sys.modules['_topoline_2.model'].Sketch(p.sketch.surface)
    z = 5. if is_maya else 10.
    pts = [(6.,-3.,z),(10.,-3.,z-5.),(10.,3.,z-5.),(6.,3.,z)]
    for pt in pts:
        sketch.append(sketch.surface.closest(pt))
    region = sketch.finish()
    assert region.grid, region.issue
    grid = region.grid
    crease = {i for i,(x,y,h) in enumerate(grid.vertices) if abs(x-10.)<.0001 and abs(h-z)<.0001}
    assert len(crease)>=3 and crease <= grid.pinned, repr((crease,grid.pinned))
    assert len([1 for a,b in grid.edges if {a,b} <= crease]) == len(crease)-1
    assert len([1 for f in grid.faces if len(crease.intersection(f))==2]) == 2*(len(crease)-1)
    cmd = p.host.create(*sketch.output())
    assert output_count(cmd.name) == len(grid.faces)
    cmd.undo()
    assert total() == 1
    note('Cube crease: %d welded vertices, %d quads, output/undo OK' % (len(crease),len(grid.faces)))


def hover(x, y, color):
    count = len(p.history.past)
    mouse('move', x,y)
    if not is_maya:
        for other in p.host.listener.views:
            if other != hwnd:
                p.host.listener.event(other,0x200,0,0)
    if not (p.hint_pos or p.preview.extra):
        note('no queued hint '+repr((x,y,p.editing,p.gesture.mode)))
    loop = C.QEventLoop()
    C.QTimer.singleShot(85,loop.quit)
    loop.exec_()
    assert p.preview.extra, repr((x,y,p.hint_pos,p.logs))
    assert p.preview.extra[0][0] == getattr(sys.modules['_topoline_2.interaction'],color), repr(p.preview.extra)
    assert len(p.history.past) == count
    return p.preview.extra[0][2][0]


def interactions(h):
    saved = p.sketch.points.copy()
    count = len(p.history.past)
    mouse('Press',-h,-h)
    mouse('move',-h-12,-h+7)
    assert all(p.sketch.points[i] != q for i,q in saved.items()), repr((saved,p.sketch.points))
    click(-h-12,-h+7,button=Q.RightButton)
    mouse('Release',-h-12,-h+7)
    assert saved == p.sketch.points and count == len(p.history.past)
    tip = hover(0,-h+3,'FOCUS')
    click(0,-h+3)
    assert not p.sketch.chain and p.sketch.nodes == {p.sketch.point_id}
    click(0,-h+3)
    assert p.sketch.chain == [p.sketch.point_id]
    assert p.sketch.points[p.sketch.point_id] == tip
    hover(h//3,0,'YELLOW')
    hover(0,h-3,'CLOSE')
    click(0,h-3)
    assert len(p.sketch.regions) == 2 and not p.sketch.chain
    assert len(p.history.past) == count+3
    p.undo.click()
    assert len(p.sketch.regions) == 1 and len(p.sketch.chain) == 1
    p.redo.click()
    assert len(p.sketch.regions) == 2
    p.undo.click()
    p.undo.click()
    p.undo.click()
    assert p.sketch.points == saved
    note('group drag, cancel, hover, edge-to-edge split, undo/redo OK')
    click(h,-h)
    click(2*h,-h)
    click(2*h,0)
    tip = hover(h-3,0,'CLOSE')
    replies = []
    def accept_split():
        box = next((w for w in p.findChildren(W.QMessageBox) if w.isVisible()),None)
        if box and box.windowTitle()==p.t('adaptive'):
            replies.append(box.text())
            next(b for b in box.buttons() if b.text().split(' (')[0]==p.t('apply_transition')).click()
    timer = C.QTimer(p)
    timer.timeout.connect(accept_split)
    timer.start(50)
    try:
        click(h-3,0)
    finally:
        timer.stop()
        timer.deleteLater()
    assert len(p.sketch.regions) == 2 and not p.sketch.chain, repr(p.logs)
    assert p.sketch.points[p.sketch.point_id] == tip
    assert len(p.sketch.regions['A1'].loop) == 5
    # The host projection can leave a corner at the insertion, making the
    # shared half a full key side. Only an actual count change needs consent.
    left,right = [p.sketch.regions[k] for k in ('A1','A2')]
    shared = next(iter(left.guides & right.guides))
    runs = sys.modules['_topoline_2.joins'].runs
    counts = [len(runs(r)[shared])-1 for r in (left,right)]
    assert counts[0]==counts[1] and len(replies)==int(counts[0]!=8),repr((counts,replies))
    joined = p.sketch.output()
    p.undo.click()
    assert len(p.sketch.chain) == 3 and len(p.sketch.regions['A1'].loop) == 4
    p.redo.click()
    assert joined == p.sketch.output()
    for _ in range(4):
        p.undo.click()
    assert p.sketch.points == saved and count == len(p.history.past)
    note('point-to-edge, shared insertion, one-step undo/redo OK')


def curved_join(h):
    old = p.sketch.regions['A1'].grid
    click(h,-h)
    click(2*h,-h)
    click(2*h,h//3)
    hover(h,h,'CLOSE')
    click(h,h)
    assert not p.sketch.chain and len(p.sketch.regions) == 2, repr((p.sketch.chain,p.sketch.points,p.logs))
    assert p.sketch.regions['A1'].grid is old
    snap('toadjoined')
    second = p.sketch.output()
    p.undo.click()
    assert len(p.sketch.regions) == 1 and len(p.sketch.chain) == 3
    p.redo.click()
    assert second == p.sketch.output()
    note('JadeToad adjacent patch: %s total quads, undo/redo OK' % len(second[1]))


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
