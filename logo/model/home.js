import {WebGLRenderer} from 'three';
import {createKupo} from './kupo.js';

export function mount(host) {
  const image=host.querySelector('img');
  const reduced=matchMedia('(prefers-reduced-motion: reduce)');
  const canvas=document.createElement('canvas');
  const context=canvas.getContext('webgl2',{alpha:true,antialias:true});
  if (!context) return;
  const renderer=new WebGLRenderer({canvas,context,alpha:true,antialias:true});
  renderer.setSize(300,300,false);
  const {scene,camera,pose}=createKupo();
  const moods={'idle-coffee':['brew',4000],'lead-on':['blink',4000],handoff:['mail',2600]};
  let visible=false, frame=0, last=-Infinity, x=0, y=0, dx=0, dy=0;
  function draw(now) {
    frame=requestAnimationFrame(draw);
    if (now-last<32) return;
    last=now;
    const [action,period]=moods[image.dataset.art] || moods['idle-coffee'];
    x+=(dx-x)*.16;
    y+=(dy-y)*.16;
    pose(action,(now%period)/period,x,y);
    renderer.render(scene,camera);
    if (canvas.hidden) {
      canvas.hidden=false;
      image.style.opacity='0';
    }
  }
  function sync() {
    cancelAnimationFrame(frame);
    canvas.hidden=true;
    image.style.removeProperty('opacity');
    if (visible && !document.hidden && !reduced.matches && !context.isContextLost())
      frame=requestAnimationFrame(draw);
  }
  host.addEventListener('pointermove',event=>{
    const rect=host.getBoundingClientRect();
    dx=((event.clientX-rect.left)/rect.width-.5)*1.3-.32;
    dy=((event.clientY-rect.top)/rect.height-.5)*.85;
  });
  host.addEventListener('pointerleave',()=>{ dx=dy=0; });
  canvas.hidden=true;
  host.append(canvas);
  new IntersectionObserver(([entry])=>{visible=entry.isIntersecting;sync()}).observe(host);
  reduced.addEventListener('change',sync);
  document.addEventListener('visibilitychange',sync);
  canvas.addEventListener('webglcontextlost',sync);
  canvas.addEventListener('webglcontextrestored',sync);
}
