const PX=4.96,PZ=2.86,LO=r=>r<0?.34:r>0?-.33:0,H=Math.PI/2,BT=1.65004/4,mx=(a,b,k)=>a+(b-a)*k*k*(3-2*k),T=window.T,bx=t=>at(t).bx,cx=(c,r,t)=>(c+LO(r))*PX-bx(t);
const D=(el,az,S,f,y=.6,dx=0,pr=14)=>(k,t,F)=>({el,az,S,T:[F.drop[0]+dx,y,0],f,pool:[F.drop[0]+dx,0,pr],foc:[F.drop[0],.9,0]}),
 X=(x,el,az,S,f,y=.1,pr=14)=>(k,t,F)=>({el,az,S,T:[x,y,0],f,pool:[x,0,pr],foc:[x,y,0]});
// a card rides through the picture of a camera that (almost) stays where it is
const RIDE=(t0,b,r,g,el,a,z,i,o,y=-.15,f=26)=>{const d=b*BT,tm=t0+d/2,c0=Math.round((3.2*tm+45)/PX-LO(r)),xm=cx(c0,r,tm);
 return [t0,b,(k,t,F)=>{const x=xm+g*(cx(c0,r,t)-xm)-.45;return {el,az:0,S:a+(z-a)*k,T:[x,y,r*PZ],f,pool:[x,0,14],foc:[x,.1,r*PZ+.35]}},{cards:(c,q)=>c===c0&&q===r?i:(typeof o==='function'?o(c,q):o)}]};
// a card, and the drop comes by and touches it
const ASK=(c0,r,te,lead,b,g,el,a,z,w,y=.1,dx=-.2,f=28)=>{const t0=te-lead,tm=t0+b*BT/2,xm=cx(c0,r,tm);
 return [t0,b,(k,t,F)=>{const x=xm+g*(cx(c0,r,t)-xm)+dx;return {el,az:0,S:mx(a,z,k),T:[x,y,r*PZ-.3],f,pool:[x,0,14],foc:[x,.1,r*PZ+.2]}},{art:(c,q)=>c===c0&&q===r?w:0}]};
const cyc=(L,a=1,b=2)=>(c,r)=>L[(((c*a+(r+1)*b)%L.length)+L.length)%L.length];
const four=cyc([T.istrue,T.trust,T.really,T.pct]),news=cyc([T.new1,T.allnew,T.evennewer,T.newagain]),vote=cyc([T.best,T.also]);
// who is on the belt, once it has been touched
const all=[T.sleep,T.angry,T.salary,T.trip,T.song,T.five,T.k,T.pan,T.late,T.mom,T.plant,T.gift,T.again,T.eat,T.exam,T.nice,T.cat,T.pack],folk=all.map(q=>({[T.sleep]:T.cv,[T.eat]:T.rude,[T.k]:T.cat,[T.mom]:T.park,[T.pack]:T.plant})[q]||q).map((q,i)=>i===10?T.cv:i===16?T.rude:q),who=(L,no)=>(c,r)=>{const q=L[(((c+(r+1)*6)%18)+18)%18];return q===no?0:q};
const S1=CUT[1].v,S8=CUT[8].v,S9=CUT[9].v,t1_=CUT[1],t8_=CUT[8],t9_=CUT[9],XM=at(25.9).drop[0];
const KK=(t,a)=>Math.min(1,Math.max(0,(t-a)/.23)),K=(t,a,d)=>KK(t,a-.19),SNAP=(t,a,d=.17)=>{const u=Math.min(1,Math.max(0,(t-a)/d));return u>=1?1+.035*Math.exp(-(t-a-d)*16)*Math.sin((t-a-d)*34):1-Math.pow(1-u,2.6)};
const ONTO=(q,te)=>{const v=q[2];q[2]=(k,t,F)=>{const o=v(k,t,F),u=Math.min(1,Math.max(0,(t-(te-.83))/.80)),e=u*u*(3-2*u),dx=(F.drop[0]-o.T[0])*(1-e)*.86;o.T=[o.T[0]+dx,o.T[1]+.35*(1-e),o.T[2]*(.35+.65*e)];o.S*=1+.18*(1-e);o.pool=[o.pool[0]+dx,0,14];o.foc=[o.foc[0]+dx,.3,o.foc[2]];return o};return q};
window.NT={
 // dark. A lamp. The machine, standing still. Then it starts
 // dark. A lamp. The machine, and nothing on it. Then it starts
 intro:[9.0,11.6,(k,t,F)=>({el:.27,az:0,S:12.8,T:[38,-1.05,0],f:28,pool:[38,0,14],foc:[38,0,2]}),{warp:s=>{const a=2.45,j=Math.min(1,Math.max(0,(s-a)/.13)),q=Math.max(0,s-a-.62),d=.38;return .10*j*(2-j)+(q<d?q*q/(2*d):q-d/2)},hide:(c,r,t)=>!(r===0&&c===26)}],
 // the first one. And then one more, who says the same
 lonely:[6.0,12.2,(k,t,F)=>({el:.50,az:0,S:8.2,T:[39.2,-.15,.55],f:28,pool:[39.2,0,13],foc:[39.2,.1,.6]}),{hide:(c,r,t)=>{const c0=14;return c<c0||(c<c0+2&&r!==0)}}],
 crash:[8.6,4.6,(k,t,F)=>({el:.19,az:H,S:4.9,T:[30,.25,0],f:46,pool:[26,0,16],foc:[28,.1,0]}),{jolt:[[0,.42],[.42,.22],[.83,.18],[1.24,.18]]}],
 same:[7.4,8.4,X(45,.56,0,8.8,28,-.05),{flip:(c,r,t,X)=>{const s=t-7.4,x=(c+LO(r))*PX-3.2*7.4-45,h=[[0,0,0.610,T.same],[3.3,1,1.230,T.ustoo],[5.0,0,1.840,T.samehere],[1.7,-1,2.460,T.alsous]];for(const [a,q,w,k] of h)if(q===r&&Math.abs(x-3.9-a)<2.45)return [0,k,K(s,w-.03,.15)];return [0,0,0]}}],
 far:[8.0,4.2,(k,t,F)=>({el:.17,az:0,S:29,T:[62,-1.5,0],f:30,pool:[62,0,19],foc:[62,0,3],lit:1.5})],
 side:[9.6,4.2,(k,t,F)=>({el:.20,az:0,S:2.3,T:[45,-.10,3.6],f:30,pool:[45,0,14],foc:[45,-.2,4.1]})],
 ride:[20.0,4,(k,t,F)=>({el:1.06,az:0,S:8.8,T:[F.drop[0],.2,.15],f:28,pool:[F.drop[0],0,14],foc:[F.drop[0],.6,0]}),{flip:(c,r,t,X)=>{const d=X-at(t).drop[0],h=[[-5.0,0,20.02,T.hey],[5.0,0,20.43,T.psst],[3.3,1,20.85,T.here],[-3.3,-1,21.26,T.nohere]];for(const [x,q,w,k] of h)if(q===r&&Math.abs(d-x)<2.5)return [0,k,K(t,w,.16)];return [0,0,0]}}],
 way:[23.6400,16,(k,t,F)=>{const e=SNAP(t,28.545,.24),x=F.drop[0]+(4.0-F.drop[0])*e;return {el:.66-.10*e,az:0,S:8.4+2.8*e,T:[x,.25-.45*e,0],f:28,pool:[x,0,15],foc:[F.drop[0]+(3-F.drop[0])*e*.6,.5,.4]}},{flip:(c,r,t,X)=>t<26.695?[0,T.futR,KK(t,23.500+Math.abs(X-at(t).drop[0])*.012,.16)]:[T.futR,T.futL,K(t,26.895+Math.abs(X-at(t).drop[0])*.014,.24)]}],
 edge:[30.1850,7.2,(k,t,F)=>({el:.52,az:0,S:8.9,T:[2.1,-.55,0],f:28,pool:[2.6,0,15],foc:[2.6,.3,.5]}),{flip:(c,r,t,X)=>t<31.424?[T.futL,T.futD,KK(t,30.165+Math.max(0,X)*.020,.22)]:[T.futD,T.tough,K(t,31.634+Math.max(0,X)*.018,.20)]}],
 A:[4.5,8.4,(k,t,F)=>{const s=t-4.5,p=SNAP(s,1.410),q=SNAP(s,2.640),S=2.75+3.35*p+6.3*q,el=1.12-.14*p-.20*q,x=30*PX-bx(t);return {el,az:0,S,T:[x,0,0],f:24,pool:[x,0,15],foc:[x,-.5*Math.sin(el),-.5*Math.cos(el)]}}],
 lowfront:[7.9,2,(k,t,F)=>({el:.16,az:H,S:3.6,T:[30,.25,0],f:42,pool:[27,0,15],foc:[29,.1,0]})],
 words:RIDE(6.45,2,1,.35,.95,3.5,3.3,0,0,-.1),
 s1:[t1_.t+.2,6.3,(k,t,F)=>S1((t-t1_.t)/t1_.d,t,F)],
 t1:[10.4,4,(k,t,F)=>({el:.40,az:0,S:7.4,T:[45,-.1,1.1],f:30,pool:[45,0,14],foc:[45,.1,1.7]}),{cards:four}],
 t2:RIDE(10.9,2,1,0.1,.60,4.9,4.9,T.source,four),
 new:[6.6,4,X(45,.72,0,9.6,28,0),{cards:cyc([T.new1,T.allnew,T.evennewer,T.newagain,T.newnew])}],
 n1:RIDE(7.0,1,1,0,.50,4.9,4.9,T.new1,news),n2:RIDE(7.4,1,0,0,.92,4.3,4.3,T.newer,news,0),n3:RIDE(7.8,1,1,0,.34,4.3,4.3,T.newest,news,-.2),n4:RIDE(8.2,1,0,0,.66,3.9,3.9,T.new3,T.new3,0),
 e1:RIDE(9.0,3,1,0.2,.56,4.9,4.9,T.x10,T.agents),e2:RIDE(9.5,3,0,0.2,.80,4.5,4.5,T.agents,T.writes,0),e3:RIDE(9.9,3,1,0.2,.44,4.6,4.6,T.thinking,T.x10,-.15),
 front:[41.5,5.4,(k,t,F)=>CUT[6].v((t-CUT[6].t)/CUT[6].d,t,F)],
 farrun:[42.2,3,X(40,.24,0,21,32,.3,17)],
 land:[16.2-1.4270,11,D(.50,0,9.0,26,.7),{cards:(c,r)=>c===21&&r===0?T.more:0}],
 thisw:[21.4,8,(k,t,F)=>D(1.16,0,12.0-4.2*k,26,0)(k,t,F),{cards:()=>T.futR}],
 thatw:[24.2,8,(k,t,F)=>({el:.52,az:0,S:9.6,T:[XM,.2,0],f:28,pool:[XM,0,15],foc:[XM,.5,0]}),{cards:()=>T.futL}],
 noway:[25.307,8,X(2.1,.60,0,9.6,28,-.9),{cards:()=>T.futD,sp:1.2525}],
 tough:[31.35,5,D(.50,0,8.8,28,.4),{cards:()=>T.tough}],
 down:[35.5100,5,(k,t,F)=>{const x=at(32.6).drop[0]-1.5;return {el:.20,az:0,S:6.9,T:[x,-.35,0],f:26,pool:[x+1,0,13],foc:[x+1.5,.9,.6]}},{cards:()=>T.tough}],
 wrong:[38.4-1.2600,5.3,(k,t,F)=>{const x=at(Math.max(38.0,t-.13)).drop[0]+1.2;return {el:.56,az:0,S:9.4,T:[x,.4,0],f:28,pool:[x,0,14],foc:[F.drop[0],.9,0]}},{flip:(c,r,t,X)=>[T.tough,T.wrong,KK(t,37.200+Math.abs(X-1.5)*.015,.20)]}],
 q1:ASK(31,1,40.75,.415,3,.12,.62,5.9,5.9,T.sleep),
 q2:ASK(35,1,42.71,.28,4,.22,.86,5.7,5.7,T.eat),
 P:[45.23-1.5890,8,(k,t,F)=>{const x=40*PX-bx(t),e=SNAP(t,46.000,.18);return {el:1.50,az:0,S:16.2+(8.2-16.2)*e,T:[x,0,0],f:30,pool:[x,0,19],foc:[x,.1,0]}},{art:(c,r)=>c===40&&r===0?T.cloud:who(folk)(c,r),col:(c,r)=>c===40&&r===0?1:0}],
 q3:ASK(42,1,45.93,.26,3,.15,.44,5.9,5.9,T.pack),
 q4:ASK(28,1,39.76,.24,4,.22,1.00,5.5,5.5,T.k),
 left:[10.2,8.4,X(45,.92,0,9.8,28,0),{flip:(c,r,t,X)=>{const s=(t-10.2)/BT+.47,o=r===0?1:0,b=Math.floor((s-o)/2),p=(((c+b)%2)+2)%2,w=10.2+(b*2+o-.47)*BT;return b<(o?0:1)?[p?T.left:T.right,p?T.left:T.right,0]:[p?T.right:T.left,p?T.left:T.right,KK(t,w)]}}],
 talk:[9.2,8.4,(k,t,F)=>({el:.50,az:0,S:7.7,T:[45,-.1,1.0],f:28,pool:[45,0,12],foc:[45,.1,1.6]}),{flip:(c,r,t,X)=>{const L=[T.great,T.abs,T.dive,T.helps,T.certainly],b=Math.min(3,Math.floor((t-9.2+.21)/(2*BT)));return b<1?[L[0],L[0],0]:[L[b-1],L[b],KK(t,9.2+b*2*BT-.21+Math.abs(X-45)*.005)]}}],
 ballot:[24.274,8,X(2.6,1.02,0,8.8,28,-.5),{cards:vote,sp:1.2525}],
 cfall:[41.86,4,(k,t,F)=>({el:.34,az:-H,S:9,T:[.3,-1.2,0],f:30,pool:[1,0,15],foc:[.3,-.3,0]}),{cards:vote,sp:1.2525}],
 rc:[45.2,4,D(.10,0,4.4,28,.85,.2)],
 needa:RIDE(12.0,3,0,0.05,.52,6.8,6.8,T.need,T.need,0,28),
 need:ASK(49,1,48.51,0.8450,6.2,.55,.66,5.6,5.6,T.mom,-.05,-.3),
 spread:[47.8,4,(k,t,F)=>({el:1.50,az:0,S:19.4,T:[F.drop[0]+1,0,0],f:28,pool:[F.drop[0]+1,0,26],foc:[F.drop[0],.5,0],lit:1.75}),{art:who(all)}],
 tc:[49.7,2,D(1.25,0,7.4,26,0,.6),{art:who(all)}],
 true:RIDE(12.4,4,0,0.2,.95,4.5,4.5,T.alltrue,T.alltrue,0),
 isnt:RIDE(13.6,5,1,0.3,.50,5.0,5.0,T.isnt,T.isnt,-.1),
 s8:[t8_.t+2.3,2,(k,t,F)=>S8((t-t8_.t)/t8_.d,t,F)],
 s9:[t9_.t,2,(k,t,F)=>S9((t-t9_.t)/t9_.d,t,F)],
 jump:[52.2,4.34,(k,t,F)=>{const q=t-52.2,y=1+25*q-8.5*q*q;return {el:1.5707,az:0,S:10.2,T:[F.drop[0],0,0],f:26,pool:[F.drop[0],0,15],foc:[F.drop[0],Math.max(.3,Math.min(17,y)),0],fly:y}},{art:who(all)}]};
{const q=NT.need[3].art;NT.need[3]={art:(c,r)=>q(c,r)||who(all,T.mom)(c,r),cards:(c,r)=>c===49&&r===1?T.need:(c+r)%2?T.andthis:T.alsothis}}
for(const k of['q1','q2','q3','q4']){const q=NT[k][3].art;NT[k][3]={art:(c,r)=>q(c,r)||who(folk)(c,r)}}
const PUNCH=(k,w,z,dy=0,sh=0)=>{const v=NT[k][2],t0=NT[k][0];NT[k][2]=(q,t,F)=>{const o=v(q,t,F),s=t-t0,e=SNAP(s,w,.13);o.S*=1-z*e;o.T=[o.T[0]-z*.9*e,o.T[1]+dy*e,o.T[2]];if(sh&&s>w){const a=sh*Math.min(1,(s-w)*8);o.T=[o.T[0]+a*Math.sin(s*71)*.7,o.T[1]+a*Math.sin(s*53+1),o.T[2]]}return o}};
PUNCH('e3',0.815,.30);PUNCH('isnt',.02,.24,0,.035);NT.isnt[3].jolt=[[0,.20],[.42,.16],[.84,.16],[1.26,.16]];
for(const [k,L] of [['front',folk],['rc',folk],['farrun',folk],['wrong',folk],['cfall',all],['s8',all],['s9',all]])NT[k][3]={...(NT[k][3]||{}),art:who(L)};
window.SET=(k,f)=>{const n=NT[k],o=n[3]||{};window.NK=k;window.CARDS=o.cards;window.ART=o.art;window.COL=o.col;window.FLIP=o.flip;window.HIDE=o.hide;window.JOLT=o.jolt?o.jolt.map(([w,m])=>[w+n[0],m]):null;CUT[20].t=n[0]+f/24*((o.sp||1)-1)+(o.warp?o.warp(f/24)-f/24:0);window.SPEED=o.warp?(o.warp(f/24+.01)-o.warp(Math.max(0,f/24-.01)))/(f/24<.01?.01:.02):1;CUT[20].d=n[1]*BT};
window.LEN=Object.fromEntries(Object.keys(NT).map(k=>[k,Math.ceil(NT[k][1]*BT*24)+1]));
