// ------------------------------------------------------------ scene 5: the fire circle
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float z=1.+.34*k;
  float orbit=.04*k;
  vec2 focus=vec2(-.1,-.05)*k;
  #define LAYER(w) ((uv/(1.+(z-1.)*(w)))+focus*(w)+vec2(orbit*((w)-1.),0.))
  vec2 fireBase=vec2(.02,-.17);
  vec2 fireC=fireBase+vec2(0.,.08);
  float flick=.84+.1*snoise(vec3(t*5.,0.,1.))+.06*snoise(vec3(t*12.,3.,1.));

  // night sky, a few faint stars, low hills
  vec2 ps=LAYER(.4);
  vec3 col=CANVAS*.9+DEEP*.02*smoothstep(.45,-.05,ps.y);
  col+=stars(ps,t,.05,31.,-30.,1.,.3)*smoothstep(.0,.25,ps.y);
  float hills=-.035+.03*fbm(vec3(ps.x*2.,0.,7.),3);
  float land=smoothstep(hills+.002,hills-.002,ps.y);
  col=mix(col,CANVAS*.6,land);

  // ground: dark earth, a pool of firelight, low soft smoke drifting
  vec2 pg=LAYER(.97);
  float pool=exp(-length((pg-fireBase)*vec2(1.,3.4))/.17)*land;
  col+=mix(DEEP,MAIN,.4)*pool*.3*flick;
  float band=smoothstep(-.4,-.15,pg.y)*smoothstep(.05,-.1,pg.y);
  if(band>.001){
    float fog=smoothstep(-.2,.6,fbm(vec3(pg*vec2(1.6,4.)+vec2(t*.02,0.),t*.05),3));
    float lit=exp(-length((pg-fireBase)*vec2(1.,2.2))/.3);
    col+=DEEP*fog*band*(.03+.25*lit*flick);
  }

  // smoke rising from the fire, faint ink in the air
  vec2 pk=LAYER(.97)-fireBase;
  if(pk.y>.1&&abs(pk.x)<.35){
    float sm=smoothstep(-.1,.7,fbm(vec3(pk.x*3.,pk.y*2.2-t*.12,t*.08),4));
    float plume=smoothstep(.3,.0,abs(pk.x+.06*pk.y))*smoothstep(.1,.28,pk.y)*smoothstep(.75,.3,pk.y);
    col+=DEEP*sm*plume*.07;
  }

  float thin;
  // two people across the fire, small and hazy
  vec2 pm=LAYER(.9);
  Side f1=Side(vec2(-.16,-.11),.16,1.,.25,vec2(.24,.4),vec2(.36,.27),-.2,vec2(.25,.42),vec2(.37,.30),-.1,1.2);
  Side f2=Side(vec2(.2,-.105),.15,-1.,.38,vec2(.22,.5),vec2(.4,.56),.6,vec2(.24,.48),vec2(.42,.53),.4,2.4);
  for(int i=0;i<2;i++){
    Side P=f1; if(i==1) P=f2;
    if(abs(pm.x-P.pos.x)>P.s*.75||pm.y<P.pos.y-.02||pm.y>P.pos.y+P.s*1.) continue;
    float d=personSide(pm,P,t,thin);
    float inside=smoothstep(.001,-.001,d);
    if(inside<=0.) continue;
    vec2 e=vec2(.001,0.);
    vec2 n=normalize(vec2(personSide(pm+e.xy,P,t,thin)-d,personSide(pm+e.yx,P,t,thin)-d)+1e-7);
    float facing=max(dot(n,normalize(fireC-pm)),0.);
    float rim=(1.-smoothstep(0.,.004,-d))*pow(facing,1.4);
    vec3 body=CANVAS*.45+DEEP*.02+mix(MAIN,LIGHT,.4)*rim*.5*flick;
    col=mix(col,body,inside);
  }

  // the fire: two crossed logs with glowing cracks, three flame tongues, glow, embers
  vec2 pfl=LAYER(.97);
  float logs=min(sdTaper(pfl,fireBase+vec2(-.085,-.012),fireBase+vec2(.075,.01),.014,.011),
                 sdTaper(pfl,fireBase+vec2(-.06,.012),fireBase+vec2(.09,-.016),.013,.014));
  float logIn=smoothstep(.0012,-.0012,logs);
  float crack=pow(max(snoise(vec3(pfl*vec2(90.,160.),t*.3)),0.),3.)*smoothstep(-.012,-.002,logs);
  col=mix(col,CANVAS*.4+LIGHT*crack*1.4*flick+MAIN*smoothstep(-.006,0.,logs)*.25*flick,logIn);
  vec3 fl=tongue(pfl,fireBase+vec2(-.028,0.),.2,t+1.3)*.8+tongue(pfl,fireBase,.26,t)+tongue(pfl,fireBase+vec2(.032,0.),.17,t+2.7)*.75;
  col+=fl*flick;
  float df=length((pfl-fireC)*vec2(1.,.85));
  col+=MAIN*exp(-df/.11)*.22*flick+LIGHT*exp(-df/.04)*.22*flick;
  for(int i=0;i<40;i++){
    float fi=float(i);
    float life=2.4+1.8*hash12(vec2(fi,1.));
    float age=mod(t+hash12(vec2(fi,2.))*life,life);
    vec2 ep=fireBase+vec2((hash12(vec2(fi,3.))-.5)*.09,.07)
            +vec2(.028*sin(age*1.6+fi)+.05*age*(hash12(vec2(fi,4.))-.5),age*(.075+.05*hash12(vec2(fi,5.))));
    float a=smoothstep(0.,.3,age)*smoothstep(life,life*.35,age);
    float sz=.0013+.0013*hash12(vec2(fi,6.));
    float d=length(pfl-ep);
    col+=mix(MAIN,LIGHT,hash12(vec2(fi,7.)))*exp(-d*d/(sz*sz))*a*1.3;
  }

  // two people beside the fire in profile, hands held out to the warmth
  vec2 pp=LAYER(1.);
  Side L1=Side(vec2(-.4,-.29),.37,1.,.42,vec2(.24,.5),vec2(.43,.55),.95,vec2(.25,.52),vec2(.45,.6),1.1,.5);
  Side R1=Side(vec2(.44,-.3),.35,-1.,.3,vec2(.23,.48),vec2(.42,.53),1.,vec2(.2,.4),vec2(.33,.33),-.4,2.9);
  for(int i=0;i<2;i++){
    Side P=L1; if(i==1) P=R1;
    if(abs(pp.x-P.pos.x)>P.s*.8||pp.y<P.pos.y-.02||pp.y>P.pos.y+P.s*1.) continue;
    float d=personSide(pp,P,t,thin);
    float inside=smoothstep(.0015,-.0015,d);
    if(inside<=0.) continue;
    vec2 e=vec2(.0012,0.);
    vec2 n=normalize(vec2(personSide(pp+e.xy,P,t,thin)-d,personSide(pp+e.yx,P,t,thin)-d)+1e-7);
    vec2 L=normalize(fireC-pp);
    float facing=max(dot(n,L),0.);
    float rim=(1.-smoothstep(0.,.006,-d))*pow(facing,1.5);
    float wrap=(1.-smoothstep(0.,.03,-d))*facing*.25;
    vec3 body=CANVAS*.22+mix(MAIN,LIGHT,.5)*(rim*.85+wrap*.06)*flick;
    // firelight glowing through thin fingers, as skin does
    float tr=(thin<0.)?(1.-smoothstep(0.,.011,-thin)):0.;
    body+=mix(MAIN,LIGHT,.3)*.3*tr*flick;
    col=mix(col,body,inside);
  }

  // one person in the near foreground, from behind, dark against the glow
  vec2 pn=LAYER(1.3);
  if(pn.x<-.35&&pn.y<.12){
    float d=personBack(pn,vec2(-.66,-.66),.74,-.12,.8,t);
    float inside=smoothstep(.0022,-.0022,d);
    vec2 e=vec2(.002,0.);
    vec2 n=normalize(vec2(personBack(pn+e.xy,vec2(-.66,-.66),.74,-.12,.8,t)-d,personBack(pn+e.yx,vec2(-.66,-.66),.74,-.12,.8,t)-d)+1e-7);
    float facing=max(dot(n,normalize(fireC-pn)),0.);
    float rim=(1.-smoothstep(0.,.007,-d))*pow(facing,2.);
    col=mix(col,CANVAS*.25+mix(MAIN,LIGHT,.4)*rim*.45*flick,inside);
  }
  return col;
}

