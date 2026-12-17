/* One interactive thread per inbox. Duty remains on the monitor page. */
(() => {
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const api = window.creatoropsClient.request;
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  // Keep drafts and pending requests independent of the duty board's two-second refresh.
  const drafts = new Map();
  let conversation = null;
  const chatBox = $('#bot-input');
  const chatButton = $('#bot-submit');
  const chatNote = $('#bot-chat-note');
  function openBotChat(bot, ambiguous) {
    const ref = bot && !ambiguous ? {id:bot.id, name:bot.name, url:bot.url} : null;
    const key = ref && JSON.stringify(ref);
    $('#bot-chat').hidden = !ref;
    if (ref) $('#bot-chat-name').textContent = '和 ' + (bot.bot_name || bot.name) + ' 聊天';
    if ((conversation?.key || null) === key) return;
    if (conversation) {
      clearTimeout(conversation.timer);
      drafts.set(conversation.key, chatBox.value);
    }
    conversation = null;
    if (!key) return;
    const view = conversation = {ref, key};
    chatBox.value = drafts.get(key) || '';
    resize();
    $('#bot-log').replaceChildren();
    $('#bot-open').hidden = true;
    $('#bot-retry').hidden = true;
    chatButton.disabled = true;
    $('#bot-chat').classList.remove('has-messages');
    chatNote.textContent = '正在读取对话…';
    readBotChat(view);
  }
  function showBotChat(view, data) {
    if (view !== conversation) return;
    const ref = data.bot_ref;
    if (!ref || ['id','name','url'].some(k => ref[k] !== view.ref[k])) throw Error('收件箱已变更，请重新选择');
    view.id = data.id;
    const log = $('#bot-log');
    const messages = (data.messages || []).slice(-30);
    $('#bot-chat').classList.toggle('has-messages', !!messages.length);
    const signature = JSON.stringify(messages);
    if (signature !== view.signature) {
      const atEnd = log.scrollHeight - log.scrollTop - log.clientHeight < 36;
      window.creatoropsPatch(log, messages.map(m => `<div class="bot-line" data-side="${m.role==='user'?'me':'bot'}"><span>${esc(m.text)}</span></div>`).join(''));
      if (atEnd || !view.signature) log.scrollTop = log.scrollHeight;
      view.signature = signature;
    }
    const waiting = data.pending || data.browser_handoff;
    const busy = ['running','waiting','stopping'].includes(data.status);
    const full = $('#bot-open');
    full.hidden = !data.id;
    full.href = '/#chat=' + encodeURIComponent(data.id || '');
    full.textContent = waiting ? '查看并处理 →' : '完整对话 →';
    chatNote.textContent = data.error || (waiting ? '需要你确认，请打开完整对话。' :
      busy ? '正在处理…' : data.status === 'stopped' ? '已停止' : '');
    chatButton.disabled = busy || !!waiting;
    $('#bot-retry').hidden = true;
    clearTimeout(view.timer);
    if (busy || waiting) view.timer = setTimeout(() => readBotChat(view), 1500);
  }
  async function readBotChat(view) {
    if (view !== conversation || view.posting || view.reading) return;
    view.reading = true;
    try {
      showBotChat(view, await api('/api/agent/chat?bot=' + encodeURIComponent(view.ref.id)));
    } catch (error) {
      if (view === conversation) {
        chatNote.textContent = error.message;
        $('#bot-retry').hidden = false;
      }
    } finally { view.reading = false; }
  }
  $('#bot-retry').onclick = () => { if (conversation) readBotChat(conversation); };
  document.addEventListener('visibilitychange', () => {
    if (!document.hidden && conversation) readBotChat(conversation);
  });
  chatBox.onkeydown = e => {
    if (e.key === 'Enter' && !e.shiftKey && !e.isComposing && e.keyCode !== 229) {
      e.preventDefault();
      if (!chatButton.disabled) $('#bot-compose').requestSubmit();
    }
  };
  $('#bot-compose').onsubmit = async e => {
    e.preventDefault();
    const view = conversation, draft = chatBox.value;
    if (!view || view.posting || chatButton.disabled || !draft.trim()) return;
    view.posting = true;
    chatButton.disabled = true;
    chatNote.textContent = '正在提交…';
    try {
      const data = await api('/api/agent/chat', {bot_ref:view.ref, id:view.id, text:draft.trim()});
      if (drafts.get(view.key) === draft) drafts.delete(view.key);
      if (conversation?.key !== view.key) return;
      if (chatBox.value === draft) { chatBox.value = ''; resize(); }
      if (view !== conversation) return readBotChat(conversation);
      showBotChat(view, data);
      chatBox.focus();
    } catch (error) {
      if (view === conversation) {
        chatNote.textContent = error.message;
        $('#bot-retry').hidden = false;
      }
    } finally { view.posting = false; }
  };

  let state, selectedBot;
  const botKey = c => String(c.id || c.name);
  const currentBot = () => state?.config.channels.find(c => botKey(c) === selectedBot);
  const target = () => new URLSearchParams(location.hash.slice(1)).get('bot');
  function resize() {
    chatBox.style.height = 'auto';
    chatBox.style.height = Math.min(190, Math.max(52,chatBox.scrollHeight)) + 'px';
  }
  chatBox.oninput = resize;
  $('#bot-ideas').onclick = e => {
    const option = e.target.closest('[data-prompt]');
    if (!option) return;
    if (!chatBox.value.trim()) chatBox.value = option.dataset.prompt;
    resize();
    chatBox.focus();
  };
  function render(s) {
    state = s;
    const channels = s.config.channels;
    const requested = target();
    selectedBot = requested || selectedBot;
    let bot = currentBot();
    if (!bot && !requested) bot = channels.find(c => c.enabled !== false) || channels[0];
    selectedBot = bot && botKey(bot);
    const info = bot && s.bots?.find(item => item.id === bot.id);
    const ambiguous = info?.ambiguous;
    window.creatoropsPatch($('#bot-list'), channels.map(c =>
      `<a href="#bot=${encodeURIComponent(botKey(c))}" data-bot="${esc(botKey(c))}" ${bot === c ? 'aria-current="page"':''} title="${esc(c.name)}">
        <img src="/static/art/assistant-avatar.png" alt=""><span>${esc(c.bot_name || c.name)}</span></a>`).join(''));
    $('#bot-empty').hidden = !!bot && !ambiguous;
    $('#edit-bot').hidden = !bot || !!ambiguous;
    if (!bot || ambiguous) {
      $('#bot-empty-title').textContent = ambiguous ? '请先区分同名收件箱' : channels.length ? '这个 Bot 已不可用，请重新选择' : '接入收件箱，开始和 Bot 聊天';
      $('#bot-setup').hidden = false;
      $('#bot-setup').textContent = channels.length ? '查看私信设置' : '接入收件箱';
    } else {
      $('#bot-greeting').textContent = '想让 ' + (bot.bot_name || bot.name) + ' 做什么？';
      $('#bot-status').textContent = bot.enabled === false ? '收件箱已停用' : !s.config.on ? '自动值班已关闭' :
        s.config.dry_run ? '演练模式' : ({watching:'值班中',working:'值班中',paused:'已接管',blocked:'需要处理',sleeping:'休息中',error:'值班异常'}[s.status] || '已开启值班');
    }
    openBotChat(bot, ambiguous);
  }
  window.addEventListener('hashchange', () => {
    if (!state) return;
    selectedBot = target();
    render(state);
    $('#bot-list [aria-current]')?.scrollIntoView({block:'nearest',inline:'nearest'});
  });
  const botForm = $('#bot-form');
  $('#edit-bot').onclick = () => {
    const c = currentBot();
    botForm.dataset.id = botKey(c);
    botForm.dataset.url = c.url;
    botForm.elements.bot_name.value = c.bot_name || '';
    botForm.elements.bot_name.placeholder = c.name;
    botForm.elements.bot_identity.value = c.bot_identity || '';
    botForm.elements.bot_instruction.value = c.bot_instruction || '';
    $('#bot-error').textContent = '';
    $('#bot-dialog').showModal();
  };
  $('#bot-close').onclick = () => $('#bot-dialog').close();
  botForm.onsubmit = async e => {
    e.preventDefault();
    const save = botForm.querySelector('[type=submit]');
    save.disabled = true;
    try {
      const bot = {...botForm.dataset, ...Object.fromEntries(new FormData(botForm))};
      render(await api('/api/autopilot', {bot}));
      $('#bot-dialog').close();
      notify('Bot 设置已保存');
    } catch (err) { $('#bot-error').textContent = err.message; }
    finally { save.disabled = false; }
  };

  window.creatoropsClient.watch({select:'duty', interval:3000, next:render, error() {
    if (!state) $('#bot-empty-title').textContent = '暂时无法读取收件箱，正在重试…';
    else $('#bot-status').textContent = '值班状态更新中';
  }});
})();
