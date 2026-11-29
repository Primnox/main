// ------------------------------------------------------------ scene 11: books across the world (slow rise, looking down)
// destinations in the order printed books reached them; lon, lat in degrees
const vec2 PLACES[22]=vec2[](vec2(8.3,50.),vec2(2.35,48.9),vec2(12.5,41.9),vec2(12.3,45.4),vec2(-.1,51.5),vec2(4.9,52.4),
  vec2(-3.7,40.4),vec2(-9.1,38.7),vec2(21.,52.2),vec2(14.4,50.1),vec2(29.,41.),vec2(37.6,55.8),vec2(31.2,30.),vec2(-5.,34.),
  vec2(72.8,19.),vec2(-99.1,19.4),vec2(-77.,-12.),vec2(121.,14.6),vec2(139.7,35.7),vec2(116.4,39.9),vec2(18.4,-33.9),vec2(-43.2,-22.9));
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  vec3 col=CANVAS*.8;
  // pages lift off a stack and rise like birds, turning into points of light
  if(t<6.){
    for(int i=0;i<10;i++){
      float fi=float(i);
      float t0=.2+fi*.35;
      float a=clamp((t-t0)/3.2,0.,1.);
      if(a<=0.) continue;
      vec2 c=vec2(-.05+.5*(hash12(vec2(fi,1.))-.5)*a,-.35+a*.75)+vec2(.04*sin(t*2.+fi),0.);
      float flap=.5+.5*sin(t*9.+fi*2.);
      float sz=mix(.028,.003,smoothstep(.35,.9,a));
      vec2 q=uv-c;
      // a page as two leaves opening and closing like wings
      float wing=min(sdTaper(q,vec2(0.),vec2(-sz,sz*.6*(flap-.4)),sz*.18,sz*.1),sdTaper(q,vec2(0.),vec2(sz,sz*.6*(flap-.4)),sz*.18,sz*.1));
      float fadeOut=1.-smoothstep(4.5,6.,t);
      col+=(LIGHT*fill(wing,.0012)*.5+MAIN*exp(-max(wing,0.)/.012)*.22)*fadeOut;
    }
    // a stack of printed pages: thin pale sheets with a lit top edge
    float stack=sdBox(uv,vec2(-.05,-.42),vec2(.11,.03));
    float sheets=glowLine(fract((uv.y+.45)/.005)-.5,.22);
    float topE=glowLine(uv.y-(-.39),.0025)*step(abs(uv.x+.05),.11);
    float fadeS=1.-smoothstep(3.5,5.,t);
    col=mix(col,LIGHT*.07+LIGHT*sheets*.1,fill(stack,.0015)*fadeS);
    col+=(LIGHT*topE*.35+MAIN*exp(-max(stack,0.)/.03)*.05)*fadeS;
  }
  // looking down on a dark map of the world, the lights spread out from Mainz
  float mapIn=smoothstep(3.5,6.,t);
  if(mapIn>0.){
    float zoom=mix(.33,1.05,ease(smoothstep(3.5,15.,t)));
    vec2 centre=mix(vec2(10.,48.),vec2(15.,15.),ease(smoothstep(3.5,15.,t)));
    vec2 ll=vec2(uv.x*200.*zoom+centre.x,uv.y*200.*zoom+centre.y);       // degrees
    vec2 r=radians(ll);
    float land=landAt(r);
    float coast=coastAt(r,.003);
    vec3 map=CANVAS*.75+DEEP*land*.07+MAIN*coast*.3;
    vec2 g=fract(ll/15.); float grat=max(glowLine(min(g.x,1.-g.x),.004),glowLine(min(g.y,1.-g.y),.004));
    map+=DEEP*grat*.05;
    float tm=t-5.;
    for(int i=1;i<22;i++){
      vec2 dst=PLACES[i];
      float dist=length(dst-PLACES[0]);
      float tA=1.+dist/22.+.3*float(i)/22.;
      float a=clamp((tm-tA+1.6)/1.6,0.,1.);
      if(a<=0.) continue;
      vec2 cur=mix(PLACES[0],dst,a);
      float dd=sdSeg(ll,PLACES[0],cur)/zoom;
      map+=MAIN*glowLine(dd,.35)*.22*(1.-.5*a);
      float dp=length(ll-cur)/zoom;
      map+=LIGHT*exp(-dp*dp/.6)*.9+MAIN*exp(-dp/2.)*.15*a;
    }
    float d0=length(ll-PLACES[0])/zoom;
    map+=LIGHT*exp(-d0*d0/.8)*1.2;
    col=mix(col,map,mapIn);
  }
  return col;
}
