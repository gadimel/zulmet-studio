#version 330
// Zülmət — the scene. One fragment shader draws everything:
// black eclipse with corona, the hooded smoke entity with slit-pupil ember eyes and a mouth that
// glows when it speaks, drifting smoke, ground fog, three candles, rising embers and ash.
uniform vec2  u_res;
uniform float u_time;
uniform float u_amp;      // voice loudness 0..1 (mouth, eyes)
uniform float u_blink;    // 1 = eyes open, 0 = closed
uniform float u_hit;      // sting loudness 0..1 (corona flare, red flash)
uniform float u_zoom;     // camera push-in
uniform vec2  u_shake;
uniform float u_glitch;   // 0..1 horizontal slice tear
uniform float u_fade;     // 0..1 global fade from black
uniform float u_seed;
uniform float u_eyes;     // eyes kept visible after the fade (end card)
uniform vec3  c_void, c_fog, c_corona, c_eyes, c_candle, c_blood;
out vec4 fragColor;

float hash(vec2 p){ p = fract(p*vec2(123.34, 456.21)); p += dot(p, p+45.32+u_seed); return fract(p.x*p.y); }
float noise(vec2 p){
  vec2 i = floor(p), f = fract(p);
  vec2 u = f*f*(3.0-2.0*f);
  return mix(mix(hash(i), hash(i+vec2(1,0)), u.x), mix(hash(i+vec2(0,1)), hash(i+vec2(1,1)), u.x), u.y);
}
float fbm(vec2 p){
  float v = 0.0, a = 0.5;
  mat2 r = mat2(0.8, -0.6, 0.6, 0.8);
  for(int i=0;i<5;i++){ v += a*noise(p); p = r*p*2.03 + 1.7; a *= 0.5; }
  return v;
}
float fbm3(vec2 p){
  float v = 0.0, a = 0.5;
  mat2 r = mat2(0.8, -0.6, 0.6, 0.8);
  for(int i=0;i<3;i++){ v += a*noise(p); p = r*p*2.03 + 1.7; a *= 0.5; }
  return v;
}
float smin(float a, float b, float k){ float h = clamp(0.5+0.5*(b-a)/k, 0.0, 1.0); return mix(b, a, h) - k*h*(1.0-h); }

const vec2 HEAD = vec2(0.0, 0.165);

// signed distance to the entity (negative inside)
float entity(vec2 p, float t, out float smokeEdge){
  vec2 q = p - HEAD;
  // hood: ellipse that narrows to a soft point at the top
  vec2 h = q; h.x *= 1.0 + max(h.y, 0.0)*3.0;
  float dHead = (length(h/vec2(0.086, 0.118)) - 1.0)*0.086;
  // cloak: shoulders then a long robe
  float y = p.y;
  float w = 0.072 + 0.078*smoothstep(0.095, -0.01, y) + 0.065*smoothstep(-0.01, -0.5, y);
  float dCloak = max(abs(p.x) - w, y - 0.085);
  float d = smin(dHead, dCloak, 0.045);
  // smoky edges, more toward the bottom and the shoulders
  float edge = 0.012 + 0.03*smoothstep(0.05, -0.45, y) + 0.012*smoothstep(0.02, 0.10, abs(p.x));
  float n = fbm(p*vec2(7.0, 5.0) + vec2(0.0, -t*0.32)) - 0.5;
  float n2 = fbm3(p*vec2(16.0, 9.0) + vec2(t*0.05, -t*0.6)) - 0.5;
  smokeEdge = edge;
  return d + n*edge*2.0 + n2*edge*0.7;
}

vec3 candle(vec2 p, vec2 base, float height, float t, float id, inout vec3 light){
  vec3 col = vec3(0.0);
  float fl = 0.85 + 0.15*noise(vec2(t*9.0 + id*13.0, id)) + 0.08*sin(t*23.0 + id*5.0);
  vec2 top = base + vec2(0.0, height);
  // wax body
  vec2 b = p - (base + vec2(0.0, height*0.5));
  float dBody = length(max(abs(b) - vec2(0.0165, height*0.5), 0.0)) - 0.002;
  float body = smoothstep(0.0015, -0.0015, dBody);
  float lit = clamp(1.0 - (top.y - p.y)/height, 0.0, 1.0);
  float drip = smoothstep(0.75, 0.95, noise(vec2(b.x*260.0, id*7.0)))*smoothstep(0.0, 0.5, lit);
  vec3 wax = mix(vec3(0.03, 0.02, 0.015), vec3(0.70, 0.48, 0.28), pow(lit, 9.0)*1.1 + drip*0.2) * fl;
  wax *= 0.35 + 0.65*pow(smoothstep(0.0165, 0.0, abs(b.x)), 0.6);  // round shading
  col += wax*body;
  // wick + flame (teardrop that sways)
  vec2 f = p - (top + vec2(0.0, 0.021));
  f.x -= sin(t*6.0 + id*4.0)*0.0022*(f.y + 0.02)*40.0;
  float df = length(f/vec2(0.0072, 0.021 + 0.003*sin(t*11.0+id)));
  float core = smoothstep(1.0, 0.25, df);
  vec3 flame = mix(c_candle*1.4, vec3(1.0, 0.95, 0.85)*1.8, smoothstep(0.7, 0.1, df));
  flame = mix(flame, vec3(0.25, 0.35, 1.0), smoothstep(-0.006, -0.02, f.y)*0.5); // blue base
  col += flame*core*fl;
  float halo = exp(-length(p - top - vec2(0.0, 0.02))*32.0);
  col += c_candle*halo*0.55*fl;
  light += c_candle*exp(-length(p - top)*5.5)*0.28*fl;
  return col*(1.0 - body*0.0);
}

void main(){
  vec2 uv = (gl_FragCoord.xy - 0.5*u_res)/u_res.y;
  // glitch: torn horizontal slices
  if(u_glitch > 0.0){
    float band = floor(uv.y*38.0 + floor(u_time*24.0)*3.1);
    float g = step(0.72, hash(vec2(band, floor(u_time*24.0))));
    uv.x += g*(hash(vec2(band, 2.0)) - 0.5)*0.06*u_glitch;
  }
  vec2 p = uv/u_zoom + u_shake;
  float t = u_time;

  // ---- background: void, cold fog lit from behind the head
  vec3 col = c_void;
  float fogN = fbm(p*2.2 + vec2(t*0.015, -t*0.03));
  float back = exp(-length((p - HEAD)*vec2(1.0, 0.75))*3.2);
  col += c_fog*back*(0.05 + 0.22*fogN*fogN);
  // faint vertical shafts
  col += c_fog*0.025*pow(fbm3(vec2(p.x*9.0, t*0.05)), 3.0)*smoothstep(-0.4, 0.4, p.y);

  // ---- eclipse behind the entity
  vec2 e = p - HEAD - vec2(0.0, 0.015);
  float R = 0.168;
  float r = length(e);
  float ang = atan(e.y, e.x);
  float dr = r - R;
  float streaks = fbm(vec2(ang*3.0 + t*0.04, r*6.0 - t*0.1));
  float streaks2 = noise(vec2(ang*24.0 - t*0.07, 1.0));
  float corona = exp(-max(dr, 0.0)*(34.0 - 12.0*streaks))*(0.35 + 0.55*streaks*streaks) + 0.10*exp(-max(dr,0.0)*6.0)*pow(streaks2,3.0);
  float ring = exp(-abs(dr)*520.0)*1.3;
  float redRing = exp(-max(dr,0.0)*90.0)*step(0.0,dr);
  float flare = 1.0 + u_hit*1.6 + u_amp*0.25;
  vec3 coronaCol = mix(c_corona, c_blood*1.3, clamp(u_hit*0.8, 0.0, 0.8)*smoothstep(0.0, 0.08, dr));
  float disc = smoothstep(0.0, -0.002, dr);
  col = mix(col, c_void*0.3, disc);
  col += coronaCol*(corona*step(0.0, dr)*0.55 + ring)*flare*0.7;
  col += c_blood*redRing*0.45*flare;

  // ---- smoke around the entity
  float smokeEdge;
  float d = entity(p, t, smokeEdge);
  vec2 sp = p*vec2(2.6, 2.0) + vec2(0.0, -t*0.09);
  sp += vec2(fbm3(sp + t*0.05), fbm3(sp + 3.1 - t*0.04))*0.9;
  float smoke = pow(fbm(sp), 2.2);
  float nearBody = smoothstep(0.17, 0.0, d)*(1.0 - smoothstep(0.0, -0.01, d));
  vec3 lightAt = c_fog*0.45*exp(-length(p - HEAD)*3.0) + c_corona*0.25*exp(-abs(length(p - HEAD) - R)*9.0);

  // candles add warm light to smoke and floor
  vec3 candleLight = vec3(0.0);
  vec3 candles = vec3(0.0);
  candles += candle(p, vec2(-0.238, -0.50), 0.165, t, 1.0, candleLight);
  candles += candle(p, vec2( 0.236, -0.50), 0.205, t, 2.0, candleLight);
  candles += candle(p, vec2( 0.198, -0.52), 0.085, t, 3.0, candleLight);

  // old stone wall, seen only where light reaches it
  vec2 sw = p*vec2(5.0, 8.5) + vec2(fbm3(p*6.0)*0.25, 0.0);
  sw.x += step(1.0, mod(floor(sw.y), 2.0))*0.5;
  vec2 cell = fract(sw), cid = floor(sw);
  float mortar = smoothstep(0.0, 0.07, cell.x)*smoothstep(1.0, 0.93, cell.x)*smoothstep(0.0, 0.10, cell.y)*smoothstep(1.0, 0.90, cell.y);
  float rough = fbm3(p*40.0 + cid)*0.6 + 0.4*hash(cid);
  float stone = mix(1.0, mortar, 0.75)*(0.35 + 0.65*rough)*(0.7 + 0.3*hash(cid + 9.0));
  vec3 wallLight = candleLight*candleLight*6.0 + c_fog*0.03*back;
  col += wallLight*stone*0.45*(1.0 - disc);
  col += (lightAt*0.7 + candleLight)*smoke*nearBody*0.9;
  // ground fog
  float gf = fbm(p*vec2(1.6, 5.0) + vec2(t*0.04, 0.0));
  col += (c_fog*0.10 + candleLight*0.9)*gf*smoothstep(-0.18, -0.5, p.y);

  // ---- the entity itself
  float inside = smoothstep(0.003, -0.003, d);
  float folds = fbm3(vec2(p.x*14.0, p.y*3.0 - t*0.05));
  vec3 body = c_void*0.35 + c_fog*0.018*folds + candleLight*0.06*smoothstep(-0.05, -0.45, p.y);
  col = mix(col, body, inside);
  // rim light from the corona on the upper silhouette
  float rim = exp(-abs(d)*160.0)*(1.0 - smoothstep(-0.002, 0.02, d));
  float nearRing = exp(-abs(length(p - HEAD - vec2(0.0,0.015)) - R)*14.0);
  col += c_corona*rim*nearRing*0.55*flare*smoothstep(-0.1, 0.12, p.y);
  // hood opening: faint fold line around the face void
  vec2 fo = (p - HEAD - vec2(0.0, -0.012))/vec2(0.058, 0.080);
  float fd = abs(length(fo) - 1.0)*0.058;
  float fold = exp(-fd*260.0)*smoothstep(-0.07, 0.02, p.y - HEAD.y)*inside;
  col += c_fog*fold*0.22*(0.6+0.4*fbm3(p*30.0 + t*0.1));
  float faceVoid = smoothstep(1.0, 0.85, length(fo));
  col *= 1.0 - faceVoid*0.6;

  // ---- face: slit-pupil ember eyes, glowing mouth
  vec3 eyeCol = vec3(0.0);
  for(int s=-1; s<=1; s+=2){
    vec2 ep = HEAD + vec2(0.033*float(s), 0.004);
    vec2 l = p - ep;
    float a = 0.32*float(s);                 // angry slant
    l = mat2(cos(a), -sin(a), sin(a), cos(a))*l;
    float open = max(u_blink, 0.02);
    float ed = length(l/vec2(0.0175, 0.0062*open));
    float coreE = smoothstep(1.0, 0.35, ed);
    float slit = smoothstep(0.0009, 0.0028, abs(l.x)) ;
    float glow = exp(-length(l*vec2(1.0, 1.6))*55.0)*0.55 + exp(-length(l)*18.0)*0.10;
    float pow_e = (0.85 + 0.55*u_amp + 0.4*u_hit)*open;
    vec3 ecol = mix(c_eyes, vec3(1.0, 0.92, 0.7), smoothstep(0.8, 0.0, ed));
    vec3 ec = ecol*coreE*mix(0.25, 1.0, slit)*1.6*pow_e + c_eyes*glow*pow_e;
    col += ec; eyeCol += ec;
  }
  {
    vec2 m = p - HEAD - vec2(0.0, -0.058);
    float jag = 0.55 + 0.45*noise(vec2(m.x*160.0, t*12.0));
    float hgt = (0.0003 + u_amp*0.0055)*jag*smoothstep(0.026, 0.0, abs(m.x));
    m.y -= 0.004*sin(m.x*140.0 + 1.0)*0.4 + abs(m.x)*0.12;
    float md = abs(m.y)/max(hgt, 0.0003);
    float mouth = smoothstep(1.0, 0.0, md)*smoothstep(0.031, 0.012, abs(m.x));
    col += mix(c_eyes, c_blood*1.5, 0.45)*mouth*(0.05 + 1.7*u_amp);
    col += c_eyes*exp(-length(m*vec2(1.0, 3.0))*45.0)*u_amp*0.35;
  }

  // ---- thin smoke drifting in front of the entity (depth)
  float fs = pow(fbm(p*vec2(1.7, 3.2) + vec2(t*0.05, -t*0.025)), 3.2);
  col += (c_fog*0.35 + candleLight*1.2)*fs*0.55*smoothstep(0.1, -0.35, p.y);

  // ---- candles in front
  col += candles;

  // ---- embers and ash rising
  for(int k=0;k<3;k++){
    float fk = float(k);
    float sc = 9.0 + fk*7.0;
    vec2 q = p*sc + vec2(fk*13.1, t*(0.55 + fk*0.25)*-1.0) ;
    q.y += t*(0.9 + fk*0.4);
    vec2 id = floor(q), fq = fract(q) - 0.5;
    float h1 = hash(id + fk*7.0), h2 = hash(id + 3.3 + fk);
    vec2 off = vec2(h1 - 0.5, h2 - 0.5)*0.6 + vec2(sin(t*1.3 + h1*20.0)*0.12, 0.0);
    float pd = length(fq - off);
    float isEmber = step(0.78, h1);
    float live = step(0.55, h2);
    float tw = 0.5 + 0.5*sin(t*(3.0 + h1*5.0) + h2*30.0);
    float sz = 0.045 + 0.04*h2;
    float dot_ = smoothstep(sz, 0.0, pd)*live*tw;
    col += mix(c_fog*0.22, c_candle*1.4, isEmber)*dot_*(0.5 + 0.5*isEmber)/(1.0 + fk*0.6);
  }

  // ---- grade: red flash on hits, flicker, vignette, gentle tone map
  col += c_blood*u_hit*0.05*smoothstep(0.9, 0.1, length(uv));
  float flick = 0.97 + 0.03*noise(vec2(t*14.0, 2.0));
  col *= flick;
  float vig = smoothstep(1.05, 0.25, length(uv*vec2(1.25, 0.95)));
  col *= mix(0.35, 1.0, vig);
  col = col/(1.0 + col*0.55);
  col = pow(col, vec3(0.95, 1.0, 1.04));
  vec3 eyesT = eyeCol/(1.0 + eyeCol*0.55);
  col = col*u_fade + eyesT*max(0.0, u_eyes - u_fade)*vig;
  fragColor = vec4(col, 1.0);
}
