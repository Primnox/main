// ------------------------------------------------------------ scene 12: telegraph wires (the camera follows the pulse)
float camAt(float t){ return .3*t+.28*smoothstep(5.,8.,t)*(t-5.)-.3*smoothstep(12.5,14.6,t)*(t-12.5); }
vec3 scene(vec2 uv, float t){
  float cx=camAt(t);
  vec2 p=vec2(uv.x+cx,uv.y);
  float hz=-.1;
  float shore=2.2, far=4.6;                      // land ends at x=shore; the far shore begins at x=far
  // dusk sky
  float sh=clamp((uv.y-hz)/.6,0.,1.);
  vec3 col=mix(LIGHT*.2,DEEP*.05,pow(sh,.5));
  col+=stars(vec2(uv.x+cx*.1,uv.y),t,.05,51.,-50.,1.,.4)*smoothstep(.05,.3,uv.y);
  float sea=smoothstep(shore-.004,shore+.004,p.x)*smoothstep(far+.004,far-.004,p.x);
  // land, and the sea beneath the horizon once the coast is passed
  float landY=hz+.01*fbm(vec3(p.x*3.,1.,1.),2)-.012*(smoothstep(shore-.12,shore,p.x)-smoothstep(far,far+.12,p.x));
  float wave=snoise(vec3(p.x*6.,uv.y*30.,t*.4));
  vec3 water=CANVAS*.6+DEEP*.05*smoothstep(-.5,hz,uv.y)+LIGHT*.05*pow(max(wave,0.),4.)*smoothstep(-.2,hz,uv.y);
  // the seabed shelves away from each coast, so the sea is deepest in the middle
  float bedY=hz-.004-.34*smoothstep(shore,shore+.55,p.x)*smoothstep(far,far-.55,p.x);
  float inWater=sea*smoothstep(bedY-.002,bedY+.002,uv.y);
  float below=mix(smoothstep(landY+.002,landY-.002,uv.y),smoothstep(hz+.002,hz-.002,uv.y),sea);
  col=mix(col,mix(CANVAS*.55,water,inWater),below);
  // the poles and the single wire, sagging between them
  float sp=.36;
  float px=(floor(p.x/sp)+.5)*sp;
  float wireY=hz+.25;
  float poles=1e3;
  for(int j=-1;j<=1;j++){
    float x=px+float(j)*sp;
    if(x>shore-.05&&x<far+.15) continue;
    poles=min(poles,sdBox(p,vec2(x,hz+.13),vec2(.0035,.13)));
    poles=min(poles,sdBox(p,vec2(x,wireY+.004),vec2(.025,.003)));
  }
  col=mix(col,CANVAS*.4,fill(poles,.0008));
  float u=fract(p.x/sp);
  float yw=wireY-.025*(1.-pow(2.*u-1.,2.));
  // past the coast the wire runs down into the sea and along the bottom as a cable
  float dive=smoothstep(shore-.02,shore+.25,p.x)*smoothstep(far+.25,far-.02,p.x);
  float cableY=hz-.004-.34*smoothstep(shore,shore+.55,p.x)*smoothstep(far,far-.55,p.x)+.008;
  yw=mix(yw,cableY,dive);
  float dw=abs(uv.y-yw);
  col+=mix(DEEP,MAIN,.5)*glowLine(dw,.0016)*.5;
  // the pulse: it races along the wire and the camera keeps pace
  float pulseX=cx+.05;
  float behind=pulseX-p.x;
  float trail=exp(-max(behind,0.)/.22)*step(0.,behind)*step(behind,1.2);
  col+=LIGHT*glowLine(dw,.002)*trail*.9;
  float dp=length(vec2(p.x-pulseX,uv.y-mix(wireY-.012,cableY,smoothstep(shore,shore+.25,pulseX)*smoothstep(far+.25,far,pulseX))));
  col+=LIGHT*exp(-dp*dp/.00006)*1.4+MAIN*exp(-dp/.04)*.3;
  // a small glow on the far shore where it arrives
  float arrive=smoothstep(13.6,14.6,t);
  float dg=length(p-vec2(far+.32,hz+.02));
  col+=(LIGHT*exp(-dg*dg/.00004)+MAIN*exp(-dg/.05)*.3)*arrive;
  return col;
}
