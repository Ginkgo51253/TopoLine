# -*- coding: utf-8 -*-
"""Extra workflow for the supplied mesh, always inside a dedicated process."""
from __future__ import division


def jade(mode):
    global p, source, model_panel, original_hilite
    p = launch()
    if is_maya:
        mc.loadPlugin('fbxmaya',quiet=True)
        path = os.path.join(root,'..',u'参考','models','JadeToad.fbx')
        mc.file(path,i=True,type='FBX',ignoreVersion=True,mergeNamespacesOnClash=False,
                namespace='JadeToad', returnNewNodes=True)
        meshes = mc.ls(type='mesh',long=True,noIntermediate=True)
        assert len(meshes)==1, meshes
        source = mc.listRelatives(meshes[0],parent=True,fullPath=True)[0]
        mc.select(source,r=True)
        model_panel = next(k for k in mc.getPanel(visiblePanels=True) if mc.getPanel(typeOf=k)=='modelPanel')
        original_hilite = mc.modelEditor(model_panel,q=True,selectionHiliteDisplay=True)
        mc.lookThru(model_panel,'front')
        mc.modelEditor(model_panel,edit=True,grid=False,displayAppearance='smoothShaded',
                       displayTextures=False, useDefaultMaterial=True, headsUpDisplay=False)
        mc.viewFit('front',all=False,fitFactor=.88)
        mc.refresh(force=True)
        note(('FBX',source,mc.exactWorldBoundingBox(source)))
    else:
        if mode=='interactive':
            # A distinct, compact test window can be identified even if the
            # artist already has an untitled scene open in another process.
            frame = p.host.parent()
            frame.showNormal()
            frame.resize(1320,900)
            app.processEvents()
        setup(True)
        source.name = 'JadeToad_TopoLine_Test'
        if mode=='interactive':
            frame.setWindowTitle('TopoLine | JadeToad test | 3ds Max | %d'%os.getpid())
    app.processEvents()
    p.switch()
    activate()
    p.move(15,70)
    if mode=='interactive' and not is_maya:
        p.move(frame.mapToGlobal(C.QPoint(frame.width()-370,145)))
    p.setWindowTitle(u'TopoLine | JadeToad | '+target.upper())
    snap('jade-start')
    note(('ready',os.getpid(),mode,source if is_maya else source.name))
    if mode=='interactive':
        return
    with open(os.path.join(root,'tests','jade_tasks.py'),'rb') as src:
        eval(compile(src.read(),'<jade_tasks>','exec'),globals())
    demonstrate(mode)
    note('JADE PASS')
