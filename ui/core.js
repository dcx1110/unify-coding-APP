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
 if($('mask').hidden)origin=document.activeElement;
 $('modalBody').replaceWith($('modalBody').cloneNode(false));$('mask').hidden=false;$('modal').style.width=width+'px';$('modalTitle').textContent=title;$('modalBody').innerHTML=body;$('mask').scrollTop=0;$('uc').inert=true;
 requestAnimationFrame(()=>{if(!$('mask').hidden)($('modalBody').querySelector('[autofocus]')||$('modal')).focus({preventScroll:true})});return $('modalBody')
}
function closeModal(){$('mask').hidden=true;$('uc').inert=false;$('modalBody').replaceChildren();if(origin?.isConnected)origin.focus({preventScroll:true});origin=null}
function tool(id,n,title,extra=''){return `<button class="iconbtn ${extra}" data-uc="${id}" title="${title}" aria-label="${title}">${icon(n,18)}</button>`}
function tide(){
 let a='',b='',c='';
 function point(u,v){
  let x=u*900, h=(x,m,s)=>Math.exp(-((x-m)**2)/s/s);
  let y=146+v*46-40*h(x,240+220*v,100)-128*h(x,630+160*v,159-42*v)*(1-v*.42)+42*h(x,410+155*v,120)-30*h(x,945,150)+20*v*Math.sin(x/82+v);
  return [x.toFixed(1),y.toFixed(1)]
 }
 for(let i=0;i<=62;i++){
  let v=i/62,p='';for(let j=0;j<=120;j++)p+=(j?'L':'M')+point(j/120,v).join(' ');
  a+=`<path d="${p}" stroke-opacity="${(.38+.43*Math.pow(Math.cos(v*3.8),4)).toFixed(2)}"/>`;
  if(!i)c=`<path d="${p}V220H0Z" fill="url(#wash)" stroke="none"/>`
 }
 for(let j=0;j<110;j++){
  let p='';for(let i=0;i<=24;i++)p+=(i?'L':'M')+point((j+.92*i)/110,i/24).join(' ');
  b+=`<path d="${p}"/>`
 }
 let dots='';for(let i=0;i<62;i++)dots+=`<circle cx="${(i*169)%680+204}" cy="${(i*29)%174+5}" r="${i%13?1:2.3}" opacity="${.27+(i%4)*.14}"/>`;
 return `<svg class="tide" viewBox="0 0 900 204" preserveAspectRatio="none" aria-hidden="true"><defs>
 <linearGradient id="ink"><stop stop-color="#408bff" stop-opacity="0"/><stop offset=".32" stop-color="#62b6ff" stop-opacity=".78"/><stop offset=".64" stop-color="#3268ff"/><stop offset=".86" stop-color="#4856ff"/><stop offset="1" stop-color="#71bbff"/></linearGradient>
 <linearGradient id="wash" x1="0" y1="0" x2="0" y2="1"><stop stop-color="#467aff" stop-opacity=".3"/><stop offset=".54" stop-color="#559aff" stop-opacity=".14"/><stop offset="1" stop-color="#c8e6ff" stop-opacity="0"/></linearGradient>
 </defs><g fill="none" stroke="url(#ink)" stroke-width=".92">${c}${a}</g><g fill="none" opacity=".19" stroke="#5079ff" stroke-width=".7">${b}</g>
 <g fill="#5588ff">${dots}</g></svg>`
}

const auth=new URLSearchParams(location.hash.slice(1)).get('key');
history.replaceState(null,'','/');
const pages={},actions={},rooms=new Map(),nav={home:['layout-dashboard','工作台'],chat:['messages-square','AI 会话'],projects:['folder-closed','项目目录'],gpu:['cpu','GPU 资源'],terminal:['square-terminal','终端'],settings:['settings-2','设置']};
const S={page:'home',host:'local',account:'',projects:[],hosts:[],sessions:[],tabs:['home'],collapsed:innerWidth<1020,theme:'auto'};
const name=a=>a==='Claude'?'Claude Code':a,host=id=>S.hosts.find(h=>h.id===id),project=id=>S.projects.find(p=>p.id===id);
const report=e=>toast(e.message||'请求失败，请稍后重试');
async function rpc(op,params={}){
 const response=await fetch('/rpc',{method:'POST',redirect:'error',headers:{'Content-Type':'application/json','X-Unify':auth},body:JSON.stringify({...params,op})});
 const data=await response.json();if(!response.ok)throw Error(data.error||'无法获取工作区信息。');return data
}
const auto=matchMedia('(prefers-color-scheme: dark)');
function appearance(t,save=true){
 S.theme=t;document.documentElement.dataset.theme=t==='auto'?(auto.matches?'dark':'light'):t;
 window.webkit?.messageHandlers?.ucAppearance?.postMessage(t);
 if(save)rpc('preferences',{theme:t}).catch(report);
 for(const r of rooms.values())tell(r);
 toolbar();if(S.page==='settings')go('settings')
}
auto.addEventListener('change',()=>{if(S.theme==='auto')appearance('auto',false)});
function rail(){
 document.documentElement.classList.toggle('compact',S.collapsed);
 const item=k=>`<button class="uc-nav ${(S.page.startsWith('w-')?'chat':S.page)===k?'active':''}" data-uc="go:${k}" title="${nav[k][1]}">${icon(nav[k][0],18)}<span class="uc-hide">${nav[k][1]}</span></button>`;
 const pos=$('railScroll')?.scrollTop||0;
 $('rail').innerHTML=`<button class="brand" data-uc="go:home">${logo}<span class="uc-hide">Unify Coding</span></button><div id="railScroll">${Object.keys(nav).slice(0,-1).map(item).join('')}<div class="rail-cap"><span class="uc-hide">我的设备</span>${tool('reload','refresh-cw','重新读取 SSH 和 VS Code')}</div>
 ${S.hosts.map(h=>`<button class="uc-device ${h.id===S.host?'sel':''}" data-uc="device:${h.id}" title="${esc(h.name)} · ${h.online?'已连接':h.saved?'已保存登录方式':'未连接'}">${icon(h.local?'laptop':'server',16)}<span class="uc-hide cut">${esc(h.name)}</span><i class="uc-dot ${h.online?'':'off'}"></i></button>`).join('')}</div>
 <div class="rail-bottom">${item('settings')}<button class="uc-me" data-uc="about"><span class="uc-avatar">${esc(S.account.slice(0,2).toUpperCase())}</span><span class="uc-hide cut"><b>${esc(S.account)}</b><small>本机工作区 · 1.0</small></span>${icon('chevrons-up-down',15)}</button></div>`;
 $('railScroll').scrollTop=pos
}
function toolbar(){
 $('tools').innerHTML=`${tool('collapse','panel-left','切换导航栏 ⌘B')}<i class="uc-vline"></i><div class="uc-tabs">${S.tabs.map(k=>{
 const [glyph,label]=nav[k]||['messages-square',rooms.get(k)?.h.name||'远程会话'];
 return `<div class="uc-tab ${k===S.page?'on':''}"><button data-uc="go:${k}">${icon(glyph)}<span class="cut">${esc(label)}</span></button>${k==='home'?'':`<button data-uc="hide:${k}" title="收起标签，保留后台会话">${icon('x',13)}</button>`}</div>`
 }).join('')}</div>${tool('new','plus','新建会话 ⌘N')}
 <button class="uc-find" data-uc="search">${icon('search',15)}<span>搜索项目、会话…</span><kbd>⌘ K</kbd></button>
 ${tool('theme',document.documentElement.dataset.theme==='dark'?'sun':'moon','切换主题')}${tool('reload','refresh-cw','刷新配置及已接入的会话')}`;
 $('tools').querySelector('.on')?.scrollIntoView({inline:'nearest',block:'nearest'})
}
function status(){
 const h=host(S.host);if(!h)return;
 const n=S.hosts.filter(x=>x.monitor&&!x.gpuError).flatMap(x=>x.gpus).length;
 $('status').innerHTML=`<button class="uc-flex" data-uc="device:${h.id}"><i class="uc-dot ${h.online?'':'off'}"></i>${h.local?'本地':h.online?'SSH 已连接':'SSH 待连接'} · ${esc(h.name)}</button><button data-uc="go:projects" class="uc-flex">${icon('folder',13)} ${S.projects.filter(p=>p.host===h.id).length} 个目录</button>
 <button class="uc-flex" data-uc="about" style="margin-left:auto">${icon('plug',13)}${S.compat?'兼容模式':'独立模式'} · 1.0.0</button>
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
return {S,icon,esc,logo,host,project,nav,pages,go,tab:go,rail,toolbar,status,modal,closeModal,toast,tool,appearance,engineInfo,badge,actions,init,rpc,workspace,rooms,name,report,tide}
})();
