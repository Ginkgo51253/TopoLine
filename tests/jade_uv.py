# -*- coding: utf-8 -*-
"""Offline correspondence for the optional JadeToad training sketch, Python 3 + numpy."""
from pathlib import Path
from collections import Counter
import json
import numpy as np

root = Path(__file__).resolve().parents[1]
lines = (root.parent/'参考/models/JadeToad.obj').read_bytes().splitlines()
v = np.array([[float(x) for x in l.split()[1:4]] for l in lines if l.startswith(b'v ')])
f = np.array([[int(a.split(b'/')[0])-1 for a in l.split()[1:]] for l in lines if l.startswith(b'f ')])
i,j = f.ravel(),np.roll(f,-1,axis=1).ravel()
assert len(set(zip(i,j)))==len(i) and set(zip(i,j))==set(zip(j,i))

def norm(a):
    return np.linalg.norm(a,axis=-1,keepdims=True)


def unit(a):
    return a/np.maximum(norm(a),1e-14)


def average(a,w):
    out = np.zeros_like(a)
    np.add.at(out,i,a[j]*w)
    return out/np.bincount(i,w[:,0])[:,None]


def fit(steps):
    center = (v.max(0)+v.min(0))/2
    a = unit(v-center)
    weights = 1/norm(v[i]-v[j])
    for k in range(steps):
        a = unit(.20*a+.80*average(a,weights))
        a = unit(a-(a.mean(0)-unit(v-center).mean(0))*.55)
    u = a[f]
    bad = np.linalg.det(u)<=0
    print('sphere flipped',bad.sum())
    return u


def grid(n,triangles):
    keys,idx,faces = [],{},[]
    for axis in range(3):
        for sign in (1,-1):
            old = []
            for y in range(n+1):
                row = []
                for x in range(n+1):
                    t = [0]*3
                    t[axis] = n*sign
                    t[(axis+1)%3] = (2*x-n)*sign
                    t[(axis+2)%3] = 2*y-n
                    k = tuple(t)
                    if k not in idx:
                        idx[k]=len(keys)
                        keys.append(k)
                    row.append(idx[k])
                    if x and y:
                        faces.append([old[x-1],old[x],row[x],row[x-1]])
                old = row
    faces = np.asarray(faces)
    U = unit(np.tan(np.array(keys)*np.pi/(4*n)))
    inv = np.linalg.inv(triangles)
    def project(points):
        out = []
        for block in np.array_split(points,max(1,len(points)//150)):
            score = block@unit(triangles.mean(1)).T
            near = np.argpartition(-score,32,axis=1)[:,:32]
            b = np.einsum('ti,tnij->tnj',block,inv[near])
            ix = np.arange(len(block)),np.argmax(np.min(b,axis=2),axis=1)
            w = np.maximum(b[ix],0)
            out.append(np.einsum('ti,tij->tj',w/w.sum(1)[:,None],v[f[near[ix]]]))
        return np.concatenate(out)
    def diag(a,b,c,d):
        return np.sum(unit(np.cross(b-a,c-a))*unit(np.cross(c-a,d-a)),axis=1)
    def quality(pts):
        a,b,c,d = (pts[faces[:,col]] for col in range(4))
        return np.maximum(diag(a,b,c,d),diag(b,c,d,a))
    pts = project(U)
    q = quality(pts)
    print('initial',n,q.min(),(q<.03).sum())
    rng = np.random.default_rng(199)
    for step in range(50):
        bad = np.where(q<.08)[0]
        if not len(bad):
            break
        for index in bad:
            choices = faces[index]
            adjacent = [np.where((faces==i).any(1))[0] for i in choices]
            dirs = unit(U[choices,None,:]+rng.normal(size=(4,16,3))*(.48/n))
            candidates = project(dirs.reshape(-1,3)).reshape(4,16,3)
            best = (q[index],)
            for z,vi in enumerate(choices):
                local = pts[faces[adjacent[z]]]
                a,b,c,d = [np.where((faces[adjacent[z],l]==vi)[None,:,None],
                                     candidates[z,:,None,:],local[None,:,l,:]) for l in range(4)]
                def cosines(a,b,c,d):
                    return (unit(np.cross(b-a,c-a))*unit(np.cross(c-a,d-a))).sum(2)
                scores = np.maximum(cosines(a,b,c,d),cosines(b,c,d,a)).min(1)
                k = scores.argmax()
                if scores[k]>best[0]:
                    best = (scores[k],vi,candidates[z,k],dirs[z,k])
            if len(best)>1:
                _,vi,pts[vi],U[vi] = best
                q = quality(pts)
    print('final',q.min(),(q<.03).sum())
    return [[t,list(pos)] for t,pos in zip(keys,pts)]


if __name__=='__main__':
    tri = fit(65)
    path = root/'build'/'jade-cage.json'
    path.parent.mkdir(exist_ok=True)
    data = grid(22,tri)
    path.write_text(json.dumps(data),encoding='ascii')
