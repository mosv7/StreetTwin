import * as THREE from 'three';
import { OrbitControls } from 'three/addons/controls/OrbitControls.js';
import { mergeGeometries } from 'three/addons/utils/BufferGeometryUtils.js';

const viewport = document.querySelector('#street-viewport');
const lighting = document.querySelector('#scene-light');
const cameraButtons = ['scene-left', 'scene-right', 'scene-reset'].map(id => document.getElementById(id));
const clamp = THREE.MathUtils.clamp;
const vec = (x, y, z) => new THREE.Vector3(x, y, z);
const color = value => new THREE.Color(value);

function createNeighborhood(renderer) {
  const scene = new THREE.Scene();
  const camera = new THREE.PerspectiveCamera(39, 1, 0.15, 240);
  const orbit = new OrbitControls(camera, renderer.domElement);
  orbit.enablePan = false;
  orbit.enableZoom = false;
  orbit.minPolarAngle = 0.78;
  orbit.maxPolarAngle = 1.49;
  orbit.minAzimuthAngle = -0.68;
  orbit.maxAzimuthAngle = 0.68;
  orbit.rotateSpeed = 0.52;
  // Keep vertical scrolling available on touchscreens.
  renderer.domElement.style.touchAction = 'pan-y';
  renderer.setPixelRatio(Math.min(devicePixelRatio || 1, 1.65));
  renderer.shadowMap.enabled = true;
  renderer.shadowMap.type = THREE.PCFSoftShadowMap;
  renderer.shadowMap.autoUpdate = false;
  renderer.toneMapping = THREE.ACESFilmicToneMapping;
  renderer.toneMappingExposure = 1.15;
  scene.fog = new THREE.FogExp2(0xdbe1cf, 0.012);

  let seed = 3571;
  function random() {
    seed = (Math.imul(seed, 1664525) + 1013904223) >>> 0;
    return seed / 4294967296;
  }
  const materials = new Map(), batches = new Map();
  function material(tint) {
    if (typeof tint !== 'number') return tint;
    if (!materials.has(tint)) materials.set(tint, new THREE.MeshStandardMaterial({color:tint, roughness:0.84}));
    return materials.get(tint);
  }
  const unitBox = new THREE.BoxGeometry();
  const leafShape = new THREE.IcosahedronGeometry(1, 1);
  const matrix = new THREE.Matrix4();
  function add(shape, tint, x, y, z, w=1, h=1, d=1, rx=0, ry=0, rz=0) {
    const mat = material(tint);
    const geometry = shape.index ? shape.toNonIndexed() : shape.clone();
    matrix.compose(vec(x,y,z), new THREE.Quaternion().setFromEuler(new THREE.Euler(rx,ry,rz)), vec(w,h,d));
    geometry.applyMatrix4(matrix);
    if (!batches.has(mat)) batches.set(mat, []);
    batches.get(mat).push(geometry);
  }
  const box = (t,x,y,z,w,h,d,rotation=0) => add(unitBox,t,x,y,z,w,h,d,0,0,rotation);
  function post(t,x,y,z,height,radius,topRadius=radius) {
    const geo = new THREE.CylinderGeometry(topRadius,radius,height,10);
    add(geo,t,x,y+height/2,z);
    geo.dispose();
  }
  function limb(t,from,to,r1,r2) {
    const delta = to.clone().sub(from);
    const geo = new THREE.CylinderGeometry(r2,r1,delta.length(),9);
    geo.applyQuaternion(new THREE.Quaternion().setFromUnitVectors(vec(0,1,0),delta.normalize()));
    const mid = from.clone().lerp(to,0.5);
    add(geo,t,mid.x,mid.y,mid.z);
    geo.dispose();
  }
  function texture(draw, width=128, height=width) {
    const canvas=document.createElement('canvas');
    canvas.width=width; canvas.height=height;
    draw(canvas.getContext('2d'),width,height);
    const map=new THREE.CanvasTexture(canvas);
    map.colorSpace=THREE.SRGBColorSpace;
    return map;
  }
  const asphalt = texture((ctx,w,h) => {
    ctx.fillStyle='#5b5e60';ctx.fillRect(0,0,w,h);
    for (let i=0;i<11500;i++) {
      ctx.fillStyle=random()<0.5?'rgba(255,248,232,.115)':'rgba(14,20,34,.14)';
      ctx.fillRect(random()*w,random()*h,1.2,1);
    }
  },256);
  asphalt.wrapS=asphalt.wrapT=THREE.RepeatWrapping;
  asphalt.repeat.set(18,2);
  const road=new THREE.Mesh(new THREE.PlaneGeometry(155,6.6),new THREE.MeshStandardMaterial({map:asphalt,roughness:0.96}));
  road.rotation.x=-Math.PI/2;road.receiveShadow=true;scene.add(road);
  box(0x748953,0,-0.23,-3,180,.4,145);
  for(const side of [-1,1]) {
    box(0xc7bca7,0,0.08,side*4.56,150,.2,2.5);
    box(0xd9d1bd,0,.11,side*3.37,150,.24,.22);
    for(let x=-57;x<58;x+=2.3) box(0x9a9a8a,x,.184,side*4.56,.026,.01,2.25);
    box(0xe3dfcd,0,.017,side*2.98,150,.012,.065);
  }
  for(let x=-68;x<70;x+=5) if(Math.abs(x+7)>3) box(0xe4d8ad,x,.02,0,2,.012,.105);
  for(let z=-2.7;z<3;z+=.73) box(0xebe4d6,-7.3,.023,z,2.2,.012,.36);

  const trim=0xf1e4c8, timber=0x614d3d, steel=0x344442, roofs=[0xac593d,0x80514a,0x52676b,0xae6345];
  const glass=new THREE.MeshStandardMaterial({color:0x76969d,emissive:0xffba66,emissiveIntensity:0,roughness:.32});
  const coolGlass=new THREE.MeshStandardMaterial({color:0x627e89,emissive:0x839eae,emissiveIntensity:0,roughness:.4});
  function windowAt(x,y,z,width,height,shade,lit,shutters) {
    box(trim,x,y,z,width+.19,height+.18,.13);
    box(lit?glass:coolGlass,x,y,z+.075,width,height,.045);
    box(0x525950,x,y,z+.11,.055,height,.05);
    box(0x525950,x,y+.05,z+.11,width,.055,.05);
    box(trim,x,y-height/2-.11,z+.08,width+.34,.12,.26);
    if(shutters) for(const s of [-1,1]) {
      box(shade,x+s*(width*.5+.255),y,z,.33,height+.05,.11);
      for(let k=-1;k<=1;k++) box(0x43594e,x+s*(width*.5+.255),y+k*height*.26,z+.07,.26,.035,.045);
    }
  }
  function roof(x,y,z,w,d,pitch,tint) {
    const rise=pitch*w*.5, edge=x-w/2;
    const triangle=new THREE.Shape().moveTo(0,0).lineTo(w,0).lineTo(w/2,rise).closePath();
    const gable=new THREE.ExtrudeGeometry(triangle,{depth:d,bevelEnabled:false});
    add(gable,trim,edge,y,z-d/2);gable.dispose();
    for(const sign of [-1,1]) {
      const angle=-sign*Math.atan(pitch), width=(w*.5+.28)*Math.sqrt(1+pitch*pitch);
      box(tint,x+sign*(w*.25+.13),y+rise*.5-.04,z,width,.22,d+.64,angle);
      for(let i=1;i<=5;i++) {
        const dist=(w*.5+.20)*i/5;
        box(tint,x+sign*dist,y+rise-dist*pitch+.075,z,.078,.095,d+.64,angle);
      }
      box(trim,x+sign*(w*.25+.13),y+rise*.5-.13,z+d/2+.34,width,.15,.11,angle);
    }
    box(tint,x,y+rise+.09,z,.34,.18,d+.83);
  }
  const walls=[0xc69775,0xf0d7ae,0xafbdac,0xddad8b,0xe7ceb2,0xb9c5c2];
  function house(x,z,index,far=false) {
    const w=5.65+(index%3)*.55,d=4.65+(index%2)*.85;
    const tall=index%3!==0, h=tall?4.75:3.25, front=z+d/2;
    const wall=walls[index%walls.length], roofColor=roofs[index%roofs.length];
    const shutter=[0x4b695e,0x54697b,0x79594c][index%3];
    box(0xa4977e,x,.25,z,w+.24,.45,d+.22);
    box(wall,x,h/2+.35,z,w,h,d);
    roof(x,h+.35,z,w,d,.52+(index%2)*.1,roofColor);
    box(wall,x+w*.27,h+1.33,z-.64,.59,1.8,.64);
    box(0x755e4e,x+w*.27,h+2.22,z-.64,.76,.18,.79);
    box(trim,x,h+.24,front+.04,w+.17,.16,.18);
    if(far) return;
    const door=x+(index%2?-.25:.32)*w;
    box(trim,door,1.42,front+.05,1.17,2.18,.15);
    box(shutter,door,1.4,front+.15,.96,2.03,.08);
    box(coolGlass,door,1.77,front+.2,.58,.65,.04);
    box(0xc2a163,door+.33,1.29,front+.2,.08,.09,.06);
    const wx=x+(index%2?.2:-.18)*w;
    windowAt(wx,1.76,front+.06,1.25,1.24,shutter,index%3!==1,true);
    if(tall) for(const offset of [-.26,.26]) windowAt(x+offset*w,3.87,front+.06,.98,1.02,shutter,true,true);
    windowAt(x,h+.72,front+.06,.61,.47,shutter,false,false);
    for(const side of [-1,1]) for(const offset of [-.20,.24]) {
      box(trim,x+side*(w/2+.03),2.04,z+offset*d,.11,1.38,.95);
      box(coolGlass,x+side*(w/2+.095),2.06,z+offset*d,.04,1.20,.77);
    }
    box(0xa99077,door,.22,front+.53,1.63,.3,.95);
    box(0xcbb89d,door,.115,(front-5.68)/2,1.2,.12,Math.abs(-5.68-front));
    box(roofColor,door,2.63,front+.41,1.64,.16,.85);
    for(const s of [-1,1]) box(timber,door+s*.64,2.39,front+.28,.09,.47,.13);
    for(const s of [-1,1]) {
      const left=s<0?x-w*.57:door+.8, right=s<0?door-.8:x+w*.57;
      if(right-left<.25) continue;
      box(0xc4b799,(left+right)/2,.52,-5.85,right-left,.69,.22);
      for(let u=left;u<=right+.01;u+=1.6) box(trim,u,.55,-5.85,.21,.93,.28);
    }
    for(let i=0;i<4;i++) {
      const lx=wx+(i-1.5)*.57;
      add(leafShape,0x547446,lx,.55,front+.48,.53,.49+random()*.2,.54);
    }
  }
  for(let i=0;i<12;i++) house((i-5.5)*9.05,-11.4-(i%3)*.55,i);
  for(let i=0;i<18;i++) house((i-8.5)*8.5,-24-(i%4)*1.85,i+4,true);

  function tree(x,z,scale=1,slim=false) {
    const y=.14, h=scale*(slim?4.2:4.0);
    post(0x665343,x,y,z,h*.79,.17*scale,.108*scale);
    if(slim) {
      add(leafShape,0x395e47,x,h*.78,z,.75*scale,h*.69,.74*scale);
      add(leafShape,0x547453,x+.08,h*1.05,z,.54*scale,h*.38,.51*scale);
      return;
    }
    const palette=[0x4a704c,0x688552,0x769058,0x578063,0x899a5c];
    const tint=palette[Math.floor(random()*palette.length)];
    for(let i=0;i<8;i++) {
      const angle=i*2.4, dist=(i===0?0:.65+random()*.42)*scale;
      const px=x+Math.cos(angle)*dist, pz=z+Math.sin(angle)*dist, py=h*.81+random()*scale;
      if(i<4) limb(0x675842,vec(x,h*.4,z),vec(px,py,pz),.10*scale,.048*scale);
      const r=(.83+random()*.42)*scale;
      add(leafShape,tint,px,py,pz,r,r*(.96+random()*.35),r,random(),random(),0);
    }
  }
  for(let i=-5;i<=5;i++) {
    tree(i*9.05+.1,-7.4-Math.abs(i%2)*.6,.96+random()*.27,Math.abs(i%3)===0);
    tree(i*11+4,-18.4,1.2+random()*.5);
  }
  for(let i=0;i<50;i++) tree((random()-.5)*140,-33-random()*13,1.25+random(),i%4===0);
  for(let i=-4;i<5;i++) add(leafShape,0x748875,i*20,-3,-56-random()*11,22+random()*9,8+random()*6,14,0,random(),0);
  for(let x=-26;x<32;x+=18) {
    for(let i=0;i<4;i++) box(0x927355,x,.72,-4.95+i*.105,1.55,.08,.088);
    for(let i=0;i<3;i++) box(0x927355,x,.96+i*.16,-5.05,1.55,.1,.075);
    for(const s of [-1,1]) box(steel,x+.56*s,.52,-4.84,.075,.55,.43);
  }
  function car(x,z,tint) {
    box(tint,x,.57,z,2.94,.52,1.31);
    box(tint,x-.12,.98,z,1.68,.40,1.20);
    for(const side of [-1,1]) {
      box(coolGlass,x-.12,1.00,z+side*.606,1.45,.28,.03);
      box(tint,x-.18,1.00,z+side*.627,.075,.34,.036);
      for(const end of [-1,1]) {
        const geo=new THREE.CylinderGeometry(.29,.29,.18,14);
        add(geo,0x303839,x+end*.92,.36,z+side*.63,1,1,1,Math.PI/2);geo.dispose();
      }
      box(trim,x+1.48,.62,z+side*.43,.04,.13,.27);
      box(0xae4c40,x-1.48,.62,z+side*.43,.04,.13,.25);
    }
  }
  car(8,-2.13,0xb58760);car(-19,-2.15,0x557775);car(25,-2.16,0x9aaba8);

  const haloMap=texture((ctx,w,h)=>{
    const grad=ctx.createRadialGradient(w/2,h/2,0,w/2,h/2,w/2);
    grad.addColorStop(0,'#fff');grad.addColorStop(.10,'rgba(255,235,179,.9)');
    grad.addColorStop(.3,'rgba(255,193,95,.29)');grad.addColorStop(1,'rgba(255,165,57,0)');
    ctx.fillStyle=grad;ctx.fillRect(0,0,w,h);
  });
  const lamps=[-12,0,12].map((x,index)=>{
    const z=-3.9, h=5.12;
    post(0x676e68,x,.18,z,.31,.28,.24);post(steel,x,.35,z,h,.125,.072);
    limb(steel,vec(x,h-.22,z),vec(x,h+.31,z+.46),.074,.067);
    limb(steel,vec(x,h+.31,z+.46),vec(x,h+.34,z+1.35),.067,.057);
    box(steel,x,h+.32,z+1.46,.40,.17,.73);
    const lens=new THREE.MeshStandardMaterial({color:0xffeed2,emissive:0xffc277,emissiveIntensity:0});
    box(lens,x,h+.223,z+1.49,.35,.055,.63);
    const light=new THREE.SpotLight(0xffcb83,0,17,.91,.78,1.65);
    light.position.set(x,h+.17,z+1.49);light.target.position.set(x,0,z+3.25);scene.add(light,light.target);
    const glow=new THREE.Sprite(new THREE.SpriteMaterial({map:haloMap,transparent:true,opacity:0,depthWrite:false,blending:THREE.AdditiveBlending}));
    glow.position.copy(light.position);glow.scale.set(1.52,1.52,1);scene.add(glow);
    const plate=texture((ctx,w,h)=>{
      ctx.fillStyle='#234840';ctx.fillRect(0,0,w,h);
      ctx.strokeStyle='#d9dcc0';ctx.lineWidth=4;ctx.strokeRect(3,3,w-6,h-6);
      ctx.fillStyle='#fff8dc';ctx.textAlign='center';ctx.textBaseline='middle';ctx.font='bold 70px Arial';
      ctx.fillText('0'+(index+1),w/2,h*.54);
    },128,96);
    const sign=new THREE.Mesh(new THREE.PlaneGeometry(.56,.42),new THREE.MeshBasicMaterial({map:plate}));
    sign.position.set(x,3.45,z+.13);scene.add(sign);
    return {light,lens,glow};
  });
  for(const [mat,parts] of batches) {
    const merged=mergeGeometries(parts);
    const mesh=new THREE.Mesh(merged,mat);mesh.castShadow=true;mesh.receiveShadow=true;scene.add(mesh);
    parts.forEach(part=>part.dispose());
  }
  const skyDay=color(0x72abc9), skyNight=color(0x0b193c);
  const horizonDay=color(0xece8d3),horizonNight=color(0x405573);
  const skyUniforms={top:{value:skyDay.clone()}, horizon:{value:horizonDay.clone()}, night:{value:0}};
  const sky=new THREE.Mesh(new THREE.SphereGeometry(160,32,16),new THREE.ShaderMaterial({
    side:THREE.BackSide, depthWrite:false, uniforms:skyUniforms,
    vertexShader:'varying vec3 dir; void main(){dir=position;gl_Position=projectionMatrix*modelViewMatrix*vec4(position,1.);}',
    fragmentShader:`
      varying vec3 dir;uniform vec3 top,horizon;uniform float night;
      float hash(vec2 p){return fract(sin(dot(p,vec2(127.1,311.7)))*43758.5453);}
      float noise(vec2 p){vec2 i=floor(p),f=fract(p);f=f*f*(3.-2.*f);return mix(mix(hash(i),hash(i+vec2(1,0)),f.x),mix(hash(i+vec2(0,1)),hash(i+1.),f.x),f.y);}
      void main(){
        vec3 v=normalize(dir);float y=max(v.y,0.);vec3 c=mix(horizon,top,smoothstep(-.025,.29,y));
        vec2 uv=v.xz/max(.08,y+.10);
        float cloud=noise(uv*2.3)*.53+noise(uv*5.4)*.29+noise(uv*13.)*.18;
        c=mix(c,vec3(.96,.91,.79),smoothstep(.54,.8,cloud)*.40*(1.-night)*smoothstep(.00,.09,y));
        float s=length(v-normalize(vec3(-.78,.202,-1.)));float m=length(v-normalize(vec3(.20,.19,-1.)));
        c+=vec3(1.,.74,.39)*(exp(-s*14.)*.58+(1.-smoothstep(.030,.034,s))*2.)*(1.-night);
        c+=vec3(.76,.85,1.)*(exp(-m*38.)*.25+(1.-smoothstep(.017,.019,m))*1.8)*night;
        vec2 grid=vec2(atan(v.x,-v.z),asin(v.y))*175.;float star=hash(floor(grid));
        c+=vec3(.7,.82,1.)*night*step(.973,star)*(1.-smoothstep(.03,.19,length(fract(grid)-.5)))*smoothstep(.018,.17,y);
        gl_FragColor=vec4(c,1.);
        #include <colorspace_fragment>
      }`
  }));
  sky.renderOrder=-2;scene.add(sky);
  const fill=new THREE.HemisphereLight(0xe4efff,0xc6b496,1.42);scene.add(fill);
  const sun=new THREE.DirectionalLight(0xffe0ad,2.7);
  sun.position.set(-19,26,19);sun.castShadow=true;sun.shadow.mapSize.set(1536,1536);
  Object.assign(sun.shadow.camera,{left:-32,right:32,top:28,bottom:-28,near:1,far:95});
  sun.shadow.camera.updateProjectionMatrix();
  sun.shadow.normalBias=.035;sun.shadow.bias=-.00032;scene.add(sun);
  renderer.shadowMap.needsUpdate=true;
  const moon=new THREE.DirectionalLight(0xa5bfff,0);moon.position.set(15,23,-10);scene.add(moon);
  let night=0,wanted=0,levels=[0,0,0],wantedLevels=[0,0,0],frame=0,active=true,lastTime=0,initialized=false;
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  function paint(time) {
    frame=0;
    if(!active || document.hidden) return;
    const t=reduced.matches?1:1-Math.exp(-Math.min(.12,Math.max(.016,(time-lastTime)/1000))*6);
    lastTime=time;
    const approach=(a,b)=>Math.abs(a-b)<.007?b:a+(b-a)*t;
    night=approach(night,wanted);levels=levels.map((n,i)=>approach(n,wantedLevels[i]));
    skyUniforms.night.value=night;
    skyUniforms.top.value.copy(skyDay).lerp(skyNight,night);
    skyUniforms.horizon.value.copy(horizonDay).lerp(horizonNight,night);
    scene.fog.color.copy(skyUniforms.horizon.value);
    sun.intensity=2.75*(1-night);
    fill.intensity=1.32*(1-night)+.34*night;
    fill.color.set(0xe1efff).lerp(color(0x94b2e9),night);
    fill.groundColor.set(0xb3a988).lerp(color(0x363d56),night);
    moon.intensity=.52*night;
    glass.emissiveIntensity=.95*night;coolGlass.emissiveIntensity=.065*night;
    lamps.forEach(({light,lens,glow},i)=>{
      light.intensity=levels[i]*123;lens.emissiveIntensity=levels[i]*4.1;
      glow.material.opacity=levels[i]*(.26+.65*night);
    });
    sky.position.copy(camera.position);
    renderer.render(scene,camera);
    if (markedLamp) {
      const point = lamps[markedLamp - 1].light.position.clone().project(camera);
      marker.style.left = clamp((point.x + 1) * viewport.clientWidth / 2, 56, viewport.clientWidth - 56) + 'px';
      marker.style.top = Math.max(30, (1 - point.y) * viewport.clientHeight / 2 - 12) + 'px';
      marker.hidden = Math.abs(point.x) > 1 || Math.abs(point.y) > 1;
    }
    if(night!==wanted || levels.some((v,i)=>v!==wantedLevels[i])) invalidate();
  }
  function invalidate() {
    if(!frame && active && !document.hidden) frame=requestAnimationFrame(paint);
  }
  const activity=document.createElement('span');
  activity.className='scene-motion';activity.textContent='●  Motion detected';activity.hidden=true;
  viewport.parentElement.appendChild(activity);
  const marker = document.createElement('span');
  marker.className = 'lamp-alert';
  marker.hidden = true;
  viewport.appendChild(marker);
  let markedLamp = 0;
  function applyState() {
    const {sample,live}=window.streetTwinState||{};
    const preset=lighting.value;
    const fault = live && preset === 'live' ? sample?.fault || 0 : 0;
    if (fault !== markedLamp) {
      markedLamp = fault;
      marker.hidden = !fault;
      marker.textContent = 'Lamp ' + fault + ' · Test off';
      invalidate();
    }
    const targetNight=preset==='live'?Number(!!sample?.night):Number(preset==='night');
    const targetLevels=lamps.map((_,i)=>preset==='live'?clamp(Number(sample?.duty?.[i])||0,0,100)/100:targetNight*.85);
    activity.hidden=!(preset==='live' && live && sample?.motion);
    viewport.dataset.period=preset==='live' && !sample?'unknown':targetNight?'night':'day';
    viewport.dataset.duty=targetLevels.map(v=>Math.round(100*v)).join(',');
    if(!initialized || wanted!==targetNight || targetLevels.some((v,i)=>v!==wantedLevels[i])) {
      wanted=targetNight;wantedLevels=targetLevels;
      if(!initialized) {night=wanted;levels=[...wantedLevels];initialized=true;}
      invalidate();
    }
  }
  function reset() {
    const ratio=viewport.clientWidth/Math.max(viewport.clientHeight,1);
    orbit.target.set(0,3.45,-6);
    const distance=Math.max(27,Math.min(55,50/ratio));
    camera.position.copy(orbit.target).add(vec(.27,.135,.95).normalize().multiplyScalar(distance));
    orbit.update();invalidate();
  }
  function resize() {
    const w=viewport.clientWidth,h=viewport.clientHeight;
    if(!w || !h) return;
    renderer.setSize(w,h,false);camera.aspect=w/h;camera.updateProjectionMatrix();reset();
  }
  function rotate(amount) {
    const spherical=new THREE.Spherical().setFromVector3(camera.position.clone().sub(orbit.target));
    spherical.theta=clamp(spherical.theta+amount,orbit.minAzimuthAngle,orbit.maxAzimuthAngle);
    camera.position.setFromSpherical(spherical).add(orbit.target);
    orbit.update();invalidate();
  }
  cameraButtons[0].onclick=()=>rotate(-.19);cameraButtons[1].onclick=()=>rotate(.19);cameraButtons[2].onclick=reset;
  orbit.addEventListener('change',invalidate);
  new ResizeObserver(resize).observe(viewport);
  new IntersectionObserver(([entry])=>{active=entry.isIntersecting;if(active)invalidate();}).observe(viewport);
  document.addEventListener('visibilitychange',invalidate);
  window.addEventListener('street-twin-state',applyState);
  lighting.addEventListener('change',applyState);
  viewport.append(renderer.domElement);
  viewport.dataset.render='webgl';
  resize();applyState();invalidate();
}

try {
  const renderer=new THREE.WebGLRenderer({antialias:true,alpha:false,powerPreference:'low-power'});
  createNeighborhood(renderer);
} catch (error) {
  console.warn('Street view unavailable:',error.message);
  viewport.dataset.render='fallback';
  cameraButtons.forEach(button=>button.disabled=true);
}
