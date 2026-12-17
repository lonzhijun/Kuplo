import * as T from 'three';
import {RoundedBoxGeometry} from 'three/addons/geometries/RoundedBoxGeometry.js';

// Reuse geometry across desks, including props swapped during a status change.
export function workshop() {
  const materials=new Map(), shapes=new Map();
  function shape(key,build) {
    if (!shapes.has(key)) shapes.set(key,build());
    return shapes.get(key);
  }
  function put(parent,item,x,y,z) {
    item.position.set(x,y,z);
    parent.add(item);
    return item;
  }
  const group=(p,x=0,y=0,z=0)=>put(p,new T.Group(),x,y,z);
  function mesh(parent,geometry,color,x,y,z) {
    if (!materials.has(color)) materials.set(color,new T.MeshLambertMaterial({color}));
    return put(parent,new T.Mesh(geometry,materials.get(color)),x,y,z);
  }
  function box(p,c,x,y,z,w,h,d,r=.04) {
    return mesh(p,shape([w,h,d,r].join(),()=>new RoundedBoxGeometry(w,h,d,2,r)),c,x,y,z);
  }
  function oval(p,c,x,y,z,w,h,d) {
    const m=mesh(p,shape('sphere',()=>new T.SphereGeometry(1,20,14)),c,x,y,z);
    m.scale.set(w,h,d);
    return m;
  }
  function drum(p,c,x,y,z,r,h,ratio=1) {
    const m=mesh(p,shape('drum'+ratio,()=>new T.CylinderGeometry(1,ratio,1,64)),c,x,y,z);
    m.scale.set(r,h,r);
    return m;
  }
  function ring(p,c,x,y,z,r,t) {
    return mesh(p,shape('ring'+[r,t],()=>new T.TorusGeometry(r,t,8,40)),c,x,y,z);
  }
  function shadow(p,x,y,z,w,d) {
    const m=mesh(p,shape('shadow',()=>new T.CircleGeometry(1,48)),0x312741,x,y,z);
    m.material.transparent=true;
    m.material.opacity=.105;
    m.material.depthWrite=false;
    m.rotation.x=-Math.PI/2;
    m.scale.set(w,d,1);
  }
  return {group,box,oval,drum,ring,shadow};
}

const blue=0x668def, ink=0x35364b, white=0xfff9ed, amber=0xffb15c;
export function accessory(tools,parent,kind) {
  const {group,box,oval,drum,ring}=tools;
  const item=group(parent);
  const noop=()=>{};
  let animate=noop;
  switch(kind) {
    case 'phone': {
      box(item,ink,0,0,0,.52,.9,.13,.06);
      box(item,blue,0,0,.06,.48,.86,.06,.05);
      for(const y of [.21,.32]) oval(item,ink,-.13,y,.1,.05,.05,.02);
      oval(item,white,0,-.04,.1,.062,.062,.014);
      animate=a=>{item.rotation.z=-.14+.09*Math.sin(a);item.rotation.x=-.22+.1*Math.cos(a)};
      break;
    }
    case 'book': {
      for(const side of [-1,1]) {
        const half=group(item);
        half.rotation.y=side*.32;
        box(half,0x6c94ed,side*.33,0,0,.68,.76,.09);
        box(half,white,side*.33,.035,-.08,.63,.73,.09);
        box(half,0xd7e6ff,side*.32,.1,.052,.36,.06,.015);
      }
      animate=a=>{item.rotation.x=-.38+.055*Math.cos(a)};
      break;
    }
    case 'music': {
      for (const x of [-.16,.16]) {
        oval(item,ink,x,.01,0,.14,.095,.075).rotation.z=.36;
        box(item,ink,x+.1,.26,0,.067,.51,.08);
      }
      box(item,ink,.1,.5,0,.39,.12,.08);
      animate=a=>{item.rotation.z=.18*Math.sin(a);item.position.y=.12*Math.sin(a)};
      break;
    }
    case 'sleep': {
      for(const y of [0,.42]) box(item,0x697292,0,y,0,.48,.1,.1);
      box(item,0x697292,0,.21,0,.1,.57,.1).rotation.z=-.76;
      animate=a=>{item.position.y=.12*Math.sin(a);item.rotation.z=.14*Math.sin(a)};
      break;
    }
    case 'coffee':
      drum(item,amber,0,.28,0,.32,.53,.89);
      ring(item,amber,.31,.31,0,.155,.053);
      drum(item,0x744731,0,.55,0,.272,.014);
      ring(item,white,0,.56,0,.17,.021).rotation.x=Math.PI/2;
      break;
    case 'writing': {
      box(item,blue,0,.055,0,1.1,.1,.83);
      box(item,white,0,.112,0,1.06,.054,.78);
      for(let i=0;i<4;i++) box(item,0x98a1b0,-.08,.142,-.23+i*.14,.68,.008,.025);
      const pencil=group(item,0,.15,0);
      drum(pencil,amber,0,.46,0,.063,.8);
      drum(pencil,ink,0,.05,0,.061,.11,0);
      drum(pencil,0xed8b87,0,.9,0,.066,.1);
      animate=a=>{pencil.rotation.z=-.56+.08*Math.sin(a*4);pencil.position.x=.2*Math.sin(a)};
      break;
    }
    default: {
      box(item,0x58698b,0,.055,0,1.32,.1,.88);
      box(item,0xc2d4f9,0,.108,0,1.27,.04,.84);
      for(let i=0;i<3;i++) box(item,ink,0,.13,.04+i*.104,1,.025,.067);
      const lid=group(item,0,.1,.39);
      box(lid,0x7598eb,0,.44,0,1.32,.9,.09,.045);
      oval(lid,white,0,.46,.046,.096,.102,.016);
      box(lid,ink,0,.44,-.05,1.26,.82,.028);
      box(lid,0xe4eeff,0,.44,-.066,1.17,.73,.012);
      for(let i=0;i<2;i++) box(lid,i===0?blue:0x9aacce,-.06,.61-i*.148,-.08,.82-i*.12,.058,.014);
      const line=box(lid,blue,0,.314,-.08,.68,.058,.014);
      animate=a=>{
        const typing=kind.endsWith('Keys');
        lid.rotation.x=.19+(typing ? .035*Math.sin(a*2):0);
        line.scale.x=typing ? .15+.85*Math.floor(a*2)%13/12:1;
        line.position.x=.38-.34*line.scale.x;
      };
    }
  }
  return animate;
}
