// ------------------------------------------------------------ scene 6: the journey (no voice). Night; a small band walks
// along a long ridge under the stars, dark silhouettes against the sky; the camera tracks slowly with them.
// Far ahead, one campfire: the light the camera flies into at the end.
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float camX=mix(-.08,.12,k);
  vec2 p=uv+vec2(camX,0.);
  // night sky: almost black above, a faint cold glow along the horizon
  float hz=-.12;
  float h=clamp((uv.y-hz)/.7,0.,1.);
  vec3 col=mix(DEEP*.16,CANVAS*.45,pow(h,.45));
  col+=starsStatic(p*1.0+vec2(0.,.02),.035,6.,.9)*smoothstep(hz,hz+.25,uv.y);
  col+=starsStatic(p*1.0,.012,9.,.35)*smoothstep(hz,hz+.25,uv.y);
  // the milky way: a faint diagonal band of dust and tiny stars
  float band=exp(-pow((p.y-.18-.25*p.x)/.12,2.));
  col+=DEEP*.07*band*smoothstep(.2,.8,fbm(vec3(p*5.,1.),4))+starsStatic(p,.006,13.,.25)*band;
  // far mountains, then the ridge they walk along
  float far=hz+.03+.06*fbm(vec3(p.x*1.6,2.,0.),4);
  col=mix(col,CANVAS*.55+DEEP*.03,smoothstep(far+.002,far-.002,uv.y));
  float ridge=hz-.02+.035*sin(p.x*2.1+.6)+.012*fbm(vec3(p.x*6.,4.,0.),3);
  float ground=smoothstep(ridge+.002,ridge-.002,uv.y);
  col=mix(col,CANVAS*.28,ground);
  // the campfire far ahead on the ridge: a small warm point and its glow
  vec2 fire=vec2(.66-camX,hz-.02+.035*sin((.66)*2.1+.6)+.004);
  float df=length((uv-fire)*vec2(1.,1.4));
  float flick=.85+.15*snoise(vec3(t*4.,1.,2.));
  col+=LIGHT*exp(-df/.006)*1.4*flick+MAIN*exp(-df/.05)*.25*flick;
  // the band: seven walkers in a loose line, a child, one carrying a bundle; dark against the sky
  float d=1e3;
  for(int i=0;i<7;i++){
    float fi=float(i);
    float x=-.5+fi*.085+.012*sin(fi*3.1)+t*.012;
    float gy=hz-.02+.035*sin((x+camX)*2.1+.6)+.012*fbm(vec3((x+camX)*6.,4.,0.),3);
    float s=(i==4)?.045:.062+.006*sin(fi*1.7);
    d=min(d,personStand(uv,vec2(x,gy-.002),s,1.,t*.8+fi*1.3,vec2(0.),0.,.05));
  }
  col=mix(col,CANVAS*.12,fill(d,.0008));
  return col;
}
