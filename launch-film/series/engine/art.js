const INK='#0c0c14',cl=(v,a=0,b=1)=>Math.min(b,Math.max(a,v));const FIRST=["We're here to","change the way","you use AI."];
const CLAIMS=[FIRST,["The future","of AI."],["AI, reimagined."],["Your smartest","assistant yet."],["Meet the next","generation."],["Smarter. Faster.","Better."],["The last app","you'll ever need."],["Your day,","supercharged."],["A new era","begins."],["AI that","gets you."],["Unlock your","potential."],["Redefining","what's possible."],["Work smarter,","not harder."],["Intelligence,","for everyone."],["10x your day."],["Built for","what's next."],["Say hello","to tomorrow."],["Magic,","made simple."],["Beyond","intelligent."],["The everything","assistant."],["This changes","everything."]];
const C=(cx,cy,r)=>`M${cx-r} ${cy}a${r} ${r} 0 1 1 ${2*r} 0a${r} ${r} 0 1 1 ${-2*r} 0`,E=(cx,cy,a,b)=>`M${cx-a} ${cy}a${a} ${b} 0 1 1 ${2*a} 0a${a} ${b} 0 1 1 ${-2*a} 0`,R=(a,b,w,h)=>`M${a} ${b}h${w}v${h}h${-w}z`;
const ART={
 travel:[['f','M30 250c60-10 90-60 150-80s110 10 150-40','4 16'],['b','M206 160l130-62c18-8 34 6 24 20l-70 52 14 76-18 8-40-62-52 26 2 30-14 6-14-40-38-22 8-12 30 6z'],['f',C(60,70,20)],['f',C(98,60,28)]],
 money:[['f',E(150,236,90,24)],['f',E(150,206,90,24)],['f',E(150,176,90,24)],['b',C(290,150,76)],['m','M262 114h56M262 138h56M276 114c34 0 34 48 0 48h-12l46 48']],
 food:[['b','M60 160h280c0 70-60 110-140 110S60 230 60 160z'],['m','M150 130c-20-24 20-38 0-62M200 130c-20-24 20-38 0-62M250 130c-20-24 20-38 0-62'],['f','M40 160h320']],
 idea:[['b','M200 40a90 90 0 0 0-54 162c12 10 18 22 18 36h72c0-14 6-26 18-36A90 90 0 0 0 200 40z'],['m','M170 262h60M180 286h40'],['f','M200 0v14M80 60l-14-10M320 60l14-10M60 140H40M340 140h20']],
 home:[['b','M60 150L200 40l140 110'],['m','M96 130v140h208V130'],['s',R(176,190,48,80)],['f','M30 270h340']],
 music:[['f','M40 100h320M40 130h320M40 160h320M40 190h320M40 220h320'],['b','M170 220V80l130-30v140'],['s',E(146,222,30,22)],['s',E(276,192,30,22)]],
 sleep:[['b','M250 40a110 110 0 1 0 100 150a90 90 0 1 1-100-150z'],['m','M90 70v28M76 84h28M120 190v20M110 200h20M330 60v22M319 71h22'],['f','M60 250h280']],
 study:[['b','M200 80c-40-26-100-30-150-18v170c50-12 110-8 150 18c40-26 100-30 150-18V62c-50-12-110-8-150 18z'],['m','M200 80v170'],['f','M80 104c30-6 60-4 90 8M80 140c30-6 60-4 90 8M230 112c30-12 60-14 90-8M230 148c30-12 60-14 90-8']],
 orbit:[...[40,110,150,196].map(q=>['f',C(210,150,q)]),['b',C(210,150,76)],['s',C(210,150,22)],['s',C(320,150,11)],['s',C(122,272,9)]],
 steps:[...[30,60,90].map(k=>['f',`M0 ${250+k}h60v-40h66v-44h58v-38h70v-46h62v-40h60`]),['b','M0 250h60v-40h66v-44h58v-38h70v-46h62v-40h60'],['s',C(376,42,12)]],
 tide:[...[0,2,3,4].map(k=>['f',`M-10 ${110+k*36}c40 -50 60 50 100 0s60 50 100 0s60 50 100 0s60 50 100 0`]),['b','M-10 146c40 -50 60 50 100 0s60 50 100 0s60 50 100 0s60 50 100 0']],
 heart:[['f','M200 260c-90-60-140-100-140-150a60 60 0 0 1 140-30a60 60 0 0 1 140 30c0 50-50 90-140 150z'],['b','M30 170h110l26-60 36 120 30-90 18 30h120']]};
const NS='http://www.w3.org/2000/svg',plen=d=>{const p=document.createElementNS(NS,'path');p.setAttribute('d',d);return p.getTotalLength()};
for(const k in ART)ART[k]=ART[k].map(([m,d,dash])=>({m,p:new Path2D(d),l:m==='b'?plen(d):0,dash}));
const NAMES=Object.keys(ART);
function art(g,name,X,Y,s,k=1,ink=INK){g.save();g.translate(X,Y);g.scale(s,s);g.strokeStyle=g.fillStyle=ink;g.lineCap=g.lineJoin='round';for(const e of ART[name]){g.setLineDash([]);if(e.m==='f'){g.globalAlpha=.3;g.lineWidth=3;if(e.dash)g.setLineDash(e.dash.split(' ').map(Number));g.stroke(e.p)}else if(e.m==='m'){g.globalAlpha=.75*cl(k*2-.6);g.lineWidth=6;g.stroke(e.p)}else if(e.m==='s'){const a=cl(k*2.4-.8);if(a>0){g.globalAlpha=a;g.fill(e.p)}}else if(k>0){g.globalAlpha=1;g.lineWidth=10;g.setLineDash([e.l,e.l+20]);g.lineDashOffset=e.l*(1-k);g.stroke(e.p)}}g.restore()}

window.CLAIMS=CLAIMS;window.NAMES=NAMES;window.artDraw=art;