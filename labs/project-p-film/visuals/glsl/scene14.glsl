// ------------------------------------------------------------ scene 14: the first computer message (almost still)
// pulses at 5.5 s and 6.9 s (the two blips); the thread breaks at 10 s (the glass snap)
float cabinet(vec2 p, vec2 c, out float lights, float seed, float t){
  float d=sdBox(p,c,vec2(.085,.21));
  lights=0.;
  vec2 q=p-(c+vec2(-.06,.06));
  vec2 cell=floor(q/vec2(.016,.02)); vec2 f=fract(q/vec2(.016,.02))-.5;
  if(cell.x>=0.&&cell.x<8.&&cell.y>=0.&&cell.y<5.){
    float h=hash12(cell+seed);
    float blink=step(.5,fract(h*7.+t*(.3+h)*.5));
    lights=exp(-dot(f,f)/.03)*blink*step(.25,h);
  }
  return d;
}
vec3 scene(vec2 uv, float t){
  vec2 p=uv/(1.+.012*t/15.);
  vec3 col=CANVAS*.75+DEEP*.03*smoothstep(-.5,.4,p.y);
  float floorY=-.27;
  col=mix(col,CANVAS*.55,smoothstep(floorY+.002,floorY-.002,p.y));
  float l1,l2;
  vec2 c1=vec2(-.5,-.06), c2=vec2(.5,-.06);
  float d1=cabinet(p,c1,l1,1.,t), d2=cabinet(p,c2,l2,9.,t);
  // seams and a tape reel on each cabinet
  float seam=min(abs(p.y+.02),abs(p.x-c1.x))*step(d1,0.)+1e3*step(0.,d1);
  float reel=min(abs(length(p-(c1+vec2(.0,-.1)))-.035),abs(length(p-(c2+vec2(.0,-.1)))-.035));
  col=mix(col,CANVAS*.35,fill(min(d1,d2),.001));
  col+=DEEP*.06*glowLine(reel,.002)*step(min(d1,d2),0.);
  col+=LIGHT*(l1+l2)*.7+MAIN*(l1+l2)*.3;
  // reflections in the floor
  vec2 pr=vec2(p.x,2.*floorY-p.y);
  float r1,r2; float rd=min(cabinet(pr,c1,r1,1.,t),cabinet(pr,c2,r2,9.,t));
  col+=(LIGHT*(r1+r2)*.12)*step(p.y,floorY)*smoothstep(-.5,floorY,p.y);
  // the thread of light between them
  vec2 a=c1+vec2(.09,.06), b=c2+vec2(-.09,.06);
  float u=clamp((p.x-a.x)/(b.x-a.x),0.,1.);
  float y=mix(a.y,b.y,u)+.06*sin(3.1416*u);
  float dl=abs(p.y-y)*step(a.x,p.x)*step(p.x,b.x)+1e3*(step(p.x,a.x)+step(b.x,p.x));
  float on=smoothstep(1.,2.5,t);
  float flicker=(t>9.2&&t<10.)?step(.4,fract(sin(floor(t*25.)*91.7)*437.)):1.;
  float gap=smoothstep(10.,12.,t);
  float broken=step(gap*.5,abs(u-.5));
  float fadeAfter=1.-smoothstep(10.,13.,t)*smoothstep(.5-gap*.5,.0,abs(u-.5)*0.)*0.;
  float alive=on*flicker*mix(1.,broken*(1.-smoothstep(10.5,13.,t)),step(10.,t));
  col+=mix(DEEP,MAIN,.6)*glowLine(dl,.0018)*.6*alive*fadeAfter;
  // two pulses travel along it
  for(int i=0;i<2;i++){
    float t0=(i==0)?5.5:6.9;
    float pu=clamp((t-t0)/1.,0.,1.);
    if(t<t0||t>t0+1.) continue;
    vec2 pp=vec2(mix(a.x,b.x,pu),mix(a.y,b.y,pu)+.06*sin(3.1416*pu));
    float dp=length(p-pp);
    col+=LIGHT*exp(-dp*dp/.00008)*1.3+MAIN*exp(-dp/.03)*.3;
  }
  return col;
}
