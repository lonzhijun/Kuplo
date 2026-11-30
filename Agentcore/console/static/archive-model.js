/* Shared, local platform marks. Unknown inboxes use a neutral website symbol. */
export const escapeHTML = value => String(value ?? '').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
export const channelLabel = c => { if(String(c.channel||'').trim())return c.channel.trim();try{return new URL(c.url).hostname;}catch{return '其他渠道';} };
export const filterContacts = (rows,{query='',channel='',status=''}={}) => {
  const words=query.trim().toLocaleLowerCase().split(/\s+/).filter(Boolean);
  return rows.filter(c=>(!channel||channelLabel(c)===channel)&&(!status||c.status===status)&&words.every(word=>[c.recipient,...(c.aliases||[]),c.summary,c.stage,c.url,channelLabel(c)].join(' ').toLocaleLowerCase().includes(word)));
};
const globe='<circle cx="12" cy="12" r="9"/><path d="M3 12h18M12 3c5 5 5 13 0 18-5-5-5-13 0-18z"/>';
/* Platform marks are a small open registry: add a row here to support a new
   inbox. The first matching host or channel name wins; unknown inboxes use the
   neutral website mark. "mono" marks inherit --platform-ink so they stay
   legible in light and dark themes. */
const PLATFORMS = [
  {id:'meta', label:'Meta Business Suite', names:['meta','meta business suite','business suite'], hosts:['business.facebook.com'], color:'#0866FF', mark:'<path d="M4 12c0-2.8 1.4-4.8 3.4-4.8 2.8 0 4.2 4.4 5.6 4.4s2.8-4.4 5.6-4.4c2 0 3.4 2 3.4 4.8s-1.4 4.8-3.4 4.8c-2.8 0-4.2-4.4-5.6-4.4s-2.8 4.4-5.6 4.4C5.4 16.8 4 14.8 4 12z"/>'},
  {id:'instagram', label:'Instagram', names:['instagram'], hosts:['instagram.com'], color:'#E4405F', mark:'<rect x="3" y="3" width="18" height="18" rx="5"/><circle cx="12" cy="12" r="4"/><circle cx="17.5" cy="6.5" r=".7" fill="currentColor" stroke="none"/>'},
  {id:'tiktok', label:'TikTok / 抖音', names:['抖音','douyin','tiktok'], hosts:['douyin.com','tiktok.com'], color:'var(--platform-ink, currentColor)', mark:'<path d="M14 3v12a4 4 0 1 1-4-4v3a1 1 0 1 0 1 1V3h3c.5 3 2 4.5 5 5v3c-2-.2-3.6-1-5-2"/>'},
  {id:'youtube', label:'YouTube', names:['youtube','yt'], hosts:['youtube.com','youtu.be'], color:'#FF0033', mark:'<rect x="3" y="6" width="18" height="12" rx="4"/><path d="m10 9.5 4.5 2.5-4.5 2.5z"/>'},
  {id:'x', label:'X', names:['x','twitter'], hosts:['x.com','twitter.com'], color:'var(--platform-ink, currentColor)', mark:'<path d="M4 3h5l11 18h-5L4 3zm0 18 7-8M20 3l-7 8"/>'},
  {id:'threads', label:'Threads', names:['threads'], hosts:['threads.net'], color:'var(--platform-ink, currentColor)', mark:'<circle cx="12" cy="12" r="3.2"/><path d="M15.2 12v1.6a2.4 2.4 0 0 0 4.8 0V12a8 8 0 1 0-3.2 6.4"/>'},
  {id:'facebook', label:'Facebook', names:['facebook','messenger'], hosts:['facebook.com'], color:'#1877F2', mark:'<path d="M14 21v-8h3l.5-4H14V7c0-1 .5-1.5 1.5-1.5H18V2h-3c-3 0-5 2-5 5v2H7v4h3v8"/>'},
  {id:'xiaohongshu', label:'小红书', names:['小红书','xiaohongshu','rednote','xhs'], hosts:['xiaohongshu.com','xhslink.com'], color:'#FF2442', mark:'<rect x="4" y="3" width="16" height="18" rx="4"/><path d="M8 8h8M8 12h8M8 16h5"/>'},
  {id:'linkedin', label:'LinkedIn', names:['linkedin'], hosts:['linkedin.com'], color:'#0A66C2', mark:'<rect x="3" y="3" width="18" height="18" rx="3"/><path d="M7.5 10v7M7.5 7.2v.1M11.5 17v-4a2.5 2.5 0 0 1 5 0v4M11.5 10v7"/>'},
  {id:'whatsapp', label:'WhatsApp', names:['whatsapp'], hosts:['whatsapp.com','wa.me'], color:'#25D366', mark:'<path d="M5 18 3 21l5-1a9 9 0 1 0-3-2zM8 7c-2 4 3 9 7 9l2-2-3-2-1 1-3-3 1-1-2-3z"/>'},
  {id:'telegram', label:'Telegram', names:['telegram'], hosts:['telegram.org','t.me'], color:'#26A5E4', mark:'<path d="m21 4-3 16-5-4-3 3 1-5 9-7-11 5-4-1z"/>'},
  {id:'pinterest', label:'Pinterest', names:['pinterest'], hosts:['pinterest.com'], color:'#E60023', mark:'<circle cx="12" cy="12" r="9"/><path d="M9 21c1-3 1.7-6 2.1-8.7"/><path d="M8.5 13.5A6.5 6.5 0 1 1 16 9.5c0 3-1.8 5.2-4.2 5.2-1.4 0-2.4-.8-2.8-1.7"/>'},
  {id:'snapchat', label:'Snapchat', names:['snapchat','snap'], hosts:['snapchat.com'], color:'#C9A600', mark:'<path d="M12 3c2.8 0 4.2 1.8 4.2 4.4v2c.9.3 1.8.6 1.8 1.2 0 .7-1 .9-1.8 1.2.5 1.4 1.4 2.5 2.6 3-.6.8-1.8 1-2.9 1.2-.4.8-.8 1.4-1.4 1.8-.7-.3-1.5-.5-2.5-.5s-1.8.2-2.5.5c-.6-.4-1-1-1.4-1.8-1.1-.2-2.3-.4-2.9-1.2 1.2-.5 2.1-1.6 2.6-3-.8-.3-1.8-.5-1.8-1.2 0-.6.9-.9 1.8-1.2v-2C7.8 4.8 9.2 3 12 3z"/>'},
  {id:'line', label:'LINE', names:['line'], hosts:['line.me'], color:'#06C755', mark:'<path d="M12 4c-5 0-9 3.1-9 7 0 2.5 1.5 4.7 3.8 6L6 21l4.2-2.2c.6.1 1.2.2 1.8.2 5 0 9-3.1 9-7s-4-7-9-7z"/><path d="M8 9v4M8 9h1.5a1.5 1.5 0 0 1 0 3H8"/>'},
  {id:'wechat', label:'微信', names:['微信','wechat','weixin'], hosts:['weixin.qq.com','wechat.com'], color:'#07C160', mark:'<path d="M4 11a6 6 0 0 1 12 0c0 3-2.5 5-5.5 5-.7 0-1.4-.1-2-.3L5 17l1-2.5A5 5 0 0 1 4 11z"/><path d="M14 7a4.5 4.5 0 0 1 6 4c0 2-1.6 3.6-3.8 4"/>'},
  {id:'web', label:'其他收件箱', names:[], hosts:[], color:'var(--platform-ink, currentColor)', mark:globe}
];
const normalizeHost = url => { try { return new URL(url).hostname.replace(/^(www|m|mobile)\./,'').toLowerCase(); } catch { return ''; } };
const nameMatches = (name, alias) => name === alias || name.startsWith(alias + ' ') || name.startsWith(alias + '·') || name.startsWith(alias + '-');
export function platformBrand(label='', url='') {
  const host = normalizeHost(url), name = String(label || '').trim().toLowerCase();
  return PLATFORMS.find(p => p.names.some(alias => nameMatches(name, alias)) || p.hosts.some(domain => host === domain || host.endsWith('.' + domain))) || PLATFORMS[PLATFORMS.length - 1];
}
export const platformCatalog = PLATFORMS.map(({id, label, hosts, names}) => ({id, label, hosts, names}));
export function platformIcon(label, url='') {
  const p = platformBrand(label, url);
  return `<svg viewBox="0 0 24 24" aria-hidden="true" data-platform="${p.id}" style="color:${p.color}" fill="none" stroke="currentColor" stroke-width="1.65" stroke-linecap="round" stroke-linejoin="round">${p.mark}</svg>`;
}
export function channelButtons(channels,selected,rows=[]) {
  return ['',...channels].map(channel=>{const c=rows.find(c=>channelLabel(c)===channel);const label=channel||'所有收件箱';return `<button type="button" class="platform-button" data-archive-channel="${escapeHTML(channel)}" aria-label="${escapeHTML(label)}" aria-pressed="${channel===selected}" data-tooltip="${escapeHTML(label)}" title="${escapeHTML(label)}">${platformIcon(channel,c?.url)}</button>`;}).join('');
}
