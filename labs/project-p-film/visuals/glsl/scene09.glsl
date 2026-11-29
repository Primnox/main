// ------------------------------------------------------------ scene 9: paper and scribes
vec3 pulp(vec2 uv, float t){
  vec3 col=CANVAS*.8;
  float swirl=1.-smoothstep(0.,5.5,t);
  vec2 p=rot(uv,swirl*.8*sin(t*.3));
  vec2 m=ink(p*1.2,t*.06+3.,1.1);
  float fibres=pow(1.-abs(snoise(vec3(p*vec2(12.,5.)+m*1.5,t*.1))),18.);
  // fibres gather and settle into a thin sheet, which is lifted out at the end
  float form=smoothstep(2.,5.5,t);
  float lift=smoothstep(5.3,6.8,t);
  vec2 c=vec2(0.,lift*.25);
  float sd=sdRBox(uv,c,vec2(.32,.2)*(1.-.08*lift),.012);
  sd+=.006*snoise(vec3(uv*28.,4.))+.003*snoise(vec3(uv*70.,5.));          // deckled, uneven edge
  float sheet=smoothstep(.006,-.008,sd);
  float fib=pow(1.-abs(snoise(vec3(uv*vec2(60.,22.),6.))),10.)+pow(1.-abs(snoise(vec3(rot(uv,1.1)*vec2(55.,20.),7.))),10.);
  float tex=.62+.22*fbm(vec3(uv*18.,1.),3)+.16*fib;
  col+=DEEP*m.x*.12*(1.-form*.6)+LIGHT*m.y*.18*(1.-form*.6)+LIGHT*fibres*.05*(1.-form*.7)*smoothstep(.6,.1,length(uv)*.8);
  col=mix(col,col*.5+LIGHT*.26*tex,sheet*form*(1.-lift*.4));
  col+=MAIN*exp(-max(sd,0.)/.02)*.05*form*(1.-lift);
  return col;
}
vec3 desk(vec2 uv, float t){
  float tt=t-6.;
  float k=ease(tt/9.);
  vec2 p=uv/(1.+.12*k)+vec2(.03,-.05)*k;
  float flick=.87+.1*snoise(vec3(t*4.,1.,1.))+.03*snoise(vec3(t*8.,2.,1.));
  vec2 cand=vec2(-.42,-.05);
  float dc=length((p-cand-vec2(0.,.04))*vec2(1.,.85));
  vec3 col=CANVAS*.7+MAIN*exp(-dc/.25)*.12*flick+LIGHT*exp(-dc/.06)*.08*flick;
  // a table: thick top seen slightly from above, and its legs; floor below
  float top=-.12;
  float table=sdBox(p,vec2(-.2,top-.03),vec2(.42,.03));
  table=min(table,min(sdBox(p,vec2(-.58,-.35),vec2(.02,.21)),sdBox(p,vec2(.18,-.35),vec2(.02,.21))));
  float surf=sdBox(p,vec2(-.2,top+.012),vec2(.42,.012));
  col=mix(col,CANVAS*.5,smoothstep(-.53,-.56,p.y));
  col=mix(col,CANVAS*.35,fill(table,.0015));
  col=mix(col,CANVAS*.45+DEEP*.12*exp(-length(p-cand)/.35)*flick,fill(surf,.0015));
  // the page lying on the desk, lines appearing as the scribe writes; it lifts at the end
  float up=smoothstep(13.2,15.,t);
  vec2 pc=vec2(.0,-.105+.03*up);
  vec2 q=p-pc; q.x-=q.y*mix(.9,.75,up); q.y/=mix(.11,.17,up);
  float pg=sdBox(q,vec2(0.),vec2(.12,.1));
  float writ=smoothstep(7.,13.,t);
  float lines=0.;
  for(int j=0;j<6;j++){
    float fj=float(j);
    float ly=.075-fj*.03;
    float reveal=smoothstep(fj/6.,(fj+1.)/6.,writ);
    float lx=-.1+.2*reveal;
    float brk=step(.25,snoise(vec3(q.x*40.,fj,1.))*.5+.5);
    lines=max(lines,glowLine(q.y-ly,.006)*step(q.x,lx)*step(-.1,q.x)*brk);
  }
  float paper=fill(pg,.002);
  col=mix(col,LIGHT*.18*(.7+.3*flick)+MAIN*.05,paper);
  col+=LIGHT*lines*paper*.55+MAIN*exp(-max(pg,0.)/.01)*.04*up;
  // candle
  float stick=sdBox(p,cand-vec2(0.,.038),vec2(.011,.04));
  col=mix(col,CANVAS*.6+LIGHT*.15*smoothstep(-.011,.011,-(p.x-cand.x)),fill(stick,.001));
  col+=tongue(p,cand+vec2(0.,.002),.06,t)*flick;
  // the scribe, seated in profile, writing
  vec2 pos=vec2(.4,-.31);
  float s=.42;
  float wx=.02*sin(t*2.2)+.015*sin(t*5.1);
  Side P=Side(pos,s,-1.,.4,vec2(.36,.47),vec2(.7+wx,.53+.006*sin(t*9.)),2.7,vec2(.33,.4),vec2(.62,.48),2.9,1.3);
  float thin;
  float d=personSide(p,P,t,thin);
  vec2 wrW=pos+vec2(-(.7+wx),.53)*s;
  float quill=min(sdTaper(p,wrW+vec2(-.012,-.01),wrW+vec2(.05,.11),.0015,.004),sdEllipse(p,wrW+vec2(.045,.1),vec2(.008,.03),-.4));
  d=min(d,quill);
  float inside=fill(d,.0015);
  vec2 e=vec2(.0012,0.);
  vec2 nn=normalize(vec2(personSide(p+e.xy,P,t,thin)-d,personSide(p+e.yx,P,t,thin)-d)+1e-7);
  float facing=max(dot(nn,normalize(cand-p)),0.);
  float rim=(1.-smoothstep(0.,.006,-d))*pow(facing,1.5);
  col=mix(col,CANVAS*.25+mix(MAIN,LIGHT,.4)*rim*.5*flick,inside);
  // the stool under the scribe
  float stool=min(sdBox(p,vec2(.41,-.31),vec2(.07,.012)),min(sdBox(p,vec2(.36,-.43),vec2(.008,.12)),sdBox(p,vec2(.46,-.43),vec2(.008,.12))));
  col=mix(col,CANVAS*.3,fill(stool,.0015));
  return col;
}
vec3 scene(vec2 uv, float t){
  vec3 a=(t<7.)?pulp(uv,t):vec3(0.);
  vec3 b=(t>5.8)?desk(uv,t):vec3(0.);
  return dissolveTo(a,b,t,6.,7.);
}
