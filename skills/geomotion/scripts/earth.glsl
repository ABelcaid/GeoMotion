#version 330
in vec2 screen;
out vec4 frag;
uniform vec3 eye, side, up, fw, center;
uniform float t, dist, focal;
uniform vec2 nearTile, farTile;
uniform vec4 bounds;
uniform sampler2D earth, cloud, coarse, fine, detail;
const float pi=3.14159265;
const float R=6371.;
float hash(vec2 p){
 vec3 q=fract(vec3(p.xyx)*.1031);
 q+=dot(q,q.yzx+33.33);
 return fract((q.x+q.y)*q.z);
}
vec2 geo(vec3 p){return degrees(vec2(atan(p.x,p.y),asin(clamp(p.z,-1.,1.))));}
vec2 merc(vec2 ll){return vec2(.5+ll.x/360.,.5-log(tan(.78539816+radians(clamp(ll.y,-85.,85.))*.5))/(2.*pi));}
vec2 tile(vec2 m,vec2 corner,float scale){
 vec2 p=m*scale-corner;
 p.x=mod(p.x+scale*.5-4.,scale)-scale*.5+4.;
 return p/8.;
}
float weight(vec2 q){return 1.-smoothstep(.35,.485,max(abs(q.x-.5),abs(q.y-.5)));}
float terrain(vec2 m){
 vec2 q=tile(m,nearTile,2048.),r=tile(m,farTile,256.);
 float h=textureLod(coarse,r,0.).r*weight(r);
 return mix(h,textureLod(fine,q,0.).r,weight(q));
}
void main(){
 vec3 dir=normalize(fw*focal+side*screen.x+up*screen.y);
 vec3 sun=normalize(center*.77-side*.88+up*.45);
 float along=dot(-eye,dir);
 float impact=length(cross(eye,dir))/R;
 float alt=impact-1.;
 vec3 limb=normalize(eye+dir*along);
 float light=max(.09,dot(limb,sun)+.43);
 vec3 glow=vec3(.22,.61,1.);
 vec3 col=vec3(.002,.005,.014)+vec3(.03,.065,.12)*exp(-max(alt,0.)*4.)*light;
 vec2 pix=(screen*960.+vec2(t*3.,t*2.))/4.;
 col+=smoothstep(.992,1.,hash(floor(pix)))*exp(-2.8*length(fract(pix)-.5))*smoothstep(.03,.3,alt);
 col+=glow*light*(.27*exp(-max(alt,0.)*55.)+.78*exp(-max(alt,0.)*280.));
 if(alt<0.){
  float z=sqrt(1.-impact*impact);
  float reach=along-z*R;
  vec3 p=normalize(eye+dir*reach);
  vec2 ll=geo(p);
  float local=1.-smoothstep(320.,1450.,dist);
  if(dist<1450.) {
   // Solve the ray / displaced surface intersection at local ranges.
   float lift=0.;
   for(int j=0;j<6;j++){
    float h=max(terrain(merc(ll)),0.);
    lift=mix(lift,min(h*.00165,dist*.26)*local/max(.38,z),.54);
    ll=geo(normalize(eye+dir*(reach-lift)));
   }
  }
  vec2 q=vec2(.5+ll.x/360.,.5-ll.y/180.);
  vec2 m=merc(ll),r=tile(m,farTile,256.),f=tile(m,nearTile,2048.);
  vec3 base=texture(earth,q).rgb;
  float farH=texture(coarse,r).r;
  float nearH=texture(fine,f).r;
  float a=weight(r)*(1.-smoothstep(900.,3200.,dist));
  float b=weight(f)*(1.-smoothstep(150.,550.,dist));
  float h=mix(farH,nearH,b);
  float water=1.-smoothstep(-.05,.065,base.r-base.b);
  float coast=1.-smoothstep(.05,2.,h);
  float sea=mix(water,coast,a);
  vec3 sand=vec3(.48,.43,.29);
  vec3 soil=mix(base,sand,water*a);
  vec2 loc=(ll-bounds.xy)/(bounds.zw-bounds.xy);
  vec3 rgb=texture(detail,loc).rgb;
  float mask=smoothstep(.028,.18,length(rgb));
  float amount=1.-smoothstep(.18,.495,length(loc-.5));
  float green=smoothstep(.03,.20,soil.g-soil.r);
  soil=mix(soil,soil*vec3(1.14,.77,.92),a*green);
  soil=mix(soil,rgb,amount*a*step(-180.,bounds.x)*mask);
  float st=mix(1./65536.,1./524288.,b);
  float dx=terrain(m+vec2(st,0.))-terrain(m-vec2(st,0.));
  float dy=terrain(m+vec2(0.,st))-terrain(m-vec2(0.,st));
  float slope=(dx-.53*dy)/(st*80000000.*max(.15,cos(radians(ll.y))));
  soil*=1.+clamp(slope*2.3,-.46,.54)*a;
  soil+=a*vec3(.009,.019,.041);
  float deep=max(0.,-farH);
  vec3 ocean=mix(vec3(.035,.137,.262),vec3(.034,.286,.379),a*exp(-deep/560.));
  ocean+=a*vec3(.02,.14,.125)*exp(-deep/52.);
  ocean+=.032*local*(texture(cloud,m*39.+t*.001).r-.22);
  base=mix(soil,ocean,sea);
  float nd=dot(p,sun);
  float density=.18+.82*smoothstep(110.,1750.,dist);
  // Blend weather layers in intensity to avoid sliding clouds during zooms.
  vec2 offset=vec2(-t*.00017,0.);
  vec2 localUV=(m*256.-farTile-vec2(4.))*.045+vec2(.36,.47)+offset*5.;
  float cl=mix(texture(cloud,localUV).r,texture(cloud,q+offset).r,smoothstep(95.,640.,dist));
  base*=1.-density*.28*texture(cloud,q+offset-vec2(.0008,.0004)).r;
  base=mix(base,vec3(1.,.995,.976),min(1.,cl*1.16)*density);
  float day=smoothstep(-.17,.42,nd);
  vec3 lit=base*(.08+day*(.65+.48*max(0.,nd)))*vec3(1.03,1.,.97);
  lit=mix(lit,vec3(.12,.4,.86)*light,.55*pow(1.-z,3.6)*density);
  lit+=glow*.56*exp(-z*9.)*light*density+vec3(.01,.025,.048)*day*density;
  col=mix(lit,col,smoothstep(-.002,0.,alt));
 }
 col=(col-.38)*1.08+.39;
 col+=vec3(.008,.02,.038)*(1.-col);
 col*=1.035-.19*dot(screen,screen);
 frag=vec4(col+(hash(screen*960.+floor(t*30.))-.5)*.013,1.);
}
