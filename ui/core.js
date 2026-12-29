'use strict'
window.UC=(()=>{
const $=id=>document.getElementById(id);
const esc=text=>String(text??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const icon=(name,size=16)=>{if(!ICON_SET[name])console.warn('Missing icon',name);return `<svg xmlns="http://www.w3.org/2000/svg" width="${size}" height="${size}" fill="none" stroke="currentColor" stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round" viewBox="0 0 24 24" aria-hidden="true">${ICON_SET[name]||ICON_SET.circle}</svg>`};
const logo=`<svg width="34" height="34" viewBox="0 0 40 40" fill="none" aria-label="Unify Coding"><defs><linearGradient id="uc-a" x1="0" y1="1" x2="1" y2="0"><stop stop-color="#1842e9"/><stop offset="1" stop-color="#3e8dff"/></linearGradient><linearGradient id="uc-b" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#3669ff"/><stop offset="1" stop-color="#54c9ff"/></linearGradient></defs><path d="M9 7 5.6 20.1C2 34 19.1 36 22 24l3-11" stroke="url(#uc-a)" stroke-width="7.7" stroke-linecap="round"/><path d="M34.8 9C28 3.8 20 8.7 18 16l-2 7" stroke="url(#uc-b)" stroke-width="7.7" stroke-linecap="round"/><path d="M21 34c5.7 2.2 11.6-.5 14.5-5.8l-6.6-3.4c-1.2 2.2-2.5 2.7-4.1 2.6A15 15 0 0 1 21 34Z" fill="#2b6af9"/></svg>`;
const engineInfo={
 'Codex':['square-terminal','#2864f5'],
 'Claude Code':['asterisk','#cd5c35'],
 'AGY':['triangle','#8053ee']
};
function badge(name,size=38){
 let [n,c]=engineInfo[name]||['bot','#2864f5'];
 let glyph=icon(n,Math.round(size*.56));
 if(name==='Claude Code')glyph=`<svg viewBox="0 0 32 32" width="${size*.63}" height="${size*.63}" fill="currentColor">${Array.from({length:13},(_,i)=>`<path transform="rotate(${i*360/13} 16 16)" d="M15 16 14 ${i%2+1} 17 ${i%3+1} 17 16Z"/>`).join('')}</svg>`;
 if(name==='AGY')glyph=`<svg width="${size*.64}" height="${size*.64}" viewBox="0 0 28 28" fill="none" stroke-linecap="round" stroke-width="3.6"><path stroke="#528cff" d="M3 21C10 21 10 6 14 6"/><path stroke="#9968ef" d="M14 6c4 0 4 15 11 15"/><path stroke="#cf72dc" d="m10 21 4-4 4 4"/></svg>`;
 return `<span class="uc-flex uc-mark" style="--mark:${c};flex:none;width:${size}px;height:${size}px;border-radius:${size*.29}px;color:${c};background:color-mix(in srgb,${c} 11%,var(--panel))">${glyph}</span>`
}
let toastTimer,origin;
function toast(str){clearTimeout(toastTimer);$('uc-toast').textContent=str;$('uc-toast').hidden=false;toastTimer=setTimeout(()=>$('uc-toast').hidden=true,2600)}
function modal(title,body,width=480){
 $('mask').classList.remove('uc-appearance');
 if($('mask').hidden)origin=document.activeElement;
 $('modalBody').replaceWith($('modalBody').cloneNode(false));$('mask').hidden=false;$('modal').style.width=width+'px';$('modalTitle').textContent=title;$('modalBody').innerHTML=body;$('mask').scrollTop=0;$('uc').inert=true;
 requestAnimationFrame(()=>{if(!$('mask').hidden)($('modalBody').querySelector('[autofocus]')||$('modal')).focus({preventScroll:true})});return $('modalBody')
}
function closeModal(){
 $('mask').hidden=true;$('mask').classList.remove('uc-appearance');$('uc').inert=false;$('modalBody').replaceChildren();
 const focus=origin?.isConnected?origin:origin?.dataset?.uc==='appearance'?document.querySelector('#tools [data-uc=appearance]'):null;
 focus?.focus({preventScroll:true});origin=null
}
function tool(id,n,title,extra=''){return `<button class="iconbtn ${extra}" data-uc="${id}" title="${title}" aria-label="${title}">${icon(n,18)}</button>`}
function tide(){
 const rays=(n,shape,stops)=>Array.from({length:n},(_,i)=>{
  const t=i/(n-1);
  return `<path d="${shape(t)}" stroke-opacity="${stops(t)}"/>`;
 }).join('');
 const crest=t=>`M -10 ${116+t*23}
 C 52 ${112+34*t} 74 ${71+38*t} 178 ${102+t*19}
 S 264 ${128-29*t} 332 ${66+32*t}
 S 444 ${22+65*t} 538 ${88+45*t}`;
 const veil=t=>`M -10 ${118+48*t} C 120 ${62+67*t} 148 ${160-21*t} 240 ${117-11*t} S 321 ${47+75*t} 437 ${79+7*t} S 521 ${60+24*t} 530 65`;
 const stars=Array.from({length:32},(_,i)=>`<circle cx="${168+(i*41)%268}" cy="${5+(i*71)%101}" r="${i%8===0?1.22:.75}" opacity="${.16+(i%6)/11}"/>`).join('');
 const lineArt=`<svg class="wave" viewBox="0 0 525 147" preserveAspectRatio="none" aria-hidden="true">
 <defs>
  <linearGradient id="ribbon" x1="0" x2="1" y1=".5" y2=".48">
    <stop stop-color="var(--waveB)" stop-opacity=".03"/><stop offset=".27" stop-color="var(--waveA)"/>
    <stop offset=".49" stop-color="var(--waveD)"/><stop offset=".71" stop-color="var(--waveB)"/><stop offset=".93" stop-color="var(--waveC)"/></linearGradient>
  <linearGradient id="ribbonFill" x1="0" x2="0" y1=".23" y2="1">
   <stop stop-color="var(--waveB)" stop-opacity=".57"/><stop offset=".64" stop-color="var(--waveA)" stop-opacity=".18"/><stop offset="1" stop-color="var(--waveA)" stop-opacity="0"/></linearGradient>
  <linearGradient id="veil" x1="0" x2="1" y1="0" y2="0">
    <stop stop-color="var(--waveC)" stop-opacity="0"/><stop offset=".38" stop-color="var(--waveB)" stop-opacity=".65"/>
    <stop offset=".6" stop-color="var(--waveD)"/><stop offset=".98" stop-color="var(--waveA)"/></linearGradient>
 </defs>
 <g fill="var(--waveD)">${stars}</g>
 <path fill="url(#ribbonFill)" d="${crest(0)} L538 160H-10Z"/>
 <g stroke="url(#ribbon)" stroke-width="1" fill="none">${rays(22,crest,t=>.88-.67*t)}</g>
 <g stroke="url(#veil)" stroke-width=".88" fill="none">${rays(17,veil,t=>.58-.48*t)}</g>
 </svg>`;
 return lineArt
}
const auth=new URLSearchParams(location.hash.slice(1)).get('key');
history.replaceState(null,'','/');
const pages={},actions={},rooms=new Map(),nav={home:['home','工作台'],chat:['messages-square','AI 会话'],projects:['folder-closed','项目目录'],gpu:['cpu','GPU 资源'],terminal:['square-terminal','终端'],settings:['settings-2','设置']};
const S={page:'home',host:'local',account:'',projects:[],hosts:[],sessions:[],tabs:['home'],collapsed:innerWidth<1020,folds:new Set(),theme:'auto',accent:'ocean',layout:'standard'};
const name=a=>a==='Claude'?'Claude Code':a,host=id=>S.hosts.find(h=>h.id===id),project=id=>S.projects.find(p=>p.id===id);
const report=e=>toast(e.message||'请求失败，请稍后重试');
async function rpc(op,params={}){
 const response=await fetch('/rpc',{method:'POST',redirect:'error',headers:{'Content-Type':'application/json','X-Unify':auth},body:JSON.stringify({...params,op})});
 const data=await response.json();if(!response.ok)throw Error(data.error||'无法获取工作区信息。');return data
}
const auto=matchMedia('(prefers-color-scheme: dark)');
const modes={light:'浅色',dark:'深色',auto:'跟随系统'};
const accents={ocean:'海洋蓝',ice:'冰川蓝',iris:'鸢尾蓝'};
const layouts={standard:'双栏',compact:'紧凑双栏',focus:'全宽日历'};
const explanations={
 standard:'欢迎区和热力图并排显示，下方排列会话、项目、GPU 和当前设备。',
 compact:'缩短欢迎区和会话行高，为小屏幕留出更多空间。',
 focus:'热力图占满工作台宽度，方便查看每日活动。'
};
// Serialize clicks so a slow write cannot undo a later selection.
let preferenceWrite=Promise.resolve();
function saveAppearance(values){
 preferenceWrite=preferenceWrite.then(()=>rpc('preferences',values)).catch(report)
}
function appearance(t,save=true){
 if(!Object.hasOwn(modes,t))t='auto';
 S.theme=t;document.documentElement.dataset.theme=t==='auto'?(auto.matches?'dark':'light'):t;
 window.webkit?.messageHandlers?.ucAppearance?.postMessage(t);
 if(save)saveAppearance({theme:t});
 for(const r of rooms.values())tell(r);
 toolbar();
 if(S.page==='settings')document.querySelectorAll('.ctl-themes [data-mode]').forEach(b=>b.classList.toggle('on',b.dataset.mode===t));
 updateChoices()
}
function setDesign(accent,layout,save=false){
 S.accent=Object.hasOwn(accents,accent)?accent:'ocean';
 S.layout=Object.hasOwn(layouts,layout)?layout:'standard';
 document.documentElement.dataset.accent=S.accent;
 document.documentElement.dataset.layout=S.layout;
 if(save)saveAppearance({accent:S.accent,layout:S.layout});
 updateChoices()
}
function updateChoices(){
 const panel=$('modalBody').querySelector('.uc-design');
 if(!panel)return;
 panel.querySelectorAll('[data-option]').forEach(b=>{
  const active=S[b.dataset.option]===b.value;
  b.classList.toggle('active',active);b.setAttribute('aria-pressed',String(active))
 });
 panel.querySelector('.uc-layout-hint').textContent=explanations[S.layout]
}
actions.appearance=()=>{
 const icons={light:'sun',dark:'moon',auto:'monitor'};
 const group=(option,title,choices)=>`<div class="uc-design-group">
  <span>${title}</span><div class="seg" role="group" aria-label="${title}">
  ${Object.entries(choices).map(([key,label])=>`<button data-option="${option}" value="${key}">${option==='theme'?icon(icons[key]):''}${label}</button>`).join('')}
  </div></div>`;
 const body=modal('外观与布局',`<div class="uc-design">
  ${group('theme','外观',modes)}${group('accent','主题配色',accents)}${group('layout','工作台布局',layouts)}
  <p class="uc-layout-hint muted"></p>
  <div class="uc-footer"><button class="btn primary" data-done>完成</button></div></div>`,468);
 $('mask').classList.add('uc-appearance');
 body.querySelector('[data-done]').onclick=closeModal;
 body.querySelectorAll('[data-option]').forEach(b=>b.onclick=()=>{
  if(b.dataset.option==='theme')appearance(b.value);
  else setDesign(b.dataset.option==='accent'?b.value:S.accent,b.dataset.option==='layout'?b.value:S.layout,true)
 });
 updateChoices()
};
auto.addEventListener('change',()=>{if(S.theme==='auto')appearance('auto',false)});
actions.fold=(id,button)=>{
 if(S.folds.has(id))S.folds.delete(id);else S.folds.add(id);
 button.setAttribute('aria-expanded',String(!S.folds.has(id)));
 $('group-'+id).hidden=S.folds.has(id)
};
function rail(){
 document.documentElement.classList.toggle('compact',S.collapsed);
 const item=k=>`<button class="uc-nav ${(S.page.startsWith('w-')?'chat':S.page)===k?'active':''}" data-uc="go:${k}" title="${nav[k][1]}">${icon(nav[k][0],18)}<span class="uc-hide">${nav[k][1]}</span></button>`;
 const group=(id,title,body)=>{
  const open=S.collapsed||!S.folds.has(id);
  return `<div class="uc-rail-group">
   <button class="rail-cap uc-hide" data-uc="fold:${id}" aria-expanded="${open}" aria-controls="group-${id}">${title}${icon('chevron-down',14)}</button>
   <div id="group-${id}" ${open?'':'hidden'}>${body}</div></div>`
 };
 const devices=S.hosts.map(h=>`<button class="uc-device ${h.id===S.host?'sel':''}" data-uc="device:${esc(h.id)}" title="${esc(h.name)} · ${h.online?'已连接':h.saved?'已保存登录方式':'未连接'}">
  ${icon(h.local?'laptop':'server',18)}<span class="uc-hide cut">${esc(h.name)}</span><i class="uc-dot ${h.online?'':'off'}"></i></button>`).join('');
 const pos=$('railScroll')?.scrollTop||0;
 $('rail').innerHTML=`<button class="brand" data-uc="go:home" title="Unify Coding">${logo}<span class="uc-hide">Unify Coding</span></button>
  <button class="uc-find" data-uc="search" title="搜索项目、会话和设备 ⌘K">${icon('search',16)}<span class="uc-hide">搜索</span><kbd class="uc-hide">⌘ K</kbd></button>
  <div id="railScroll">
   ${group('work','工作空间',Object.keys(nav).slice(0,-1).map(item).join(''))}
   ${group('devices','我的设备',devices)}
  </div>
  <div class="rail-bottom">${item('settings')}
   <button class="uc-me" data-uc="about" title="关于 Unify Coding">
    <span class="uc-avatar">${esc(S.account.slice(0,2).toUpperCase())}</span>
    <span class="uc-hide cut"><b>${esc(S.account)}</b><small>本机工作区</small></span>
    ${icon('info',16)}
   </button>
  </div>`;
 $('railScroll').scrollTop=pos
}
function toolbar(){
 const scope=S.page==='home'&&UC.homeScope?.();
 const tabs=S.tabs.map(k=>{
  const [glyph,label]=nav[k]||['messages-square',rooms.get(k)?.h.name||'远程会话'];
  return `<div class="uc-tab ${k===S.page?'on':''}"><button data-uc="go:${k}">${icon(glyph)}<span class="cut">${esc(label)}</span></button>${k==='home'?'':`<button data-uc="hide:${k}" title="收起标签，保留后台会话">${icon('x',13)}</button>`}</div>`
 }).join('');
 $('tools').innerHTML=`${tool('collapse','panel-left','切换导航栏 ⌘B')}
  <div class="uc-tabs">${tabs}</div>
  ${scope?`<div class="uc-scope">${icon('chevron-right',14)}<button class="uc-flex" data-uc="${esc(scope.action)}" title="切换设备"><span class="cut">${esc(scope.label)}</span>${icon('chevron-down',14)}</button></div>`:''}
  ${tool('new','plus','新建会话 ⌘N')}
  <div class="uc-tool-end">
   ${tool('reload','refresh-cw','刷新配置及已接入的会话')}
   ${tool('theme',document.documentElement.dataset.theme==='dark'?'sun':'moon','切换主题')}
   ${tool('appearance','sliders-horizontal','外观与布局')}
  </div>`;
 $('tools').querySelector('.on')?.scrollIntoView({inline:'nearest',block:'nearest'})
}
function status(){
 const h=host(S.host);if(!h)return;
 const n=S.hosts.filter(x=>x.monitor&&!x.gpuError).flatMap(x=>x.gpus).length;
 $('status').innerHTML=`<button class="uc-flex" data-uc="device:${h.id}"><i class="uc-dot ${h.online?'':'off'}"></i>${h.local?'本地':h.online?'SSH 已连接':'SSH 待连接'} · ${esc(h.name)}</button><button data-uc="go:projects" class="uc-flex">${icon('folder',13)} ${S.projects.filter(p=>p.host===h.id).length} 个目录</button>
 <button class="uc-flex" data-uc="about" style="margin-left:auto">${icon('plug',13)}${S.compat?'兼容模式':'独立模式'} · 1.1.0</button>
 <button class="uc-flex" data-uc="go:gpu">${icon('cpu',14)}${n?n+' 张 GPU':'GPU 资源'}</button>`
}
function go(k){
 if(!$('mask').hidden)closeModal();
 if(!pages[k]&&!rooms.has(k))return;
 S.page=k;if(!S.tabs.includes(k))S.tabs.push(k);
 const room=rooms.get(k);
 $('rooms').hidden=!room;
 for(const [id,r] of rooms)r.panel.hidden=id!==k;
 if(room)S.host=room.h.id;
 rail();toolbar();status();
 const root=$('workarea');root.replaceChildren();root.hidden=!!room;
 if(!room){const view=document.createElement('div');view.style='height:100%;overflow:auto';root.appendChild(view);pages[k](view)}
}
function tell(r){
 r.frame.contentWindow?.postMessage({action:'appearance',theme:S.theme==='auto'?'auto':'blue-'+S.theme},r.origin);
 if(r.ready&&r.cmd){r.frame.contentWindow.postMessage(r.cmd,r.origin);r.cmd=null}
}
window.addEventListener('message',e=>{
 for(const r of rooms.values()){
  if(e.source!==r.frame.contentWindow||e.origin!==r.origin||!e.data)continue;
  if(e.data.deck==='ready'){r.ready=true;r.loading.hidden=true;tell(r)}
  if(e.data.deck==='appearance'&&['auto','blue-dark','blue-light'].includes(e.data.theme)){
   const t=e.data.theme.replace('blue-','');if(t!==S.theme)appearance(t)
  }
 }
});
async function workspace(h,cmd){
 const key='w-'+h.id;
 if(!rooms.has(key)){
  const d=await rpc('workspace',{alias:h.alias});
  if(!/^http:\/\/127\.0\.0\.1:\d+$/.test(d.origin)||!d.token)throw Error('会话工作区地址无效。');
  if(!rooms.has(key)){
   window.webkit?.messageHandlers?.ucWorkspace?.postMessage(Number(new URL(d.origin).port));
   const panel=document.createElement('section');panel.hidden=true;panel.className='lv-frame';
   panel.innerHTML=`<div class="lv-wait">正在同步 ${esc(h.name)} 的远程会话…</div><iframe title="远程图形会话"></iframe>`;
   const frame=panel.querySelector('iframe'),loading=panel.firstChild;
   const r={panel,frame,loading,origin:d.origin,h,ready:false};rooms.set(key,r);
   frame.src=d.origin+'/#auth='+encodeURIComponent(d.token);
   $('rooms').appendChild(panel);
   setTimeout(()=>{if(!r.ready)loading.textContent='远程同步较慢，请检查 SSH 连接或稍后重试。'},22000)
  }
 }
 const r=rooms.get(key);r.cmd=cmd;go(key);tell(r)
}
function dismiss(k){S.tabs=S.tabs.filter(t=>t!==k);if(S.page===k)go(S.tabs.at(-1));else toolbar()}
async function init(){
 $('dismiss').innerHTML=icon('x',18);$('dismiss').onclick=closeModal;$('mask').onclick=e=>{if(e.target===$('mask'))closeModal()};
 document.addEventListener('click',e=>{
  const b=e.target.closest('[data-uc]');if(!b)return;const [op,id]=b.dataset.uc.split(':');
  if(op==='go')go(id);
  else if(op==='hide')dismiss(id);
  else if(op==='theme')appearance(document.documentElement.dataset.theme==='dark'?'light':'dark');
  else if(op==='collapse'){S.collapsed=!S.collapsed;rail()}
  else if(op==='new')UC.newChat();
  else if(actions[op])Promise.resolve(actions[op](id,b)).catch(report)
 });
 window.addEventListener('keydown',e=>{
  if(e.isComposing)return;
  if(e.key==='Escape'&&!$('mask').hidden){closeModal();return}
  if(!e.metaKey||!$('mask').hidden)return;
  const k=e.key.toLowerCase();
  if(k==='k')actions.search();else if(k==='n')UC.newChat();else if(k==='t')go('terminal');else if(k===',')go('settings');else if(k==='b'){S.collapsed=!S.collapsed;rail()}else if(k==='g'&&e.shiftKey)go('gpu');else if(/^[1-9]$/.test(k)&&S.tabs[+k-1])go(S.tabs[+k-1]);else return;e.preventDefault()
 },true);
 try{await UC.start()}catch(e){$('workarea').innerHTML=`<div class="lv-page"><h2>无法读取本机工作区</h2><p>${esc(e.message)}</p><button class="btn" data-uc="reload">重新读取</button></div>`}
}
return {S,icon,esc,logo,host,project,nav,pages,go,tab:go,rail,toolbar,status,modal,closeModal,toast,tool,appearance,setDesign,engineInfo,badge,actions,init,rpc,workspace,rooms,name,report,tide}
})();
