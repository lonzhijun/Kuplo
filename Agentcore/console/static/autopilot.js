/* 私信 · 值班工位：库宝扫收件箱，工位并行想回复，发送按真人节奏。 */
(() => {
  // A timed-out download may still arrive after the bootstrap has retried it.
  if (window.creatoropsDutyLoaded) return;
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const api = window.creatoropsClient.request;
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  const ago = iso => {
    if (!iso) return '';
    const s = (Date.now() - new Date(iso).getTime()) / 1000;
    return s < 60 ? '刚刚' : s < 3600 ? `${Math.floor(s / 60)} 分钟前` : s < 86400 ? `${Math.floor(s / 3600)} 小时前` : new Date(iso).toLocaleDateString('zh-CN', {month:'numeric', day:'numeric'});
  };
  const archiveTarget = () => new URLSearchParams(location.hash.slice(1)).get('conversation');
  let scrolledArchive = null;
  let state = null, tab = location.hash === '#dossiers' || archiveTarget() ? 'dossiers' : 'recent', sig = '';

  const initial = name => esc((String(name || '?').replace(/^@/, '')[0] || '?').toUpperCase());
  const who = (j, extra) => `<div class="who"><span class="avatar">${initial(j.recipient)}</span><strong>@${esc(j.recipient)}</strong><span class="meta">${esc(j.channel || '')}${extra ? ' · ' + esc(extra) : ''}</span></div>`;

  /* The duty board: the lead watches the inboxes and sends; each desk holds one conversation.
     It shows the real thing: who each desk is answering, what they said, and replies being typed. */
  const X = '<svg viewBox="0 0 24 24" aria-hidden="true"><path d="M6 6l12 12 M18 6 6 18"/></svg>';
  const idleSeats = [
    ['phone','刷手机'], ['book','看书'], ['music','听歌'],
    ['sleep','打盹'], ['coffee','喝咖啡'], ['writing','记笔记']
  ];
  // Each transparent sheet contains two rows of three hand-drawn frames.
  const frames = {
    phone:['reading',0], book:['reading',1], music:['music',0], sleep:['music',1],
    coffee:['coffee',0], writing:['coffee',1], dogKeys:['typing',0], catKeys:['typing',1],
    cat:['blink',0], dog:['blink',1], puzzled:['reaction',0], cheer:['reaction',1]
  };
  function pet(action) {
    const [sheet,row] = frames[action];
    return `<span class="pet" data-action="${action}" data-row="${row}" aria-hidden="true"><img src="/static/art/kupo/pets/${sheet}.webp" alt="" width="1536" height="1024"></span>`;
  }
  function leads(mood, sent) {
    const resting = mood === 'off' || mood === 'idle';
    const cat = resting ? 'sleep' : mood === 'handoff' ? 'puzzled' : 'cat';
    const dog = resting || mood === 'paused' ? 'coffee' : mood === 'working' ? 'dogKeys' : 'dog';
    return `<div class="art pet-pair">${pet(cat)}${pet(sent && mood === 'watching' ? 'cheer' : dog)}</div>`;
  }
  $('#ap-setup .art').outerHTML = leads('watching', false);
  const seatNumber = slot => String(slot + 1).padStart(2,'0');
  const jobLabel = j => j.status === 'ready' ? '待发送' : j.status === 'sending' ? '发送中' : j.followup ? '写跟进' : j.last_in ? '写回复' : '写开场白';
  function seat({slot, job}, index, desks) {
    const [idle, activity] = idleSeats[desks.length === 1 ? 1 : slot % idleSeats.length];
    const cat = desks.length === 1 || slot % 2 === 1;
    const pose = !job ? idle : job.status === 'ready' ? (cat ? 'cat' : 'dog')
      : cat ? 'catKeys' : 'dogKeys';
    return `<article class="desk" data-state="${job?'working':'idle'}" data-facing="${cat && job?'left':'right'}">
      <div class="desk-scene">${pet(pose)}</div>
      <header><span class="desk-no">${seatNumber(slot)}</span><span class="desk-state">${job?jobLabel(job):activity}</span></header>
    </article>`;
  }
  function deskJob({slot,job:j}) {
    // Ready and sending jobs already have a preview and controls in the outbox.
    if (j?.status !== 'thinking') return '';
    return `<article class="desk-job">
      <span class="desk-no">${seatNumber(slot)}</span>
      <div class="desk-task">${who(j,jobLabel(j))}
        <blockquote>${j.last_in ? esc(j.last_in) : '第一次联系，在写开场白'}</blockquote>
      </div>
      <button class="cancel-send" type="button" data-cancel-send="${esc(j.id)}" aria-label="取消给 @${esc(j.recipient)} 的任务">取消任务</button>
    </article>`;
  }
  const sendLabels = {waiting:'等待发送', checking:'核对会话', typing:'正在输入', ready_to_submit:'准备提交', submitting:'正在提交', confirming:'确认发送结果'};
  function board(s, sent) {
    const on = s.config.on, run = s.lead, handoff = s.browser_handoff;
    const mood = !on ? 'off' : s.status === 'paused' ? 'paused' : ['blocked','error'].includes(s.status) ? 'handoff' : run?.kind === 'send' ? 'working' : run?.kind === 'scan' ? 'scan' : s.status === 'sleeping' ? 'idle' : 'watching';
    const sending = s.queue.find(j => j.id === run?.active_job) || s.queue.find(j => j.status === 'sending');
    const title = (() => {
      if (!on) return '库宝下班了';
      if (handoff?.kind === 'browser_control' || s.status === 'paused') return '浏览器由你接管';
      if (handoff) return handoff.url ? '网页需要你帮一下' : '请查看原任务';
      if (s.status === 'blocked') return '值班暂时无法继续';
      if (s.status === 'error') return '值班遇到问题';
      if (s.status === 'sleeping') return '不在值班时段，先休息';
      if (s.status === 'waiting') return '正在等浏览器空闲';
      if (run?.kind === 'scan') return run.yielding ? '正在让出浏览器' : '正在看收件箱';
      if (run?.kind === 'send') return sendLabels[sending?.send_phase] || '准备发送回复';
      return s.status === 'waiting_to_send' ? '回复已准备好' : '在盯着收件箱';
    })();
    const channels = (s.config.channels || []).filter(c => c.enabled !== false).map(c => c.name || c.url).join('、');
    const sub = on ? (s.note && s.note !== '值班中' ? s.note : channels)
      : !channels ? '请在值班设置里启用收件箱。'
      : s.config.dry_run ? '演练时只生成回复，不会发送。'
      : '开启后，助手会在' + channels + '自动回复和跟进。';
    const ready = s.queue.filter(j => j.status !== 'queued');
    const when = j => {
      if (j.status === 'sending') return sendLabels[j.send_phase] || '准备发送';
      if (j.send_after * 1000 > Date.now()) return '等待 ' + Math.max(1, Math.ceil((j.send_after * 1000 - Date.now()) / 1000)) + ' 秒';
      if (s.status === 'blocked') return '等待网页验证';
      if (s.status === 'paused') return '等待交还浏览器';
      return s.lead || s.status === 'waiting' ? '等待浏览器' : '等待发送';
    };
    const outbox = ready.length ? `<div class="outbox"><h3>待发回复 <span class="meta">${ready.length}</span></h3><ol>${ready.map(j => `<li data-state="${esc(j.status)}"><span class="avatar">${initial(j.recipient)}</span><span class="who-name">@${esc(j.recipient)}</span><span class="out-text">${esc(j.reply || '')}${j.send_phase === 'typing' ? '<span class="caret"></span>' : ''}</span><span class="meta">${when(j)}</span><button type="button" class="cancel-send" data-cancel-send="${esc(j.id)}" aria-label="${j.status==='sending'?'停止发送':'取消发送'}给 @${esc(j.recipient)}">${j.status==='sending'?'停止发送':'取消发送'}</button></li>`).join('')}</ol></div>` : '';
    const reveal = window.kuploMotion?.changes($('#lead'), '.board-stats dd, .lead-info h2, .pet-pair img');
    window.creatoropsPatch($('#lead'), `
      <div class="lead-main">
        ${leads(mood, sent)}
        <div class="lead-info">
          <span class="lead-role"><i class="lamp"></i>库宝</span>
          <h2>${title}</h2>
          <p>${esc(sub)}</p>
          <div class="lead-actions">${handoff?.kind==='browser_control' ? '' : on && (handoff || s.status==='blocked') ? (handoff && window.creatoropsHandoff?.controls(handoff) || '<a class="handoff-action handoff-primary" href="/static/workbench.html?view=connections">查看浏览器</a>') : `<button class="wb-button btn-sm" id="ap-wake" type="button" ${on ? '' : 'disabled aria-hidden="true"'}>现在看一眼</button>`}</div>
        </div>
        <dl class="board-stats">
          <div><dt>已回复</dt><dd>${s.handled}</dd></div>
          <div><dt>跟进中</dt><dd>${s.counts.active}</dd></div>
          <div><dt>已达成</dt><dd>${s.counts.achieved}</dd></div>
        </dl>
      </div>
      ${outbox}`);
    $('#lead').dataset.state = mood;
    const cheer = $('#lead [data-action="cheer"]');
    if (cheer) setTimeout(() => {
      if (cheer.isConnected && cheer.dataset.action === 'cheer') cheer.outerHTML = pet('dog');
    }, 1500);
    reveal?.();
    const wake = $('#ap-wake');
    if (wake) wake.onclick = async () => { try { render(await api('/api/autopilot/wake', {})); notify('库宝马上去看收件箱'); } catch (e) { notify(e.message); } };

    const busy = s.desks.filter(d => d.job).length;
    $('#desk-count').textContent = `${busy}/${s.desks.length}`;
    const held = s.queue.filter(j => j.status === 'queued');
    $('#desk-note').textContent = held.length ? `${held.length} 段对话排队中`
      : !on || s.status === 'sleeping' ? '休息中' : busy ? (busy === s.desks.length ? '全部忙碌' : `还有 ${s.desks.length - busy} 个空位`)
      : s.status === 'watching' ? '等待新私信' : '工位空闲';
    const seats = $('#desks');
    seats.style.setProperty('--desk-count', String(s.desks.length || 1));
    const change = window.kuploMotion?.changes(seats,'.desk-state');
    window.creatoropsPatch(seats, s.desks.map(seat).join(''));
    change?.();
    const jobs = $('#desk-jobs');
    const conversations = s.desks.map(deskJob).join('');
    jobs.hidden = !conversations;
    window.creatoropsPatch(jobs, conversations);
    $('#queue').hidden = !held.length;
    $('#queue').innerHTML = held.length ? `<h3 class="section-title">挂起 <span class="meta">${held.length}</span><small>工位空出来就接着处理</small></h3><div class="held">${held.map(j => `<div class="held-item"><span class="avatar">${initial(j.recipient)}</span><div><strong>@${esc(j.recipient)}</strong><span>${esc(j.last_in || '')}</span></div><button type="button" class="cancel-send" data-cancel-send="${esc(j.id)}">取消</button></div>`).join('')}</div>` : '';
  }

  const statusText = {off:'值班已关闭', watching:'值班中', working:'值班中', sleeping:'休息中', paused:'浏览器由你接管', blocked:'等待你处理', waiting:'等你的任务用完浏览器', waiting_to_send:'回复已准备好', error:'值班遇到问题'};
  let selectedBot = '';
  const botKey = c => String(c.id || c.name);
  const currentBot = () => state?.config.channels.find(c => botKey(c) === selectedBot);
  const matchesBot = (c, row) => row.channel === c.name || (c.id && row.channel === c.id);
  function renderBots(s) {
    const channels = s.config.channels || [];
    const bot = currentBot();
    if (!bot) selectedBot = '';
    $('#bot-browser').hidden = !channels.length;
    $('#office').hidden = !channels.length;
    $('#bot-profile').hidden = !bot;
    $('[data-tab="activity"]').hidden = !!bot;
    if (bot && tab === 'activity') tab = 'dossiers';
    const list = channels.map(c => {
      const n = s.conversations.filter(row => matchesBot(c, row)).length;
      const status = c.enabled === false ? '已停用' : !s.config.on ? '休息中' : statusText[s.status] || '已启用';
      return `<button type="button" data-bot="${esc(botKey(c))}" aria-pressed="${botKey(c) === selectedBot}">
        <img src="/static/art/assistant-avatar.png" alt=""><span><b>${esc(c.bot_name || c.name)}</b>
        <small>${esc(status)} · ${n} 段对话</small></span></button>`;
    }).join('');
    window.creatoropsPatch($('#bot-list'), `<button type="button" data-bot="" aria-pressed="${!bot}">全部</button>${list}`);
    const info = bot && s.bots?.find(item => item.id === bot.id);
    if (!bot) return;
    const jobs = [...s.desks.map(d => d.job).filter(Boolean), ...s.queue];
    const tasks = [...new Map(jobs.filter(j => matchesBot(bot,j)).map(j => [j.id,j])).values()];
    const labels = {queued:'等待处理', thinking:'正在准备回复', ready:'等待发送', sending:'正在发送'};
    window.creatoropsPatch($('#bot-profile'), `
      <div class="bot-intro"><div><h2>${esc(bot.bot_name || bot.name)}</h2><small>${esc(bot.url)}</small></div>
      <a class="wb-button btn-sm" href="/bots#bot=${encodeURIComponent(botKey(bot))}">和 Bot 聊天 →</a></div>
      <dl><dt>回复身份</dt><dd>${esc(info?.identity || '沿用剧本设置')}</dd>
      <dt>跟进目标</dt><dd>${esc(s.business_goal || s.config.goal || '尚未设置')} <a class="ap-link" href="/rules">查看剧本</a></dd>
      ${bot.bot_instruction ? `<dt>长期指令</dt><dd>${esc(bot.bot_instruction)}</dd>` : ''}</dl>
      ${info?.ambiguous ? '<p>存在同名收件箱，无法区分档案。请在值班设置里区分名称。</p>' :
        tasks.map(j => `<div class="bot-task"><div><a href="/dossier?key=${encodeURIComponent(j.key)}">${esc(labels[j.status] || j.status)} · @${esc(j.recipient)} →</a>
          <p>${esc(j.reply || j.last_in || '')}</p></div>
          ${j.status === 'queued' ? '' : `<button type="button" class="cancel-send" data-cancel-send="${esc(j.id)}">${j.status === 'sending' ? '停止发送' : '取消任务'}</button>`}</div>`).join('')}`);
  }
  $('#bot-list').onclick = e => {
    const button = e.target.closest('[data-bot]');
    if (!button) return;
    selectedBot = button.dataset.bot;
    tab = selectedBot ? 'dossiers' : 'recent';
    render(state);
  };
  $('#add-bot').onclick = () => {
    openSettings();
    $('#ap-add-channel').click();
    $('#ap-channels .ch-row:last-child .ch-url').focus();
  };
  function render(s) {
    const sent = state && !state.config.dry_run && !s.config.dry_run && s.recent.some(j =>
      j.status === 'sent' && j.id && state.queue.some(pending => pending.id === j.id));
    state = s;
    const on = s.config.on;
    const hasInbox = (s.config.channels || []).some(c => c.enabled !== false && (c.url || c.name));
    $('#ap-toggle').dataset.on = String(on);
    $('#ap-toggle b').textContent = on ? (s.browser_handoff?.kind==='browser_control'?'交还助手':'停止并接管') : (hasInbox ? '开始值班' : '请先启用收件箱');
    const st = $('#ap-status'); st.dataset.state = on ? s.status : 'off';
    st.querySelector('span').textContent = (statusText[on ? s.status : 'off'] || s.status) + (s.config.dry_run ? '（演练模式，不会真的发出）' : '');
    const empty = !(s.config.channels || []).length;
    $('#ap-toggle').hidden = empty && !on;
    $('#ap-setup').hidden = !empty; $('#office').hidden = empty; $('#ap-history').hidden = empty;
    $('#ap-reach').hidden = !on || currentBot()?.enabled === false;
    board(s, sent);
    renderBots(s);

    const handoffs = s.conversations.filter(c => c.status === 'handoff');
    $('#ap-needs').hidden = !handoffs.length;
    $('#handoff-count').textContent = handoffs.length;

    renderTab();
    document.querySelectorAll('[data-resolve]').forEach(b => b.onclick = async () => { try { render(await api('/api/autopilot/resolve', {key: b.dataset.resolve}).then(() => api('/api/autopilot'))); } catch (e) { notify(e.message); } });
  }
  document.addEventListener('click',event=>{
    const row=event.target.closest('[data-conversation]');if(!row||event.target.closest('button,a,summary'))return;
    const target='/dossier?key='+encodeURIComponent(row.dataset.conversation);
    if(window.creatoropsOpen)window.creatoropsOpen(target);else location.assign(target);
  });
  window.addEventListener('kuplo:handoff-ready',()=>{if(state)render(state);});
  const recentLabel = {cancelled:['已取消',''], sent:['已回复','green'], handoff:['交给你','amber'], achieved:['已达成','green'], skipped:['无需回复',''], failed:['发送失败','red']};
  function renderTab() {
    if (!state) return;
    const bot = currentBot();
    const visible = row => matchesBot(bot, row) && !state.bots?.find(b => b.id === bot.id)?.ambiguous;
    const s = bot ? {...state, recent:state.recent.filter(visible), conversations:state.conversations.filter(visible)} : state;
    let html = '';
    if (tab === 'recent') html = s.recent.length ? s.recent.map(j => { const [label, tone] = recentLabel[j.status] || [j.status, '']; return `<div class="row">
        <span class="avatar">${initial(j.recipient)}</span>
        <div class="row-main"><strong>@${esc(j.recipient)} <small>${esc(j.channel)} · ${ago(j.updated)}</small></strong>${j.last_in ? `<span class="quote-in">${esc(j.last_in)}</span>` : ''}${j.reply && j.status === 'sent' ? `<span class="quote-out">${esc(j.reply)}</span>` : j.reason ? `<span>${esc(j.reason)}</span>` : ''}</div>
        <div class="row-actions"><span class="pill" data-tone="${tone}">${label}</span>${['failed','handoff'].includes(j.status)?'<a class="handoff-action handoff-open" href="/overview">前往处理 →</a>':''}</div></div>`; }).join('') : '<p class="ap-empty">处理过的私信会留在这里</p>';
    else if (tab === 'dossiers') html = s.conversations.length ? s.conversations.map(c => `<div class="row" data-conversation="${esc(c.key)}" data-selected="${c.key === archiveTarget()}">
        <span class="avatar">${initial(c.recipient)}</span>
        <div class="row-main"><strong><a href="/dossier?key=${encodeURIComponent(c.key)}">@${esc(c.recipient)}</a> <small>${esc(c.channel)}${c.stage ? ' · ' + esc(c.stage) : ''}</small></strong><span>${esc(c.status==='archived'?'群聊仅归档，不会被自动回复':c.summary || c.last_received || '')}</span>${(c.facts || []).length ? `<span class="facts">${c.facts.map(f => `<i>${esc(f)}</i>`).join('')}</span>` : ''}</div>
        ${c.status==='paused'?`<button type="button" class="handoff-action handoff-open" data-decision="resume" data-key="${esc(c.key)}">恢复跟进</button>`:''}<span class="pill" data-tone="${{active:'blue', achieved:'green', handoff:'amber'}[c.status] || ''}">${{active:'跟进中', achieved:'已达成', handoff:'交给你', paused:'暂停',archived:'仅归档'}[c.status] || c.status}</span></div>`).join('') : '<p class="ap-empty">每段私信会在这里留一份档案：概括、进展和已确认的事实</p>';
    else html = s.activity.length ? s.activity.map(a => `<div class="log"><time>${new Date(a.at).toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'})}</time><span data-kind="${esc(a.kind)}">${esc(a.text)}</span>${a.chat_id ? `<a href="/#chat=${encodeURIComponent(a.chat_id)}">查看过程</a>` : ''}</div>`).join('') : '<p class="ap-empty">值班日志会显示在这里</p>';
    $('#tab-body').innerHTML = html;
    document.querySelectorAll('[data-tab]').forEach(x => x.setAttribute('aria-pressed', String(x.dataset.tab === tab)));
    if (tab === 'dossiers' && archiveTarget() && scrolledArchive !== archiveTarget()) {
      const selected = document.querySelector('.row[data-selected=true]');
      if (selected) { selected.scrollIntoView({block:'nearest'}); scrolledArchive = archiveTarget(); }
    }
  }
  window.addEventListener('hashchange', () => { if (location.hash === '#dossiers' || archiveTarget()) { tab = 'dossiers'; selectedBot = ''; if (state) render(state); } });
  document.querySelectorAll('[data-tab]').forEach(b => b.onclick = () => { tab = b.dataset.tab; if (tab !== 'dossiers') scrolledArchive = null; document.querySelectorAll('[data-tab]').forEach(x => x.setAttribute('aria-pressed', String(x === b))); renderTab(); });

  let primaryBusy = false;
  const controls = () => ['#ap-toggle', '#ap-settings', '#ap-reach'].forEach(selector => {
    const noInbox = !(state?.config.channels || []).some(c => c.enabled !== false && (c.url || c.name));
    $(selector).disabled = !sig || selector === '#ap-toggle' && (primaryBusy || (!state?.config.on && noInbox));
  });
  const live = window.creatoropsClient.watch({select:'duty', interval:2000, next(s) {
    const next = JSON.stringify(s);
    if (next !== sig) { render(s); sig = next; }
    $('#ap-load-error').hidden = true; $('#ap-loading').hidden = true;
    $('#ap-retry').disabled = false; controls();
  }, error() {
    $('#ap-loading').hidden = true; $('#ap-load-error').hidden = false;
    $('#ap-load-error span').textContent = sig ? '暂时无法更新，仍显示上次的内容。' : '暂时没能加载值班工位，请重试。';
    if (!sig) $('#ap-status span').textContent = '等待重新连接';
    $('#ap-retry').disabled = false; controls();
  }});
  const load = () => live.refresh();

  for (const host of [$('#office'), $('#bot-profile')]) host.addEventListener('click',async event=>{const button=event.target.closest('[data-cancel-send]');if(!button||button.disabled)return;button.disabled=true;try{const result=await api('/api/autopilot/cancel-send',{job:button.dataset.cancelSend});notify(result.requires_check?'已停止后续操作，请核对网页上是否已发送':'已取消发送');await load();}catch(error){notify(error.message);button.disabled=false;}});
  $('#ap-retry').onclick = load;

  /* Controls */
  $('#ap-toggle').onclick = async () => {
    const button=$('#ap-toggle');if(button.disabled||primaryBusy)return;primaryBusy=true;button.disabled=true;
    try{
      const on=state.config.on, manual=state.browser_handoff?.kind==='browser_control';
      if(!on && !state.config.channels.some(c=>c.enabled))throw Error('先添加至少一个要值班的私信收件箱');
      if(manual){
        await api('/api/browser/resume',{chat_id:state.browser_handoff.chat_id,task_id:state.browser_handoff.task_id});
        if(!on)await api('/api/autopilot/toggle',{on:true});
      }else if(on)await api('/api/browser/take-control',{});
      else await api('/api/autopilot/toggle',{on:true});
      render(await api('/api/autopilot'));window.dispatchEvent(new Event('kuplo:handoff-changed'));
    }catch(e){notify(e.message);if(/收件箱/.test(e.message))openSettings();}
    finally{primaryBusy=false;button.disabled=false;}
  };
  $('#ap-quick').onsubmit = async ev => {
    ev.preventDefault(); const f = new FormData(ev.target);
    try {
      if (f.get('goal')) await api('/api/content/goal', {goal: f.get('goal')});
      const setup=window.creatoropsOnboarding || window.creatoropsHostShell && parent.creatoropsOnboarding;
      if(setup) await setup.addInbox([{url:f.get('url')}]);
      else { await api('/api/onboarding/inbox',{url:f.get('url')});notify('正在搭建您的私信箱'); }
      await load();
    } catch (e) { notify(e.message); }
  };

  /* Reach out first */
  const reach = $('#reach-dialog');let reachRequestId='';
  $('#ap-reach').onclick = () => { reachRequestId=crypto.randomUUID();$('#reach-note').textContent = '';const channels=(state?.config.channels||[]).filter(c=>c.enabled);$('#reach-channel').innerHTML=(channels.length===1?'':'<option value="">选择收件箱</option>')+channels.map(c=>`<option value="${esc(c.id)}">${esc(c.name)} · ${esc(new URL(c.url).hostname)}</option>`).join('');if (currentBot()?.enabled) $('#reach-channel').value = currentBot().id;reach.showModal(); };
  reach.querySelector('[data-close]').onclick = () => reach.close();
  $('#reach-form').onsubmit = async ev => {
    ev.preventDefault(); const f = new FormData(ev.target),button=ev.target.querySelector('[type=submit]');button.disabled=true;
    try { await api('/api/autopilot/outreach', {request_key:'manual-'+reachRequestId,channel:f.get('channel'), recipient: f.get('recipient'), note: f.get('note')}); reach.close(); ev.target.reset(); notify('助手开始写第一句了'); load(); }
    catch (e) { $('#reach-note').textContent = e.message; }
    finally{button.disabled=false;}
  };

  /* Settings dialog */
  const dlg = $('#ap-dialog'), form = $('#ap-form');
  let audience = 'all';
  const channelRow = (c = {}) => `<div class="ch-row"><input class="ch-name" placeholder="名称" value="${esc(c.name || '')}"><input class="ch-url" type="url" placeholder="收件箱网址" value="${esc(c.url || '')}" data-id="${esc(c.id || '')}"><label class="ap-check"><input type="checkbox" class="ch-on" ${c.enabled === false ? '' : 'checked'}>值班</label><button type="button" class="btn-icon" data-remove aria-label="删除">${X}</button></div>`;
  const setAudience = v => { audience = v; document.querySelectorAll('#ap-audience button').forEach(b => b.setAttribute('aria-pressed', String(b.dataset.value === v))); form.allowlist.hidden = v !== 'allowlist'; };
  function openSettings() {
    const c = state.config;
    $('#ap-channels').innerHTML = (c.channels.length ? c.channels : [{}]).map(channelRow).join('');
    form.allowlist.value = (c.allowlist || []).join(', '); setAudience(c.audience);
    form.workers.value = c.workers; $('#workers-value').textContent = c.workers;
    form.followup_enabled.checked = c.followup.enabled; form.after_hours.value = c.followup.after_hours; form.max.value = c.followup.max;
    form.group_mentions.checked = c.groups === 'mentions'; form.holding_after_minutes.value = c.holding_after_minutes ?? 30;
    form.read_min.value = c.pace.read_min; form.read_max.value = c.pace.read_max;
    form.hours_enabled.checked = c.hours.enabled; form.start.value = c.hours.start; form.end.value = c.hours.end;
    $('#ap-form-note').textContent = ''; dlg.showModal();
  }
  $('#ap-settings').onclick = openSettings;
  $('#ap-close').onclick = () => dlg.close();
  $('#ap-add-channel').onclick = () => $('#ap-channels').insertAdjacentHTML('beforeend', channelRow());
  $('#ap-channels').onclick = e => { if (e.target.closest('[data-remove]')) e.target.closest('.ch-row').remove(); };
  document.querySelectorAll('#ap-audience button').forEach(b => b.onclick = () => setAudience(b.dataset.value));
  form.workers.oninput = () => $('#workers-value').textContent = form.workers.value;
  form.onsubmit = async ev => {
    ev.preventDefault();
    const channels = [...document.querySelectorAll('.ch-row')].map(r => ({id: r.querySelector('.ch-url').dataset.id || undefined, name: r.querySelector('.ch-name').value, url: r.querySelector('.ch-url').value.trim(), enabled: r.querySelector('.ch-on').checked})).filter(c => c.url);
    try {
      const added=channels.filter(c=>!state.config.channels.some(old=>old.url===c.url));
      render(await api('/api/autopilot', {
        channels, audience, allowlist: form.allowlist.value, workers: Number(form.workers.value),
        followup: {enabled: form.followup_enabled.checked, after_hours: Number(form.after_hours.value) || 24, max: Number(form.max.value) || 0},
        pace: {read_min: Number(form.read_min.value) || 0, read_max: Math.max(Number(form.read_max.value) || 0, Number(form.read_min.value) || 0)},
        hours: {enabled: form.hours_enabled.checked, start: form.start.value || '09:00', end: form.end.value || '23:00'},
        groups: form.group_mentions.checked ? 'mentions' : 'archive',
        holding_after_minutes: Math.max(0, Number(form.holding_after_minutes.value) || 0),
      }));
      dlg.close(); notify('值班设置已保存');
      if(added.length){
        const setup=window.creatoropsOnboarding || window.creatoropsHostShell && parent.creatoropsOnboarding;
        if(setup) await setup.addInbox(added);
        else await api('/api/onboarding/inbox',{channels:added});
      }
    } catch (e) { $('#ap-form-note').textContent = e.message; }
  };

  window.creatoropsDutyLoaded = true;
})();
