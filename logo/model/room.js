import * as T from 'three';
import {workshop,accessory} from './furniture.js';
import {createKupo} from './kupo.js';

const degrees=Math.PI/180;
const arrangements=[[],[0],[-60,60],[-90,0,90],[-35,35,-114,114],[-60,0,60,-131,131],[-30,30,-90,90,-141,141]];
const moods={phone:'phone',book:'read',music:'song',sleep:'nap',coffee:'brew',writing:'notes',catKeys:'keys',dogKeys:'keys',cat:'blink',dog:'blink'};
const wood=0xffdda9, cream=0xfff9ed, slate=0x505674, blue=0x608cec;
export function room() {
  const tools=workshop();
  const {group,box,oval,drum,shadow}=tools;
  const scene=new T.Scene();
  const camera=new T.OrthographicCamera(-7.2,7.2,4,-4,.1,60);
  camera.position.set(0,14,19);
  camera.lookAt(0,.76,0);
  camera.updateMatrixWorld();
  scene.add(new T.HemisphereLight(0xffffff,0xffefe2,2.16));
  const light=new T.DirectionalLight(0xfffaf3,1.68);
  light.position.set(-4,8,4);
  scene.add(light);

  function plant(parent,x,y,z,size) {
    const pot=group(parent,x,y,z);
    pot.scale.setScalar(size);
    shadow(pot,0,.018,0,.46,.37);
    drum(pot,cream,0,.36,0,.43,.69,.76);
    drum(pot,0x845f4b,0,.708,0,.39,.02);
    for(let i=0;i<9;i++){
      const stem=group(pot,0,.66,0);
      stem.rotation.y=i*2.4;
      stem.rotation.z=.22+i*.12;
      oval(stem,[0x4a997c,0x82bb78,0x60ad91][i%3],0,.46,0,.21,.64,.11);
    }
  }
  // A shallow island and a two-tone woven rug ground the furniture.
  const floor=group(scene);
  drum(floor,0xe2ddcf,0,-.16,0,6.68,.23).scale.z=4.74;
  drum(floor,0xf6f3eb,0,-.055,0,6.7,.1).scale.z=4.76;
  drum(floor,0xb7cced,0,.011,0,5.25,.028).scale.z=4.08;
  drum(floor,0xe7efff,0,.032,0,5.13,.024).scale.z=3.97;
  drum(floor,0xdce9ff,0,.05,0,4.97,.02).scale.z=3.83;

  const table=group(scene);
  shadow(table,.18,.07,.13,3.25,2.19);
  drum(table,0xb4835b,0,.55,0,1.16,1,1.17);
  drum(table,0xc68d57,0,1.03,0,3.25,.22).scale.z=2.34;
  drum(table,wood,0,1.16,0,3.28,.14).scale.z=2.37;
  plant(table,0,1.235,0,.57);
  const shelf=group(scene,-5.03,0,-1.55);
  shelf.rotation.y=.52;
  shadow(shelf,0,.05,0,1.08,.68);
  box(shelf,0xd4a578,0,.6,0,1.68,1.12,.84,.09);
  for(const x of [-.4,.4]) {
    box(shelf,cream,x,.61,.435,.745,.92,.06);
    oval(shelf,slate,x*.47,.7,.49,.051,.051,.042);
  }
  box(shelf,wood,0,1.21,0,1.78,.14,.96);
  for(let i=0;i<4;i++){
    const h=[.58,.76,.64,.7][i];
    box(shelf,[blue,cream,0xe9a056,0x6d888a][i],-.64+i*.16,1.28+h/2,.05,.14,h,.43,.018);
  }
  plant(shelf,.45,1.28,0,.49);
  plant(scene,5.28,0,-1.23,1.31);
  const lamp=group(scene,4.35,0,-2.41);
  shadow(lamp,0,.025,0,.55,.45);
  drum(lamp,slate,0,.093,0,.43,.135);
  drum(lamp,slate,0,1.35,0,.046,2.66);
  oval(lamp,0xffcf70,0,2.42,0,.22,.24,.22);
  drum(lamp,0xffcd7a,0,2.76,0,.4,.68,1.55);

  const seats=[];
  function makeSeat() {
    const node=group(scene);
    const chair=group(node);
    shadow(chair,0,.072,0,.92,.81);
    drum(chair,slate,0,.33,0,.16,.55);
    drum(chair,slate,0,.124,0,.51,.09);
    drum(chair,0x799ce3,0,.62,0,.81,.21);
    box(chair,0x85a9f1,0,1.05,-.6,1.49,1.15,.39,.19);
    const face=group(node,0,1.56,0);
    face.rotation.x=camera.rotation.x;
    face.scale.setScalar(.84);
    const model=createKupo(44);
    face.add(model.scene);
    const holder=group(node);
    const contact=group(node);
    shadow(contact,0,0,0,.58,.27);
    return {node,chair,face,model,holder,contact};
  }
  function update(actions) {
    const angles=arrangements[actions.length];
    if(!angles || !angles.length) return [];
    seats.forEach((seat,i)=>{seat.node.visible=i<actions.length});
    return actions.map((action,i)=>{
      const seat=seats[i] ||= makeSeat();
      const a=angles[i]*degrees, sx=Math.sin(a), cz=Math.cos(a);
      const {node,chair,holder,contact}=seat;
      node.position.set(4.09*sx,0,-3.06*cz);
      chair.rotation.y=-a;
      const floating=action==='music'||action==='sleep';
      holder.position.set(-1.54*sx,1.24,1.27*cz);
      holder.rotation.y=-a;
      holder.scale.setScalar(1);
      if(floating){
        holder.position.set(-Math.sign(sx||1)*.83,2.38,0);
        holder.rotation.y=0;
      } else if(action==='phone'||action==='book'){
        holder.position.y+=.31;
        holder.position.x-=.55*sx;
        holder.position.z+=.22*cz;
        holder.rotation.y=-a*.62;
        holder.scale.setScalar(.86);
      }
      contact.visible=!floating;
      contact.position.set(holder.position.x,1.245,holder.position.z);
      contact.rotation.y=holder.rotation.y;
      contact.scale.x=(action==='coffee'||action==='phone') ? .63 : 1;
      if(actions.length>=5 && !floating) holder.scale.multiplyScalar(.9);
      if(seat.action!==action){
        holder.clear();
        seat.animate=accessory(tools,holder,action);
        seat.action=action;
      }
      seat.look=-Math.sign(sx||-1)*(.38+.54*Math.abs(sx));
      const v=new T.Vector3(node.position.x,1.56,node.position.z).project(camera);
      const top=cz>.25;
      return [(v.x+1)*50,Math.max(5,(1-v.y)*50+(top?-16.6:21))];
    });
  }
  function tick(t) {
    seats.forEach(({node,action,look,model,animate},i)=>{
      if(!node.visible) return;
      const phase=(t/(action.endsWith('Keys')?1.7:action==='music'?2.3:4.4)+i*.276)%1;
      model.pose(moods[action],phase,look,-.06,true);
      animate(phase*Math.PI*2);
    });
  }
  return {scene,camera,update,tick};
}
