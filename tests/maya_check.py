# -*- coding: utf-8 -*-
"""Run in a dedicated mayapy process, never in the artist's session."""
import sys
import os
import maya.standalone
maya.standalone.initialize(name='python')
sys.path.insert(0, os.path.join(os.path.dirname(__file__), '..', 'src'))
from topoline.maya import cmds, Surface, Output, Lines, delete_temp, Problem, Host
from topoline.interaction import Preview
from topoline.model import Sketch


def run():
    assert cmds.about(batch=True) and not cmds.ls(type='mesh')
    obj = cmds.polyPlane(w=20, h=20, ch=False)[0]
    cmds.move(2, 3, 1, obj)
    cmds.select(obj)
    previous_unit = cmds.currentUnit(query=True,linear=True)
    try:
        cmds.currentUnit(linear='m')
        assert abs(Surface().unit_scale-100.)<1.e-7
    finally:
        cmds.currentUnit(linear=previous_unit)
    src = Surface()
    print((src.name, src.center, src.size))
    assert src.closest((1., 9., 1.)) == (1., 3., 1.)
    s = Sketch(src)
    for x,z in [(1,1), (5,1), (5,5), (1,5)]:
        s.append(src.closest((x, 0., z)))
    s.finish()
    l = Lines()
    l.update((165, 220, 120), [list(s.points.values())])
    delete_temp(l.node)
    assert not cmds.ls(type='nurbsCurve')
    # Exercise the curve fallback without requiring an interactive viewport.
    host = Host()
    host.ui = type('UI',(object,),{'sketch':s})()
    host.draw(Preview(s).groups())
    assert host.layers and cmds.ls(type='nurbsCurve')
    host.draw([])
    assert not host.layers and not cmds.ls(type='nurbsCurve')
    cmd = Output(*s.output())
    assert cmds.polyEvaluate(cmd.name, face=True) == 64
    cmd.undo()
    assert not cmds.objExists(cmd.name)
    cmd.redo()
    assert cmds.polyEvaluate(cmd.name, face=True) == 64
    assert cmds.ls(sl=True) == [obj]
    print('MAYA BATCH PASS')


try:
    run()
finally:
    maya.standalone.uninitialize()
