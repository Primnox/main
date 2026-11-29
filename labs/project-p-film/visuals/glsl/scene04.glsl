// ------------------------------------------------------------ scene 4: savanna at dawn (locked off)
float acacia(vec2 p, vec2 base, float s){
  vec2 q=(p-base)/s;
  float trunk=sdTaper(q,vec2(0.,0.),vec2(.03,.55),.035,.02);
  trunk=min(trunk,sdTaper(q,vec2(.02,.4),vec2(-.18,.62),.018,.01));
  trunk=min(trunk,sdTaper(q,vec2(.03,.45),vec2(.2,.64),.016,.01));
  float crown=sdEllipse(q,vec2(.0,.68),vec2(.48,.1),0.);
  crown+=.035*snoise(vec3(q*vec2(9.,14.),3.+base.x*10.));
  return min(trunk,crown)*s;
}
vec3 scene(vec2 uv, float t){
  float hz=-.17;                                    // horizon in the lower third
  // dawn sky: deep lavender above, pale lilac at the horizon, a soft light low on the left
  float h=clamp((uv.y-hz)/.65,0.,1.);
  vec3 col=mix(LIGHT*.42,DEEP*.08,pow(h,.55));
  vec2 sunp=vec2(-.32,hz+.05);
  float ds=length((uv-sunp)*vec2(1.,1.5));
  col+=LIGHT*exp(-ds/.05)*.35+MAIN*exp(-ds/.22)*.22;
  // thin ink clouds drifting
  vec2 m=ink(vec2(uv.x*.6+t*.004,uv.y*3.),t*.02+8.,1.4);
  col+=(DEEP*m.x*.1+LIGHT*m.y*.05)*smoothstep(hz+.05,hz+.3,uv.y)*smoothstep(.5,.15,uv.y);
  // three ranges of low hills, the far ones paler with haze
  for(int i=0;i<3;i++){
    float fi=float(i);
    float hy=hz+.05-.035*fi+.04*fbm(vec3(uv.x*(1.2+fi),fi*3.,0.),3);
    float land=smoothstep(hy+.002,hy-.002,uv.y);
    vec3 lc=mix(DEEP*.22*(1.-fi*.32),CANVAS*.5,fi*.38);
    col=mix(col,lc+LIGHT*.03*exp(-length(uv-sunp)/.3)*(2.-fi),land);
  }
  // acacia trees far out on the plain
  float tr=min(acacia(uv,vec2(.38,hz-.022),.11),acacia(uv,vec2(.56,hz-.03),.07));
  tr=min(tr,acacia(uv,vec2(-.6,hz-.028),.08));
  col=mix(col,CANVAS*.55,fill(tr,.0012));
  // ground
  float gy=hz-.04;
  col=mix(col,CANVAS*.7+DEEP*.04*smoothstep(-.5,gy,uv.y),smoothstep(gy+.003,gy-.003,uv.y+.01*fbm(vec3(uv.x*3.,1.,1.),2)));
  // ink-mist drifting along the ground
  float band=smoothstep(hz-.22,hz-.05,uv.y)*smoothstep(hz+.06,hz-.03,uv.y);
  float mist=smoothstep(-.1,.7,fbm(vec3(uv*vec2(1.8,7.)+vec2(t*.012,0.),t*.04+2.),4));
  col+=mix(DEEP,LIGHT,.25)*mist*band*.22;
  // one person walking slowly across the far plain
  float wx=mix(-.42,-.12,t/15.);
  float d=personStand(uv,vec2(wx,hz-.045),.06,1.,t*.85,vec2(0.),0.,.04);
  col=mix(col,CANVAS*.45,fill(d,.0007));
  return col;
}
