# -*- coding: utf-8 -*-
"""Compose VP2 captures and the contemporaneous PySide panel at 1080p."""
from pathlib import Path
import json, os, subprocess, shutil
from PIL import Image,ImageFont,ImageDraw,ImageOps
from functools import lru_cache

base=Path(__file__).resolve().parents[1]
src=base/'build'/'jade_capture'
out=base/'交付物'/'视频'
out.mkdir(exist_ok=True,parents=True)
T=json.loads((src/'index.json').read_text('utf8'))
assert T[-1][1]=='检查独立模型'
fps=24
target=out/'JadeToad_Maya_TopoLine.mp4'
chapters={'加载参考模型':'载入与定位','画出轮廓':'双击起线与铺面','编辑点线':'选点、选边与插点','局部修整':'单面与整区选择','检查遮挡':'旋转检查正背面遮挡',
          '笔刷菜单':'五种笔刷','自动松弛':'自动松弛','笔刷  /  顶点':'顶点笔刷','伸出':'伸出与边缘复制','点焊接':'端点焊接','焊接':'两条边焊接',
          '边连接':'边连接','区域管理':'区域管理与镜像','局部密度':'设置密度与自适应过渡','共边铺面':'借用共边与合并','快捷键':'快捷键与草图存取','套环':'套环与轴向复制','全身示例':'导入六区练习草图','检查独立模型':'全身网格检查'}
@lru_cache(None)
def font(sz,bold=False):
    return ImageFont.truetype(str(Path(os.environ['WINDIR'])/'Fonts'/('msyhbd.ttc' if bold else 'msyh.ttc')),sz)

def label(draw,xy,txt,sz=26,fill='#edf4f7',bold=False,anchor='lm'):
    draw.text(xy,txt,font=font(sz,bold),fill=fill,anchor=anchor)

def stamp(sec):
    return '%02d:%02d'%(int(sec)//60,int(sec)%60)

def render(row,progress,chapter):
    stem,topic,caption,keys,duration,cur=row
    im=Image.new('RGB',(1920,1080),'#101822')
    d=ImageDraw.Draw(im)
    d.rectangle((0,0,1919,81),fill='#151f2b')
    label(d,(40,39),'TopoLine',36,'#71eed4',True)
    label(d,(255,40),'玉蟾重拓扑   /   JadeToad.fbx',30,'#e6eff6',True)
    label(d,(1876,40),'MAYA  2020.4    /    VIEWPORT  2.0',23,'#96afc4',True,'rm')
    frame=Image.open(src/(stem+'.png')).convert('RGB')
    x,y,w,h = 34,96,1134,858
    im.paste(frame.resize((w,h),Image.Resampling.LANCZOS),(x,y))
    if cur:
        u,v=x+int(cur[0]*w/frame.width),y+int(cur[1]*h/frame.height)
        if x+10<=u<=x+w-10 and y+10<=v<=y+h-10:
            for r,c,z in [(19,'#0c2733',5),(18,'#ffe979',3)]:
                d.ellipse((u-r,v-r,u+r,v+r),outline=c,width=z)
            if '双击' in keys:
                d.ellipse((u-24,v-24,u+24,v+24),outline='#ffe979',width=2)
    if topic=='笔刷菜单' and (src/'wheel.png').exists():
        wheel=Image.open(src/'wheel.png').convert('RGBA')
        wheel=wheel.resize((410,410),Image.Resampling.LANCZOS)
        im.paste(wheel,(394,310),wheel)
    d.rounded_rectangle((1190,96,1886,954),radius=16,fill='#1a2634')
    label(d,(1230,151),'%02d'%chapter,30,'#71eed4',True)
    label(d,(1310,151),topic,33,'#f2f6fa',True)
    panel=Image.open(src/(stem+'-panel.png')).convert('RGB')
    if topic=='局部密度' and (src/'rule.png').exists():
        panel=Image.open(src/'rule.png').convert('RGB')
    if topic=='合并确认':
        panel=Image.open(src/'merge.png').convert('RGB')
    scale=min(1.42,620/panel.width,625/panel.height)
    panel=panel.resize(tuple(round(x*scale) for x in panel.size),Image.Resampling.LANCZOS)
    im.paste(panel,(1538-panel.width//2,512-panel.height//2))
    d.rounded_rectangle((1230,855,1846,919),radius=12,fill='#224842')
    label(d,(1538,885),keys,30,'#96f8e4',True,'mm')
    label(d,(43,1010),caption,34,'#f5f8fb',True)
    label(d,(1870,1012),stamp(progress*total)+'   /   '+stamp(total),24,'#95adc1',False,'rm')
    d.rectangle((0,1070,1919,1079),fill='#293e4a')
    d.rectangle((0,1070,int(1919*progress),1079),fill='#6ce9ce')
    return im

total=sum(float(r[4]) for r in T)
sections=[]
c=0
for row in T:
    if row[1] in chapters and all(m[0]!=row[1] for m in sections):
        sections.append((row[1],c,chapters[row[1]]))
    c+=row[4]
meta=src/'menu.ffmeta'
data=';FFMETADATA1\ntitle=TopoLine • JadeToad 四边面重拓扑\n'
for i,(_,start,title) in enumerate(sections):
    end=sections[i+1][1] if i<len(sections)-1 else total
    data+='[CHAPTER]\nTIMEBASE=1/1000\nSTART=%d\nEND=%d\ntitle=%s\n'%(round(start*1000),round(end*1000),title)
meta.write_text(data,'utf8')
tmp=src/'master.mp4'
proc=subprocess.Popen(['ffmpeg','-hide_banner','-loglevel','error','-y','-f','rawvideo','-pix_fmt','rgb24',
                       '-s','1920x1080','-r',str(fps),'-i','-','-i',str(meta),'-map','0:v','-map_metadata','1',
                       '-map_chapters','1','-an','-vcodec','libx264','-threads','6','-crf','16','-preset','veryfast',
                       '-pix_fmt','yuv420p','-movflags','+faststart',str(tmp)],stdin=subprocess.PIPE)
ticks=0
sec=0
for i,row in enumerate(T):
    chapter=sum(t[1]<=sec+.00001 for t in sections)
    img=render(row,sec/total,chapter)
    if row[1] in ['局部密度','焊接','笔刷菜单','检查独立模型','高级','全身示例'] and row[4]>1:
        img.resize((960,540)).save(src/('qc'+row[0]+'.png'))
    sec+=row[4]
    data=img.tobytes()
    while ticks<round(sec*fps):
        proc.stdin.write(data)
        ticks+=1
proc.stdin.close()
assert proc.wait()==0
shutil.copyfile(tmp,target)
for key,name in [('six.topoline','JadeToad_六区.topoline'),('shell.topoline','JadeToad_整合.topoline'),('shell.obj','JadeToad_全身.obj'),('JadeToad.topoline','JadeToad_腹部.topoline')]:
    shutil.copyfile(base/'build'/('maya-'+key),out/name)
print('video',ticks,sec,target.stat().st_size)
print(sections)
