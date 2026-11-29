// ------------------------------------------------------------ scene 19: one lit window (locked off)
// windows go dark in groups at the soft taps (0.6, 1.5, 2.7, 4.2, 5.9, 7.8 s), the rest in between; one stays lit
float darkT(vec2 cell){
  float h=hash12(cell+11.);
  if(h<.15) return .6; if(h<.3) return 1.5; if(h<.45) return 2.7; if(h<.6) return 4.2; if(h<.75) return 5.9; if(h<.88) return 7.8;
  return 8.+3.*hash12(cell+5.);
}
vec3 scene(vec2 uv, float t){
  vec3 col=CANVAS*.8;
  col+=stars(uv,t,.045,101.,-50.,1.,.5)*smoothstep(-.1,.2,uv.y);
  float hz=-.25;
  col=mix(col,CANVAS*.55,smoothstep(hz+.002,hz-.002,uv.y));
  vec2 bc=vec2(0.,hz+.2);
  vec2 bh=vec2(.48,.2);
  float bld=sdBox(uv,bc,bh);
  float wins=0.;
  vec2 keep=vec2(9.,2.);                       // the one window that stays lit
  if(bld<0.){
    vec2 q=(uv-(bc-bh))/(2.*bh);
    vec2 cell=floor(q*vec2(16.,6.)); vec2 fr=fract(q*vec2(16.,6.));
    float lit=(cell==keep)?1.:1.-smoothstep(darkT(cell),darkT(cell)+.25,t);
    float shape=fill(sdBox(fr,vec2(.5),vec2(.17,.3)),.02);
    wins=lit*shape*(.8+.2*hash12(cell+21.));
  }
  float fadeAll=1.-smoothstep(10.,12.5,t);    // the last seconds: nearly pure black but the window
  float roof=min(sdBox(uv,bc+vec2(-.3,bh.y+.012),vec2(.06,.012)),sdBox(uv,bc+vec2(.25,bh.y+.02),vec2(.03,.02)));
  col=mix(col,CANVAS*.42+DEEP*.025*smoothstep(bc.y-bh.y,bc.y+bh.y,uv.y),fill(min(bld,roof),.0012));
  col+=DEEP*.06*glowLine(uv.y-(bc.y+bh.y),.002)*step(abs(uv.x-bc.x),bh.x);    // sky light catching the roof edge
  col*=mix(.12,1.,fadeAll);
  col+=LIGHT*wins*.85+MAIN*wins*.2;
  vec2 kw=bc-bh+(keep+.5)/vec2(16.,6.)*2.*bh;
  col+=MAIN*exp(-length(uv-kw)/.05)*.08;
  return col;
}
