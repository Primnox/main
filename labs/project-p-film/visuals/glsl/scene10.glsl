// ------------------------------------------------------------ scene 10: the printing press (low angle, slow push-in)
// one cycle every 2 s: platen lands at 1+2k s (the thump), page onto the stack at +0.72 s (the slap)
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  vec2 p=uv/(1.+.09*k)+vec2(-.04,.02)*k;
  float cyc=mod(t-1.,2.);
  float n=floor((t-1.)/2.);
  vec3 col=CANVAS*.75;
  // haze of light behind, and the glow where pages are pulled
  col+=DEEP*.08*exp(-length((p-vec2(.05,.15))*vec2(.6,1.))/.6);
  vec2 bedC=vec2(-.14,-.13);
  col+=MAIN*exp(-length((p-bedC)*vec2(1.,2.))/.18)*.12;
  // the press: two posts, a head beam, the great screw, the platen, the bed
  float press=min(sdBox(p,vec2(-.33,.02),vec2(.028,.4)),sdBox(p,vec2(.05,.02),vec2(.028,.4)));
  press=min(press,sdBox(p,vec2(-.14,.36),vec2(.24,.04)));
  press=min(press,sdBox(p,vec2(-.14,.2),vec2(.2,.025)));
  float down=(cyc<.15)?1.-cyc/.15*.2:((cyc>1.)?smoothstep(1.,2.,cyc):.8-.8*smoothstep(.15,.5,cyc)+.0);
  float platY=mix(.06,-.06,down);
  float screw=sdBox(p,vec2(-.14,(.2+platY)*.5+.03),vec2(.018,(.2-platY)*.5));
  float thread=.5+.5*sin((p.y-platY*0.)*140.-down*30.);
  press=min(press,screw);
  press=min(press,sdBox(p,vec2(-.14,platY),vec2(.12,.02)));
  press=min(press,sdBox(p,vec2(-.13,-.15),vec2(.3,.025)));
  press=min(press,sdBox(p,vec2(-.38,-.32),vec2(.03,.17)));
  press=min(press,sdBox(p,vec2(.12,-.32),vec2(.03,.17)));
  // the bar: it swings round as it is pulled, so it shortens and lengthens in view
  float barAng=(cyc>.95)?smoothstep(.95,1.98,cyc)*2.2:0.;
  vec2 barA=vec2(-.14,.11+platY*.3);
  vec2 barB=barA+vec2(.26*cos(barAng),.02*sin(barAng));
  press=min(press,sdTaper(p,barA,barB,.009,.007));
  float pin=fill(press,.0015);
  float grain=.85+.15*snoise(vec3(p*vec2(8.,80.),1.));
  col=mix(col,CANVAS*.4*grain+DEEP*.03*thread*step(abs(p.x+.14),.018),pin);
  // the worker, standing, pulling the bar, then carrying the page to the stack
  // carrying: lift the sheet off the bed to chest height, walk it over, lower it onto the stack
  float cu=smoothstep(.2,.72,cyc);
  vec2 carry=mix(bedC+vec2(.1,.02),vec2(.12,-.105),cu)+vec2(0.,.1*sin(3.1416*cu));
  bool carrying=cyc>.2&&cyc<.74;
  bool pulling=cyc>.95;
  vec2 hand=pulling?barB:carry;
  float reach=(pulling||carrying)?1.:0.;
  float lean=pulling?-.12-.1*smoothstep(.95,1.9,cyc):.05;
  // the pressman faces the press: draw him mirrored (the figure is built facing +x)
  vec2 wp=vec2(.33,-.49);
  vec2 pm=vec2(2.*wp.x-p.x,p.y);
  vec2 handLocal=(vec2(2.*wp.x-hand.x,hand.y)-wp)/.72;   // the figure's own coordinates, feet at 0, height 1
  float d=personStand(pm,wp,.72,0.,0.,handLocal,reach,lean);
  col=mix(col,CANVAS*.3+MAIN*exp(-max(d,0.)/.004)*.0,fill(d,.0016));
  col+=MAIN*.18*(1.-smoothstep(0.,.006,-d))*step(d,0.)*smoothstep(.3,0.,length(p-bedC));
  // the page being carried, glowing, with abstract lines
  if(carrying){
    vec2 c=carry+vec2(.03,-.004);
    vec2 q=p-c; q.x-=q.y*.5;
    float pg=sdBox(q,vec2(0.),vec2(.06,.012));
    float ln=glowLine(fract(q.x*60.)-.5,.25)*step(abs(q.y),.006);
    col+=LIGHT*fill(pg,.001)*.4+LIGHT*ln*fill(pg,.001)*.3+MAIN*exp(-max(pg,0.)/.02)*.1;
  }
  // the stack grows by one page each cycle, a little faster than anything yet
  float pages=clamp(n+(cyc>.72?1.:0.),0.,8.)+3.;
  float sy=-.125;                                    // the pile sits on the end of the press bed
  float stack=sdBox(p,vec2(.12,sy+pages*.0022),vec2(.045,pages*.0022));
  float lines=glowLine(fract((p.y-sy)/.0044)-.5,.22);
  float topEdge=glowLine(p.y-(sy+pages*.0044),.0025)*step(abs(p.x-.12),.045);
  col=mix(col,LIGHT*.1+LIGHT*lines*.12,fill(stack,.001));
  col+=LIGHT*topEdge*.4+MAIN*exp(-max(stack,0.)/.03)*.06;
  // workshop floor
  col=mix(col,CANVAS*.5,smoothstep(-.47,-.5,p.y));
  return col;
}
