// ------------------------------------------------------------ scene 20: end screen background (locked off)
// slow ink settles round the edges; the centre stays dark and clear for the mark and title added in the edit
vec3 scene(vec2 uv, float t){
  float tt=7.*(1.-exp(-t/4.5));                // motion slows to almost nothing
  vec3 col=CANVAS;
  vec2 m=ink(uv,tt*.05+12.,1.15);
  float edge=smoothstep(.34,.8,length(uv*vec2(.75,1.1)));
  float wisp=smoothstep(.3,.85,m.x);                 // keep the denser threads, leave gaps of clear dark
  col+=(DEEP*wisp*.42+MAIN*wisp*wisp*wisp*.2+LIGHT*m.y*wisp*.7)*edge*smoothstep(0.,2.5,t)*.55;
  float r=length(uv*vec2(.9,1.));
  col+=DEEP*exp(-r/.25)*.05*smoothstep(1.,4.,t);
  // the last lit window from clip 19, fading as we arrive
  vec2 kw=vec2(.09,-.08333);                     // same place as the last window in clip 19
  col+=(LIGHT*exp(-dot(uv-kw,uv-kw)/.00005)+MAIN*exp(-length(uv-kw)/.05)*.08)*(1.-smoothstep(0.,1.,t));
  return col;
}
