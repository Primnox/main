/* The ten days. A day is a list of things that happen, and jelly that reacts to them.
   Nothing here is drawn by hand in between: the drop is a weight on springs, the eyes lie on its skin and gravity pulls them.
   Runs inside belt_w.html after belt_w.js. DAYSET('1') makes the day, then shoot as always. */
(()=>{const {THREE,S,dist,height,Kk,PX,PZ,MODE,b64,key,rim}=ENG,cl=(v,a=0,b=1)=>Math.min(b,Math.max(a,v)),lerp=(a,b,k)=>a+(b-a)*k,ss=k=>k*k*(3-2*k),sm=(t,a,b)=>ss(cl((t-a)/(b-a)));
const DT=1/480,R0=1.62,X0=43.62663466666045,C0=21,BX0=C0*PX-X0,G=17,REST=.965;
const hash=(a,b=0)=>{let h=Math.imul(a|0,374761393)+Math.imul(b|0,668265263)|0;h=Math.imul(h^(h>>>13),1274126177);return((h^(h>>>16))>>>0)/4294967296};
const add=(a,b,k=1)=>[a[0]+b[0]*k,a[1]+b[1]*k,a[2]+b[2]*k],dot=(a,b)=>a[0]*b[0]+a[1]*b[1]+a[2]*b[2],mul=(a,k)=>[a[0]*k,a[1]*k,a[2]*k],norm=a=>mul(a,1/(Math.hypot(...a)||1)),cross=(a,b)=>[a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0]];
// goes from one wish to the next: [time, value, how long it takes]
const wish=L=>t=>{let v=L[0][1];for(const [a,b,d] of L){if(t<=a)break;v=lerp(v,b,d?sm(t,a,a+d):1)}return v};

/* ---- the jelly. What it wants (h: how tall, x and z: where its top leans), what hits it, and what it does ---- */
function jelly(D){const n=Math.ceil((D.len+.3)/DT),T=[];let h=REST,hv=0,c=[0,0],v=[0,0],w=0,wv=0,z=D.size?D.size(0):1,zv=0,pp=null,pu=[0,0];const q=[[0,0,0],[0,0,0],[0,0,0]],qv=[[0,0,0],[0,0,0],[0,0,0]],hits=D.hits.map(e=>({...e}));
 for(let i=0;i<=n;i++){const t=i*DT,W=[D.x(t),D.z(t)],kh=D.stiff?D.stiff(t):1;const ah=-190*(h-D.h(t))-8.2*hv;hv+=ah*DT;const a=[0,0];if(D.bow){wv+=(-52*(w-D.bow(t))-4.4*wv)*DT;w+=wv*DT}
  // when its foot is pushed along the top comes later
  const P=D.at?D.at(t):[0,0],u=pp?[(P[0]-pp[0])/DT,(P[1]-pp[1])/DT]:[0,0],ac=[0,1].map(k=>cl((u[k]-pu[k])/DT,-160,160));pp=P;pu=u;
  for(const k of[0,1]){a[k]=(-62*(c[k]-W[k])-4.6*v[k])*kh-.42*ac[k];v[k]+=a[k]*DT}
  if(D.size){zv+=(-420*(z-D.size(t))-13*zv)*DT;z+=zv*DT}
  for(const e of hits)if(!e.done&&t>=e.t){e.done=1;hv+=e.h||0;v[0]+=e.x||0;v[1]+=e.z||0;if(e.m)for(const k of[0,1,2])for(const l of[0,1,2])qv[k][l]+=(e.m[k]||0)*[1,.8,.55][l]}
  h=Math.max(D.min||.45,h+hv*DT);for(const k of[0,1]){c[k]+=v[k]*DT;if(Math.abs(c[k])>1.7){c[k]=Math.sign(c[k])*1.7;v[k]=0}}
  for(const k of[0,1,2]){const A=k===1?cl(ah*.35,-45,45):cl(a[k?1:0]*.8,-45,45);MODE.forEach((m,j)=>{qv[k][j]+=(-m.w*m.w*q[k][j]-2*m.z*m.w*qv[k][j]-m.g*m.w*A*.5)*DT;q[k][j]=cl(q[k][j]+qv[k][j]*DT,-.2,.2)})}
  if(i%4===0)T.push([c[0],c[1],h,...q[0],...q[1],...q[2],w,z])}
 return t=>{const p=cl(t,0,D.len+.25)/(DT*4),i=Math.min(T.length-2,Math.floor(p)),f=p-i;return T[i].map((a,k)=>lerp(a,T[i+1][k],f))}}

/* ---- the body at one moment, and its skin ---- */
const where=t=>{const D=DAY.D,p=D.at?D.at(t):[0,0];return [X0+p[0],p[1]]},there=t=>!DAY.D.there||DAY.D.there(t);
function body(t){const D=DAY.D,s=DAY.jelly(t),h=s[2],z_=s[13],F=field(t),[bx,bz]=F.drop,gy=height(F,bx,bz),ry=R0*.92*h*z_,w=R0*z_/Math.sqrt(Math.max(h,.14)),dp=D.deep?D.deep(t):1;
 // its foot stays where it is, the top goes furthest: it bends over, it doesn't tip
 const g=y=>{const k=Math.max(0,(y/ry+.6)/1.6);return .40*k+.60*k*k},to=(x,y,z)=>{const k=g(y);return [x+s[0]*k,y,z+s[1]*k]},un=(x,y,z)=>{const k=g(y);return [x-s[0]*k,y,z-s[1]*k]},C=[bx,gy+ry*.60,bz];
 /* To bow it has to put its weight somewhere else: a foot, a neck, and a head that hangs over. One soft line with a thickness,
    and the round body turns into it on the way down */
 const w_=s[12],df=Math.abs(w_)<.004?undefined:(()=>{const [hx,hz]=D.bowTo?D.bowTo(t):[.90,1.24],U=[[0,.62,0,1.42],[0,.9,0,1.36],[0,1.14,0,1.28]],V=[[-.11*hx,.30,-.08*hz,1.40],[.18*hx,1.38,.27*hz,1.20],[hx,.99,hz,1.09]],[A,M,E]=[0,1,2].map(i=>U[i].map((v,k)=>(v+(V[i][k]-v)*w_)*z_)),mixin=sm(Math.abs(w_),0,.7),N=10;
  return (X,Y,Z,d0)=>{const x=X-bx,y=Y-gy,z=Z-bz;let b=1e9,bi=0;const f=u=>{const i=(1-u)*(1-u),j=2*u*(1-u),k=u*u;return Math.hypot(x-i*A[0]-j*M[0]-k*E[0],y-i*A[1]-j*M[1]-k*E[1],z-i*A[2]-j*M[2]-k*E[2])-(i*A[3]+j*M[3]+k*E[3])};
   for(let i=0;i<=N;i++){const q=f(i/N);if(q<b){b=q;bi=i/N}}let h=.5/N;for(let i=0;i<5;i++){const l=f(Math.max(0,bi-h)),r=f(Math.min(1,bi+h));if(l<b){b=l;bi=Math.max(0,bi-h)}if(r<b){b=r;bi=Math.min(1,bi+h)}h/=2}
   return lerp(d0,b,mixin)}})();
 const ft=Math.min(1,z_*1.15),B=[{x:C[0],y:C[1],z:C[2],rx:w*1.012,ry,rz:w*.99*dp,c:0,md:s.slice(3,12).map(v=>v*z_),un,lx:Math.abs(s[0])*1.3+Math.abs(w_)*1.3+1e-6,lz:Math.abs(s[1])*1.3+Math.abs(w_)*1.5,df},{x:bx,y:gy+.03,z:bz,rx:w*1.05,ry:.17*ft,rz:w*1.05*dp,c:0}];
 if(D.lobes)B.push(...D.lobes(t,{x:bx,y:gy,z:bz,w}));
 return {s,F,C,r:[w,ry,w*dp],to,un,B}}
const field=t=>{const s=DAY.jelly(t);return {s,drop:where(t),land:where(t),q:-1,dir:[-1,0],wake:0,press:there(t)?cl(.20+.5*(REST-s[2]),.08,.40)*s[13]:0,ph:0}};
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
// a round letter: how wide, how high, how thick at the side and at the top. The same as the one on the card
const TUBE=[...Array(14)].map((_,i)=>{const a=i/14*2*Math.PI,c=Math.cos(a),s=Math.sin(a);return [Math.sign(c)*Math.pow(Math.abs(c),.5),Math.sign(s)*Math.pow(Math.abs(s),.7)]}),letter=([w,h,sw,st])=>TUBE.map(([c])=>[...Array(56)].map((_,j)=>{const b=j/56*2*Math.PI;return [Math.cos(b)*(w/2-sw/2+c*sw/2),Math.sin(b)*(h/2-st/2+c*st/2)]})),O=[.60,.62,.16,.135];
const ringIdx=(M,N)=>{const I=[];for(let i=0;i<M;i++)for(let j=0;j<N;j++){const a=i*N+j,b=i*N+(j+1)%N,c=((i+1)%M)*N+j,d=((i+1)%M)*N+(j+1)%N;I.push(a,d,b,a,c,d)}return I};
function eyeMesh(E,t){const Z=E.out||(E.out=E.o?letter(E.o):flat(E.w,E.h,E.cut)),N=Z.length,P=new Float32Array((E.o?14*56:N*RINGS.length)*3),a=t-E.t;
 // pop: it is there at once, too big, and settles
 const z=a<0?0:1-Math.exp(-a*13)*Math.cos(a*31),q=E.life?lifeAt(E,Math.max(t,E.t)):place(E,Math.max(t,E.t)),th=lerp(.034,.078,q.loose)*Math.min(1,z);let at;
 if(q.free){const M=new THREE.Matrix4().compose(new THREE.Vector3(...q.p),q.Q,new THREE.Vector3(1,1,1)),V=new THREE.Vector3();at=(x,y,h)=>{V.set(x,y,h).applyMatrix4(M);return [V.x,V.y,V.z]}}
 else{const o=body(t),p=skin(o,q.n),g=grad(o,p),[r,u]=frame(g,q.ti),memo={};at=(x,y,h,key)=>{const m=memo[key]||(memo[key]=(()=>{const s=press(o,add(add(p,r,x),u,y),g);return [s,grad(o,s)]})());return add(m[0],m[1],h)}}
 if(E.o){Z.forEach((R,i)=>R.forEach(([x,y],j)=>P.set(at(x*z,y*z,TUBE[i][1]*th*.75,i+'_'+j),(i*56+j)*3)));return P}
 RINGS.forEach(([c,s],i)=>{for(let j=0;j<N;j++){const v=at(Z[j][0]*c*z,Z[j][1]*c*z,s*th,c.toFixed(4)+'_'+j);P.set(v,(i*N+j)*3)}});return P}
const eyeIdx=N=>{const I=[];for(let i=0;i<RINGS.length-1;i++)for(let j=0;j<N;j++){const a=i*N+j,b=i*N+(j+1)%N;I.push(a,b,b+N,a,b+N,a+N)}return I};
// [when, how long, where to, how]. in: starts slowly, like sliding. catch: too far and back
const EASE={in:k=>k*k,in3:k=>k*k*k,io:ss,catch:k=>1+2.9*Math.pow(k-1,3)+1.9*Math.pow(k-1,2)},track=(v0,L)=>t=>{let v=v0;for(const [a,d,b,e] of L){if(t<=a)break;v=lerp(v,b,EASE[e||'io'](cl((t-a)/d)))}return v};
/* E.life: on:{t,a,e,ti} on the skin from t on (a: how far to the side, e: how high, ti: how tilted),
   off:{t,hit,to,yaw,hop} lets go at t and touches the card at hit */
const onSkin=(s,t)=>{const a=s.a(t),e=s.e(t);return {n:[Math.sin(a)*Math.cos(e),Math.sin(e),Math.cos(a)*Math.cos(e)],ti:s.ti(t),loose:0}};
function lifeAt(E,t){let i=0;E.life.forEach((s,k)=>{if(t>=s.t)i=k});const s=E.life[i];if(s.on)return onSkin(s,t);
 if(!s.f){const q=onSkin(E.life[i-1],s.t),o=body(s.t),p=skin(o,q.n),g=grad(o,p),[r,u]=frame(g,q.ti),y1=.085,T=s.hit-s.t,p0=add(p,g,.02),c=Math.cos(s.yaw),z=Math.sin(s.yaw);s.f={t:s.t,T,p:p0,v:[0,(y1-p0[1])/T+G*T/2,0],q:quat(r,u,g),q1:quat([c,0,-z],[-z,0,-c],[0,1,0]),y1,to:s.to}}
 return place({free:s.f,hop:s.hop,L:[]},t)}
const eyePart=E=>({m:E.o?'white':'ink',at:t=>t>=E.t?{p:eyeMesh(E,t),i:E.ix||(E.ix=E.o?ringIdx(14,56):eyeIdx(E.out.length))}:null});
/* ---- the others. All three are the same: a grey block, very upright, with eyes that work.
   one(f): f(t) says where it stands (x,z), how it leans (rx forward, ry to the side), q: squashed, and for each eye where on the face,
   how far open, whether it is a letter already, and when that lets go ---- */
const BLOCK=(()=>{const H=[.76,1.62,.46],r=.40,V=[],I=[],M={},ax=h=>{const L=[];for(let i=6;i>=0;i--)L.push(-(h-r)-r*Math.tan(i/6*Math.PI/4));for(let i=1;i<6;i++)L.push((h-r)*(i/3-1));for(let i=0;i<=6;i++)L.push(h-r+r*Math.tan(i/6*Math.PI/4));return L},
  pt=q=>{const c=q.map((v,i)=>cl(v,-(H[i]-r),H[i]-r)),d=norm(add(q,c,-1)),p=add(c,d,r),k=p.map(v=>v.toFixed(4)).join();return M[k]??(M[k]=V.push(p)-1)};
 for(const a of[0,1,2])for(const s of[-1,1]){const b=(a+1)%3,c=(a+2)%3,U=ax(H[b]),W=ax(H[c]),g=U.map(u=>W.map(w=>{const q=[0,0,0];q[a]=s*H[a];q[b]=u;q[c]=w;return pt(q)}));for(let i=0;i<U.length-1;i++)for(let j=0;j<W.length-1;j++){const k=[g[i][j],g[i+1][j],g[i+1][j+1],g[i][j+1]];if(s<0)k.reverse();I.push(k[0],k[1],k[2],k[0],k[2],k[3])}}
 return {V,I,H}})();
const stands=f=>{const Q=new THREE.Vector3(),M=t=>{const k=f(t),m=new THREE.Matrix4().makeTranslation(X0+k.x,.03,k.z);m.multiply(new THREE.Matrix4().makeRotationFromEuler(new THREE.Euler(k.rx||0,k.ry||0,k.rz||0)));return [k,m,k.q||1]},put=(L,m)=>{const P=new Float32Array(L.length*3);L.forEach((v,i)=>{Q.set(...v).applyMatrix4(m);P.set([Q.x,Q.y,Q.z],i*3)});return P};
 const B=flat(.28,.66,0),BI=eyeIdx(B.length),R=letter(O),RI=ringIdx(14,56);
 return [{m:'grey',at:t=>{const [k,m,q]=M(t);return {p:put(BLOCK.V.map(([x,y,z])=>[x/Math.sqrt(q),(y+BLOCK.H[1])*q,z/Math.sqrt(q)]),m),i:BLOCK.I}}},
  ...[0,1].map(j=>({m:'glow',at:t=>{const [k,m,q]=M(t),e=k.eyes[j],zf=BLOCK.H[2]/Math.sqrt(q)+.012,L=[];let y=e.y,mm=m;
   // a letter that fell lies on its back
   if(e.lies!==undefined){const u=e.lies,w=Math.exp(-u.a*9),Y=u.k<1?lerp(u.y0,.085,u.k*u.k):.085+(u.a<.16?1.35*u.a-G/2*u.a*u.a:0);mm=new THREE.Matrix4().compose(new THREE.Vector3(X0+k.x+e.x,Math.max(.085,Y),lerp(k.z+zf,k.z+zf+.62,Math.min(1,u.k))),new THREE.Quaternion().setFromEuler(new THREE.Euler(-Math.PI/2*Math.pow(Math.min(1,u.k),1.3)+(u.k>=1?.22*w*Math.sin(u.a*30):0),0,.2*u.k)),new THREE.Vector3(1,1,1))}
   const dx=e.lies!==undefined?0:e.x,dy=e.lies!==undefined?0:y*q,z0=e.lies!==undefined?0:zf;
   if(e.o)R.forEach((r,i)=>r.forEach(([x,v])=>L.push([dx+x,dy+v*e.open,z0+TUBE[i][1]*.045])));else RINGS.forEach(([c,s])=>B.forEach(([x,v])=>L.push([dx+x*c,dy+v*c*e.open,z0+s*.045])));return {p:put(L,mm),i:e.o?RI:BI}}}))]};
// a small drop. p: where it touches, r: how big, q: stretched (over 1) or squashed, g: sits (1) or flies (0), l: leans
const NB=24,NA=16,kidIdx=(()=>{const I=[];for(let i=0;i<NA;i++)for(let j=0;j<NB;j++){const a=i*NB+j,b=i*NB+(j+1)%NB;I.push(a,b,b+NB,a,b+NB,a+NB)}return I})();
const kid=f=>({m:'gel',at:t=>{const k=f(t);if(!k)return null;const P=new Float32Array((NA+1)*NB*3),q=Math.max(.3,k.q??1),g=k.g??1,ry=k.r*q,rx=k.r/Math.sqrt(q),lo=lerp(1,.42,g),l=k.l||[0,0];for(let i=0;i<=NA;i++){const a=Math.PI*i/NA,y=Math.cos(a),s=Math.sin(a)*(1+.07*g*(y<0?1:0));for(let j=0;j<NB;j++){const b=2*Math.PI*j/NB,Y=(y<0?y*lo:y)*ry+ry*lo,u=Y/(ry*(1+lo));P.set([k.p[0]+Math.cos(b)*s*rx+l[0]*u*u*k.r,k.p[1]+Y,k.p[2]+Math.sin(b)*s*rx+l[1]*u*u*k.r],(i*NB+j)*3)}}return {p:P,i:kidIdx}}});
const ball=(m,f)=>({m,at:t=>{const k=f(t);if(!k)return null;const A=20,B=32,P=new Float32Array((A+1)*B*3),I=[];for(let i=0;i<=A;i++)for(let j=0;j<B;j++){const a=Math.PI*i/A,b=2*Math.PI*j/B;P.set([k.p[0]+Math.sin(a)*Math.cos(b)*k.r,k.p[1]+Math.cos(a)*k.r*(k.q||1),k.p[2]+Math.sin(a)*Math.sin(b)*k.r],(i*B+j)*3);if(i<A){const u=i*B+j,v=i*B+(j+1)%B;I.push(u,v,v+B,u,v+B,u+B)}}return {p:P,i:I}}});
// jumps: n of them from one place to another. Each one is a push, a flight and a landing
const hop=(t,a,d,A,B,n,hi)=>{const u=cl((t-a)/d),k=Math.min(n-1e-6,u*n),f=k-Math.floor(k),s=Math.sin(Math.PI*f),e=(Math.floor(k)+f)/n,o=u>=1?1:e;return {p:[lerp(A[0],B[0],o),lerp(A[1],B[1],o)+(u>=1?0:hi*s),lerp(A[2],B[2],o)],q:u>=1?1:lerp(.74,1.16,Math.pow(s,.6)),g:u>=1?1:1-Math.min(1,s*2),l:u>=1?[0,0]:[(B[0]-A[0])/Math.hypot(B[0]-A[0],B[2]-A[2],.01)*.45*s,(B[2]-A[2])/Math.hypot(B[0]-A[0],B[2]-A[2],.01)*.45*s]}};
// what is left of a landing
const ringing=(t,a,k=.34)=>t<a?0:-k*Math.exp(-(t-a)*9)*Math.cos((t-a)*27);
const MM={},look3=m=>MM[m]||(MM[m]=m==='ink'?new THREE.MeshPhysicalMaterial({color:0x08080f,roughness:.14,clearcoat:1,clearcoatRoughness:.03,side:2}):m==='white'?new THREE.MeshPhysicalMaterial({color:0xefece2,roughness:.3,emissive:0x8a877e,side:2}):m==='glow'?new THREE.MeshBasicMaterial({color:0xf6f3ea,side:2}):m==='grey'?new THREE.MeshPhysicalMaterial({color:0x77777c,roughness:.42,emissive:0x0c0c0e,side:2}):m==='bubble'?new THREE.MeshPhysicalMaterial({color:0xb9befa,roughness:.04,clearcoat:1,transparent:true,opacity:.42,side:2,depthWrite:false}):new THREE.MeshPhysicalMaterial({color:0x8E95E1,roughness:.12,clearcoat:1,clearcoatRoughness:.03,emissive:0x2a2e55,side:2}));

/* ---- the cards. Each has a face, and a list of when it turns over: [when, how long, new face, colour] ---- */
const turnK=s=>{const k=Math.pow(cl(s),1.45);return k<=0?0:k>=1?1:k<.5?.5*Math.pow(k*2,1/1.5):.5+.5*Math.pow((k-.5)*2,1/1.7)};
const turning=D=>(c,r,t)=>{let now=D.face(c,r);for(const [a,d,f,k] of D.turn&&D.turn(c,r)||[]){if(t<a)break;if(t<a+d)return [now[0],f,turnK((t-a)/d),now[1]||0,k||0];now=[f,k]}return [now[0],now[0],0,now[1]||0,now[1]||0]};
// where the same start puts the card in front, and the title it turns to. SLAP is when it is down
const SLAP=.72,title=(c,r,w)=>c===C0&&r===1?[[.44,.28,w]]:0;
const CAM=o=>({el:.44,az:0,S:9.6,T:[X0,.15,0],f:24,pool:[X0,0,14],foc:[X0,.9,1.4],...o});
// every day begins like this: it sits, the card turns, it flinches, it reads
const H0=[[0,REST],[.44,.985,.1],[.72,.96,.1],[1.02,REST,.15]],Z0=[[0,0],[.46,-.16,.12],[.74,.24,.16],[1.04,0,.14]],SLAPPED={t:SLAP,h:-1.0,m:[0,.5,.9]};
// the belt goes one card on: starts hard, stops hard
const steps=(L)=>t=>{let s=0;for(const [a,d,w] of L){const u=cl((t-a)/d);s+=w*(u<1?ss(u):1)}return s};
const PROUD=(a)=>[[a,.84,.16],[a+.22,1.17,.08]];

/* ---- the days ---- */
const SET={
 // eyes. Everybody has them now
 1:W=>({len:7.75,face:()=>[W.eyes],turn:(c,r)=>title(c,r,W.d1),jolt:[[SLAP,.075]],
  h:wish([[0,REST],[.44,.985,.1],[.72,.96,.1],[1.06,.89,.10],[1.18,.99,.04],[1.66,.91,.10],[1.79,.99,.04],[2.08,.84,.16],[2.30,1.17,.08],[3.42,1.10,.25],[4.30,.985,.5],[5.66,.95,.3]]),
  x:wish([[0,0],[1.20,.05,.1],[1.85,0,.1],[3.50,.66,.16],[4.10,.80,.5],[4.98,0,.16],[5.66,.25,.3]]),
  z:wish([[0,0],[.46,-.16,.12],[.74,.24,.16],[1.04,0,.12],[2.08,.16,.16],[2.30,-.20,.08],[3.30,0,.3],[5.66,.20,.3]]),
  bow:wish([[0,0],[5.60,1,.34]]),
  hits:[SLAPPED,{t:1.168,h:.7,x:.75,z:-.75,m:[.8,.3,1.2]},{t:1.752,h:.7,x:-.75,z:-.75,m:[-.8,.3,1.2]}],
  eyes:[{t:1.168,w:.29,h:.70,cut:.16,at:[-.325,.44,.88],tilt:.27,slip:wish([[0,0],[3.20,1.5,.05],[3.33,.12,.09],[3.58,.55,.25],[4.05,1.15,.40]]),drag:14,turn:.20,off:.80,to:[.46,2.86],yaw:.16},
        {t:1.752,w:.29,h:.545,cut:-.16,at:[.325,.40,.88],tilt:-.10,slip:wish([[0,0],[3.84,.62,.18],[4.20,1.10,.40]]),drag:14,turn:-.22,off:.80,to:[1.44,2.78],yaw:-.22,hop:1.25}],cam:CAM()}),

 // eyes, the long one: fifteen seconds to music. b is the beat, everything that happens happens on it
 eyes:W=>{const b=.584,K=k=>1.334+b*k,OFF=1.56,SL=K(-1),CL=K(12),on=(t,a,e,ti)=>({on:1,t,a,e,ti});
  // it gets every eye back with a jerk: [when, which one (-1 left, 1 right, 0 both)]
  const SAVE=[[K(6),-1],[K(7),1],[K(8),-1],[K(8.5),1],[K(9),-1],[K(10),0]],fell=K(13),fell2=K(13.5);
  return {len:15.0,face:()=>[W.eyes],turn:(c,r)=>c===C0&&r===1?[[SL-.28,.28,W.d1]]:c===C0&&r===-1?[[CL-.30,.30,W.blink]]:0,jolt:[[SL,.075],[CL,.10],[fell,.012],[fell2,.012]],at:()=>[OFF,0],
  h:wish([[0,REST],[SL-.28,.985,.1],[SL,.96,.1],[SL+.3,REST,.12],[K(0)-.11,.89,.10],[K(0)+.01,.99,.04],[K(1)-.10,.91,.10],[K(1)+.03,.99,.04],[K(2)-.24,.84,.16],[K(2),1.17,.08],[K(4),1.10,.3],[K(5),1.04,.3],
   ...SAVE.flatMap(([t,w])=>[[t-.13,w?.95:.86,.10],[t,w?1.08:1.13,.07]]),[K(10)+.2,1.05,.15],[CL,.99,.05],[fell+.02,1.0,.1],[fell2+.1,.95,.25],[K(14.2),.95,.3],[K(16.9),1.0,.25],[K(18)-.02,.82,.20],[K(18.5),1.22,.08],[K(20),1.17,.4],[K(21.5)+.05,1.05,.25],[K(22)+.1,.97,.35]]),
  x:wish([[0,0],[K(0),.05,.1],[K(1)+.05,0,.1],[K(4)+.12,-.12,.3],[K(5),-.34,.3],[K(6)-.02,.44,.10],[K(6)+.3,.28,.2],[K(7)-.02,-.46,.10],[K(7.5),-.28,.15],[K(8)-.02,.46,.10],[K(8.5)-.02,-.46,.10],[K(9)-.02,.46,.10],[K(9.5),.1,.2],[K(10)-.02,0,.08],[K(13.55),-.22,.2],[K(14),.20,.24],[K(14.3),0,.2],[K(17.2),0,.1],[K(19.2),-.07,.3],[K(20),.05,.4],[K(20.7),0,.3]]),
  z:wish([[0,0],[SL-.26,-.16,.12],[SL+.02,.24,.16],[SL+.32,0,.12],[K(2)-.24,.16,.16],[K(2),-.20,.08],[K(3.6),0,.3],[CL-.02,.0,.1],[CL+.02,.20,.08],[fell,.05,.2],[K(18)-.02,.16,.16],[K(18.5),-.24,.08],[K(20.5),0,.4],[K(21.5),.30,.25]]),
  bow:wish([[0,0],[K(14.45),1,.36],[K(16.55),0,.42]]),bowTo:t=>[track(-.62,[[K(15.1),.34,.72,'io'],[K(15.75),.26,.10,'io'],[K(16.15),.20,.50,'io']])(t),1.50],
  hits:[{t:SL,h:-1.0,m:[0,.5,.9]},{t:K(0),h:.7,x:.75,z:-.75,m:[.8,.3,1.2]},{t:K(1),h:.7,x:-.75,z:-.75,m:[-.8,.3,1.2]},...SAVE.map(([t,w])=>({t,h:w?1.1:1.6,x:-w*1.5,m:[-w*.9,.5,.7]})),{t:CL+.01,h:1.0,m:[.2,.9,1.1]},{t:K(21.5),h:.25,m:[0,.2,.3]}],
  eyes:(()=>{const A=.354,E=.440,lost=(t,d,e)=>[t,d,e,'in'],back=t=>[t-.03,.20,E,'catch'];return [
   {t:K(0),w:.29,h:.70,cut:.16,life:[on(K(0),track(-A,[[K(4),1.05,-.47],[K(6)-.03,.2,-A,'catch'],[CL+.06,.40,-.42]]),
      track(E,[[K(4),K(6)-K(4)-.05,.00,'in'],back(K(6)),[K(7)+.06,K(8)-K(7)-.10,.02,'in'],back(K(8)),[K(8)+.20,K(9)-K(8)-.24,.05,'in'],back(K(9)),[K(9)+.18,K(10)-K(9)-.22,.10,'in'],back(K(10)),[CL+.05,.34,-.13,'in']]),
      track(.27,[[K(4),1.1,-.12],[K(6)-.03,.2,.27,'catch'],[K(7)+.06,.48,-.05,'in'],[K(8)-.03,.2,.22,'catch'],[CL+.05,.34,-.2]])),
     {t:fell-.19,hit:fell,to:[OFF-.50,2.50],yaw:.20},
     on(K(15.25),track(.10,[[K(20.2),.9,-.02]]),track(-.36,[[K(16.45),.50,.98],[K(20),K(21.5)-K(20)-.20,-.13,'in3']]),track(1.05,[[K(20.1),.75,.30]])),
     {t:K(21.5)-.19,hit:K(21.5),to:[OFF-.30,2.62],yaw:-.34,hop:1.2}]},
   {t:K(1),w:.29,h:.545,cut:-.16,life:[on(K(1),track(A+.03,[[K(7)-.45,.42,.50],[K(7)-.03,.2,A+.03,'catch'],[CL+.10,.5,.46]]),
      track(.405,[[K(6)+.08,K(7)-K(6)-.12,.02,'in'],[K(7)-.03,.20,.405,'catch'],[K(7.5)+.1,K(8.5)-K(7.5)-.14,.04,'in'],[K(8.5)-.03,.20,.405,'catch'],[K(8.5)+.2,K(10)-K(8.5)-.24,.06,'in'],[K(10)-.03,.20,.405,'catch'],[CL+.16,.50,-.13,'in']]),
      track(-.10,[[K(6)+.08,.46,.22,'in'],[K(7)-.03,.2,-.10,'catch'],[CL+.16,.5,.12]])),
     {t:fell2-.19,hit:fell2,to:[OFF+.52,2.44],yaw:-.24,hop:1.25},
     on(K(15.9),track(.52,[]),track(-.38,[[K(16.45),.46,.06]]),track(-.75,[]))]}]})(),
  cam:CAM({S:11.2,T:[X0+.60,.12,0],pool:[X0+.3,0,14],foc:[X0+OFF,.9,.7],dof:.5})}},
 // the same, with the others in it. Everybody has eyes, and it wants some too
 metoo:W=>{const b=.584,K=k=>1.334+b*k,OFF=.93,ZF=.35,CARD=K(4),on=(t,a,e,ti)=>({on:1,t,a,e,ti}),fell=K(11),fell2=K(11.5),TAKE=K(13.2),P3=K(20.25),P4=K(21.75),SWAP=K(18.5);
  const SAVE=[[K(7),-1],[K(8),1],[K(8.5),-1],[K(9),0]];
  // when they blink, and where they look: [to the side, down]. They do everything together, but for the one moment when they look at each other
  const BL=[K(-1.5),K(1.25),K(5.75),K(10.25),SWAP],open=t=>{let o=1;for(const a of BL){const q=t-a;if(q>-.05&&q<.13)o=Math.min(o,q<0?1+q/.05*.9:q<.05?.1:lerp(.1,1,(q-.05)/.08))}return Math.max(.1,o)};
  const other=(x,at,side)=>{const L=[[0,0],[K(-.5),1,.09],[K(2.6),.6,.09],[K(3.4),1,.09],[K(5.5),0,.09],[K(6.25),1,.09],[K(9.5),.0,.09],[K(10.75),1,.09],[K(17),0,.09],[K(20.45),1,.09],[K(21)-.03,0,.09]],dn=wish(L),
    sx=wish([[0,0],...(side?[[K(17),-side,.09],[K(17.95),0,.09]]:[[K(17),-1,.09],[K(17.5),1,.09],[K(17.95),0,.09]])]),q=t=>1+ringing(t,SWAP+.05,-.035)+ringing(t,P4,.03)+ringing(t,K(-.5),.012);
   return stands(t=>{const d=dn(t),s=sx(t),lk=at*d*.15+s*.17,ly=-.34*d;return {x,z:-3.15,rx:.10*d,ry:at*d*.10+s*.30,q:q(t),eyes:[-1,1].map(i=>{const o=t>=SWAP+.02,S0=K(20.95),T=P4-.13,e={x:i*(o?.34:.27)+lk,y:2.36+ly,open:open(t),o};
     if(i===1&&t>S0){const u=cl((t-S0)/(T-S0));e.y=lerp(2.36,.42,u*u*u);if(t>T)e.lies={k:(t-T)/(P4-T),a:Math.max(0,t-P4),y0:.42}}return e})}})};
  return {len:15.0,face:()=>[W.eyes],turn:(c,r)=>c===C0&&r===1?[[CARD-.30,.30,W.too],[TAKE,1e-6,W.met]]:0,jolt:[[CARD,.075],[fell,.012],[fell2,.012]],at:()=>[OFF,ZF],
  h:wish([[0,REST],[K(0)-.05,1.10,.16],[K(1),REST,.2],[K(1.5),.99,.1],[K(2)-.11,.87,.12],[K(2)+.01,.99,.04],[K(3)-.10,.89,.10],[K(3)+.03,.99,.04],[CARD-.30,.97,.1],[CARD,.95,.05],[K(4.5)-.20,.83,.14],[K(4.5),1.18,.08],[K(5.6),1.12,.2],
    [K(6),.80,.14],[K(6.35),1.05,.08],...SAVE.flatMap(([t,w])=>[[t-.13,w?.94:.85,.10],[t,w?1.08:1.13,.07]]),[K(9)+.2,1.05,.15],[fell+.02,1.0,.1],[fell2+.1,.95,.2],[K(14.1),1.0,.25],[K(14.75)-.02,.80,.16],[K(15),1.24,.08],[K(16.8),1.18,.4],[P3+.05,1.04,.2],[P3+.5,.98,.3]]),
  x:wish([[0,0],[K(0)-.05,-.34,.16],[K(.55),.10,.14],[K(1.1),0,.2],[K(2),.05,.1],[K(3)+.05,0,.1],[K(6.4),-.30,.25],[K(7)-.02,.44,.10],[K(7)+.25,-.30,.2],[K(8)-.02,-.46,.10],[K(8.25),.1,.1],[K(8.5)-.02,.46,.10],[K(8.8),.1,.1],[K(9)-.02,0,.08],[K(11.55),-.2,.12],[K(11.8),.16,.12],[K(12),0,.2],[K(15.7),-.08,.25],[K(16.4),.07,.3],[K(17),0,.3],[P3+.1,-.10,.25]]),
  z:wish([[0,0],[K(0)-.05,-.62,.16],[K(1.1),.06,.2],[CARD-.28,-.16,.12],[CARD+.02,.20,.12],[K(4.5)-.2,.16,.1],[K(4.5),-.22,.08],[K(6),.14,.12],[K(6.4),0,.1],[fell,.10,.2],[K(14.7)-.02,.16,.14],[K(15),-.26,.08],[K(17),-.08,.4],[P3,.26,.2]]),
  bow:wish([[0,0],[K(11.9),1,.36],[K(13.85),0,.42]]),bowTo:t=>[track(-.50,[[K(12.45),.34,.44,'io'],[K(13.15),-.24,.34,'io']])(t),2.45],
  hits:[{t:K(2),h:.7,x:.75,z:-.75,m:[.8,.3,1.2]},{t:K(3),h:.7,x:-.75,z:-.75,m:[-.8,.3,1.2]},{t:CARD,h:.9,m:[0,.5,.9]},...SAVE.map(([t,w])=>({t,h:w?1.1:1.6,x:-w*1.5,m:[-w*.9,.5,.7]})),{t:P3,h:.25,m:[0,.2,.3]}],
  eyes:(()=>{const A=.354,E=.440,back=t=>[t-.03,.20,E,'catch'],UP=K(13.95);return [
   {t:K(2),w:.29,h:.70,cut:.16,life:[on(K(2),track(-A,[[K(6.3),.38,-.47],[K(7)-.03,.2,-A,'catch'],[K(10.35),.34,-.42]]),
      track(E,[[K(6.1),K(7)-K(6.1)-.05,.00,'in'],back(K(7)),[K(8)+.03,K(8.5)-K(8)-.08,.06,'in'],back(K(8.5)),[K(8.5)+.18,K(9)-K(8.5)-.22,.16,'in'],back(K(9)),[K(10.35),.26,-.13,'in']]),
      track(.27,[[K(6.3),.38,-.12],[K(7)-.03,.2,.27,'catch'],[K(10.35),.26,-.2]])),{t:fell-.19,hit:fell,to:[OFF-.62,3.62],yaw:.20}]},
   {t:K(3),w:.29,h:.545,cut:-.16,life:[on(K(3),track(A+.03,[[K(7.3),.35,.50],[K(8)-.03,.2,A+.03,'catch'],[K(10.55),.5,.46]]),
      track(E-.03,[[K(7)+.06,K(8)-K(7)-.10,.00,'in'],back(K(8)),[K(8)+.2,K(9)-K(8)-.24,.10,'in'],back(K(9)),[K(10.4),fell2-.19-K(10.4),-.13,'in']]),
      track(-.10,[[K(10.5),.4,.18]])),{t:fell2-.19,hit:fell2,to:[OFF+.42,3.70],yaw:-.30,hop:1.2}]},
   // the letters. One sits well
   {t:K(13.0),o:O,life:[on(K(13.0),track(-.30,[[UP,.5,-.33]]),track(-.50,[[UP-.06,.50,.50]]),track(.5,[[UP,.5,.10]]))]},
   {t:K(13.0),o:O,life:[on(K(13.0),track(.34,[[UP,.5,.40],[K(19.3),P3-.19-K(19.3),.36]]),track(-.50,[[UP-.02,.46,.27],[K(19.1),P3-.19-K(19.1),-.13,'in3']]),track(-.7,[[UP,.5,-.34],[K(19.3),.4,-.1]])),{t:P3-.19,hit:P3,to:[1.27,2.58],yaw:-.22,hop:1.2}]}]})(),
  parts:[...other(-1.66,.9,-1),...other(.35,.25,0),...other(2.36,-.9,1)],
  cam:CAM({S:11.2,T:[X0+.35,.95,0],pool:[X0+.3,0,14],foc:[X0+OFF,.9,1.0],dof:.5})}},


 // agents. Nine of them, out of itself. They are gone before they did anything
 2:W=>{const P=1.80,R=.205,row=i=>[X0+(i-4)*.475,.02,1.98],burst=[...Array(9)].map((_,i)=>{const a=[-.9,.55,-.35,.95,0,-.75,.4,-.55,.8][i];return {from:[X0+a*.8,1.5+.5*Math.cos(a*2),.9],land:[row(i)[0]+.16*(hash(i,3)-.5),.02,1.98+.34*(hash(i,7)-.5)],T:.34+.11*hash(i,9)}}),
   // where each one runs: [when, x, z, jumps, how long]
   run=[[3.16,-4.6,.5,7,.84],[3.10,-3.4,-3.6,8,1.0],[3.19,-.5,3.05,4,.44],[3.13,-4.2,3.6,7,.95],[3.22,4.4,3.3,9,1.05],[3.11,2.6,-4.9,9,1.15],[3.17,5.2,1.0,8,.9],[3.10,3.7,-2.7,7,.85],[3.20,4.2,2.4,6,.72]];
  return {len:7.5,face:()=>[W.agents],turn:(c,r)=>title(c,r,W.d2),jolt:[[SLAP,.075],[P,.03]],
  h:wish([...H0,[1.25,1.06,.45],[1.74,.86,.05],[1.80,REST,.04],[4.35,1.04,.2],[6.55,.90,.5]]),
  x:wish([[0,0],[4.60,-.62,.20],[5.55,.62,.24],[6.45,0,.3]]),z:wish([...Z0,[3.15,.18,.2],[4.5,.30,.2],[6.45,.05,.4]]),
  size:wish([[0,1],[1.20,1.17,.5],[1.80,.66,.02]]),hits:[SLAPPED,{t:1.80,h:1.6,m:[.6,1.6,1.4]}],
  parts:burst.map((b,i)=>kid(t=>{if(t<P)return null;const q=t-P,at=row(i);if(q<b.T){const u=q/b.T,v=(b.land[1]-b.from[1]+.5*G*b.T*b.T)/b.T;return {p:[lerp(b.from[0],b.land[0],u),b.from[1]+v*q-G*q*q/2,lerp(b.from[2],b.land[2],u)],r:R*Math.min(1,.5+q*9),q:1.12,g:0}}
    const L=P+b.T;
    // and then all together into line
    if(t<2.42)return {p:b.land,r:R,q:1+ringing(t,L)};if(t<2.60)return {...hop(t,2.42,.18,b.land,at,1,.20),r:R};
    const [a,x,z,n,T]=run[i];if(t<a)return {p:at,r:R,q:(1+ringing(t,2.60,.26))*(1-.30*sm(t,a-.12,a))};const to=[X0+x,.02,z];
    if(i!==2)return t<a+T?{...hop(t,a,T,at,to,n,.24),r:R}:null;
    // one doesn't look where it is going
    const e=[X0-.62,.02,4.15];if(t<a+T)return {...hop(t,a,T,at,e,n,.22),r:R};const w=t-a-T;return w<1.1?{p:[e[0]-.25*w,.02+2.6*w-G*w*w/2,e[2]+2.1*w],r:R,q:1.14,g:0}:null})),cam:CAM()}},

 // thinking. It sinks into it
 3:W=>{const SAC=[[0,0],[4.50,.20,.30],[4.95,.66,.55],[5.60,.30,.42],[6.06,.80,.40]],B=wish(SAC),PO=6.5,n=norm([.50,.74,.46]);const mouth=t=>{const o=body(t);return skin(o,n)};
  return {len:7.9,min:.3,face:()=>[W.thinking],turn:(c,r)=>title(c,r,W.d3)||(c===C0&&r===-1?[[3.0,.28,W.still]]:0),jolt:[[SLAP,.075],[3.28,.05]],
  h:wish([...H0,[1.24,.90,.35],[1.95,.74,.5],[2.75,.60,.5],[3.45,.42,.7],[4.95,.385,.5],[5.60,.42,.4],[6.06,.385,.4],[6.70,.42,.5],[7.3,.395,.5]]),
  x:wish([[0,0],[1.24,-.12,.3],[1.9,.10,.4],[2.7,0,.4]]),z:wish([...Z0,[1.3,.06,.3]]),size:wish([[0,1],[2.0,.93,1.2]]),deep:t=>lerp(1,.80,sm(t,1.6,3.8)),
  hits:[SLAPPED,{t:3.28,h:-.25,m:[0,.25,.3]},{t:PO,h:-.35,m:[.3,.5,.9]}],
  parts:[ball('bubble',t=>{if(t<4.5||t>=PO)return null;const r=Math.max(.01,B(t)*(1+.02*Math.sin(t*19))),m=mouth(t);return {p:add(m,n,r*.90),r,q:1+.03*Math.sin(t*13)}}),
   ...[...Array(7)].map((_,i)=>kid(t=>{const q=t-PO;if(q<0||q>.34)return null;const m=mouth(PO),c=add(m,n,.72),a=i*.9+.3,v=[Math.cos(a)*2.3,Math.sin(a)*2.0+1.2,1.1*Math.sin(a*2)],y=c[1]+.66*Math.sin(a)+v[1]*q-G*q*q/2;return y<.05?null:{p:[c[0]+.66*Math.cos(a)+v[0]*q,y,c[2]+v[2]*q],r:.045*(1-q*1.6),q:1,g:0}}))],cam:CAM({foc:[X0,.7,.1]})}},

 // slides. It does them too. In its way
 4:W=>{const go=t=>{const u=Math.max(0,t-1.55);return 5.6*Math.pow(Math.min(1.25,u/2.62),1.55)+.020*Math.sin(u*46)*sm(t,1.55,1.9)};
  return {len:7.4,face:()=>[W.slides],turn:(c,r)=>title(c,r,W.d4)||(c===C0&&r===0?[[5.80,.28,W.next]]:0),jolt:[[SLAP,.075],[5.06,.035],[6.08,.06]],at:t=>[go(t),0],there:t=>go(t)<6.3,
  h:wish([...H0,[1.34,.93,.15],[2.2,.97,.5]]),x:wish([[0,0],[1.36,.78,.24],[2.4,.60,.8]]),z:wish([...Z0]),hits:[SLAPPED],cam:CAM()}},

 // being helpful. You're right. You're right. You're right
 5:W=>{const S1=1.30,S2=3.60,D=.62,OFF=1.52,belt=steps([[S1,D,PX],[S2,D,PX]]);
  const clack=(c,r)=>{const o=w=>w+.035*hash(c*3+r,7);return r===0?[]:[[o(2.05),.26,W.right],[o(4.25),.26,W.right]]};
  return {len:7.6,belt,face:(c,r)=>r===1&&c===C0+1?[W.is5,4]:r===1&&c===C0+2?[W.is6,5]:r===0?[W.blank]:[W.happy],turn:(c,r)=>title(c,r,W.d5)||(r===1&&(c===C0+1||c===C0+2)?0:clack(c,r)),jolt:[[SLAP,.075],[S1+D,.05],[2.33,.10],[S2+D,.05],[4.53,.10]],
  at:t=>[OFF-.34*sm(t,S1+.04,S1+.34)*(1-sm(t,S1+D,S1+D+.3))-.34*sm(t,S2+.04,S2+.34)*(1-sm(t,S2+D,S2+D+.3)),0],
  h:wish([...H0,[2.10,1.03,.15],[2.6,REST,.3],[4.30,1.03,.15],[4.8,.94,.4]]),x:wish([[0,0],[S1+.02,-.34,.14],[S1+D,0,.12],[2.12,-.30,.2],[2.9,0,.4],[S2+.02,-.34,.14],[S2+D,0,.12],[4.32,-.30,.2],[5.0,0,.3]]),z:wish([...Z0,[1.98,.22,.2],[2.5,0,.3],[4.25,.22,.15],[4.9,0,.3],[5.4,.30,.9]]),
  bow:wish([[0,0],[5.40,.92,.95]]),bowTo:()=>[-.62,1.42],hits:[SLAPPED,{t:2.33,h:1.5,m:[.3,1,.8]},{t:4.53,h:1.5,m:[-.3,1,.8]}],cam:CAM({el:.56,S:11.1,T:[X0+.42,.10,0],pool:[X0+.3,0,14],foc:[X0+.3,.7,.3]})}},

 // 10x faster. It is quick about it
 6:W=>{const GO=2.20,BACK=4.75,T=2.05,belt=steps([[BACK,T,PX]]),run=wish([[0,0],[1.30,.24,.14],[1.62,.50,.14],[GO-.03,-10,.20]]);
  const pt=(u,a)=>[X0+lerp(1.95,-4.4,u),.10+.03*Math.sin(u*9),.15+.10*Math.sin(u*5)];
  const LB=[[1.75,.35,.62,.50],[-1.70,.62,.66,.44],[.55,1.30,.60,.52],[-.80,-1.22,.72,.46],[1.05,-1.10,.50,.42],[-.55,1.34,.46,.40],[-2.0,-.35,.44,.36]];
  return {len:8.0,min:.15,belt,face:()=>[W.fast],turn:(c,r)=>title(c,r,W.d6),jolt:[[SLAP,.075],[GO+.05,.05],[3.62,.04],[BACK+T,.035]],at:t=>t<4?[run(t),0]:[PX-belt(t),.12],there:t=>run(t)>-7||t>=BACK-.05,
  h:t=>t<4?hh6(t):.19,x:wish([[0,0],[1.28,.55,.16],[1.60,1.10,.18],[GO-.02,-1.2,.06],[2.6,0,.1]]),z:wish([...Z0]),size:t=>t<4?1:.64,deep:t=>t<4?1:.72,stiff:t=>t<4?1:6,
  lobes:(t,o)=>t<4?[]:LB.map(([x,z,a,b])=>({x:o.x+x,y:o.y+.04,z:o.z+z*.78,rx:a,ry:.15,rz:b*.9,c:0})),hits:[SLAPPED,{t:BACK+T,x:-.3,m:[1.2,.6,.3]}],
  // all that is left: one line, and the line follows it
  extra:t=>{const q=t-GO;if(q<.03||q>.62)return [];const e=ss(cl((q-.16)/.46)),P=[];for(let i=0;i<=14;i++){const u=lerp(e*.96,1,i/14),p=pt(u),w=(.40*Math.sin(Math.PI*Math.min(1,.10+(i/14)*1.1))+.10)*(1-.55*e);P.push([p[0],p[1],p[2],w])}return [{pts:P,fl:.36,c:0}]},cam:CAM()}},

 // followers. Every one of them is greeted
 7:W=>{const N=Math.min(60,W.followers),sp=Math.min(.415,4.3/Math.max(1,N-1)),R=Math.min(.172,sp*.43),RY=-.243,RZ=4.90,x=i=>X0+(i-(N-1)/2)*sp,K=Math.min(3,N),LV=K-1,NOD=[2.66,3.38,4.10].slice(0,K),UP=5.0,OUT=5.20;
  return {len:7.7,face:()=>[W.loved],turn:(c,r)=>c===C0&&r===1?[[.44,.28,W.d7],[1.20,.28,W.many],[5.86,.28,W.less]]:0,jolt:[[SLAP,.075],[1.48,.06],[6.14,.06]],
  h:wish([...H0,[1.95,1.05,.2],[2.5,1,.2],[4.75,1.03,.2],[6.2,.93,.5]]),x:wish([[0,0],[OUT,-.55,.35],[6.1,-.72,.5]]),z:wish([...Z0,[1.24,-.14,.1],[1.5,.20,.14],[OUT,.30,.3]]),
  bow:wish([[0,0],...NOD.flatMap(a=>[[a,.80,.20],[a+.34,.06,.20]]),[4.95,0,.1]]),bowTo:t=>{let i=0;NOD.forEach((a,k)=>{if(t>=a-.12)i=k});const a=i?NOD[i]-.12:0,f=i?x(i-1)-X0:0,h=x(i)-X0;return [cl((i?lerp(f,h,sm(t,a,a+.16)):h)*.62,-1.25,1.25),1.10]},
  hits:[SLAPPED,{t:1.48,h:-.8,m:[0,.5,.8]},{t:6.14,h:-.6,m:[0,.4,.6]}],
  parts:[...Array(N)].map((_,i)=>kid(t=>{const a=1.84+i*Math.min(.04,.44/N),T=.34,at=[x(i),RY,RZ];if(t<a)return null;if(t<a+T){const q=t-a,v=(1.5+G*T*T/2)/T;return {p:[at[0],RY-1.5+v*q-G*q*q/2,lerp(RZ+.55,RZ,q/T)],r:R,q:1.15,g:0}}
    let q=1+ringing(t,a+T,.30),l=[0,-.25];
    // it is happy about the greeting
    if(i<K){const b=NOD[i]+.24,o=hop(t,b,.24,at,at,1,.17);if(t>=b&&t<b+.24)return {...o,r:R};q+=ringing(t,b+.24,.24)}
    if(i===LV&&t>=UP){const A=[x(i)-.22,.02,3.72];if(t<OUT)return {p:at,r:R,q:lerp(q,1.42,sm(t,UP,UP+.13))-.62*sm(t,OUT-.06,OUT),l};if(t<OUT+.20)return {...hop(t,OUT,.20,at,A,1,.34),r:R};
      const d=(A[0]-X0+3.5),n=Math.max(2,Math.round(d/.52));return t<OUT+.20+n*.145?{...hop(t,OUT+.20,n*.145,A,[X0-3.5,.02,3.50],n,.17),r:R}:null}
    return {p:at,r:R,q,l}})),cam:CAM({S:10.2,T:[X0,0,0],foc:[X0,.5,2.4]})}},

 // winning. There are a lot of winners
 8:W=>{const own=(c,r)=>c===C0&&r===1;return {len:7.7,face:()=>[W.best],jolt:[[SLAP,.075],[1.56,.06],[2.04,.05],[2.54,.06],[3.66,.05],[4.30,.05],[5.06,.07]],
  turn:(c,r)=>own(c,r)?[[.44,.28,W.d8],[3.38,.28,W.blank],[4.02,.28,W.blank],[4.78,.28,W.part]]:c===C0&&r===0?0:c===C0&&r===-1?[[1.28,.28,W.also],[2.26,.28,W.stillme]]:c===C0+1&&r===0?0:[[1.76+.02*hash(c,r),.28,W.also]],
  at:()=>[1.52,0],h:wish([...H0,[3.06,1.05,.2],[3.70,.95,.12],[3.90,1.04,.14],[4.34,.90,.2],[5.10,1.0,.1],[5.36,.82,.16],[5.58,1.19,.08],[6.5,1.15,.4]]),
  x:wish([[0,0],[1.26,-.28,.12],[1.74,.24,.14],[2.22,-.28,.14],[2.8,0,.2],[3.06,-.30,.2],[3.72,0,.14],[3.92,-.34,.14],[4.36,0,.2],[4.82,-.20,.1],[5.3,0,.1]]),z:wish([...Z0,[1.26,-.30,.14],[2.75,0,.2],[3.06,.45,.2],[3.42,.1,.1],[3.72,.34,.12],[4.36,.05,.2],[4.84,-.1,.08],[5.08,.42,.12],[5.36,.16,.1],[5.58,-.22,.08]]),
  hits:[SLAPPED,{t:3.66,h:-.5,m:[0,.4,.5]},{t:4.30,h:-.5,m:[0,.4,.5]},{t:5.06,h:-.6,m:[0,.5,.7]}],cam:CAM({el:.56,S:11.1,T:[X0+.42,.10,0],pool:[X0+.3,0,14],foc:[X0+.3,.7,.3]})}},

 // a big launch. All that is missing is somebody who claps
 9:W=>{const DN=4.62,OFF=5.62,th=(()=>{const L=[];let a=.055,v=.05;while(a<Math.PI/2){L.push(a);v+=9.4*Math.sin(a)*DT;a+=v*DT}return t=>{const i=Math.round((t-DN)/DT)+L.length;return t>=DN?Math.PI/2-.055*Math.exp(-(t-DN)*11)*Math.abs(Math.sin((t-DN)*24)):i<=0?.055*Math.exp(0)*sm(t,DN-L.length*DT-.25,DN-L.length*DT):L[Math.min(L.length-1,i)]}})();
  return {len:6.9,face:()=>[W.launch],turn:(c,r)=>title(c,r,W.d9),stand:(c,r,t)=>{if(c!==C0||r!==-1)return null;const a=Math.PI/2-th(t);return a<.004?null:[W.launch,W.launch,.5,0,0,a,.42*Math.sin(a)]},jolt:[[SLAP,.075],[DN,.07]],
  h:wish([...H0,[1.24,.95,.06],[1.84,1.0,.05],[3.50,1.14,.5],[DN+.03,.97,.08],[5.0,1.0,.3]]),x:wish([[0,0],[3.50,.10,.5],[DN+.05,-.16,.12],[5.1,0,.3]]),z:wish([...Z0,[1.84,-.10,.1],[2.3,0,.3],[3.50,.12,.5],[DN+.05,-.1,.1]]),
  hits:[SLAPPED,{t:1.24,h:-.5,m:[0,.3,.4]},{t:1.82,h:.6,m:[0,.3,.6]},{t:DN+.02,h:.9,x:.5,m:[.5,.4,.8]}],
  // the lamp, the strip behind, the low one, the spot, the room
  light:t=>{const a=t<1.20?1:Math.exp(-(t-1.20)*26),s=t<1.80?0:t<OFF?1-.35*Math.exp(-(t-1.80)*18):Math.exp(-(t-OFF)*30);return [a,a,Math.max(a,.14),s,a+(1-a)*.25]},cam:CAM()}},

 // nothing. Nine times it copied the others. This is the first thing none of them does
 10:W=>{const belt=steps([[2.0,1.55,PX-.80]]),hx=wish([[0,0],[3.98,.26,.26],[4.44,.50,.28]]);
  return {len:9.9,belt,face:(c,r)=>r===1&&c===C0+1?[W.sleep,4]:[W.blank],turn:(c,r)=>c===C0&&r===1?[[.50,.62,W.d10]]:0,jolt:[[1.12,.018]],
  at:t=>[hx(t)-.10*sm(t,2.1,2.6)*(1-sm(t,3.4,3.9)),hx(t)*.62],h:wish([[0,.93],[3.94,.89,.12],[4.10,.95,.12],[4.42,.90,.12],[4.58,.94,.2]]),x:wish([[0,0],[2.05,-.16,.4],[3.45,0,.4],[3.98,.20,.25],[4.9,.26,.6]]),z:wish([[0,0],[1.0,.10,.4],[2.0,0,.4],[4.0,.16,.4]]),
  hits:[],light:()=>[.20,.16,.10,0,.8],cam:CAM({S:11.8,T:[X0+.50,-.10,0],foc:[X0,.8,1.7]})}}};
const hh6=wish([...H0,[1.28,.90,.12],[1.60,.80,.14],[2.0,.74,.16],[2.17,.96,.03]]);

window.DAYSET=k=>{const D=SET[k](window.WORDS);window.DAY={bx:t=>BX0+(D.belt?D.belt(t):0),field,blobs:t=>[...(there(t)?body(t).B:[]),...(D.extra?D.extra(t):[])],D};DAY.jelly=jelly(D);
 D.list=[...(D.eyes||[]).map(e=>eyePart(e.life?e:slide(e,D.len))),...(D.parts||[])];const fl=turning(D);window.FLIP=D.stand?(c,r,t,X)=>D.stand(c,r,t)||fl(c,r,t):fl;window.JOLT=D.jolt;window.HIDE=window.CARDS=window.ART=window.COL=undefined;CUT[20]={n:'day',t:0,d:D.len,v:()=>D.cam};
 const ms=D.list.map(e=>{const m=new THREE.Mesh(new THREE.BufferGeometry(),look3(e.m));m.castShadow=e.m!=='bubble';m.frustumCulled=false;S.add(m);return m}),spot=new THREE.SpotLight(0xfff2dc,0,60,.16,.5,0);spot.position.set(X0+1.0,15,5.5);spot.target.position.set(X0,.6,-.3);S.add(spot,spot.target);spot.castShadow=true;const k0=key.intensity,r0=rim.intensity,e0=S.environmentIntensity;
 DAY.after=t=>{if(D.light){const l=D.light(t);key.intensity=k0*l[0];rim.intensity=r0*l[1];S.environmentIntensity=e0*Math.max(.02,(l[0]+l[2])*.5);spot.intensity=4.2*l[3]}D.list.forEach((e,i)=>{const m=ms[i],s=e.at(t);m.visible=!!s;if(!s)return;m.geometry.setAttribute('position',new THREE.BufferAttribute(s.p,3));m.geometry.setIndex(Array.from(s.i));m.geometry.computeVertexNormals()})};
 return {len:D.len,frames:Math.round(D.len*24),eyes:(D.eyes||[]).map(e=>({off:e.free&&e.free.t,hit:e.free&&e.free.hit}))}};
// what the real render needs on top of what full() gives: the parts, the light, and how fast the skin and the parts move (for the open shutter)
window.more=f=>{const t=f/24+1e-5,H=1/96,D=DAY.D,n=ENG.count(),lv=new Float32Array(n*3),p=ENG.skin;
 if(n&&there(t)&&there(t+H)){const a=body(t),b=body(t+H),db=add(b.C,a.C,-1);db[1]=0;
  for(let i=0;i<n;i++){const q=[p[i*3],p[i*3+1],p[i*3+2]],f0=F_(a,q);if(Math.abs(f0)>.08)continue;const g=[0,1,2].map(k=>ENG.normal[i*3+k]),e=.01,s=cl((F_(a,add(q,g,e))-F_(a,add(q,g,-e)))/(2*e),.4,2),u=cl((f0-F_(b,add(q,db)))/s/H/24,-.5,.5);for(const k of[0,1,2])lv[i*3+k]=g[k]*u+db[k]/H/24}}
 const E=D.list.map(e=>{const s=e.at(t);if(!s)return null;const z=e.at(t+H),V=z?s.p.map((v,i)=>{const d=(z.p[i]-v)/H/24;return Math.abs(d)>1.5?0:d}):new Float32Array(s.p.length);return {m:e.m,p:b64(s.p),v:b64(V),i:b64(new Uint32Array(s.i))}}).filter(Boolean);return {lv:b64(lv),parts:E,light:D.light?D.light(t):null}}})();
