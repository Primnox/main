// ------------------------------------------------------------ scene 2: galaxies of liquid light (slow pull-back)
// a spiral galaxy made of flowing ink: arms are log-spiral bands with filaments running along them
vec3 galaxy(vec2 p, float r0, float ang, float tilt, float t, float bright, float seed){
  p=rot(p,-ang); p.y/=tilt;
  float r=length(p)/r0;
  if(r>1.6) return vec3(0.);
  float th=atan(p.y,p.x)+t*.035/(r+.3);           // inner parts turn faster
  float lr=log(r+.04);
  float arms=pow(.5+.5*cos(2.*(th-2.1*lr)+seed),2.2);
  vec2 sp=vec2(th-2.1*lr,lr*1.4);                  // coordinates that run along the arms
  vec2 m=ink(vec2(cos(sp.x),sin(sp.x))*.5+vec2(sp.y,0.),t*.03+seed,1.6);
  float fall=smoothstep(1.25,.15,r);
  vec3 c=DEEP*arms*fall*.35+MAIN*arms*m.x*fall*.35+LIGHT*m.y*arms*fall*.9;
  c+=LIGHT*exp(-r*7.)*.9+MAIN*exp(-r*2.6)*.25;      // bright core and bulge
  return c*bright*smoothstep(1.6,.9,r);
}
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float z=1.18-.18*k;                               // pull back
  vec2 p=uv/z;
  vec3 col=CANVAS;
  col+=stars(p/(1.+(z-1.)*.6),t+30.,.035,3.,-50.,1.,.8);
  col+=stars(p/(1.+(z-1.)*1.1),t+30.,.07,9.,-50.,1.,1.);
  // the nebula from clip 1 drifts out to the right as we pull back
  vec2 c1=vec2(.55,.05);
  vec2 m0=ink(p-c1,t*.03+1.75,1.15);
  col+=(DEEP*m0.x*.42+LIGHT*m0.y*.85)*smoothstep(.55,.2,length((p-c1)*vec2(.8,1.2)))*(1.-k)*.5;
  col+=galaxy(p-vec2(-.08,.03),.27,.45,.55,t,1.,0.);
  // more galaxies appear as the frame widens, each a different size
  for(int i=0;i<7;i++){
    float fi=float(i);
    vec2 c=(hash22(vec2(fi,4.))-.5)*vec2(1.9,1.05);
    if(length(c-vec2(-.08,.03))<.38) c*=1.6;
    float sz=.025+.05*hash12(vec2(fi,8.));
    float vis=smoothstep(.15+.5*hash12(vec2(fi,9.)),.95,k+.25);
    col+=galaxy(p-c,sz,6.28*hash12(vec2(fi,2.)),.35+.5*hash12(vec2(fi,3.)),t+fi*10.,.55*vis,fi*1.7);
  }
  return col;
}
