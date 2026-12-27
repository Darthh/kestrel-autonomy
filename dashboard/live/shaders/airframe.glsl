// The aircraft of the hangar, the station's map and the pictures of the fleet (airframes.ts).
//// vertex
attribute vec3 position,normal;
attribute vec4 finish;
uniform mat3 basis;
uniform vec3 offset,pivot,axis;
uniform vec2 turn,iris; // about the axis: cosine and sine; and of a nozzle: how far its petals reach, and by what share they open
uniform vec2 scale;
uniform float perspective;
varying vec3 N;
varying vec4 paint;
varying vec3 skin;
vec3 rotate(vec3 p){ return p*turn.x + cross(axis,p)*turn.y + axis*dot(axis,p)*(1.-turn.x); }
void main(){
  vec3 own = position;
  if(iris.y!=0. && own.x<0.) own.yz *= 1.-iris.y*own.x/iris.x;
  skin = position+pivot;
  vec3 p = basis*(rotate(own)+pivot) + offset;
  N=basis*rotate(normal);
  paint=finish;
  if(perspective>0.) gl_Position=vec4(p.xy*scale,p.z*1.0005-.08,p.z);
  else gl_Position=vec4(p.xy*scale,p.z*.08,1.);
}

//// wear
//// Years of service on a fighter's skin, by where it lies on the aircraft in metres: streaks along the airflow, clouds of faded
//// paint, panels that were replaced, grit, and sheets that are not quite flat between their frames. Metal is stained by heat.
//// `near` is 0 where a pixel is too large for the finest of it. Needs hash(vec3) and noise(vec2).
void wear(vec3 m,float near,bool metal,inout vec3 base,inout float rough,inout vec3 n) {
  float around = m.y*1.3+m.z;
  float streak = noise(vec2(m.x*.8,around*13.)), cloud = noise(vec2(m.x*1.3+m.y,around*1.6)), grit = noise(vec2(m.x*70.,around*70.));
  vec3 bend = vec3(noise(vec2(m.x*2.6,around*2.1)),noise(vec2(m.x*2.6+17.,around*2.1)),noise(vec2(m.x*2.6,around*2.1+31.)))-.5;
  if (metal) {
    float heat = noise(vec2(m.x*4.3,around*2.2));
    base *= mix(vec3(1.05,.98,.87),vec3(.86,.94,1.07),smoothstep(.25,.75,heat))*(.86+.28*streak)*(1.+(grit-.5)*.16*near);
    rough = clamp(rough+(cloud-.5)*.22+(grit-.5)*.12*near,.08,.95);
    n = normalize(n+bend*.05);
    return;
  }
  float patch_ = hash(vec3(floor(vec2(m.x/.66,around/.47)),4.));
  base *= 1.+(streak-.5)*.075+(cloud-.5)*.08+(patch_-.5)*.045+(grit-.5)*.07*near;
  rough = clamp(rough+(cloud-.5)*.18+(streak-.5)*.10+(patch_-.5)*.06,.12,.95);
  n = normalize(n+bend*.022+(vec3(grit,streak,cloud)-.5)*.012*near);
}

//// fragment
precision highp float;
varying vec3 N;
varying vec4 paint;
varying vec3 skin;
uniform float glass,worn;
float hash(vec3 p){ p=fract(p*vec3(.1031,.1030,.0973)); p+=dot(p,p.yxz+33.33); return fract((p.x+p.y)*p.z); }
float noise(vec2 p){
  vec2 i=floor(p),f=fract(p);
  f*=f*(3.-2.*f);
  return mix(mix(hash(vec3(i,1.)),hash(vec3(i+vec2(1.,0.),1.)),f.x),mix(hash(vec3(i+vec2(0.,1.),1.)),hash(vec3(i+1.,1.)),f.x),f.y);
}
$wear
const vec3 l=normalize(vec3(.55,.88,-.46));
// What a shiny surface sees of the studio: a pale ceiling over a dark floor, the key light and a tall strip light.
vec3 studio(vec3 r,float rough){
  vec3 up=mix(vec3(.60,.64,.68),vec3(.17,.25,.36),smoothstep(0.,1.,r.y));
  vec3 down=mix(vec3(.21,.20,.19),vec3(.05,.055,.06),smoothstep(0.,.9,-r.y));
  float soft=.04+.75*rough;
  vec3 c=mix(down,up,smoothstep(-soft,soft,r.y));
  c+=vec3(2.5,2.35,2.1)*smoothstep(.93-.45*rough,.985,dot(r,l))*(1.-.7*rough);
  c+=vec3(.75,.85,1.)*(1.-smoothstep(.12,.30+.3*rough,abs(r.x+.72)))*smoothstep(-.35,.1,r.y)*(1.-smoothstep(.6,1.,r.y));
  return c;
}
void main(){
  vec3 n=normalize(N),base=paint.rgb;
  float rough=fract(paint.a);
  if(worn>0.) wear(skin*4.8,.6,paint.a>=2.,base,rough,n); // about the metres of every fighter
  float diffuse=max(0.,dot(n,l));
  float rim=pow(1.-abs(n.z),3.);
  float gloss=pow(max(0.,dot(n,normalize(l+vec3(0.,0.,-1.)))),mix(64.,10.,rough));
  float fill=max(0.,dot(n,normalize(vec3(-.78,.42,-.24))));
  vec3 light=vec3(.28,.32,.38)+.26*fill+vec3(1.04,.95,.84)*diffuse;
  vec3 c=base*light+vec3(.23*gloss+.06*rim);
  if(paint.a>=1.){
    vec3 seen=studio(reflect(vec3(0.,0.,1.),n),rough);
    float edge=pow(1.-abs(n.z),5.);
    if(paint.a>=2.) c=mix(base,vec3(1.),edge*.6)*(seen*1.15+.12*light);
    else c+=seen*(.075+.55*edge);
  }
  gl_FragColor=vec4(pow(c,vec3(1./2.2)),1.);
  if(glass>0.){
    // A tinted pane: more of a mirror the flatter one looks along it.
    float edge=pow(1.-abs(n.z),3.);
    vec3 seen=studio(reflect(vec3(0.,0.,1.),n),.05)*(.06+.5*edge)+vec3(.5*gloss);
    float a=clamp(.30+.5*edge+.4*gloss,0.,1.);
    gl_FragColor=vec4(pow(paint.rgb*light+seen/a,vec3(1./2.2))*a,a);
  }
}
