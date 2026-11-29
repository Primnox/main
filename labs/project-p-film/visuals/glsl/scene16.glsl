// ------------------------------------------------------------ scene 16: a crowd lit by screens (slow rise)
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float H=mix(1.55,2.7,k);              // camera height, in units of a person's height
  float yh=mix(.22,.42,k);              // looking further down as we rise
  float f=.8;
  vec3 col=CANVAS*.8;
  col+=DEEP*.03*smoothstep(-.5,.5,uv.y);
  float lights=0.;
  for(int ri=26;ri>=0;ri--){
    float Z=1.6+float(ri)*.42;
    float gy=f*(0.-H)/Z+yh;
    float s=f*1.05/Z;
    if(uv.y<gy-.01||uv.y>gy+s*1.05) continue;
    float X=uv.x*Z/f;
    float ci=floor(X/.5);
    for(int c=-1;c<=1;c++){
      float cc=ci+float(c);
      vec2 h=hash22(vec2(cc,float(ri)));
      float Xp=(cc+.25+.5*h.x)*.5;
      float sx=f*Xp/Z;
      // the glow of a screen held in front of each person, lighting the hands
      float side=(h.y>.5)?1.:-1.;
      vec2 gp=vec2(sx+s*side*(.12+.04*h.x),gy+s*(.76+.05*h.y));   // held up, beside the head
      float dg=length(uv-gp)/s;
      float glow=exp(-dg*dg/.0016)*.9+exp(-dg/.14)*.14;
      lights+=glow*(.75+.25*sin(t*(.5+h.y)+h.x*20.));
      col+=LIGHT*exp(-dg*dg/.0007)*.6+MAIN*exp(-dg*dg/.004)*.15;
      float d=personBack(uv,vec2(sx,gy),s*.95,(h.x-.5)*.15,cc+float(ri),t);
      float inside=fill(d,.0007+.0004*float(ri)/26.);
      float rim=(1.-smoothstep(0.,.0025*s,-d))*step(d,0.)*.7;
      vec3 body=CANVAS*.3+DEEP*.03*float(ri)/26.+MAIN*rim*exp(-length(uv-gp)/(s*.3))*.5;
      col=mix(col,body,inside);
      lights*=1.-inside;                     // a body hides the light held in front of it, and any behind it
    }
  }
  // the light flows between them like liquid
  vec2 m=ink(uv*vec2(1.,2.)+vec2(0.,t*.01),t*.05,2.);
  col+=MAIN*clamp(lights,0.,1.5)*.1+LIGHT*m.y*.08*clamp(lights,0.,1.);
  return col;
}
