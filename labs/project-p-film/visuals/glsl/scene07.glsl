// ------------------------------------------------------------ scene 7: fields and the first city (slow rise)
const float CAMH=.12;
float sprout(vec2 q, float g, float seed){
  // a young grain shoot: four or five thin blades curving out of one point
  if(g<=0.) return 1e3;
  float s=1e3;
  for(int b=0;b<5;b++){
    float fb=float(b);
    float a=(fb-2.)*.28+.15*(hash12(vec2(seed,fb))-.5);
    float L=g*(.65+.35*hash12(vec2(seed,fb+9.)));
    vec2 mid=vec2(sin(a)*L*.45,L*.55);
    vec2 tip=vec2(sin(a)*L*1.15+sign(a)*.06*L,L*.95);
    s=min(s,min(sdTaper(q,vec2(0.),mid,.022,.016),sdTaper(q,mid,tip,.016,.004)));
  }
  return s;
}
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  float hy=mix(.42,-.06,k);                       // the camera rises; the horizon sinks in frame
  float dusk=smoothstep(3.,14.,t);
  float sh=clamp((uv.y-hy)/.6,0.,1.);
  vec3 col=mix(mix(LIGHT*.22,MAIN*.1,dusk),mix(DEEP*.07,DEEP*.02,dusk),pow(sh,.45));
  col+=stars(uv,t,.05,41.,6.,9.,.5)*smoothstep(hy+.05,hy+.4,uv.y);
  // the first city rises along the horizon: low houses and two stepped towers
  float win=0., city=1e3;
  // low flat-roofed mud-brick houses, packed close, with one small lit opening each
  for(int i=0;i<34;i++){
    float fi=float(i);
    float x=-.95+fi*.057+.015*hash12(vec2(fi,1.));
    float hgt=(.006+.011*hash12(vec2(fi,2.)))*smoothstep(4.5+3.*abs(x),6.5+3.*abs(x),t);
    float w=.022+.014*hash12(vec2(fi,3.));
    float b=sdBox(uv,vec2(x,hy+hgt),vec2(w,hgt));
    city=min(city,b);
    vec2 o=vec2(x+(hash12(vec2(fi,4.))-.5)*w,hy+hgt*.8);
    float on=smoothstep(10.+4.*hash12(vec2(fi,5.)),10.4+4.*hash12(vec2(fi,5.)),t)*step(.004,hgt);
    win=max(win,fill(sdBox(uv,o,vec2(.0035,.0028)),.0006)*on);
  }
  // two stepped temple towers (ziggurats) with a ramp up the front
  for(int j=0;j<2;j++){
    float x=(j==0)?-.24:.33;
    float sc=(j==0)?1.:.8;
    float grow=smoothstep(6.+float(j),10.+float(j),t);
    for(int s=0;s<3;s++){
      float fs=float(s);
      float hh=.022*sc*grow;
      float yb=hy+fs*.044*sc*grow;
      float b=sdBox(uv,vec2(x,yb+hh),vec2((.11-fs*.032)*sc,hh));
      city=min(city,b);
    }
    float ramp=sdTaper(uv,vec2(x,hy),vec2(x,hy+.12*sc*grow),.012*sc,.006*sc);
    city=min(city,ramp);
    float shrine=smoothstep(11.5,12.5,t)*grow;
    win=max(win,fill(sdBox(uv,vec2(x,hy+.122*sc*grow),vec2(.006,.004)*sc),.0006)*shrine);
  }
  col=mix(col,CANVAS*.55+DEEP*.03,fill(city,.0012));
  col+=LIGHT*win*.85+MAIN*win*.3;
  if(uv.y<hy){
    // dark earth, flowing faint ink in the furrows, rows of sprouts spreading outward
    float z=CAMH/max(hy-uv.y,1e-4);
    float gx=uv.x*z;
    vec2 m=ink(vec2(gx*1.5,z*1.2),t*.04,1.2);
    col=CANVAS*.55+DEEP*m.x*.05+MAIN*m.y*.18*smoothstep(3.,.5,z);
    float rowSp=.22;
    float i0=floor(z/rowSp);
    for(int r=-1;r<=2;r++){
      float zr=(i0+float(r))*rowSp;
      if(zr<.05) continue;
      float yb=hy-CAMH/zr;
      float sc=1./zr;
      float x=uv.x*zr;
      float cell=floor(x/.16);
      for(int c=0;c<=1;c++){
        float cc=cell+float(c);
        float sx=(cc+.3+.4*hash12(vec2(cc,zr*7.)))*.16;
        float g=smoothstep(.6+1.4*abs(sx)+.25*zr,2.6+1.4*abs(sx)+.25*zr,t)*(.7+.3*hash12(vec2(cc,zr)));
        vec2 q=(uv-vec2(sx/zr,yb))/(.1*sc);
        float d=sprout(q*1.6,g,cc+zr)*.1*sc/1.6;
        float a=fill(d,.0008);
        float lit=smoothstep(.0,.5,g);
        col=mix(col,CANVAS*.3+DEEP*.1*lit*(1.-dusk*.6),a);
        col+=MAIN*exp(-max(d,0.)/.0015)*.06*lit*step(0.,d)*(1.-dusk*.5);
      }
    }
    col=mix(col,DEEP*.06,smoothstep(2.5,9.,z));   // haze toward the horizon
  }
  return col;
}
