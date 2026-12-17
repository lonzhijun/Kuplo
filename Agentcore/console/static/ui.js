/* App shell. One quiet rail: new task, the four places people work,
   what needs them, then their own tasks. The duty desk's internal sessions
   stay off the list: they live on the 私信 page. */
(() => {
  const embedded = window.parent !== window;
  let parentShell = null;
  if (embedded) { try { parentShell = parent.creatoropsShell; } catch {} }
  window.creatoropsHostShell = parentShell;
  const routes = {home:'/',rules:'/rules',dashboard:'/overview',discovery:'/discovery',library:'/static/workbench.html?view=library',templates:'/static/workbench.html?view=templates',monitor:'/autopilot',bots:'/bots',records:'/static/workbench.html?view=records',debug:'/debug',connections:'/static/workbench.html?view=connections'};
  const workbenchView = new URLSearchParams(location.search).get('view');
  const current = document.body.dataset.view || (location.pathname.includes('workbench') && workbenchView) || (document.querySelector('.search-panel') ? 'discovery' : 'dashboard');
  const hostOrigin = new URLSearchParams(location.search).get('parent') || (document.referrer ? new URL(document.referrer).origin : null);
  window.creatoropsOpen = value => {
    const shell = window.creatoropsShell || parentShell;
    if (shell?.canNavigate(value)) return shell.navigate(value);
    location.assign(value);
  };
  window.creatoropsNavigate = view => {
    if (!routes[view]) return;
    if (embedded && hostOrigin) parent.postMessage({type:'creatorops:navigate',view},hostOrigin);
    else if (window.creatoropsShell) window.creatoropsShell.navigate(routes[view]);
    else location.assign(routes[view]);
  };
  document.addEventListener('click', event => {
    const link = event.target.closest('[data-panel]');
    if (link && Object.hasOwn(routes, link.dataset.panel) && !event.metaKey && !event.ctrlKey && !event.shiftKey) { event.preventDefault(); window.creatoropsNavigate(link.dataset.panel); }
  });
  if (document.head && !document.querySelector('#kuplo-handoff-actions')) {
    const script=document.createElement('script');script.id='kuplo-handoff-actions';
    script.src='/static/handoff-actions.js?v=6';(document.head||document.body).append(script);
  }
  if (embedded) {
    document.body.classList.add('embed');
    if (parentShell) {
      window.creatoropsNotify = text => parent.creatoropsNotify?.(text);
      window.creatoropsRefreshTasks = () => parent.creatoropsRefreshTasks?.();
      document.addEventListener('click', event => {
        if (event.defaultPrevented || event.button !== 0 || event.metaKey || event.ctrlKey || event.shiftKey || event.altKey) return;
        const a = event.target.closest('a[href]');
        if (!a || a.target || a.hasAttribute('download')) return;
        const url = new URL(a.href, location.href);
        if (url.origin !== location.origin || !parentShell.view(url)) return;
        if (url.pathname === location.pathname && url.search === location.search && url.hash && !url.hash.startsWith('#chat=')) return;
        if (!['/', '/autopilot', '/bots', '/rules', '/overview', '/discovery'].includes(url.pathname) && !/^\/static\/(web|index|autopilot|bots|rules|discovery|workbench)\.html$/.test(url.pathname)) return;
        event.preventDefault(); parentShell.navigate(url.href);
      });
      window.addEventListener('hashchange', () => parentShell.syncURL(location.href, window));
      document.addEventListener('keydown', event => {
        if (!(event.metaKey || event.ctrlKey)) return;
        if (event.key.toLowerCase() === 'k') { event.preventDefault(); parent.creatoropsNewTask?.(); }
        if (event.key === '\\') { event.preventDefault(); parent.dispatchEvent(new KeyboardEvent('keydown', {key:'\\',metaKey:event.metaKey,ctrlKey:event.ctrlKey})); }
      });
    }
    return;
  }
  if (!document.querySelector('#kuplo-onboarding-script')) {
    const setupScript=document.createElement('script');setupScript.id='kuplo-onboarding-script';
    setupScript.src='/static/onboarding.js?v=3';(document.head||document.body).append(setupScript);
  }
  document.body.classList.add('standalone');
  document.documentElement.classList.add('shell');

  const notice = document.createElement('div');
  notice.className = 'web-notice'; notice.setAttribute('role','status'); notice.hidden = true;
  document.body.append(notice);
  let noticeTimer;
  window.creatoropsNotify = text => { clearTimeout(noticeTimer); notice.textContent = text; notice.hidden = false; noticeTimer = setTimeout(() => notice.hidden = true, 4000); };

  const esc = value => String(value ?? '').replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
  const icons = {
    plus:'M12 5v14 M5 12h14',
    search:'M11 18a7 7 0 1 0 0-14 7 7 0 0 0 0 14 M20 20l-4-4',
    refresh:'M20 11a8 8 0 1 0-2.35 6.65 M20 5v6h-6',
    creators:'M16 19v-1a4 4 0 0 0-4-4H7a4 4 0 0 0-4 4v1 M9.5 10a3 3 0 1 0 0-6 3 3 0 0 0 0 6 M21 19v-1a4 4 0 0 0-3-3.9 M15.5 4.1a3 3 0 0 1 0 5.8',
    bots:'M12 3v3 M6 6h12a3 3 0 0 1 3 3v8a3 3 0 0 1-3 3H6a3 3 0 0 1-3-3V9a3 3 0 0 1 3-3z M8.5 11v2 M15.5 11v2 M10 16h4',
    chat:'M20 12a8 8 0 0 1-11.6 7.1L4 20l1-4.2A8 8 0 1 1 20 12z',
    rules:'M8 6h11 M8 12h11 M8 18h11 M4 6h.01 M4 12h.01 M4 18h.01',
    book:'M5 4.5A1.5 1.5 0 0 1 6.5 3H19v15H6.5A1.5 1.5 0 0 0 5 19.5z M5 19.5A1.5 1.5 0 0 0 6.5 21H19v-3',
    inbox:'M3 13h5l1.5 3h5L16 13h5 M5.5 5h13L21 13v6H3v-6z',
    overview:'M4 13h6V4H4z M14 20h6v-9h-6z M14 8h6V4h-6z M4 20h6v-3H4z',
    templates:'M4 4h7v7H4z M13 4h7v7h-7z M4 13h7v7H4z M16.5 13v7 M13 16.5h7',
    settings:'M4 7h10 M18 7h2 M4 17h4 M12 17h8 M16 9.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z M10 19.5a2.5 2.5 0 1 0 0-5 2.5 2.5 0 0 0 0 5z',
    log:'M12 8v4l2.5 2.5 M3.5 12a8.5 8.5 0 1 0 2.5-6 M3 4v4h4',
    sidebar:'M4 5h16v14H4z M9.5 5v14',
    menu:'M4 7h16 M4 12h16 M4 17h16',
    moon:'M20 14.5A8 8 0 0 1 9.5 4 8 8 0 1 0 20 14.5z',
    sun:'M12 16a4 4 0 1 0 0-8 4 4 0 0 0 0 8z M12 2v2 M12 20v2 M4.9 4.9l1.4 1.4 M17.7 17.7l1.4 1.4 M2 12h2 M20 12h2 M4.9 19.1l1.4-1.4 M17.7 6.3l1.4-1.4',
    chevron:'m9 5 7 7-7 7',
    trash:'M3 6h18 M9 6V3h6v3 M5 6l1 15h12l1-15 M10 10v7 M14 10v7',
    pin:'M9 3h6l-1 6 3 3v2h-4v7l-2-2v-5H7v-2l3-3z',
    star:'m12 3 2.8 5.7 6.2.9-4.5 4.4 1.1 6.2-5.6-3-5.6 3 1.1-6.2L3 9.6l6.2-.9z',
    debug:'M14.7 6.3a4 4 0 0 0-5.4 5.4L3 18l3 3 6.3-6.3a4 4 0 0 0 5.4-5.4l-2.6 2.6-2.4-.6-.6-2.4z',
    more:'M7.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0 M13.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0 M19.5 12a1.5 1.5 0 1 1-3 0 1.5 1.5 0 0 1 3 0',
  };
  const icon = key => `<svg viewBox="0 0 24 24" aria-hidden="true"><path d="${icons[key]}"/></svg>`;
  const spaces = [['monitor','私信','chat'],['bots','Bots','bots'],['rules','剧本','rules'],['library','知识库','book'],['discovery','创作者','creators']];
  const menu = [['connections','设置','settings'],['templates','任务模板','templates'],['records','操作记录','log'],['debug','值班调试','debug']];
  // Keep the navigation mark still, even when work is in progress.
  const mark = `<span class="ui-mark"><img src="/static/art/kuplo-mark.png" alt="" width="24" height="24"></span>`;
  const isMac = /Mac|iPhone|iPad/.test(navigator.platform || navigator.userAgent);

  const rail = document.createElement('aside');
  rail.className = 'ui-rail'; rail.setAttribute('aria-label','主导航');
  rail.innerHTML = `
    <div class="ui-rail-head">
      <div class="ui-brand" aria-label="Kuplo">${mark}<span>Kuplo</span></div>
      <button class="ui-icon-btn" id="rail-toggle" aria-label="收起侧栏" aria-expanded="true">${icon('sidebar')}</button>
    </div>
    <nav class="ui-nav" aria-label="主导航">
      <button class="ui-new" id="rail-new">${icon('plus')}<span>新任务</span><kbd>${isMac?'⌘':'Ctrl'}K</kbd></button>
      ${spaces.map(([id,label,key]) => `<a href="${routes[id]}" ${id===current?'aria-current="page"':''}>${icon(key)}<span>${label}</span></a>`).join('')}
      <a class="ui-needs" href="${routes.dashboard}" id="rail-needs" ${current==='dashboard'?'aria-current="page"':''}>${icon('inbox')}<span>需要你处理</span><b id="rail-needs-count" hidden></b></a>
    </nav>
    <div class="ui-rail-tabs">
      <div class="ui-rail-tab-group" role="tablist" aria-label="侧栏列表">
        <button class="ui-rail-tab" role="tab" type="button" data-rail-pane="tasks" aria-selected="true" aria-controls="rail-task-scroll"><span>任务</span></button>
        <button class="ui-rail-tab" role="tab" type="button" data-rail-pane="archives" aria-selected="false" aria-controls="rail-archives"><span>私信档案</span></button>
      </div>
      <button class="ui-icon-btn" id="rail-find" aria-label="搜索任务" title="搜索任务">${icon('search')}</button>
      <button class="ui-icon-btn" id="rail-archive-find" type="button" aria-label="搜索私信档案" title="搜索私信档案" aria-expanded="false" hidden>${icon('search')}</button>
    </div>
    <label class="ui-search" id="rail-search-box" hidden>${icon('search')}<input id="rail-search" type="search" placeholder="搜索任务" aria-label="搜索任务" autocomplete="off"></label>
    <label class="ui-search" id="rail-archive-search-box" hidden>${icon('search')}<input id="rail-archive-search" type="search" placeholder="搜索私信档案" aria-label="搜索私信档案" autocomplete="off"></label>
    <div class="ui-rail-lists" data-pane="tasks"><div class="ui-task-pane"><div id="rail-task-scroll" tabindex="0" role="region" aria-label="任务列表，可滚动"><div id="rail-tasks" aria-label="任务"></div></div><span class="ui-scroll-hint" id="rail-task-more" aria-hidden="true" hidden></span></div><section class="ui-archive-pane" aria-label="私信档案分区"><div id="rail-archives" tabindex="0" role="region" aria-label="私信档案列表，可滚动"></div><span class="ui-scroll-hint" id="rail-archive-more" aria-hidden="true" hidden></span></section></div>
    <footer>
      <button class="ui-account" id="rail-account" aria-haspopup="menu" aria-expanded="false" aria-label="更多">${icon('more')}<span>更多</span></button>
      <div class="ui-menu" id="rail-menu" role="menu" hidden>
        ${menu.map(([id,label,key]) => `<a role="menuitem" href="${routes[id]}" ${id===current?'aria-current="page"':''}>${icon(key)}<span>${label}</span></a>`).join('')}
        <hr>
        <button role="menuitem" id="web-theme"></button>
      </div>
    </footer>`;
  const topbar = document.createElement('div');
  topbar.className = 'ui-menu-btn';
  topbar.innerHTML = `<button aria-label="打开导航" id="rail-open">${icon('menu')}</button><a href="/">${mark}<span>Kuplo</span></a>`;
  const scrim = document.createElement('div');
  scrim.className = 'ui-scrim';
  document.body.prepend(rail, topbar, scrim);

  /* Collapse. The rail slides away; a small peek bar keeps "expand" and "new task" where the
     rail's head was, and pointing at the left edge shows the rail as an overlay. ⌘\ toggles.
     The state lives on <html> (boot.js sets it before first paint, so nothing jumps). */
  const root = document.documentElement;
  root.classList.add('shell');
  const toggle = rail.querySelector('#rail-toggle');
  const key = isMac ? '⌘' : 'Ctrl+';
  toggle.title = `收起侧栏 ${key}\\`;
  const peek = document.createElement('div');
  peek.className = 'ui-peek';
  peek.setAttribute('aria-label', '快捷导航');
  const miniSpaces = [...spaces, ['dashboard', '需要你处理', 'inbox']];
  peek.innerHTML = `<button class="ui-icon-btn" id="rail-expand" aria-label="展开侧栏" title="展开侧栏 ${key}\\">${icon('sidebar')}</button>
    <button class="ui-icon-btn" id="rail-peek-new" aria-label="新任务" title="新任务">${icon('plus')}</button>
    <nav class="ui-mini-links" aria-label="快捷导航">${miniSpaces.map(([id,label,key]) => `<a class="ui-icon-btn" data-mini-view="${id}" href="${routes[id]}" aria-label="${label}" title="${label}" ${id===current?'aria-current="page"':''}>${icon(key)}${id==='dashboard'?'<b id="mini-needs-count" hidden></b>':''}</a>`).join('')}</nav>
    <a class="ui-icon-btn ui-mini-settings" data-mini-view="connections" href="${routes.connections}" aria-label="设置" title="设置">${icon('settings')}</a>`;
  if (window.creatoropsShell) new MutationObserver(() => {
    peek.querySelectorAll('[data-mini-view]').forEach(link => {
      if (link.dataset.miniView === document.body.dataset.view) link.setAttribute('aria-current', 'page');
      else link.removeAttribute('aria-current');
    });
  }).observe(document.body, {attributes: true, attributeFilter: ['data-view']});
  const edge = document.createElement('div');
  edge.className = 'ui-edge'; edge.setAttribute('aria-hidden', 'true');
  document.body.prepend(edge, peek);
  let stored = false; try { stored = localStorage.getItem('creatorops.webCollapsed') === 'true'; } catch {}
  const collapse = (value, save) => {
    root.classList.toggle('rail-collapsed', value);
    peek.inert = !value;
    peek.setAttribute('aria-hidden', String(!value));
    root.classList.remove('rail-peek');
    toggle.setAttribute('aria-expanded', String(!value));
    if (save) try { localStorage.setItem('creatorops.webCollapsed', String(value)); } catch {}
    window.creatoropsShell?.notifyNavigation();
  };
  collapse(stored);
  const narrow = () => window.matchMedia('(max-width: 860px)').matches;
  window.creatoropsToggleSidebar = () => {
    if (window.creatoropsShell?.blocked()) return;
    // Narrow windows have no room for a persistent rail, so the same toolbar
    // button opens and closes it as an overlay instead of collapsing it.
    if (narrow()) { document.body.classList.toggle('rail-open'); return; }
    collapse(!root.classList.contains('rail-collapsed'), true);
  };
  toggle.onclick = () => {
    if (narrow()) { document.body.classList.remove('rail-open'); return; }
    collapse(true, true); peek.querySelector('#rail-expand').focus({preventScroll: true});
  };
  peek.querySelector('#rail-expand').onclick = () => { collapse(false, true); toggle.focus({preventScroll: true}); };
  edge.onmouseenter = () => root.classList.add('rail-peek');
  rail.onmouseleave = () => root.classList.remove('rail-peek');
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key === '\\') { event.preventDefault(); collapse(!root.classList.contains('rail-collapsed'), true); }
  });
  topbar.querySelector('#rail-open').onclick = () => document.body.classList.add('rail-open');
  scrim.onclick = () => document.body.classList.remove('rail-open');
  // Transitions only after the first frames, so loading a page never animates the shell.
  requestAnimationFrame(() => requestAnimationFrame(() => root.classList.add('ui-ready')));

  /* Account menu */
  const accountBtn = rail.querySelector('#rail-account'), menuEl = rail.querySelector('#rail-menu');
  const setMenu = open => { menuEl.hidden = !open; accountBtn.setAttribute('aria-expanded', String(open)); };
  accountBtn.onclick = event => { event.stopPropagation(); setMenu(menuEl.hidden); };
  document.addEventListener('click', event => { if (!menuEl.hidden && !menuEl.contains(event.target)) setMenu(false); });
  document.addEventListener('keydown', event => { if (event.key === 'Escape') setMenu(false); });
  // Clicks inside the page frame never reach this document; the rail window
  // losing focus is the signal that the person clicked somewhere else.
  window.addEventListener('blur', () => setMenu(false));

  const themeBtn = rail.querySelector('#web-theme');
  const paintTheme = () => { const dark = document.documentElement.dataset.theme === 'dark'; themeBtn.innerHTML = `${icon(dark ? 'sun' : 'moon')}<span>${dark ? '浅色模式' : '深色模式'}</span>`; };
  paintTheme();
  themeBtn.onclick = () => {
    const next = document.documentElement.dataset.theme === 'dark' ? 'light' : 'dark';
    document.documentElement.dataset.theme = next;
    try { localStorage.setItem('creatorops.theme', next); } catch {}
    paintTheme();
    window.dispatchEvent(new CustomEvent('creatorops:theme', {detail: next}));
  };

  /* New task */
  const newTask = async () => {
    document.body.classList.remove('rail-open');
    if (window.creatoropsNewTask && (window.creatoropsShell || location.pathname === '/')) { window.creatoropsNewTask(); return; }
    try { await window.creatoropsTask?.save('recent_chat', null); } catch {}
    location.assign('/');
  };
  rail.querySelector('#rail-new').onclick = newTask;
  peek.querySelector('#rail-peek-new').onclick = newTask;
  document.addEventListener('keydown', event => {
    if ((event.metaKey || event.ctrlKey) && event.key.toLowerCase() === 'k') { event.preventDefault(); newTask(); }
  });

  /* Task list: every agent conversation, grouped by day, filterable. */
  const busy = ['running','waiting','stopping'];
  const list = rail.querySelector('#rail-tasks');
  const search = rail.querySelector('#rail-search');
  const searchBox = rail.querySelector('#rail-search-box');
  rail.querySelector('#rail-find').onclick = () => { searchBox.hidden = !searchBox.hidden; if (searchBox.hidden) { search.value = ''; paintTasks(); } else search.focus(); };
  search.addEventListener('keydown', event => { if (event.key === 'Escape') { search.value = ''; searchBox.hidden = true; paintTasks(); } });
  let folded = {}; try { folded = JSON.parse(localStorage.getItem('creatorops.railFolded') || '{}'); } catch {}
  const saveFolded = () => { try { localStorage.setItem('creatorops.railFolded', JSON.stringify(folded)); } catch {} };
  /* The rail shows one list at a time; the search button follows the active list. */
  const railLists = rail.querySelector('.ui-rail-lists');
  const PANES = ['tasks', 'archives'];
  const railTabs = PANES.map(pane => rail.querySelector('[data-rail-pane="' + pane + '"]'));
  const findTask = rail.querySelector('#rail-find'), findArchive = rail.querySelector('#rail-archive-find');
  const setPane = (pane, save) => {
    const changed = railLists.dataset.pane !== pane;
    railLists.dataset.pane = pane;
    if (changed && save) window.kuploMotion?.arrive(railLists.querySelector(pane === 'tasks' ? '.ui-task-pane' : '.ui-archive-pane'));
    railTabs.forEach((tab, index) => {
      const on = PANES[index] === pane;
      tab.setAttribute('aria-selected', String(on));
      tab.tabIndex = on ? 0 : -1;
    });
    findTask.hidden = pane !== 'tasks';
    findArchive.hidden = pane !== 'archives';
    if (pane !== 'tasks') rail.querySelector('#rail-search-box').hidden = true;
    if (pane !== 'archives') { rail.querySelector('#rail-archive-search-box').hidden = true; findArchive.setAttribute('aria-expanded', 'false'); }
    if (save) try { localStorage.setItem('creatorops.railPane', pane); } catch {}
  };
  railTabs.forEach((tab, index) => { tab.onclick = () => setPane(PANES[index], true); });
  let savedPane = 'tasks'; try { savedPane = localStorage.getItem('creatorops.railPane') || 'tasks'; } catch {}
  setPane(savedPane, false);
  let items = [], signature = '', loaded = false;
  const activeChat = () => location.pathname === '/' ? new URLSearchParams(location.hash.slice(1)).get('chat') : null;
  const dayStart = offset => { const d = new Date(); d.setHours(0,0,0,0); d.setDate(d.getDate() - offset); return d.getTime() / 1000; };
  const group = t => t >= dayStart(0) ? '今天' : t >= dayStart(1) ? '昨天' : t >= dayStart(7) ? '最近 7 天' : '更早';
  const time = t => {
    const d = new Date(t * 1000);
    return t >= dayStart(0) ? d.toLocaleTimeString('zh-CN', {hour:'2-digit', minute:'2-digit'}) : d.toLocaleDateString('zh-CN', {month:'numeric', day:'numeric'});
  };
  // The duty desk runs its own unattended sessions; people only see them when one needs them.
  const visible = chat => !chat.unattended;
  const paintTasks = () => {
    if (!loaded) { list.innerHTML = ''; return; }
    const q = search.value.trim().toLowerCase();
    const shown = items.filter(visible).filter(c => !q || String(c.title || '').toLowerCase().includes(q)).sort((a,b) => Number(!!b.pinned)-Number(!!a.pinned) || Number(!!b.favorite)-Number(!!a.favorite) || b.updated-a.updated).slice(0, 100);
    if (!shown.length) { list.innerHTML = `<div class="ui-tasks-empty">${q ? '没有匹配的任务' : '交给助手的事会出现在这里'}</div>`; return; }
    const active = activeChat();
    let last = '', html = '';
    for (const chat of shown) {
      const g = chat.pinned ? '置顶' : chat.favorite ? '收藏' : group(chat.updated);
      if (g !== last) { if (last) html += '</div>'; html += `<button type="button" class="ui-group ui-group-toggle" data-group="${esc(g)}" aria-expanded="${!folded['day:'+g]}">${icon('chevron')}${g}</button><div ${folded['day:'+g]?'hidden':''}>`; last = g; }
      const state = chat.browser_handoff ? 'handoff' : busy.includes(chat.status) ? 'running' : chat.status === 'error' ? 'error' : 'idle';
      const label = {handoff:'等你验证', running:'进行中', error:'中断了'}[state] || '';
      html += `<div class="ui-task-row" data-chat="${esc(chat.id)}"><a class="ui-task" href="/#chat=${encodeURIComponent(chat.id)}" data-state="${state}" ${chat.id===active?'aria-current="true"':''} title="${esc(chat.title)}${label ? ' · ' + label : ''}">
        <i aria-hidden="true"></i><span>${esc(chat.title || '未命名任务')}</span><time>${time(chat.updated)}</time>
      </a><div class="ui-task-actions"><button type="button" data-chat-action="more" aria-label="管理会话 ${esc(chat.title)}" aria-haspopup="menu" aria-expanded="false">${icon('more')}</button></div></div>`;
    }
    const settle = window.kuploMotion?.rows(list,'.ui-task-row',row => row.dataset.chat);
    list.innerHTML = html + '</div>';
    settle?.();
  };
  const chatMenu = document.createElement('div');
  chatMenu.className = 'ui-chat-menu'; chatMenu.hidden = true; chatMenu.setAttribute('role','menu');
  document.body.append(chatMenu);
  const chatDialog = document.createElement('dialog');
  chatDialog.className = 'ui-chat-dialog'; chatDialog.setAttribute('aria-labelledby','chat-manage-title');
  chatDialog.innerHTML = `<form><header><h2 id="chat-manage-title"></h2></header><div class="dialog-body"><label for="chat-manage-name">会话名称</label><input id="chat-manage-name" maxlength="100" required autocomplete="off"><p id="chat-manage-description"></p><p id="chat-manage-error" role="alert" hidden></p></div><footer><button type="button" data-dismiss>取消</button><button type="submit" class="wb-primary">保存</button></footer></form>`;
  document.body.append(chatDialog);
  let selectedChat = null, dialogAction = null, menuTrigger = null;
  const menuBackdrop = document.createElement('div'); menuBackdrop.className='ui-chat-backdrop'; menuBackdrop.hidden=true; document.body.append(menuBackdrop);
  menuBackdrop.addEventListener('pointerdown',()=>{closeMenu();focusChat(selectedChat?.id);});
  const closeMenu = () => { menuBackdrop.hidden=true; chatMenu.hidden = true; menuTrigger?.setAttribute('aria-expanded','false'); };
  const focusChat = (id, control = 'more') => {
    const row = [...list.querySelectorAll('[data-chat]')].find(el => el.dataset.chat === id);
    row?.querySelector(`[data-chat-action="${control}"]`)?.focus({preventScroll:true});
  };
  const updateChat = async (chat, action, extra = {}) => {
    const response = await fetch('/api/agent/manage', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({id:chat.id,action,...extra})});
    const data = await response.json(); if (!response.ok) throw Error(data.error || '操作失败，请重试');
    await tasks.refresh();
    if (action !== 'delete') focusChat(chat.id);
    if (action === 'delete') {
      try { if (JSON.parse(localStorage.getItem('creatorops.task.recent_chat') || 'null') === chat.id) { localStorage.removeItem('creatorops.task.recent_chat'); await fetch('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({recent_chat:null})}); } } catch {}
      if (activeChat() === chat.id) newTask();
    }
    return data;
  };
  const openDialog = (chat, action) => {
    selectedChat = chat; dialogAction = action; closeMenu();
    const deleting = action === 'delete', name = chatDialog.querySelector('input'), description = chatDialog.querySelector('#chat-manage-description');
    chatDialog.querySelector('h2').textContent = deleting ? '删除会话' : '重命名会话';
    name.value = chat.title || ''; name.hidden = deleting; name.disabled = deleting;
    chatDialog.querySelector('label').hidden = deleting;
    description.textContent = deleting ? `删除「${chat.title}」的本地会话记录？此操作无法撤销，已发送的私信会保留。` : '';
    description.hidden = !deleting;
    const submit = chatDialog.querySelector('[type=submit]'); submit.textContent = deleting ? '删除会话' : '保存'; submit.disabled = false;
    chatDialog.querySelector('#chat-manage-error').hidden = true;
    chatDialog.showModal(); if (!deleting) { name.focus(); name.select(); } else chatDialog.querySelector('footer [data-dismiss]').focus();
  };
  chatDialog.addEventListener('close', () => { if (selectedChat) focusChat(selectedChat.id); });
  chatDialog.addEventListener('click', event => { if (event.target.closest('[data-dismiss]')) chatDialog.close(); });
  chatDialog.addEventListener('submit', async event => {
    event.preventDefault(); const submit = chatDialog.querySelector('[type=submit]'); submit.disabled = true;
    try { await updateChat(selectedChat, dialogAction, dialogAction === 'rename' ? {title:chatDialog.querySelector('input').value} : {}); chatDialog.close(); if (dialogAction !== 'delete') focusChat(selectedChat.id); }
    catch (error) { const el=chatDialog.querySelector('#chat-manage-error');el.textContent=error.message;el.hidden=false; }
    finally { submit.disabled=false; }
  });
  list.addEventListener('click', async event => {
    const groupButton=event.target.closest('[data-group]');
    if(groupButton){const key='day:'+groupButton.dataset.group;folded[key]=!folded[key];saveFolded();paintTasks();[...list.querySelectorAll('[data-group]')].find(b=>b.dataset.group===groupButton.dataset.group)?.focus({preventScroll:true});return;}
    const button = event.target.closest('[data-chat-action]'); if (!button) return;
    const chat = items.find(c => c.id === button.closest('[data-chat]').dataset.chat); if (!chat) return;
    if (!chatMenu.hidden && selectedChat?.id===chat.id) { closeMenu(); return; }
    closeMenu(); selectedChat=chat;menuTrigger=button;button.setAttribute('aria-expanded','true');
    chatMenu.innerHTML = `<button role="menuitem" data-action="pin">${icon('pin')}${chat.pinned?'取消置顶':'置顶'}</button><button role="menuitem" data-action="favorite">${icon('star')}${chat.favorite?'取消收藏':'收藏'}</button><button role="menuitem" data-action="rename">重命名</button><hr><button role="menuitem" data-action="delete" class="btn-danger">${icon('trash')}删除会话</button>`;
    const r=button.getBoundingClientRect();chatMenu.style.left=Math.max(8,Math.min(r.left,window.innerWidth-192))+'px';chatMenu.hidden=false;menuBackdrop.hidden=false;
    chatMenu.style.top=Math.max(8,Math.min(r.bottom+4,window.innerHeight-chatMenu.offsetHeight-8))+'px';
    chatMenu.querySelector('button').focus();
  });
  chatMenu.addEventListener('click', async event => {
    const button=event.target.closest('[data-action]');if(!button)return;
    const chat=selectedChat,action=button.dataset.action; closeMenu();
    if (action==='rename' || action==='delete') { openDialog(chat,action); return; }
    try { await updateChat(chat,action,{value:!(action==='pin'?chat.pinned:chat.favorite)}); } catch(error) { window.creatoropsNotify(error.message); }
  });
  chatMenu.addEventListener('keydown', event => {
    if(event.key==='Escape'){closeMenu();menuTrigger?.focus();return;}
    const buttons=[...chatMenu.querySelectorAll('button')],index=buttons.indexOf(document.activeElement);
    if(['ArrowDown','ArrowUp','Home','End'].includes(event.key)){event.preventDefault();buttons[event.key==='Home'?0:event.key==='End'?buttons.length-1:(index+(event.key==='ArrowDown'?1:buttons.length-1))%buttons.length].focus();}
    if(event.key==='Tab'){event.preventDefault();closeMenu();focusChat(selectedChat.id);}
  });
  document.addEventListener('pointerdown',event=>{if(!chatMenu.contains(event.target)&&!event.target.closest('[data-chat-action="more"]'))closeMenu();});
  window.addEventListener('resize',closeMenu);window.addEventListener('scroll',closeMenu,true);
  const archiveModelReady=import('/static/archive-model.js?v=2');
  let archiveData = null, archiveSignature = '', archiveChannel = '', archiveQuery = '';
  const paintArchives = async data => {
    if(!data)return;
    const {channelLabel,channelButtons,filterContacts}=await archiveModelReady;
    const archives=rail.querySelector('#rail-archives'),conversations=data.conversations || [];
    archiveData=data;
    const configured=(data.config?.channels || []).filter(c=>c.url && c.enabled !== false).map(c=>({channel:c.name || '',url:c.url}));
    const roster=[...configured,...conversations];
    const signature=JSON.stringify([conversations,archiveChannel,archiveQuery,configured.map(c=>[channelLabel(c),c.url])]);if(signature===archiveSignature)return;archiveSignature=signature;
    const channels=[...new Set(roster.map(channelLabel))];
    if(!channels.includes(archiveChannel))archiveChannel='';
    const words=archiveQuery.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
    const matched=filterContacts(conversations,{channel:archiveChannel,query:archiveQuery});
    const contacts=matched.slice(0,8);
    const selected=location.pathname==='/dossier'?new URLSearchParams(location.search).get('key'):null;
    const moreParams=[];if(archiveChannel)moreParams.push('channel='+encodeURIComponent(archiveChannel));if(words.length)moreParams.push('q='+encodeURIComponent(archiveQuery.trim()));const moreHref='/dossier'+(moreParams.length?'?'+moreParams.join('&'):'');
    archives.innerHTML=`<div class="ui-archive-tools"><div class="platform-switcher" aria-label="切换收件箱">${channelButtons(channels,archiveChannel,roster)}</div><a class="ui-archive-more" href="${moreHref}">更多 <span aria-hidden="true">↗</span></a></div>`+(contacts.length ? contacts.map(c=>`<a class="ui-archive" href="/dossier?key=${encodeURIComponent(c.key)}" ${c.key===selected?'aria-current="page"':''} title="${esc(channelLabel(c))} · @${esc(c.recipient)}"><span>@${esc(c.recipient)}</span></a>`).join('') : `<div class="ui-tasks-empty">${archiveQuery.trim()?'没有匹配的档案':'私信的进展和记忆会保存在这里'}</div>`);
    const strip=archives.querySelector('.platform-switcher'), active=strip?.querySelector('[aria-pressed="true"]');
    if(strip&&active&&strip.scrollWidth>strip.clientWidth){const s=active.getBoundingClientRect(),r=strip.getBoundingClientRect();strip.scrollLeft+=(s.left+s.width/2)-(r.left+r.width/2);}
  };
  const archiveSearch=rail.querySelector('#rail-archive-search'), archiveSearchBox=rail.querySelector('#rail-archive-search-box'), archiveFind=rail.querySelector('#rail-archive-find');
  const setArchiveSearch=(open)=>{archiveSearchBox.hidden=!open;archiveFind.setAttribute('aria-expanded',String(open));if(open){archiveSearch.focus();}else if(archiveSearch.value){archiveSearch.value='';archiveQuery='';archiveSignature='';paintArchives(archiveData);}};
  archiveFind.onclick=()=>setArchiveSearch(archiveSearchBox.hidden);
  const applyArchiveQuery=()=>{archiveQuery=archiveSearch.value;archiveSignature='';paintArchives(archiveData);};
  archiveSearch.addEventListener('input',applyArchiveQuery);
  archiveSearch.addEventListener('search',applyArchiveQuery);
  archiveSearch.addEventListener('keydown',event=>{if(event.key==='Escape'){event.preventDefault();setArchiveSearch(false);archiveFind.focus();}});
  rail.querySelector('#rail-archives').addEventListener('click',event=>{
    const button=event.target.closest('[data-archive-channel]');if(!button)return;
    archiveChannel=button.dataset.archiveChannel;paintArchives(archiveData).then(()=>[...rail.querySelectorAll('[data-archive-channel]')].find(b=>b.dataset.archiveChannel===archiveChannel)?.focus({preventScroll:true}));
  });
  const tasks = window.creatoropsClient.watch({select:'chats', interval:6000, next(data) {
    loaded = true;
    const next = JSON.stringify(data.items || []);
    if (next !== signature) { items = data.items || []; paintTasks(); signature = next; }
  }, error() { if (!items.length) list.innerHTML = '<div class="ui-tasks-empty">任务列表暂不可用</div>'; }});
  search.addEventListener('input', paintTasks);
  paintTasks();
  window.addEventListener('hashchange', () => { paintTasks(); document.body.classList.remove('rail-open'); });
  window.creatoropsRefreshTasks = () => { paintTasks(); tasks.refresh(); };

  /* Fade the lower edge only while there is content below the viewport. */
  const scrollRegions=[
    [rail.querySelector('#rail-task-scroll'),rail.querySelector('#rail-task-more'),list],
    [rail.querySelector('#rail-archives'),rail.querySelector('#rail-archive-more'),rail.querySelector('#rail-archives')],
  ];
  const updateScrollHints=()=>{
    for(const [scroller,hint] of scrollRegions){
      const more=scroller.clientHeight>0 && scroller.scrollHeight-scroller.clientHeight-scroller.scrollTop>3;
      hint.hidden=!more;
    }
  };
  let scrollHintPending=false;
  const queueScrollHints=()=>{if(scrollHintPending)return;scrollHintPending=true;requestAnimationFrame(()=>{scrollHintPending=false;updateScrollHints();});};
  for(const [scroller,hint,content] of scrollRegions){
    scroller.addEventListener('scroll',queueScrollHints,{passive:true});
    if(typeof ResizeObserver!=='undefined'){const observer=new ResizeObserver(queueScrollHints);observer.observe(scroller);if(content!==scroller)observer.observe(content);}
    if(typeof MutationObserver!=='undefined')new MutationObserver(queueScrollHints).observe(content,{childList:true,subtree:true});
  }
  window.addEventListener('resize',queueScrollHints);queueScrollHints();

  /* The page is always reachable; only its count badge is conditional. */
  const needsCount = rail.querySelector('#rail-needs-count');
  const needs = window.creatoropsClient.watch({select:'overview', interval:20000, next(data) {
    const n = data.metrics?.needsHuman ?? (data.handoffs || []).length;
    for (const badge of [needsCount, peek.querySelector('#mini-needs-count')]) {
      const changed = Number(badge.textContent) !== n;
      badge.hidden = !n; badge.textContent = n || '';
      if (changed && n) window.kuploMotion?.arrive(badge);
    }
  }});
  const dmLink = rail.querySelector(`.ui-nav a[href="${routes.monitor}"]`);
  const dutyTag = document.createElement('em');
  dmLink.append(dutyTag);
  const dutyLabels = {
    off:'已关闭', watching:'值班中', working:'值班中', sleeping:'休息中',
    paused:'已接管', blocked:'待处理', waiting:'等浏览器', waiting_to_send:'待发送', error:'遇到问题'
  };
  const duty = window.creatoropsClient.watch({select:'duty', next(d) {
    paintArchives(d);
    const status = d.config?.on ? d.status : 'off';
    const previous = dmLink.dataset.duty;
    dmLink.dataset.duty = status;
    dutyTag.textContent = (d.config?.on && d.config.dry_run ? '演练 · ' : '') + (dutyLabels[status] || '状态未知');
    if (previous && previous !== status) window.kuploMotion?.arrive(dutyTag);
  }, error() {
    dmLink.dataset.duty = 'error';
    dutyTag.textContent = '未连接';
  }});
  window.creatoropsRefreshNeeds = () => needs.refresh();

  fetch('/api/config').then(r => r.ok ? r.json() : null).then(data => {
    const brand = String(data?.brand || '').trim();
    if (brand) rail.querySelector('#rail-account').title = brand;
  }).catch(() => {});
})();
