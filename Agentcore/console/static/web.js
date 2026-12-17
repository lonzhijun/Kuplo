/* Home + conversation. One composer drives the agent; the step list and the
   "computer" panel show what it is doing. API flow is unchanged from before. */
(() => {
  const $ = selector => document.querySelector(selector);
  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const busyStates = ['running','waiting','stopping'];
  const task = window.creatoropsTask;
  const input = $('#web-brief');
  const homePlaceholder = input.placeholder;
  let current = null, timer = null, sending = false, loading = false, version = 0;
  let messageSignature = '', requestSignature = '', stepSignature = '', draftSignature = '';
  let selectedStep = null, selectedRunKey = null, computerPinned = null;

  const templates = [
    {title:'发现合适的创作者', note:'按城市、领域与粉丝量建立候选名单', icon:'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14 M20 20l-4-4', prompt:'请先确认我的目标地区、创作者领域和粉丝范围，再帮我寻找合适的创作者。列出推荐理由与信息来源。'},
    {title:'起草合作邀约', note:'根据品牌权益写一条自然的合作私信', icon:'M4 20l4-1 11-11-3-3L5 16z M14 6l3 3', prompt:'为短名单中的创作者起草英文合作邀约，引用知识库中已确认的权益和交付要求，留给我审核，不要发送。'},
    {title:'处理网页私信', note:'读取私信、梳理待办并保存回复草稿', icon:'M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.2A8 8 0 1 1 20 12z', prompt:'请使用浏览器读取当前网站的私信，梳理待处理事项并保存回复草稿供审核。'},
    {title:'跟进未回复的合作', note:'整理待跟进名单，准备简短跟进草稿', icon:'M4 12a8 8 0 0 1 14-5.3L20 9 M20 4v5h-5 M20 12a8 8 0 0 1-14 5.3L4 15 M4 20v-5h5', prompt:'检查目前等待回复的创作者，列出最近沟通时间，并为适合跟进的人准备一条简短英文草稿。不要发送。'},
    {title:'核对合作规则', note:'从知识库整理权益、交付与注意事项', icon:'M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3', prompt:'从知识库整理本次合作的权益、交付要求、预约规则和注意事项。每项注明来源，未知事项单独列出。'},
    {title:'回顾今日运营', note:'已处理、等待回复与需要你决定的事', icon:'M4 20V10 M10 20V4 M16 20v-7 M22 20H2', prompt:'根据今天的运行记录，整理运营日报：已完成的沟通、待回复的合作、需要人工决定的事项和建议的下一步。'},
  ];
  const svg = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const toolNames = {read:'阅读文件',write:'写入文件',edit:'更新文件',bash:'执行命令',exec_command:'执行命令',web_search:'检索网页',web_fetch:'读取网页',ask_user_question:'等待你的回复',skill:'调用技能',browser:'操作浏览器'};
  const toolIcons = {read:'M6 3h9l4 4v14H6z M14 3v5h5',write:'M4 20l4-1 11-11-3-3L5 16z',edit:'M4 20l4-1 11-11-3-3L5 16z',bash:'M4 5h16v14H4z M7 10l3 2-3 2 M12 15h5',exec_command:'M4 5h16v14H4z M7 10l3 2-3 2 M12 15h5',web_search:'M12 21a9 9 0 1 0 0-18 9 9 0 0 0 0 18z M3 12h18 M12 3c2.5 2.5 3.5 5.5 3.5 9s-1 6.5-3.5 9c-2.5-2.5-3.5-5.5-3.5-9s1-6.5 3.5-9z',skill:'M14.7 6.3a4 4 0 0 0-5.4 5.4L4 17v3h3l5.3-5.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z',ask_user_question:'M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.2A8 8 0 1 1 20 12z'};

  /* ---------- Input persistence ---------- */
  input.value = task.read('input', '');
  const grow = () => { if (!input.value) { input.style.height = ''; return; } input.style.height = 'auto'; input.style.height = Math.min(input.scrollHeight, 260) + 'px'; };
  input.addEventListener('input', () => { task.write('input', input.value); grow(); });
  window.addEventListener('pagehide', () => { task.write('input', input.value); fetch('/api/workspace', {method:'POST', headers:{'Content-Type':'application/json'}, body:JSON.stringify({input:input.value}), keepalive:true}).catch(() => {}); });
  const request = (path, body, signal) => window.creatoropsClient.request(path, body, {signal});
  const showError = text => { $('#chat-error').textContent = text; $('#chat-error').hidden = !text; };
  const setHash = id => { history.replaceState(null, '', id ? '#chat=' + encodeURIComponent(id) : location.pathname); window.creatoropsHostShell?.syncURL(location.href, window); window.creatoropsRefreshTasks?.(); };

  /* ---------- Steps ---------- */
  const parseArgs = raw => { try { return typeof raw === 'string' ? JSON.parse(raw) : (raw || {}); } catch { return {raw}; } };
  const stepSummary = t => {
    const a = parseArgs(t.arguments);
    const text = a.description || a.name || a.query || a.url || a.path || a.file_path || a.pattern || a.command || a.raw || '';
    const summary=String(text).replace(/\s+/g, ' ').trim();
    return /[\u3400-\u9fff]/.test(summary)||!a.description ? summary : ({read:'读取已保存的资料',bash:'执行任务步骤',exec_command:'执行任务步骤',web_search:'检索公开资料',web_fetch:'读取网页内容',write:'保存整理结果',edit:'更新资料'})[t.name]||'处理当前任务步骤';
  };
  const stepDetail = t => {
    const a = parseArgs(t.arguments);
    if (a.command) return '$ ' + a.command;
    if (a.raw) return String(a.raw);
    return Object.keys(a).length ? JSON.stringify(a, null, 2) : '（没有参数）';
  };
  const stepState = (t, busy) => t.status === 'done' ? 'done' : t.status === 'error' ? 'error' : busy ? (t.id && current?.pending?.callId === t.id ? 'waiting' : 'running') : 'stopped';
  const stateLabel = {done:'完成', error:'失败', running:'进行中', waiting:'等待确认', stopped:'已结束'};
  const stateIcon = {done:'M5 12.5l4.5 4.5L19 7.5', error:'M7 7l10 10 M17 7L7 17', running:'', stopped:'M8 12h8'};

  const activity=window.creatoropsActivity;
  const openReceipts=new Set();
  const processList=(tools,scope='active')=>`<ol>${tools.map((t,i)=>{
    const state=stepState(t,scope==='active'&&busyStates.includes(current?.status));
    const duration = t.duration_ms == null ? '' : ' · ' + activity.duration(t.duration_ms/1000);
    return `<li data-state="${state}"><button type="button" data-step="${i}" data-scope="${esc(scope)}"><span class="step-tool">${svg(toolIcons[t.name]||toolIcons.bash)}${esc(toolNames[t.name]||t.name)}</span><span class="step-text">${esc(stepSummary(t))}</span><small>${stateLabel[state]}${duration}</small></button></li>`;
  }).join('')}</ol>`;
  function bindProcess(host){
    host.querySelectorAll('[data-step]').forEach(b=>b.onclick=()=>{
      const run=b.dataset.scope==='active'?null:activity.receipts(current).map(r=>r.run).find(r=>(r.turn_id||String(r.timing?.started_at||'legacy'))===b.dataset.scope);
      selectedStep=Number(b.dataset.step);selectedRunKey=run?(run.turn_id||String(run.timing?.started_at||'legacy')):null;renderScreen(current);setComputer(true);
    });
    host.querySelectorAll('details[data-receipt]').forEach(d=>{
      d.addEventListener('toggle',()=>{if(d.open)openReceipts.add(d.dataset.receipt);else openReceipts.delete(d.dataset.receipt);});
    });
  }
  const chevron = svg('m9 5 7 7-7 7');
  const stepCount = tools => tools?.length ? `${tools.length} 步操作` : '';
  function receiptHTML(run, showAvatar) {
    const key = run.turn_id || String(run.timing?.started_at || 'legacy');
    const state = run.status === 'error' ? 'error' : run.status === 'stopped' ? 'stopped' : 'done';
    const view = activity.describe(run);
    const duration = run.timing?.total_ms == null ? '' : activity.duration(run.timing.total_ms / 1000);
    const portrait = showAvatar ? `<img src="/static/art/kupo/${state}.svg" width="36" height="32" alt="">` : '';
    const label = `${portrait}<span class="outcome-icon">${svg(stateIcon[state])}</span>
      <span>${esc(view.label)}</span><small>${[stepCount(run.tools), duration].filter(Boolean).join(' · ')}</small>`;
    if (!run.tools?.length) return `<div class="turn-result" data-state="${state}">${label}</div>`;
    return `<details class="turn-receipt" data-state="${state}" data-receipt="${esc(key)}" ${openReceipts.has(key)?'open':''}>
      <summary class="turn-result">${label}${chevron}</summary>
      <div class="receipt-process">${processList(run.tools,key)}</div></details>`;
  }
  function renderSteps(data) {
    const box = $('#chat-steps');
    box.hidden = !busyStates.includes(data.status);
    if (box.hidden) {
      box.replaceChildren();
      stepSignature = '';
      return;
    }
    const key = JSON.stringify([data.id,data.turn_id,data.status,data.pending?.method,data.pending?.callId,data.browser_handoff,data.tools]);
    if (key === stepSignature) return;
    const previousPose = box.querySelector('img')?.getAttribute('src');
    const open = box.querySelector('details')?.open && box.dataset.turn === String(data.turn_id);
    stepSignature = key;
    box.dataset.turn = data.turn_id;
    const waiting = data.status === 'waiting' || data.browser_handoff;
    const art = data.status === 'stopping' ? 'waiting'
      : data.browser_handoff || data.pending?.method === 'approval/request' ? 'approval'
      : waiting ? 'question' : data.tools?.length ? 'desk-working' : 'thinking';
    box.innerHTML = `<div class="activity-head">
        <img class="art" src="/static/art/kupo/${art}.svg" alt="">
        <div><strong data-live-label></strong>
        <div class="activity-time"><span data-live-time></span><span data-estimate></span></div></div>
      </div>
      ${data.tools?.length ? `<details class="live-process" ${open?'open':''}>
        <summary>执行过程 · ${stepCount(data.tools)}${chevron}</summary>
        <div class="receipt-process">${processList(data.tools)}</div></details>` : ''}`;
    bindProcess(box);
    if (previousPose !== box.querySelector('img')?.getAttribute('src')) window.kuploMotion?.arrive(box.querySelector('.activity-head'));
  }
  function paintActivity() {
    if (!current || (!busyStates.includes(current.status) && !current.browser_handoff)) return;
    const view = activity.describe(current);
    const label = $('#chat-steps [data-live-label]');
    if (label) {
      const tool = [...(current.tools || [])].reverse().find(t => t.status === 'running');
      const detail = view.animated && tool && parseArgs(tool.arguments)?.description ? stepSummary(tool) : '';
      label.textContent = detail || view.label;
      label.classList.toggle('is-thinking',view.animated);
      $('#chat-steps [data-live-time]').textContent = current.timing?.started_at ? '已用时 ' + activity.duration(view.elapsed) : '';
      $('#chat-steps [data-estimate]').textContent = view.estimate;
    }
    const top = $('#run-state');
    top.textContent = current.browser_handoff ? '等待网页验证' :
      current.status === 'waiting' ? (current.pending?.method === 'approval/request' ? '等你确认' : '等你回复') : current.status === 'stopping' ? '正在停止' : '处理中';
  }
  setInterval(()=>{if(!document.hidden)paintActivity();},1000);

  /* ---------- Computer panel ---------- */
  const computer = $('#computer');
  const setComputer = (open, pinned = true) => {
    if (pinned) computerPinned = open;
    computer.hidden = !open;
    document.body.classList.toggle('computer-open', open);
    $('#computer-toggle').setAttribute('aria-expanded', String(open));
  };
  $('#computer-toggle').onclick = () => setComputer(computer.hidden);
  $('#computer-close').onclick = () => setComputer(false);
  function renderScreen(data) {
    if(selectedRunKey&&data){
      const run=activity.receipts(data).map(r=>r.run).find(r=>(r.turn_id||String(r.timing?.started_at||'legacy'))===selectedRunKey);
      if(run)data=run;else selectedRunKey=null;
    }
    const tools = data?.tools || [];
    const busy = busyStates.includes(data?.status);
    const t = tools[selectedStep ?? tools.length - 1];
    $('#computer-status').textContent = data?.browser_handoff ? '需要你接手网页' : data?.status === 'waiting' ? '等待你的回复' :
      data?.status === 'stopping' ? '正在停止' : busy && !t ? '正在思考' :
      busy && t?.status === 'running' ? '正在' + (toolNames[t.name] || t.name) : tools.length ? '本轮执行记录' : '空闲';
    if (!t) { $('#screen-tool').textContent = '还没有操作'; $('#screen-state').textContent = ''; $('#screen-body').textContent = '助手开始执行后，这里会显示它正在使用的工具和具体内容。'; return; }
    const s = stepState(t, busy);
    $('#screen-tool').innerHTML = `${svg(toolIcons[t.name] || toolIcons.bash)}<span>${esc(toolNames[t.name] || t.name)}</span>`;
    $('#screen-state').textContent = stateLabel[s];
    $('#screen-state').dataset.state = s;
    $('#screen-body').textContent = stepDetail(t);
  }
  window.creatoropsBrowserPanel($('#computer-browser'));

  function renderRouting(data) {
    const host = $('#task-bots');
    const labels = {queued:'等待中', running:'处理中', waiting:'需要你确认', stopping:'正在停止',
      done:'已完成', error:'未完成', stopped:'已停止', skipped:'未执行'};
    const rows = data.delegations || [];
    host.hidden = !rows.length && !data.bot_ref;
    const html = data.bot_ref
      ? `<a href="/bots#bot=${encodeURIComponent(data.bot_ref.id)}">${esc(data.bot_ref.name)} · ${esc(data.bot_label || "Bot")} 对话 →</a>`
      : rows.map(row => {
          const title = esc(row.name) + ' · ' + (labels[row.status] || '待核对');
          return row.chat_id ? `<a href="/#chat=${encodeURIComponent(row.chat_id)}">${title} →</a>` : `<span>${title}</span>`;
        }).join('');
    if (html !== host.dataset.rendered) {
      host.innerHTML = html;
      host.dataset.rendered = html;
    }
  }

  /* ---------- Render conversation ---------- */
  function render(data) {
    current = data;
    task.save('recent_chat', data.id);
    const busy = busyStates.includes(data.status);
    document.body.classList.toggle('has-conversation', data.messages.length > 0 || busy);
    $('#chat-title').textContent = data.title || '新任务';
    document.title = (data.title || '新任务') + ' · Kuplo';
    $('#chat-send').hidden = busy; $('#chat-stop').hidden = !busy;
    $('#chat-stop').disabled = data.status === 'stopping';
    $('#chat-stop').textContent = data.status === 'stopping' ? '正在停止…' : '停止';
    $('#computer-toggle').hidden = false;
    const runState = $('#run-state');
    runState.hidden = !busy && !data.browser_handoff;
    runState.dataset.state = data.browser_handoff ? 'handoff' : data.status;
    input.placeholder = busy ? '可以先写下补充要求，等本轮结束后发送' : '继续追问，或补充要求…';
    runState.textContent = '';
    if (computerPinned === null && (data.browser_handoff)) setComputer(true, false);

    const signature = JSON.stringify([data.messages,data.runs, !data.runs?.length && !busy ? [data.status,data.tools,data.timing] : null]);
    if (signature !== messageSignature) {
      const follow = window.innerHeight + scrollY >= document.documentElement.scrollHeight - 200 || !messageSignature;
      const count = $('#chat-messages').querySelectorAll('.msg').length;
      const receipts=activity.receipts(data);
      $('#chat-messages').innerHTML = data.messages.map((m,index)=>{
        const results = receipts.filter(r => r.after === index);
        const latest = !busy && index === data.messages.length - 1;
        const mood = latest && results[0]?.run.status;
        const avatar = ['done','stopped','error'].includes(mood) ? `kupo/${mood}.svg` : 'kuplo-mark.png';
        const message=m.role==='user'?`<article class="msg msg-user"><p>${esc(m.text)}</p></article>`
          :`<article class="msg msg-assistant"><div class="msg-author"><span class="ui-mark"><img src="/static/art/${avatar}" alt="" width="20" height="20"></span>库宝<button class="copy-reply" type="button" data-copy-reply="${index}" aria-label="复制这条回复" title="复制回复">${svg('M9 9h11v12H9z M15 6V3H4v12h2')}<span>复制</span></button></div><div class="rich-text">${window.creatoropsRichText(m.text)}</div></article>`;
        return message+results.map(r=>receiptHTML(r.run,latest && m.role==='user')).join('');
      }).join('');
      bindProcess($('#chat-messages'));
      if (!messageSignature && data.messages.length) {
        window.kuploMotion?.arrive($('#chat-messages'));
      } else if (data.messages.length > count) {
        window.kuploMotion?.arrive($('#chat-messages').querySelectorAll('.msg')[data.messages.length-1]);
      }
      messageSignature = signature;
      if (follow) requestAnimationFrame(() => window.scrollTo({top: document.documentElement.scrollHeight}));
    }
    renderRouting(data);
    renderSteps(data);
    paintActivity();
    renderScreen(data);
    renderDrafts(data.review_drafts || []);
    showError(data.error || '');
    renderPending(data.pending);
  }
  $('#chat-messages').addEventListener('click', async event => {
    const button = event.target.closest('[data-copy-reply]');
    if (!button) return;
    const message = current?.messages[Number(button.dataset.copyReply)];
    if (message?.role !== 'assistant') return;
    try {
      await navigator.clipboard.writeText(message.text);
      button.querySelector('span').textContent = '已复制';
    } catch { button.querySelector('span').textContent = '请手动复制'; }
    setTimeout(() => { button.querySelector('span').textContent = '复制'; }, 2000);
  });
  function renderDrafts(drafts) {
    const signature = JSON.stringify(drafts);
    if (signature === draftSignature) return;
    draftSignature = signature;
    const list = $('#chat-drafts');
    list.hidden = !drafts.length;
    list.innerHTML = drafts.length ? `<span>${drafts.length} 条回复草稿待你审核</span>` + drafts.map(d => `<a href="/static/workbench.html?${new URLSearchParams({view:'monitor', thread:d.id})}">@${esc(d.recipient)}${svg('M9 6l6 6-6 6')}</a>`).join('') : '';
  }
  function renderPending(pending) {
    document.body.classList.toggle('has-pending-question', Boolean(pending));
    const signature = JSON.stringify(pending);
    if (signature === requestSignature) return;
    requestSignature = signature;
    const box = $('#chat-request'); box.hidden = !pending; box.replaceChildren(); if (!pending) return;
    requestAnimationFrame(() => box.scrollIntoView({block:'nearest'}));
    box.dataset.kind = pending.method;
    if (pending.method === 'approval/request') {
      const call = current.tools?.find(t => t.id === pending.callId);
      box.innerHTML = `<h3>允许这次${esc(toolNames[call?.name || pending.toolName] || "操作")}吗？</h3><p>${esc(pending.displayReason || '助手需要额外权限，请先查看操作内容。')}</p>${pending.reason?`<details><summary>查看技术原因</summary><pre>${esc(pending.reason)}</pre></details>`:""}${call?.arguments ? `<details><summary>查看操作内容</summary><pre>${esc(typeof call.arguments === 'string' ? call.arguments : JSON.stringify(call.arguments, null, 2))}</pre></details>` : ''}<p class="answer-error" role="alert"></p><div class="request-actions"><button class="wb-primary" data-outcome="allowed-once">允许本次</button><button class="wb-button" data-outcome="rejected">拒绝</button></div>`;
      box.querySelectorAll('[data-outcome]').forEach(b => b.onclick = () => answer({outcome: b.dataset.outcome}));
    } else if (pending.method === 'user-question/ask') {
      box.innerHTML = '<form>' + pending.questions.map((q, i) => `<fieldset><legend>${esc(q.question)}${q.options?.length ? `<small>${q.multiSelect?'可多选':'单选'}</small>` : ''}</legend>${q.detail ? `<div class="rich-text">${window.creatoropsRichText(q.detail)}</div>` : ''}${(q.options || []).map(o => `<label class="question-choice"><input type="${q.multiSelect ? 'checkbox' : 'radio'}" name="q${i}" value="${esc(o.label)}"><span>${esc(o.label)}${o.description ? `<small>${esc(o.description)}</small>` : ''}</span></label>`).join('')}${q.intent?.kind === 'approval' ? '' : `<input class="question-custom" name="custom${i}" placeholder="${q.options?.length ? '或输入你的回答' : '输入回答'}" aria-label="${esc(q.question)}">`}</fieldset>`).join('') + '<p class="answer-error" role="alert"></p><div class="request-actions"><button class="wb-primary" type="submit">提交回答</button><button class="wb-button" type="button" data-dismiss>取消</button></div></form>';
      const error = box.querySelector('.answer-error');
      box.querySelector('form').oninput = () => { error.textContent = ''; };
      box.querySelector('form').onsubmit = event => {
        event.preventDefault();
        const form = new FormData(event.target);
        const answers = pending.questions.map((q,i) => ({
          id:q.id, selected:form.getAll('q'+i), custom:String(form.get('custom'+i) || '')
        }));
        const missing = answers.findIndex(a => !a.selected.length && !a.custom.trim());
        if (missing >= 0) {
          error.textContent = answers.length > 1 ? `请先回答第 ${missing+1} 个问题` : '请先选择或填写答案';
          box.querySelectorAll('fieldset')[missing].querySelector('input')?.focus();
          return;
        }
        answer({answers});
      };
      box.querySelector('[data-dismiss]').onclick = () => answer({cancelled: true});
    } else box.innerHTML = '<p>当前操作需要进一步输入。可以停止后重新说明要求。</p>';
  }
  async function answer(result) {
    const pending = current?.pending; if (!pending) return; const id = current.id, own = version;
    const box = $('#chat-request');
    const buttons = [...box.querySelectorAll('.request-actions button')];
    if (buttons.some(button => button.disabled)) return;
    const feedback = box.querySelector('.answer-error');
    feedback.textContent = '';
    buttons.forEach(button => button.disabled = true);
    try {
      const data = await request('/api/agent/answer', {id, rpcId: pending.rpcId, result});
      if (own !== version || current?.id !== id || current.pending?.rpcId !== pending.rpcId) return;
      render(data);
      schedule();
    } catch (error) {
      if (own === version) feedback.textContent = error.message;
    } finally {
      buttons.forEach(button => button.disabled = false);
    }
  }
  function schedule() { clearTimeout(timer); if (current && busyStates.includes(current.status)) timer = setTimeout(refresh, 900); }
  async function refresh() {
    if (!current) return; const snapshot = current, id = current.id, own = version;
    try { const data = await request('/api/agent/chat?id=' + encodeURIComponent(id)); if (own !== version || snapshot !== current) return; render(data); schedule(); }
    catch (error) { if (own !== version || snapshot !== current) return; showError(error.message); timer = setTimeout(refresh, 3000); }
  }

  function chooseRoute(plan) {
    const dialog = $('#task-route'), form = $('#route-form'), options = $('#route-options');
    $('#route-question').textContent = plan.route_question;
    options.innerHTML = plan.options.map(({ref, label}, i) =>
      `<label><input type="checkbox" value="${i}"><span>${esc(label)}<small>${esc(ref.name)} · ${esc(new URL(ref.url).hostname)}</small></span></label>`).join('');
    $('#route-hint').hidden = plan.options.length < 2;
    const run = $('#route-run');
    run.disabled = true;
    run.hidden = !plan.options.length;
    const selected = () => [...options.querySelectorAll(':checked')].map(el => plan.options[Number(el.value)]);
    options.onchange = () => { run.disabled = !selected().length; };
    return new Promise(resolve => {
      let choice = null;
      dialog.onclose = () => resolve(choice);
      $('#route-cancel').onclick = () => dialog.close();
      $('#route-agent').onclick = () => { choice = 'agent'; dialog.close(); };
      form.onsubmit = event => {
        event.preventDefault();
        if (selected().length) { choice = selected(); dialog.close(); }
      };
      dialog.showModal();
    });
  }

  /* ---------- Send ---------- */
  async function sendTask(text, {preserveInput = false, newChat = false} = {}) {
    if (!text || sending || loading || (!newChat && busyStates.includes(current?.status))) return;
    const originalInput = input.value;
    sending = true; $('#chat-send').disabled = true; $('#chat-send').classList.add('is-sending'); showError('');
    const own = ++version;
    try {
      const setup = await request('/api/setup').catch(() => ({model: true}));
      if (!setup.model) {
        sessionStorage.setItem('creatorops.resumeTask', text);
        if (preserveInput) sessionStorage.setItem('creatorops.resumeShortcut', text); else sessionStorage.removeItem('creatorops.resumeShortcut');
        if (newChat) sessionStorage.setItem('creatorops.resumeNewTask', text); else sessionStorage.removeItem('creatorops.resumeNewTask');
        window.creatoropsOpen('/static/workbench.html?view=connections&section=model');
        return;
      }
      const pending = JSON.parse(sessionStorage.getItem('creatorops.resumeContext') || 'null');
      const operation = !newChat && pending && pending.id === current?.id && pending.text === text ? {operation_id: pending.operation_id} : {};
      const payload = {text, ...(!newChat && current ? {id: current.id} : {route_task:true}), ...operation};
      let data = await request('/api/agent/chat', payload);
      if (data.route_question) {
        if (own !== version) return;
        const route_selection = await chooseRoute(data);
        if (!route_selection || own !== version) return;
        data = await request('/api/agent/chat', {...payload, route_selection});
      }
      ['creatorops.resumeContext','creatorops.resumeTask','creatorops.resumeShortcut','creatorops.resumeNewTask'].forEach(k => sessionStorage.removeItem(k));
      if (own !== version) return;
      if (!preserveInput && input.value === originalInput) { input.value = ''; grow(); task.save('input', ''); }
      setHash(data.id); render(data); schedule();
    } catch (error) { showError(error.message); }
    finally { sending = false; $('#chat-send').disabled = false; $('#chat-send').classList.remove('is-sending'); }
  }
  $('#agent-form').addEventListener('submit', event => { event.preventDefault(); sendTask(input.value.trim()); });
  input.addEventListener('keydown', event => { if (event.key === 'Enter' && !event.shiftKey && !event.isComposing) { event.preventDefault(); $('#agent-form').requestSubmit(); } });
  $('#chat-stop').onclick = async () => { const id = current.id, own = version; try { const data = await request('/api/agent/stop', {id}); if (own !== version || current?.id !== id) return; render(data); schedule(); } catch (error) { if (own === version) showError(error.message); } };

  /* ---------- New task / open task ---------- */
  function resetToHome() {
    version++; loading = false; clearTimeout(timer); current = null; selectedStep = null; selectedRunKey = null; computerPinned = null;
    task.save('recent_chat', null); task.save('input', '');
    messageSignature = requestSignature = stepSignature = draftSignature = '';
    setHash(null);
    document.body.classList.remove('has-conversation', 'has-pending-question');
    $('#chat-messages').replaceChildren(); $('#chat-steps').hidden = true; $('#chat-request').hidden = true; renderDrafts([]);
    $('#chat-send').hidden = false; $('#chat-send').disabled = false; $('#chat-stop').hidden = true;
    $('#run-state').hidden = true; $('#computer-toggle').hidden = true; setComputer(false, false);
    $('#chat-title').textContent = '新任务'; document.title = 'Kuplo';
    input.placeholder = homePlaceholder;
    showError(''); input.value = ''; grow(); input.focus(); scrollTo(0, 0);
    homeGreeting.reset();
    if (homeLoaded) paintHomeGreeting();
    refreshHome();
  }
  window.creatoropsNewTask = resetToHome;
  async function openChat(id) {
    const own = ++version; clearTimeout(timer); loading = true; $('#chat-send').disabled = true;
    messageSignature = stepSignature = ''; selectedStep = null; selectedRunKey = null; computerPinned = null; setHash(id);
    try { const data = await request('/api/agent/chat?id=' + encodeURIComponent(id)); if (own !== version) return; render(data); schedule(); }
    catch (error) { if (own === version) showError(error.message); }
    finally { if (own === version) { loading = false; $('#chat-send').disabled = false; } }
  }

  /* ---------- Home content ---------- */
  $('#today').textContent = new Date().toLocaleDateString('zh-CN', {month:'long', day:'numeric', weekday:'short'});
  const homeGreeting = window.creatoropsHomeGreeting();
  const homeState = {pendingCount: 0, browserReady: false, dutyOn: false};
  let homeLoaded = false;
  const paintHomeGreeting = () => {
    const title = $('.greeting'), text = homeGreeting.update(homeState);
    if (title.textContent !== text) title.textContent = text;
    const art = homeState.pendingCount ? 'handoff' : homeState.dutyOn && homeState.browserReady ? 'lead-on' : 'idle-coffee';
    const image = $('.home-mark img');
    const src = '/static/art/kupo/' + art + '.svg';
    if (image.dataset.art !== art) {
      image.dataset.art = art;
      image.src = src;
      if (homeLoaded) window.kuploMotion?.arrive(image);
    }
  };
  function paintDuty(d) {
    homeState.dutyOn = d.config?.on === true;
    const line = $('#duty-line');
    line.hidden = !(d.config?.channels || []).length;
    line.dataset.on = String(homeState.dutyOn);
    line.textContent = homeState.dutyOn ? (d.status === 'paused' ? '浏览器由你接管，交还后继续值班' : d.status === 'blocked' ? '私信值班等待你处理' : `私信值班中 · 已回复 ${d.handled} 条`) : '私信值班关着';
  }
  $('#templates').innerHTML = templates.slice(0, 4).map((t, i) => `<button type="button" class="template" data-template="${i}"><svg aria-hidden="true" viewBox="0 0 24 24"><path d="${t.icon}"/></svg><strong>${esc(t.title)}</strong><span>${esc(t.note)}</span></button>`).join('');
  $('#templates').querySelectorAll('[data-template]').forEach(b => b.onclick = () => { input.value = templates[b.dataset.template].prompt; grow(); task.write('input', input.value); input.focus(); input.setSelectionRange(input.value.length, input.value.length); });
  function paintNeeds(data) {
    const count=data.metrics?.needsHuman ?? (data.handoffs || []).length;
    homeState.pendingCount=count;
    $('#needs-block').hidden=!count;
    $('#needs').textContent=`${count} 件事需要你决定`;
  }
  request('/api/library').then(d => { const n = (d.items || []).length; $('#doc-count').textContent = n ? `知识库 · ${n}` : '知识库'; }).catch(() => {});
  const paintBrowserChip = s => {
    homeState.browserReady = ['ready', 'working', 'waiting_for_user'].includes(s?.state);
    const chip = $('#browser-chip');
    chip.hidden = !s || s.state === 'disconnected';
    chip.dataset.state = s.state;
    chip.querySelector('span').textContent = {ready:'浏览器已就绪', working:'助手正在用浏览器', waiting_for_user:'需要你接手网页', connecting:'等待浏览器允许'}[s.state] || '浏览器';
    if(s.handoff_task==='manual-takeover'&&s.state==='waiting_for_user')chip.querySelector('span').textContent='浏览器由你接管';
  };
  const home = window.creatoropsClient.watch({next(status) {
    for (const [key, paint] of [['overview', paintNeeds], ['duty', paintDuty], ['browser', paintBrowserChip]]) {
      if (status[key]) paint(status[key]);
    }
    homeLoaded = true; paintHomeGreeting();
  }, error() { homeLoaded = true; paintHomeGreeting(); }});
  const refreshHome = () => home.refresh();
  $('#browser-chip').onclick = () => { if (document.body.classList.contains('has-conversation')) setComputer(true); else window.creatoropsOpen('/static/workbench.html?view=connections'); };
  request('/api/setup').then(s => {
    const notice = $('#setup-notice');
    const missing = s.missing || [];
    notice.hidden = !missing.length;
    if (!missing.length) return;
    notice.querySelector('span').textContent = '开始值班前，请先' + missing.map(item =>
      ({model:'保存模型密钥', inbox:'连接已登录的收件箱'})[item.id] || item.text).join('、');
    const link = notice.querySelector('a');
    const first = missing[0].id;
    link.href = first === 'model' ? '/static/workbench.html?view=connections&section=model' : '/autopilot';
    link.textContent = first === 'model' ? '去保存密钥' : '去添加收件箱';
  }).catch(() => {});

  /* ---------- Restore ---------- */
  const restore = (async () => {
    const id = new URLSearchParams(location.hash.slice(1)).get('chat') || task.read('recent_chat');
    if (id) await openChat(id);
    else { try { const saved = await request('/api/workspace'); if (!current && !input.value) { input.value = saved.input || ''; grow(); if (saved.recent_chat) await openChat(saved.recent_chat); } } catch {} }
  })();
  window.addEventListener('hashchange', () => { const next = new URLSearchParams(location.hash.slice(1)).get('chat'); if (next && next !== current?.id) openChat(next); else if (!next && current) resetToHome(); });
  window.addEventListener('creatorops:browser-resumed', event => openChat(event.detail));
  const resume = sessionStorage.getItem('creatorops.resumeTask');
  if (resume) restore.then(() => {
    const newChat = sessionStorage.getItem('creatorops.resumeNewTask') === resume;
    const preserveInput = newChat || sessionStorage.getItem('creatorops.resumeShortcut') === resume;
    if (!preserveInput) input.value = resume;
    if (newChat || !busyStates.includes(current?.status)) sendTask(resume, {preserveInput, newChat});
    else showError('助手仍在处理上一项任务，补充要求已保留。');
  });
  try { const draft = sessionStorage.getItem('creatorops.agentDraft'); if (draft) { sessionStorage.removeItem('creatorops.agentDraft'); input.value = draft; input.focus(); } } catch {}
  grow();
})();
