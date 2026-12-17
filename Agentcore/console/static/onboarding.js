/* One persistent guide, hosted outside page frames so navigation cannot reset it. */
(() => {
  if(window.creatoropsOnboarding)return;
  const init=async()=>{
    const esc=v=>String(v??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
    const api=(path,body,timeout=15000)=>window.creatoropsClient.request(path,body,{timeout});
    const css=document.createElement('link');css.rel='stylesheet';css.href='/static/onboarding.css?v=4';document.head.append(css);
    const dialog=document.createElement('dialog');dialog.className='kuplo-setup';dialog.setAttribute('aria-labelledby','setup-title');
    dialog.innerHTML='<header><img src="/static/art/kupo/welcome.svg" alt=""><span>和库宝一起开始</span><button type="button" class="setup-close" aria-label="稍后继续">×</button></header><nav class="setup-steps" aria-label="使用引导步骤"></nav><div class="setup-body"></div><div class="setup-error" role="alert" hidden></div><footer class="setup-footer"><button type="button" class="setup-link" data-back hidden>← 上一步</button><div class="setup-footer-actions"></div></footer>';
    document.body.append(dialog);
    const $=s=>dialog.querySelector(s),body=$('.setup-body');
    let state=null,step='browser',poll=null,busy=false,chatBusy=false,connecting=false,scanSignature='',inboxDraft={},brandTimer=null,brandQueue=Promise.resolve();
    const error=text=>{$('.setup-error').hidden=!text;$('.setup-error').textContent=text||'';};
    const button=(text,action,primary=false)=>`<button type="button" class="setup-${primary?'primary':'secondary'}" data-action="${action}">${text}</button>`;
    const captureInbox=()=>{const form=$('#setup-inbox');if(form)inboxDraft=Object.fromEntries(new FormData(form));};
    const go=async next=>{captureInbox();await flushBrand();error('');step=next;await api('/api/onboarding',{action:'step',step:next});if(next==='inbox'&&!await checkInbox())return;render();};
    const dismiss=async()=>{try{await flushBrand();await api('/api/onboarding',{action:'dismiss'});dialog.close();clearTimeout(poll);}catch(e){error(e.message);}};
    $('[data-back]').onclick=()=>act(()=>go(step==='brand'?'inbox':'browser'));
    $('.setup-close').onclick=dismiss;
    dialog.addEventListener('cancel',e=>{e.preventDefault();dismiss();});
    dialog.addEventListener('click',e=>{if(e.target===dialog){const r=dialog.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)dismiss();}});
    const persistBrand=()=>{
      const payload=structuredClone({action:'brand',messages:state.brand.messages,draft:state.brand.draft,status:state.brand.status,input:state.brand.input||''});
      brandQueue=brandQueue.catch(()=>{}).then(()=>api('/api/onboarding',payload));return brandQueue;
    };
    const flushBrand=async()=>{if(brandTimer){clearTimeout(brandTimer);brandTimer=null;await persistBrand();}await brandQueue;};
    const saveSoon=()=>{clearTimeout(brandTimer);brandTimer=setTimeout(()=>{brandTimer=null;persistBrand().catch(e=>error(e.message));},400);};
    function paintSteps(){
      $('.setup-steps').innerHTML=['连接浏览器','搭建收件箱','品牌与剧本'].map((t,i)=>`<span ${['browser','inbox','brand'][i]===step?'aria-current="step"':''}><i>${i+1}</i>${t}</span>`).join('');
    }
    async function checkInbox(){
      clearTimeout(poll);error('');paintSteps();
      body.innerHTML='<div class="setup-check" role="status"><h2 id="setup-title">正在检查收件箱状态</h2><p>稍等一下，确认后就能继续</p></div>';
      const actions=$('.setup-footer-actions');
      actions.innerHTML='<button type="button" class="setup-primary" disabled>正在检查…</button>';
      $('[data-back]').hidden=false;$('[data-back]').disabled=true;
      if(!dialog.open)dialog.showModal();
      try{state=await api('/api/onboarding?check_login=1');if(state.scan.login_check_pending)throw Error('暂时无法检查网页，请稍后重试');return true;}
      catch(e){
        body.innerHTML='<div class="setup-check"><h2 id="setup-title">暂时未能确认网页状态</h2><p>可以重试检查，或返回上一步</p></div>';
        error(e.message);actions.innerHTML='<button type="button" class="setup-primary">重新检查</button>';
        actions.querySelector('button').onclick=()=>act(async()=>{if(await checkInbox())render();});
        return false;
      }finally{$('[data-back]').disabled=false;}
    }
    function render(){
      if(!state)return;
      $('[data-back]').hidden=step==='browser';
      paintSteps();
      if(step==='browser'){
        const s=state.browser,ready=['ready','waiting_for_user'].includes(s.state),waiting=!ready&&['connecting','working'].includes(s.state),prepared=/已找到/.test(s.message||'');
        body.innerHTML=`<h2 id="setup-title">先把浏览器准备好</h2><p>我会用本机的 Chrome、Edge 或 Chromium 打开你的收件箱。还没有网址时不会弹出空白窗口。需要登录时，页面会出现在 Kuplo 旁边。</p><div class="setup-status" data-ready="${ready}" data-busy="${waiting}"><i></i><span>${esc(ready?'收件箱页面已打开':s.message||'准备连接浏览器')}</span></div>${ready||prepared?'<p>下一步填写收件箱网址。只有登录后能读到的会话才算准备好。</p>':''}${!ready&&!waiting?'<label>使用的浏览器<select id="setup-browser"><option value="chrome">Chrome</option><option value="msedge">Edge</option><option value="chromium">Chromium</option></select></label>':''}<div class="setup-actions">${ready||prepared?button('继续添加收件箱','inbox',true):waiting?'':button('检查本机浏览器','connect',true)}${!ready&&!waiting?button('使用已登录的浏览器','existing'):''}<button type="button" class="setup-link" data-action="brand">先搭建品牌资料</button></div>`;
      }else if(step==='inbox'){
        scanSignature=JSON.stringify(state.scan);
        const scan=state.scan,needsLogin=scan.state==='needs_login'&&state.browser.state==='waiting_for_user'&&(scan.channels||[]).some(ch=>state.browser.handoff_task==='inbox-setup:'+ch.id),active=['scanning','connecting'].includes(scan.state),ready=scan.state==='ready';
        const ch=inboxDraft.url?inboxDraft:(scan.channels?.[0]||{});
        body.innerHTML=`<div class="setup-recruit"><div><h2 id="setup-title">${needsLogin?'还差一步':active?'正在为您聘请私信专员':ready?'您的私信箱已搭建好':'把收件箱交给我'}</h2><p>${needsLogin?'请在打开的网页中登录':ready?'当前已加载的会话已经整理好了。开启值班后，库宝会持续补齐新的私信。':'贴上平时使用的私信收件箱网址，我先整理页面已加载的会话；后续值班会持续补齐。'}</p></div><img src="/static/art/kupo/${needsLogin?'approval':active?'scan':ready?'done':'welcome'}.svg" alt="" width="144" height="120" decoding="async"></div>${scan.state!=='needs_login'&&(active||scan.state!=='idle')?`<div class="setup-status" data-ready="${ready}" data-busy="${active}" role="status"><i></i><span>${ready?`已归档 ${scan.count||0} 段会话${scan.count===0?'，当前收件箱为空':''}`:esc(scan.message||'正在为您聘请私信专员')}${active&&scan.current?` · ${esc(scan.current)}`:''}</span></div>`:''}${!active&&!ready?`<form id="setup-inbox"><div class="setup-fields"><label>收件箱网址<input name="url" type="url" required placeholder="https://…/messages/inbox" value="${esc(ch.url||'')}"></label><label>渠道名称（选填）<input name="name" placeholder="不填会根据网站自动识别" value="${esc(ch.name||'')}"></label></div><div class="setup-actions"><button class="setup-primary" type="submit">${needsLogin?'我已登录，继续':scan.state==='needs_verification'?'我已完成验证，继续':'开始搭建'}</button>${scan.state==='needs_browser'?button('连接浏览器','browser'):''}</div></form>`:''}<div class="setup-actions">${ready?button('继续搭建品牌资料','brand',true):''}${!active&&!ready?'<button type="button" class="setup-link" data-action="brand">稍后添加，先整理品牌</button>':''}</div><small>搭建完成后，你可以在私信页面开启值班。</small>`;
        const form=$('#setup-inbox');if(form)form.addEventListener('invalid',event=>{event.preventDefault();error('请输入完整的收件箱网址，例如 https://www.instagram.com/direct/inbox/');},true);if(form)form.onsubmit=async e=>{e.preventDefault();const url=String(new FormData(form).get('url')||'').trim();if(!/^https?:\/\//i.test(url)){error('请输入完整的收件箱网址，例如 https://www.instagram.com/direct/inbox/');return;}inboxDraft=Object.fromEntries(new FormData(form));await act(async()=>{state=await api('/api/onboarding/inbox',inboxDraft);scanSignature='';render();schedule();});};
      }else{
        body.innerHTML=`<h2 id="setup-title">一起搭建你的品牌资料</h2>
          <p>告诉库宝你做什么、希望怎样合作。它会把资料整理成知识库和剧本草稿，你确认后再保存。</p>
          <div class="setup-chat" role="log" aria-live="polite"></div>
          <form id="setup-brand-chat" hidden><label>和库宝聊聊<textarea name="message" rows="2" placeholder="例如：我们是一家护理门店，想邀请本地创作者体验…" required></textarea></label></form>
          <div id="setup-model" hidden><p>先接上模型服务，库宝就能帮你整理资料。</p>
            <form id="setup-model-form"><label>DeepSeek API Key<input name="key" type="password" autocomplete="off" required placeholder="sk-…"></label></form>
          </div>
          <div class="setup-draft" id="setup-draft" hidden></div>
          <small>完成引导需要已保存的模型密钥，以及一份已登录、能读到的收件箱。</small>
          <div class="setup-actions">
            ${button(state.ready_to_finish?'完成引导':'查看还缺什么','finish',state.ready_to_finish)}
            <button type="submit" form="setup-model-form" class="setup-primary" hidden>保存并连接</button>
            <button type="submit" form="setup-brand-chat" class="${state.ready_to_finish?'setup-secondary':'setup-primary'}" hidden>交给库宝整理</button>
            <button type="submit" form="setup-save-brand" class="setup-secondary" hidden>确认保存到品牌资料与剧本</button>
          </div>`;
        paintChat();paintDraft();
        const brandForm=$('#setup-brand-chat');
        brandForm.addEventListener('invalid',event=>{event.preventDefault();error('先写一点品牌或合作情况，库宝才好整理');},true);
        brandForm.onsubmit=sendBrand;
        $('#setup-brand-chat textarea').value=state.brand.input||'';
        $('#setup-brand-chat textarea').oninput=e=>{state.brand.input=e.target.value;saveSoon();};
        const modelForm=$('#setup-model-form');
        modelForm.addEventListener('invalid',event=>{event.preventDefault();error('请输入模型 API Key');},true);
        const showModelState=connected=>{
          if(!modelForm.isConnected)return;
          $('#setup-model').hidden=connected;
          brandForm.hidden=!connected;
          $('[form="setup-model-form"]').hidden=connected;
          $('[form="setup-brand-chat"]').hidden=!connected;
        };
        modelForm.onsubmit=async e=>{e.preventDefault();await act(async()=>{await api('/api/model',{key:e.target.elements.key.value});e.target.reset();showModelState(true);});};
        api('/api/setup').then(s=>{showModelState(Boolean(s.model));}).catch(e=>error(e.message));
      }
      // Footer submissions use native form ownership and validation.
      const actions=$('.setup-footer-actions');actions.replaceChildren();
      body.querySelectorAll(':scope > .setup-actions, #setup-inbox > .setup-actions').forEach(group=>{
        [...group.children].forEach(control=>{
          const form=control.closest('form');
          if(form&&control.type==='submit')control.setAttribute('form',form.id);
          actions.append(control);
        });
        group.remove();
      });
      if(!actions.children.length){const later=document.createElement('button');later.type='button';later.className='setup-link';later.textContent='稍后继续';later.onclick=dismiss;actions.append(later);}
      actions.querySelectorAll('.setup-primary').forEach(control=>actions.append(control));
      dialog.querySelectorAll('[data-action]').forEach(b=>b.onclick=()=>act(async()=>{
        const action=b.dataset.action;
        if(['browser','inbox','brand'].includes(action))return go(action);
        if(action==='connect'||action==='existing'){connecting=true;state=await api('/api/onboarding/connect',{browser:$('#setup-browser').value,mode:action==='existing'?'existing':'managed'});render();schedule();}
        if(action==='finish'){await flushBrand();await api('/api/onboarding',{action:'complete',brand:state.brand.status==='saved'?'saved':'later'});dialog.close();clearTimeout(poll);window.creatoropsRefreshTasks?.();}
      }));
      schedule();
    }
    function paintChat(){
      const host=$('.setup-chat');if(!host)return;
      host.innerHTML=(state.brand.messages.length?state.brand.messages:[{role:'assistant',content:'先介绍一下你的品牌吧。你提供什么产品或服务，希望私信帮你达成什么？'}]).map(m=>`<article data-role="${m.role}">${esc(m.content)}</article>`).join('')+(chatBusy?'<article data-role="assistant" role="status">库宝正在整理…</article>':'');host.scrollTop=host.scrollHeight;
    }
    async function sendBrand(e){
      e.preventDefault();if(chatBusy)return;
      const form=e.target,text=form.elements.message.value.trim();if(!text)return;
      const submit=e.submitter || $('[form="setup-brand-chat"]');
      const save=$('[form="setup-save-brand"]');
      chatBusy=true;submit.disabled=save.disabled=true;$('#setup-draft')?.querySelectorAll('input,textarea,button').forEach(e=>e.disabled=true);error('');
      const messages=state.brand.messages;
      if(messages.at(-1)?.role!=='user'||messages.at(-1)?.content!==text)messages.push({role:'user',content:text});
      paintChat();
      try{
        await persistBrand();
        const draft=await api('/api/assistant',{scope:'onboarding',messages:state.brand.messages},100000);
        if(!draft||typeof draft.message!=='string')throw Error('这次整理没有完成，请重试');
        state.brand.messages.push({role:'assistant',content:draft.message});state.brand.draft=draft;state.brand.status='draft';
        state.brand.input='';await persistBrand();form.reset();paintDraft();
      }catch(e){error(e.message);}finally{chatBusy=false;submit.disabled=save.disabled=false;$('#setup-draft')?.querySelectorAll('input,textarea,button').forEach(e=>e.disabled=false);paintChat();}
    }
    function paintDraft(){
      const host=$('#setup-draft'),draft=state.brand.draft;if(!host)return;
      const save=$('[form="setup-save-brand"]');
      save.hidden=true;
      host.hidden=!draft||!(draft.document||draft.config||draft.playbook);if(host.hidden)return;
      const cfg=draft.config||{},p=draft.playbook||{};
      const field=(name,label,value,multi=false,wide=false)=>`<label class="${wide?'setup-wide':''}">${label}${multi?`<textarea name="${name}">${esc(Array.isArray(value)?value.join('\n'):value||'')}</textarea>`:`<input name="${name}" value="${esc(value||'')}">`}</label>`;
      host.innerHTML=`<details><summary>预览并编辑资料草稿</summary><form id="setup-save-brand"><div class="setup-fields">${draft.config?field('brand','品牌名称',cfg.brand)+field('city','所在城市',cfg.city)+field('offer','合作权益',cfg.offer,true)+field('target_audience','目标人群',cfg.target_audience,true):''}${draft.playbook?field('goal','私信目标',p.goal,true,true)+field('stages','推进阶段（每行一个）',p.stages,true,true)+field('done','怎样算达成',p.done,true,true)+field('handoff','这些情况交给我（每行一个）',p.handoff,true,true):''}${draft.document?field('document','品牌知识资料',draft.document.content,true,true):''}</div><span id="setup-saved" role="status"></span></form></details>`;
      const details=host.querySelector('details');
      details.ontoggle=()=>{if(details.isConnected)save.hidden=!details.open;};
      const draftForm=$('#setup-save-brand');
      const capture=()=>{
        const f=new FormData(draftForm);
        if(draft.config){for(const k of ['brand','city','offer','target_audience'])draft.config[k]=String(f.get(k)||'');}
        if(draft.playbook){for(const k of ['goal','done'])draft.playbook[k]=String(f.get(k)||'');for(const k of ['stages','handoff'])draft.playbook[k]=String(f.get(k)||'').split('\n').map(v=>v.trim()).filter(Boolean);}
        if(draft.document)draft.document.content=String(f.get('document')||'');
        state.brand.status='draft';
      };
      draftForm.oninput=()=>{capture();saveSoon();};
      $('#setup-save-brand').onsubmit=async e=>{e.preventDefault();await act(async()=>{
        capture();await flushBrand();const f=new FormData(e.target),config={};for(const k of ['brand','city','offer','target_audience'])if(f.has(k))config[k]=f.get(k).trim();
        if(f.has('document')&&f.get('document').trim()){await api('/api/content/doc',{kind:'knowledge',name:state.brand.document_name,text:f.get('document')});draft.document.content=f.get('document');}
        if(Object.keys(config).length){await api('/api/config',config);draft.config={...draft.config,...config};}
        if(draft.playbook){const goal={};for(const k of ['goal','done'])if(f.has(k))goal[k]=f.get(k).trim();for(const k of ['stages','handoff'])if(f.has(k))goal[k]=f.get(k).split('\n').map(v=>v.trim()).filter(Boolean);if(Object.keys(goal).length){await api('/api/content/goal',goal);draft.playbook={...draft.playbook,...goal};}}
        state.brand.status='saved';await persistBrand();$('#setup-saved').textContent='已保存';const finish=dialog.querySelector('[data-action=finish]');if(finish)finish.textContent=state.ready_to_finish?'完成引导':'查看还缺什么';
      });};
    }
    async function act(fn){if(busy)return;busy=true;error('');dialog.querySelectorAll('button[type=submit]').forEach(b=>b.disabled=true);try{await fn();}catch(e){error(e.message);}finally{busy=false;dialog.querySelectorAll('button[type=submit]').forEach(b=>b.disabled=false);}}
    function schedule(){clearTimeout(poll);if(!dialog.open)return;if(connecting||['scanning','connecting','busy'].includes(state.scan.state))poll=setTimeout(refresh,1200);}
    async function refresh(){
      try{
        const previous=state.browser.state;state=await api('/api/onboarding');
        if(connecting&&state.browser.state==='ready'){connecting=false;await go('inbox');}
        else if(connecting&&state.browser.state==='disconnected'){connecting=false;render();}
        else if(step==='browser'&&previous!==state.browser.state){connecting=state.browser.state==='connecting';render();}
        else if(step==='inbox'){const sig=JSON.stringify(state.scan);if(sig!==scanSignature){captureInbox();scanSignature=sig;render();}}
      }catch(e){error(e.message);}finally{schedule();}
    }
    const open=async(options={})=>{await flushBrand();state=await api('/api/onboarding');step=options.step||(state.completed?'browser':state.step);if(step==='done')step='browser';if(step==='inbox'&&!await checkInbox())return;error('');render();if(!dialog.open)dialog.showModal();connecting=state.browser.state==='connecting';schedule();if(options.autoConnect&&state.browser.state==='disconnected'&&state.browser.installed){connecting=true;state=await api('/api/onboarding/connect',{});render();schedule();}};
    window.creatoropsOnboarding={open,addInbox:async channels=>{state=await api('/api/onboarding/inbox',{channels});await open({step:'inbox'});}};
    const menu=document.querySelector('#rail-menu');if(menu){const b=document.createElement('button');b.type='button';b.setAttribute('role','menuitem');b.innerHTML='<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M5 4h14v16H5z M9 8h6 M9 12h6 M9 16h3"/></svg><span>使用引导</span>';b.onclick=()=>{menu.hidden=true;document.querySelector('#rail-account')?.setAttribute('aria-expanded','false');open().catch(e=>window.creatoropsNotify?.(e.message));};menu.append(b);}
    try{state=await api('/api/onboarding');if(state.should_open)await open({autoConnect:true});}catch{}
  };
  if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',init,{once:true});else init();
})();
