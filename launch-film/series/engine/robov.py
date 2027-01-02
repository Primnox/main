# bv/bin/python film.py exdir outdir width samples t1 t2 ...
import bpy,sys,json,math,time,os,numpy as np
ex,out,W,SPP=sys.argv[1],sys.argv[2],int(sys.argv[3]),int(sys.argv[4]);TS=sys.argv[5:]
bpy.ops.wm.read_factory_settings(use_empty=True);S=bpy.context.scene;S.render.engine='CYCLES';C=S.cycles;C.samples=SPP;C.use_adaptive_sampling=True;C.adaptive_threshold=.03;C.use_denoising=True;C.denoiser='OPENIMAGEDENOISE';C.max_bounces=6;C.diffuse_bounces=3;C.glossy_bounces=3;C.transmission_bounces=4;C.caustics_reflective=False;C.caustics_refractive=False;C.sample_clamp_indirect=4
S.render.resolution_x=W;S.render.resolution_y=W*16//9;S.render.threads_mode='AUTO';S.render.use_persistent_data=True;S.view_settings.view_transform='AgX';S.view_settings.look='AgX - Medium High Contrast' if 'AgX - Medium High Contrast' in [l.identifier for l in S.view_settings.bl_rna.properties['look'].enum_items] else 'None';S.view_settings.exposure=.25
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
# a day can turn the lamps down, and has a spotlight of its own (days.js, light)
sp_=bpy.data.lights.new('spot','SPOT');sp_.spot_size=.31;sp_.spot_blend=.22;sp_.shadow_soft_size=.22;sp_.energy=0;sp_.color=(1,.95,.87);SPOT=bpy.data.objects.new('spot',sp_);S.collection.objects.link(SPOT);LAMPS=[(KEY,4300),(RIM,1500),(KICK,260),(SPOT,20000)]
w=bpy.data.worlds.new('w');S.world=w;w.use_nodes=True;w.node_tree.nodes['Background'].inputs[0].default_value=(.55,.62,.8,1);w.node_tree.nodes['Background'].inputs[1].default_value=.006;lp_=w.node_tree.nodes.new('ShaderNodeLightPath');mm=w.node_tree.nodes.new('ShaderNodeMath');mm.operation='MULTIPLY_ADD';mm.inputs[1].default_value=-.006;mm.inputs[2].default_value=.006;w.node_tree.links.new(lp_.outputs['Is Camera Ray'],mm.inputs[0]);w.node_tree.links.new(mm.outputs[0],w.node_tree.nodes['Background'].inputs[1])
cam=bpy.data.cameras.new('c');co=bpy.data.objects.new('c',cam);S.collection.objects.link(co);S.camera=co;cam.sensor_fit='VERTICAL';cam.sensor_height=24;cam.dof.use_dof=True;cam.dof.aperture_blades=9
rd=lambda p,t:np.fromfile(p,t);gp=rd(ex+'/card_p.bin','f4').reshape(-1,3);gi=rd(ex+'/card_i.bin','u4').reshape(-1,3)[:,::-1]
def put(me,name,typ,dom,data):
    a=me.attributes.new(name,typ,dom);a.data.foreach_set({'FLOAT':'value','FLOAT_VECTOR':'vector','FLOAT_COLOR':'color','FLOAT2':'vector'}[typ],np.asarray(data,'f4').ravel())
live=[]
def sizes(p,f,flat=False):
    # how big the piece is that every point belongs to: light goes less deep into a small drop. In a day also into a flat one, or it turns white
    lab=np.arange(len(p))
    while 1:
        m=lab[f].min(1);q=lab.copy();np.minimum.at(q,f.ravel(),np.repeat(m,3));q=q[q]
        if (q==lab).all():break
        lab=q
    lo=np.full((len(p),3),1e9);hi=-lo;np.minimum.at(lo,lab,p);np.maximum.at(hi,lab,p);q=hi-lo;q=np.minimum(q.max(1),1.15*q.min(1)) if flat else q.max(1);return (q[lab]/2.2).clip(.02,1)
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
if TS==['all']:TS=[f'{i}_{f:03d}' for i,f in json.load(open(ex+'/list.json'))]
K_,N_=int(os.environ.get('K',0)),int(os.environ.get('NP',1));TS=TS[K_::N_]

# ---- a face: the two bars of the mark, lying on the liquid
from mathutils.bvhtree import BVHTree
def bez(p0,p1,p2,p3,n=10):return [tuple((1-u)**3*a+3*(1-u)**2*u*b+3*(1-u)*u*u*c+u**3*d for a,b,c,d in zip(p0,p1,p2,p3)) for u in [i/n for i in range(n)]]
def path(d):
    import re
    k=re.findall(r'[MCLZ]|-?[\d.]+',d);i=0;P=[];c=None
    while i<len(k):
        o=k[i];i+=1
        if o=='Z':break
        q=[];
        while i<len(k) and k[i] not in 'MCLZ':q.append(float(k[i]));i+=1
        q=list(zip(q[::2],q[1::2]))
        if o=='M':c=q[0]
        if o=='L':P+=[tuple(a+(b-a)*j/10 for a,b in zip(c,q[0])) for j in range(10)];c=q[0]
        if o=='C':
            for j in range(0,len(q),3):P+=bez(c,*q[j:j+3]);c=q[j+2]
    return np.array(P)
BAR=[path('M22 8 C22 6.3 20.6 5 18.9 5.4 L15.2 6.3 C13.8 6.6 12.8 7.9 12.8 9.3 L12.8 42.5 C12.8 44.6 15.3 45.7 16.8 44.2 L21.4 39.6 C21.8 39.2 22 38.7 22 38.1 Z'),path('M26 3.6 C26 2.1 27.6 1.1 28.9 1.8 L34.3 4.6 C35.3 5.1 36 6.2 36 7.4 L36 24.6 C36 25.8 35.3 26.9 34.3 27.4 L28.9 30.2 C27.6 30.9 26 29.9 26 28.4 Z')]
def glint():
    m=bpy.data.materials.new('glint');m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];b.inputs['Base Color'].default_value=(1,1,1,1);b.inputs['Emission Color'].default_value=(1,1,1,1);b.inputs['Emission Strength'].default_value=1.2;return m
def eyemat(k):
    m=bpy.data.materials.new('eye'+k);m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];c={'ink':(.010,.010,.022),'white':(.86,.84,.79),'grey':(.115,.115,.122),'glow':(.9,.88,.83)}[k]
    b.inputs['Base Color'].default_value=(*c,1);b.inputs['Roughness'].default_value=.12 if k=='ink' else .28;b.inputs['Coat Weight'].default_value=1.;b.inputs['Coat Roughness'].default_value=.03
    if k=='grey':b.inputs['Roughness'].default_value=.42;b.inputs['Coat Weight'].default_value=.25;b.inputs['Coat Roughness'].default_value=.25
    if k in('white','glow'):b.inputs['Emission Color'].default_value=(1,.97,.92,1);b.inputs['Emission Strength'].default_value=.42 if k=='white' else 1.1
    return m
EM={};GEL=(.27050,.30054,.75294)
def bubble():
    # a skin that is hardly there: seen at its edge and where the lamp is in it
    m=bpy.data.materials.new('bubble');m.use_nodes=True;N=m.node_tree.nodes;K=m.node_tree.links;N.clear();a=N.new('ShaderNodeBsdfTransparent');a.inputs[0].default_value=(.90,.91,1,1);g=N.new('ShaderNodeBsdfGlossy');g.inputs['Color'].default_value=(.92,.93,1,1);g.inputs['Roughness'].default_value=.03;d=N.new('ShaderNodeBsdfDiffuse');d.inputs[0].default_value=(.50,.53,.95,1)
    f=N.new('ShaderNodeLayerWeight');f.inputs[0].default_value=.30;x=N.new('ShaderNodeMixShader');K.new(f.outputs['Facing'],x.inputs[0]);K.new(a.outputs[0],x.inputs[1]);K.new(d.outputs[0],x.inputs[2]);h=N.new('ShaderNodeFresnel');h.inputs[0].default_value=1.5;y=N.new('ShaderNodeMixShader');K.new(h.outputs[0],y.inputs[0]);K.new(x.outputs[0],y.inputs[1]);K.new(g.outputs[0],y.inputs[2]);o=N.new('ShaderNodeOutputMaterial');K.new(y.outputs[0],o.inputs[0]);return m
def face(drop,p,J,E):
    """E: size, gap, up, turn (how far it looks along the belt), look (x,y), eyes [(open,width,tilt,lift)]*2, mat"""
    me=drop.data;n=len(me.vertices);co=np.empty(n*3,'f4');me.vertices.foreach_get('co',co);co=co.reshape(-1,3);F=[tuple(q.vertices) for q in me.polygons];T_=BVHTree.FromPolygons([tuple(c) for c in co],F)
    near=np.hypot(co[:,0]-J['drop'][0],co[:,1]+J['drop'][1])<2.4;C=Vector((J['drop'][0]+E.get('cx',0),-J['drop'][1],float((co[near,2].max()+co[near,2].min())/2)+E.get('up',.2)))
    d=(Vector(p)-C);a=math.atan2(d.y,d.x)+E.get('turn',0);el=E.get('el',min(.5,math.asin(max(-1,min(1,d.z/d.length)))*.55));f=Vector((math.cos(a)*math.cos(el),math.sin(a)*math.cos(el),math.sin(el)));r=Vector((-math.sin(a),math.cos(a),0));u=f.cross(r);out=[]
    k=E.get('size',.030);lx,ly=E.get('look',(0,0))
    for j,(w,h,ti,x0,y0) in enumerate(E['eyes']):
        # a soft pill. The top is cut a little at an angle, as in the mark
        r0=min(w,h)*.5*E.get('soft',.92);P_=[]
        for sx,sy,a0 in((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
            for g in range(13):
                a_=math.radians(a0+g*7.5);P_.append((sx*(w/2-r0)+r0*math.cos(a_),sy*(h/2-r0)+r0*math.sin(a_)))
        q=np.array(P_);q[:,1]+=np.where(q[:,1]>0,1,0)*q[:,0]*E.get('cut',(.16,-.16))[j]*min(1,h/w-.2)*(h>w)
        dense=[];
        for g in range(len(q)):
            z0,z1=q[g],q[(g+1)%len(q)];m_=max(1,int(np.hypot(*(z1-z0))/.8));dense+=[z0+(z1-z0)*b/m_ for b in range(m_)]
        q=np.array(dense)*np.array([1,-1]);q=q@np.array([[math.cos(ti),math.sin(ti)],[-math.sin(ti),math.cos(ti)]]);o=np.array([x0+lx,-y0+ly]);V=[];Q=[];R=16;N=len(q)
        for i in range(R+1):
            s_=1-i/R
            for z in q*s_+o:
                v=C+r*float(z[0]*k)+u*float(-z[1]*k);h,nn,_,_=T_.ray_cast(v+f*6,-f)
                if h is None:h=v;nn=f
                V.append(tuple(h+nn*(.004+E.get('thick',.05)*math.sqrt(max(0,1-s_**5)))))
        for i in range(R):
            for g in range(N):Q.append((i*N+g,i*N+(g+1)%N,(i+1)*N+(g+1)%N,(i+1)*N+g))
        e=bpy.data.meshes.new('eye');e.from_pydata(V,[],Q);e.update();e.polygons.foreach_set('use_smooth',np.ones(len(Q),bool));mk=E.get('mat','ink').split('+');mk=mk[j%len(mk)];EM.setdefault(mk,None);EM[mk]=EM[mk] or eyemat(mk);e.materials.append(EM[mk]);ob=bpy.data.objects.new('eye',e);S.collection.objects.link(ob);out.append(ob)
    return out
def ball(c,r,mat,cap=math.pi,ax=(0,0,1),N=56):
    q=Vector((0,0,1)).rotation_difference(Vector(ax));V=[];F=[];R=max(6,int(28*cap/math.pi))
    for i in range(R+1):
        for j in range(N):
            a,b=cap*i/R,2*math.pi*j/N;V.append(tuple(q@Vector((math.sin(a)*math.cos(b),math.sin(a)*math.sin(b),math.cos(a)))*r+Vector(c)))
    for i in range(R):
        for j in range(N):F.append((i*N+j,i*N+(j+1)%N,(i+1)*N+(j+1)%N,(i+1)*N+j))
    me=bpy.data.meshes.new('b');me.from_pydata(V,[],F);me.polygons.foreach_set('use_smooth',np.ones(len(F),bool));me.materials.append(mat);o=bpy.data.objects.new('b',me);S.collection.objects.link(o);return o
def eye(c,r,look,lid=0):
    look=Vector(look).normalized();o=[ball(c,r,RM['w']),ball(Vector(c)+look*r*.50,r*.60,RM['k'])]
    if lid:
        ax=Vector((0,0,1))-look*Vector((0,0,1)).dot(look);ax=(ax.normalized()+look*.12).normalized();o.append(ball(c,r*1.05,RM['lid'],math.pi*lid,ax))
    return o
def pm(name,col,ro,coat=1.):
    m=bpy.data.materials.new(name);m.use_nodes=True;b=m.node_tree.nodes['Principled BSDF'];b.inputs['Base Color'].default_value=(*col,1);b.inputs['Roughness'].default_value=ro;b.inputs['Coat Weight'].default_value=coat;b.inputs['Coat Roughness'].default_value=.02;return m
RM={}
def robots(P,m,n,nv,J,p,E):
    # big cute eyes on the back edge of every grey card. They all stare at the one without a face
    if not RM:RM.update(w=pm('w',(.80,.79,.76),.18),k=pm('k',(.006,.006,.010),.08),lid=pm('lid',(.060,.060,.066),.6,0.))
    W_=P.reshape(n,nv,3);out=[];dr=Vector((J['drop'][0],-J['drop'][1],1.3));R_=E.get('r',.46)
    for i in range(n):
        if round(m[i,1])!=0 or m[i,12]!=0:continue
        q=[]
        for sx in(-1,1):
            k=np.argmin(np.hypot(gp[:,0]-sx*E.get('dx2',.50)-E.get('ox',0),gp[:,2]-E.get('oz',-.98))-gp[:,1]*.5);w=W_[i,k];q.append(Vector((w[0],-w[2],w[1]+R_*.80)))
        c=(q[0]+q[1])/2
        if (c-dr).length<2.3 or abs(c.x-v['T'][0])>v['S']*1.3:continue
        look=((dr-c).normalized()*E.get('todrop',.75)+(Vector(p)-c).normalized()*.75).normalized();bl=round(m[i,0])==89
        if abs(c.y-dr.y)>1.2 and c.y<dr.y and abs(c.x-dr.x)<E.get('clear',3.4):continue
        for e in q:out+=eye(e,R_,look,.47 if bl else 0)
    # and the two it tries on itself. Each: x,y on its face (None = lying on the belt), or a place; where it looks
    if E.get('own'):
        me=live[1].data;co=np.empty(len(me.vertices)*3,'f4');me.vertices.foreach_get('co',co);co=co.reshape(-1,3);B_=BVHTree.FromPolygons([tuple(z) for z in co],[tuple(z.vertices) for z in me.polygons]);C0=Vector((J['drop'][0],-J['drop'][1],1.2));d=(Vector(p)-C0);d.z*=.5;f=d.normalized();r=Vector((-f.y,f.x,0)).normalized();u=f.cross(r);to=(Vector(p)-C0).normalized()
        for o in E['own']:
            if 'at' in o:c=Vector((J['drop'][0]+o['at'][0],-(J['drop'][1]+o['at'][2]),o['at'][1]))
            else:
                h,nn,_,_=B_.ray_cast(C0+r*o['x']+u*o['y']+f*6,-f);c=h+nn*o.get('r',.46)*o.get('out',.35)
            out+=eye(c,o.get('r',.46),to+r*o['l'][0]+u*o['l'][1],o.get('lid',0))
    return out
def outline(w,h,cut):
    r0=min(w,h)*.5*.92;P_=[]
    for sx,sy,a0 in((1,1,0),(-1,1,90),(-1,-1,180),(1,-1,270)):
        for g in range(13):
            a_=math.radians(a0+g*7.5);P_.append((sx*(w/2-r0)+r0*math.cos(a_),sy*(h/2-r0)+r0*math.sin(a_)))
    q=np.array(P_);q[:,1]+=np.where(q[:,1]>0,1,0)*q[:,0]*cut;return q
def bar(w,h,cut,at,rot,k=.034,th=.10,mat='ink'):
    # the eye when it is off: a smooth little stone
    from mathutils import Matrix,Euler
    q=outline(w,h,cut)*k;V=[];F=[];N=len(q);R=12;M_=Euler(rot,'XYZ').to_matrix();pr=[(1-.0,0)]
    pr=[(math.cos(a*math.pi/2/R)**.5 if a<R else 0,math.sin(a*math.pi/2/R)) for a in range(-R,R+1)];pr=[(max(0,c_),z_) for c_,z_ in [((math.cos(a*math.pi/2/R))**.4,math.sin(a*math.pi/2/R)) for a in range(-R,R+1)]]
    for c_,z_ in pr:
        for a,b in q:V.append(tuple(M_@Vector((a*c_,b*c_,z_*th))+Vector(at)))
    for i in range(len(pr)-1):
        for j in range(N):F.append((i*N+j,i*N+(j+1)%N,(i+1)*N+(j+1)%N,(i+1)*N+j))
    EM[mat]=EM.get(mat) or eyemat(mat);me=bpy.data.meshes.new('bar');me.from_pydata(V,[],F);me.polygons.foreach_set('use_smooth',np.ones(len(F),bool));me.materials.append(EM[mat]);o=bpy.data.objects.new('bar',me);S.collection.objects.link(o);return o
S.render.use_motion_blur=os.environ.get('BLUR','0')=='1';C.use_adaptive_sampling=True
KICK.visible_glossy=False;JOBS=json.load(open(os.environ['FACES'])) if 'FACES' in os.environ else [{'name':q,'frame':q} for q in (TS if TS!=['x'] else sorted(z[:-5] for z in os.listdir(ex) if z.endswith('.json'))) if not os.path.exists(f'{out}/{q}.jpg')];os.makedirs(out,exist_ok=True);TS=[f"{i}|{q['frame']}" for i,q in enumerate(JOBS)];FO=[]
for job in TS:
    jn,t=job.split('|');E=JOBS[int(jn)]
    w_=time.time()
    while not os.path.exists(f'{ex}/{t}.json'):
        if time.time()-w_>60:sys.exit(f'{ex}/{t}.json is not there')
        time.sleep(1)
    time.sleep(.05)
    t0=time.time();J=json.load(open(f'{ex}/{t}.json'));n,nv=J['n'],J['nv'];v=J['v']
    if E.get('S'):
        for vv in(J['v'],J['v2']):vv.update(S=E['S'],T=[J['drop'][0]+E.get('dx',0),E.get('y',.95),J['drop'][1]],el=E.get('cel',vv['el']),az=E.get('az',vv['az']),foc=[J['drop'][0],.9,J['drop'][1]+1.4])
    for o in live:me=o.data;bpy.data.objects.remove(o);bpy.data.meshes.remove(me);[bpy.data.actions.remove(a) for a in list(bpy.data.actions) if a.users==0]
    live=[];P=rd(f'{ex}/{t}.pos','f4').reshape(-1,3);m=rd(f'{ex}/{t}.meta','f4').reshape(n,14);F=(gi[None]+np.arange(n)[:,None,None]*nv).reshape(-1,3);o=obj('cards',T(P),F,MP);me=o.data;live.append(o);P2=rd(f'{ex}/{t}.pos2','f4').reshape(-1,3);V_=(P2-P)*96/24;V_[np.abs(V_).max(1)>3]=0;VC=T(V_)
    L=np.tile(gp,(n,1));uv=np.stack([L[:,0]/4.8+.5,L[:,2]/2.7+.5],1).clip(.004,.996);rep=lambda a:np.repeat(a,nv,0)
    for q,(k,cc) in enumerate((('A',0),('B',4))):
        cell=np.round(m[:,cc]).astype(int);ci=np.round(m[:,cc+1]).astype(int).clip(0,5);gr_=(cell==0)|(cell==99);cell=np.where((cell<0)|(cell>95),95,cell);o2=rep(np.stack([cell%8,cell//8],1));uu=(o2+uv)/np.array([8,12]);uu[:,1]=1-uu[:,1];put(me,'uv'+k,'FLOAT_VECTOR','POINT',np.c_[uu,np.zeros(len(uu))]);put(me,'gr'+k,'FLOAT','POINT',rep(((ci==0)&(m[:,12]==0)&gr_).astype('f4')));put(me,'col'+k,'FLOAT_COLOR','POINT',np.c_[rep(PAL[ci]),np.ones(n*nv)]);put(me,'ink'+k,'FLOAT_COLOR','POINT',np.c_[rep(np.where(ci[:,None]==0,.78,.008)*np.ones((n,3))),np.ones(n*nv)])
    put(me,'uvR','FLOAT_VECTOR','POINT',np.c_[uv[:,0],1-uv[:,1],np.zeros(len(uv))]);S4=rep(m[:,8:12]);put(me,'soak','FLOAT','POINT',np.hypot(L[:,0]-S4[:,0],L[:,2]-S4[:,1]));put(me,'rad','FLOAT','POINT',np.where(S4[:,2]>=.999,99,np.where(S4[:,2]>1e-4,S4[:,2]*6.4,-99)));put(me,'wet','FLOAT','POINT',S4[:,3]);put(me,'loc','FLOAT_VECTOR','POINT',np.c_[L[:,0]+rep(m[:,13:14])[:,0]*7.3,L[:,2],L[:,1]])
    moves(o,T(P),VC);lp=rd(f'{ex}/{t}.lp','f4').reshape(-1,3)
    if len(lp):
        li=rd(f'{ex}/{t}.li','u4').reshape(-1,3);lc=rd(f'{ex}/{t}.lc','f4').reshape(-1,3);ln=rd(f'{ex}/{t}.ln','f4').reshape(-1,3);o=obj('drop',T(lp),li,MG);live.append(o);put(o.data,'col','FLOAT_COLOR','POINT',np.c_[np.nan_to_num(lc),np.ones(len(lc))]);z_=sizes(lp,li.astype(int),'parts' in J);put(o.data,'sw','FLOAT','POINT',.55*z_);put(o.data,'ss','FLOAT','POINT',.55*z_);r_=np.linalg.norm(lp-np.array([J['drop'][0],1.,J['drop'][1]]),axis=1);w_=(np.exp(-(r_/2.3)**4) if not J['jy'] else np.ones(len(lp)))[:,None];VL=T((w_*np.array([[J['dv'][0],J['jy'],J['dv'][1]]])+(1-w_)*np.array([[-J['bv'],0,0]]))/24);VL=T(rd(f'{ex}/{t}.lv','f4').reshape(-1,3)) if os.path.exists(f'{ex}/{t}.lv') else VL;o.data.normals_split_custom_set_from_vertices(T(ln).tolist());moves(o,T(lp),VL)
    off=J['bx']%.62;lo=max(-5,int((v['T'][0]-30)//.62))
    for i,o in enumerate(slats):
        d=(lo+i)*.62-off;px,py,a=d,-.50,0
        if d<0:a=min(-d/.62,math.pi);px=-math.sin(a)*.62;py=RY+math.cos(a)*.62
        o.location=(px,0,py);o.rotation_euler=(0,-a,0);o.hide_render=d<-math.pi*.62
    p,q,f,D=look(v);p2,q2,_,_=look(J['v2']);dp=(p2-p)*4;co.animation_data_clear();q3=q.slerp(q2,1) if q.dot(q2)>0 else q.slerp(-q2,1)
    for fr,pp,qq in((0,p-dp,q),(1,p,q),(2,p+dp,q)):
        co.location=pp;co.rotation_quaternion=qq;co.keyframe_insert('location',frame=fr);co.keyframe_insert('rotation_quaternion',frame=fr)
    for o in FO:bpy.data.objects.remove(o)
    FO=face(live[1],p,J,E) if E.get('eyes') else []
    if E.get('robots'):FO+=robots(P,m,n,nv,J,p,E)
    for w_,h_,cut_,x_,y_,z_,rx,ry,rz in E.get('bars',[]):FO.append(bar(w_,h_,cut_,(J['drop'][0]+x_,-(J['drop'][1]+z_),y_),(rx,ry,rz)))
    # a day with movement brings its other parts along, already in their place (days.js): eyes, small drops, a bubble
    for i,k_ in enumerate(J.get('parts',[])):
        b_=f'{ex}/{t}.e{i}';pp_=rd(b_+'p','f4').reshape(-1,3);pi_=rd(b_+'i','u4').reshape(-1,3);gel=k_=='gel'
        if not gel:EM[k_]=EM.get(k_) or (bubble() if k_=='bubble' else eyemat(k_))
        o=obj(k_,T(pp_),pi_,MG if gel else EM[k_]);live.append(o)
        if gel:put(o.data,'col','FLOAT_COLOR','POINT',np.tile((*GEL,1.),(len(pp_),1)));z_=sizes(pp_,pi_.astype(int));put(o.data,'sw','FLOAT','POINT',.55*z_);put(o.data,'ss','FLOAT','POINT',.55*z_)
        moves(o,T(pp_),T(rd(b_+'v','f4').reshape(-1,3)))
    for (o,e_),k_ in zip(LAMPS,(J.get('light') or [1,1,1,0])):o.data.energy=e_*k_
    S.frame_set(1);cam.angle=2*math.atan(math.tan(f/2));fo=v.get('foc') or [J['drop'][0],.9,J['drop'][1]];cam.dof.focus_distance=max(1,(Vector((fo[0],-fo[2],fo[1]))-p).length-.5);cam.dof.aperture_fstop=(cam.lens/1000)/(2*D*.0115*v.get('dof',1))
    p=v['pool'];aim(KEY,(p[0]-6.5,7.5,11.5),(p[0]+.3,0,0));aim(RIM,(p[0]+10,12,4.5),(p[0],0,.5));aim(KICK,(p[0]+2,-15,3.2),(p[0],0,0));aim(SPOT,(J['drop'][0]+1.,-5.5,15),(J['drop'][0],.3,.6))
    S.render.filepath=os.path.abspath(f'{out}/{E["name"]}.part.jpg');t1=time.time();bpy.ops.render.render(write_still=True);os.replace(f'{out}/{E["name"]}.part.jpg',f'{out}/{E["name"]}.jpg');print('DONE',t,round(time.time()-t0,1),'s, building',round(t1-t0,1),flush=True)
