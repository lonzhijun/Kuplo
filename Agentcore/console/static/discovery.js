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
if(!incomingBrief)$('#brief').value=cached.brief||'';
const setDraft=(key,text)=>{state.drafts[key]=text;state.draftUpdated[key]=Date.now();};
const discoveryState=()=>({taskId:state.taskId,brief:$('#brief').value,filter:state.filter,platform:state.platform,minFollowers:state.minFollowers,maxFollowers:state.maxFollowers,query:state.query,offset:state.offset,resultIds:state.resultIds,selected:[...state.selected],selectedInfo:state.selectedInfo,drafts:state.drafts,draftUpdated:state.draftUpdated});
const saveState=()=>taskContext.save('discovery',discoveryState());
$('#brief').addEventListener('input',saveState);
window.addEventListener('pagehide',()=>{const saved=discoveryState();taskContext.write('discovery',saved);fetch('/api/workspace',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({discovery:saved}),keepalive:true}).catch(()=>{});});
const PLAT_LOGO = { instagram: "/static/logos/instagram.svg", tiktok: "/static/logos/tiktok.svg", x: "/static/logos/x.svg", xiaohongshu: "/static/logos/xiaohongshu.svg" };
const PLAT_NAME = { instagram: "Instagram", tiktok: "TikTok", douyin:"抖音", youtube: "YouTube", x: "X", xiaohongshu: "小红书", linkedin: "LinkedIn", facebook: "Facebook" };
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

async function loadProviders() {
  try {
    const data = await taskContext.request("/api/providers");
    localProviders = (data.providers || []).filter((p) => p.available && p.name !== 'browser').map((p) => p.name);
    $("#providers").innerHTML = (data.providers || []).map((p) => `
      <span class="pv ${p.available ? "on" : "off"}" title="${esc(p.reason)}">
        <b>${esc(p.name)}</b>${p.available ? "✓" : "✗"}</span>`).join("");
  } catch { /* status is a nicety */ }
}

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
  for(const platform of Object.keys(state.stats?.platforms||{})){if(![...$('#platform').options].some(o=>o.value===platform)){const option=document.createElement('option');option.value=platform;option.textContent=({x:'X',linkedin:'LinkedIn',facebook:'Facebook'})[platform]||platform;$('#platform').append(option);}}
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

let localProviders = ['youtube', 'seed'];
async function search() {
  const brief = $("#brief").value.trim();
  if (!brief || state.busy) return;
  state.busy = true;
  $("#loading").hidden = false;
  $("#go").disabled = true;
  $("#note").textContent = "正在搜索公开页面并评分（首次可能要几秒）…";
  try {
    const res = await taskContext.request("/api/discovery", {brief, providers: localProviders.length ? localProviders : ['youtube', 'seed']});
    const errs = (res.errors || []).map((e) => `${e.provider}: ${e.error}`).join(" · ");
    const plan = res.plan || {};
    const bits = [plan.platform, plan.niche, plan.location].filter(Boolean).join(" · ");
    $("#note").textContent = errs
      ? res.results.length ? `找到 ${res.results.length} 位 · 部分来源不可用（${errs}）` : `未找到创作者 · ${errs}`
      : `找到 ${res.results.length} 位${bits ? " · " + bits : ""} · 已写入本地索引`;
    state.filter = "all";
    state.platform='';state.query='';state.offset=0;state.selected.clear();state.selectedInfo={};
    state.resultIds=res.results.map(c=>c.id);state.taskId=res.task_id||state.taskId;
    document.querySelectorAll(".chip").forEach((c) => c.classList.toggle("on", c.dataset.filter === "all"));
    await load();
  } catch (e) {
    $("#note").textContent = "搜索失败：" + e.message;
  } finally {
    state.busy = false;
    $("#loading").hidden = true;
    $("#go").disabled = false;
  }
}

$(".brief-examples").addEventListener("click", event => {
  const example = event.target.closest("[data-example]");
  if (!example) return;
  $("#brief").value = example.dataset.example;
  $("#brief").focus();
});
$("#go").addEventListener("click", search);
$("#brief").addEventListener("keydown", (e) => { if (e.key === "Enter" && !e.shiftKey && !e.isComposing) { e.preventDefault(); $("#go").click(); } });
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
taskContext.request('/api/health').then(h=>{browserOutreach=h.transport==='browser';if(browserOutreach){document.querySelector('.source-details').hidden=true;$('#go .go-label').textContent='交给助手查找';}else loadProviders();}).catch(()=>{});
(async()=>{try{const saved=await taskContext.request('/api/workspace');if(saved.discovery){const drafts={...saved.discovery.drafts},draftUpdated={...saved.discovery.draftUpdated};for(const [key,text] of Object.entries(state.drafts)){if(!(key in drafts)||(state.draftUpdated[key]||0)>=(draftUpdated[key]||0)){drafts[key]=text;draftUpdated[key]=state.draftUpdated[key]||0;}}Object.assign(state,saved.discovery,{drafts,draftUpdated,selected:new Set(saved.discovery.selected||[])});if(!incomingBrief)$('#brief').value=saved.discovery.brief||'';}}catch{}await load();})().catch(showLoadError);

// Discovery brief goes to the same Agent that owns the conversation workflow.
document.addEventListener('click',event=>{
 const target=event.target.closest('#go');if(!target||!embedded)return;
 event.stopImmediatePropagation();
 const brief=$('#brief').value.trim();
 if(!brief){$('#brief').focus();return;}
 window.parent.postMessage({type:'creatorops:agent-task',text:'请完成创作者发现任务：'+brief+'\n先确认平台、地区、领域和粉丝范围；缺少条件就先提问。调用 creator-search 检索真实来源，按粉丝门槛过滤，未知粉丝量不列为合格候选。逐项提供来源与推荐理由，不返回模拟数据。'},parentOrigin);
},true);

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
