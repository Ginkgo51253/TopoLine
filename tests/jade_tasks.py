# -*- coding: utf-8 -*-
"""In-process integration replay against the artist's mesh. Frames come from VP2."""
from __future__ import division, unicode_literals
import json


def capture(section, caption, shortcut='', duration=2., cursor=None):
    if not recording:
        return
    app.processEvents()
    mc.refresh(force=True)
    stem = '%04d'%len(timeline)
    pixels = om.MImage()
    view.port.readColorBuffer(pixels,True)
    pixels.writeToFile(os.path.join(folder,stem+'.png'),'png')
    assert p.grab().save(os.path.join(folder,stem+'-panel.png'))
    timeline.append([stem,section,caption,shortcut,duration,cursor])
    with open(os.path.join(folder,'index.json'),'wb') as f:
        f.write(json.dumps(timeline).encode('ascii'))


def at(x,y):
    pos = view.project((x,y,12.))
    assert pos, (x,y)
    return tuple(int(round(t)) for t in pos)


def pick_at(point,ctrl=False,double=False,face=False):
    xy = at(*point)
    if face:
        p.held = 'face'
    try:
        p.pointer('press',view,xy,ctrl,False,False,False,double)
        p.pointer('release',view,xy)
    finally:
        p.held = None
    return xy


def stroke(begin,end,hot=None,brush=False):
    a,b = at(*begin),at(*end)
    p.held = hot
    try:
        p.pointer('press',view,a,False,brush,False,False)
        n = 9 if recording else 4
        for k in range(1,n+1):
            pos = tuple(int(x+(y-x)*k/n) for x,y in zip(a,b))
            p.pointer('move',view,pos)
            if recording:
                capture(*motion,duration=.09,cursor=pos)
        p.pointer('release',view,b)
    finally:
        p.held = None
    p.update_status()


def reset_example():
    p.reset_edit()
    p.end_gesture()
    p.sketch = sys.modules['_topoline_2.model'].Sketch(p.sketch.surface)
    p.preview = sys.modules['_topoline_2.interaction'].Preview(p.sketch)
    p.history = sys.modules['_topoline_2.history'].History()
    p.tabs.setCurrentIndex(0)
    p.set_values(p.defaults)
    p.refresh()


def patch(left,right,top=-8.,bottom=-14.,show=False):
    pts = [(left,top),(right,top),(right,bottom),(left,bottom),(left,top)]
    for i,pt in enumerate(pts):
        if show and i:
            for j in range(1,7):
                prev = pts[i-1]
                xy = at(*[a+(b-a)*j/6 for a,b in zip(prev,pt)])
                p.hover(view,xy,False,False,False)
                p.draw_hover()
                capture('画出轮廓','绿色预览表示可以闭合' if i==4 else '沿腹部形状布置关键点','移动鼠标',.08,xy)
        xy = pick_at(pt,double=i==0)
        if show:
            capture('画出轮廓',['双击模型开始第一条引导线','单击放置第二个点','转角处再放一个点','最后一个角点完成','回到起点闭合，自动铺出四边面'][i],
                    '双击' if not i else '单击',1.75 if i<4 else 3,xy)
    assert not p.sketch.chain and list(p.sketch.regions.values())[-1].grid, repr(list(p.logs)[-3:])


def change_camera(width,y):
    if not is_maya:
        return
    mc.setAttr('front.translateY',y)
    mc.setAttr('frontShape.orthographicWidth',width)
    mc.refresh(force=True)


def orbit_patch():
    """Inspect visibility in the actual viewport, using a test camera only."""
    from math import pi, sin, cos
    cam = mc.camera(orthographic=True,orthographicWidth=52.)[0]
    mc.lookThru(model_panel,cam)
    try:
        for j in range(97):
            angle = j*2*pi/96
            mc.xform(cam,worldSpace=True,translation=(100*sin(angle),-7.,100*cos(angle)),
                     rotation=(0,angle*180/pi,0))
            capture('检查遮挡','旋转视角，腹部填色在正面可见，转到背面后应被模型挡住',
                    '旋转视图',1.1 if j in (0,48,96) else .065)
    finally:
        mc.lookThru(model_panel,'front')
        mc.refresh(force=True)


def demonstrate(mode):
    global recording,folder,timeline,motion
    recording = is_maya and mode=='movie'
    timeline = []
    folder = os.path.join(root,'build','jade_capture')
    if recording and not os.path.isdir(folder):
        os.makedirs(folder)
    if is_maya:
        original = om.MFnMesh(om.MDagPath.getAPathTo(p.sketch.surface.node.object()))
        original_points = list(original.getPoints(om.MSpace.kWorld))
    change_camera(62,-2.37)
    capture('加载参考模型','导入 JadeToad.fbx，选中原网格，点击开始编辑','Maya 2020',3.6)
    if recording:
        for j in range(1,19):
            t = .5-.5*__import__('math').cos(j*3.14159/18)
            change_camera(62-38*t,-2.37-8.63*t)
            capture('加载参考模型','靠近腹部，先找一块曲率平缓的表面','缩放',.07)
    change_camera(24,-11.)
    patch(-4.,4.,show=True)
    assert len(p.sketch.output()[1])==64
    snap('jade-fill')
    p.count.setValue(6)
    assert len(p.sketch.output()[1])==36
    capture('铺设规则','段数均匀模式下，每条关键边设为 6 段，得到 36 个面','网格分段',2.7)
    p.key('undo')
    p.rule.setCurrentIndex(1)
    assert p.sketch.output()[1]
    capture('铺设规则','尺寸均匀按模型单位控制边长。取消更新选项可以保留旧区','网格尺寸',3.1)
    p.key('undo')
    assert len(p.sketch.output()[1])==64
    p.tabs.setCurrentIndex(0)
    pick_at((-4.,-8.))
    assert p.sketch.nodes=={1} and not p.sketch.chain
    capture('编辑点线','单击只选择，移动鼠标不会带出新线','单击顶点',2.,at(-4,-8))
    mid = (0.,-8.)
    pick_at(mid)
    assert p.sketch.lines=={(1,2)} and len(p.sketch.points)==4
    capture('编辑点线','单击一条边，整条边高亮','单击边',1.7,at(*mid))
    before_split = p.sketch.output()
    pick_at(mid,double=True)
    assert len(p.sketch.points)==5 and not p.sketch.chain
    assert before_split==p.sketch.output()
    capture('编辑点线','双击边中段，把已有网格顶点变成控制点，保留布线','双击边',2.8,at(*mid))
    p.key('undo')
    assert len(p.sketch.points)==4
    capture('编辑点线','撤销一次，恢复整条边','Ctrl + Z')
    p.key('redo')
    assert len(p.sketch.points)==5
    capture('编辑点线','重做可以找回插入的点','Ctrl + Y')
    p.key('undo')
    motion = ('编辑点线','拖动边，两个端点一起贴面移动','左键拖动')
    stroke(mid,(0.,-7.))
    assert p.sketch.points[1][1]>-7.6
    capture(*motion)
    p.key('undo')
    xy = pick_at((.46,-10.6),face=True)
    assert len(p.sketch.faces)==1
    capture('局部修整','按住 F 点选小面，用 Ctrl 加减选','F + 单击',2.2,xy)
    p.key('delete')
    assert len(p.sketch.output()[1])==63
    capture('局部修整','删除单面会留下真实孔洞，原模型保持不变','Delete')
    p.key('undo')
    pick_at((.46,-10.6),face=True,double=True)
    assert len(p.sketch.active_faces())==64
    capture('局部修整','双击面可选中它所在的整片区域','F + 双击')
    pick_at((6,-10))
    note('JADE draw, double, select, drag, insert, undo, redo, face, region, hole OK')
    p.tabs.setCurrentIndex(1)
    p.dispatch('wheel',False)
    if p.wheel.isVisible() and recording:
        p.wheel.grab().save(os.path.join(folder,'wheel.png'))
        capture('笔刷菜单','按住 B 移向目标笔刷，松开切换。也可用 Shift 加数字 1 至 5','按住 B',3.4)
    p.reset_keys()
    for tool,label,guide,where in [
        ('grab','抓取','局部拉动网格，调整走向',(-1,-11)),
        ('relax','松弛','在过密的位置来回刷，均匀间距',(-1,-11)),
        ('density','密度','向中心聚拢，加按 Ctrl 可反向',(1,-11)),
        ('push','推拉','从角点附近施力，连同引导线一起调整',(-4,-8))]:
        p.brush_buttons[tool].click()
        p.controls[tool][0].setValue(6.)
        before = p.sketch.output()
        motion = ('笔刷  /  '+label,guide,'Shift + 拖动')
        capture(*motion)
        stroke(where,(where[0]+.56,where[1]-.4),brush=True)
        assert before!=p.sketch.output(),repr((tool,list(p.logs)[-2:]))
        capture(*motion,duration=1.35)
        note(('JADE brush OK',tool))
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['auto_relax'].click()
    pick_at((0,-11))
    assert p.apply_edit.isEnabled(),p.edit_status.text()
    capture('自动松弛','单击区域预览整体松弛，检查受保护的边界','高级',2.7)
    p.apply_edit.click()
    capture('自动松弛','确认后保留调整结果，也可以一次撤销','确认松弛')
    p.tabs.setCurrentIndex(1)
    p.brush_buttons['vertex'].click()
    p.vertex_step.setValue(.8)
    motion = ('笔刷  /  顶点','沿表面等距布点，松手结束这一笔','Shift + 拖动')
    stroke((-3,-16),(3,-16),brush=True)
    assert len(p.sketch.points)>8
    capture(*motion)
    p.key('undo')
    note('JADE auto relax and vertex brush OK')
    reset_example()
    pick_at((-3,-11),double=True)
    pick_at((0,-11))
    p.key('escape')
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['extend'].click()
    pick_at((-3,-11))
    pick_at((0,-11),ctrl=True)
    capture('伸出','画一段开放线，Esc 停笔，选中两端','Ctrl + 单击')
    motion = ('伸出','沿参考段的方向拖动，重复线段','E + 拖动')
    stroke((-3,-11),(1,-11),'extend')
    assert len(p.sketch.points)>2,repr(list(p.logs)[-3:])
    capture(*motion)
    p.key('undo')
    p.advanced_buttons['extrude'].click()
    p.copy_rows.setValue(3)
    motion = ('边缘复制','设置三排，向边的外侧拖出连续面带','D + 拖动')
    capture(*motion)
    stroke((-1.5,-11),(-1.5,-14),'extrude')
    assert len(p.sketch.output()[1])==3
    capture(*motion)
    note('JADE E & D OK')
    reset_example()
    for x in (-5.,1.):
        pick_at((x,-11.),double=True)
        pick_at((x+4.,-11.))
        p.key('escape')
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['join_weld'].click()
    pick_at((-1,-11))
    pick_at((1,-11))
    assert p.apply_edit.isEnabled() and len(p.stage.result.pairs)==1
    capture('点焊接','新例子中选两条线的端点，中点贴面也可改为保留 A 或 B','点选两个端点',3.1)
    p.apply_edit.click()
    assert len(p.sketch.points)==3
    capture('点焊接','确认后两个端点变成一个共用点。按 Esc 退出工具','确认焊接')
    p.key('escape')
    reset_example()
    patch(-6.,-1.)
    patch(1.,6.)
    initial = p.sketch.output()
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['join_weld'].click()
    pick_at((-1.,-11))
    assert not p.apply_edit.isEnabled() and p.stage.left
    capture('焊接','先选左侧开口边，蓝色标出 A 边','单击第一条边',2.4,at(-1,-11))
    pick_at((1.,-11))
    assert p.apply_edit.isEnabled(),repr(p.edit_status.text())
    capture('焊接','再选右边，白色是 B 边，黄虚线表示配对','单击第二条边',3.,at(1,-11))
    def weld_prompt():
        dialog = W.QApplication.activeModalWidget()
        if dialog and dialog.windowTitle()==p.t('merge_title'):
            if recording:
                dialog.grab().save(os.path.join(folder,'merge.png'))
                capture('合并确认','核对 A1 和 A2。取消可返回预览，合并后可一步撤销','合并  /  Y',3.)
            dialog.positive.click()
    C.QTimer.singleShot(180,weld_prompt)
    p.apply_edit.click()
    assert len(p.sketch.regions)==1 and not p.active_tool
    assert tuple(map(len,p.sketch.output()))==(153,128)
    capture('焊接','确认焊接与区域合并，9 对顶点共用一条缝','确认焊接',2.6)
    p.key('undo')
    assert p.sketch.output()==initial
    p.advanced_buttons['bridge'].click()
    p.bridge_rule.setCurrentIndex(2)
    p.bridge_rows.setValue(3)
    pick_at((-1,-11))
    p.set_first.click()
    p.group_dialog.confirm_btn.click()
    pick_at((1,-11))
    assert p.apply_edit.isEnabled(),repr(p.edit_status.text())
    capture('边连接','撤销焊接。左侧设为 A 组，选右边，跨空隙铺三排面','高级',3.4)
    p.confirm_merges=lambda keys: True
    p.apply_edit.click()
    del p.confirm_merges
    assert len(p.sketch.output()[1])==152
    capture('边连接','确认连接并合并，两片区域现在由四边面相连','确认连接',2.5)
    note('JADE weld and bridge OK')
    regions_and_rings()
    if is_maya:
        assert original_points==list(original.getPoints(om.MSpace.kWorld))
        note('JADE original FBX vertices unchanged')
    if recording:
        note(('movie',len(timeline)))

def regions_and_rings():
    global motion
    reset_example()
    patch(-6,-1)
    p.tabs.setCurrentIndex(2)
    p.table.selectRow(0)
    p.table.item(0,1).setText('Belly_L')
    capture('区域管理','双击区域名改名，列表显示面数与铺设规则','区域')
    for key,caption in [('lock','锁定当前区域，防止误改'),('unlock','取消锁定后可以继续编辑'),
                        ('hide','隐藏区域会从生成结果中排除它'),('show','恢复显示，原来的网格仍然保留')]:
        p.table.selectRow(0)
        p.region(key)
        capture('区域管理',caption,'锁定 / 显隐',1.65)
    p.table.selectRow(0)
    p.region('rebuild')
    assert len(p.sketch.output()[1])==64
    capture('区域管理','重算四边面会按当前规则重新铺设','重算四边面')
    def mirror():
        dialog = W.QApplication.activeModalWidget()
        if dialog:
            next(b for b in dialog.buttons() if b.text()=='X').click()
    C.QTimer.singleShot(160,mirror)
    p.region('mirror')
    assert len(p.sketch.regions)==2
    capture('区域镜像','沿 X 轴镜像并贴回对侧表面，检查左右间距','镜像  /  X',2.6)
    p.table.selectRow(1)
    def adjust():
        dlg = W.QApplication.activeModalWidget()
        if dlg and hasattr(dlg,'candidate'):
            dlg.count.setValue(12)
            dlg.preview.click()
            if recording:
                dlg.grab().save(os.path.join(folder,'rule.png'))
            (dlg.apply if dlg.candidate else dlg.cancel).click()
    C.QTimer.singleShot(170,adjust)
    p.region('region_rule')
    assert len(p.sketch.output()[1])==208,repr(list(p.logs)[-3:])
    capture('局部密度','只调整右侧区域。将 8 段改成 12 段，预览后应用','设置铺设规则',3.5)
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['join_weld'].click()
    pick_at((-1,-11))
    pick_at((1,-11))
    assert not p.apply_edit.isEnabled()
    capture('分段检查','8 段与 12 段不能直接焊接，读下方的分段提示','焊接工具',3.4)
    p.key('escape')
    p.advanced_buttons['bridge'].click()
    p.bridge_rule.setCurrentIndex(2)
    p.bridge_rows.setValue(5)
    pick_at((-1,-11))
    p.set_first.click()
    p.group_dialog.confirm_btn.click()
    pick_at((1,-11))
    note(('JADE transition',p.edit_status.text()))
    assert p.apply_edit.isEnabled(),repr(p.edit_status.text())
    capture('自适应过渡','保留两边密度，检查中间的过渡面带再确认','边连接',3.2)
    p.confirm_merges=lambda groups:True
    p.confirm_transition=lambda changes:True
    p.apply_edit.click()
    del p.confirm_merges,p.confirm_transition
    assert len(p.sketch.regions)==1
    capture('自适应过渡','两次确认后，只在接缝处形成过渡','确认连接',2.4)
    note('JADE rename, mirror, hide, lock, rebuild, rule, unequal OK')
    reset_example()
    patch(-5.,0.)
    for j,(x,y) in enumerate(((0,-8),(5,-8),(5,-14),(0,-14))):
        pos = pick_at((x,y),double=j==0)
        capture('共边铺面',['双击已有顶点开始相邻区域','沿同一曲面继续画线','保持边界走向平顺','接回原来的角点，自动借用公共边'][j],
                '双击旧点' if not j else '单击',1.4,pos)
    assert len(p.sketch.regions)==2
    p.tabs.setCurrentIndex(2)
    p.table.selectAll()
    capture('合并区域','选中两片共边区域，合并会保留内部引导线','Ctrl + 选行')
    p.region('merge')
    assert tuple(map(len,p.sketch.output()))==(153,128)
    capture('合并区域','检查合并后总面数，确认没有丢失局部网格','合并')
    if recording:
        orbit_patch()
    p.tabs.setCurrentIndex(4)
    capture('快捷键','点线、选面与笔刷在各页签共用同一视口','Ctrl + Tab',2.8)
    p.tabs.setCurrentIndex(5)
    path = base+'-JadeToad.topoline'
    p.save_file(path)
    capture('存取草图','导出 .topoline 保存当前进度。关闭面板前先保存','导出草图',3.)
    p.open_file(path)
    assert len(p.sketch.output()[1])==128
    capture('存取草图','重新载入同一模型，保持单位、位置一致，再导入','导入草图',3.)
    p.generate()
    name = p.logs[-1][1][0]
    assert output_count(name)==128
    capture('生成模型','可见区域生成独立的 TopoMesh，不改动原网格','生成模型',2.6)
    p.key('undo')
    assert output_count(name)==0
    note('JADE shared edge, merge, save, import, generate, undo OK')
    reset_example()
    change_camera(62,-2.37)
    p.tabs.setCurrentIndex(3)
    p.advanced_buttons['section'].click()
    p.method.setCurrentIndex(3)
    p.loop_count.setValue(32)
    pos = at(0,-13.)
    p.hover(view,pos,False,False,False)
    p.draw_hover()
    capture('套环','截面法线选世界 Y 轴，悬停预览腹部横截面','套环  /  32 点',3.,pos)
    pick_at((0,-13.))
    assert len(p.sketch.points)==32,repr(list(p.logs)[-3:])
    capture('套环','单击放置闭环，浅蓝色选区可以继续复制','单击放置',2.4,pos)
    p.copy_rows.setValue(4)
    p.axis_snap.button(2).click()
    motion = ('轴向复制','按住 D 沿 Y 轴拉出四排，检查背面遮挡','D + 拖动')
    stroke((0,-13),(0,-10),'extrude')
    assert p.sketch.regions and p.sketch.output()[1]
    note(('JADE belt',len(p.sketch.regions),list(p.logs)[-2:]))
    capture(*motion,duration=2.8)
    snap('jade-belt')
    if is_maya:
        shell_script = os.path.join(root,'tests','jade_shell.py')
        with open(shell_script,'rb') as f:
            eval(compile(f.read(),'<jade_shell>','exec'),globals())
        wrap_jade()
