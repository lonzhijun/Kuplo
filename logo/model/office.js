import {WebGLRenderer} from 'three';
import {room} from './room.js';

export function mount(host) {
  const desks=host.querySelector('#desks');
  const canvas=document.createElement('canvas');
  canvas.setAttribute('aria-hidden','true');
  const context=canvas.getContext('webgl2',{alpha:true,antialias:true});
  if(!context) return;
  const renderer=new WebGLRenderer({canvas,context,alpha:true,antialias:true});
  const {scene,camera,tick,update}=room();
  const reduce=matchMedia('(prefers-reduced-motion: reduce)');
  let signature='',visible=false,frame=0,last=-Infinity;
  function draw(now){
    if(!reduce.matches) frame=requestAnimationFrame(draw);
    if(now-last<40) return;
    last=now;
    tick(reduce.matches?0:now/1000);
    renderer.render(scene,camera);
  }
  function sync(){
    cancelAnimationFrame(frame);
    last=-Infinity;
    const active=!!signature&&!context.isContextLost();
    host.classList.toggle('has-room',active);
    if(active&&visible&&!document.hidden) frame=requestAnimationFrame(draw);
  }
  function refresh(){
    const actions=Array.from(desks.querySelectorAll('.pet'),el=>el.dataset.action);
    const next=actions.join(',');
    if(signature===next) return;
    signature=actions.length<=6?next:'';
    if(signature) update(actions).forEach(([x,y],i)=>{
      host.style.setProperty('--x'+i,x+'%');
      host.style.setProperty('--y'+i,y+'%');
    });
    sync();
  }
  new ResizeObserver(()=>{
    const w=Math.min(1600,Math.round(host.clientWidth*Math.min(2,devicePixelRatio)));
    if(w && canvas.width!==w) {renderer.setSize(w,Math.round(w*8/14.4),false);sync()}
  }).observe(host);
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(host);
  new MutationObserver(refresh).observe(desks,{subtree:true,childList:true,attributes:true,attributeFilter:['data-action']});
  document.addEventListener('visibilitychange',sync);
  reduce.addEventListener('change',sync);
  canvas.addEventListener('webglcontextlost',sync);
  canvas.addEventListener('webglcontextrestored',sync);
  host.prepend(canvas);
  refresh();
}
