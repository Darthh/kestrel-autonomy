// The station's 3D terrain (terrain.ts).
//// vertex
//// A textured orthographic terrain mesh. The overlay uses the same camera transform,
//// so aircraft can be plotted at their simulated altitude above the launch datum.
attribute vec3 position;
attribute vec2 uv;
attribute vec4 tint;
varying vec4 foliage;
uniform vec3 center;
uniform vec4 angles;
uniform vec2 scale;
uniform float lens;
varying float rangeM;
varying vec2 world;
varying vec2 texCoord;
void main() {
  vec3 d = position - center;
  float right = d.x * angles.x - d.y * angles.y;
  float forward = d.x * angles.y + d.y * angles.x;
  gl_Position = vec4(right * scale.x, (forward * angles.z + d.z * angles.w) * scale.y,
                     (forward * angles.w - d.z * angles.z) / 12000.0, 1.0);
  rangeM = 0.;
  world = position.xy;
  if(lens > 0.) {
    float depth = forward * angles.w - d.z * angles.z;
    gl_Position = vec4(right * lens, (forward * angles.z + d.z * angles.w) * lens * scale.y,
                       depth * 1.0001 - 0.4, depth);
    rangeM = depth;
  }
  texCoord = uv;
  foliage = tint;
}

//// fragment
precision highp float;
varying vec2 texCoord;
varying vec4 foliage;
uniform sampler2D basemap;
uniform sampler2D water;
uniform float showWater;
uniform float seconds;
uniform float sea;
uniform vec4 vessel;
varying float rangeM;
varying vec2 world;
float grain(vec2 position) {
  vec3 p = fract(vec3(position.xyx) * .1031);
  p += dot(p, p.yzx + 33.33);
  return fract((p.x + p.y) * p.z);
}
float noise(vec2 xy) {
  vec2 id = floor(xy);
  vec2 f = smoothstep(vec2(0.), vec2(1.), fract(xy));
  return mix(mix(grain(id),grain(id+vec2(1.,0.)),f.x),mix(grain(id+vec2(0.,1.)),grain(id+vec2(1.)),f.x),f.y);
}
void main() {
  vec4 base = texture2D(basemap, texCoord);
  vec4 ink = texture2D(water, texCoord);
  vec3 color = mix(base.rgb, ink.rgb, ink.a * showWater);
  if (foliage.a > 0.) {
    color = foliage.rgb;
  } else if (sea > .5) {
    // Offset the crests at several scales so the water does not tile.
    float swellFactor = clamp((sea - 1.) / 5., 0., 1.);
    vec2 drift = vec2(.17,-.11)*seconds*(1.+swellFactor);
    vec2 flow = world*vec2(.24,.44)+drift;
    float swell = noise(flow*.18 - drift*.4);
    float ripples = noise(flow + vec2(swell*2.,swell));
    float chop = mix(ripples,noise(3.6*flow-drift),.32);
    float glint = smoothstep(.62,.86,chop+.07*swell);
    color = mix(vec3(.042,.205,.24),vec3(.19,.423,.49),.55*swell+.45*chop);
    color += vec3(.38,.44,.46)*glint*(1.-smoothstep(90.,490.,rangeM))*(.32+swellFactor);
    // Widen the wake in deck coordinates. The same wave field breaks up the foam.
    vec2 offset = world - vessel.xy;
    float aft = -dot(offset, vessel.zw);
    float lateral = abs(dot(offset, vec2(vessel.w,-vessel.z)));
    float line = abs(lateral-6.-.145*aft + 2.7*(chop-.5));
    float wake = smoothstep(-12.,-2.,aft)*(1.-smoothstep(6.,95.,aft))
               * (1.-smoothstep(.2,2.7+.035*max(0.,aft),line));
    float froth = smoothstep(6.,15.,aft)*(1.-smoothstep(14.,55.,aft))*(1.-smoothstep(1.,7.,lateral));
    color = mix(color,vec3(.84,.96,.95),max(wake,froth*.45)*smoothstep(.26,.72,chop));
    color = mix(color,vec3(.44,.60,.68),smoothstep(45.,900.,rangeM));
  } else if (rangeM > 0.) {
    float light = .93 + .07*cos(seconds*.009);
    float shade = smoothstep(.4,.9,noise(world*.003+vec2(.004*seconds,.008*seconds)));
    float detail = .19*noise(world*.62)+.17*noise(world*.14)+.14*noise(world*.037);
    detail += (.18*noise(world*3.3)-.09)*(1.-smoothstep(50.,300.,rangeM));
    color = (color-.32)*1.14+.32;
    color *= light*(.80+detail-.21*shade);
  }
  float air = 1.-exp(-.00038*max(0.,rangeM-35.));
  float fade = mix(air,1.,smoothstep(1300.,3900.,rangeM));
  gl_FragColor = vec4(mix(color,vec3(.78,.84,.88),fade),foliage.a>0. ? foliage.a : 1.);
}
