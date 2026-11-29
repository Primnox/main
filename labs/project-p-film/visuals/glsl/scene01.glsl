// ------------------------------------------------------------ scene 1: the dark opens
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float z=1.+.07*k;
  vec3 col=mix(vec3(0.),CANVAS,smoothstep(2.,5.,t));
  col+=stars(uv/(1.+(z-1.)*.5),t,.035,1.,2.,11.,.9);
  col+=stars(uv/(1.+(z-1.)*.9),t,.06,7.,2.6,10.,1.1);
  col+=stars(uv/(1.+(z-1.)*1.3),t,.1,19.,3.5,9.,1.3);
  vec2 pn=uv/(1.+(z-1.)*.8);
  vec2 c=vec2(.42,.05);
  float grow=smoothstep(2.8,13.5,t);
  float rad=mix(.34,.52,grow);
  vec2 dv=(pn-c)*vec2(.8,1.2);
  float en=fbm(vec3(dv*2.5,t*.05+4.),3);           // ragged, unfurling edge
  float r=length(dv)*(1.-.45*en);
  float mask=1.-smoothstep(rad*.3,rad,r);
  if(mask>.001){
    vec2 m=ink(pn-c,t*.03+1.3,1.15);
    vec3 neb=DEEP*m.x*.42+MAIN*m.x*m.x*m.x*.3+LIGHT*m.y*.85;
    col+=neb*mask*grow*grow*.7;
  }
  return col;
}

