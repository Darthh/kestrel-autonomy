// What the camera makes of a picture: glow, haze round the sun and grain (beam-effects.ts).
//// screen
out vec2 uv;
void main() {
  uv = vec2(gl_VertexID==1 ? 2. : 0., gl_VertexID==2 ? 2. : 0.);
  gl_Position = vec4(uv*2.-1.,0.,1.);
}

//// highlights
in vec2 uv;
uniform sampler2D picture;
out vec4 color;
void main() {
  vec2 px = 1./vec2(textureSize(picture,0));
  vec3 bright = vec3(0.);
  for(int i=0;i<4;i++) {
    vec3 c = texture(picture,uv+(vec2(i&1,i>>1)*2.-1.)*px).rgb;
    // A single non-finite fragment would spread through the entire bloom pyramid.
    if (!any(isnan(c))) bright += clamp(c,0.,5.)*smoothstep(.76,1.1,max(c.r,max(c.g,c.b)));
  }
  color = vec4(bright*.25,1.);
}

//// develop
in vec2 uv;
uniform sampler2D picture, depth, bright;
uniform mat3 previous;
uniform vec3 travel;
uniform float shutter;
uniform vec3 hot, cool; // from the camera: right, up and ahead to a jet's nozzle, and to where its gas has cooled
uniform vec2 heat;      // how thick it is, metres, and how hot
out vec4 color;
float metres(vec2 p) {
  return lens.w/(2.*texture(depth,p).r-1.-lens.z);
}
vec2 projectUV(vec3 p) { return .5+.5*lens.xy*p.xy/p.z; }

// Trace the reflected ray through the current depth image. Where it leaves the image, keep the HDR sky.
vec3 reflected(vec3 base,vec3 p) {
  vec3 dir = normalize(p);
  vec3 normal = vec3(axes[0].z,axes[1].z,axes[2].z);
  float angle = -dot(dir,normal);
  if (angle<.008 || angle>.85) return base;
  vec3 ray = reflect(dir,normal);
  ray.y += .012*(noise(vec2(uv.x*78.,uv.y*540.+seconds))-.5);
  float stepM = max(1.,p.z*.012);
  float t = stepM;
  for (int i=0;i<20;i++) {
    vec3 q = p+ray*t;
    vec2 at = projectUV(q);
    if (q.z<.1 || any(greaterThan(abs(at-.5),vec2(.5)))) break;
    float gap = q.z-metres(at);
    if (gap>0. && gap<stepM+3.) {
      vec4 hit = texture(picture,at);
      if (hit.a>.85) {
        float edge = max(abs(at.x-.5),abs(at.y-.5));
        float strength = (1.-smoothstep(.42,.5,edge))*pow(1.-angle,2.);
        return mix(base,hit.rgb,.72*strength);
      }
    }
    stepM *= 1.36;
    t += stepM;
  }
  return base;
}
// Hot gas bends the light that comes through it: where to look instead, as an offset on the picture.
vec2 shimmer() {
  vec3 ray = normalize(vec3((uv*2.-1.)/lens.xy,1.)), way = cool-hot;
  // The point of the jet's middle line that the ray comes nearest to.
  float a = dot(way,way), b = dot(way,ray), t = clamp((dot(hot,ray)*b-dot(hot,way))/max(a-b*b,1.e-4),0.,1.);
  vec3 p = hot+way*t;
  float off = length(p-ray*dot(p,ray)), wide = heat.x*(1.+2.*t);
  if (heat.y<=0. || p.z<.5 || off>2.*wide || metres(uv)<p.z-heat.x) return vec2(0.);
  float along = t*sqrt(a)/heat.x;
  vec2 cell = vec2(along*1.3-seconds*26.,dot(p-ray*dot(p,ray),vec3(1.))/heat.x*2.2);
  vec2 bend = vec2(noise(cell),noise(cell+37.))-.5;
  // The further behind the gas something lies, the more it wavers: the nozzle itself hardly does.
  return bend*heat.y*heat.x*.22*exp(-off*off/(wide*wide))*(1.-t)*clamp((metres(uv)-p.z)/40.,0.,1.)*lens.xy/p.z;
}
vec3 halo(float level) {
  vec2 r = exp2(level)*.7/vec2(textureSize(bright,0));
  return .25*(textureLod(bright,uv+r,level).rgb+textureLod(bright,uv-r,level).rgb
            +textureLod(bright,uv+vec2(r.x,-r.y),level).rgb+textureLod(bright,uv+vec2(-r.x,r.y),level).rgb);
}
void main() {
  vec4 pixel = texture(picture,uv+shimmer());
  vec3 p = vec3((uv*2.-1.)/lens.xy,1.)*metres(uv);
  // Alpha identifies the aircraft (0), water (.5), and all other surfaces (1).
  vec3 rgb = pixel.rgb;
  if (abs(pixel.a-.5)<.04) rgb = reflected(rgb,p);
  if (shutter>0. && pixel.a>.2) {
    vec3 before = (axes*p+travel)*previous;
    vec2 motion = (projectUV(before)-uv)*shutter;
    float lengthPx = length(motion*vec2(textureSize(picture,0)));
    if (before.z>0. && lengthPx>1.) {
      motion *= min(1.,16./lengthPx);
      vec3 sum = vec3(0.);
      for (int i=0;i<6;i++) {
        vec4 c = texture(picture,uv+motion*((float(i)+.5)/6.-.5));
        sum += c.a<.2 ? rgb : c.rgb;
      }
      rgb = mix(rgb,sum/6.,smoothstep(1.,3.,lengthPx)*.85);
    }
  }
  rgb += .23*halo(.8)+.2*halo(2.6);
  // Roll off bright lamps and sun glints without darkening the midtones.
  vec3 over = max(rgb-.79,0.);
  color = vec4(min(rgb,vec3(.79))+.21*over/(over+.21),1.);
}
