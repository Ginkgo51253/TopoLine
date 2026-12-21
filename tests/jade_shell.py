# -*- coding: utf-8 -*-
"""Prepare a reusable six-patch practice sketch for the JadeToad FBX in Maya."""
from __future__ import division, unicode_literals
from math import pi, sin, cos
from collections import Counter
import json


def project_cage(n):
    geo = sys.modules['_topoline_2.geometry']
    s = sys.modules['_topoline_2.model'].Sketch(p.sketch.surface,(n,True,35))
    surface = s.surface
    cache,handles = {},{}
    with open(os.path.join(root,'build','jade-cage.json'),'rb') as f:
        for k,pt in json.load(f):
            cache[tuple(k)] = surface.closest(tuple(pt))
    assert len(cache)==6*n*n+2, 'Rebuild the sampling data with tests/jade_uv.py'
    for axis,sign in [(2,1),(0,1),(0,-1),(1,1),(1,-1),(2,-1)]:
        def key(i,j):
            v = [0,0,0]
            v[axis] = n*sign
            v[(axis+1)%3] = (2*i-n)*sign
            v[(axis+2)%3] = 2*j-n
            return tuple(v)
        corners = [key(i,j) for i,j in ((0,0),(n,0),(n,n),(0,n))]
        for k in corners:
            if k not in handles:
                handles[k] = s.new_point(cache[k])
        def index(i,j):
            return j*(n+1)+i
        vertices = [cache[key(i,j)] for j in range(n+1) for i in range(n+1)]
        faces = []
        for j in range(n):
            for i in range(n):
                a = index(i,j)
                f = (a,a+1,a+n+2,a+n+1)
                def score(face):
                    x,y,z,w = [vertices[t] for t in face]
                    normal = geo.unit(geo.cross(geo.sub(y,x),geo.sub(z,x)))
                    other = geo.unit(geo.cross(geo.sub(z,x),geo.sub(w,x)))
                    return geo.dot(normal,other)
                faces.append(max((f,f[1:]+f[:1]),key=score))
        grid = geo.Grid(vertices,faces)
        grid.validate()
        grid.rims = [tuple(index(i,0) for i in range(n+1)),tuple(index(n,i) for i in range(n+1)),
                     tuple(index(n-i,n) for i in range(n+1)),tuple(index(0,n-i) for i in range(n+1))]
        r = s._add([handles[k] for k in corners],grid)
        r.name = 'XYZ'[axis]+('+' if sign>0 else '-')
    return s


def wrap_jade():
    reset_example()
    geo = sys.modules['_topoline_2.geometry']
    n = 22
    draft = project_cage(n)
    note(('cage',n))
    p.count.setValue(n)
    path = base+'-six.topoline'
    project = sys.modules['_topoline_2.project']
    with open(path,'wb') as f:
        f.write(project.encode(draft,p.values))
    p.tabs.setCurrentIndex(5)
    capture('全身示例','导入随附的六区练习草图。脚本已完成全身采样和贴面','导入草图',4.)
    p.open_file(path)
    p.tabs.setCurrentIndex(2)
    assert len(p.sketch.regions)==6
    snap('jade-shell')
    capture('全身示例','六片区域覆盖外形，沿边界检查眼窝和嘴角','六区草图',3.5)
    p.table.selectAll()
    capture('全身示例','选择全部区域，相邻区域已有相同的边界采样','Ctrl + A',2.)
    p.region('merge')
    vertices,faces = p.sketch.output()
    count = Counter(geo.edge(a,b) for f in faces for a,b in geo.pairs(f))
    directed = Counter(e for f in faces for e in geo.pairs(f))
    assert len(p.sketch.regions)==1 and len(faces)==6*n*n and len(vertices)==6*n*n+2
    assert set(count.values())=={2} and set(directed.values())=={1}
    note(('closed cage V/F',len(vertices),len(faces)))
    capture('全身示例','合为一个闭合外壳，共 %d 个四边面'%len(faces),'合并',2.8)
    p.tabs.setCurrentIndex(5)
    p.save_file(base+'-shell.topoline')
    p.open_file(base+'-shell.topoline')
    assert p.sketch.output()==(vertices,faces)
    note('JADE merged sketch reloaded')
    p.generate()
    name = p.logs[-1][1][0]
    assert output_count(name)==len(faces)
    with open(base+'-shell.obj','wb') as f:
        for pt in vertices:
            f.write(('v %.8f %.8f %.8f\n'%tuple(pt)).encode('ascii'))
        for face in faces:
            f.write(('f %d %d %d %d\n'%tuple(i+1 for i in face)).encode('ascii'))
    p.switch()
    camera = mc.camera(orthographic=True,orthographicWidth=62.)[0]
    mc.lookThru(model_panel,camera)
    mc.select(name,r=True)
    mc.isolateSelect(model_panel,state=True)
    mc.isolateSelect(model_panel,addSelected=True)
    mc.select(clear=True)
    mc.modelEditor(model_panel,edit=True,wireframeOnShaded=True)
    mc.modelEditor(model_panel,edit=True,displayAppearance='smoothShaded')
    steps = 120 if recording else 4
    for j in range(steps+1):
        angle = j*2*pi/steps
        mc.xform(camera,worldSpace=True,translation=(100*sin(angle),-2.37,100*cos(angle)),
                 rotation=(0,angle*180/pi,0))
        mc.refresh(force=True)
        if j in (0,steps//4,steps//2):
            snap('shell-view'+str(j))
        capture('检查独立模型','隔离 TopoMesh，旋转检查外形。凹陷和关节仍需手工细化','线框检查',
                2.5 if j in (0,steps) else .065)
    mc.isolateSelect(model_panel,state=False)
    mc.select(source,r=True)
