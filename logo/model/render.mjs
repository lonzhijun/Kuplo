import {chromium} from 'playwright-core';
import {fileURLToPath} from 'node:url';
import {mkdirSync,writeFileSync,readFileSync} from 'node:fs';
import {join} from 'node:path';
const out = fileURLToPath(new URL('../renders/',import.meta.url));
mkdirSync(out,{recursive:true});
const browser = await chromium.launch({channel:'chrome',args:['--enable-unsafe-swiftshader']});
try {
  const page = await browser.newPage();
  const base = 'http://localhost/';
  await page.route('**/*',route=>{
    const path = new URL(route.request().url()).pathname;
    if (path==='/') return route.fulfill({contentType:'text/html',body:
      '<script type="importmap">{"imports":{"three":"/three.module.js"}}</script>'});
    if (!['/three.core.js','/three.module.js','/kupo.js','/cel.js'].includes(path)) return route.abort();
    const file = ['/kupo.js','/cel.js'].includes(path)?'.'+path:'./node_modules/three/build'+path;
    return route.fulfill({contentType:'text/javascript',body:readFileSync(new URL(file,import.meta.url))});
  });
  await page.goto(base);
  await page.evaluate(async()=>{
    const T = await import('three');
    const {createKupo} = await import('/kupo.js');
    const {scene,camera,pose} = createKupo();
    const renderer = new T.WebGLRenderer({antialias:true,alpha:true,preserveDrawingBuffer:true});
    window.strip = action=>{
      const still=action==='mark', size=still?1024:224, count=still?1:40;
      renderer.setSize(size,size);
      const canvas=document.createElement('canvas');
      canvas.width=size*count;
      canvas.height=size;
      const ctx=canvas.getContext('2d');
      for(let i=0;i<count;i++) {
        pose(action,i/count);
        renderer.render(scene,camera);
        ctx.drawImage(renderer.domElement,i*size,0);
      }
      return canvas.toDataURL(still ? 'image/png' : 'image/webp',.93).split(',')[1];
    };
  });
  for (const name of 'mark blink lookup focus ask cheer alarm nap song keys notes read phone mail brew'.split(' ')) {
    const bytes=await page.evaluate(name=>window.strip(name),name);
    writeFileSync(join(out,name+(name==='mark'?'.png':'.webp')),Buffer.from(bytes,'base64'));
    console.log(name);
  }
} finally {await browser.close()}
