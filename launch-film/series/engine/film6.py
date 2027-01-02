# bv/bin/python film.py exdir outdir width samples t1 t2 ...
import bpy,sys,json,math,time,os,numpy as np
_a=sys.argv[sys.argv.index('--')+1:] if '--' in sys.argv else sys.argv[1:];ex,out,W,SPP=_a[0],_a[1],int(_a[2]),int(_a[3]);TS=_a[4:]
bpy.ops.wm.read_factory_settings(use_empty=True);S=bpy.context.scene;S.render.engine='CYCLES';C=S.cycles;C.samples=SPP;C.use_adaptive_sampling=True;C.adaptive_threshold=.03;C.use_denoising=True;C.denoiser='OPENIMAGEDENOISE';C.max_bounces=6;C.diffuse_bounces=3;C.glossy_bounces=3;C.transmission_bounces=4;C.caustics_reflective=False;C.caustics_refractive=False;C.sample_clamp_indirect=4
S.render.resolution_x=W;S.render.resolution_y=W*9//16;S.render.threads_mode='AUTO';S.render.use_persistent_data=True;S.view_settings.view_transform='AgX';S.view_settings.look='AgX - Medium High Contrast' if 'AgX - Medium High Contrast' in [l.identifier for l in S.view_settings.bl_rna.properties['look'].enum_items] else 'None';S.view_settings.exposure=.25
S.render.use_motion_blur=True;S.render.motion_blur_shutter=.38;S.render.fps=24;C.max_bounces=4;C.diffuse_bounces=2;C.glossy_bounces=2;S.render.image_settings.file_format='JPEG';S.render.image_settings.quality=96
T=lambda a:np.stack([a[:,0],-a[:,2],a[:,1]],1)
srgb=lambda h:[((int(h[i:i+2],16)/255+.055)/1.055)**2.4 if int(h[i:i+2],16)/255>.04045 else int(h[i:i+2],16)/255/12.92 for i in(1,3,5)]
PAL=np.array([[.036,.036,.041]]+[srgb(c) for c in('#2FAFA4','#8087DD','#DEDACF','#E09A3C','#D26F55')])
class N:
    def __init__(s,m):m.use_nodes=True;s.t=m.node_tree;s.t.nodes.clear()
    def __call__(s,k,_in={},**p):
        n=s.t.nodes.new('ShaderNode'+k)
        for a,v in p.items():setattr(n,a,v)
        for a,v in _in.items():
            i=n.inputs[a]
            if isinstance(v,tuple) and len(v)==2 and hasattr(v[0],'outputs'):s.t.links.new(v[0].outputs[v[1]],i)
            elif hasattr(v,'outputs'):s.t.links.new(v.outputs[0],i)
            else:i.default_value=v
        return n
def M(n,op,a,b=None,c=None,cl=False):
    q=n('Math',operation=op,use_clamp=cl)
    for i,v in enumerate((a,b,c)):
        if v is None:continue
        if hasattr(v,'outputs'):n.t.links.new(v.outputs[0],q.inputs[i])
        elif isinstance(v,tuple):n.t.links.new(v[0].outputs[v[1]],q.inputs[i])
        else:q.inputs[i].default_value=v
    return q
def mix(n,f,a,b):return n('MixRGB',{'Fac':f,'Color1':a,'Color2':b})
# ---- thick paper: fibres, a little wear, ink that sits on it
def paper():
    m=bpy.data.materials.new('paper');n=N(m);at=lambda k:n('Attribute',attribute_name=k);img=bpy.data.images.load(os.path.abspath(ex+'/atlas.png'));img.colorspace_settings.name='Non-Color';he=bpy.data.images.load(os.path.abspath(ex+'/hero.png'));he.colorspace_settings.name='Non-Color';ht=n('TexImage',{'Vector':(at('uvR'),'Vector')},image=he,interpolation='Cubic')
    def face(uv,col,ink):t=n('TexImage',{'Vector':(at(uv),'Vector')},image=img,interpolation='Cubic');t=mix(n,(at('gr'+uv[-1]),'Fac'),t,ht);return mix(n,t,(at(col),'Color'),(at(ink),'Color'))
    a=face('uvA','colA','inkA');b=face('uvB','colB','inkB');P=(at('loc'),'Vector');nz=n('TexNoise',{'Vector':P,'Scale':1.5,'Detail':5.,'Roughness':.62});nf=n('TexNoise',{'Vector':P,'Scale':9.,'Detail':3.});d=M(n,'ADD',(at('soak'),'Fac'),M(n,'MULTIPLY',M(n,'SUBTRACT',(nz,0),.5),1.5));d=M(n,'ADD',d,M(n,'MULTIPLY',M(n,'SUBTRACT',(nf,0),.5),.22));rad=(at('rad'),'Fac');k=M(n,'MULTIPLY',M(n,'SUBTRACT',rad,d),9.,cl=True);c=mix(n,k,a,b)
    wet=M(n,'MULTIPLY',k,(at('wet'),'Fac'));fib=n('TexNoise',{'Vector':P,'Scale':26.,'Detail':8.,'Roughness':.75});blot=n('TexNoise',{'Vector':P,'Scale':.9,'Detail':4.});v=M(n,'ADD',.78,M(n,'ADD',M(n,'MULTIPLY',(fib,0),.26),M(n,'MULTIPLY',(blot,0),.18)));c2=n('MixRGB',{'Fac':1.,'Color1':c,'Color2':v},blend_type='MULTIPLY');c3=n('MixRGB',{'Fac':M(n,'MULTIPLY',wet,.45),'Color1':c2,'Color2':(.35,.35,.38,1)},blend_type='MULTIPLY')
    bump=n('Bump',{'Strength':.22,'Distance':.02,'Height':(fib,0)});r=M(n,'SUBTRACT',.80,M(n,'MULTIPLY',wet,.08));p=n('BsdfPrincipled',{'Base Color':c3,'Roughness':r,'Normal':bump,'Specular IOR Level':.16});n('OutputMaterial',{'Surface':p});return m
def gel():
    m=bpy.data.materials.new('gel');n=N(m);c=n('Attribute',attribute_name='col');p=n('BsdfPrincipled',{'Base Color':(c,'Color'),'Roughness':.07,'Subsurface Weight':(n('Attribute',attribute_name='sw'),'Fac'),'Subsurface Radius':(.9,.95,1.5),'Subsurface Scale':(n('Attribute',attribute_name='ss'),'Fac'),'Coat Weight':1.,'Coat Roughness':.015,'IOR':1.42});n('OutputMaterial',{'Surface':p});return m
def simple(name,col,rough,metal=0.,bump=0.,scale=20.,stretch=None,var=.25):
    m=bpy.data.materials.new(name);n=N(m);g=n('NewGeometry');v=(g,'Position')
    if stretch:v=n('Mapping',{'Vector':v,'Scale':stretch})
    t=n('TexNoise',{'Vector':v,'Scale':scale,'Detail':7.,'Roughness':.65});q=n('TexNoise',{'Vector':(g,'Position'),'Scale':.7,'Detail':6.});f=M(n,'ADD',1-var,M(n,'MULTIPLY',M(n,'ADD',(t,0),(q,0)),var));c=n('MixRGB',{'Fac':1.,'Color1':(*col,1),'Color2':f},blend_type='MULTIPLY');p=n('BsdfPrincipled',{'Base Color':c,'Metallic':metal,'Roughness':M(n,'ADD',rough-.12,M(n,'MULTIPLY',(t,0),.24)),'Normal':n('Bump',{'Strength':bump,'Distance':.02,'Height':(t,0)})});n('OutputMaterial',{'Surface':p});return m
MP,MG=paper(),gel();RUB=simple('rubber',(.016,.016,.018),.62,0,.35,14.);STEEL=simple('steel',(.34,.34,.36),.34,1.,.10,5.,(.25,9,9));DARK=simple('iron',(.05,.05,.055),.5,.8,.15,8.);CON=simple('concrete',(.055,.053,.050),.72,0,.5,1.2,None,.7)
def obj(name,v,f,mat,smooth=True,fl=None):
    me=bpy.data.meshes.new(name);me.from_pydata([],[],[]);nf=len(f);me.vertices.add(len(v));me.vertices.foreach_set('co',np.asarray(v,'f4').ravel());me.loops.add(f.size);me.loops.foreach_set('vertex_index',f.ravel().astype('i4'));me.polygons.add(nf);k=f.shape[1];me.polygons.foreach_set('loop_start',np.arange(0,nf*k,k,dtype='i4'));me.update(calc_edges=True);me.validate()
    if smooth:me.polygons.foreach_set('use_smooth',np.ones(len(me.polygons),bool))
    me.materials.append(mat);o=bpy.data.objects.new(name,me);S.collection.objects.link(o);return o
def box(c,s,mat,bev=.03,rot=None):
    bpy.ops.mesh.primitive_cube_add(size=1,location=c);o=bpy.context.object;o.scale=s;bpy.ops.object.transform_apply(location=False,scale=True,rotation=False)
    if rot:o.rotation_euler=rot
    b=o.modifiers.new('b','BEVEL');b.width=bev;b.segments=3;o.data.materials.append(mat);return o
def cyl(c,r,d,mat,rot,seg=48):
    bpy.ops.mesh.primitive_cylinder_add(radius=r,depth=d,location=c,rotation=rot,vertices=seg);o=bpy.context.object;bpy.ops.object.shade_smooth();b=o.modifiers.new('b','BEVEL');b.width=.03;b.segments=2;o.data.materials.append(mat);return o
# ---- the machine
PZ=2.86;HW=PZ*1.5+.25;RY=-.50-.62
for s in(-1,1):
    y=s*(HW+.34);box((100,y,-.62),(201,.26,.62),STEEL,.05);box((100,y+s*.05,-.28),(201,.40,.07),STEEL,.02);box((-.05,y,RY),(1.3,.34,1.25),DARK,.10)
    cyl((0,y+s*.20,RY),.30,.16,STEEL,(math.pi/2,0,0))
    for i in range(0,64):cyl((1.4+i*3.1,y+s*.15,-.62),.075,.05,DARK,(math.pi/2,0,0),16)
    for i in range(14):box((4+i*14,y,-5.2),(.42,.30,8.4),DARK,.04)
cyl((0,0,RY),.50,2*HW+.3,STEEL,(math.pi/2,0,0),64)
for i in range(14):box((4+i*14,0,-6.5),(.3,2*HW+.6,.3),DARK,.03)
bpy.ops.mesh.primitive_plane_add(size=300,location=(40,0,-9.4));bpy.context.object.data.materials.append(CON)
SLM=bpy.data.meshes.new('sl');so=box((0,0,-90),(.62*.91,2*HW,.10),RUB,.022);slats=[]
for i in range(120):o=bpy.data.objects.new(f's{i}',so.data);b=o.modifiers.new('b','BEVEL');b.width=.022;b.segments=2;S.collection.objects.link(o);slats.append(o)
# ---- one big lamp, a strip behind, and the dark
def area(name,sz,sy,pw,col):
    l=bpy.data.lights.new(name,'AREA');l.shape='RECTANGLE';l.size=sz;l.size_y=sy;l.energy=pw;l.color=col;l.spread=math.radians(125);o=bpy.data.objects.new(name,l);S.collection.objects.link(o);return o
from mathutils import Vector
def aim(o,p,t):o.location=p;o.rotation_euler=(Vector(t)-Vector(p)).to_track_quat('-Z','Y').to_euler()
KEY=area('key',6.5,5,4300,(1,.945,.87));RIM=area('rim',1.2,12,1500,(.80,.88,1));KICK=area('kick',9,2,260,(1,.90,.80))
w=bpy.data.worlds.new('w');S.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(.55,.62,.8,1);w.node_tree.nodes['Background'].inputs[1].default_value=.006;lp_=w.node_tree.nodes.new('ShaderNodeLightPath');mm=w.node_tree.nodes.new('ShaderNodeMath');mm.operation='MULTIPLY_ADD';mm.inputs[1].default_value=-.006;mm.inputs[2].default_value=.006;w.node_tree.links.new(lp_.outputs['Is Camera Ray'],mm.inputs[0]);w.node_tree.links.new(mm.outputs[0],w.node_tree.nodes['Background'].inputs[1])
cam=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',cam);S.collection.objects.link(co);S.camera=co;cam.sensor_fit='VERTICAL';cam.sensor_height=24;cam.dof.use_dof=True;cam.dof.aperture_blades=9
rd=lambda p,t:np.fromfile(p,t);gp=rd(ex+'/card_p.bin','f4').reshape(-1,3);gi=rd(ex+'/card_i.bin','u4').reshape(-1,3)[:,::-1]
def put(me,name,typ,dom,data):
    a=me.attributes.new(name,typ,dom);a.data.foreach_set({'FLOAT':'value','FLOAT_VECTOR':'vector','FLOAT_COLOR':'color','FLOAT2':'vector'}[typ],np.asarray(data,'f4').ravel())
FLY=area('fly',9,8,0,(.80,.80,1));KX=bpy.data.collections.new('not the drop');S.collection.children.link(KX);DC=bpy.data.collections.new('only the drop');S.collection.children.link(DC);FLY.light_linking.receiver_collection=DC;FLY.light_linking.blocker_collection=DC
live=[]
def sizes(p,f):
    # how big the piece is that every point belongs to: light goes less deep into a small drop
    lab=np.arange(len(p))
    while 1:
        m=lab[f].min(1);q=lab.copy();np.minimum.at(q,f.ravel(),np.repeat(m,3));q=q[q]
        if (q==lab).all():break
        lab=q
    lo=np.full((len(p),3),1e9);hi=-lo;np.minimum.at(lo,lab,p);np.maximum.at(hi,lab,p);return ((hi-lo).max(1)[lab]/2.2).clip(.02,1)
bpy.context.preferences.edit.keyframe_new_interpolation_type='LINEAR'
def moves(o,co,v):
    # where it is a frame earlier and a frame later, so the open shutter sees it travel
    o.shape_key_add(name='b',from_mix=False);k=o.shape_key_add(name='v',from_mix=False);k.slider_min=-1;k.slider_max=1;k.data.foreach_set('co',(co+v).astype('f4').ravel());key=o.data.shape_keys
    for fr,val in((0,-1),(1,0),(2,1)):k.value=val;k.keyframe_insert('value',frame=fr)
def look(v):
    el,az=v['el'],v['az'];f=math.radians(v['f']);D=v['S']/2/math.tan(f/2);tx,ty,tz=v['T'];p=Vector((tx+D*math.sin(az)*math.cos(el),-(tz+D*math.cos(az)*math.cos(el)),ty+D*math.sin(el)));d=Vector((tx,-tz,ty))-p
    z=-d.normalized();x=Vector((math.cos(az),math.sin(az),0));y=z.cross(x);from mathutils import Matrix
    return p,Matrix((x,y,z)).transposed().to_quaternion(),f,D
co.rotation_mode='QUATERNION'
if TS==['all']:TS=json.load(open(ex+'/need28.json'))
GPU='CPU'
if os.environ.get('GPU','1')=='1':
    pr=bpy.context.preferences.addons['cycles'].preferences
    for kind in(os.environ.get('KIND','OPTIX,CUDA')).split(','):
        try:
            pr.compute_device_type=kind;pr.get_devices();d=[x for x in pr.devices if x.type==kind]
            if d:
                for x in pr.devices:x.use=x.type==kind
                C.device='GPU';GPU=kind+' '+d[0].name;break
        except Exception as e:print('no',kind,e,flush=True)
try:C.denoising_use_gpu=GPU!='CPU'
except Exception as e:print(e)
print('RENDERS ON',GPU,'threads',S.render.threads,flush=True)
K_,N_=int(os.environ.get('K',0)),int(os.environ.get('NP',1));TS=TS[K_::N_]
for t in TS:
    if os.path.exists(f'{out}/{t}.jpg'):continue
    while not os.path.exists(f'{ex}/{t}.npz'):time.sleep(1)
    time.sleep(.05)
    t0=time.time();Z_=np.load(f'{ex}/{t}.npz');J=json.loads(Z_['js'].tobytes());G_={k:Z_[k] for k in('pos','meta','lp')};G_['pos2']=G_['pos']+Z_['mv'].astype('f4');G_['ln']=Z_['ln'].astype('f4')/32767;G_['lc']=Z_['lc'].astype('f4')/65535;G_['li']=np.cumsum(Z_['li'].astype('i8')).astype('u4');n,nv=J['n'],J['nv'];v=J['v']
    for o in live:me=o.data;bpy.data.objects.remove(o);bpy.data.meshes.remove(me);[bpy.data.actions.remove(a) for a in list(bpy.data.actions) if a.users==0]
    live=[];P=G_['pos'].reshape(-1,3);m=G_['meta'].reshape(n,14);F=(gi[None]+np.arange(n)[:,None,None]*nv).reshape(-1,3);o=obj('cards',T(P),F,MP);me=o.data;live.append(o);P2=G_['pos2'].reshape(-1,3);V_=(P2-P)*96/24;V_[np.abs(V_).max(1)>3]=0;VC=T(V_)
    L=np.tile(gp,(n,1));uv=np.stack([L[:,0]/4.8+.5,L[:,2]/2.7+.5],1).clip(.004,.996);rep=lambda a:np.repeat(a,nv,0)
    for q,(k,cc) in enumerate((('A',0),('B',4))):
        cell=np.round(m[:,cc]).astype(int);ci=np.round(m[:,cc+1]).astype(int).clip(0,5);gr_=(cell==0)|(cell==99);cell=np.where((cell<0)|(cell>95),95,cell);o2=rep(np.stack([cell%8,cell//8],1));uu=(o2+uv)/np.array([8,12]);uu[:,1]=1-uu[:,1];put(me,'uv'+k,'FLOAT_VECTOR','POINT',np.c_[uu,np.zeros(len(uu))]);put(me,'gr'+k,'FLOAT','POINT',rep(((ci==0)&(m[:,12]==0)&gr_).astype('f4')));put(me,'col'+k,'FLOAT_COLOR','POINT',np.c_[rep(PAL[ci]),np.ones(n*nv)]);put(me,'ink'+k,'FLOAT_COLOR','POINT',np.c_[rep(np.where(ci[:,None]==0,.78,.008)*np.ones((n,3))),np.ones(n*nv)])
    put(me,'uvR','FLOAT_VECTOR','POINT',np.c_[uv[:,0],1-uv[:,1],np.zeros(len(uv))]);S4=rep(m[:,8:12]);put(me,'soak','FLOAT','POINT',np.hypot(L[:,0]-S4[:,0],L[:,2]-S4[:,1]));put(me,'rad','FLOAT','POINT',np.where(S4[:,2]>=.999,99,np.where(S4[:,2]>1e-4,S4[:,2]*6.4,-99)));put(me,'wet','FLOAT','POINT',S4[:,3]);put(me,'loc','FLOAT_VECTOR','POINT',np.c_[L[:,0]+rep(m[:,13:14])[:,0]*7.3,L[:,2],L[:,1]])
    moves(o,T(P),VC);lp=G_['lp'].reshape(-1,3)
    if len(lp):
        li=G_['li'].reshape(-1,3);lc=G_['lc'].reshape(-1,3);ln=G_['ln'].reshape(-1,3);o=obj('drop',T(lp),li,MG);live.append(o);put(o.data,'col','FLOAT_COLOR','POINT',np.c_[np.nan_to_num(lc),np.ones(len(lc))]);z_=sizes(lp,li.astype(int));put(o.data,'sw','FLOAT','POINT',.55*z_);put(o.data,'ss','FLOAT','POINT',.55*z_);r_=np.linalg.norm(lp-np.array([J['drop'][0],1.,J['drop'][1]]),axis=1);w_=(np.exp(-(r_/2.3)**4) if not J['jy'] else np.ones(len(lp)))[:,None];VL=T((w_*np.array([[J['dv'][0],J['jy'],J['dv'][1]]])+(1-w_)*np.array([[-J['bv'],0,0]]))/24);o.data.normals_split_custom_set_from_vertices(T(ln).tolist());moves(o,T(lp),VL)
    off=J['bx']%.62;lo=max(-5,int((v['T'][0]-30)//.62))
    for i,o in enumerate(slats):
        d=(lo+i)*.62-off;px,py,a=d,-.50,0
        if d<0:a=min(-d/.62,math.pi);px=-math.sin(a)*.62;py=RY+math.cos(a)*.62
        o.location=(px,0,py);o.rotation_euler=(0,-a,0);o.hide_render=d<-math.pi*.62
    p,q,f,D=look(v);p2,q2,_,_=look(J['v2']);dp=(p2-p)*4;co.animation_data_clear();q3=q.slerp(q2,1) if q.dot(q2)>0 else q.slerp(-q2,1)
    for fr,pp,qq in((0,p-dp,q),(1,p,q),(2,p+dp,q)):
        co.location=pp;co.rotation_quaternion=qq;co.keyframe_insert('location',frame=fr);co.keyframe_insert('rotation_quaternion',frame=fr)
    S.frame_set(1);cam.angle=2*math.atan(math.tan(f/2));fo=v.get('foc') or [J['drop'][0],.9,J['drop'][1]];cam.dof.focus_distance=max(1,(Vector((fo[0],-fo[2],fo[1]))-p).length-.5);cam.dof.aperture_fstop=(cam.lens/1000)/(2*D*.0115)*(2.6 if v.get('fly') is not None else 1)
    p=v['pool'];aim(KEY,(p[0]-6.5,7.5,11.5),(p[0]+.3,0,0));aim(RIM,(p[0]+10,12,4.5),(p[0],0,.5));g_=v.get('lit',1);aim(KEY,(p[0]-6.5*g_,7.5*g_,11.5*g_),(p[0]+.3,0,0));KEY.data.energy=4300*g_*g_*(1.25 if g_>1 else 1);KEY.data.size=6.5*g_;KEY.data.size_y=5*g_;aim(KICK,(p[0]+2,-15,3.2),(p[0],0,0))
    y_=v.get('fly');FLY.data.energy=0;KEY.light_linking.receiver_collection=None
    if y_ is not None and len(live)>1:
        # in the air it has its own lamp, just as far away as the one over the belt. That one leaves it alone
        x_=J['drop'][0];yy=max(1.3,y_);aim(FLY,(x_-8.5,7.5,yy+8.2),(x_+.3,0,yy-1.3));FLY.data.energy=3300
        for c_ in(DC,KX):
            if live[1].name not in c_.objects:c_.objects.link(live[1])
        [setattr(q.light_linking,'link_state','EXCLUDE') for q in KX.collection_objects];KEY.light_linking.receiver_collection=KX
    S.render.filepath=os.path.abspath(f'{out}/{t}.part.jpg');t1=time.time();bpy.ops.render.render(write_still=True);os.replace(f'{out}/{t}.part.jpg',f'{out}/{t}.jpg');print('DONE',t,round(time.time()-t0,1),'s, building',round(t1-t0,1),flush=True)
