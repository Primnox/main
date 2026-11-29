// ------------------------------------------------------------ scene 6: the cave wall (slow slide left to right)
float rockH(vec2 p){ return fbm(vec3(p*2.6,1.),4)*.6+fbm(vec3(p*11.,2.),3)*.25+snoise(vec3(p*38.,3.))*.05; }
// a stocky Sulawesi warty pig, in profile facing left, as on the Leang Karampuang wall
float pig(vec2 p){
  float d=sdEllipse(p,vec2(0.,0.),vec2(.17,.085),.04);
  d=smin(d,sdEllipse(p,vec2(.03,.05),vec2(.11,.06),.1),.04);            // shoulder hump and ridge
  d=smin(d,sdTaper(p,vec2(-.13,.02),vec2(-.235,.0),.075,.03),.045);   // big head tapering to a level snout
  d=smin(d,sdEllipse(p,vec2(-.255,.0),vec2(.016,.024),0.),.01);        // snout disc
  d=smin(d,sdEllipse(p,vec2(-.17,.03),vec2(.022,.014),.3),.012);       // facial wart
  d=smin(d,sdEllipse(p,vec2(-.12,.1),vec2(.02,.028),-.5),.02);         // ear
  d=smin(d,sdTaper(p,vec2(-.09,-.05),vec2(-.095,-.125),.03,.02),.02);  // short legs
  d=smin(d,sdTaper(p,vec2(-.04,-.06),vec2(-.045,-.13),.029,.019),.02);
  d=smin(d,sdTaper(p,vec2(.09,-.05),vec2(.095,-.125),.032,.02),.02);
  d=smin(d,sdTaper(p,vec2(.135,-.04),vec2(.145,-.12),.03,.019),.02);
  d=min(d,sdTaper(p,vec2(.165,.02),vec2(.2,-.03),.01,.006));            // tail
  return d;
}
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float camX=mix(-.55,.0,k);
  vec2 p=uv+vec2(camX,0.);
  float flick=.85+.1*snoise(vec3(t*4.,5.,1.))+.05*snoise(vec3(t*11.,6.,1.));
  // torch light from off-screen left, moving a little, raking across the rock
  vec2 Lp=vec2(camX-1.05+.08*sin(t*.4),.12+.05*sin(t*.33));
  vec2 L=normalize(Lp-p);
  float h=rockH(p);
  float hL=rockH(p+L*.006);
  float relief=clamp(.55+(hL-h)*22.,0.,1.5);
  float fall=exp(-length(p-Lp)/.75);
  vec3 col=CANVAS*.7+DEEP*.25*relief*fall*flick+LIGHT*.06*pow(relief,3.)*fall*flick;
  col*=.75+.25*smoothstep(-.2,.4,h);
  // the painting draws itself in glowing liquid light, going round the outline
  vec2 c=vec2(.02,.01);
  vec2 q=(p-c)/1.25;
  float d=pig(q)*1.25;
  float ang=atan(q.y,q.x+.02);
  float prog=smoothstep(2.,11.5,t);
  float along=fract((ang+3.1415927*.5)/6.2831853+1.);
  float drawn=smoothstep(prog+.01,prog-.01,along);
  float w=.0045*(.75+.5*snoise(vec3(q*30.,1.)));
  float stroke=smoothstep(w,0.,abs(d))*drawn;
  float tip=exp(-pow((along-prog)*60.,2.))*smoothstep(.02,0.,abs(d))*step(t,11.6)*smoothstep(.0,.03,prog);
  float wash=fill(d,.003)*smoothstep(6.,13.,t)*.22*(.6+.4*snoise(vec3(q*9.,2.)));
  float tex=.75+.25*snoise(vec3(p*60.,4.));                            // pigment sits in the rock grain
  col+=(MAIN*wash+mix(MAIN,LIGHT,.5)*stroke*.9*tex+LIGHT*tip*1.2)*(.75+.25*fall*flick);
  // a hand stencil beside it: pigment sprayed round a hand held to the wall
  vec2 hq=(p-vec2(-.52,.1))/2.6;
  float hd=hand(rot(hq,-1.2)+vec2(0.,0.),vec2(0.,-.035),1.5708,.02);
  float spray=(1.-fill(hd,.002))*exp(-max(hd,0.)/.012)*smoothstep(8.,12.,t);
  col+=MAIN*spray*.45*tex;
  return col;
}
