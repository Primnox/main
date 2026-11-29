// ------------------------------------------------------------ scene 8: the clay tablet (extreme macro, slow slide)
// wedge marks pressed one after another: mark i at 1.2 + 1.05 i seconds (the taps in the sound)
vec2 markPos(int i){ int r=i/6; int c=i-r*6; return vec2(-.47+float(c)*.19+.02*float(r), (r==0)?.085:-.1); }
float markAng(int i){ float h=hash12(vec2(float(i),5.)); return (h<.5)?0.:((h<.8)?-1.5708:-.7854); }
float wedge(vec2 p, int i){
  vec2 q=rot(p-markPos(i),-markAng(i));
  return sdTaper(q,vec2(-.03,0.),vec2(.04,0.),.022,.0035);
}
float clayH(vec2 p, float t, out float glow){
  float h=.02*fbm(vec3(p*2.2,1.),3)+.0016*snoise(vec3(p*70.,2.));
  glow=0.;
  for(int i=0;i<12;i++){
    float ti=1.2+1.05*float(i);
    if(t<ti-.05) break;
    float press=smoothstep(ti-.05,ti+.08,t);
    float d=wedge(p,i);
    float cav=smoothstep(.004,-.004,d)*press;
    float rimH=exp(-pow(d/.004,2.))*press*.0025;     // displaced clay lifts at the edge
    h+=-.012*cav*smoothstep(-.02,.0,-d)+rimH;
    // light pools along the walls of each impression, softer in its deepest part
    glow=max(glow,smoothstep(.002,-.003,d)*(.4+.6*smoothstep(-.011,-.001,d))*smoothstep(ti+.12,ti+.7,t));
  }
  return h;
}
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float camX=mix(-.3,.3,k);
  vec2 p=uv+vec2(camX,0.);
  float g, gx, gy;
  float h=clayH(p,t,g);
  float e=.0016;
  float hx=clayH(p+vec2(e,0.),t,gx), hy=clayH(p+vec2(0.,e),t,gy);
  vec3 n=normalize(vec3(-(hx-h)/e*1.8,-(hy-h)/e*1.8,1.));
  vec3 L=normalize(vec3(-.55,.6,.6));
  float dif=max(dot(n,L),0.);
  float spec=pow(max(dot(reflect(-L,n),vec3(0.,0.,1.)),0.),40.);   // wet sheen
  vec3 col=CANVAS*.5+DEEP*.3*pow(dif,1.5)+LIGHT*.14*spec;
  col+=MAIN*g*.22*(.6+.4*dif)+LIGHT*g*g*.06;
  // the reed stylus: out of focus, close to the lens, moving to each mark
  float idx=clamp((t-1.2)/1.05,0.,11.);
  int i0=int(floor(idx)); int i1=min(i0+1,11);
  float f=fract(idx);
  float travel=smoothstep(.25,.85,f);
  vec2 tip=mix(markPos(i0),markPos(i1),travel)+vec2(0.,.02*sin(3.1416*travel));
  if(t<1.05) tip=mix(vec2(-.75,.35),markPos(0),smoothstep(0.,1.05,t));
  float lift=.012*sin(3.1416*travel);
  float rod=sdTaper(p,tip+vec2(.012,.015+lift),tip+vec2(.45,.75),.012,.045);
  col*=1.-.82*smoothstep(.03,-.03,rod);
  col+=MAIN*.04*exp(-abs(rod)/.01);
  return col;
}
