# -*- coding: utf-8 -*-
"""Local, read-only checks for the rendered lesson and its companion files."""
from collections import Counter, defaultdict
from pathlib import Path
import json
import subprocess

folder = Path(__file__).resolve().parents[1]/'交付物'/'视频'


def movie():
    path = folder/'JadeToad_Maya_TopoLine.mp4'
    probe = subprocess.check_output([
        'ffprobe','-v','error','-select_streams','v:0','-show_streams',
        '-show_chapters','-of','json',str(path)])
    info = json.loads(probe)
    stream, = info['streams']
    assert (stream['codec_name'],stream['width'],stream['height'])==('h264',1920,1080)
    assert stream['r_frame_rate']=='24/1'
    chapters = info['chapters']
    assert len(chapters)==19 and chapters[0]['start']==0
    assert all(c['tags']['title'] for c in chapters)
    assert all(a['end']==b['start'] for a,b in zip(chapters,chapters[1:]))
    assert abs(float(chapters[-1]['end_time'])-float(stream['duration'])) < .05
    subprocess.run(['ffmpeg','-v','error','-xerror','-i',str(path),
                    '-map','0:v:0','-f','null','-'],check=True)
    print('Decoded',stream['nb_frames'],'frames and checked',len(chapters),'chapters')


def geometry():
    lines = (folder/'JadeToad_全身.obj').read_text('ascii').splitlines()
    points = [tuple(map(float,l.split()[1:])) for l in lines if l.startswith('v ')]
    faces = [tuple(int(i)-1 for i in l.split()[1:]) for l in lines if l.startswith('f ')]
    assert len(set(points))==len(points)==2906
    assert len(set(tuple(sorted(f)) for f in faces))==len(faces)==2904
    assert all(len(f)==len(set(f))==4 for f in faces)
    directed = Counter((a,b) for f in faces for a,b in zip(f,f[1:]+f[:1]))
    assert all(n==1 and directed[b,a]==1 for (a,b),n in directed.items())
    connected = defaultdict(set)
    for a,b in directed:
        connected[a].add(b)
    visited, stack = set(),[0]
    while stack:
        node = stack.pop()
        if node not in visited:
            visited.add(node)
            stack.extend(connected[node]-visited)
    assert visited==set(range(len(points)))
    for name,count,total in [('六区',6,2904),('整合',1,2904),('腹部',1,128)]:
        sketch = json.loads((folder/('JadeToad_'+name+'.topoline')).read_bytes())
        assert sketch['format']=='TopoLine' and len(sketch['regions'])==count
        assert sum(len(r['grid']['faces']) for r in sketch['regions'])==total
        if name=='整合':
            grid = sketch['regions'][0]['grid']
            assert [tuple(f) for f in grid['faces']]==faces
            assert all(abs(a-b)<1e-7 for p,q in zip(points,grid['vertices']) for a,b in zip(p,q))
    print('Closed quad mesh V/E/F',len(points),len(directed)//2,len(faces))


if __name__=='__main__':
    movie()
    geometry()
