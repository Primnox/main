# every picture as one small file: exact where it matters, short where nobody can see it
import numpy as np,json,os,sys,io,zipfile
K,N=int(sys.argv[1]),int(sys.argv[2]);os.makedirs('pw',exist_ok=True);L=json.load(open(sys.argv[3]));w=0
for k in L[K::N]:
    o=f'pw/{k}.npz'
    if os.path.exists(o):continue
    r=lambda e,t='f4':np.fromfile(f'exW/{k}.{e}',t);p,q=r('pos'),r('pos2');li=r('li','u4').astype('i8')
    np.savez_compressed(o+'.tmp.npz',pos=p,mv=((q-p)*json.load(open(f'exW/{k}.json')).get('speed',1)).astype('f2'),meta=r('meta'),lp=r('lp'),ln=(r('ln')*32767).round().clip(-32767,32767).astype('i2'),lc=(np.nan_to_num(r('lc'))*65535).round().clip(0,65535).astype('u2'),li=np.diff(li,prepend=0).astype('i4'),js=np.frombuffer(open(f'exW/{k}.json','rb').read(),'u1'));os.replace(o+'.tmp.npz',o)
print('packed',K)
