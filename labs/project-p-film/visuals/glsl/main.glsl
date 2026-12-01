// ------------------------------------------------------------ shared grade: tone, highlight cap, vignette, grain
uniform float uZoom; uniform vec2 uFocus; uniform float uFlash;
void main(){
  vec2 uv=(gl_FragCoord.xy-.5*uRes)/uRes.y;
  uv=uFocus+(uv-uFocus)/max(uZoom,1.);            // fly-in: the camera dives into the scene's light
  vec3 col=scene(uv,uTime);
  col*=1.+uFlash;
  col=1.-exp(-col*1.25);
  col=min(col,LIGHT*1.04);
  col=pow(col,vec3(1./2.2));
  vec2 v=gl_FragCoord.xy/uRes-.5;
  col*=1.-.18*smoothstep(.25,.85,length(v*vec2(1.,.8))*1.4);
  float g=hash12(gl_FragCoord.xy+fract(uFrame*.6180339)*917.)-.5;
  float g2=hash12(gl_FragCoord.xy*1.7+uFrame*3.11)-.5;
  col+=(g*.022+g2*.006)*(.35+.65*smoothstep(0.,.25,dot(col,vec3(.33))));
  outColor=vec4(clamp(col,0.,1.),1.);
}
