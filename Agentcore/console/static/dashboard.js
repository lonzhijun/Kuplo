/* 需要你处理 · everything the assistant can't decide, one card at a time.
   Two kinds come from /api/overview: a website asking for verification (it lives in a task),
   and a DM the duty desk handed over (open it, handle it, hand it back).
   The duty log and figures come from /api/autopilot. */
(() => {
  const $ = s => document.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const notify = t => window.creatoropsNotify ? window.creatoropsNotify(t) : alert(t);
  const api = window.creatoropsClient.request;
  const clock = iso => { try { return new Date(iso).toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'}); } catch { return ''; } };
  const initial = name => esc((String(name || '?').replace(/^@/, '')[0] || '?').toUpperCase());
  const icon = d => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${d}"/></svg>`;
  const SHIELD = 'M12 3l7 3v5c0 4.5-3 8.3-7 10-4-1.7-7-5.5-7-10V6z M9 12l2 2 4-4';
  // "@Michazo：需要人工：对方…" → "对方…": the name is already in the row title.
  const reasonOf = h => String(h.reason || '').replace(/^@\S+?[：:]\s*/, '').replace(/^需要人工[：:]\s*/, '').trim();

  let sig = '', activity = [], showAll = false;
  /* Duty log: collapsible, remembers its state; shows the latest few until asked for all. */
  const LOG_KEY = 'kuplo.logOpen', LOG_SHORT = 6;
  const setLog = open => {
    $('#log-panel').dataset.open = String(open);
    $('#log-toggle').setAttribute('aria-expanded', String(open));
    $('#log-body').hidden = !open;
  };
  try { setLog(localStorage.getItem(LOG_KEY) === 'true'); } catch { setLog(true); }
  $('#log-toggle').onclick = () => { const open = $('#log-body').hidden; setLog(open); try { localStorage.setItem(LOG_KEY, String(open)); } catch {} };
  function paintLog() {
    const list = showAll ? activity.slice(0, 50) : activity.slice(0, LOG_SHORT);
    $('#log-count').textContent = activity.length || '';
    $('#duty-log').innerHTML = list.length ? list.map(a => `<li data-kind="${esc(a.kind)}"><time>${clock(a.at)}</time><span>${esc(a.text)}</span></li>`).join('') : '<li class="log-empty">打开值班后，这里会记下每一次回复和交接</li>';
    const more = $('#log-more');
    more.hidden = activity.length <= LOG_SHORT;
    more.textContent = showAll ? '收起' : `查看全部 ${Math.min(activity.length, 50)} 条`;
  }
  $('#log-more').onclick = () => { showAll = !showAll; paintLog(); };
  const pop = $('#agent-pop'), instruction = $('#instruction'), delegate = $('#delegate');
  const feedback = pop.querySelector('[role=alert]');
  let editing = null, sending = false;
  function updateSubmit() {
    delegate.disabled = sending || !editing || !instruction.value.trim();
    delegate.textContent = sending ? '正在交给助手…' : '交给助手';
    instruction.readOnly = sending;
    const orb = deck.querySelector('.agent-orb');
    if (orb) orb.disabled = sending;
  }
  function setEditor(open) {
    pop.open = open;
    nav.inert = open;
    const actions = deck.querySelector('.handoff-controls');
    if (actions) actions.inert = open;
    const orb = deck.querySelector('.agent-orb');
    orb.setAttribute('aria-expanded', String(open));
    orb.title = open ? '收起输入框' : '告诉助手怎么做';
    orb.setAttribute('aria-label', orb.title);
    orb.querySelector('span').textContent = orb.title;
  }
  function openAgent(h) {
    if (pop.open) return closeAgent();
    editing = h;
    $('#agent-target').textContent = '@' + String(h.recipient || '').replace(/^@/, '');
    feedback.textContent = '';
    const card = deck.firstElementChild;
    card.querySelector('.handoff-more')?.removeAttribute('open');
    card.querySelector('footer').before(pop);
    updateSubmit();
    setEditor(true);
    instruction.focus({preventScroll:true});
  }
  function closeAgent() {
    setEditor(false);
    editing = null;
    paintCard();
    deck.querySelector('.agent-orb')?.focus({preventScroll:true});
  }
  document.addEventListener('keydown', e => {
    if (pop.open && e.key === 'Escape' && !e.isComposing && !sending) closeAgent();
  });
  instruction.oninput = updateSubmit;
  pop.querySelector('form').onsubmit = async e => {
    e.preventDefault();
    if (sending || !editing || !instruction.value.trim()) return;
    sending = true;
    feedback.textContent = '';
    updateSubmit();
    try {
      await window.creatoropsHandoff.decide(editing.id,'note',instruction.value.trim());
      instruction.value = '';
      closeAgent();
    } catch (error) {
      if (editing) feedback.textContent = error.message || '没能交给助手，请重试';
    } finally {
      sending = false;
      updateSubmit();
    }
  };

  // One card frame. Only the decision and the two lines of evidence vary.
  function decisionFor(h) {
    const reason = reasonOf(h);
    if (h.requires_check) {
      const jobs = Array.isArray(h.send_checks) ? h.send_checks : [];
      return {
        kind:'check', type:'核对发送', title:'这条消息发出去了吗？',
        context:['待核对消息', jobs[0]?.reply || '请打开私信档案查看消息原文。'],
        next:['核对方法', '打开私信，看看对话里有没有这条消息。'],
        detail:jobs.length>1 ? `这条核对完后，还有 ${jobs.length-1} 条需要核对。` : ''
      };
    }
    const browser = h.kind==='browser_verification' || h.kind==='browser_control';
    const search = ['contact_not_found','contact_lookup_timeout'].includes(h.blocker);
    if (browser || search) {
      const control = h.kind==='browser_control';
      const title = search ? '要在整个平台搜索吗？' : control ? '可以交还浏览器了吗？' : '请先完成网页验证';
      const next = search ? '允许助手在当前平台搜索这个账号，或点头像纠正账号。'
        : control ? '操作完成后，点「交还助手」继续任务。'
        : '打开浏览器完成验证，再回来让助手继续。';
      return {
        kind:'task', type:'继续任务', title,
        context:['当前情况', reason || (search ? '联系人里没有找到这个账号。' : '助手已暂停，正在等你处理。')],
        next:['下一步', next]
      };
    }
    const hasMessage = Boolean(h.last_in?.trim());
    const question = h.question?.trim() || '';
    const brief = question.length <= 36 && /^[^？?\n]+[？?]$/.test(question);
    const title = brief ? question : (h.draft ? '这样回复可以吗？' : '这条私信怎么回？');
    const detail = [
      h.holding_sent && '已先回复对方：'+h.holding_sent,
      !brief && question && question !== h.last_in && '需要确认：'+question,
      !question && hasMessage && reason && reason !== h.last_in && '交给你的原因：'+reason,
    ].filter(Boolean).join('\n');
    return {
      kind:'reply', type:'回复私信', title,
      context:hasMessage ? ['对方消息', h.last_in] : ['当前情况', reason || '这段对话需要你来决定。'],
      next:h.draft ? ['建议回复', h.draft] : ['下一步','点助手头像，告诉它该怎么回。'],
      detail
    };
  }

  function line(label, value, style) {
    return `<div class="decision-line ${style}"><span>${label}</span><p dir="auto">${esc(value)}</p></div>`;
  }

  // Recheck after a turn, a resize or opening the inline editor.
  function measureCopy() {
    const content = deck.firstElementChild?.querySelector('.decision-content');
    if (!content || content.classList.contains('expanded')) return;
    const expand = content.querySelector('.expand-copy');
    expand.hidden = true;
    const clipped = [...content.querySelectorAll('h2,p')].some(el =>
      el.scrollHeight > el.clientHeight + 1 || el.scrollWidth > el.clientWidth + 1);
    expand.hidden = !clipped && !content.querySelector('.decision-detail');
  }
  const copyObserver = new ResizeObserver(measureCopy);

  function cardName(h) {
    if (h.kind === 'browser_control') return '浏览器接管';
    if (h.kind === 'browser_verification') return '网页验证';
    return h.recipient ? '@'+String(h.recipient).replace(/^@/,'') : '私信会话';
  }

  function row(h) {
    const card = document.createElement('article');
    card.className = 'need-row';
    const browser = ['browser_verification','browser_control'].includes(h.kind);
    const name = cardName(h);
    const ui = document.createElement('div');
    ui.innerHTML = window.creatoropsHandoff.controls(h);
    const actions = ui.querySelector('.handoff-controls');
    const menu = ui.querySelector('.handoff-menu');
    if (menu && !browser && h.url && !menu.querySelector('[data-handoff]')) {
      menu.insertAdjacentHTML('afterbegin',`<a class="handoff-action handoff-menu-item" href="${esc(h.url)}" data-handoff="${esc(JSON.stringify({kind:h.kind,id:h.id}))}">打开私信</a>`);
    }
    const view = decisionFor(h);
    const status = h.parked ? '已暂存' : h.tier==='must' ? '必须你来' : '';
    const canGuide = !h.requires_check && ui.querySelector('[data-decision="note"]');
    const platform = h.site || h.channel;
    const approve = actions?.querySelector('[data-approve]');
    if (approve && /【待确认[:：]/.test(h.draft)) approve.textContent = '补全回复';
    const moreLabel = view.kind==='reply' && h.holding_sent ? '查看已回复' :
      view.kind==='check' && h.send_checks?.length>1 ? '共 '+h.send_checks.length+' 条' : '展开全文';
    card.dataset.kind = view.kind;
    card.innerHTML = `
      <header class="decision-head" data-must="${h.tier==='must'}">
        <span class="decision-icon">${browser?icon(SHIELD):initial(name)}</span>
        <div><strong>${esc(name)}</strong><span>${view.type}${esc(platform ? ' · '+platform : '')}</span></div>
        <small>${h.urgent===true ? '<b>紧急</b>' : ''}${esc(status)}</small>
      </header>
      <div class="decision-content" tabindex="0">
        <div class="decision-prompt">
          <h2>${esc(view.title)}</h2>
          <button type="button" class="expand-copy" aria-expanded="false" hidden>${moreLabel}</button>
        </div>
        ${line(...view.context,'incoming')}
        ${line(...view.next,'suggestion')}
        ${view.detail ? `<div class="decision-detail">${esc(view.detail)}</div>` : ''}
      </div>
      <footer class="decision-footer">
        ${canGuide ? '<button class="agent-orb" type="button" aria-label="告诉助手怎么做" aria-expanded="false" aria-controls="agent-pop" title="告诉助手怎么做"><span>告诉助手怎么做</span><img src="/static/art/kupo/listen.svg" alt="" draggable="false"></button>' : ''}
      </footer>`;
    const expand = card.querySelector('.expand-copy');
    expand.onclick = () => {
      const content = expand.closest('.decision-content');
      const open = content.classList.toggle('expanded');
      content.scrollTop = 0;
      expand.textContent = open ? '收起' : moreLabel;
      expand.setAttribute('aria-expanded', String(open));
      if (!open) measureCopy();
    };
    if (actions) card.querySelector('footer').prepend(actions);
    if (canGuide) card.querySelector('.agent-orb').onclick = () => openAgent(h);
    return card;
  }

  const deck = $('#needs-list');
  const nav = $('#deck-nav');
  const reduced = matchMedia('(prefers-reduced-motion: reduce)');
  let cards = [], current = 0, displayed = '', drag = null;
  const identity = h => JSON.stringify([h.kind, h.id || h.task_id || h.chat_id || h.recipient]);
  const blocked = () => document.querySelector('dialog[open], .handoff-more[open]');
  const controls = 'button,a,input,textarea,select,summary,details,[contenteditable]';

  function paintCard(direction = 0) {
    const next = JSON.stringify(cards[current]);
    if (pop.open) {
      // Keep the original conversation visible until the editor is closed.
      if (editing && next !== displayed) {
        editing = null;
        feedback.textContent = '待办已更新，请复制要求，收起后重新确认。';
        updateSubmit();
      }
      return;
    }
    const count = cards.length;
    $('#dashboard').classList.toggle('deciding', count > 0);
    $('#decision-deck').hidden = !count;
    nav.hidden = count < 2;
    $('.page-head h1').textContent = count ? `有 ${count} 件事等你决定` : '需要你处理';
    const upcoming = count > 1 && cards[(current + 1) % count];
    $('#next-preview').textContent = upcoming ? '下一张 · ' + cardName(upcoming) : '';
    deck.dataset.depth = Math.min(3,count);
    deck.toggleAttribute('data-left', current < count - 1);
    deck.toggleAttribute('data-right', current > 0);
    $('#list-count').textContent = count ? `${current+1} / ${count}` : '';
    $('#deck-prev').disabled = $('#deck-next').disabled = count < 2;
    if (next === displayed) return;
    instruction.value = '';
    // Keep the shared editor mounted outside the outgoing card between turns.
    if (deck.contains(pop)) $('#log-panel').before(pop);
    displayed = next;
    drag = null;
    deck.querySelector('.leaving')?.remove();
    const card = deck.firstElementChild;
    if (!count || !card || !direction) {
      distanceX = 0;
      copyObserver.disconnect();
      deck.replaceChildren(...(count ? [row(cards[current])] : []));
      if (count) copyObserver.observe(deck.querySelector('.decision-content'));
      return;
    }

    // Keep the wheel and scroll targets mounted across strokes in WebKit.
    const content = card.querySelector('.decision-content');
    const nextCard = row(cards[current]);
    if (!reduced.matches) {
      const outgoing = card.cloneNode(true);
      outgoing.inert = true;
      outgoing.setAttribute('aria-hidden','true');
      outgoing.classList.add('leaving');
      deck.append(outgoing);
      outgoing.querySelector('.decision-content').scrollTop = content.scrollTop;
      const exit = outgoing.animate([
        {transform:card.style.transform || 'none',opacity:1},
        {transform:`translate3d(${-direction*105}%,0,0) rotate(${-direction*5}deg)`,opacity:0}
      ],{duration:220,easing:'cubic-bezier(.22,.54,.44,1)',fill:'forwards'});
      exit.onfinish = () => outgoing.remove();
    }
    card.getAnimations().forEach(a=>a.cancel());
    card.style.transform = '';
    card.querySelector('header').replaceWith(nextCard.querySelector('header'));
    card.dataset.kind = nextCard.dataset.kind;
    content.classList.remove('expanded');
    content.replaceChildren(...nextCard.querySelector('.decision-content').childNodes);
    content.scrollTop = 0;
    measureCopy();
    card.querySelector('footer').replaceWith(nextCard.querySelector('footer'));
    if (!reduced.matches) {
      card.animate([
        {transform:`rotate(${-direction*3}deg) scale(.98)`},
        {transform:'none'}
      ],{duration:225,easing:'cubic-bezier(.19,.74,.2,1)'});
    }
  }

  function priority(item) {
    if (item.parked) return -1;
    return (item.tier==='must' ? 4 : 0) + (item.urgent===true ? 2 : 0) +
      (item.requires_check || item.severity==='high' ? 1 : 0);
  }
  function updateDeck(items) {
    const active = cards[current];
    cards = [...items].sort((a,b)=>priority(b)-priority(a));
    const index = active ? cards.findIndex(h=>identity(h)===identity(active)) : -1;
    current = index >= 0 ? index : 0;
    paintCard();
  }

  function turn(direction) {
    if (blocked() || cards.length < 2) return false;
    current = (current + direction + cards.length) % cards.length;
    paintCard(direction);
    return true;
  }
  $('#deck-prev').onclick = () => turn(-1);
  $('#deck-next').onclick = () => turn(1);
  document.addEventListener('keydown', event => {
    if (event.altKey || event.metaKey || event.ctrlKey || event.shiftKey ||
        event.target.closest('input,textarea,select,[contenteditable]')) return;
    const direction = {ArrowLeft:-1,ArrowRight:1}[event.key];
    if (direction && turn(direction)) event.preventDefault();
  });

  function moveCard(dx) {
    const card = deck.firstElementChild;
    if (!card) return;
    card.getAnimations().forEach(a=>a.cancel());
    const offset = Math.max(-deck.clientWidth, Math.min(dx, deck.clientWidth));
    card.style.transform = `translate3d(${offset}px,0,0) rotate(${reduced.matches ? 0 : offset/64}deg)`;
  }
  function settle() {
    const card = deck.firstElementChild;
    if (!card?.style.transform) return;
    const from = card.style.transform;
    card.style.transform = '';
    if (!reduced.matches) card.animate([{transform:from},{transform:'none'}],{duration:210,easing:'ease-out'});
  }
  deck.addEventListener('pointerdown', e => {
    if (!e.isPrimary || e.button !== 0 || cards.length < 2 || blocked() || e.target.closest(controls)) return;
    distanceX = 0;
    drag = {id:e.pointerId, x:e.clientX, y:e.clientY, time:e.timeStamp, dx:0};
    deck.setPointerCapture(e.pointerId);
  });
  deck.addEventListener('pointermove', e => {
    if (drag?.id !== e.pointerId) return;
    const x = e.clientX-drag.x, y = e.clientY-drag.y;
    if (!drag.dx && Math.abs(y)>6 && Math.abs(y)>Math.abs(x)) { drag=null; return; }
    if (!drag.dx && Math.abs(x)<4) return;
    drag.dx = x;
    moveCard(x);
  });
  function release(e) {
    if (drag?.id !== e.pointerId) return;
    const {dx,time} = drag;
    drag = null;
    const distance = Math.abs(dx);
    const flick = distance>32 && distance/(e.timeStamp-time)>.5;
    if (e.type==='pointerup' && (flick || distance>Math.min(65,deck.clientWidth*.14)) && turn(-Math.sign(dx))) return;
    settle();
  }
  for(const type of ['pointerup','pointercancel','lostpointercapture']) deck.addEventListener(type,release);
  // A physical stroke gets one turn. Momentum never re-arms it.
  let distanceX = 0, turned = false, wheelPhase = 'discrete', idle;
  function resetWheel() {
    clearTimeout(idle);
    if (distanceX && !turned && !drag) settle();
    distanceX = 0;
    turned = false;
  }
  window.addEventListener('kuplo:scroll-phase', e => {
    resetWheel();
    wheelPhase = e.detail;
  });
  $('#decision-deck').addEventListener('wheel', e => {
    if (drag || cards.length < 2 || blocked() || e.ctrlKey || e.metaKey) return;
    const shifted = e.shiftKey && !e.deltaX;
    if (!shifted && Math.abs(e.deltaX) <= Math.abs(e.deltaY)) return;
    const dx = (shifted ? e.deltaY : e.deltaX) * (e.deltaMode === 1 ? 16 : e.deltaMode === 2 ? deck.clientWidth : 1);
    if (!dx) return;
    e.preventDefault();
    if (wheelPhase === 'end') return;
    // Browsers and conventional wheels only expose bursts, not finger lifts.
    if (wheelPhase === 'discrete') {
      clearTimeout(idle);
      idle = setTimeout(resetWheel, 160);
    }
    if (turned) return;
    distanceX += dx;
    if (Math.abs(distanceX) >= 42) {
      turned = true;
      turn(Math.sign(distanceX));
    } else {
      moveCard(-distanceX);
    }
  }, {passive:false, capture:true});
  window.addEventListener('kuplo:handoff-changed',()=>live.refresh());

  function render(ov, ap) {
    const items = ov.handoffs || [], n = items.length;
    const on = !!ap?.config?.on;
    $('#duty-dot').dataset.on = String(on);
    $('#duty-text').textContent = on ? (ap.status === 'paused' ? '浏览器由你接管，交还后继续值班' : ap.status === 'blocked' ? '值班在等待你处理，请打开私信值班查看' : '值班中，其余私信由助手处理') : ap?.config ? '私信值班已关闭' : '暂时无法读取值班状态';
    document.title = (n ? `(${n}) ` : '') + '需要你处理 · Kuplo';

    const hero = $('#hero-art'), pose = n ? 'handoff' : 'all-clear';
    if (hero.dataset.pose !== pose) {
      hero.dataset.pose = pose;
      hero.src = `/static/art/kupo/${pose}.svg`;
    }
    $('#hero-title').textContent = '暂时没有待办';
    $('#hero-note').textContent = ap?.config?.on === false
      ? '开启私信值班后，需要你确认的回复会出现在这里。'
      : '需要你确认的回复和网页验证会出现在这里。';
    const counts = ap?.counts || {};
    const reveal = window.kuploMotion?.changes($('#figures'), 'dd');
    $('#figures').innerHTML = [['已回复', ap?.handled], ['跟进中', counts.active], ['已达成', counts.achieved]]
      .map(([k, v]) => `<div><dt>${k}</dt><dd>${v ?? '—'}</dd></div>`).join('');

    reveal?.();
    updateDeck(items);
    const figures = $('#figures');
    const home = n ? $('#log-body') : $('.needs-hero');
    if (figures.parentElement !== home) {
      if (n) home.prepend(figures);
      else home.append(figures);
    }
    activity = ap?.activity || [];
    paintLog();
  }

  const live = window.creatoropsClient.watch({interval:4000, next(status) {
    if (status.errors?.overview) throw Error(status.errors.overview);
    const ov = status.overview, ap = status.duty || null;
    const next = JSON.stringify([ov.handoffs, ap && [ap.config?.on, ap.status, ap.handled, ap.counts, ap.activity]]);
    if (next !== sig) { render(ov, ap); sig = next; }
    $('#connection-error').hidden = true;
  }, error() {
    const box = $('#connection-error'); box.hidden = false;
    box.innerHTML = `暂时连不上本机服务，显示的是上次的内容 <button type="button" id="retry">重试</button>`;
    $('#retry').onclick = load;
  }});
  const load = () => live.refresh();

  document.addEventListener('click', async ev => {
    const b = ev.target.closest('[data-resolve]');
    if (!b) return;
    b.disabled = true;
    try { await api('/api/autopilot/resolve', {key: b.dataset.resolve}); notify('已交还助手，它会接着处理'); sig = ''; load(); }
    catch (e) { b.disabled = false; notify(e.message); }
  });

})();
