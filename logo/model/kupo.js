import {ink,shell} from './cel.js';
import * as T from 'three';

// Model coordinates: unit sphere, camera on +Z. All poses are periodic.
export function createKupo(segments=128) {
  const scene = new T.Scene();
  const camera = new T.OrthographicCamera(-1.35,1.35,1.35,-1.35,.1,12);
  camera.position.z = 5;
  const head = new T.Group();
  scene.add(head);
  const sphere = new T.SphereGeometry(1,segments,Math.floor(segments*.75));
  head.add(shell(sphere));
  const eyes = [], ears = [];
  for (const side of [-1,1]) {
    // Shrinking elliptical rings sweep out a short ear with a soft apex.
    const points = [], indices = [];
    const rings = 48, sides = 64;
    for (let i=0;i<=rings;i++) {
      const t = Math.sin(i/rings*Math.PI/2);
      const r = Math.sqrt(1-t*t)*(1-.39*t);
      for (let j=0;j<sides;j++) {
        const a = j/sides*Math.PI*2;
        points.push(side*.18*t+.39*r*Math.cos(a),.61*t,.27*r*Math.sin(a));
        if (i<rings) {
          const k=i*sides+j, l=i*sides+(j+1)%sides;
          indices.push(k,k+sides,l,l,k+sides,l+sides);
        }
      }
    }
    const geo = new T.BufferGeometry();
    geo.setAttribute('position',new T.Float32BufferAttribute(points,3));
    geo.setIndex(indices);
    geo.computeVertexNormals();
    // Blend the base normals into the sphere where the two meshes meet.
    const normal = geo.attributes.normal;
    const v = new T.Vector3(), n = new T.Vector3();
    for (let i=0;i<normal.count;i++) {
      v.fromBufferAttribute(geo.attributes.position,i);
      v.x+=side*.485;
      v.y+=.515;
      const mix=T.MathUtils.smoothstep(v.length(),.99,1.17);
      v.normalize().lerp(n.fromBufferAttribute(normal,i),mix).normalize();
      normal.setXYZ(i,v.x,v.y,v.z);
    }
    const ear = shell(geo);
    ear.position.set(side*.485,.515,0);
    ears.push(ear);
    head.add(ear);
    const pivot = new T.Group();
    pivot.rotation.set(-.065,side*.31,0,'YXZ');
    const eye = new T.Mesh(sphere,ink);
    eye.position.z=.982;
    pivot.add(eye);
    eyes.push(eye);
    head.add(pivot);
  }
  function pose(action,phase,lookX=0,lookY=0,absolute=false) {
    const a = phase*Math.PI*2, wave = Math.sin(a), beat = Math.sin(2*a);
    const pulse = (center,width) => Math.exp(-(((phase-center)/width)**2));
    let pitch=-.14, yaw=.61, roll=.27, lift=.028*wave;
    let open=1-.97*pulse(.775,.027), twitch=.18*pulse(.32,.05);
    switch(action) {
      case 'mark': lift=twitch=0; open=1; break;
      case 'blink': yaw+=.12*wave; roll+=.06*wave; break;
      case 'lookup': yaw=.21+.66*Math.cos(a); pitch+=.13*beat; break;
      case 'focus': pitch+=.12*wave; roll+=.24*wave; yaw-=.12; break;
      case 'ask': roll+=.34*pulse(.45,.18); twitch+=.22*pulse(.54,.08); break;
      case 'cheer': lift+=.105*pulse(.25,.105)+.09*pulse(.54,.08); roll+=.19*beat; pitch+=.19*wave; break;
      case 'alarm': yaw+=.32*Math.sin(4*a)*pulse(.38,.2); roll=0; open*=1.1; break;
      case 'nap': open=.07; pitch=.35+.09*wave; roll=-.22; lift-=.06; twitch=.05*wave; break;
      case 'song': roll=.34*wave; pitch+=.1*beat; open=.12; break;
      case 'keys': pitch=.27+.12*beat; yaw=.35+.17*wave; roll=.04; break;
      case 'notes': pitch=.27+.18*beat; roll=-.09+.12*wave; break;
      case 'read': pitch=.23; yaw=.22+.39*wave; roll=.08; break;
      case 'phone': pitch=.22+.24*wave; roll=.15*beat; break;
      case 'mail': yaw+=.29*wave; lift+=.11*wave; pitch+=.22*wave; break;
      case 'brew': pitch-=.26*pulse(.45,.16); roll+=.1*wave; break;
      default: throw Error(action);
    }
    head.position.y=lift-.065;
    const scale = action==="cheer" || action==="mail" ? .93 : 1;
    head.scale.setScalar(scale);
    head.rotation.set(pitch+lookY,absolute ? lookX+.22*(yaw-.5) : yaw+lookX,absolute ? roll*.48 : roll,'ZXY');
    eyes.forEach(eye=>eye.scale.set(.127,.216*open,.047));
    ears[0].rotation.z=twitch;
    ears[1].rotation.z=-twitch*.52;
  }
  return {scene,camera,pose};
}
