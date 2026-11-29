// ------------------------------------------------------------ scene 13: radio and television
vec3 tower(vec2 uv, float t){
  vec3 col=CANVAS*.8+DEEP*.04*smoothstep(.5,-.2,uv.y);
  col+=stars(uv,t,.05,61.,-50.,1.,.4);
  float hill=-.22+.06*exp(-uv.x*uv.x*6.)+.01*fbm(vec3(uv.x*4.,1.,1.),2);
  col=mix(col,CANVAS*.5,smoothstep(hill+.002,hill-.002,uv.y));
  // a lattice mast: two legs closing to a point, cross-bracing
  vec2 b=vec2(.0,hill+.04); float top=.3;
  float hgt=top-b.y;
  float y=(uv.y-b.y)/hgt;
  float halfW=mix(.05,.004,clamp(y,0.,1.));
  float legs=min(abs(uv.x+halfW),abs(uv.x-halfW));
  float brace=abs(fract(y*14.)-.5)*2.;
  float cross=abs(abs(uv.x)/max(halfW,1e-3)-brace)*halfW;
  float mast=min(legs,cross)-.0012;
  mast=max(mast,-min(y,1.-y)*hgt);
  col=mix(col,CANVAS*.35,fill(mast,.0008));
  // rings of light going out from the top
  vec2 tp=vec2(0.,top);
  float r=length(uv-tp);
  float rings=0.;
  for(int i=0;i<5;i++){
    float rr=mod(t*.12+float(i)*.18,.9);
    rings+=glowLine(r-rr,.0035)*smoothstep(.9,.2,rr)*smoothstep(.0,.05,rr);
  }
  col+=MAIN*rings*.16*smoothstep(.9,.1,r);
  col+=LIGHT*exp(-r*r/.00004)*(.6+.4*sin(t*3.));
  return col;
}
vec3 room(vec2 uv, float t){
  float tt=t-6.5;
  float k=ease(tt/8.5);
  float z=1.+2.6*k*k*k;
  vec2 tvc=vec2(.0,.03);
  vec2 p=(uv-tvc)/z+tvc;
  float flick=.85+.15*snoise(vec3(t*3.,7.,1.))+.05*snoise(vec3(t*17.,8.,1.));
  // the room, lit only by the screen
  float dtv=length((p-tvc)*vec2(.8,1.));
  vec3 col=CANVAS*.75+MAIN*exp(-dtv/.35)*.1*flick;
  float floorY=-.17;
  col=mix(col,CANVAS*.5+MAIN*exp(-length((p-vec2(0.,floorY))*vec2(1.,4.))/.3)*.06*flick,smoothstep(floorY+.002,floorY-.002,p.y));
  // the television: a cabinet with a rounded screen full of moving ink
  float cab=sdRBox(p,tvc+vec2(0.,-.01),vec2(.16,.13),.015);
  float scr=sdRBox(p,tvc+vec2(-.02,0.),vec2(.11,.09),.02);
  col=mix(col,CANVAS*.4,fill(cab,.0012));
  vec2 m=ink((p-tvc)*2.,t*.15,2.);
  float scan=.92+.08*sin(p.y*900.);
  vec3 screen=(MAIN*.45+LIGHT*m.y*.8+DEEP*m.x*.3)*flick*scan;
  col=mix(col,screen,fill(scr,.0012));
  col+=MAIN*exp(-max(scr,0.)/.03)*.12*flick;
  col=mix(col,CANVAS*.4,fill(min(sdBox(p,tvc+vec2(-.12,-.17),vec2(.008,.03)),sdBox(p,tvc+vec2(.12,-.17),vec2(.008,.03))),.001));
  // a family on the sofa, seen from behind, the screen's light on their outlines
  float sofa=sdRBox(p,vec2(.0,-.4),vec2(.55,.12),.05);
  float fam=1e3;
  fam=min(fam,personBack(p,vec2(-.26,-.6),.4,.05,.3,t));
  fam=min(fam,personBack(p,vec2(.02,-.53),.27,-.06,1.7,t));
  fam=min(fam,personBack(p,vec2(.27,-.61),.42,-.04,2.9,t));
  float all_=min(sofa,fam);
  float inside=fill(all_,.0015);
  float rim=(1.-smoothstep(0.,.007,-fam))*step(fam,0.)*smoothstep(-.3,.15,p.y-(-.4));
  col=mix(col,CANVAS*.3+mix(MAIN,LIGHT,.4)*rim*.5*flick,inside);
  return col;
}
vec3 scene(vec2 uv, float t){
  vec3 a=(t<7.6)?tower(uv,t):vec3(0.);
  vec3 b=(t>6.3)?room(uv,t):vec3(0.);
  return dissolveTo(a,b,t,6.5,7.5);
}
