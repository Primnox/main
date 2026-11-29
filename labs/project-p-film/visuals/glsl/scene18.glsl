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
  vec2 bc=vec2(2.35,hz+.07);
  float bld=sdBox(p,bc,vec2(.28,.07));
  float wins=0.;
  if(bld<0.){
    vec2 q=(p-(bc-vec2(.28,.07)))/vec2(.56,.14);
    vec2 cell=floor(q*vec2(14.,4.)); vec2 fr=fract(q*vec2(14.,4.));
    float idx=cell.y*14.+cell.x;
    float order=hash12(cell+3.);
    float tOn=(order<.2)?tickT(int(order/.2*11.)):12.+3.*order;
    float on=smoothstep(tOn,tOn+.15,t);
    wins=on*step(.3,fr.x)*step(fr.x,.7)*step(.3,fr.y)*step(fr.y,.7);
  }
  col=mix(col,CANVAS*.4,fill(bld,.0012));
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
