uniform vec2 uRes;
uniform float uTime;
uniform float uFrame;
uniform sampler2D uLand;
out vec4 outColor;

vec3 lin(vec3 c){ return pow(c, vec3(2.2)); }
#define CANVAS lin(vec3(11.,11.,13.)/255.)
#define DEEP   lin(vec3(103.,108.,163.)/255.)
#define MAIN   lin(vec3(142.,149.,225.)/255.)
#define LIGHT  lin(vec3(194.,196.,239.)/255.)

// ------------------------------------------------------------ noise
vec3 mod289(vec3 x){return x-floor(x*(1./289.))*289.;}
vec4 mod289(vec4 x){return x-floor(x*(1./289.))*289.;}
vec4 permute(vec4 x){return mod289(((x*34.)+1.)*x);}
vec4 taylorInvSqrt(vec4 r){return 1.79284291400159-0.85373472095314*r;}
float snoise(vec3 v){
  const vec2 C=vec2(1./6.,1./3.); const vec4 D=vec4(0.,.5,1.,2.);
  vec3 i=floor(v+dot(v,C.yyy)); vec3 x0=v-i+dot(i,C.xxx);
  vec3 g=step(x0.yzx,x0.xyz); vec3 l=1.-g; vec3 i1=min(g.xyz,l.zxy); vec3 i2=max(g.xyz,l.zxy);
  vec3 x1=x0-i1+C.xxx; vec3 x2=x0-i2+C.yyy; vec3 x3=x0-D.yyy;
  i=mod289(i);
  vec4 p=permute(permute(permute(i.z+vec4(0.,i1.z,i2.z,1.))+i.y+vec4(0.,i1.y,i2.y,1.))+i.x+vec4(0.,i1.x,i2.x,1.));
  float n_=.142857142857; vec3 ns=n_*D.wyz-D.xzx;
  vec4 j=p-49.*floor(p*ns.z*ns.z); vec4 x_=floor(j*ns.z); vec4 y_=floor(j-7.*x_);
  vec4 x=x_*ns.x+ns.yyyy; vec4 y=y_*ns.x+ns.yyyy; vec4 h=1.-abs(x)-abs(y);
  vec4 b0=vec4(x.xy,y.xy); vec4 b1=vec4(x.zw,y.zw);
  vec4 s0=floor(b0)*2.+1.; vec4 s1=floor(b1)*2.+1.; vec4 sh=-step(h,vec4(0.));
  vec4 a0=b0.xzyw+s0.xzyw*sh.xxyy; vec4 a1=b1.xzyw+s1.xzyw*sh.zzww;
  vec3 p0=vec3(a0.xy,h.x); vec3 p1=vec3(a0.zw,h.y); vec3 p2=vec3(a1.xy,h.z); vec3 p3=vec3(a1.zw,h.w);
  vec4 norm=taylorInvSqrt(vec4(dot(p0,p0),dot(p1,p1),dot(p2,p2),dot(p3,p3)));
  p0*=norm.x; p1*=norm.y; p2*=norm.z; p3*=norm.w;
  vec4 m=max(.6-vec4(dot(x0,x0),dot(x1,x1),dot(x2,x2),dot(x3,x3)),0.); m=m*m;
  return 42.*dot(m*m,vec4(dot(p0,x0),dot(p1,x1),dot(p2,x2),dot(p3,x3)));
}
float fbm(vec3 p, int oct){
  float a=.5, s=0.;
  for(int i=0;i<6;i++){ if(i>=oct) break; s+=a*snoise(p); p=p*2.03+vec3(1.7,9.2,3.1); a*=.5; }
  return s;
}
float hash12(vec2 p){ vec3 p3=fract(vec3(p.xyx)*.1031); p3+=dot(p3,p3.yzx+33.33); return fract((p3.x+p3.y)*p3.z); }
vec2 hash22(vec2 p){ vec3 p3=fract(vec3(p.xyx)*vec3(.1031,.1030,.0973)); p3+=dot(p3,p3.yzx+33.33); return fract((p3.xx+p3.yz)*p3.zy); }
float ease(float x){ x=clamp(x,0.,1.); return x*x*x*(x*(x*6.-15.)+10.); }
vec2 rot(vec2 v,float a){ float c=cos(a),s=sin(a); return vec2(c*v.x-s*v.y,s*v.x+c*v.y); }

// ------------------------------------------------------------ liquid ink
// A slowly warped dye cloud. Its bright filaments are the contour lines of the
// warped field, which is what marbled dye in still water looks like: long silky threads.
// x: cloud density, y: filament brightness
vec2 inkRaw(vec2 p, float t, float scale){
  vec3 P=vec3(p*scale,t);
  vec2 q=vec2(fbm(P,3), fbm(P+vec3(5.2,1.3,2.),3));
  vec2 r=vec2(fbm(P+vec3(2.*q,0.)+vec3(1.7,9.2,t*.3),3), fbm(P+vec3(2.*q,0.)+vec3(8.3,2.8,t*.3),3));
  vec2 pw=p*scale+1.25*r;
  float w=fbm(vec3(pw,t*.5),4);
  float detail=fbm(vec3(pw*2.2,t*.7+3.),2);
  float cloud=smoothstep(-.12,.9,w+.1*detail);
  float ridge=1.-abs(fbm(vec3(pw*.85+vec2(3.1,1.7),t*.4+5.),2));
  float fil=pow(ridge,34.)*smoothstep(.15,.6,cloud);
  return vec2(cloud, fil);
}

// the fluid is kept for the logo only; elsewhere it is reduced to a faint trace
#if SCENE==20
#define INK_K 1.
#else
#define INK_K .12
#endif
vec2 ink(vec2 p, float t, float scale){ return inkRaw(p,t,scale)*INK_K; }

// ------------------------------------------------------------ stars, each fading in at its own moment
vec3 stars(vec2 p, float t, float cell, float seed, float tStart, float tSpan, float bright){
  vec2 g=p/cell; vec2 id=floor(g); vec3 acc=vec3(0.);
  for(int j=-1;j<=1;j++) for(int i=-1;i<=1;i++){
    vec2 c=id+vec2(i,j);
    float h=hash12(c+seed);
    if(h<.62) continue;
    vec2 sp=(c+hash22(c+seed*1.3))*cell;
    float appear=tStart+tSpan*pow(hash12(c+seed+7.7),.7);
    float a=smoothstep(appear,appear+1.4,t);
    if(a<=0.) continue;
    float m=hash12(c+seed+3.1);
    float size=cell*mix(.006,.016,m*m);
    float d=length(p-sp);
    float tw=.88+.12*sin(t*(1.+3.*m)+h*40.);
    float core=exp(-d*d/(size*size));
    float halo=(m>.965)?exp(-d/(size*3.5))*.12:0.;
    acc+=mix(MAIN,LIGHT,m)*(core+halo)*a*tw*bright*mix(.3,1.,m);
  }
  return acc;
}

// ------------------------------------------------------------ shapes
float smin(float a,float b,float k){ float h=clamp(.5+.5*(b-a)/k,0.,1.); return mix(b,a,h)-k*h*(1.-h); }
float sdTaper(vec2 p, vec2 a, vec2 b, float ra, float rb){
  vec2 ba=b-a; float h=length(ba);
  // degenerate: both ends together, or one end's circle swallows the other -> plain circles
  if(h<=abs(ra-rb)+1e-5) return min(length(p-a)-ra,length(p-b)-rb);
  vec2 d=ba/h;
  vec2 q=p-a; q=vec2(abs(dot(q,vec2(d.y,-d.x))), dot(q,d));
  float bb=(ra-rb)/h; float aa=sqrt(max(1.-bb*bb,0.));
  float k=dot(q,vec2(-bb,aa));
  if(k<0.) return length(q)-ra;
  if(k>aa*h) return length(q-vec2(0.,h))-rb;
  return dot(q,vec2(aa,bb))-ra;
}
float sdEllipse(vec2 p, vec2 c, vec2 r, float ang){
  p=rot(p-c,-ang);
  float k0=length(p/r), k1=length(p/(r*r)); return k0*(k0-1.)/max(k1,1e-5);
}

// an open hand: palm, four fingers with small gaps, opposed thumb
float hand(vec2 p, vec2 wrist, float dir, float curl){
  vec2 f=vec2(cos(dir),sin(dir)); vec2 side=vec2(-f.y,f.x);
  vec2 palmEnd=wrist+f*.052;
  float d=sdTaper(p,wrist,palmEnd,.019,.023);
  for(int i=0;i<4;i++){
    float fi=float(i);
    vec2 base=palmEnd+side*(fi-1.5)*.0118;
    float a=dir+(fi-1.5)*.09-curl*(.2+fi*.06);
    float len=(fi==1.||fi==2.)?.05:.042; if(fi==3.) len=.035;
    vec2 mid=base+vec2(cos(a),sin(a))*len*.55;
    vec2 tip=mid+vec2(cos(a-curl*.5),sin(a-curl*.5))*len*.45;
    d=min(d,min(sdTaper(p,base,mid,.0072,.0064),sdTaper(p,mid,tip,.0064,.005)));
  }
  vec2 tb=wrist+f*.016+side*.017;
  float ta=dir+.9;
  vec2 tm=tb+vec2(cos(ta),sin(ta))*.026;
  vec2 tt=tm+vec2(cos(ta-.5),sin(ta-.5))*.02;
  d=smin(d,min(sdTaper(p,tb,tm,.0105,.0082),sdTaper(p,tm,tt,.0082,.0062)),.004);
  return d;
}

// A person seated in profile, facing +x (flip mirrors). Proportions from life:
// seated crown height ~1, head ~0.17 of it, knees raised, upper body leaning to the fire.
// Head is wrapped in hair or a hide hood, so the outline carries no facial features.
struct Side { vec2 pos; float s; float flip; float lean; vec2 el; vec2 wr; float hd; vec2 el2; vec2 wr2; float hd2; float phase; };

float personSide(vec2 p, Side P, float t, out float thin){
  vec2 q=(p-P.pos)/P.s; q.x*=P.flip;
  float br=sin(t*1.45+P.phase);
  vec2 hip=vec2(0.,.12);
  vec2 qu=hip+rot(q-hip,P.lean*.75+.012*br);
  // legs
  float d=sdEllipse(q,vec2(-.02,.1),vec2(.165,.105),0.);
  d=smin(d,sdTaper(q,vec2(.02,.14),vec2(.34,.345),.09,.062),.05);
  d=smin(d,sdTaper(q,vec2(.34,.345),vec2(.40,.055),.062,.04),.03);
  d=smin(d,sdTaper(q,vec2(.395,.04),vec2(.52,.016),.036,.018),.025);
  // torso: belly, chest, rounded back
  float torso=sdTaper(qu,vec2(.0,.17),vec2(.04,.52),.118+.002*br,.13);
  torso=smin(torso,sdEllipse(qu,vec2(-.02,.42),vec2(.088,.14),.12),.06);
  torso=smin(torso,sdEllipse(qu,vec2(.07,.44),vec2(.085,.105),-.1),.05);
  torso=smin(torso,sdEllipse(qu,vec2(.035,.575),vec2(.085,.06),0.),.05);
  d=smin(d,torso,.06);
  // neck and head under a wrapped hood of hide or hair
  d=smin(d,sdTaper(qu,vec2(.055,.6),vec2(.09,.68),.05,.045),.045);
  float head=sdEllipse(qu,vec2(.12,.79),vec2(.085,.102),-.3);
  head=smin(head,sdEllipse(qu,vec2(.085,.80),vec2(.096,.106),.15),.03);  // hair or hood mass at the back
  head=smin(head,sdEllipse(qu,vec2(.15,.725),vec2(.05,.038),-.2),.03);   // jaw under the wrap
  if(abs(head)<.02) head-=.003*(snoise(vec3(qu*30.,P.phase))*.5+.5);
  d=smin(d,head,.03);
  if(abs(d)<.02) d+=.0022*snoise(vec3(q*22.,P.phase+3.));               // hide wrap edge
  // arms: near arm then far arm, each upper arm, forearm, open hand
  vec2 sh=vec2(.045,.585);
  vec2 wob=vec2(.004*sin(t*.9+P.phase),.003*sin(t*.7+P.phase*1.7));
  float arm=smin(sdTaper(qu,sh,P.el,.056,.042),sdTaper(qu,P.el,P.wr+wob,.042,.029),.02);
  float h1=hand(qu,P.wr+wob,P.hd,.1+.06*sin(t*.8+P.phase));
  float arm2=smin(sdTaper(qu,sh+vec2(.015,.01),P.el2,.052,.04),sdTaper(qu,P.el2,P.wr2-wob,.04,.028),.02);
  float h2=hand(qu,P.wr2-wob,P.hd2,.14+.05*sin(t*.6+P.phase));
  arm=smin(arm,h1,.01); arm2=smin(arm2,h2,.01);
  thin=min(h1,h2);
  d=smin(d,min(arm,arm2),.03);
  return d*P.s;
}

// A person seen from behind: hooded head, sloping shoulders, broad back, arms forward out of sight.
float personBack(vec2 p, vec2 pos, float s, float lean, float phase, float t){
  vec2 q=(p-pos)/s;
  float br=sin(t*1.4+phase);
  q=vec2(0.,.15)+rot(q-vec2(0.,.15),lean);
  float d=sdEllipse(q,vec2(0.,.1),vec2(.24,.13),0.);
  d=smin(d,sdTaper(q,vec2(0.,.2),vec2(0.,.55),.18,.2+.003*br),.07);
  d=smin(d,sdTaper(q,vec2(-.17,.6),vec2(.17,.6),.062,.062),.07);
  d=smin(d,sdTaper(q,vec2(-.21,.58),vec2(-.24,.36),.058,.048),.05);
  d=smin(d,sdTaper(q,vec2(.21,.58),vec2(.24,.38),.058,.048),.05);
  d=smin(d,sdTaper(q,vec2(0.,.62),vec2(.01,.74),.055,.05),.05);
  float head=sdEllipse(q,vec2(.012,.83),vec2(.092,.11),.08);
  if(abs(head)<.02) head-=.0035*(snoise(vec3(q*28.,phase))*.5+.5);
  d=smin(d,head,.045);
  if(abs(d)<.02) d+=.0025*snoise(vec3(q*18.,phase+3.));
  return d*s;
}

// ------------------------------------------------------------ fire: pale light only
vec3 tongue(vec2 p, vec2 base, float h, float t){
  vec2 q=(p-base)/h;
  if(q.y<-.1||q.y>1.4||abs(q.x)>.6) return vec3(0.);
  float y=max(q.y,0.);
  float n1=snoise(vec3(q.x*3.,q.y*2.4-t*2.8,t*.6));
  float n2=snoise(vec3(q.x*8.,q.y*6.-t*4.6,t*1.2));
  float x=q.x+(.17*n1+.06*n2)*y;
  float hgt=.85+.35*snoise(vec3(base.x*30.,t*1.4,2.));
  float w=.26*pow(max(1.-y/hgt,0.),.7)*smoothstep(-.1,.1,q.y);
  float body=smoothstep(w,w*.2,abs(x));
  float inner=smoothstep(w*.5,0.,abs(x))*smoothstep(.7,0.,y);
  vec3 c=mix(DEEP,MAIN,body)*body+LIGHT*inner*1.8;
  return c*smoothstep(hgt,hgt*.5,y);
}

