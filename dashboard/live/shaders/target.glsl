// The Buk, the rocket and the scorched earth of the V-BAT's mission in Ukraine Sim (pilot-target.ts).
//// thingVertex
layout(location=0) in vec3 position;
layout(location=1) in vec3 normal;
layout(location=2) in vec4 finish;
uniform mat3 body;
uniform vec3 place;
out vec3 world, facing, own, side;
out vec4 paint;
void main() {
  own = position;
  side = normal;
  world = place+body*position;
  facing = body*normal;
  paint = finish;
  gl_Position = project(world);
}

//// thingFragment
in vec3 world, facing, own, side; // the last two as the model has them
in vec4 paint;
uniform float burnt;
out vec4 color;
void main() {
  if (casting!=0) return;
  vec3 n = normalize(facing), v = normalize(eye-world);
  if (dot(n,v)<0.) n = -n;
  // Look at each side straight on, so that patterns do not smear.
  vec3 to = abs(side);
  vec2 flat2 = to.y>max(to.x,to.z) ? own.xz : to.x>to.z ? own.zy : own.xy;
  float near = 1.-smoothstep(40.,260.,seen(world));
  float dirt = noise(flat2*3.7+own.z)*.5+noise(flat2*13.+own.y*9.)*.5, fine = noise(flat2*41.);
  vec3 base = paint.rgb;
  float green = step(.095,paint.g-paint.b);
  // Three colours in patches with sprayed edges, then seams, rivets and worn edges.
  float patchy = noise(own.xz*.62+own.y*.5+3.)*.65+noise(own.xz*1.45+own.y*1.1+9.)*.35;
  base = mix(base,mix(vec3(.45,.40,.28),vec3(.115,.125,.095),step(.5,noise(own.xz*.31+own.y*.4+21.))),green*(smoothstep(.55,.585,patchy)));
  vec2 plate = flat2/vec2(.93,.62), seam = abs(fract(plate)-.5)*vec2(.93,.62), soft = fwidth(flat2)+.004;
  float line = max(smoothstep(.465-soft.x,.465,seam.x),smoothstep(.31-soft.y,.31,seam.y));
  base *= 1.-.32*green*near*line;
  vec2 stud = vec2(abs(seam.x-.43),abs(fract(flat2.y/.155)-.5)*.155);
  base *= 1.-.3*green*near*(1.-smoothstep(.008,.016,length(stud)))*(1.-smoothstep(.004,.02,soft.x));
  base = mix(base,vec3(.42,.41,.38),green*near*.55*smoothstep(.74,.86,dirt*.75+fine*.25));
  // Mud up to the mudguards, dust on what lies flat, and rust round the louvres.
  float mud = (1.-smoothstep(.35,1.25,own.y+.5*(dirt-.5)));
  base = mix(base,vec3(.27,.215,.15)*(.7+.6*fine),mud*.62);
  base = mix(base,vec3(.46,.42,.33),.2*max(0.,side.y)*smoothstep(.35,.7,dirt));
  base = mix(base,vec3(.3,.17,.09),step(.9,paint.a)*.4*smoothstep(.5,.75,dirt));
  base *= .82+.36*dirt;
  // The sky does not reach under the hull, the frame or between the wheels.
  base *= mix(.42,1.,smoothstep(.1,1.05,own.y+.6*max(0.,side.y)));
  vec3 ash = mix(vec3(.035,.032,.03),vec3(.22,.15,.11),smoothstep(.5,.8,dirt));
  base = mix(base,ash,burnt*.95);
  // Paint has a dull sheen, and what burns glows in its cracks.
  float gloss = pow(max(0.,dot(n,normalize(sun+v))),24.)*(1.-burnt);
  vec3 rgb = shine(base,world,n)+flash(base,world,n)+.16*gloss*sunlight()*lit(world,n);
  rgb += burnt*blast.w*vec3(1.6,.42,.07)*smoothstep(.63,.8,noise(world.xy*2.3+seconds*.3)*.6+noise(world.xz*5.1-seconds*.5)*.4);
  if (ir>.5) color = vec4(vec3(mix(paint.a,.9,burnt)+.06*n.z-.12*mud*(1.-burnt)+.06*(dirt-.5)),1.);
  else color = vec4(air(rgb,world),1.);
}

//// markVertex
//// Flat on the ground: where the launcher keeps out the sky's light, then the scorched earth.
uniform vec3 place;
uniform vec4 spread; // half its width, nothing, how dark, and how hot
out vec2 at;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(-1,-1),vec2(1,-1),vec2(1,1),vec2(-1,-1),vec2(1,1),vec2(-1,1));
void main() {
  at = corners[gl_VertexID];
  vec2 p = place.xy+at*spread.x;
  world = vec3(p,ground(p)+.1);
  gl_Position = project(world);
}

//// markFragment
in vec2 at;
in vec3 world;
uniform vec4 spread;
out vec4 color;
void main() {
  // Soot and earth thrown out in streaks.
  float turn = atan(at.y,at.x), streak = noise(vec2(turn*7.+40.,length(at)*1.6))*.7+noise(vec2(turn*23.+90.,length(at)*3.))*.3;
  float r = length(at)+spread.w*.75*(streak-.5)+.2*(noise(world.xy*1.7)-.5);
  vec3 soil = mix(vec3(.03,.028,.026),vec3(.12,.095,.07),smoothstep(.1,.7,r)*noise(world.xy*3.1));
  vec3 rgb = shine(soil,world,vec3(0.,0.,1.))+flash(soil,world,vec3(0.,0.,1.))*.5;
  color = vec4(ir>.5 ? vec3(spread.w*.8) : air(rgb,world),(1.-smoothstep(.3,.95,r))*spread.z);
}

//// trailVertex
//// The rocket's trail: a strip between two points that faces the camera.
uniform vec3 place, along;
uniform float since;
out vec2 at;
out vec3 world;
const vec2 corners[6] = vec2[6](vec2(0,-1),vec2(1,-1),vec2(1,1),vec2(0,-1),vec2(1,1),vec2(0,1));
void main() {
  at = corners[gl_VertexID];
  vec3 p = place+along*at.x, side = normalize(cross(along,p-eye));
  world = p+side*at.y*(.5+2.2*at.x+max(0.,since)*1.4);
  gl_Position = project(world);
}

//// trailFragment
in vec2 at;
in vec3 world;
uniform float since;
out vec4 color;
void main() {
  float body = noise(world.xy*.35+world.z*.5)*.6+noise(world.xz*1.3)*.4;
  float a = smoothstep(0.,.7,1.-abs(at.y)+.9*(body-.5))*(1.-at.x)*(1.-smoothstep(0.,$TRAIL.,since));
  vec3 rgb = vec3(.86)*(skylight()+.75*sunlight()*(.6+.4*at.y));
  color = vec4(ir>.5 ? vec3(.75) : air(rgb,world),a*.8);
}
