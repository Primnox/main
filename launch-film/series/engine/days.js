/* The ten days. A day is a list of things that happen, and jelly that reacts to them.
   Nothing here is drawn by hand in between: the drop is a weight on springs, the eyes lie on its skin and gravity pulls them.
   Runs inside belt_w.html after belt_w.js. DAYSET('1') makes the day, then shoot as always. */
(()=>{const {THREE,S,dist,height,Kk,PX,MODE,b64}=ENG,cl=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)),lerp=(a,b,k)=>a+(b-a)*k,ss=k=>k*k*(3-2*k),sm=(t,a,b)=>ss(cl((t-a)/(b-a)));
const DT=1/480,R0=1.62,X0=43.62663466666045,C0=21,BX0=C0*PX-X0,G=17,REST=.965;
const add=(a,b,k=1)=>[a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],mul=(a,k)=>[a[0]*k,a[1]*k,a[2]*k],norm=a=>mul(a,1/(Math.hypot(...a)||1)),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
// goes from one wish to the next: [time, value, how long it takes]
const wish=L=>t=>{let v=L[0][1];for(const [a,b,d] of L){if(t<=a)break;v=lerp(v,b,d?sm(t,a,a+d):1)}return v};

/* ---- the jelly. What it wants (h: how tall, x and z: where its top leans), what hits it, and what it does ---- */
function jelly(D){const n=Math.ceil((D.len+.3)/DT),T=[];let h=REST,hv=0,c=[0,0],v=[0,0],w=0,wv=0;const q=[[0,0,0],[0,0,0],[0,0,0]],qv=[[0,0,0],[0,0,0],[0,0,0]],hits=D.hits.map(e=>({...e}));
 for(let i=0;i<=n;i++){const t=i*DT,W=[D.x(t),D.z(t)],kh=D.stiff?D.stiff(t):1;const ah=-190*(h-D.h(t))-8.2*hv;hv+=ah*DT;const a=[0,0];if(D.bow){wv+=(-52*(w-D.bow(t))-4.4*wv)*DT;w+=wv*DT}
  for(const k of[0,1]){a[k]=(-62*(c[k]-W[k])-4.6*v[k])*kh;v[k]+=a[k]*DT}
  for(const e of hits)if(!e.done&&t>=e.t){e.done=1;hv+=e.h||0;v[0]+=e.x||0;v[1]+=e.z||0;if(e.m)for(const k of[0,1,2])for(const l of[0,1,2])qv[k][l]+=(e.m[k]||0)*[1,.8,.55][l]}
  h=Math.max(.45,h+hv*DT);for(const k of[0,1])c[k]+=v[k]*DT;
  for(const k of[0,1,2]){const A=k===1?cl(ah*.35,-45,45):cl(a[k?1:0]*.8,-45,45);MODE.forEach((m,j)=>{qv[k][j]+=(-m.w*m.w*q[k][j]-2*m.z*m.w*qv[k][j]-m.g*m.w*A*.5)*DT;q[k][j]=cl(q[k][j]+qv[k][j]*DT,-.2,.2)})}
  if(i%4===0)T.push([c[0],c[1],h,...q[0],...q[1],...q[2],w])}
 return t=>{const p=cl(t,0,D.len+.25)/(DT*4),i=Math.min(T.length-2,Math.floor(p)),f=p-i;return T[i].map((a,k)=>lerp(a,T[i+1][k],f))}}

/* ---- the body at one moment, and its skin ---- */
function body(t){const s=DAY.jelly(t),h=s[2],F=field(t),gy=height(F,X0,0),ry=R0*.92*h,w=R0/Math.sqrt(Math.max(h,.14));
 // its foot stays where it is, the top goes furthest: it bends over, it doesn't tip
 const g=y=>{const k=Math.max(0,(y/ry+.6)/1.6);return .40*k+.60*k*k},to=(x,y,z)=>{const k=g(y);return [x+s[0]*k,y,z+s[1]*k]},un=(x,y,z)=>{const k=g(y);return [x-s[0]*k,y,z-s[1]*k]},C=[X0,gy+ry*.60,0];
 /* To bow it has to put its weight somewhere else: a foot, a neck, and a head that hangs over. One soft line with a thickness,
    and the round body turns into it on the way down */
 const w_=s[12],df=w_<.004?undefined:(()=>{const Q=DAY.D.pose,at=(a,b)=>a.map((v,i)=>v+(b[i]-v)*w_),[A,M,E]=[0,1,2].map(i=>at(Q.up[i],Q.bow[i])),mixin=sm(w_,0,.7),N=10;
  return (X,Y,Z,d0)=>{const x=X-X0,y=Y-gy,z=Z;let b=1e9,bi=0;const f=u=>{const i=(1-u)*(1-u),j=2*u*(1-u),k=u*u;return Math.hypot(x-i*A[0]-j*M[0]-k*E[0],y-i*A[1]-j*M[1]-k*E[1],z-i*A[2]-j*M[2]-k*E[2])-(i*A[3]+j*M[3]+k*E[3])};
   for(let i=0;i<=N;i++){const q=f(i/N);if(q<b){b=q;bi=i/N}}let h=.5/N;for(let i=0;i<5;i++){const l=f(Math.max(0,bi-h)),r=f(Math.min(1,bi+h));if(l<b){b=l;bi=Math.max(0,bi-h)}if(r<b){b=r;bi=Math.min(1,bi+h)}h/=2}
   return lerp(d0,b,mixin)}})();
 return {s,F,C,r:[w,ry,w],to,un,B:[{x:C[0],y:C[1],z:C[2],rx:w*1.012,ry,rz:w*.99,c:0,md:s.slice(3,12),un,lx:Math.abs(s[0])*1.3+w_*1.1+1e-6,lz:Math.abs(s[1])*1.3+w_*1.5,df},{x:X0,y:gy+.03,z:0,rx:w*1.05,ry:.17,rz:w*1.05,c:0}]}}
const field=t=>{const s=DAY.jelly(t);return {s,drop:[X0,0],land:[X0,0],q:-1,dir:[-1,0],wake:0,press:cl(.20+.5*(REST-s[2]),.08,.40),ph:0}};
const F_=(o,p)=>{let e=0;for(const b of o.B)e+=Math.exp(Math.min(60,-dist(b,p[0],p[1],p[2])/Kk));return -Kk*Math.log(e)};
const grad=(o,p)=>{const d=.012;return norm([0,1,2].map(i=>{const a=[...p],b=[...p];a[i]+=d;b[i]-=d;return F_(o,a)-F_(o,b)}))};
const out=(o,n,s)=>add(o.C,o.to(n[0]*o.r[0]*s,n[1]*o.r[1]*s,n[2]*o.r[2]*s));
const skin=(o,n)=>{let a=.55,b=1.7;for(let i=0;i<26;i++){const m=(a+b)/2;F_(o,out(o,n,m))<0?a=m:b=m}return out(o,n,(a+b)/2)};
const into=(o,p)=>norm(o.un(p[0]-o.C[0],p[1]-o.C[1],p[2]-o.C[2]).map((v,i)=>v/o.r[i]));
// from a point near the skin straight onto it
const press=(o,p,n)=>{let q=p;for(let i=0;i<7;i++)q=add(q,n,-F_(o,q)/Math.max(.35,dot(grad(o,q),n)));return q};

/* ---- an eye: a small black bean. It lies on the skin, slides, lets go, and is a stone on a card ---- */
const quat=(r,u,n)=>new THREE.Quaternion().setFromRotationMatrix(new THREE.Matrix4().makeBasis(new THREE.Vector3(...r),new THREE.Vector3(...u),new THREE.Vector3(...n)));
const frame=(n,ti)=>{let u=norm(add([0,1,0],n,-n[1]));const r=cross(u,n),c=Math.cos(ti),s=Math.sin(ti);return [add(mul(r,c),u,s),add(mul(u,c),r,-s)]};
const flat=(w,h,cut)=>{const r0=Math.min(w,h)*.46,P=[];for(const [sx,sy,a0] of[[1,1,0],[-1,1,90],[-1,-1,180],[1,-1,270]])for(let g=0;g<13;g++){const a=(a0+g*7.5)*Math.PI/180;let x=sx*(w/2-r0)+r0*Math.cos(a),y=sy*(h/2-r0)+r0*Math.sin(a);if(y>0)y+=x*cut;P.push([x,y])}
 const Q=[];for(let i=0;i<P.length;i++){const a=P[i],b=P[(i+1)%P.length],m=Math.max(1,Math.ceil(Math.hypot(a[0]-b[0],a[1]-b[1])/.03));for(let j=0;j<m;j++)Q.push([lerp(a[0],b[0],j/m),lerp(a[1],b[1],j/m)])}return Q};
function slide(E,len){const L=[],dt=1/480;let o=body(E.t),n=norm(E.at),v=[0,0,0],ti=E.tilt,free=null;const n0=Math.ceil((len+.1-E.t)/dt);
 for(let i=0;i<=n0;i++){const t=E.t+i*dt;if(!free){o=body(t);const p=skin(o,n),g=grad(o,p);
   if(i%2===0)L.push({n:[...n],ti});
   const k=E.slip(t);if(k>0){const a=add([0,-1,0],g,g[1]);v=add(v,add(mul(a,k),v,-1),E.drag*dt);v=add(v,g,-dot(v,g));const sp=Math.hypot(...v);n=into(o,add(p,v,dt));ti+=E.turn*sp*dt}
   // where the skin turns under, nothing holds it any more
   if(p[1]<E.off&&k>0){const [r,u]=frame(g,ti);free={t,p:add(p,g,.02),v:add(mul(v,.55),[0,0,0]),q:quat(r,u,g)}}}}
 E.L=L;E.free=free;if(!free)return E;
 // it falls. Its foot comes out first, so it ends on its back, looking up
 const f=free,y1=E.rest??.085;const vy=f.v[1],T=(vy+Math.sqrt(vy*vy+2*G*(f.p[1]-y1)))/G;f.T=T;f.hit=f.t+T;f.to=E.to;const c=Math.cos(E.yaw),s=Math.sin(E.yaw);f.q1=quat([c,0,-s],[-s,0,-c],[0,1,0]);f.y1=y1;return E}
function place(E,t){const f=E.free;if(f&&t>=f.t){const q=t-f.t;let p,Q=f.q.clone(),b=0;
  if(q<f.T){const k=q/f.T;p=[lerp(f.p[0],X0+f.to[0],k),f.p[1]+f.v[1]*q-G*q*q/2,lerp(f.p[2],f.to[1],k)];Q.slerp(f.q1,Math.pow(k,1.25)*.86)}
  else{const a=q-f.T,h1=E.hop??1.5,T1=2*h1/G,T2=T1*.42;const y=a<T1?h1*a-G*a*a/2:a<T1+T2?h1*.42*(a-T1)-G*(a-T1)**2/2:0;const w=Math.exp(-a*9);Q.slerp(f.q1,lerp(.86,1,cl(a/T1)));Q.multiply(new THREE.Quaternion().setFromEuler(new THREE.Euler(.26*w*Math.sin(a*30),0,.12*w*Math.sin(a*23+1))));p=[X0+f.to[0],f.y1+y+.05*w*Math.abs(Math.sin(a*30)),f.to[1]]}
  return {free:1,p,Q,loose:cl(q/.10)}}
 const i=cl((t-E.t)*240,0,E.L.length-1),a=Math.floor(i),b=Math.min(E.L.length-1,a+1),k=i-a;return {n:norm([0,1,2].map(j=>lerp(E.L[a].n[j],E.L[b].n[j],k))),ti:lerp(E.L[a].ti,E.L[b].ti,k),loose:0}}
const RINGS=(()=>{const R=[];for(let i=0;i<=20;i++){const a=(i/20-.5)*Math.PI;R.push([Math.pow(Math.max(0,Math.cos(a)),.42),Math.sin(a)])}return R})();
function eyeMesh(E,t){const Z=E.out||(E.out=flat(E.w,E.h,E.cut)),N=Z.length,P=new Float32Array(N*RINGS.length*3),a=t-E.t;
 // pop: it is there at once, too big, and settles
 const z=a<0?0:1-Math.exp(-a*13)*Math.cos(a*31),q=place(E,Math.max(t,E.t)),th=lerp(.034,.078,q.loose)*Math.min(1,z);let at;
 if(q.free){const M=new THREE.Matrix4().compose(new THREE.Vector3(...q.p),q.Q,new THREE.Vector3(1,1,1)),V=new THREE.Vector3();at=(x,y,h)=>{V.set(x,y,h).applyMatrix4(M);return [V.x,V.y,V.z]}}
 else{const o=body(t),p=skin(o,q.n),g=grad(o,p),[r,u]=frame(g,q.ti),memo={};at=(x,y,h,key)=>{const m=memo[key]||(memo[key]=(()=>{const s=press(o,add(add(p,r,x),u,y),g);return [s,grad(o,s)]})());return add(m[0],m[1],h)}}
 RINGS.forEach(([c,s],i)=>{for(let j=0;j<N;j++){const v=at(Z[j][0]*c*z,Z[j][1]*c*z,s*th,c.toFixed(4)+'_'+j);P.set(v,(i*N+j)*3)}});return P}
const eyeIdx=N=>{const I=[];for(let i=0;i<RINGS.length-1;i++)for(let j=0;j<N;j++){const a=i*N+j,b=i*N+(j+1)%N;I.push(a,b,b+N,a,b+N,a+N)}return I};
let M3=null;const ink=()=>M3||(M3=new THREE.MeshPhysicalMaterial({color:0x08080f,roughness:.14,clearcoat:1,clearcoatRoughness:.03,side:2}));

/* ---- the days ---- */
const flipAt=(w,d,from,to)=>t=>{const s=cl((t-w)/d),k=Math.pow(s,1.45);return [from,to,k<=0?0:k>=1?1:k<.5?.5*Math.pow(k*2,1/1.5):.5+.5*Math.pow((k-.5)*2,1/1.7)]};
const SET={
 // eyes. Everybody has them now
 1:()=>{const SLAP=.72,f=flipAt(.44,.28,87,90);return {len:7.75,slap:SLAP,flip:(c,r,t)=>c===C0&&r===1?f(t):[87,87,0],jolt:[[SLAP,.075]],
  h:wish([[0,REST],[.44,.985,.1],[.72,.96,.1],[1.06,.89,.10],[1.18,.99,.04],[1.66,.91,.10],[1.79,.99,.04],[2.08,.84,.16],[2.30,1.17,.08],[3.42,1.10,.25],[4.30,.985,.5],[5.66,.95,.3]]),
  x:wish([[0,0],[1.20,.05,.1],[1.85,0,.1],[3.50,.66,.16],[4.10,.80,.5],[4.98,0,.16],[5.66,.25,.3]]),
  z:wish([[0,0],[.46,-.16,.12],[.74,.24,.16],[1.04,0,.12],[2.08,.16,.16],[2.30,-.20,.08],[3.30,0,.3],[5.66,.20,.3]]),
  bow:wish([[0,0],[5.60,1,.34]]),pose:{up:[[0,.62,0,1.42],[0,.9,0,1.36],[0,1.14,0,1.28]],bow:[[-.10,.30,-.10,1.40],[.16,1.38,.34,1.20],[.90,.99,1.24,1.09]]},
  hits:[{t:SLAP,h:-1.0,m:[0,.5,.9]},{t:1.168,h:.7,x:.75,z:-.75,m:[.8,.3,1.2]},{t:1.752,h:.7,x:-.75,z:-.75,m:[-.8,.3,1.2]}],
  eyes:[{t:1.168,w:.29,h:.70,cut:.16,at:[-.325,.44,.88],tilt:.27,slip:wish([[0,0],[3.20,1.5,.05],[3.33,.12,.09],[3.58,.55,.25],[4.05,1.15,.40]]),drag:14,turn:.20,off:.80,to:[.46,2.86],yaw:.16},
        {t:1.752,w:.29,h:.545,cut:-.16,at:[.325,.40,.88],tilt:-.10,slip:wish([[0,0],[3.84,.62,.18],[4.20,1.10,.40]]),drag:14,turn:-.22,off:.80,to:[1.44,2.78],yaw:-.22,hop:1.25}],
  cam:{el:.44,az:0,S:9.6,T:[X0,.15,0],f:24,pool:[X0,0,14],foc:[X0,.9,1.4]}}}};

window.DAYSET=k=>{const D=SET[k]();window.DAY={bx:()=>BX0,field,blobs:(t)=>body(t).B,after:()=>{}};DAY.jelly=jelly(D);DAY.D=D;D.eyes=(D.eyes||[]).map(e=>slide(e,D.len));
 window.FLIP=D.flip;window.JOLT=D.jolt;window.HIDE=window.CARDS=window.ART=window.COL=undefined;CUT[20]={n:'day',t:0,d:D.len,v:()=>D.cam};
 const ms=D.eyes.map(e=>{const m=new THREE.Mesh(new THREE.BufferGeometry(),ink());m.castShadow=true;m.frustumCulled=false;S.add(m);return m});
 DAY.after=t=>D.eyes.forEach((e,i)=>{const m=ms[i];m.visible=t>=e.t;if(!m.visible)return;const P=eyeMesh(e,t);m.geometry.setAttribute('position',new THREE.BufferAttribute(P,3));m.geometry.setIndex(eyeIdx(e.out.length));m.geometry.computeVertexNormals()});
 return {len:D.len,frames:Math.round(D.len*24),eyes:D.eyes.map(e=>({t:e.t,off:e.free&&e.free.t,from:e.free&&[e.free.p[0]-X0,e.free.p[1],e.free.p[2]],v:e.free&&e.free.v,hit:e.free&&e.free.hit}))}};
// what the real render needs on top of what full() gives: the eyes, and how fast the skin and the eyes move (for the open shutter)
window.more=f=>{const t=f/24+1e-5,H=1/96,a=body(t),b=body(t+H),n=ENG.count(),lv=new Float32Array(n*3),p=ENG.skin;
 for(let i=0;i<n;i++){const q=[p[i*3],p[i*3+1],p[i*3+2]],g=[0,1,2].map(k=>ENG.normal[i*3+k]),e=.01,s=cl((F_(a,add(q,g,e))-F_(a,add(q,g,-e)))/(2*e),.4,2),u=cl((F_(a,q)-F_(b,q))/s/H/24,-.5,.5);for(const k of[0,1,2])lv[i*3+k]=g[k]*u}
 const E=DAY.D.eyes.filter(e=>t>=e.t).map(e=>{const P=eyeMesh(e,t),Q=eyeMesh(e,t+H),V=P.map((v,i)=>(Q[i]-v)/H/24);return {p:b64(P),v:b64(V),i:b64(new Uint32Array(eyeIdx(e.out.length)))}});return {lv:b64(lv),eyes:E}}})();
