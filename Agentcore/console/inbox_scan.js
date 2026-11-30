/* Bounded inbox inventory. Reads the loaded list; never opens a conversation. */
() => {
  const text=(document.body?.innerText||'').slice(0,40000);
  const heading=[document.title,...[...document.querySelectorAll('h1,[role=heading]')].slice(0,8).map(e=>e.textContent)].join(' ');
  const url=location.href, items=[], seen=new Set();
  const visible=e=>e.getClientRects().length && getComputedStyle(e).visibility!=='hidden';
  const roomMetadata=(row,name)=>{
    const type=String(row.getAttribute?.('data-conversation-type')||row.getAttribute?.('data-chat-type')||'').toLowerCase();
    const group=row.getAttribute?.('data-is-group')==='true'||['group','groupchat','group_chat'].includes(type);
    const label=row.getAttribute?.('aria-label')||'';
    if(group||/(?:群聊|group chat|\d+\s+members)/i.test(label))return {conversation_type:'group'};
    if(['direct','private','single'].includes(type))return {conversation_type:'direct'};
    if(/(?:群(?:聊)?\s*\d*|group\s+chat)\s*$/i.test(name))return {conversation_type:'suspected_group'};
    return {conversation_type:'unknown'};
  };
  const loginPanels=[...document.querySelectorAll('[role=dialog],dialog,[aria-modal=true],[class*=login],[id*=login],[class*=Login],[class*=passport]')].filter(visible);
  const loginPrompt=/(?:扫码|验证码|密码|账号|手机号|短信).{0,8}登录|登录后|请.{0,6}登录|sign[ -]?in|log[ -]?in/i;
  const panelLogin=loginPanels.some(e=>loginPrompt.test((e.innerText||e.textContent||'').slice(0,12000)));
  const login=panelLogin || Boolean([...document.querySelectorAll('input[type=password]')].some(visible)) || /\/(?:accounts\/)?(?:login|signin)(?:[/?#]|$)/i.test(url);
  const verification=[...document.querySelectorAll('iframe[src*=captcha],iframe[src*=challenge]')].some(visible) || /(?:verify.*human|security check|安全验证|验证你是人类|人机验证|滑块验证|图形验证码)/i.test(heading);
  for(const a of [...document.querySelectorAll('a[href]')].slice(0,1500)) {
    if(items.length>=100)break;
    let target;try{target=new URL(a.href,url);}catch{continue;}
    if(target.origin!==location.origin || !/\/(?:t|threads?|conversations?|chats?|messages|dm)\/[^/]+\/?$/i.test(target.pathname))continue;
    if(/\/(?:inbox|all|new|requests|archived|search|unread)\/?$/i.test(target.pathname))continue;
    const label=(a.innerText||a.getAttribute('aria-label')||'').trim();
    if(!label || !a.getClientRects().length)continue;
    target.search='';target.hash='';const id=target.href.replace(/\/$/,'');
    if(seen.has(id))continue;seen.add(id);
    const lines=label.split(/\n+/).map(x=>x.trim()).filter(Boolean);
    const recipient=(a.querySelector('[data-username]')?.getAttribute('data-username')||lines[0]).replace(/^@/,'').slice(0,80);
    items.push({recipient,...roomMetadata(a,recipient),url:target.href,preview:lines.slice(1).join(' ').slice(0,300)});
  }
  for(const row of [...document.querySelectorAll('[data-conversation-id],[data-thread-id]')].slice(0,100)) {
    const id=row.getAttribute('data-conversation-id')||row.getAttribute('data-thread-id');
    const label=(row.innerText||row.getAttribute('aria-label')||'').trim();
    if(!id||!label||!row.getClientRects().length||seen.has('id:'+id))continue;
    seen.add('id:'+id);const lines=label.split(/\n+/).map(s=>s.trim()).filter(Boolean);
    items.push({recipient:lines[0].replace(/^@/,'').slice(0,80),...roomMetadata(row,lines[0]),url,conversation_id:id,preview:lines.slice(1).join(' ').slice(0,300)});
    if(items.length>=100)break;
  }
  // Douyin renders virtual rows rather than conversation links. Read only
  // the stable item ID already bound to each rendered React row; never run
  // handlers, inspect the global store, or invent identity from display names.
  if(/(^|\.)douyin\.com$/i.test(new URL(url).hostname)) {
    for(const row of [...document.querySelectorAll('[data-e2e="conversation-item"]')].slice(0,100)) {
      if(items.length>=100)break;
      if(!visible(row))continue;
      let fiber=row[Object.keys(row).find(k=>k.startsWith('__reactFiber'))],id='';
      for(let depth=0;fiber&&depth<8;depth++,fiber=fiber.return) {
        const value=fiber.memoizedProps?.virtualItem?.id;
        if(typeof value==='string'&&value){id=value;break;}
      }
      const name=row.querySelector('.conversationConversationItemtitle')?.textContent?.trim();
      if(!id||!name||seen.has('id:'+id))continue;
      seen.add('id:'+id);
      items.push({recipient:name.slice(0,80),...roomMetadata(row,name),url,conversation_id:id,preview:(row.querySelector('pre')?.textContent||'').slice(0,300)});
    }
  }
  const empty=/(?:no (?:messages|conversations|chats) yet|no messages|暂无(?:消息|私信|对话)|还没有(?:消息|私信|对话))/i.test(text);
  const inbox=/(?:inbox|messages|chats|收件箱|私信|聊天|消息)/i.test(heading);
  return {url,title:document.title,kind:verification?'verification':login?'login':items.length?'inbox':empty?'empty':inbox?'loading':'unknown',items};
}
