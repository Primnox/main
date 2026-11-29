// ------------------------------------------------------------ scene 3: young Earth, then into the water, first life
vec3 planet(vec2 p, vec2 c, float R, float t){
  vec2 q=(p-c)/R; float r2=dot(q,q);
  vec3 col=vec3(0.);
  float r=sqrt(r2);
  col+=MAIN*exp(-max(r-1.,0.)*28.)*.35*step(1.,r)+DEEP*exp(-max(r-1.,0.)*7.)*.12*step(1.,r);  // atmosphere halo
  if(r2<1.){
    vec3 n=vec3(q,sqrt(1.-r2));
    float lon=atan(n.x,n.z)+t*.04, lat=asin(n.y);
    vec2 m=ink(vec2(lon*.9,lat*1.2),t*.04+2.,1.3);                 // oceans flowing as slow veins
    float fres=pow(1.-n.z,3.);
    float lit=.35+.65*smoothstep(-.3,.8,dot(n,normalize(vec3(-.6,.4,.5))));
    col=CANVAS*.6+DEEP*m.x*.12*lit+MAIN*m.y*.45*lit+MAIN*fres*.7+LIGHT*pow(1.-n.z,8.)*.5;
  }
  return col;
}
vec3 underwater(vec2 uv, float t){
  float tt=t-8.;
  vec3 col=CANVAS*.8+DEEP*.08*smoothstep(-.5,.5,uv.y);
  // light from the surface above, in slow shafts
  float shafts=pow(max(snoise(vec3(uv.x*4.+uv.y*1.2,tt*.15,1.)),0.),2.)*smoothstep(-.4,.5,uv.y);
  col+=DEEP*shafts*.25;
  vec2 m=ink(uv*vec2(1.,1.4)+vec2(0.,tt*.01),tt*.03+5.,1.8);
  col+=DEEP*m.x*.06+MAIN*m.y*.12;
  // the first cells: membranes, soft cytoplasm, a nucleus; each drifts and pulses
  for(int i=0;i<9;i++){
    float fi=float(i);
    vec2 c=(hash22(vec2(fi,11.))-.5)*vec2(1.5,.85)+vec2(.02*sin(tt*.3+fi),.015*tt+.01*cos(tt*.4+fi*2.));
    float R=.025+.035*hash12(vec2(fi,12.));
    float pulse=.75+.25*sin(tt*(1.1+.4*hash12(vec2(fi,13.)))+fi*2.);
    vec2 d=uv-c;
    float ang=atan(d.y,d.x);
    float rr=length(d)/R*(1.+.06*snoise(vec3(cos(ang),sin(ang),tt*.5+fi)));
    float memb=exp(-pow((rr-1.)*9.,2.));
    float cyto=smoothstep(1.,.2,rr)*.35;
    float nuc=exp(-pow(length(d-R*.25*vec2(cos(fi),sin(fi)))/(R*.28),2.));
    float a=smoothstep(.0,2.,tt-hash12(vec2(fi,14.))*2.5);
    col+=(MAIN*memb*.8+DEEP*cyto+LIGHT*nuc*.7)*pulse*a+MAIN*exp(-rr*1.4)*.08*pulse*a;
  }
  return col;
}
vec3 scene(vec2 uv, float t){
  // push in and down through the thin atmosphere (accelerating), then below the surface
  float a=ease(t/9.6);                 // starts still, glides in, settles into the haze: no lurch
  float z=1.+a*7.;
  vec2 target=vec2(-.12,-.24);
  vec2 p=uv/z+target*(1.-1./z);
  vec3 sky=CANVAS+stars(uv/(1.+a*.5),t+60.,.06,23.,-50.,1.,.7)*(1.-a);
  vec3 col=sky+planet(p,vec2(0.,-.02),.3,t);
  // entering the haze of the atmosphere, then the water
  float haze=smoothstep(6.6,8.4,t)*smoothstep(10.,8.5,t);
  col=mix(col,DEEP*.18,haze*.8);
  return dissolveTo(col,underwater(uv,t),t,8.,9.6);
}
