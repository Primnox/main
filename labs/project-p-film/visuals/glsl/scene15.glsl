// ------------------------------------------------------------ scene 15: the web around Earth (pull back, gentle orbit)
const vec2 CITY[28]=vec2[](vec2(-.1,51.5),vec2(2.35,48.9),vec2(13.4,52.5),vec2(37.6,55.8),vec2(-74.,40.7),vec2(-118.2,34.),
  vec2(-87.6,41.9),vec2(-99.1,19.4),vec2(-46.6,-23.5),vec2(-58.4,-34.6),vec2(-77.,-12.),vec2(31.2,30.),vec2(3.4,6.5),
  vec2(36.8,-1.3),vec2(28.,-26.2),vec2(55.3,25.3),vec2(72.8,19.),vec2(77.2,28.6),vec2(77.6,13.),vec2(100.5,13.7),
  vec2(103.8,1.3),vec2(106.8,-6.2),vec2(121.5,31.2),vec2(116.4,39.9),vec2(139.7,35.7),vec2(126.98,37.6),vec2(151.2,-33.9),vec2(-123.1,49.3));
vec3 toSphere(vec2 lonlat, float lon0, float tilt){
  vec2 r=radians(lonlat);
  vec3 v=vec3(cos(r.y)*sin(r.x+lon0),sin(r.y),cos(r.y)*cos(r.x+lon0));
  float c=cos(tilt),s=sin(tilt);
  return vec3(v.x,c*v.y-s*v.z,s*v.y+c*v.z);
}
float appearT(int i){ float x=float(i)/28.; return .8+11.5*pow(x,.65); }
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float R=mix(.5,.34,k);
  float lon0=.6-.25*k-.02*t;
  float tilt=.32;
  vec3 col=CANVAS+stars(uv,t,.05,71.,-50.,1.,.6);
  vec2 q=uv/R; float r2=dot(q,q); float r=sqrt(r2);
  col+=MAIN*exp(-max(r-1.,0.)*24.)*.3*step(1.,r)+DEEP*exp(-max(r-1.,0.)*6.)*.1*step(1.,r);
  if(r2<1.){
    vec3 n=vec3(q,sqrt(1.-r2));
    // back to lon/lat for the land map
    float c=cos(tilt),s=sin(tilt);
    vec3 w=vec3(n.x,c*n.y+s*n.z,-s*n.y+c*n.z);
    vec2 ll=vec2(atan(w.x,w.z)-lon0,asin(w.y));
    ll.x=mod(ll.x+3.1415927,6.2831853)-3.1415927;
    float land=landAt(ll), coast=coastAt(ll,.004);
    col=CANVAS*.6+DEEP*land*.1+MAIN*coast*.22+MAIN*pow(1.-n.z,3.)*.6;
  }
  // cities light up, faster and faster; threads of light link them, lifted a little off the surface
  float web=0.;
  for(int i=0;i<28;i++){
    vec3 a=toSphere(CITY[i],lon0,tilt);
    float ai=smoothstep(appearT(i),appearT(i)+.4,t);
    if(ai>0.&&a.z>-.05){
      float dp=length(uv-a.xy*R);
      col+=(LIGHT*exp(-dp*dp/.000015)*1.3+MAIN*exp(-dp/.012)*.2)*ai*smoothstep(-.05,.2,a.z);
    }
    for(int j=1;j<=2;j++){
      int b=(i*7+j*11)%28;
      float tb=max(appearT(i),appearT(b))+.3;
      float on=smoothstep(tb,tb+.9,t);
      if(on<=0.) continue;
      vec3 B=toSphere(CITY[b],lon0,tilt);
      float om=acos(clamp(dot(a,B),-1.,1.));
      if(om<.02) continue;
      vec2 prev=a.xy*R; float pz=a.z;
      float grow=on;
      for(int m=1;m<=10;m++){
        float f=float(m)/10.*grow;
        vec3 v=(sin((1.-f)*om)*a+sin(f*om)*B)/sin(om);
        v*=1.+.035*sin(3.1416*f)*min(om,1.2);
        vec2 cur=v.xy*R;
        if(v.z>0.&&pz>0.) web=max(web,glowLine(sdSeg(uv,prev,cur),.0016));
        prev=cur; pz=v.z;
      }
    }
  }
  col+=mix(MAIN,LIGHT,.5)*web*.55;
  return col;
}
