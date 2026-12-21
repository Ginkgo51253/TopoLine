# -*- coding: utf-8 -*-
import os
import shutil
import sys
import tempfile
sys.path.insert(0, os.path.dirname(__file__))
from test_history import Surface
from topoline import __version__
from topoline.panel import W, Q, show, Problem
from test_interaction import View
from topoline.qt import G, C
from topoline.interaction import Tiles, SETTINGS
from exercises import region_controls,check_transitions,region_spacing
from test_network import rect,draw


class Mock(object):
    error = False
    settings_name = 'Test'
    filled_frames = 0

    def parent(self):
        return None

    def read(self):
        if self.error:
            raise Problem('many')
        return Surface()

    def begin(self, ui):
        self.active = True

    def end(self):
        self.active = False

    def draw(self, groups):
        self.groups = groups
        if any(isinstance(paths,Tiles) for color,paths,dots in groups):
            self.filled_frames += 1


def check_brush_ui(p, view):
    from topoline.interaction import AMBER,BLUE,FOCUS
    from topoline.project import encode,decode
    p.set_values(p.defaults)
    p.tabs.setCurrentIndex(1)
    assert p.tool == 'relax' and p.brush_buttons['relax'].isChecked()
    p.brush_buttons['density'].click()
    assert p.directions['density'].isVisible() and not p.vertex_step.isVisible()
    p.key('larger')
    assert p.controls['density'][0].value() == 5.5 and p.controls['relax'][0].value() == 5
    p.controls['density'][1].setValue(.55)
    p.directions['density'].setCurrentIndex(1)
    p.brush_buttons['vertex'].click()
    assert p.vertex_step.isVisible() and not p.directions['density'].isVisible()
    p.vertex_step.setValue(.25)
    p.snap_nodes.setChecked(False)
    p.fill.setChecked(False)
    s = p.sketch
    params = p.values
    assert params[:18] == (0,8,1.,35.,5.,.3,5.5,.55,5.,.3,5.,.3,1,0,.25,False,True,False), params
    p.set_values(decode(encode(s,params[:6]),s.surface)[1])
    assert p.read_values() == p.defaults
    p.set_values(decode(encode(s,params),s.surface)[1])
    assert p.read_values() == params
    count = len(p.history.past)
    def press(xy,ctrl=False,shift=True,right=False):
        p.pointer('press',view,xy,ctrl,shift,False,right)
    press((0,0))
    p.pointer('move',view,(81,0))
    assert len(p.sketch.points) == 4
    p.pointer('release',view,(81,0))
    assert len(p.sketch.points) == 4 and not p.sketch.chain
    assert len(p.history.past) == count+1
    assert p.hover_groups(view,(40,0),False,True,False)[0][0] == FOCUS
    p.undo.click()
    assert not p.sketch.points
    p.redo.click()
    assert len(p.sketch.edges) == 3
    p.undo.click()
    press((0,0))
    p.pointer('move',view,(81,0))
    p.key('escape')
    assert not p.sketch.points and len(p.history.past) == count
    p.set_values(p.defaults)
    rect(p.sketch)
    p.refresh()
    original = p.sketch.output()
    guides = p.sketch.points.copy()
    p.brush_buttons['density'].click()
    assert p.hover_groups(view,(90,100),False,True,False)[0][0] == BLUE
    press((90,100),right=True)
    p.pointer('release',view,(90,100))
    i = original[0].index((1.,1.,0.))
    assert p.sketch.output()[0][i][0]>1.
    p.undo.click()
    p.brush_buttons['push'].click()
    assert p.hover_groups(view,(0,10),False,True,False)[0][0] == AMBER
    press((0,10))
    assert p.sketch.points != guides and p.sketch.output() == original
    p.pointer('press',view,(0,10),False,False,False,True)
    p.pointer('release',view,(0,10))
    assert p.sketch.points == guides and p.sketch.output() == original
    press((0,10))
    p.pointer('release',view,(0,10))
    assert p.sketch.points != guides and p.sketch.output() != original
    p.undo.click()
    assert p.sketch.points == guides and p.sketch.output() == original
    p.brush_buttons['relax'].click()
    press((0,100),shift=True)
    p.pointer('release',view,(0,100))
    assert p.sketch.output() != original and p.sketch.points == guides
    p.undo.click()
    p.brush_buttons['grab'].click()
    press((100,100))
    p.pointer('move',view,(100,120))
    p.tabs.setCurrentIndex(0)
    assert p.sketch.output() == original and not p.pending and p.gesture.stroke is None
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['vertex'].click()
    press((100,0))
    assert len(p.sketch.points) == 5
    p.pointer('release',view,(100,200))
    assert len(p.sketch.regions) == 2
    p.undo.click()
    assert p.sketch.points == guides and p.sketch.output() == original
    p.sketch.regions['A1'].locked = True
    press((-100,100))
    p.pointer('move',view,(-20,100))
    p.pointer('release',view,(0,100))
    assert p.logs[-1][0] == 'locked' and p.sketch.points == guides and len(p.history.past) == count


def check_continuous_and_weld(p, view):
    from topoline.model import Sketch
    from topoline.interaction import Preview
    from topoline.history import History
    p.set_values(p.defaults)
    p.history = History()
    p.sketch = Sketch(Surface())
    p.preview = Preview(p.sketch)
    p.tabs.setCurrentIndex(1)
    rect(p.sketch)
    p.refresh()
    original = p.sketch.output()
    p.brush_buttons['relax'].click()
    def press(xy):
        p.pointer('press',view,xy,False,p.tabs.currentIndex()==1,False,False)
    press((50,0))
    first = p.sketch.output()
    assert p.brush_timer.isActive()
    p.repeat_brush()
    assert p.sketch.output() != first and not p.history.past
    p.pointer('move',view,(150,0))
    p.pointer('release',view,(150,0))
    assert not p.brush_timer.isActive() and p.brush_view is None and len(p.history.past)==1
    p.repeat_brush()
    p.undo.click()
    assert p.sketch.output() == original
    press((50,0))
    p.key('escape')
    assert not p.brush_timer.isActive() and p.sketch.output() == original
    press((50,0))
    view.hit = lambda xy: None if xy[0] == 100 else View.hit(view,xy)
    p.pointer('move',view,(100,0))
    assert not p.brush_timer.isActive()
    p.pointer('release',view,(160,0))
    del view.hit
    p.undo.click()
    assert p.sketch.output() == original
    questions = []
    def choose(source,target):
        questions.append((source,target))
        return accept
    p.confirm_weld = choose
    p.tabs.setCurrentIndex(0)
    p.sketch.new_point((-.5,.5,0.))
    p.sketch.edges.add((4,5))
    p.refresh()
    for accept in (False,True):
        press((-50,50))
        p.pointer('move',view,(5,4))
        assert not questions
        p.pointer('release',view,(4,3))
        assert questions.pop() == (5,1)
        assert (5 not in p.sketch.points) == accept
        if not accept:
            assert tuple(round(a,6) for a in p.sketch.points[5]) == (.04,.03,0.), (p.sketch.points,p.logs)
        assert len(p.history.past) == 1
        p.undo.click()
        assert p.sketch.points[5] == (-.5,.5,0.) and (4,5) in p.sketch.edges
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['vertex'].click()
    for accept in (False,True):
        press((-200,0))
        for xy in ((-100,0),(-100,100),(-200,100)):
            p.pointer('move',view,xy)
        assert not questions
        p.pointer('release',view,(-197,3))
        assert questions.pop() == (None,6)
        assert len(p.sketch.regions) == (2 if accept else 1)
        assert len(p.sketch.points) == (9 if accept else 10)
        assert not p.sketch.chain and len(p.history.past)==1
        if not accept:
            assert (-1.97,.03,0.) in p.sketch.points.values()
        p.undo.click()
        assert len(p.sketch.points)==5 and len(p.sketch.regions)==1
    p.snap_nodes.setChecked(False)
    press((-100,-100))
    p.pointer('release',view,(2,3))
    assert not questions and 1 in p.sketch.points
    del p.confirm_weld


def check_advanced(p,view,modal):
    from test_advanced import chain,Tube
    from topoline.history import History,clone,same
    from topoline.interaction import ADVANCED, Preview, CLOSE, RING_ANCHOR, WHITE, NEXT_RIM
    from topoline.project import encode,decode
    from topoline.model import Sketch
    p.set_values(p.defaults)
    p.tabs.setCurrentIndex(ADVANCED)
    assert p.values[18:25] == (0.,30.,True,1,0,12,False)
    assert p.turn_limit.minimum() == 0 and p.turn_limit.maximum() == 180
    assert p.advanced_tool == 'extend' and p.turn_limit.isVisible()
    def reset(s):
        p.history = History()
        p.sketch,p.preview = s,Preview(s)
        p.refresh()
    def press(xy,advanced=True,ctrl=False):
        if advanced:
            p.dispatch(p.advanced_tool)
        p.pointer('press',view,xy,ctrl,False,False,False)
        if advanced:
            p.dispatch(p.advanced_tool,True)
    def release(xy):
        p.pointer('release',view,xy)
    def click(xy,ctrl=False):
        press(xy,False,ctrl)
        release(xy)
    def check_next():
        colors = [group[0] for group in p.preview.base]
        assert NEXT_RIM in colors and WHITE not in colors
    reset(chain(3))
    press((0,0))
    p.pointer('move',view,(400,20))
    assert p.preview.extra and len(p.sketch.points)==3
    p.key('escape')
    release((400,20))
    assert not p.history.past and p.sketch.nodes=={1,3}
    press((0,0))
    release((400,20))
    assert p.sketch.nodes=={5,7} and p.sketch.points[7]==(6.,0.,0.),repr(p.logs)
    p.undo.click()
    assert p.sketch.nodes=={1,3}
    p.redo.click()
    assert p.sketch.nodes=={5,7}
    check_next()
    click((0,0),True)
    assert p.sketch.nodes=={1} and not p.sketch.lines and not p.sketch.continuation
    assert WHITE in [group[0] for group in p.preview.base]
    p.undo.click()
    check_next()
    p.advanced_buttons['extrude'].click()
    assert p.sketch.nodes=={5,7}
    click((0,0))
    click((100,0),True)
    assert p.sketch.nodes=={1,2}
    p.copy_rows.setValue(4)
    press((0,0))
    p.pointer('move',view,(0,80))
    p.tabs.setCurrentIndex(0)
    release((0,80))
    assert not p.sketch.regions
    p.tabs.setCurrentIndex(ADVANCED)
    press((0,0))
    release((0,80))
    assert len(p.sketch.output()[1])==4 and p.sketch.nodes=={8,9}
    # Updating copy_rows right after extrude rebuilds the just-extruded patch and persists for next drag.
    assert p.last_extrude is not None
    p.copy_rows.setValue(6)
    assert len(p.sketch.output()[1])==6 and p.copy_rows.value()==6
    p.copy_rows.setValue(4)
    assert len(p.sketch.output()[1])==4 and p.copy_rows.value()==4
    press((-15,-15),False)
    release((115,95))
    assert p.sketch.nodes=={1,2,8,9}
    press((0,0))
    release((0,80))
    assert p.logs[-1][0]=='one_rim'
    p.key('escape')
    assert not p.sketch.nodes
    p.advanced_buttons['extend'].click()
    for y in (0.,1.):
        s = chain()
        s.points[1],s.points[2] = (-2.,y,0.),(-1.,y,0.)
        rect(s)
        s.nodes = {1,2}
        reset(s)
        before = clone(s)
        answers = []
        def respond(owners,target):
            answers.append(target)
            return allow
        if not modal:
            p.confirm_join = respond
        def click_dialog():
            box = W.QApplication.activeModalWidget()
            if not isinstance(box,W.QMessageBox):
                return
            answers.append((box.defaultButton().text().split(' (')[0],box.text()))
            next(b for b in box.buttons() if b.text().startswith(p.t('join' if allow else 'separate'))).click()
        for allow in (False,True):
            press((0,0))
            p.pointer('move',view,(200,0))
            assert p.preview.extra[-1][0] == CLOSE and same(before,p.sketch)
            if modal:
                C.QTimer.singleShot(15,click_dialog)
            release((200,0))
            if not allow:
                assert len(p.sketch.points)==len(before.points)+1 and len(p.history.past)==1,repr((len(p.sketch.points),len(before.points),p.logs))
                assert len(p.sketch.regions)==len(before.regions) and len(p.sketch.edges)==len(before.edges)+1
                p.undo.click()
                assert same(before,p.sketch) and not p.history.past
        assert len(answers)==2 and len(p.history.past)==1,repr((answers,p.logs))
        if modal:
            assert all(item[0]==p.t('separate') and 'A1' in item[1] for item in answers)
        else:
            del p.confirm_join
        assert p.sketch.nodes==({2,7} if y else {2,3}),repr(p.logs)
        p.undo.click()
        assert same(before,p.sketch)
    # Multi-point / whole-edge drag near existing points triggers batch merge prompt.
    s = chain(2)
    a = s.new_point((0.,1.,0.))
    b = s.new_point((1.,1.,0.))
    s.edges.add((a,b))
    s.nodes,s.lines = {a,b},{(a,b)}
    reset(s)
    before = clone(s)
    batch_calls = []
    def batch_reply(pairs_list,kind='drag'):
        batch_calls.append((list(pairs_list),kind))
        return allow
    p.confirm_weld_batch = batch_reply
    p.tabs.setCurrentIndex(0)
    for allow in (False,True):
        press((0,100),False)
        p.pointer('move',view,(0,2))
        assert p.preview.extra and p.preview.extra[-1][0]==CLOSE
        release((0,2))
        assert batch_calls.pop() == ([(3,1),(4,2)],'drag')
        assert len(p.sketch.points) == (2 if allow else 4)
        p.undo.click()
        assert same(before,p.sketch)
    # Extrude dragging an edge near two existing points previews CLOSE and triggers batch merge.
    old_rows = p.copy_rows.value()
    p.tabs.setCurrentIndex(ADVANCED)
    p.advanced_buttons['extrude'].click()
    p.copy_rows.setValue(3)
    s = chain(2)
    t1 = s.new_point((0.,1.02,0.))
    t2 = s.new_point((1.,0.98,0.))
    s.nodes,s.lines = {1,2},{(1,2)}
    reset(s)
    before = clone(s)
    for allow in (False,True):
        press((0,0))
        p.pointer('move',view,(0,100))
        assert p.preview.extra and p.preview.extra[-1][0]==CLOSE
        release((0,100))
        assert batch_calls.pop() == ([('extrude_pt',t1),('extrude_pt',t2)],'extrude')
        assert len(p.sketch.points) == (4 if allow else 6)
        assert len(p.sketch.output()[1]) == 3
        if allow:
            assert p.sketch.nodes == {t1,t2}
            p.copy_rows.setValue(4)
            assert len(p.sketch.output()[1]) == 4 and p.sketch.nodes == {t1,t2}
            p.copy_rows.setValue(3)
            while p.history.past:
                p.undo.click()
        else:
            assert len(p.history.past) == 1
            p.undo.click()
        assert same(before,p.sketch)
    p.copy_rows.setValue(old_rows)
    # Extend hitting a standalone guide point prompts confirm_weld_batch.
    p.advanced_buttons['extend'].click()
    s = chain(2)
    t_end = s.new_point((2.,0.,0.))
    s.nodes,s.lines = {1,2},{(1,2)}
    reset(s)
    before = clone(s)
    for allow in (False,True):
        press((0,0))
        p.pointer('move',view,(100,0))
        assert p.preview.extra and p.preview.extra[-1][0]==CLOSE
        release((100,0))
        assert batch_calls.pop() == ([('extend_end',t_end)],'extend')
        assert len(p.sketch.points) == (3 if allow else 4)
        p.undo.click()
        assert same(before,p.sketch)
    del p.confirm_weld_batch
    # Also verify modal batch merge dialog buttons and default choice.
    if modal:
        s = chain(2)
        a = s.new_point((0.,1.,0.))
        b = s.new_point((1.,1.,0.))
        s.edges.add((a,b))
        s.nodes,s.lines = {a,b},{(a,b)}
        reset(s)
        seen = []
        def click_batch():
            box = W.QApplication.activeModalWidget()
            if not isinstance(box,W.QMessageBox):
                return
            seen.append((box.defaultButton().text().split(' (')[0],box.windowTitle()))
            next(b for b in box.buttons() if b.text().startswith(p.t('weld_all'))).click()
        p.tabs.setCurrentIndex(0)
        press((0,100),False)
        p.pointer('move',view,(0,2))
        C.QTimer.singleShot(15,click_batch)
        release((0,2))
        assert seen == [(p.t('separate'),p.t('weld'))] and len(p.sketch.points)==2
        p.undo.click()
        p.tabs.setCurrentIndex(ADVANCED)
    # Status bar: gold RichText, two-line minimum height, second line dynamically bolds available tools.
    assert '#f2c94c' in p.status.styleSheet()
    assert p.status.minimumHeight() >= p.status.fontMetrics().lineSpacing() * 2 + 8
    p.update_status()
    parts = p.status.text().split('<br>')
    assert len(parts) == 2
    for key in ('adv_key_extend', 'adv_key_extrude', 'adv_key_ring', 'adv_key_weld', 'adv_key_bridge'):
        assert p.t(key) in parts[1]
    old_lang = p.language.currentIndex()
    p.language.setCurrentIndex(1)
    assert p.t('adv_key_bridge') in p.status.text().split('<br>')[1]
    p.language.setCurrentIndex(0)
    assert p.t('adv_key_weld') in p.status.text().split('<br>')[1]
    p.language.setCurrentIndex(old_lang)
    # Selecting 2 guide lines bolds W (weld) and C (bridge) in the second line.
    old_sketch = p.sketch
    s_two = chain(2)
    s_two.new_point((0., 1., 0.))
    s_two.new_point((1., 1., 0.))
    s_two.edges.add((3, 4))
    s_two.nodes = set()
    s_two.lines = {(1, 2), (3, 4)}
    reset(s_two)
    p.update_status()
    second_line = p.status.text().split('<br>')[1]
    assert '<b style="color:#ffd966">'+p.t('adv_key_weld')+'</b>' in second_line
    assert '<b style="color:#ffd966">'+p.t('adv_key_bridge')+'</b>' in second_line
    assert '<b style="color:#ffd966">'+p.t('adv_key_ring')+'</b>' not in second_line
    reset(old_sketch)
    p.advanced_buttons['section'].click()
    from math import cos,sin,pi
    view.hit = lambda xy:(cos(pi/24),sin(pi/24),xy[1]*.01)
    reset(Sketch(Tube()))
    assert p.ring_mirror.isChecked() and p.ring_mirror.isVisible()
    assert p.ring_mirror.text()==p.t('ring_mirror')
    assert p.ring_rows.isVisible() and p.ring_rows.value()==p.copy_rows.value()
    p.ring_rows.setValue(1)
    assert not p.auto_copy.isVisible()
    for method in (1,5,2,3,4,0):
        p.method.setCurrentIndex(method)
        assert p.ring_mirror.isEnabled() == (method in (0,2,3,4))
    p.ring_mirror.click()
    raw = p.hover_groups(view,(0,25),False,False,False)
    assert len(raw)==1 and len(raw[0][2])==12 and raw[0][2][0]==view.hit((0,25))
    saved = encode(p.sketch,p.values)
    old = encode(p.sketch,p.values[:35])
    p.set_values(decode(old,p.sketch.surface)[1])
    assert p.ring_mirror.isChecked()
    p.set_values(decode(saved,p.sketch.surface)[1])
    assert not p.ring_mirror.isChecked()
    p.undo.click()
    assert p.ring_mirror.isChecked()
    groups = p.hover_groups(view,(0,25),False,False,False)
    assert groups[1][0]==RING_ANCHOR and len(groups[1][2])==4
    assert len(groups[0][2])==8 and not p.sketch.points
    # Click places ring 1 and stays inside the Ring session (no region yet).
    click((0,25))
    assert p.advanced_tool=='section' and p.active_tool=='section'
    assert p.ring_session.ring_count==1 and not p.sketch.regions and not p.sketch.points
    # Dragging >= 4px directly extrudes a band inside the session; rows sync with copy_rows.
    p.ring_rows.setValue(2)
    assert p.copy_rows.value()==2
    view.project = lambda q:(100*q[0],-100*q[2])
    press((0,25),False)
    p.pointer('move',view,(0,5))
    release((0,5))
    assert p.active_tool=='section' and p.ring_session.ring_count==2 and p.ring_session.band_count==1
    assert p.ring_session.face_count==24 and not p.sketch.regions
    # Clicking ring 3 auto-connects using ring_rows (Plan A).
    hover3 = p.hover_groups(view,(0,75),False,False,False)
    assert hover3 and any(g[0]==RING_ANCHOR for g in hover3)
    click((0,75))
    assert p.active_tool=='section' and p.ring_session.ring_count==3 and p.ring_session.band_count==2
    assert p.ring_session.face_count==48 and not p.sketch.regions
    # Changing ring_rows updates the just-created connected band immediately.
    p.ring_rows.setValue(3)
    assert p.ring_session.face_count==60
    # Backspace pops the last ring/band without exiting the session.
    p.key('back')
    assert p.active_tool=='section' and p.ring_session.ring_count==2 and p.ring_session.face_count==24
    # Re-add ring 3 with 1 row, start an unconfirmed drag, then press Esc:
    # discards the current drag, keeps confirmed rings, exits, and builds ONE region.
    p.ring_rows.setValue(1)
    click((0,75))
    assert p.ring_session.ring_count==3 and p.ring_session.face_count==36
    press((0,75),False)
    p.pointer('move',view,(0,45))
    p.key('escape')
    assert p.active_tool is None and p.ring_session is None
    assert len(p.sketch.regions)==1
    region = next(iter(p.sketch.regions.values()))
    assert len(region.grid.faces)==36 and region.grid.seams
    # Ring rows are reflected in region rules and synced back to Guides page controls.
    assert any(r.fixed and r.amount == 1 for r in region.rules)
    assert any(r.fixed and r.amount == 2 for r in region.rules)
    assert p.table.item(0, 5).text() == p.t('mixed_rules')
    # Undo reverts the entire ring session in one step; redo restores it.
    p.undo.click()
    assert not p.sketch.regions and not p.sketch.points
    p.redo.click()
    assert len(p.sketch.regions)==1
    # Shortcut R enters Ring session; right-click commits a single ring and exits.
    reset(Sketch(Tube()))
    p.tabs.setCurrentIndex(0)
    p.dispatch('ring')
    assert p.tabs.currentIndex()==ADVANCED and p.active_tool=='section'
    p.method.setCurrentIndex(5)
    view.hit = lambda xy:(1.,0.,xy[1]*.01)
    click((0,65))
    assert p.active_tool=='section' and p.logs[-1][0]=='manual_drag'
    press((0,65),False)
    release((0,95))
    assert p.active_tool=='section' and p.ring_session.ring_count==1
    p.pointer('press',view,(0,10),False,False,False,True)
    assert p.active_tool is None and len(p.sketch.nodes)==12 and not p.sketch.regions
    # Standalone Extrude still works on the committed ring.
    p.dispatch('extrude')
    p.pointer('press',view,(0,65),False,False,False,False)
    p.dispatch('extrude',True)
    release((0,105))
    assert p.sketch.regions
    assert len(p.sketch.output()[1])==12 and len(p.sketch.nodes)==12
    check_next()
    p.tabs.setCurrentIndex(0)
    assert len(p.sketch.nodes)==12 and p.sketch.continuation=='extrude'
    p.undo.click()
    p.redo.click()
    assert len(p.sketch.nodes)==12
    p.tabs.setCurrentIndex(ADVANCED)
    del view.hit, view.project


def check_axis_snap(p,view):
    from test_axis_snap import Sweep
    from topoline.history import History
    from topoline.interaction import ADVANCED, AXIS_COLORS, RING_ANCHOR, Preview
    from topoline.model import Sketch
    from topoline.project import encode,decode

    p.tabs.setCurrentIndex(ADVANCED)
    p.advanced_buttons['extrude'].click()
    p.set_values(p.defaults)
    assert p.axis_snap.checkedId()==0
    for index in (1,2,3,3,0):
        p.axis_snap.button(index).click()
        assert p.axis_snap.checkedId()==index and p.values[36]==index
        assert sum(int(box.isChecked()) for box in p.axis_snap.buttons())==1
    def place(k,method,count=12,enable=True):
        tube = Sweep(k)
        p.sketch = Sketch(tube)
        p.preview = Preview(p.sketch)
        p.refresh()
        view.hit = lambda xy:tube.point(.0,.25)
        p.advanced_buttons['section'].click()
        p.ring_mirror.setChecked(enable)
        p.method.setCurrentIndex(method)
        p.loop_count.setValue(count)
        p.history = History()
        p.pointer('press',view,(0,0),False,False,False,False)
        p.pointer('release',view,(0,0))
        p.commit_ring()
        assert len(p.sketch.nodes)==count,repr(p.logs)
        assert len(p.history.past)==1
        # Simulate selecting the axis corresponding to the placed ring for standalone Extrude.
        guide = p.sketch.ring_guide
        p.axis_snap.button(guide.axis+1 if guide else 0).setChecked(True)
        p.values = p.read_values()
        p.choose_advanced('extrude')
    for k in range(3):
        for method in (k+2,0):
            place(k,method)
            assert p.axis_snap.checkedId()==k+1==p.values[36]
            assert p.sketch.ring_guide.axis==k
    for method,count,enable in ((4,11,True),(1,12,True),(4,12,False)):
        p.axis_snap.button(1).click()
        place(2,method,count,enable)
        assert p.axis_snap.checkedId()==0 and p.sketch.ring_guide is None
    p.axis_snap.button(1).click()
    p.copy_rows.setValue(3)
    place(2,4)
    assert p.axis_snap.checkedId()==3 and p.sketch.ring_guide.axis==2
    p.undo.click()
    assert not p.sketch.points
    p.redo.click()
    assert p.sketch.ring_guide.axis==2
    p.axis_snap.button(3).click()
    params = decode(encode(p.sketch,p.values),p.sketch.surface)[1]
    assert params[36]==3
    p.set_values(params[:36])
    assert p.axis_snap.checkedId()==0
    p.set_values(params)
    def press():
        p.dispatch('extrude')
        p.pointer('press',view,(0,0),False,False,False,False)
        p.dispatch('extrude',True)
    press()
    assert p.logs[-1][0]=='axis_view' and not p.sketch.regions
    view.project = lambda q:(100*q[0],-100*q[2])
    press()
    p.pointer('move',view,(80,-60))
    groups = p.preview.extra
    assert groups[1][0]==AXIS_COLORS[2] and groups[2][0]==RING_ANCHOR
    assert len(groups[2][2])==12 and not p.sketch.regions
    p.key('escape')
    assert not p.sketch.regions and p.axis_snap.checkedId()==3
    press()
    p.pointer('move',view,(80,-60))
    p.pointer('release',view,(70,-60))
    assert len(p.sketch.output()[1])==36 and p.sketch.ring_guide.axis==2
    assert all(abs(p.sketch.points[i][2]-2.85)<1.e-6 for i in p.sketch.nodes)
    press()
    p.pointer('move',view,(25,-60))
    p.pointer('release',view,(25,-600))
    assert len(p.sketch.output()[1])==72 and p.logs[-1][0]=='ring_limit'
    p.undo.click()
    assert len(p.sketch.output()[1])==36 and p.axis_snap.checkedId()==3
    p.redo.click()
    assert len(p.sketch.output()[1])==72 and p.sketch.ring_guide.axis==2
    p.axis_snap.button(0).click()
    p.undo.click()
    assert p.axis_snap.checkedId()==3
    del view.hit,view.project


def check_edit_tools(p,view):
    from topoline.history import History
    from topoline.interaction import Preview, WHITE
    from topoline.project import encode,decode
    from test_joins import plates
    p.set_values(p.defaults)
    p.history = History()
    p.sketch = plates()
    view.visible = lambda pt:True
    p.preview = Preview(p.sketch)
    p.refresh()
    original = p.sketch.output()
    def click(x,y,ctrl=False):
        p.pointer('press',view,(x,y),ctrl,False,False,False)
        p.pointer('release',view,(x,y))
    def check_cleared():
        assert p.stage is None and not p.sketch.nodes and not p.sketch.lines
        assert WHITE not in [group[0] for group in p.preview.base]
    for tool in ('join_weld','bridge'):
        p.advanced_buttons[tool].click()
        click(200,100)
        if tool=='join_weld':
            assert p.stage.left=={(2,3)} and not p.stage.right
            assert not p.apply_edit.isEnabled() and not p.stage.result
            p.apply_edit.click()
            assert p.sketch.output()==original and not p.history.past
        p.set_first.click()
        assert p.group_dialog is not None and not p.group_dialog.isModal()
        p.group_dialog.confirm_btn.click()
        assert p.group_dialog is None
        # Clear button inside GroupDialog clears only that side; panel Clear clears both.
        if tool == 'bridge':
            p.set_first.click()
            p.group_dialog.clear_btn.click()
            assert not p.stage.first and not p.stage.left
            p.group_dialog.cancel_btn.click()
            assert p.stage.first
            p.clear_groups.click()
            assert not p.stage.first and not p.stage.second and not p.stage.result and not p.stage.error
            assert p.active_tool == 'bridge'
            click(200,100)
            p.set_first.click()
            p.group_dialog.confirm_btn.click()
        click(300,100)
        assert p.apply_edit.isEnabled(),repr((p.logs,p.edit_status.text()))
        assert p.stage.result.merges and p.sketch.output()==original
        preview_colors = [g[0] for g in p.preview.base]
        if tool=='join_weld':
            from topoline.interaction import CLOSE, RING_ANCHOR, YELLOW
            assert CLOSE in preview_colors and RING_ANCHOR in preview_colors and YELLOW in preview_colors
            assert len(p.stage.result.destinations)==len(p.stage.result.pairs)==9
        else:
            from topoline.interaction import YELLOW, RING_ANCHOR
            assert YELLOW in preview_colors and RING_ANCHOR in preview_colors
            assert p.stage.result.region_key and p.stage.result.first_pair
        calls = []
        def cancel(keys):
            calls.append(keys)
            return False
        p.confirm_merges = cancel
        p.apply_edit.click()
        assert len(calls)==1 and not p.history.past and p.stage.result
        assert p.sketch.output()==original
        p.confirm_merges = lambda keys:True
        p.apply_edit.click()
        assert len(p.history.past)==1 and len(p.sketch.regions)==1
        assert len(p.sketch.output()[0])==(153 if tool=='join_weld' else 189)
        check_cleared()
        p.undo.click()
        assert p.sketch.output()==original
        p.redo.click()
        check_cleared()
        p.undo.click()
        del p.confirm_merges
    p.advanced_buttons['join_weld'].click()
    click(200,100)
    click(300,100)
    assert p.stage.result and len(p.stage.result.pairs)==9
    p.confirm_merges = lambda keys:True
    p.apply_edit.click()
    assert not p.active_tool and not p.advanced_buttons['join_weld'].isChecked()
    assert len(p.history.past)==1
    check_cleared()
    p.undo.click()
    assert p.sketch.output()==original
    # Error state keeps A (BLUE) and B (WHITE) intact and overlays a PINK indicator.
    p.advanced_buttons['join_weld'].click()
    p.weld_limit.setValue(0.01)
    click(200,100)
    click(300,100)
    assert p.stage.error and not p.stage.result
    from topoline.interaction import BLUE, PINK
    colors = [g[0] for g in p.preview.base]
    assert BLUE in colors and WHITE in colors and PINK in colors
    # Selecting a single group clears the stale error immediately.
    click(200,100)
    p.weld_limit.setValue(0.)
    p.cancel_edit()
    assert not p.active_tool and not p.advanced_buttons['join_weld'].isChecked()
    del p.confirm_merges
    p.advanced_buttons['bridge'].click()
    p.bridge_merge.setChecked(False)
    p.bridge_rule.setCurrentIndex(2)
    p.bridge_rows.setValue(3)
    click(200,100)
    p.pointer('press',view,(200,100),False,True,False,False)
    p.pointer('move',view,(250,110))
    assert p.stage.result and p.stage.trail
    p.cancel_gesture()
    p.pointer('release',view,(250,110))
    assert p.stage is None and not p.history.past and p.sketch.output()==original
    p.advanced_buttons['bridge'].click()
    click(200,100)
    p.pointer('press',view,(200,100),False,True,False,False)
    p.pointer('move',view,(250,110))
    p.pointer('release',view,(300,100))
    assert p.stage.result and p.stage.result.rows==3,repr((p.logs,p.edit_status.text()))
    assert p.stage.second=={5,8} and not p.stage.result.merges
    p.apply_edit.click()
    assert len(p.sketch.regions)==3 and len(p.history.past)==1
    check_cleared()
    p.undo.click()
    assert not hasattr(p,'pick_samples')
    assert p.weld_merge.isChecked()
    # Non-modal Set A / Set B dialogs support live viewport picks and cancel/confirm.
    p.advanced_buttons['join_weld'].click()
    p.weld_merge.setChecked(False)
    p.set_first.click()
    dlg = p.group_dialog
    assert dlg is not None and not dlg.isModal() and not dlg.confirm_btn.isEnabled()
    click(200,100)
    assert dlg.confirm_btn.isEnabled() and p.t('group_edge_item').format(2,3) in dlg.listing.toPlainText()
    dlg.cancel_btn.click()
    assert p.group_dialog is None and not p.stage.left and not p.stage.first
    p.set_first.click()
    click(200,100)
    p.group_dialog.confirm_btn.click()
    p.set_second.click()
    click(300,100)
    assert p.group_dialog is not None and p.t('group_edge_item').format(5,8) in p.group_dialog.listing.toPlainText()
    p.group_dialog.confirm_btn.click()
    assert p.stage.result and not p.stage.result.merges and p.apply_edit.isEnabled()
    p.apply_edit.click()
    assert len(p.sketch.regions)==2 and len(p.sketch.output()[0])==160 and len(p.history.past)==1
    p.cancel_edit()
    p.undo.click()
    assert p.sketch.output()==original
    p.weld_merge.setChecked(True)
    p.bridge_merge.setChecked(True)
    # C / W shortcuts: warn on invalid selection, preview & switch tab on valid selection, press again to apply.
    alerts = []
    orig_alert = p.alert
    p.alert = lambda title, text: alerts.append((title, text))
    try:
        p.tabs.setCurrentIndex(0)
        p.sketch.clear_selection()
        p.key('bridge')
        p.key('join_weld')
        assert len(alerts)==2 and p.tabs.currentIndex()==0 and p.stage is None
        alerts[:] = []
        p.sketch.lines = {(2,3),(5,8)}
        p.key('bridge')
        assert not alerts and p.tabs.currentIndex()==3 and p.active_tool=='bridge'
        assert p.stage is not None and p.stage.result and p.apply_edit.isEnabled()
        p.confirm_merges = lambda keys:True
        p.key('bridge')
        assert len(p.sketch.regions)==1 and len(p.history.past)==1
        del p.confirm_merges
        p.undo.click()
        p.tabs.setCurrentIndex(0)
        p.sketch.clear_selection()
        p.sketch.nodes = {2,5}
        p.key('join_weld')
        assert not alerts and p.tabs.currentIndex()==3 and p.active_tool=='join_weld'
        assert p.stage is not None and p.stage.result and len(p.stage.result.pairs)==1
        p.key('join_weld')
        assert len(p.history.past)==1 and not p.active_tool
        p.undo.click()
        p.tabs.setCurrentIndex(0)
        p.sketch.clear_selection()
        p.sketch.lines = {(2,3),(5,8)}
        p.key('join_weld')
        assert not alerts and p.tabs.currentIndex()==3 and p.active_tool=='join_weld'
        assert p.stage is not None and p.stage.result and len(p.stage.result.pairs)==9
        p.confirm_merges = lambda keys:True
        p.key('join_weld')
        assert len(p.sketch.regions)==1 and len(p.history.past)==1 and not p.active_tool
        del p.confirm_merges
        p.undo.click()
        # Shared-corner two-edge weld via W shortcut.
        from topoline import joins as _joins
        p.sketch = _joins.weld(p.sketch,{2},{5}).draft
        p.refresh()
        p.tabs.setCurrentIndex(0)
        p.sketch.clear_selection()
        p.sketch.lines = {(2,3),(2,8)}
        p.key('join_weld')
        assert not alerts and p.active_tool=='join_weld' and p.stage.result and len(p.stage.result.pairs)==8
        p.cancel_edit()
    finally:
        p.alert = orig_alert
    from test_joins import plates as _plates
    from topoline.interaction import Preview as _Preview
    p.sketch = _plates()
    p.preview = _Preview(p.sketch)
    p.refresh()
    p.history = p.history.__class__()
    original = p.sketch.output()
    r = p.sketch.regions['A1']
    i = r.grid.vertices.index((1.,1.,0.))
    r.grid = r.grid.displaced({i:(1.1,1.,0.)})
    p.refresh()
    original = p.sketch.output()
    p.sketch.nodes = {1,2}
    p.sketch.lines = {(1,2)}
    p.advanced_buttons['auto_relax'].click()
    click(100,100)
    click(400,100,True)
    assert p.stage.second=={'A1','A2'}
    mid = p.stage.result.draft.output()
    p.degree.setValue(0)
    assert not p.apply_edit.isEnabled() and p.stage.result.draft.output()==original
    p.degree.setValue(90)
    p.degree.setValue(50)
    assert mid==p.stage.result.draft.output() and p.sketch.output()==original
    assert not p.history.past
    p.pointer('press',view,(100,100),False,False,False,True)
    p.pointer('release',view,(100,100))
    assert p.stage is None and p.sketch.output()==original
    p.advanced_buttons['auto_relax'].click()
    click(100,100)
    p.tabs.setCurrentIndex(0)
    assert p.stage is None and p.sketch.output()==original
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['auto_relax'].click()
    click(100,100)
    p.apply_edit.click()
    assert len(p.history.past)==1 and p.sketch.output()==mid
    check_cleared()
    p.undo.click()
    assert p.sketch.output()==original and p.sketch.nodes=={1,2} and p.sketch.lines=={(1,2)}
    assert p.values==decode(encode(p.sketch,p.values),p.sketch.surface)[1]
    del view.visible


def check_viewport(p,view,modal,sketch_file):
    from topoline.interaction import Preview
    from topoline.model import Sketch
    from topoline.history import History, same, clone
    from topoline.project import encode
    app = W.QApplication.instance()
    p.sketch = Sketch(Surface())
    p.preview = Preview(p.sketch)
    p.history = History()
    p.set_values(p.defaults)
    p.refresh()
    view.visible = lambda point:True

    def key(k,up=False,mods=Q.NoModifier):
        kind = C.QEvent.KeyRelease if up else C.QEvent.KeyPress
        app.sendEvent(p,G.QKeyEvent(kind,k,mods))

    def click(x,y,ctrl=False,double=False,right=False):
        p.pointer('press',view,(x,y),ctrl,False,False,right,double)
        p.pointer('release',view,(x,y))

    for tab in range(p.tabs.count()):
        p.tabs.setCurrentIndex(tab)
        click(tab*20,0)
        assert len(p.sketch.chain)==tab+1
    p.key('escape')
    assert len(p.sketch.edges)==6 and p.sketch.nodes=={7}
    key(Q.Key_E)
    assert p.held=='extend'
    key(Q.Key_E,True)
    assert not p.held
    key(Q.Key_B)
    assert p.wheel.isVisible()
    # Keep radius must match the drawn 45px center circle.
    p.wheel.origin = G.QCursor.pos()-C.QPoint(44,0)
    p.wheel.track()
    assert p.wheel.index is None
    p.wheel.origin = G.QCursor.pos()-C.QPoint(45,0)
    p.wheel.track()
    assert p.wheel.index == 1
    p.key('escape')
    assert not p.wheel.isVisible()
    directions = ((0,-70),(67,-22),(41,57),(-41,57),(-67,-22))
    for i,tool in enumerate(('relax','density','grab','push','vertex')):
        key(Q.Key_B)
        # Simulate a relative motion without moving the desktop cursor.
        p.wheel.origin = G.QCursor.pos()-C.QPoint(*directions[i])
        key(Q.Key_B,True)
        assert p.tool==tool and not p.wheel.isVisible()
        key(Q.Key_1+(i+1)%5,False,Q.ShiftModifier)
        assert p.tool!=tool
        key(Q.Key_1+i,False,Q.ShiftModifier)
        assert p.tool==tool and p.brush_buttons[tool].isChecked()
    p.choose_brush('density')
    p.hover(view,(12,13),False,False,False)
    key(Q.Key_Shift)
    p.draw_hover()
    assert p.tip.isVisible() and p.t('density') in p.tip.text()
    p.pointer('press',view,(12,13),False,True,False,False)
    assert p.gesture.mode=='brush'
    key(Q.Key_Escape,False,Q.ShiftModifier)
    assert not p.gesture.mode and not p.pending
    key(Q.Key_Shift,True)
    p.draw_hover()
    assert not p.tip.isVisible()

    p.sketch = s = Sketch(Surface())
    rect(s)
    p.preview = Preview(s)
    p.refresh()
    assert p.tabs.currentIndex()==SETTINGS and p.render_faces.isChecked() and p.confirm_adaptive.isChecked()
    assert p.render_faces.text()=='Render faces' and p.preview.tiles
    assert p.confirm_adaptive.text()=='Confirm unequal-count adaptive transitions'
    saved = encode(s,p.values)
    with open(sketch_file,'wb') as out:
        out.write(saved)
    before = clone(s)
    count = len(p.history.past)
    p.render_faces.click()
    assert not p.preview.tiles and p.host.groups and p.host.groups==p.preview.base
    assert p.preferences.status()==C.QSettings.NoError
    assert encode(s,p.values)==saved
    assert same(s,before) and len(p.history.past)==count
    p.render_faces.click()
    assert p.preview.tiles and same(s,before) and len(p.history.past)==count
    p.render_faces.click()
    filled = p.host.filled_frames
    click(12,12,True)
    assert s.selection_kind=='face' and len(s.faces)==1
    click(12,12,True,double=True)
    assert s.selection_kind=='region' and s.selected=={'A1'} and not s.faces
    click(12,12,True,right=True)
    assert not s.active_faces()
    # Box select all nodes/edges/faces in (0..50, 0..50), then F cycles to faces.
    p.pointer('press',view,(-12,-12),False,False,False,False)
    p.pointer('move',view,(51,51))
    p.pointer('release',view,(51,51))
    assert s.selection_kind=='guide' and 1 in s.nodes
    key(Q.Key_F)
    assert s.selection_kind=='face' and len(s.faces)==4
    before = clone(s)
    # In-place click inside selected face is a no-op.
    p.pointer('press',view,(10,10),False,False,False,False)
    p.pointer('release',view,(10,10))
    assert s.selection_kind=='face' and len(s.faces)==4 and not s.chain
    p.pointer('press',view,(10,10),False,False,False,False)
    p.pointer('move',view,(15,12))
    assert not same(p.sketch,before)
    p.key('escape')
    p.pointer('release',view,(15,12))
    assert same(p.sketch,before)
    p.key('escape')
    assert not p.sketch.active_faces()
    p.undo.click()
    assert same(p.sketch,before)
    p.key('delete')
    assert len(p.sketch.output()[1])==60
    p.undo.click()
    assert same(p.sketch,before)
    view.hit = lambda xy:None
    click(-100,-100)
    del view.hit
    assert not p.sketch.active_faces()
    p.undo.click()
    p.key('delete')
    p.table.selectAll()
    old = clone(p.sketch)
    count = len(p.history.past)
    if modal:
        def respond(k):
            box = app.activeModalWidget()
            assert box and 'A1' in box.text()
            app.sendEvent(box,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_Y,Q.NoModifier,'y',True))
            assert box.isVisible()
            app.sendEvent(box,G.QKeyEvent(C.QEvent.KeyPress,k,Q.NoModifier))
        for answer in (Q.Key_C,Q.Key_Escape,Q.Key_Y):
            C.QTimer.singleShot(30,lambda k=answer:respond(k))
            p.region('rebuild')
            if answer!=Q.Key_Y:
                assert same(old,p.sketch) and len(p.history.past)==count
        assert len(p.sketch.output()[1])==64 and len(p.history.past)==count+1
        p.undo.click()
        assert same(old,p.sketch)
    calls = []
    def cancel_rebuild(keys):
        assert same(old,p.sketch) and p.count.value()==8
        calls.append(keys)
        return False
    p.confirm_rebuild = cancel_rebuild
    p.count.setValue(9)
    assert calls==[['A1']] and same(old,p.sketch) and p.count.value()==8
    assert len(p.history.past)==count
    del p.confirm_rebuild
    del view.visible
    assert p.host.filled_frames==filled


def run(prefs):
    app = W.QApplication.instance() or W.QApplication([])
    C.QSettings.setPath(C.QSettings.IniFormat,C.QSettings.UserScope,prefs)
    host = Mock()
    p = show(host)
    assert show(host) is p
    app.processEvents()
    assert p.tabs.count() == 7 and p.values[:6] == (0, 8, 1., 35., 5., .3)
    assert not hasattr(p, 'update_existing')
    assert [p.rule.itemText(i) for i in range(p.rule.count())] == [u'自动', u'段数均匀', u'尺寸均匀']
    assert p.windowTitle() == u'拓扑工具 '+__version__
    p.language.setCurrentIndex(1)
    assert p.windowTitle() == u'Retopology '+__version__
    app.processEvents()
    bar = p.tabs.tabBar()
    assert bar.rect().contains(bar.tabRect(SETTINGS))
    p.language.setCurrentIndex(0)
    assert [p.tabs.tabText(i) for i in range(7)] == [u'点线', u'笔刷', u'区域', u'高级', u'快捷键', u'导出', u'设置']
    assert p.render_faces.text()==u'渲染面' and p.render_faces.isChecked()
    assert p.confirm_adaptive.text()==u'边长不对齐的自动过渡需要人工确认' and p.confirm_adaptive.isChecked()
    assert p.confirm_weld_snap.text()==u'顶点吸附合并需要人工确认' and p.confirm_weld_snap.isChecked()
    assert p.loop_angle.value()==45
    assert p.tabs.widget(SETTINGS).findChildren(W.QCheckBox)==[p.through, p.render_faces, p.confirm_adaptive, p.confirm_weld_snap]
    assert not p.loader.objectName() and not p.toggle.objectName()
    p.loader.click()
    assert p.loader.objectName() == 'loaded' and not p.toggle.objectName()
    p.undo.click()
    assert not p.loader.objectName()
    p.toggle.click()
    assert p.editing and p.toggle.objectName() == 'editing'
    assert p.loader.objectName() == 'loaded'
    view = View()
    view.global_point = lambda xy: C.QPoint(*xy)
    def click(x, y):
        p.pointer('press', view, (x,y), False, False, False, False, False)
        p.pointer('release', view, (x,y))
    for xy in ((0,0), (100,0), (100,100), (0,100)):
        click(*xy)
    p.hover(view,(-50,-50),False,False,False)
    p.draw_hover()
    p.key('escape')
    assert p.editing and host.active and not p.sketch.chain and not p.preview.extra
    assert len(p.sketch.points) == 4 and len(p.sketch.edges) == 3 and not p.sketch.regions
    p.undo.click()
    assert len(p.sketch.chain) == 4
    p.key('finish')
    assert len(p.sketch.regions) == 1, repr(p.logs)
    assert p.count.isVisible() and not p.spacing.isVisible() and not p.through.isChecked()
    app.sendEvent(p,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_A,Q.ControlModifier))
    app.sendEvent(p,G.QKeyEvent(C.QEvent.KeyPress,Q.Key_F,Q.NoModifier))
    assert p.sketch.nodes == set(p.sketch.points) and not p.sketch.lines
    count = len(p.history.past)
    saved = p.sketch.points.copy()
    original = p.sketch.output()
    for double in (False,True):
        p.pointer('press',view,(50,0),True,False,False,False,double)
        p.pointer('move',view,(75,25))
        assert all(p.sketch.points[i]==(x+.25,y+.25,z) for i,(x,y,z) in saved.items())
        p.key('escape')
        p.pointer('release',view,(75,25))
        assert p.editing and not p.pending and p.sketch.points == saved
        assert p.sketch.output() == original and len(p.history.past) == count
        assert p.sketch.selection() == (set(saved),set())
    p.pointer('press',view,(50,0),False,False,False,False,False)
    p.pointer('release',view,(50,0))
    assert len(p.sketch.points)==5 and p.sketch.chain==[5] and p.sketch.nodes=={5}
    p.key('escape')
    assert len(p.sketch.points)==5 and not p.sketch.chain and p.sketch.nodes=={5}
    p.undo.click()
    p.undo.click()
    assert len(p.history.past)==count and not p.sketch.chain and p.sketch.points==saved
    p.sketch.regions['A1'].locked = True
    p.pointer('press',view,(0,0),True,False,False,False)
    p.pointer('release',view,(25,25))
    assert p.logs[-1][0]=='locked' and p.sketch.points==saved
    assert len(p.history.past)==count and p.sketch.nodes==set(saved)
    p.sketch.regions['A1'].locked = False
    p.undo.click()
    assert not p.sketch.nodes
    p.rule.setCurrentIndex(2)
    assert p.spacing.isVisible() and not p.count.isVisible() and p.amount_label.text()==p.t('length')
    p.spacing.setValue(.21)
    assert len(p.sketch.output()[1])==64  # A1 fixed, no longer follows default change.
    p.rule.setCurrentIndex(0)
    assert p.count.value()==8 and len(p.sketch.output()[1])==64
    p.undo.click()
    assert p.rule.currentIndex()==2 and p.spacing.isVisible() and p.spacing.value()==.21
    p.redo.click()
    assert p.count.isVisible()
    # Select A1 via F+double-click -> syncs its frozen rule; changing params updates A1 only.
    mark = len(p.history.past)
    p.count.setValue(12)
    assert len(p.sketch.regions['A1'].grid.faces)==64
    # Create A2 sharing an edge with A1 under Auto(12) -> no poles, [8,8,12,12].
    for xy in ((100,0),(200,0),(200,100),(100,100)):
        click(*xy)
    assert len(p.sketch.regions)==2 and not p.sketch.regions['A2'].grid.adaptive
    assert sorted(len(r)-1 for r in p.sketch.regions['A2'].grid.rims)==[8,8,12,12]
    # Alt+wheel adjusts brush radius even while Shift hover preview is visible.
    p.choose_brush('density')
    start_radius = p.controls['density'][0].value()
    p.key('larger')
    assert p.controls['density'][0].value() > start_radius
    p.key('smaller')
    assert p.controls['density'][0].value() == start_radius
    # Shift+RMB drag starts density/push brush with reversed direction flag.
    p.pointer('press',view,(12,13),False,True,False,True)
    assert p.gesture.mode=='brush' and p.gesture.stroke.factor < 0
    p.key('escape')
    p.pointer('release',view,(12,13))
    assert not p.gesture.mode and not p.pending
    p.choose_brush('relax')
    # Idle Esc clears active selection as fallback for fullscreen models.
    p.sketch.nodes = {1}
    p.key('escape')
    assert not p.sketch.nodes
    # Ctrl+LMB double-click A1 -> panel params switch back to A1's Auto(8).
    p.pointer('press',view,(50,50),True,False,False,False,False)
    p.pointer('release',view,(50,50))
    p.pointer('press',view,(50,50),True,False,False,False,True)
    p.pointer('release',view,(50,50))
    assert p.sketch.selection_kind=='region' and p.sketch.selected=={'A1'}, repr((p.sketch.selection_kind,p.sketch.selected,p.logs))
    assert p.active_region=='A1' and p.rule.currentIndex()==0 and p.count.value()==8
    # Multi-select A2 via region list -> mixed counts display '(8,12)', stepBy steps from x1 (8 -> 9) and skips locked A1.
    p.tabs.setCurrentIndex(2)
    sel = p.table.selectionModel()
    sel.select(p.table.model().index(0,0),C.QItemSelectionModel.ClearAndSelect|C.QItemSelectionModel.Rows)
    sel.select(p.table.model().index(1,0),C.QItemSelectionModel.Select|C.QItemSelectionModel.Rows)
    assert p.sketch.selected=={'A1','A2'} and p.active_region=='A2'
    assert p.count.lineEdit().text()=='(8,12)', repr(p.count.lineEdit().text())
    p.sketch.regions['A1'].locked = True
    p.tabs.setCurrentIndex(0)
    old_a1 = p.sketch.regions['A1'].grid
    p.count.stepBy(1)
    assert p.sketch.regions['A1'].grid is old_a1
    assert sorted(len(r)-1 for r in p.sketch.regions['A2'].grid.rims)==[8,8,9,9]
    p.count.setValue(10)
    assert p.sketch.regions['A1'].grid is old_a1
    assert sorted(len(r)-1 for r in p.sketch.regions['A2'].grid.rims)==[8,8,10,10]
    p.undo.click()
    p.undo.click()
    p.sketch.regions['A1'].locked = False
    assert sorted(len(r)-1 for r in p.sketch.regions['A2'].grid.rims)==[8,8,12,12]
    # Test Ctrl+H merges the two selected adjacent regions (A1 and A2).
    p.sketch.select_regions({'A1','A2'})
    p.key('merge')
    assert len(p.sketch.regions)==1
    p.undo.click()
    assert len(p.sketch.regions)==2
    # Test mixed rule kind shows '混合' / 'Mixed' and remains 3 items when cleared.
    p.sketch.regions['A1'].rules = (p.sketch.regions['A1'].rules[0]._replace(fixed=False, amount=0.25),)
    p.sketch.select_regions({'A1','A2'})
    p.region_order = ['A1','A2']
    p.load_region_params()
    assert p.rule.currentIndex()==3 and p.rule.currentText()==p.t('mixed_rules')
    p.rule.setCurrentIndex(0)
    assert p.rule.count()==3 and all(r.rules[0].mode==1 for r in p.sketch.regions.values())
    p.undo.click()
    while len(p.history.past)>mark:
        p.undo.click()
    assert len(p.sketch.regions)==1 and p.count.value()==8 and p.active_region is None
    p.tabs.setCurrentIndex(2)
    assert p.accepts('all')
    p.tabs.setCurrentIndex(0)
    click(50,50)
    p.key('escape')
    p.sketch.points[5] = (2.,.5,0.)
    p.refresh()
    for toggle in (False,True):
        p.through.setChecked(toggle)
        p.pointer('press',view,(-20,-20),False,False,False,False)
        p.pointer('move',view,(230,120))
        p.pointer('release',view,(230,120))
        assert (5 in p.sketch.nodes) == toggle
        p.undo.click()
    p.through.setChecked(False)
    p.undo.click()
    p.undo.click()
    assert len(p.sketch.points)==4 and not p.sketch.chain
    click(0,0)
    count = len(p.history.past)
    before = p.sketch.output()
    p.pointer('press',view,(0,0),False,False,False,False)
    p.pointer('move',view,(-25,5))
    p.key('escape')
    p.pointer('release',view,(-25,5))
    assert p.sketch.output() == before and p.sketch.chain == [1] and p.editing
    p.hover(view,(50,0),False,False,True)
    p.draw_hover()
    assert p.minus.isVisible() and p.preview.extra[0][1] == [p.preview.guides[1,2]]
    p.clear_hover()
    assert not p.minus.isVisible()
    p.hover(view, (-20,20), False,False,False)
    p.draw_hover()
    assert p.preview.extra and len(p.history.past) == count
    # While a selection exists and no stroke is active, empty surface hides the create dot.
    p.sketch.end_stroke()
    p.sketch.nodes = {1}
    assert p.hover_groups(view, (-20,20), False, False, False) == []
    p.sketch.nodes.clear()
    idle_dot = p.hover_groups(view, (-20,20), False, False, False)
    assert idle_dot and getattr(idle_dot[0], 'dot_radius', None) == 4
    p.sketch.nodes = {1}
    p.sketch.chain = [1]
    p.pointer('press',view,(0,0),False,False,False,False)
    p.pointer('move',view,(-25,5))
    assert p.sketch.output() != before
    p.pointer('press',view,(-25,5),False,False,False,True)
    p.pointer('release',view,(-25,5))
    assert p.sketch.output() == before and len(p.history.past) == count
    assert p.sketch.chain == [1]
    p.undo.click()
    assert not p.sketch.chain
    count = len(p.history.past)
    p.pointer('press',view,(0,0),False,False,False,False)
    p.pointer('move',view,(-10,0))
    p.pointer('move',view,(100,100))
    p.pointer('release',view,(100,100))
    assert len(p.history.past) == count and p.sketch.output() == before
    p.pointer('press',view,(0,0),False,True,False,False)
    p.pointer('move',view,(1,0))
    assert len(p.preview.extra[0][1][0]) == 33
    p.pointer('press',view,(1,0),False,True,False,True)
    p.pointer('release',view,(1,0))
    assert len(p.history.past) == count and p.sketch.output() == before
    p.table.item(0,1).setText('Lid')
    p.table.item(0,3).setCheckState(Q.Unchecked)
    assert not p.sketch.regions['A1'].visible
    assert not host.groups
    p.undo.click()
    assert p.sketch.regions['A1'].visible
    p.undo.click()
    assert p.sketch.regions['A1'].name == 'A1'
    p.redo.click()
    p.tabs.setCurrentIndex(2)
    p.table.selectRow(0)
    p.activate_row(0,0)
    p.tabs.setCurrentIndex(0)
    p.count.setValue(6)
    assert len(p.sketch.output()[1]) == 36
    p.language.setCurrentIndex(1)
    assert [p.tabs.tabText(i) for i in range(7)] == ['Guides', 'Brushes', 'Regions', 'Advanced', 'Shortcuts', 'Export', 'Settings']
    host.error = True
    p.safe(p.load)
    assert p.sketch.regions['A1'].name == 'Lid'
    assert 'only one' in p.console.toPlainText()
    assert not any(u'\u4e00' <= c <= u'\u9fff' for c in p.console.toPlainText())
    assert p.keys.editTriggers() == W.QAbstractItemView.NoEditTriggers
    p.tabs.setCurrentIndex(2)
    app.processEvents()
    if os.getenv('TOPO_UI_IMAGE'):
        p.grab().save(os.getenv('TOPO_UI_IMAGE'))
    p.toggle.click()
    assert not p.editing and not host.active
    assert p.loader.objectName() == 'loaded' and not p.toggle.objectName()
    app.sendEvent(p, G.QKeyEvent(C.QEvent.KeyPress, Q.Key_Z, Q.ControlModifier))
    assert p.count.value() == 8
    host.error = False
    p.load()
    assert not p.sketch.regions
    p.undo.click()
    assert p.sketch.regions['A1'].name == 'Lid'
    p.load()
    p.switch()
    p.tabs.setCurrentIndex(0)
    for xy in ((0,0),(100,100),(0,100),(100,0),(0,0)):
        click(*xy)
    assert p.logs[-1][0] == 'unfilled' and 'closed' in p.console.toPlainText()
    assert p.table.item(0,2).text() == 'Unfilled' and not p.sketch.chain
    assert p.sketch.regions['A1'].grid is None
    p.undo.click()
    assert not p.sketch.regions and len(p.sketch.chain) == 4
    p.redo.click()
    p.pointer('press',view,(100,100),False,False,False,False)
    p.pointer('move',view,(-50,50))
    p.pointer('release',view,(-50,50))
    assert p.sketch.regions['A1'].grid and p.sketch.output()[1]
    p.undo.click()
    assert p.sketch.regions['A1'].grid is None
    p.redo.click()
    assert p.sketch.regions['A1'].grid
    previous = p.sketch
    count = len(p.history.past)
    p.safe(p.open_file,__file__)
    assert p.logs[-1][0]=='file_invalid'
    assert p.sketch is previous and count==len(p.history.past)
    p.hover(view,(0,0),False,False,True)
    p.toggle.click()
    assert not p.minus.isVisible() and not p.alt_timer.isActive()
    for lang in (0,1):
        p.language.setCurrentIndex(lang)
        p.load()
        p.switch()
        rect(p.sketch)
        draw(p.sketch,[2,(4,0),(4,2),3])
        p.refresh()
        # Maya 2020's offscreen Qt plugin exits even on an empty QMessageBox.
        # The native Windows run and both host workflows exercise the dialogs.
        modal = not (C.qVersion().startswith('5.') and app.platformName()=='offscreen')
        region_controls(p,W,G,C,modal=modal)
        p.switch()
    p.load()
    p.switch()
    check_brush_ui(p,view)
    check_continuous_and_weld(p,view)
    check_advanced(p,view,modal)
    check_axis_snap(p,view)
    check_edit_tools(p,view)
    sketch_file = os.path.join(prefs,'filled.topoline')
    check_viewport(p,view,modal,sketch_file)
    filled = host.filled_frames
    p.open_file(sketch_file)
    assert len(p.sketch.output()[1])==64 and not p.render_faces.isChecked()
    p.undo.click()
    p.redo.click()
    assert not p.preview.tiles and host.filled_frames==filled
    p.set_values(p.defaults)
    p.load()
    if not p.editing:
        p.switch()
    view.visible = lambda pt:True
    region_spacing(p,W,C,click,60,modal=modal)
    check_transitions(p,W,C,click,60,modal=modal)
    from test_joins import plates
    from topoline.interaction import Preview
    p.sketch = plates(6,8)
    p.preview = Preview(p.sketch)
    p.refresh()
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['bridge'].click()
    click(200,100)
    p.set_first.click()
    p.group_dialog.confirm_btn.click()
    click(300,100)
    assert p.stage.result.transitions and p.stage.result.merges
    old = p.sketch.output()
    calls = []
    p.confirm_transition = lambda changes:calls.append('transition') or True
    p.confirm_merges = lambda keys:calls.append('merge') or False
    p.apply_edit.click()
    assert calls==['transition','merge'] and p.stage.result and p.sketch.output()==old
    p.confirm_merges = lambda keys:True
    p.apply_edit.click()
    assert calls==['transition','merge','transition'] and len(p.sketch.regions)==1
    p.undo.click()
    assert p.sketch.output()==old
    del p.confirm_transition,p.confirm_merges
    p.confirm_adaptive.click()
    assert not p.confirm_adaptive.isChecked() and p.preferences.status()==C.QSettings.NoError
    p.sketch = plates(6,8)
    p.preview = Preview(p.sketch)
    p.refresh()
    old = p.sketch.output()
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['bridge'].click()
    click(200,100)
    p.set_first.click()
    p.group_dialog.confirm_btn.click()
    click(300,100)
    assert p.stage.result.transitions and p.stage.result.merges
    calls = []
    p.confirm_merges = lambda keys:calls.append('merge') or True
    p.apply_edit.click()
    assert calls==['merge'] and len(p.sketch.regions)==1
    p.undo.click()
    assert p.sketch.output()==old and not p.confirm_adaptive.isChecked()
    del p.confirm_merges
    # Manual guide loop closure also skips the adaptive confirmation when unchecked.
    from topoline.interaction import guide_edit
    p.sketch = plates(6,8)
    p.preview = Preview(p.sketch)
    p.refresh()
    p.tabs.setCurrentIndex(0)
    draw(p.sketch,[2,5,3])
    before_guides = len(p.sketch.regions)
    assert guide_edit(p,'append',node=8)
    assert len(p.sketch.regions)==before_guides+1 and not p.sketch.chain
    assert p.sketch.regions['A3'].grid.adaptive
    p.tabs.setCurrentIndex(SETTINGS)
    app.processEvents()
    settings_page = p.tabs.widget(SETTINGS)
    assert settings_page.layout().heightForWidth(settings_page.width()) <= settings_page.height()
    # Switching tabs or advanced sub-tools must never resize the window.
    locked_size = p.size()
    for tool in ('section', 'join_weld', 'bridge', 'auto_relax', 'extend'):
        p.choose_advanced(tool)
        p.tabs.setCurrentIndex(3)
        app.processEvents()
        assert p.size() == locked_size, (tool, p.size(), locked_size)
        p.tabs.setCurrentIndex(SETTINGS)
        app.processEvents()
        assert p.size() == locked_size, (tool, p.size(), locked_size)
    for tab in range(p.tabs.count()):
        p.tabs.setCurrentIndex(tab)
        app.processEvents()
        assert p.size() == locked_size, (tab, p.size(), locked_size)
    assert len([b for b in p.findChildren(W.QPushButton) if b.text() == p.t('generate')]) == 1
    assert len(p.findChildren(W.QPlainTextEdit)) == 1
    p.confirm_adaptive.click()
    assert p.confirm_adaptive.isChecked()
    p.confirm_adaptive.click()
    assert not p.confirm_adaptive.isChecked()
    assert host.filled_frames==filled and not p.render_faces.isChecked()
    # confirm_weld_snap toggle bypasses confirm_weld / confirm_weld_batch without affecting confirm_join.
    p.confirm_weld_snap.click()
    assert not p.confirm_weld_snap.isChecked()
    assert p.confirm_weld(None, 1) is True
    assert p.confirm_weld_batch([('extrude_pt', 1), ('extrude_pt', 2)], 'extrude') is True
    p.loop_angle.setValue(60)
    # Shortcut W/C: failing preview auto-exits edit mode and restores the origin tab.
    p.sketch = plates(6, 8)
    p.preview = Preview(p.sketch)
    p.refresh()
    p.tabs.setCurrentIndex(0)
    p.sketch.selection_kind = 'guide'
    p.sketch.nodes.clear()
    p.sketch.lines = {(2, 3), (5, 6)}
    alerts = []
    orig_alert = p.alert
    p.alert = lambda k, t: alerts.append((k, t))
    try:
        p.shortcut_edit('join_weld')
        assert alerts and p.active_tool is None and p.stage is None and p.tabs.currentIndex() == 0
        # Shortcut C (bridge) success commits, clears active_tool, and returns to origin tab.
        p.bridge_mode.setCurrentIndex(0)
        p.confirm_adaptive.setChecked(False)
        p.sketch.lines = {(2, 3), (5, 6)}
        p.shortcut_edit('bridge')
        assert p.active_tool == 'bridge' and p.tabs.currentIndex() == 3
        p.shortcut_edit('bridge')
        assert p.active_tool is None and p.stage is None and p.tabs.currentIndex() == 0
        # Shortcut R enters ring session from tab 0; finishing returns to tab 0.
        p.key('ring')
        assert p.active_tool == 'section' and p.tabs.currentIndex() == 3
        p.commit_ring()
        assert p.active_tool is None and p.tabs.currentIndex() == 0
    finally:
        p.alert = orig_alert
    p.close()
    assert app._topoline is None
    reopened = show(host)
    assert not reopened.render_faces.isChecked() and not reopened.confirm_adaptive.isChecked()
    assert not reopened.confirm_weld_snap.isChecked() and reopened.loop_angle.value() == 60
    assert reopened.height() == 620
    assert not reopened.status.isHidden() and reopened.t('status_no_model') in reopened.status.text()
    assert len(reopened.status.text().split('<br>')) == 2
    reopened.close()
    host.settings_name = 'Other'
    other = show(host)
    assert other.render_faces.isChecked() and other.confirm_adaptive.isChecked()
    assert other.confirm_weld_snap.isChecked() and other.loop_angle.value() == 45
    assert not other.status.isHidden() and len(other.status.text().split('<br>')) == 2
    other.close()
    # Ring session safety: invalid click keeps session, re-clicking button keeps session,
    # and generate() rejects uncommitted ring bands.
    from test_advanced import Tube
    from topoline import advanced as _adv
    tube = Tube()
    class TubeMock(Mock):
        def read(self):
            return tube
    tp = show(TubeMock())
    tp.load()
    tp.switch()
    tp.tabs.setCurrentIndex(3)
    tp.choose_advanced('section')
    tp.method.setCurrentIndex(4)
    tp.loop_count.setValue(12)
    tp.ring_rows.setValue(2)
    loop1 = _adv.section(tp.sketch, (1., 0., 0.2), 12, 4, None, True)
    tp.begin_ring().place_first(loop1)
    class MissView(object):
        def hit(self, xy):
            return None
        def project(self, pt):
            return None
        def visible(self, pt):
            return False
        def global_point(self, xy):
            return C.QPoint(xy[0], xy[1])
    mv = MissView()
    tp.pointer('press', mv, (50, 50), False, False, False, False)
    tp.pointer('release', mv, (50, 50), False, False, False, False)
    assert tp.ring_session is not None and tp.ring_session.base is tp.sketch and tp.ring_session.ring_count == 1
    tp.begin_ring()
    assert tp.ring_session.ring_count == 1
    tp.advanced_buttons['section'].click()
    assert tp.ring_session is not None and tp.ring_session.ring_count == 1
    active = tp.ring_session.active_draft
    op = _adv.Extrusion(active, 2, active.ring_guide.axis)
    d1 = op.build(active, (0., 0., 0.3))
    tp.ring_session.push_extrude(d1, op, (0., 0., 0.3), 2)
    try:
        tp.generate()
        raise AssertionError('generate should reject active ring session')
    except Problem as exc:
        assert exc.args == ('finish_ring',), exc.args
    tp.close()
    print('UI PASS')


if __name__ == '__main__':
    prefs = tempfile.mkdtemp(prefix='topoline-prefs-',dir=C.QDir.currentPath())
    try:
        run(prefs)
    finally:
        shutil.rmtree(prefs)
