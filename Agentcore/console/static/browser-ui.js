/* One browser session, any website. Platform logins remain in the original browser. */
(() => {
  const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const labels={disconnected:'等待收件箱网址',connecting:'正在打开工作浏览器',ready:'已打开收件箱页面',working:'助手正在操作',waiting_for_user:'需要你在旁边登录'};
  const panels=new Set();let status=null,busy=false,live,revision=0;
  const api=(path,body)=>window.creatoropsTask.request(path,body);
  const safe=value=>{try{const url=new URL(value);return ['http:','https:'].includes(url.protocol)?esc(url.href):'#';}catch{return '#';}};
  function render(host){
    if(!status)return;
    const compact=host.dataset.compact==='true';host.dataset.state=status.state;
    const prior=host.querySelector('[name=browser]')?.value||'chrome';
    const parkedOpen=host.querySelector('.browser-parked')?.open;
    const tabs=status.tabs||[];
    host.innerHTML=`<div class="browser-heading"><div><${compact?'strong':'h2'}>${compact?'浏览器工作环境':'使用你的浏览器'}</${compact?'strong':'h2'}><span class="browser-state">${esc(labels[status.state]||status.state)}</span></div>${compact?'<a href="/static/workbench.html?view=connections">查看网页 →</a>':''}</div>${compact?'':`<p>助手使用本机 Chrome、Edge 或 Chromium。窗口留在 Kuplo 旁边，不会盖住主界面。空白页不会当作已连接。</p>`}<p class="browser-message" role="status">${esc(status.message||'')}</p><div class="browser-actions">${status.state==='disconnected'?`<button class="wb-primary" data-browser-connect ${busy?'disabled':''}>打开工作浏览器</button><button class="wb-button" data-browser-existing>使用已登录的浏览器</button>${compact?'':`<label class="browser-choice">浏览器<select name="browser"><option value="chrome">Chrome</option><option value="msedge">Edge</option><option value="chromium">Chromium</option></select></label>`}`:status.state==='waiting_for_user'?`<button class="wb-primary" data-browser-resume>我已完成，继续原任务</button>${status.mode==='managed'?'<button class="wb-button" data-browser-reopen>把登录页放到旁边</button>':''}`:status.state==='connecting'?'<span>浏览器准备好后会在这里显示。</span>':compact?'':'<a class="wb-primary" href="/">回到当前任务</a><button class="wb-button" data-browser-disconnect>停止使用</button>'}</div>${compact?'':`<div class="browser-tabs"><h3>当前可用网页</h3>${tabs.length?tabs.map(t=>`<div class="browser-tab"><span>${t.current?'当前':'网页'}</span><div><strong>${esc(t.title||'未命名网页')}</strong><a href="${safe(t.url)}" target="_blank" rel="noreferrer">${esc(t.url)}</a></div></div>`).join(''):'<p>填写收件箱网址后，工作浏览器才会打开。登录状态留在原网站。</p>'}</div><details class="browser-help"><summary>首次使用怎样允许浏览器操作？</summary><p>工作浏览器首次需要在原网站登录，之后会保留登录状态。登录页会出现在 Kuplo 旁边。要沿用日常浏览器已有的登录，请安装 Playwright 扩展，点击「使用已登录的浏览器」并选择页面。</p><a href="${safe(status.extension_help)}" target="_blank" rel="noreferrer">查看浏览器使用说明 ↗</a>${status.detail?`<p>${esc(status.detail)}</p>`:''}</details>`}`;
    if(status.state==='waiting_for_user' && host.dataset.presented!==String(status.handoff_url||status.message||'1')){
      host.dataset.presented=String(status.handoff_url||status.message||'1');
      const payload={type:'creatorops:browser-present'};
      if(window.webkit?.messageHandlers?.kuploBrowser)window.webkit.messageHandlers.kuploBrowser.postMessage({action:'present'});
      else if(window.parent!==window)window.parent.postMessage(payload,location.origin);
    }
    if (['ready','working'].includes(status.state)) {
      const takeover=document.createElement('button');takeover.type='button';takeover.className='wb-primary';takeover.textContent='停止并接管';
      takeover.onclick=()=>act('/api/browser/take-control',{});
      host.querySelector('.browser-actions').append(takeover);
    }
    if (status.mode === 'managed' && status.state === 'ready' && !compact) {
      const mode = document.createElement('button');
      mode.className = 'wb-button'; mode.type = 'button'; mode.dataset.browserBackground = ''; mode.disabled = busy;
      mode.textContent = status.background ? '放到旁边查看' : '退到 Kuplo 后面';
      mode.onclick = () => act('/api/browser/background', {background: !status.background});
      host.querySelector('.browser-actions').append(mode);
    }
    if (status.mode === 'managed' && !compact) {
      const note = document.createElement('p'); note.className = 'browser-message';
      note.textContent = status.background ? '工作浏览器开在旁边，不会抢到 Kuplo 前面。需要登录或验证时，页面会放到主窗口旁。' : '登录或查看用的窗口在 Kuplo 旁边。忙完可以让它退到后面，Kuplo 继续留在前面。';
      host.querySelector('.browser-message').after(note);
    }
    const choice=host.querySelector('[name=browser]');if(choice)choice.value=prior;
    const connect=host.querySelector('[data-browser-connect]');if(connect)connect.onclick=async()=>{
      let url=(status.tabs||[]).find(tab=>/^https?:/.test(tab.url||''))?.url||'';
      if(!url){try{const duty=await api('/api/autopilot');url=(duty.config?.channels||[]).find(channel=>channel.enabled!==false&&channel.url)?.url||'';}catch{}}
      act('/api/browser/connect',{browser:choice?.value||'chrome',mode:'managed',background:true,url});
    };
    const existing=host.querySelector('[data-browser-existing]');if(existing)existing.onclick=()=>act('/api/browser/connect',{browser:choice?.value||'chrome',mode:'existing'});
    const disconnect=host.querySelector('[data-browser-disconnect]');if(disconnect)disconnect.onclick=()=>act('/api/browser/disconnect',{});
    const reopen = host.querySelector('[data-browser-reopen]');
    if (reopen) {
      reopen.textContent = '把登录页放到旁边';
      reopen.hidden = !status.handoff_url;
      reopen.disabled = busy;
      reopen.onclick = () => {
        if (!busy) act('/api/browser/reopen-handoff', {
          chat_id: status.handoff_chat,
          task_id: status.handoff_task,
        });
      };
    }
    const ids = (handoff) => ({
      chat_id: handoff.handoff_chat,
      task_id: handoff.handoff_task,
    });
    const resumeTask = async (handoff) => {
      if (busy) return;
      const result = await act('/api/browser/resume', ids(handoff));
      if (result?.agent_chat) {
        window.creatoropsTask.write('recent_chat', result.agent_chat);
        const target='/#chat=' + encodeURIComponent(result.agent_chat);
        if(location.pathname+location.search+location.hash===target){
          window.dispatchEvent(new CustomEvent('creatorops:browser-resumed',{detail:result.agent_chat}));
        }else{
          window.creatoropsOpen(target);
        }
      }
    };
    const resume = host.querySelector('[data-browser-resume]');
    const actions = host.querySelector('.browser-actions');
    if (resume) {
      resume.textContent = status.handoff_task==='manual-takeover'?'交还助手':'我已完成，交还助手';
      resume.disabled = busy;
      resume.onclick = () => resumeTask(status);
      if (status.handoff_chat && status.handoff_task) {
        const park = document.createElement('button');
        park.className = 'wb-button';
        park.textContent = '稍后验证，先做其他任务';
        park.disabled = busy;
        park.onclick = () => act('/api/browser/park-handoff', ids(status));
        actions.append(park);
      }
    }
    const parked = status.parked_handoffs || [];
    if (parked.length) {
      const list = document.createElement('details');
      list.className = 'browser-parked';
      const chatId = new URLSearchParams(location.hash.slice(1)).get('chat');
      list.open = parkedOpen ?? parked.some(handoff=>handoff.handoff_chat===chatId);
      const summary = document.createElement('summary');
      summary.textContent = '待验证任务（' + parked.length + '）';
      list.append(summary);
      for (const handoff of parked) {
        const item = document.createElement('p');
        item.textContent = handoff.message + ' ';
        if (status.mode === 'managed' && (!handoff.mode || handoff.mode === status.mode) &&
            (!handoff.browser || handoff.browser === status.browser)) {
          const reopen = document.createElement('button');
          reopen.className = 'wb-button';
          reopen.textContent = '打开验证页';
          reopen.disabled = busy || !['ready', 'disconnected'].includes(status.state);
          reopen.onclick = () => act('/api/browser/reopen-handoff', ids(handoff));
          item.append(reopen);
        }
        const button = document.createElement('button');
        button.className = 'wb-button';
        button.textContent = '验证完成，恢复任务';
        button.disabled = busy || status.state !== 'ready';
        button.onclick = () => resumeTask(handoff);
        item.append(button);
        list.append(item);
      }
      actions.after(list);
    }
    const secondary=[...actions.querySelectorAll('[data-browser-existing], [data-browser-disconnect], [data-browser-background], a[href="/"]')];
    if(secondary.length){
      const menu=document.createElement('details');menu.className='handoff-more';
      menu.innerHTML='<summary aria-label="更多浏览器操作" title="更多操作">···</summary><div class="handoff-menu"></div>';
      for(const control of secondary){control.className='handoff-action';menu.querySelector('.handoff-menu').append(control);}
      actions.append(menu);
    }
  }
  const renderAll=()=>panels.forEach(render);
  const receive=next=>{if(!busy&&JSON.stringify(next)!==JSON.stringify(status)){status=next;renderAll();}};
  const failed=error=>{if(!busy)panels.forEach(host=>{const message=host.querySelector('.browser-message');if(message)message.textContent=error.message;});};
  async function refresh(force=false){
    if(busy)return;
    if(!force)return live?.refresh();
    const own=revision;
    try{const next=await api('/api/browser?refresh=1');if(own===revision)receive(next);}
    catch(error){if(own===revision)failed(error);}
  }
  async function act(path,body){if(busy)return;revision++;busy=true;renderAll();try{status=await api(path,body);window.dispatchEvent(new Event('kuplo:handoff-changed'));window.creatoropsRefreshTasks?.();return status;}catch(error){status={...(status||{}),state:status?.state||'disconnected',message:error.message};}finally{busy=false;renderAll();}}
  window.creatoropsBrowserPanel=(host,{compact=false}={})=>{host.dataset.browserWorkspace='';host.dataset.compact=String(compact);host.classList.add('browser-workspace');panels.add(host);if(status)render(host);else host.textContent='正在检查浏览器…';if(!live)live=window.creatoropsClient.watch({select:'browser',interval:3000,next:receive,error:failed});};
  window.creatoropsBrowserRefresh=()=>refresh(true);
})();
