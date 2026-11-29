// ------------------------------------------------------------ more shapes and helpers
float sdBox(vec2 p, vec2 c, vec2 b){ vec2 d=abs(p-c)-b; return length(max(d,0.))+min(max(d.x,d.y),0.); }
float sdRBox(vec2 p, vec2 c, vec2 b, float r){ return sdBox(p,c,b-r)-r; }
float sdSeg(vec2 p, vec2 a, vec2 b){ vec2 pa=p-a, ba=b-a; float h=clamp(dot(pa,ba)/dot(ba,ba),0.,1.); return length(pa-ba*h); }
float fill(float d, float aa){ return smoothstep(aa,-aa,d); }
float glowLine(float d, float w){ return exp(-d*d/(w*w)); }
vec3 dissolveTo(vec3 a, vec3 b, float t, float t0, float t1){ return mix(a,b,smoothstep(t0,t1,t)); }

// world map: lon, lat in radians -> land amount (soft edges), and a coastline from the mask gradient
float landAt(vec2 ll){ return texture(uLand, vec2(ll.x/6.2831853+.5, .5-ll.y/3.1415927)).r; }
float coastAt(vec2 ll, float e){
  float c=landAt(ll);
  float g=abs(landAt(ll+vec2(e,0.))-c)+abs(landAt(ll+vec2(0.,e))-c);
  return clamp(g*3.,0.,1.);
}

// A standing person in profile, facing +x, feet at the origin, height 1. walk=0 stands still.
// Proportions: head ~1/7.5 of height, hips at 0.53, shoulders at 0.82.
float personStand(vec2 p, vec2 pos, float s, float walk, float phase, vec2 handTarget, float reach, float lean){
  vec2 q=(p-pos)/s;
  float w=phase*6.2831853;
  q.y-=.012*walk*cos(2.*w);
  vec2 hip=vec2(0.,.53);
  float d=1e3;
  for(int k=0;k<2;k++){
    float ph=w+float(k)*3.1415927;
    float a=.36*walk*sin(ph);
    float bend=walk*max(0.,sin(ph+1.4))*.6+.05;
    vec2 knee=hip+rot(vec2(0.,-.255),a);
    vec2 ank=knee+rot(vec2(0.,-.245),a-bend);
    vec2 toe=ank+rot(vec2(.075,-.012),a*.3);
    float leg=smin(sdTaper(q,hip,knee,.06,.045),sdTaper(q,knee,ank,.045,.028),.02);
    leg=smin(leg,sdTaper(q,ank,toe,.026,.016),.015);
    d=min(d,leg);
  }
  vec2 qu=hip+rot(q-hip,lean);
  float torso=sdTaper(qu,vec2(0.,.56),vec2(.012,.8),.085,.09);
  torso=smin(torso,sdEllipse(qu,vec2(.0,.58),vec2(.095,.075),0.),.04);
  d=smin(d,torso,.04);
  d=smin(d,sdTaper(qu,vec2(.012,.83),vec2(.02,.88),.035,.032),.03);
  float head=sdEllipse(qu,vec2(.03,.935),vec2(.052,.064),-.15);
  if(abs(head)<.015) head-=.003*(snoise(vec3(qu*40.,phase))*.5+.5);
  d=smin(d,head,.02);
  vec2 sh=vec2(.01,.81);
  for(int k=0;k<2;k++){
    float ph=w+float(k)*3.1415927;
    vec2 el, wr;
    if(reach>0.&&k==0){
      vec2 tgt=rot(handTarget-hip,lean)+hip;
      vec2 dir=tgt-sh; float L=min(length(dir),.5); dir=normalize(dir);
      el=sh+rot(dir,-.35)*L*.52; wr=sh+dir*L;
    } else {
      float a=-.3*walk*sin(ph)+.05;
      el=sh+rot(vec2(0.,-.24),a);
      wr=el+rot(vec2(0.,-.22),a+.25);
    }
    float arm=smin(sdTaper(qu,sh,el,.038,.03),sdTaper(qu,el,wr,.03,.022),.015);
    arm=smin(arm,sdEllipse(qu,wr+normalize(wr-el)*.03,vec2(.024,.017),atan(wr.y-el.y,wr.x-el.x)),.01);
    d=smin(d,arm,.02);
  }
  if(abs(d)<.015) d+=.002*snoise(vec3(q*26.,phase+4.));
  return d*s;
}

// buildings: a dark block with a grid of windows; returns block sdf, writes window light
float building(vec2 p, vec2 c, vec2 half_, vec2 grid, float t, float seed, float tOn0, float tOn1, out float win){
  float d=sdBox(p,c,half_);
  win=0.;
  if(d<0.){
    vec2 q=(p-(c-half_))/(2.*half_);
    vec2 cell=floor(q*grid); vec2 f=fract(q*grid);
    float h=hash12(cell+seed);
    float on=smoothstep(tOn0+(tOn1-tOn0)*h, tOn0+(tOn1-tOn0)*h+.25, t);
    float wr=step(.28,f.x)*step(f.x,.72)*step(.3,f.y)*step(f.y,.7)*step(.35,hash12(cell+seed+3.));
    win=wr*on;
  }
  return d;
}

vec3 starsStatic(vec2 p, float cell, float seed, float bright){ return stars(p,100.,cell,seed,-100.,1.,bright); }
