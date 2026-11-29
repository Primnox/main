// ------------------------------------------------------------ scene 18: the thread crosses the sky (follow)
// windows light at the ticks in the sound: 9.4 s, then each gap 0.025 s shorter than the last (0.62 s first)
float tickT(int i){ float fi=float(i); return 9.4+.62*fi-.0125*fi*(fi-1.); }
vec2 threadAt(float s){ return vec2(mix(-.7,2.35,s),-.02+.42*sin(3.1416*s)*(1.-.25*s)); }
vec3 scene(vec2 uv, float t){
  float head=smoothstep(0.,9.4,t);
  float camX=threadAt(min(head,.92)).x*.92-.1;
  camX=mix(camX,2.0,smoothstep(8.,11.,t));
  vec2 p=uv+vec2(camX,0.);
  float hz=-.16;
  vec3 col=CANVAS*.85+DEEP*.04*smoothstep(.5,-.1,uv.y);
  col+=stars(vec2(uv.x+camX*.15,uv.y),t,.04,91.,-50.,1.,.8)*smoothstep(hz,hz+.2,uv.y);
  // sleeping land: hills, and a stretch of water that holds reflections
  float hill=hz+.035*fbm(vec3(p.x*1.6,2.,1.),3)+.03*exp(-pow((p.x-1.)*2.,2.));
  float land=smoothstep(hill+.002,hill-.002,uv.y);
  col=mix(col,CANVAS*.5,land);
  // the building, alone, far away; its windows light one by one as the thread arrives
  // the same building as clip 19, seen from far away: same grid, roofline and window shape
  vec2 bh=vec2(.24,.1);
  vec2 bc=vec2(2.35,hz+bh.y-.004);
  float bld=sdBox(p,bc-vec2(0.,.03),bh+vec2(0.,.03));        // runs down into the ground, no gap beneath
  float wins=0.;
  if(sdBox(p,bc,bh)<0.){
    vec2 q=(p-(bc-bh))/(2.*bh);
    vec2 cell=floor(q*vec2(16.,6.)); vec2 fr=fract(q*vec2(16.,6.));
    float order=hash12(cell+3.);
    float tOn=(order<.2)?tickT(int(order/.2*11.)):12.+3.*order;
    float on=smoothstep(tOn,tOn+.15,t);
    wins=on*fill(sdBox(fr,vec2(.5),vec2(.17,.3)),.03)*(.8+.2*hash12(cell+21.));
  }
  float roof=min(sdBox(p,bc+vec2(-.15,bh.y+.006),vec2(.03,.006)),sdBox(p,bc+vec2(.125,bh.y+.01),vec2(.015,.01)));
  col=mix(col,CANVAS*.42,fill(min(bld,roof),.0012));
  col+=DEEP*.06*glowLine(p.y-(bc.y+bh.y),.0015)*step(abs(p.x-bc.x),bh.x);
  col+=LIGHT*wins*.8+MAIN*wins*.2;
  // the thread: drawn as it travels, its tail fading
  float best=1e3, along=0.;
  vec2 prev=threadAt(0.);
  for(int i=1;i<=40;i++){
    float s=float(i)/40.*head;
    vec2 cur=threadAt(s);
    float dd=sdSeg(p,prev,cur);
    if(dd<best){ best=dd; along=s; }
    prev=cur;
  }
  float tail=.25+.75*smoothstep(head-.35,head,along);
  col+=(LIGHT*glowLine(best,.0022)+MAIN*glowLine(best,.012)*.15)*tail;
  vec2 hp=threadAt(head);
  float dh=length(p-hp);
  col+=(LIGHT*exp(-dh*dh/.00004)+MAIN*exp(-dh/.03)*.25)*smoothstep(9.8,9.,t);
  return col;
}
