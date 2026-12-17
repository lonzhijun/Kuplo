const $ = (s, r = document) => r.querySelector(s);
const embed = new URLSearchParams(location.search).get("embed") === "1";
if (embed) document.body.classList.add("embed");
document.body.dataset.view="discovery";
const incomingBrief=new URLSearchParams(location.search).get("brief");
if(incomingBrief) document.querySelector("#brief").value=incomingBrief;

const state = { creators: [], stats: null, filter: "all", platform: "", selected: new Set(), detail: null, busy: false, offset: 0, pageSize: 50, resultIds: null, query: "", hasNext: false, minFollowers:0,maxFollowers:0, drafts: {}, selectedInfo: {}, draftUpdated:{}, taskId:null };

const taskContext=window.creatoropsTask;
let loadVersion=0;
const cached=taskContext.read('discovery',{});
Object.assign(state,{...cached,selected:new Set(cached.selected||[]),busy:false,detail:null});

const setDraft=(key,text)=>{state.drafts[key]=text;state.draftUpdated[key]=Date.now();};
const discoveryState=()=>({taskId:state.taskId,brief:$('#brief').value || state.brief || '',filter:state.filter,platform:state.platform,minFollowers:state.minFollowers,maxFollowers:state.maxFollowers,query:state.query,offset:state.offset,resultIds:state.resultIds,selected:[...state.selected],selectedInfo:state.selectedInfo,drafts:state.drafts,draftUpdated:state.draftUpdated});
const saveState=()=>taskContext.save('discovery',discoveryState());
$('#brief').addEventListener('input',()=>{state.brief=$('#brief').value;saveState();});
window.addEventListener('pagehide',()=>{const saved=discoveryState();taskContext.write('discovery',saved);fetch('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({discovery:saved}),keepalive:true}).catch(()=>{});});
const PLAT_LOGO = { instagram: "/static/logos/instagram.svg", tiktok: "/static/logos/tiktok.svg", x: "/static/logos/x.svg", xiaohongshu: "/static/logos/xiaohongshu.svg" };
const PLAT_NAME = { instagram: "Instagram", tiktok: "TikTok", douyin:"抖音", youtube: "YouTube", x: "X", xiaohongshu: "小红书", linkedin: "LinkedIn", facebook: "Facebook", reddit:"Reddit",pinterest:"Pinterest",twitch:"Twitch",bilibili:"B站",kuaishou:"快手",weibo:"微博",wechat_mp:"微信公众号",wechat_channels:"视频号",zhihu:"知乎",xigua:"西瓜视频" };
const platMark = (platform) => {
  const key = (platform || "").toLowerCase();
  const src = PLAT_LOGO[key];
  const label = esc(PLAT_NAME[key] || platform || "");
  return src
    ? `<span class="plat"><img src="${src}" alt="" width="16" height="16">${label}</span>`
    : `<span class="plat">${label}</span>`;
};

const themePreference = matchMedia("(prefers-color-scheme: dark)");
const embedded = window.parent !== window && !window.creatoropsHostShell;
const parentOrigin = document.referrer ? new URL(document.referrer).origin : "*";
const readLocal = (key, fallback) => { try { return localStorage.getItem(key) || fallback; } catch { return fallback; } };
function syncTheme() {
  if (embedded && hostThemed) window.parent.postMessage({ type: "creatorops:theme", theme: document.documentElement.dataset.theme }, parentOrigin);
}
let hostThemed = false;
if (embedded) window.addEventListener("message", (event) => {
  if (event.source === window.parent && event.origin === parentOrigin && event.data?.type === "creatorops:request-theme") {
    if (["light","dark"].includes(event.data.theme)) document.documentElement.dataset.theme = event.data.theme;
    hostThemed = true;
    syncTheme();
  }
});
themePreference.addEventListener("change", (event) => {
  if (readLocal("creatorops.theme", "")) return;
  document.documentElement.dataset.theme = event.matches ? "dark" : "light";
  syncTheme();
});
syncTheme();

const fmt = (n) => {
  if (n == null) return "—";
  if (n >= 1e6) return (n / 1e6).toFixed(1).replace(/\.0$/, "") + "m";
  if (n >= 1e3) return (n / 1e3).toFixed(1).replace(/\.0$/, "") + "k";
  return String(n);
};
const esc = (s) => String(s ?? "").replace(/[&<>"]/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;" }[c]));

async function load() {
  const version=++loadVersion;
  const q = new URLSearchParams();
  if(state.query)q.set('q',state.query);
  if(state.resultIds!==null)q.set('ids',state.resultIds.join(','));
  q.set('offset',state.offset);
  if (state.filter === "email") q.set("email", "1");
  if (state.filter === "shortlist") q.set("shortlist", "1");
  if (state.platform) q.set("platform", state.platform);
  if(state.minFollowers)q.set("min",state.minFollowers);if(state.maxFollowers)q.set("max",state.maxFollowers);
  q.set("limit", String(state.pageSize+1));
  const data = await taskContext.request(`/api/creators?${q}`);
  if(version!==loadVersion)return;
  if(data.error)throw Error(data.error);
  state.hasNext=(data.creators||[]).length>state.pageSize;
  state.creators=(data.creators||[]).slice(0,state.pageSize);
  state.stats = data.stats || null;
  for(const platform of Object.keys(state.stats?.platforms||{})){if(![...$('#platform').options].some(o=>o.value===platform)){const option=document.createElement('option');option.value=platform;option.textContent=PLAT_NAME[platform]||platform;$('#platform').append(option);}}
  render();
  saveState();
}

function render() {
  const rows = state.creators;
  $('#platform').value=state.platform;
  $('#name-search').value=state.query;$('#followers-min').value=state.minFollowers||'';$('#followers-max').value=state.maxFollowers||'';
  $('#previous-page').disabled=state.offset===0;
  $('#next-page').disabled=!state.hasNext;
  $('#page-label').textContent=`第 ${Math.floor(state.offset/state.pageSize)+1} 页`;
  $('#show-all').hidden=state.resultIds===null;
  $("#count").textContent = rows.length ? `本页 ${rows.length} 位` : "";
  const stats = state.stats
    ? `<span>索引 <b>${state.stats.creators}</b> 位</span><span>有邮箱 <b>${state.stats.with_email}</b></span><span>短名单 <b>${state.stats.shortlisted}</b></span>${state.resultIds!==null?'<span>本次结果 <b>'+state.resultIds.length+'</b></span>':''}`
    : "";
  $("#stats").innerHTML = stats;

  $("#empty").hidden = rows.length > 0;
  const filtered = state.filter !== "all" || Boolean(state.platform) || Boolean(state.query) || Boolean(state.minFollowers||state.maxFollowers) || state.resultIds!==null;
  $(".empty-title").textContent = filtered ? "当前筛选下没有创作者" : "创作者名单还是空的";
  $("#empty-hint").textContent = filtered ? "可以更换平台或查看全部创作者。" : "用上面的搜索框找创作者，或在“更多名单操作”中添加主页、导入 CSV。";
  $("#clear-filters").hidden = !filtered;
  for (const chip of document.querySelectorAll(".chip")) {
    const active = chip.dataset.filter === state.filter;
    chip.classList.toggle("on", active);
    chip.setAttribute("aria-pressed", String(active));
  }
  $("#rows").innerHTML = rows.map(row).join("");
  updateSelection();
}

const STAGES = [["new","未联系"],["contacted","已联系"],["replied","已回复"],["booked","已合作"],["closed","关闭"]];
const STAGE_TXT = Object.fromEntries(STAGES);

const initial = (c) => esc(String(c.name || c.handle || "?").trim().charAt(0).toUpperCase() || "?");
const scoreTone = (s) => s >= 70 ? "green" : s >= 40 ? "blue" : "";

function row(c) {
  const sel = [state.selected.has(c.id) ? "sel" : "", state.detail === c.id ? "open" : ""].filter(Boolean).join(" ");
  const email = c.email ? `<span class="email" title="${esc(c.email)}">${esc(c.email)}</span>` : `<span class="email none" title="未找到公开商务邮箱">未提供</span>`;
  return `<tr class="${sel}" data-id="${c.id}">
    <td class="pick"><input type="checkbox" aria-label="选择 @${esc(c.handle)}" ${state.selected.has(c.id) ? "checked" : ""} data-pick="${c.id}"></td>
    <td><div class="creator"><span class="avatar" aria-hidden="true">${initial(c)}</span><div class="creator-text"><button type="button" class="handle" aria-label="查看 @${esc(c.handle)} 的资料">@${esc(c.handle)}</button>
      <span class="creator-meta"><span class="name">${esc(c.name || "")}</span><span class="stage-pill ${esc(c.stage || "new")}">${STAGE_TXT[c.stage] || "未联系"}</span>${c.shortlisted ? '<span class="tag short">短名单</span>' : ""}</span></div></div></td>
    <td>${platMark(c.platform)}</td>
    <td class="num">${fmt(c.followers)}</td>
    <td class="num">${c.engagement ? c.engagement + "%" : "—"}</td>
    <td>${esc(c.location || "地区待核实")}</td>
    <td>${email}</td>
    <td class="num"><span class="score pill" data-tone="${scoreTone(Math.round(c.score || 0))}" title="匹配分数">${Math.round(c.score || 0)}</span></td>
    <td><span class="src">${esc(c.source || "")}</span>${c.source === "seed" ? '<span class="tag demo">演示</span>' : ""}</td>
    <td class="creator-row-actions"><button type="button" data-creator-action="review" aria-label="快速审核 @${esc(c.handle)}">审核</button>${/^https?:\/\//i.test(c.url||'')?`<a data-creator-action="profile" href="${esc(c.url)}" target="_blank" rel="noopener noreferrer" aria-label="打开 @${esc(c.handle)} 的主页">主页 ↗</a>`:''}<button type="button" data-creator-action="remove" aria-label="删除 @${esc(c.handle)}" title="从名单删除"><svg viewBox="0 0 24 24" aria-hidden="true"><path d="M3 6h18M9 6V3h6v3M5 6l1 15h12l1-15M10 10v7M14 10v7"/></svg></button></td>
  </tr>`;
}

function updateSelection() {
  const n = state.selected.size;
  $('#selection').textContent=n?`已选 ${n} 位：${[...state.selected].map(id=>'@'+(state.selectedInfo[id]?.handle||id)).join('、')}`:'未选择';
  $('#clear-selection').hidden=!n;
  $('#show-selected').hidden=!n;
  const all=$('#select-page');all.checked=state.creators.length>0&&state.creators.every(c=>state.selected.has(c.id));all.indeterminate=!all.checked&&state.creators.some(c=>state.selected.has(c.id));
  $("#bulk-shortlist").disabled = n === 0;
  $("#outreach").disabled = n === 0;$("#bulk-remove-creators").disabled=n===0;$("#bulk-contact-creators").disabled=n===0;
  const foot = $("#foot") || document.querySelector(".foot");
  if (foot) foot.classList.toggle("has-selection", n > 0);
}

function showDetail(id) {
  const c = state.creators.find((x) => x.id === id);
  if (!c) return;
  state.detail = id;
  $("#detail").hidden = false;
  document.querySelectorAll("tr.open").forEach((el) => el.classList.remove("open"));
  const current = document.querySelector(`tr[data-id="${id}"]`);
  if (current) current.classList.add("open");
  $("#detail-body").innerHTML = `
    <header class="detail-head">
      <span class="avatar lg" aria-hidden="true">${initial(c)}</span>
      <div><h2>@${esc(c.handle)}</h2>
      <div class="sub">${c.name ? esc(c.name) + " · " : ""}${platMark(c.platform)}</div></div>
    </header>
    <div class="detail-facts">
      <div><b>${fmt(c.followers)}</b><span>粉丝</span></div>
      <div><b>${c.engagement ? c.engagement + "%" : "—"}</b><span>互动率</span></div>
      <div><b>${Math.round(c.score || 0)}</b><span>匹配</span></div>
    </div>
    <section class="detail-section"><h3>简介</h3><p class="bio">${esc(c.bio || "没有公开简介。")}</p></section>
    <section class="detail-section"><h3>资料</h3>
    <dl class="kv">
      <dt>粉丝</dt><dd>${fmt(c.followers)}</dd>
      <dt>互动率</dt><dd>${c.engagement ? c.engagement + "%" : "未获取"}</dd>
      <dt>地区</dt><dd>${esc(c.location || "未知")}</dd>
      <dt>垂类</dt><dd>${esc(c.niche || "未分类")}</dd>
      <dt>邮箱</dt><dd>${esc(c.email || "未找到")} ${c.email_status && c.email_status !== "none" ? `· ${esc(c.email_status)}` : ""}</dd>
      <dt>主页</dt><dd><a href="${esc(c.url || "#")}" target="_blank" rel="noreferrer">打开 ↗</a></dd>
      <dt>来源</dt><dd>${esc(c.source || "—")} · 置信度 ${Math.round((c.confidence || 0) * 100)}%</dd>
      <dt>索引时间</dt><dd>${c.last_seen ? new Date(c.last_seen * 1000).toLocaleDateString("zh-CN") : "—"}</dd>
    </dl></section>
    <section class="detail-section"><h3>合作状态</h3>
    <div class="stages seg" role="group" aria-label="合作状态">${STAGES.map(([id, label]) =>
      `<button type="button" class="stage-btn ${c.stage === id ? "on" : ""}" aria-pressed="${c.stage === id}" data-stage="${id}">${label}</button>`).join("")}</div></section>
    <div class="actions review-actions"><button type="button" class="primary" data-creator-action="approve-next" data-creator-id="${c.id}">通过并审核下一位</button><button type="button" class="ghost" data-creator-action="remove" data-creator-id="${c.id}">删除</button>
      <button class="ghost" data-shortlist="${c.id}" data-on="${c.shortlisted ? "0" : "1"}">${c.shortlisted ? "移出短名单" : "加入短名单"}</button>
      ${c.email ? `<button class="ghost" data-email="${c.id}">准备邮件草稿</button>` : ""}
    </div>`;
  if(!$("#detail").open)$("#detail").showModal();
  $("#close-detail").focus({ preventScroll: true });
}

async function setStage(id, stage) {
  const c = state.creators.find((x) => x.id === id);
  if (!c) return;
  const data = await taskContext.request("/api/creators/stage", {id, stage});
  if (data.ok) {
    c.stage = stage;
    render();
    showDetail(id);
  }
}

async function toggleShortlist(id, on) {
  await taskContext.request("/api/creators/shortlist", {id, on});
  await load();
  if (state.detail === id) showDetail(id);
}

const ask = $('#simple-finder');
$('.brief-examples').addEventListener('click', event => {
  const example = event.target.closest('button');
  const brief = $('#brief');
  if (!example || brief.value || state.busy) return;
  brief.value = example.textContent.trim();
  brief.dispatchEvent(new Event('input', {bubbles:true}));
  brief.focus();
});
ask.onsubmit = async event => {
  event.preventDefault();
  const brief = $('#brief').value.trim();
  if (!brief) return $('#brief').focus();
  if (state.busy) return;
  state.busy = true;
  $('#go').disabled = true;
  $('#note').textContent = '正在开始查找…';
  try {
    const hint = '用 creator-search --routes 按目标平台先查已有名单，多平台时用 --discover 批量启动已开通的 Kuplo 搜索，再按返回的浏览器路径核实其余平台。仅提交公开关键词，合并去重，说明各平台实际覆盖情况。';
    await taskContext.submit('请帮我找创作者。'+brief+'\n沿用已有条件，只追问会影响结果的关键信息。用 creator-search 查找真实主页，保存候选并列出推荐理由。只找人，不联系。未经明确指定，不使用付费来源。'+hint,{newChat:true});
  } catch (error) {
    $('#note').textContent = error.message;
  } finally {
    state.busy = false;
    $('#go').disabled = false;
  }
};
$('#brief').addEventListener('keydown', e => {
  if (e.key === 'Enter' && !e.shiftKey && !e.isComposing) {
    e.preventDefault();
    ask.requestSubmit();
  }
});
$("#open-chat")?.addEventListener("click", () => {
  if (embedded) window.parent.postMessage({ type: "creatorops:focus-chat" }, parentOrigin);
});
$("#clear-filters").addEventListener("click", () => {
  state.filter = "all";
  state.platform = "";state.query="";state.minFollowers=0;state.maxFollowers=0;state.offset=0;state.resultIds=null;
  $("#platform").value = "";
  load();
});
$("#platform").addEventListener("change", (e) => { state.platform = e.target.value;state.offset=0; load().catch(showLoadError); });
document.querySelectorAll(".chip").forEach((chip) => chip.addEventListener("click", () => {
  document.querySelectorAll(".chip").forEach((c) => c.classList.remove("on"));
  chip.classList.add("on");
  state.filter = chip.dataset.filter;state.offset=0;
  load().catch(showLoadError);
}));
$("#rows").addEventListener("click", (e) => {
  if(e.target.closest("[data-creator-action]"))return;
  const pick = e.target.closest("[data-pick]");
  if (pick) {
    const id = Number(pick.dataset.pick);
    if(pick.checked){state.selected.add(id);state.selectedInfo[id]=state.creators.find(c=>c.id===id);}else{state.selected.delete(id);delete state.selectedInfo[id];}
    saveState();
    pick.closest("tr").classList.toggle("sel", pick.checked);
    updateSelection();
    e.stopPropagation();
    return;
  }
  const tr = e.target.closest("tr[data-id]");
  if (tr) showDetail(Number(tr.dataset.id));
});
$("#detail").addEventListener('close',()=>{
  if($("#detail").open)return;
  const id=state.detail;
  $("#detail").hidden=true;state.detail=null;render();
  document.querySelector(`tr[data-id="${id}"] .handle`)?.focus();
});
$("#close-detail").addEventListener("click",()=>$("#detail").close());
let emailDraft = null;

function openModal(selector) {
  const modal=$(selector); modal.hidden=false; modal.showModal();
}
function closeModal(selector) {
  const modal=$(selector); modal.close(); modal.hidden=true;
}
for (const selector of ['#email-modal','#outreach-modal']) {
  $(selector).addEventListener('cancel',()=>{ $(selector).hidden=true; });
}

async function openEmail(id) {
  const data = await taskContext.request("/api/outreach/email", {ids:[id], brief:$("#brief").value.trim()});
  const d = (data.drafts || [])[0];
  if (!d) { $("#note").textContent = "这封邮件没生成出来。"; return; }
  emailDraft = d;
  $("#em-to").value = d.to;
  $("#em-subject").value = d.subject;
  $("#em-body").value = d.text;
  $("#em-count").textContent = `${d.chars} 字符 · 仅草稿，Kuplo 不会发送`;
  $("#em-open").href = `mailto:${encodeURIComponent(d.to)}?subject=${encodeURIComponent(d.subject)}&body=${encodeURIComponent(d.text)}`;
  openModal("#email-modal");
}

$("#detail-body").addEventListener("click", (e) => {
  const b = e.target.closest("[data-shortlist]");
  if (b) toggleShortlist(Number(b.dataset.shortlist), b.dataset.on === "1").catch(showLoadError);
  const m = e.target.closest("[data-email]");
  if (m) openEmail(Number(m.dataset.email)).catch(showLoadError);
  const st = e.target.closest("[data-stage]");
  if (st) setStage(state.detail, st.dataset.stage).catch(showLoadError);
});
$("#close-email").addEventListener("click", () => { closeModal("#email-modal"); });
$("#email-modal").addEventListener("click", (e) => {
  if (e.target.id === "email-modal") closeModal("#email-modal");
});
$("#em-copy").addEventListener("click", () => copyText(emailDraft ? emailDraft.text : ""));
$('#bulk-shortlist').addEventListener('click',async()=>{
  const button=$('#bulk-shortlist');button.disabled=true;
  try{const result=await taskContext.request('/api/creators/shortlist-batch',{ids:[...state.selected],on:true});$('#note').textContent=`已加入 ${result.updated.length} 位${result.failed.length?'；'+result.failed.length+' 位未能更新':''}`;state.selected=new Set(result.failed);await load();}
  catch(error){$('#note').textContent=error.message;}
  finally{updateSelection();}
});
let outreachDrafts = [];
let draftScope='';
const draftKey=id=>draftScope+':'+id;


async function openOutreach(regenerate=false) {
  if (!state.selected.size) return;
  const cfg=await taskContext.request('/api/config');
  draftScope=JSON.stringify([$('#brief').value.trim(),cfg.brand,cfg.offer,cfg.city,cfg.language]);
  if(regenerate){for(const id of state.selected)setDraft(draftKey(id),null);saveState();}
  $("#regenerate-outreach").hidden=false;
  const modal = $("#outreach-modal");
  const list = $("#outreach-list");
  openModal("#outreach-modal");
  outreachDrafts = [];
  $("#send-inbox").hidden = false;
  $("#send-inbox").disabled = true;
  $("#send-inbox").textContent = "保存并继续审核";
  list.innerHTML = `<div class="o-card"><div class="o-head"><b>正在起草…</b></div></div>`;
  $("#outreach-count").textContent = "";
  try {
    const data = await taskContext.request("/api/outreach", {ids:[...state.selected], brief:$("#brief").value.trim()});
    outreachDrafts = (data.drafts||[]).map(d=>({...d,text:state.drafts[draftKey(d.creator_id)]??d.text}));
    for(const draft of outreachDrafts){if(state.drafts[draftKey(draft.creator_id)]==null)setDraft(draftKey(draft.creator_id),draft.text);}
    saveState();
    if (!outreachDrafts.length) throw new Error(data.error || "没有可用的草稿");
    list.innerHTML = outreachDrafts.map((d, i) => `
      <div class="o-card">
        <div class="o-head"><b>@${esc(d.handle)}</b><span>${esc(d.platform || "")} · ${d.chars} 字符</span></div>
        <textarea id="o-${i}" aria-label="给 @${esc(d.handle)} 的邀约草稿" spellcheck="false">${esc(d.text)}</textarea>
        <div class="o-actions"><button class="ghost btn-sm" data-copy="${i}">复制这条</button></div>
      </div>`).join("");
    $("#send-inbox").disabled = false;
    $("#outreach-count").textContent = `${outreachDrafts.length} 位 · 草稿不会自动发送`;
  } catch (err) {
    if(err.fields?.length){await collectMissingBrand(err.fields);return;}
    list.innerHTML = `<div class="o-card"><div class="o-head"><b>生成失败</b></div><p>${esc(err.message)}</p></div>`;
  }
}

async function copyText(text) {
  try { await navigator.clipboard.writeText(text); $("#note").textContent = "已复制。"; }
  catch { $("#note").textContent = "复制失败，请手动选择文本。"; }
}

function parseCsv(text) {
  const rows = []; let row = []; let cell = ""; let quoted = false;
  for (let i = 0; i < text.length; i++) {
    const ch = text[i];
    if (quoted) {
      if (ch === '"' && text[i + 1] === '"') { cell += '"'; i++; }
      else if (ch === '"') quoted = false;
      else cell += ch;
    } else if (ch === '"') quoted = true;
    else if (ch === ",") { row.push(cell); cell = ""; }
    else if (ch === "\n") { row.push(cell); rows.push(row); row = []; cell = ""; }
    else if (ch !== "\r") cell += ch;
  }
  if (cell || row.length) { row.push(cell); rows.push(row); }
  return rows.filter((r) => r.some((c) => c.trim()));
}

const HEADER_ALIASES = {
  handle: ["handle", "username", "creator", "user", "account"],
  platform: ["platform", "network", "channel"],
  name: ["name", "full_name", "fullname"],
  followers: ["followers", "followers_count", "follower_count", "fans"],
  email: ["email", "business_email", "contact"],
  location: ["location", "city", "country"],
  niche: ["niche", "category", "vertical", "tags"],
  bio: ["bio", "biography", "description"],
  url: ["url", "profile", "profile_url", "link"],
};

function rowsFromCsv(text) {
  const table = parseCsv(text);
  if (table.length < 2) return [];
  const headers = table[0].map((h) => h.trim().toLowerCase().replace(/\s+/g, "_"));
  const map = {};
  headers.forEach((h, i) => {
    for (const [key, aliases] of Object.entries(HEADER_ALIASES)) {
      if (!(key in map) && aliases.includes(h)) map[key] = i;
    }
  });
  if (!("handle" in map)) return [];
  return table.slice(1).map((cells) => {
    const out = {};
    for (const [key, i] of Object.entries(map)) out[key] = (cells[i] || "").trim();
    return out;
  }).filter((r) => r.handle);
}

$("#import-csv").addEventListener("click", () => $("#csv-file").click());
$("#csv-file").addEventListener("change", async (e) => {
  const file = e.target.files[0];
  if (!file) return;
  const rows = rowsFromCsv(await file.text());
  if (!rows.length) { $("#note").textContent = "没认出 handle 列。表头至少要有一列叫 handle / username / creator。"; return; }
  $("#note").textContent = `正在导入 ${rows.length} 行…`;
  try {
    const data = await taskContext.request("/api/creators/import", {rows});
    $("#note").textContent = `已导入 ${data.imported} 位创作者（来源标记 import）。`;
    await load();
  } catch (err) {
    $("#note").textContent = "导入失败：" + err.message;
  } finally {
    e.target.value = "";
  }
});

$('#export-csv').addEventListener('click',async()=>{
  const button=$('#export-csv');button.disabled=true;
  try{
    const q=new URLSearchParams({export:'1',limit:'100000'});
    if(state.platform)q.set('platform',state.platform);if(state.query)q.set('q',state.query);
    if(state.filter==='email')q.set('email','1');if(state.filter==='shortlist')q.set('shortlist','1');
    if(state.resultIds!==null)q.set('ids',state.resultIds.join(','));
    const data=await taskContext.request('/api/creators?'+q);
    const cols=['handle','platform','followers','location','email','niche','stage','source','url'];
    const cell=v=>'"'+String(v??'').replace(/^[=+@-]/,"'$&").replace(/"/g,'""')+'"';
    const body='\ufeff'+[cols.join(','),...data.creators.map(c=>cols.map(k=>cell(c[k])).join(','))].join('\n');
    const url=URL.createObjectURL(new Blob([body],{type:'text/csv;charset=utf-8'}));const link=document.createElement('a');link.href=url;link.download='creator-ops-export.csv';link.click();setTimeout(()=>URL.revokeObjectURL(url),1000);$('#note').textContent=`已导出当前条件下全部 ${data.creators.length} 位`;
  }catch(error){$('#note').textContent=error.message;}finally{button.disabled=false;}
});

$("#outreach").addEventListener("click", ()=>openOutreach().catch(showLoadError));
$("#regenerate-outreach").onclick=()=>openOutreach(true).catch(showLoadError);
$("#close-outreach").addEventListener("click", () => { closeModal("#outreach-modal"); });
$("#outreach-modal").addEventListener("click", (e) => {
  if (e.target.id === "outreach-modal") closeModal("#outreach-modal");
  const b = e.target.closest("[data-copy]");
  if (b) copyText(outreachDrafts[Number(b.dataset.copy)].text);
});
$("#send-inbox").addEventListener("click", async () => {
  if (!outreachDrafts.length) return;
  const btn = $("#send-inbox");
  btn.disabled = true;
  btn.textContent = "正在送…";
  try {
    const data = await taskContext.request("/api/outreach/inbox", {drafts:outreachDrafts, review:true});
    $('#outreach-count').textContent=`已保存 ${data.count} 条草稿 · 复制不代表已发送`;
    btn.hidden=true;
    renderReviews(data.items);
  } catch (err) {
    $("#outreach-count").textContent = "送往审核失败：" + err.message;
    btn.disabled = false;
    btn.textContent = "送往审核";
  }
});
$("#outreach-list").addEventListener('input',event=>{
  const editor=event.target.closest('textarea[id^="o-"]');
  if(!editor)return;
  const draft=outreachDrafts[Number(editor.id.slice(2))];
  if(draft) { draft.text=editor.value; draft.chars=editor.value.length;setDraft(draftKey(draft.creator_id),draft.text);saveState(); }
});
$("#copy-all").addEventListener("click", () => {
  copyText([...document.querySelectorAll("#outreach-list .o-card")].filter(card=>card.querySelector("textarea")).map(card=>(card.querySelector("h3,.o-head b")?.textContent||"")+"\n"+card.querySelector("textarea").value).join("\n\n"));
});
function showLoadError(error){$('#note').textContent='读取失败：'+error.message;}
$('#previous-page').onclick=()=>{state.offset=Math.max(0,state.offset-state.pageSize);load().catch(showLoadError);};
$('#next-page').onclick=()=>{state.offset+=state.pageSize;load().catch(showLoadError);};
$('#show-all').onclick=()=>{state.resultIds=null;state.offset=0;state.selected.clear();state.selectedInfo={};load().catch(showLoadError);};
$('#clear-selection').onclick=()=>{state.selected.clear();state.selectedInfo={};saveState();render();};
$('#show-selected').onclick=()=>{state.resultIds=[...state.selected];state.filter='all';state.platform='';state.query='';state.offset=0;load().catch(showLoadError);};
$('#select-page').onchange=event=>{for(const c of state.creators){if(event.target.checked){state.selected.add(c.id);state.selectedInfo[c.id]=c;}else{state.selected.delete(c.id);delete state.selectedInfo[c.id];}}saveState();render();};
let queryTimer;$('#name-search').oninput=event=>{state.query=event.target.value;state.offset=0;clearTimeout(queryTimer);queryTimer=setTimeout(()=>load().catch(showLoadError),250);};
let browserOutreach=false;
taskContext.request('/api/health').then(h=>{browserOutreach=h.transport==='browser';}).catch(()=>{});
(async()=>{try{const saved=await taskContext.request('/api/workspace');if(saved.discovery){const drafts={...saved.discovery.drafts},draftUpdated={...saved.discovery.draftUpdated};for(const [key,text] of Object.entries(state.drafts)){if(!(key in drafts)||(state.draftUpdated[key]||0)>=(draftUpdated[key]||0)){drafts[key]=text;draftUpdated[key]=state.draftUpdated[key]||0;}}Object.assign(state,saved.discovery,{drafts,draftUpdated,selected:new Set(saved.discovery.selected||[])});}}catch{}await load();})().catch(showLoadError);

async function collectMissingBrand(fields){
  const cfg=await taskContext.request('/api/config');
  $('#outreach-list').innerHTML='<form id="quick-brand"><p>还差两项资料，补充后自动继续，不用重新选人。</p>'+fields.map(key=>`<label>${key==='brand'?'品牌名称':'合作方式'}<input name="${key}" value="${esc(cfg[key]||'')}" required></label>`).join('')+'<button class="primary">保存并继续起草</button><p role="alert"></p></form>';
  $('#quick-brand').onsubmit=async event=>{event.preventDefault();const button=event.submitter;button.disabled=true;try{await taskContext.request('/api/config',Object.fromEntries(new FormData(event.target)));await openOutreach();}catch(error){$('#quick-brand [role=alert]').textContent=error.message;}finally{button.disabled=false;}};
}
let reviewSaves=Promise.resolve();
function renderReviews(items){
  $("#regenerate-outreach").hidden=true;
  $('#outreach-list').innerHTML=items.map(item=>{
    const profile=safeProfile(item.url);
    const canPrepare=browserOutreach && profile!=='#';
    return `<article class="o-card"><h3>@${esc(item.handle)}</h3><textarea data-review-edit="${esc(item.id)}" aria-label="给 @${esc(item.handle)} 的审核草稿">${esc(item.text)}</textarea><div class="review-actions">${canPrepare?`<button class="primary" data-review-browser="${esc(item.id)}">交给助手准备发送</button>`:''}<button class="ghost" data-review-copy="${esc(item.id)}">复制草稿</button>${profile!=='#'?`<a class="btn ghost" target="_blank" rel="noreferrer" href="${profile}">打开主页 ↗</a>`:''}<button class="${canPrepare?'ghost':'primary'}" data-review-sent="${esc(item.id)}">我已手动发送</button></div><p class="review-status" role="status"></p></article>`;
  }).join('');
  $('#outreach-list').querySelectorAll('[data-review-browser]').forEach(button=>button.onclick=async()=>{
    const card=button.closest('.o-card');
    button.disabled=true;
    try{
      await reviewSaves.catch(()=>{});
      const result=await taskContext.request('/api/outreach/review-action',{
        id:button.dataset.reviewBrowser,action:'prepare_browser',text:card.querySelector('textarea').value,
      });
      taskContext.save('recent_chat',result.agent_chat);
      if (window.creatoropsHostShell) window.creatoropsHostShell.navigate('/#chat='+encodeURIComponent(result.agent_chat));
      else (window.parent===window ? location : window.top.location).assign('/#chat='+encodeURIComponent(result.agent_chat));
    }catch(error){
      card.querySelector('[role=status]').textContent=error.message;
      button.disabled=false;
    }
  });
  $('#outreach-list').querySelectorAll('[data-review-edit]').forEach(editor=>editor.oninput=()=>{const item=items.find(x=>x.id===editor.dataset.reviewEdit);item.text=editor.value;setDraft("review:"+item.id,editor.value);saveState();reviewSaves=reviewSaves.catch(()=>{}).then(()=>taskContext.request('/api/outreach/review-action',{id:item.id,action:'save',text:item.text}));reviewSaves.catch(error=>{editor.closest('.o-card').querySelector('[role=status]').textContent=error.message;});});
  $('#outreach-list').querySelectorAll('[data-review-copy]').forEach(button=>button.onclick=async()=>{const card=button.closest('.o-card');const text=card.querySelector('textarea').value;try{await navigator.clipboard.writeText(text);card.querySelector('[role=status]').textContent='已复制，发送后再记录状态';}catch{card.querySelector('[role=status]').textContent='请选择正文后复制';}});
  $('#outreach-list').querySelectorAll('[data-review-sent]').forEach(button=>button.onclick=async()=>{const card=button.closest('.o-card');button.disabled=true;try{await taskContext.request('/api/outreach/review-action',{id:button.dataset.reviewSent,action:'save',text:card.querySelector('textarea').value});await taskContext.request('/api/outreach/review-action',{id:button.dataset.reviewSent,action:'manual_sent'});card.querySelector('[role=status]').textContent='已记录手动发送';button.textContent='已联系';await load();}catch(error){button.disabled=false;card.querySelector('[role=status]').textContent=error.message;}});
}
function safeProfile(url){try{const u=new URL(url);return ['https:','http:'].includes(u.protocol)?esc(u.href):'#';}catch{return '#';}}
$('#resume-reviews').onclick=async()=>{try{await reviewSaves;const data=await taskContext.request('/api/outreach/reviews');openModal('#outreach-modal');$('#send-inbox').hidden=true;$('#outreach-count').textContent='已保存的待处理草稿';renderReviews(data.items.filter(i=>i.status==='review').map(i=>({...i,text:(state.draftUpdated["review:"+i.id]||0)>Date.parse(i.updated)?state.drafts["review:"+i.id]??i.text:i.text})));}catch(error){$('#note').textContent=error.message;}};

$('#add-profile').onclick=()=>{$('#add-profile-form').reset();$('#add-profile-form [role=alert]').textContent='';$('#add-profile-dialog').showModal();};
$('#cancel-profile').onclick=()=>$('#add-profile-dialog').close();
$('#add-profile-form').addEventListener('invalid',()=>{$('#add-profile-form [role=alert]').textContent='请输入完整的创作者主页网址';},true);
$('#add-profile-form').onsubmit=async event=>{
  event.preventDefault();const button=event.submitter;button.disabled=true;
  try{const result=await taskContext.request('/api/creators/profile',Object.fromEntries(new FormData(event.target)));state.resultIds=null;state.filter='all';state.platform='';state.query='';state.offset=0;await load();$('#add-profile-dialog').close();showDetail(result.id);}
  catch(error){$('#add-profile-form [role=alert]').textContent=error.message;}finally{button.disabled=false;}
};

// Keep paid searches separate from the regular composer and its chat handoff.
(() => {
  const form = $('#finder'), fields = form.elements, note = $('#find-progress');
  const tabs = [...document.querySelectorAll('[data-find]')];
  const label = {pending:'已排队',running:'正在查找',completed:'已完成',partial:'部分完成',failed:'查找失败',cancelled:'已取消',expired:'研究明细已过期'};
  let mode = 'default', busy = false, timer, job, configured = false;
  let managed = false, source='';
  const saved = () => taskContext.read('monid-'+mode);
  function lock(value) {
    busy = value;
    for(const element of form.elements) element.disabled = value && element.id!=='find-stop';
    $('#find-stop').hidden = !value;
    $('#find-submit').hidden = value || !configured;
    tabs.forEach(t=>t.disabled=value);
  }
  function error(e) {
    note.textContent=e.message;
    lock(false);
  }
  function renderReport(data) {
    job=data.id;
    const running=['pending','running'].includes(data.status);
    note.textContent=[label[data.status],data.options.query, data.rows.filter(c=>c.verified).length+' 位入库 · '+data.rows.filter(c=>!c.verified).length+' 位待核实 · '+data.calls+' 次调用',
      data.options.provider==='kuplo'?'Kuplo 找人':data.options.provider==='tikhub'?'费用见 TikHub 账单':'已结算 $'+data.spent, data.held?'待核账 $'+data.held:'', data.message,
      new Date(data.created*1000).toLocaleString()].filter(Boolean).join('  ·  ');
    const peak=Math.max(1,...data.rows.map(c=>c.multiple||0));
    $('#find-results').innerHTML=data.rows.map(c=>`
      <article class="hit">
        <div>${c.url?`<a href="${safeProfile(c.url)}" target="_blank" rel="noreferrer">@${esc(c.handle)}</a>`:esc(c.name||c.handle)}
          <small>${fmt(c.followers)} 粉丝 · ${esc(c.location||'地区未知')}${c.verified?'':c.url?' · 地区待核实':' · 主页待核实'}</small></div>
        ${c.video?`<div><a href="${safeProfile(c.video)}" target="_blank" rel="noreferrer">${fmt(c.views)} 播放 ↗</a>
          <small>${new Date(c.date*1000).toLocaleDateString()} · ${c.samples??0} 条对照作品${c.analysis_cost!=null?' · 分析 $'+c.analysis_cost:''}</small></div>
          <div>${c.multiple!=null?`<b>${c.multiple}×</b><span class="hit-meter"><i style="width:${100*c.multiple/peak}%"></i></span><small>平时播放中位数 ${fmt(c.median)}</small>`:c.samples!=null?'样本不足或中位数为零':'未分析'}</div>`:
          `<div>${esc((c.bio||c.name).slice(0,100))}<small>${fmt(c.posts)} 条作品</small></div>`}
        ${c.verified?`<button class="ghost btn-sm" data-save-hit="${c.id}" ${c.shortlisted?'disabled':''}>${c.shortlisted?'已加入':'加入短名单'}</button>`:'<small>待核实 · 未入库</small>'}
      </article>`).join('');
    lock(running);
    if(running) timer=setTimeout(()=>poll(job),1200);
    else load().catch(showLoadError);
  }
  async function poll(id) {
    try {
      const data=await taskContext.request('/api/research/status',{id});
      if(id===job) renderReport(data);
    } catch(e) { if(id===job) error(e); }
  }
  async function select(next) {
    if(busy)return;
    mode=next;
    clearTimeout(timer);
    tabs.forEach(t=>t.setAttribute('aria-pressed',String(t.dataset.find===mode)));

    $('#research').hidden=mode==='default';
    taskContext.write('finder-mode',mode);
    if(mode==='default')return;
    $('#find-platform').hidden=true;
    $('#network').hidden=false;
    const ig=mode==='instagram';
    $('#network').textContent=ig?'Instagram':'TikTok';
    fields.query.placeholder=ig?'输入一个用户名，例如 @studio':'输入领域关键词，例如 pottery';
    $('#view-floor').hidden=mode!=='viral';
    const help=({viral:'近 30 天，排除最近 48 小时。最多分析播放量前 5 位，按播放量与平时中位数的比值排序。',accounts:'按公开关键词搜索，最多 20 位。',instagram:'查询公开资料并更新本地名单。'})[mode];
    $('#find-results').replaceChildren();
    note.textContent='';
    form.reset();
    configured=false;
    managed=false;
    $('#find-help').textContent=help;
    $('#find-settings').hidden=true;
    fields.budget.closest('label').hidden=true;
    job=saved();
    lock(false);
    try {
      const res=await taskContext.request('/api/providers');
      if(next!==mode)return;
      const selector=$('#find-provider');
      const choices=(ig?['monid']:['kuplo','tikhub','monid']).filter(name=>res.providers.some(p=>p.name===name&&p.available));
      const names={kuplo:'Kuplo',tikhub:'TikHub',monid:'Monid'};
      selector.replaceChildren(...choices.map(key=>new Option(names[key],key)));
      selector.hidden=choices.length<2;
      configured=choices.length>0;
      function applySource(){
        source=selector.value;
        managed=source==='kuplo'||source==='tikhub';
        const service=res.providers.find(p=>p.name===source);
        const picker=$('#find-platform');
        picker.hidden=!(managed && mode==='accounts');
        $('#network').hidden=!picker.hidden;
        picker.replaceChildren(...(service?.platforms||['tiktok']).map(key=>new Option(PLAT_NAME[key]||key,key)));
        picker.value='tiktok';
        $('#find-settings').hidden=configured;
        fields.budget.closest('label').hidden=source!=='monid';
        fields.budget.required=source==='monid';
        $('#find-help').textContent=(source==='kuplo'?'使用 Kuplo 额度 · ':source?names[source]+' 按次计费 · ':'')+help;
        lock(false);
      }
      selector.onchange=()=>{applySource();$('#find-results').replaceChildren();note.textContent='';};
      applySource();
      if(job) {
        lock(true);
        const data=await taskContext.request('/api/research/status',{id:job});
        if(next!==mode || data.id!==job)return;
        for(const [k,v] of Object.entries(data.options)) if(fields[k] && !(k==='budget' && data.options.provider))fields[k].value=v||'';
        if(managed && mode==='accounts' && data.options.platform && [...$('#find-platform').options].some(o=>o.value===data.options.platform))$('#find-platform').value=data.options.platform;
        renderReport(data);
      } else if(!configured)note.textContent=ig?'在数据来源中连接 Monid 即可查询。':'连接 TikHub 或 Monid 后即可查询。';
    }catch(e){if(next===mode)error(e);}
  }
  $('#find-platform').onchange=()=>{ $('#find-results').replaceChildren();note.textContent=''; };
  tabs.forEach(t=>t.onclick=()=>select(t.dataset.find));
  $('#find-settings').onclick=()=>window.creatoropsOpen('/static/workbench.html?view=connections&section=sources');
  form.onsubmit=async event=>{
    event.preventDefault();
    if(!configured||busy)return;
    const values=Object.fromEntries(new FormData(form));
    if(managed) {
      values.provider=source;
      if(source==='tikhub'){
        const count=mode==='viral'?6:1;
        if(!confirm('将使用你的 TikHub 密钥，最多调用 '+count+' 次接口，可能扣除 TikHub 余额。继续查询？'))return;
        values.confirm_cost=true;
      }
      if(mode==='accounts')values.platform=$('#find-platform').value;
      delete values.budget;
    }
    job=crypto.randomUUID();
    taskContext.write('monid-'+mode,job);
    lock(true);
    $('#find-results').replaceChildren();
    note.textContent=managed?'正在查找…':'正在核对报价…';
    try { renderReport(await taskContext.request('/api/research',{...values,mode,id:job})); }
    catch(e){
      if(e instanceof TypeError) return poll(job);
      taskContext.write('monid-'+mode,null);
      error(e);
    }
  };
  $('#find-stop').onclick=async()=>{
    clearTimeout(timer);
    try{renderReport(await taskContext.request('/api/research/cancel',{id:job}));}
    catch(e){error(e);}
  };
  $('#find-results').onclick=async event=>{
    const button=event.target.closest('[data-save-hit]');
    if(!button)return;
    button.disabled=true;
    try{await toggleShortlist(Number(button.dataset.saveHit),true);button.textContent='已加入';}
    catch(e){button.disabled=false;note.textContent=e.message;}
  };
  const last=taskContext.read('finder-mode');
  function reveal(panel) {
    for (const [id,trigger] of [['directory','open-list'],['advanced','open-tools']]) {
      const visible = panel===id;
      $('#'+id).hidden=!visible;
      $('#'+trigger).setAttribute('aria-expanded',String(visible));
    }
    document.body.dataset.findPanel=panel;
    if(panel==='advanced' && mode==='default') select(tabs.some(t=>t.dataset.find===last)?last:'viral');
    if(panel==='directory') load().catch(showLoadError);
  }
  $('#open-list').onclick=()=>reveal($('#directory').hidden?'directory':'');
  $('#open-tools').onclick=()=>reveal($('#advanced').hidden?'advanced':'');
  if(new URLSearchParams(location.search).get('panel')==='advanced') reveal('advanced');
})();
