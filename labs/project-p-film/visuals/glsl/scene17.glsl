// ------------------------------------------------------------ scene 17: the student asks (almost still)
vec2 bez(vec2 a, vec2 b, vec2 c, vec2 d, float s){ float u=1.-s; return u*u*u*a+3.*u*u*s*b+3.*u*s*s*c+s*s*s*d; }
vec3 scene(vec2 uv, float t){
  float k=ease(t/15.);
  vec2 p=uv/(1.+.04*k);
  vec3 col=CANVAS*.75;
  // the window on the right, night sky and stars beyond
  vec2 wc=vec2(.55,.17); vec2 wh=vec2(.2,.2);
  float win=sdBox(p,wc,wh);
  vec3 sky=CANVAS*.7+DEEP*.06*smoothstep(-.1,.4,p.y)+stars(p,t,.035,81.,-50.,1.,.9);
  col=mix(col,sky,fill(win,.0015));
  float frame=min(abs(p.x-wc.x),abs(p.y-wc.y))-.004;
  col=mix(col,CANVAS*.4,fill(max(frame,win),.001));
  col=mix(col,CANVAS*.45,fill(abs(win)-.006,.001));
  // the laptop: a screen of flowing lavender light, the glow on the desk
  vec2 lc=vec2(.06,-.12);
  vec2 q=p-lc; q.x+=q.y*.12;
  float scr=sdRBox(q,vec2(0.),vec2(.17,.105),.006);
  vec2 m=ink(q*2.2,t*.08+4.,1.6);
  col+=MAIN*exp(-max(scr,0.)/.12)*.12;
  col=mix(col,MAIN*.42+LIGHT*m.y*.6+DEEP*m.x*.25,fill(scr,.0012));
  float deskY=-.235;
  col=mix(col,CANVAS*.45+MAIN*exp(-length((p-vec2(lc.x,deskY))*vec2(1.,3.))/.25)*.15,smoothstep(deskY+.002,deskY-.002,p.y));
  float base=sdRBox(p,vec2(lc.x,deskY+.008),vec2(.19,.008),.004);
  col=mix(col,CANVAS*.3+MAIN*.05,fill(base,.001));
  // the student, from behind, edges lit by the screen
  float d=personBack(p,vec2(-.14,-.83),.98,.06,2.2,t);
  float chair=sdRBox(p,vec2(-.14,-.48),vec2(.17,.05),.02);
  float inside=fill(min(d,chair),.0015);
  float rim=(1.-smoothstep(0.,.007,-d))*step(d,0.)*smoothstep(.0,.25,p.y+.25);
  col=mix(col,CANVAS*.25+mix(MAIN,LIGHT,.4)*rim*.6,inside);
  // a thread of light rises from the screen and drifts out through the window
  vec2 A=lc+vec2(.07,.09), B=vec2(.2,.3), C=vec2(.4,.05), D=vec2(.85,.3);
  float head=smoothstep(3.5,12.5,t);
  float best=1e3, along=0.;
  vec2 prev=A;
  for(int i=1;i<=24;i++){
    float s=float(i)/24.*head;
    vec2 cur=bez(A,B,C,D,s);
    float dd=sdSeg(p,prev,cur);
    if(dd<best){ best=dd; along=s; }
    prev=cur;
  }
  float tail=smoothstep(head-.6,head,along);
  col+=LIGHT*glowLine(best,.0022)*tail*step(.001,head)+MAIN*glowLine(best,.012)*.15*tail*step(.001,head);
  vec2 hp=bez(A,B,C,D,head);
  float dh=length(p-hp);
  col+=(LIGHT*exp(-dh*dh/.00004)+MAIN*exp(-dh/.03)*.2)*step(.001,head)*smoothstep(15.,12.5,t);
  return col;
}
