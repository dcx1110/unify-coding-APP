(()=>{
 const {S,icon,esc,tide,host,project,modal,closeModal,go,actions:A,rpc,toast,rail,status,report,badge,workspace}=UC;
 const agents=['Codex','Claude','AGY'],gib=v=>Number.isFinite(v)?v/1024:null;
 const dirName=path=>path.split('/').filter(Boolean).at(-1)||path;
 const date=t=>t?new Date(t*1000).toLocaleString('zh-CN',{month:'numeric',day:'numeric',hour:'2-digit',minute:'2-digit',hour12:false}):'';
 const nav=(k,label)=>`<button class="btn" data-uc="go:${k}">${label}</button>`;
 const act=(k,label,cls='btn')=>`<button class="${cls}" data-uc="${k}">${label}</button>`;
 const empty=t=>`<div class="lv-blank">${esc(t)}</div>`;
 const select=(key,label,opts)=>`<label>${label}<select class="field" name="${key}">${opts}</select></label>`;
 const option=(value,label,chosen)=>`<option value="${esc(value)}" ${chosen?'selected':''}>${esc(label)}</option>`;
 const findSession=id=>S.sessions.find(s=>s.key===id);
 const {visible,selected}=UC.activity;
 let art='',serial=0;
 const keys=new Map();
 function key(x){if(!keys.has(x))keys.set(x,'k'+(++serial));return keys.get(x)}
 function rebuild(){
  S.projects=[];S.sessions=[];
  const paths=new Set();
  for(const h of S.hosts){
   const add=(dir,n,source)=>{
    if(!dir)return;
    const id=key(JSON.stringify([h.id,dir]));
    if(paths.has(id))return;paths.add(id);
    S.projects.push({id,name:n||dirName(dir),host:h.id,dir,source})
   };
   for(const [n,dir] of Object.entries(h.groups||{}))add(dir,n,'AgentDeck');
   for(const dir of h.folders)add(dir,null,'VS Code');
   const seen=new Set();
   for(const s of [...h.managed.map(x=>({...x,managed:true})),...(h.info?.sessions||[])]){
    const sessionID=s.agent+'-'+s.id;if(seen.has(sessionID)||!agents.includes(s.agent))continue;
    seen.add(sessionID);add(s.cwd,null,'CLI');
    S.sessions.push({...s,host:h.id,title:s.name||dirName(s.cwd)+' · '+s.id.slice(0,8),key:key(h.id+'-'+sessionID)})
   }
  }
  const order=x=>x.host===S.host?0:x.host===S.default?1:2;
  S.projects.sort((a,b)=>order(a)-order(b));
  S.sessions.sort((a,b)=>Number(!!b.managed)-Number(!!a.managed)||Number(!!b.pinned)-Number(!!a.pinned)||b.updated-a.updated)
 }
 function syncUI(){rebuild();rail();status();if(S.page==='home')goIfQuiet('home')}
 function goIfQuiet(page){if(document.getElementById('mask').hidden&&S.page===page)go(page)}
 async function inspect(h,force=false){
  if(h.check)return h.check;
  if(h.info&&!force&&!h.problem)return h.info;
  h.check=rpc('inspect',{alias:h.alias}).then(info=>{
   h.info=info;h.online=true;UC.activity.inspected(h);h.problem='';return info
  }).catch(e=>{h.problem=e.message;h.online=false;throw e}).finally(()=>{h.check=null;syncUI()});
  return h.check
 }
 async function syncManaged(h){
  const r=await rpc('recent',{alias:h.alias});Object.assign(h,r);rebuild()
 }
 UC.fetchGPU=h=>{
  if(h.fetch)return h.fetch;
  h.gpuLoading=true;
  h.fetch=rpc('gpu',{alias:h.alias}).then(r=>{
   h.online=true;h.user=r.user;h.gpuTime=r.at*1000;h.gpuError=r.notice||'';h.ownerNotice=r.ownerNotice||'';
   h.gpus=r.cards.map(c=>({index:c.index,model:c.name.replace(/^NVIDIA (GeForce )?/,''),total:gib(c.total),free:gib(c.free),used:gib(c.used),util:c.util,ownersKnown:c.ownersKnown,owners:c.owners.map(o=>({user:o.user||'未归属',gb:gib(o.used),count:o.count}))}))
  }).catch(e=>{h.gpuError=e.message;h.gpus=[];h.gpuTime=0})
  .finally(()=>{h.gpuLoading=false;h.fetch=null;rail();status();const panel=document.querySelector('.lv-summary');if(panel)panel.innerHTML=resources()});
  return h.fetch
 };
 async function load(first){
  const r=await rpc('inventory');
  S.removed=r.removed||[];S.compat=r.compat===true;S.account=r.account;S.default=r.default;
  S.hosts=r.hosts.map(d=>{
   const h=host(d.id)||{gpus:[],info:null};
   return Object.assign(h,d,{name:d.local?'这台 Mac':d.alias,online:d.local||d.connected})
  });
  if(first||!host(S.host))S.host=host(r.default)?.id||'local';
  const h=host(S.host);
  rebuild();
  if(first){UC.setDesign(r.accent,r.layout);UC.appearance(r.theme,false)}
  go(first?'home':S.page);
  if(!first&&S.page==='home')UC.activity.refresh(true);
  const local=host('local');
  if(local)inspect(local,true).then(()=>{if(S.page==='chat'||S.page==='projects')refreshTable()}).catch(report);
  if(!h.local&&(h.saved||h.online))inspect(h,true).then(refreshTable).catch(report);
  for(const item of S.hosts.filter(x=>x.monitor&&x.online))UC.fetchGPU(item)
 }
 UC.start=()=>load(true);
 A.reload=async()=>{await load(!S.hosts.length);toast('已更新 SSH 设备和项目目录')};
 A.theme=()=>{};
 function info(h){return `<span class="uc-flex"><i class="uc-dot ${h.online?'':'off'}"></i>${h.local?'本机':h.online?'已连接':h.saved?'已保存登录方式':'待连接'}</span>`}
 function paths(h){return S.projects.filter(p=>p.host===h.id)}
function folder(kind){
 const id='hm-folder-'+kind;
 const [a,b,c,d]=[['#82c5ff','#2782fa','#57a3f5','#1267df'],['#c7bcff','#8a75ec','#a395f4','#7257d6'],['#86e1eb','#26acc9','#57c1d2','#088baa'],['#b0c1dc','#7390bd','#8ca3cb','#627fa6']][kind%4];
 return `<svg class="folder" viewBox="0 0 64 56" aria-hidden="true">
 <defs><linearGradient id="${id}" x1="0" y1="0" x2="0.3" y2="1"><stop stop-color="${a}"/><stop offset=".48" stop-color="${c}"/><stop offset="1" stop-color="${b}"/></linearGradient>
 <linearGradient id="${id}a" x1="0" y1="0" x2="0" y2="1"><stop stop-color="${c}"/><stop offset="1" stop-color="${d}"/></linearGradient></defs>
 <path d="M3 44V10Q3 4 9 4H23Q26 4 29 7L31 9H54Q61 9 61 15V43Q61 49 54 49H10Q3 49 3 44Z" fill="url(#${id}a)"/>
 <path d="M4 15Q4 10 10 10H29L26 8H9Q4 8 4 13Z" fill="#ffffff24"/>
 <rect x="8" y="14" width="48" height="32" rx="3" fill="#fff" opacity=".68"/>
 <rect x="6" y="16.5" width="52" height="31" rx="3" fill="#fff"/>
 <path d="M2 25Q1.6 19.5 7.3 19.5H56.7Q62.4 19.5 62 25L60 45Q59.4 51 53.4 51H10.6Q4.6 51 4 45Z" fill="url(#${id})"/>
 <path d="M3 22Q4 19.8 7.2 19.8H57Q60 19.8 61 22" stroke="#ffffff91" stroke-width=".9" fill="none"/></svg>`
}

 function recents(){
  const all=S.sessions.filter(visible).sort((a,b)=>(b.updated||0)-(a.updated||0)).slice(0,4);
  return all.length?all.map(row).join(''):empty('在左侧选择设备并检测可续接的会话')
 }
 function row(s){
  return `<button class="hm-session" title="${esc(s.cwd)}" data-uc="resume:${s.key}">${badge(UC.name(s.agent),38)}<span class="hm-detail"><b class="cut">${esc(s.title)}</b><small class="cut">${UC.name(s.agent)} · ${esc(host(s.host).name)} · ${esc(s.group||dirName(s.cwd))}</small></span>${s.pinned?icon('pin',14):''}${s.managed?'<span class="pill">图形会话</span>':'<span class="pill hm-cli">终端会话</span>'}<time>${esc(date(s.updated))}</time>${icon('chevron-right',14)}</button>`
 }
 function title(t,target){return `<div class="hm-title"><h2>${t}</h2>${act('go:'+target,'查看全部'+icon('chevron-right',14),'uc-flex')}</div>`}
 function resources(){
  if(selected()?.local)return title('GPU 资源','gpu')+empty('当前为本机。切换到 SSH 设备可查看远程 GPU。')+act('activityHosts','选择设备','btn ghost');
  const eligible=S.hosts.filter(h=>h.monitor&&(!selected()||h===selected())),done=eligible.filter(h=>h.gpuTime&&!h.gpuError),cards=done.flatMap(h=>h.gpus);
  const unused=g=>g.ownersKnown&&!g.owners.length&&g.util===0&&g.used===0&&g.free!=null;
  let sum=cards.length,free=cards.filter(unused).length,unknown=cards.filter(g=>!g.ownersKnown||g.used==null||g.util==null||g.free==null).length;
  const keys=[['确认空闲',free,'var(--ringA)'],['有占用',sum-free-unknown,'var(--ringB)'],['待确认',unknown,'var(--ringC)']];let start=0;
  return `${title('GPU 资源','gpu')}
   <div class="hm-gbody"><button class="hm-wheel" data-uc="go:gpu"><svg viewBox="0 0 130 130" fill="none"><g transform="rotate(-90,65,65)"><circle cx="65" cy="65" r="56" stroke="var(--hover)" stroke-width="14"/>
   ${keys.map(([t,n,c])=>{const offset=start,len=n/(sum||1)*100;start+=len;return n?`<circle cx="65" cy="65" r="56" stroke="${c}" stroke-width="14" pathLength="100" stroke-dasharray="${Math.max(.2,len-1.2)} 100" stroke-dashoffset="${-offset-.6}"/>`:''}).join('')}</g></svg>
   <span><b>${sum||'—'}</b><small>已读取显卡</small></span></button>
   <div class="hm-keys">${keys.map(([t,n,c])=>`<div><i style="background:${c}"></i>${t}<b>${sum?n:'—'}</b></div>`).join('')}</div></div>
   <div class="hm-nodes">${eligible.map(h=>`<button data-uc="device:${h.id}">${icon('server',15)}<span class="cut">${esc(h.name)}</span><em>${h.gpuLoading?'读取中':h.gpuError?'检测失败':h.gpuTime?h.gpus.filter(unused).length+' / '+h.gpus.length+' 空闲':'待检测'}</em></button>`).join('')||(S.hosts.length===1?act('guide',icon('plus',15)+' 连接 SSH 服务器','btn'):empty('可在设置中选择监测的主机'))}</div>
   ${done.length<eligible.length?act('go:gpu','检测监控主机','btn ghost'):''}`
 }
 UC.pages.home=root=>{
  const h=selected()||host(S.host),p=paths(h);
  const fronts=[...p,...S.projects.filter(x=>x.host!==h.id&&visible(x))].slice(0,3);
  root.innerHTML=`<main class="hm lv-home"><section class="hm-hero"><div class="hm-hello">${art||(art=tide())}<div class="hm-greeting">
  <h1>${selected()?esc(h.name):'欢迎回来，'+esc(S.account)}</h1><p>${selected()?(h.local?'本机':h.online?'SSH 已连接':'待连接'):(S.hosts.length-1)+' 台 SSH 设备'} · ${S.sessions.filter(visible).length} 条会话 · ${S.projects.filter(visible).length} 个项目</p>
  <div class="hm-actions">${act('new',icon('plus')+' 新建会话','btn primary')}${act('shell:'+h.id,icon('square-terminal')+' 打开终端')}</div></div></div><section id="activity" aria-label="工作活跃度"></section></section>
  <div class="hm-grid"><div class="hm-left"><section class="card hm-sessions">${title('最近会话','chat')}<div class="hm-list">${recents()}</div></section>
  <section class="hm-projects">${title('常用项目','projects')}<div class="hm-cards">${!fronts.length?empty('暂无项目。打开终端，或从 VS Code 最近使用的目录开始。'):fronts.map((p,i)=>`<button class="card" data-uc="dir:${p.id}" title="${esc(p.dir)}">${folder(i)}<b class="cut">${esc(p.name)}</b>${icon('arrow-up-right',15)}<small>${icon(host(p.host).local?'laptop':'server',13)}<span class="cut">${esc(host(p.host).name)}</span></small></button>`).join('')}</div></section></div>
  <div class="hm-right"><section class="hm-gpu card lv-summary">${resources()}</section><section class="card lv-host"><div class="uc-hflex"><h3>当前设备</h3>${info(h)}</div>
  <b class="cut">${esc(h.name)}</b><p class="uc-hint">${esc(h.problem||(h.check?'正在读取会话索引…':h.info?agents.filter(a=>h.info.paths[a]).map(UC.name).join(' · ')||'未检测到 AI 引擎':'选择设备后可检测 CLI 和会话'))}</p>
  <div class="uc-flex">${act('device:'+h.id,'设备详情')}${S.compat&&!h.local?act('room:'+h.id,'进入工作区','btn primary'):act('shell:'+h.id,'打开终端','btn primary')}</div></section></div></div></main>`;
  UC.activity.bind(root.querySelector('#activity'))
 };
 function refreshTable(){
  const list=document.querySelector('#lv-list');
  if(!list)return;
  const chats=S.page==='chat',filter=document.getElementById('lv-filter').value.toLowerCase(),target=document.getElementById('lv-target').value;
  const data=(chats?S.sessions:S.projects).filter(p=>(!target||p.host===target)&&[p.title,p.name,p.dir,p.cwd,p.id,p.group,p.agent,host(p.host)?.name].join(' ').toLowerCase().includes(filter));
  document.getElementById('lv-total').textContent=data.length+' 条';
  list.innerHTML=data.map(x=>chats?row(x):`<button class="uc-row" data-uc="dir:${x.id}">${icon('folder',19)}<span class="cut"><b>${esc(x.name)}</b><small class="cut">${esc(host(x.host).name)} · ${esc(x.dir)}</small></span><span class="pill" style="margin-left:auto">${x.source}</span>${icon('chevron-right',14)}</button>`).join('')||empty('没有匹配项，可在左侧选择主机连接并检测。')
 }
 function table(root){
  const chats=S.page==='chat';
  root.innerHTML=`<section class="lv-page"><div class="uc-hflex"><h1 class="page-title">${chats?'AI 会话':'项目目录'}</h1>${act('new',icon('plus')+'新建会话','btn primary')}</div><p class="subtitle">${chats?'选择会话可在原设备和原目录继续工作，远程历史需先连接设备并检测。':'从 VS Code 和会话历史读取。选择目录可在原主机上打开。'}</p>
  <div class="lv-filters"><select class="field" id="lv-target"><option value="">全部设备</option>${S.hosts.map(h=>option(h.id,h.name)).join('')}</select><input id="lv-filter" class="field" placeholder="搜索项目、路径或会话 ID"><span id="lv-total"></span>${act('sync','重新检测')}</div><section class="card" id="lv-list"></section></section>`;
  const f=document.getElementById('lv-target');
  f.onchange=refreshTable;document.getElementById('lv-filter').oninput=refreshTable;
  refreshTable();
  if(chats)for(const r of UC.rooms.values())syncManaged(r.h).then(refreshTable).catch(report)
 }
 UC.pages.chat=UC.pages.projects=table;
 A.sync=async(_,btn)=>{
  const h=host(document.getElementById('lv-target').value||S.host);
  btn.disabled=true;btn.textContent='检测中…';
  try{await Promise.all([inspect(h,true),syncManaged(h)]);refreshTable();toast('已更新 '+h.name)}finally{btn.disabled=false;btn.textContent='重新检测'}
 };
 async function loadRoom(h,cmd){
  const m=modal('连接图形会话',`<p class="muted">正在检查 ${esc(h.name)} 的 SSH 和运行环境…</p>`,420);
  try{const info=await inspect(h);if(!m.isConnected||document.getElementById('mask').hidden)return;
   if(!info.python||info.os!=='Linux')throw Error('此设备不支持图形会话，请使用交互终端。');
   await workspace(h,cmd)
  }catch(e){if(m.isConnected)m.innerHTML=`<p class="muted">${esc(e.message)}</p><div class="uc-footer">${act('device:'+h.id,'设备详情')}${act('shell:'+h.id,'打开终端')}</div>`}
 }
 A.room=id=>loadRoom(host(id));
 A.resume=id=>{
  const s=findSession(id);if(!s)return;const h=host(s.host);
  if(S.compat&&s.managed&&!h.local)return loadRoom(h,{action:'attach',id:s.id,cwd:s.cwd,agent:s.agent});
  const m=modal('续接会话',`<h3>${esc(s.title)}</h3><p class="subtitle">${esc(h.name)} · ${esc(s.cwd)}</p><p class="uc-hint" style="margin-top:14px">请确认没有其他客户端正在写入同一会话。打开后不会自动发送消息。</p>
   <div class="uc-footer"><button class="btn" id="lv-continue">终端续接</button>${!S.compat||h.local?'':'<button class="btn primary" id="lv-graph">图形接入</button>'}</div>`);
  m.querySelector('#lv-continue').onclick=()=>launch(h,s.cwd,s.agent,s.id,m);
  if(S.compat&&!h.local)m.querySelector('#lv-graph').onclick=()=>loadRoom(h,{action:'attach',id:s.id,cwd:s.cwd,agent:s.agent})
 };
 async function launch(h,cwd,agent,id,m,gpu){
  if(m.dataset.busy)return;m.dataset.busy='1';const btn=m.querySelector('button[type=submit],#lv-continue');
  if(btn){btn.disabled=true;btn.textContent='连接中…'}
  try{
   if(agent!=='Shell')await inspect(h);
   if(!m.isConnected||document.getElementById('mask').hidden)return;
   const meta=await rpc(agent==='Shell'?'shell':'launch',{alias:h.alias,cwd,agent,id,gpu});
   S.host=h.id;h.online=true;UC.openTerm(meta)
  }catch(e){report(e)}finally{delete m.dataset.busy;if(btn){btn.disabled=false;btn.textContent='打开终端'}}
 }
 A.shell=id=>UC.newChat({host:id,mode:'terminal',agent:'Shell'});
 A.dir=id=>{const p=project(id);if(p)UC.newChat({host:p.host,project:p.id})};
 UC.newChat=(opts={})=>{
  let h=host(opts.host||S.host)||host('local'),agent=opts.agent||'Codex';
  const m=modal('新建会话',`<form class="uc-form">
   <div class="uc-form-pair">${select('target','运行位置',S.hosts.map(x=>option(x.id,x.name,h===x)).join(''))}${select('mode','打开方式','')}</div>
   <label>工作目录<input class="field" required name="cwd" list="lv-folders" placeholder="~/ 或绝对路径"><datalist id="lv-folders"></datalist></label>
   <div><b>AI 引擎</b><div class="ctl-agents"></div></div>
   <div id="lv-gpu"></div><p class="uc-hint" id="lv-tip"></p><div class="uc-footer"><button class="btn ghost" type="button" id="lv-cancel">取消</button><button class="btn primary" type="submit">继续</button></div>
  </form>`,540);
  const f=m.querySelector('form'),x=f.elements;
  const draw=()=>{
   const graph=x.mode.value==='graph';
   if(graph&&agent==='Shell')agent='Codex';
   const list=graph?agents:[...agents,'Shell'];
   const picker=m.querySelector('.ctl-agents');picker.style.gridTemplateColumns=graph?'1fr 1.15fr 1fr':'1fr 1.3fr .9fr .92fr';
   picker.innerHTML=list.map(a=>`<button type="button" class="${agent===a?'on':''}" data-agent="${a}">${a==='Shell'?icon('terminal'):badge(UC.name(a),23)}${UC.name(a)}</button>`).join('');
   picker.querySelectorAll('button').forEach(b=>b.onclick=()=>{agent=b.dataset.agent;draw()});
   m.querySelector('#lv-tip').textContent=graph?'下一步将在远程图形工作区选择模型并确认首条消息。':'打开真实终端。命令将由所选主机执行。';
   f.querySelector('[type=submit]').textContent=graph?'进入图形会话':'打开终端'
  };
  function target(){
   h=host(x.target.value);const dirs=paths(h);
   const can=S.compat&&!h.local&&opts.gpu==null;
   x.mode.innerHTML=(can?option('graph','图形会话',opts.mode!=='terminal'):'')+option('terminal','交互终端',!can||opts.mode==='terminal');
   x.cwd.value=opts.cwd&&opts.host===h.id?opts.cwd:((dirs.find(p=>p.id===opts.project)||dirs[0])?.dir||'~/');
   m.querySelector('datalist').innerHTML=dirs.map(p=>option(p.dir,p.name)).join('');
   m.querySelector('#lv-gpu').innerHTML=opts.gpu!=null&&opts.host===h.id?`<p class="pill">CUDA_VISIBLE_DEVICES=${+opts.gpu}</p><p class="uc-hint">仅为此终端设置设备可见性，不会锁卡或启动实验。</p>`:'';
   draw()
  }
  target();x.target.onchange=target;x.mode.onchange=draw;m.querySelector('#lv-cancel').onclick=closeModal;
  f.onsubmit=e=>{
   e.preventDefault();const cwd=x.cwd.value.trim();
   if(!/^(~\/|\/)/.test(cwd))return toast('目录应从 ~/ 或 / 开始。');
   if(x.mode.value==='graph')return loadRoom(h,{action:'create',cwd,agent});
   launch(h,cwd,agent,'',m,h.id===opts.host?opts.gpu:null)
  }
 };

 async function visibility(alias,excluded,button){
  button.disabled=true;
  try{
   await rpc('preferences',{alias,excluded});
   await load(false);
   toast(excluded?'已从本应用移除设备':'已恢复设备')
  }catch(e){report(e)}finally{button.disabled=false}
 }
 A.removeDevice=id=>{
  const h=host(id);
  if(!h||h.local)return;
  if(UC.rooms.has('w-'+h.id)||UC.hasTerminal(h.alias)){
   return toast('此设备还有打开的工作区或终端，请保存工作并在重启应用后移除。')
  }
  const panel=modal('从设备列表移除？',`<p>${esc(h.name)}</p>
   <p class="subtitle">从本应用的设备、项目、会话和 GPU 列表移除，保留 SSH 配置、钥匙串和文件。可在「设置」中恢复。</p>
   <div class="uc-footer"><button class="btn" data-cancel>取消</button><button class="btn primary" data-confirm>移除设备</button></div>`,420);
  panel.querySelector('[data-cancel]').onclick=closeModal;
  panel.querySelector('[data-confirm]').onclick=e=>visibility(h.alias,true,e.currentTarget)
 };
 A.restoreDevices=()=>{
  const panel=modal('已移除的设备',S.removed.map(alias=>`<button class="uc-row"><span class="cut">${esc(alias)}</span><span style="margin-left:auto;color:var(--blue)">恢复</span></button>`).join(''),430);
  panel.querySelectorAll('button').forEach((b,i)=>b.onclick=()=>visibility(S.removed[i],false,b))
 };
 A.device=id=>{
  const h=host(id);if(!h)return;
  const m=modal(h.name,`<div class="uc-hflex">${info(h)}<span class="uc-hint">${h.saved?'已保存登录方式 · ':''}${esc(h.user)}</span></div>
  <p class="subtitle">${paths(h).length} 个目录 · ${S.sessions.filter(x=>x.host===h.id).length} 条已读取会话</p>
  <div class="lv-engines">${agents.map(a=>`<div>${badge(UC.name(a),27)} ${UC.name(a)}<span>${h.info?h.info.paths[a]?'已安装':'未检测到':'待检测'}</span></div>`).join('')}</div>
  <div class="uc-hint" id="lv-error">${esc(h.problem||'')}</div>
  ${h.local?'':`<label class="uc-flex" style="font-size:13px;margin:10px 0"><input type="checkbox" ${h.monitor?'checked':''}>纳入 GPU 监测</label><div class="uc-hflex">${S.compat?`<button class="btn" data-do="keychain">${h.saved?'管理钥匙串':'记住密码'}</button>`:act('guide','连接指南')}<button class="btn" data-do="login">系统终端登录</button><button class="btn" data-do="detect">连接并检测</button></div>`}
  <div class="uc-footer">${h.local?'':act('removeDevice:'+id,'移除设备','btn ghost')}${act('shell:'+id,'交互终端')}${S.compat&&!h.local?act('room:'+id,'图形工作区'):''}<button class="btn primary" data-do="open">新建会话</button></div>`);
  m.querySelectorAll('[data-do]').forEach(b=>b.onclick=async()=>{
   const op=b.dataset.do;S.host=id;status();rail();
   if(op==='open')return UC.newChat({host:id});
   const target=m.querySelector('#lv-error');target.textContent='正在处理…';b.disabled=true;
   try{
    if(op==='keychain'){const r=await rpc(op,{alias:h.alias});if(!r.cancelled)h.saved=r.saved}
    if(op==='login'){const r=await rpc(op,{alias:h.alias});if(!r.ready){target.textContent='请完成系统终端登录，再点「连接并检测」。';return}}
    if(op!=='keychain'||h.saved){
     await inspect(h,true);
     if(h.monitor)UC.fetchGPU(h).then(()=>goIfQuiet('gpu'))
    }
    if(m.isConnected&&!document.getElementById('mask').hidden){A.device(id);toast('设备信息已更新')}
   }catch(e){target.textContent=e.message}finally{b.disabled=false}
  });
  const box=m.querySelector('input');if(box)box.onchange=async()=>{
   try{await rpc('preferences',{alias:h.alias,monitor:box.checked});h.monitor=box.checked;h.gpus=[];h.gpuTime=0;status();if(S.page==='gpu'||S.page==='home')go(S.page);toast('已更新监测范围')}catch(e){box.checked=h.monitor;report(e)}
  }
 };
 A.search=()=>{
  const m=modal('搜索工作区','<div class="ctl-search"><label><input autofocus placeholder="输入项目、会话、主机名称或路径"></label><div class="ctl-results"></div></div>',575);
  const field=m.querySelector('input'),list=m.querySelector('.ctl-results');
  const all=[...S.hosts.map(h=>['device:'+h.id,h.name,'设备']),...S.projects.map(p=>['dir:'+p.id,p.name,host(p.host).name+' · '+p.dir]),...S.sessions.map(s=>['resume:'+s.key,s.title,host(s.host).name+' · '+UC.name(s.agent)])];
  field.oninput=()=>{const q=field.value.toLowerCase();list.innerHTML=all.filter(row=>row.join(' ').toLowerCase().includes(q)).map(([action,title,meta])=>act(action,`<span class="cut">${esc(title)}</span><span class="cut">${esc(meta)}</span>`,'uc-row')).join('')||empty('没有匹配结果')};
  field.onkeydown=e=>{if(!e.isComposing&&e.key==='Enter'){e.preventDefault();list.querySelector('button')?.click()}};field.oninput()
 };
 A.about=()=>modal('关于 Unify Coding',`<div class="ctl-about">${UC.logo}<h2>Unify Coding 1.1.1</h2>
   <p>本机与 SSH 工作区 · ${S.compat?'兼容模式':'独立模式'}</p>
   <p class="uc-hint">${S.compat?'已启用这台 Mac 的 AgentDeck 兼容组件。请勿在两个应用中同时操作同一会话。':'会话在所选设备的 CLI 中运行，沿用该设备的登录与模型设置。'}</p>
   <p class="uc-hint">© 2026 Unify Coding contributors · MIT</p></div>`);
 A.guide=()=>modal('连接 SSH 服务器',`<section class="lv-guide">
  <p>1. 在 Mac 的 <code>~/.ssh/config</code> 中添加主机。把示例地址和用户名替换为自己的信息。</p>
  <pre>Host gpu-lab
    HostName gpu.example.org
    User researcher</pre>
  <p>2. 在系统终端运行 <code>ssh gpu-lab</code>。首次登录请向管理员核对主机指纹，确认后登录，再输入 <code>exit</code> 退出。</p>
  <p>3. 刷新设备列表，选择主机，点「连接并检测」。需要密码时先点「系统终端登录」，完成后再检测。</p>
  <div class="uc-footer"><button class="btn primary" id="guide-reload">刷新设备列表</button></div></section>`,520).querySelector('#guide-reload').onclick=()=>{closeModal();A.reload().catch(report)};

 UC.pages.settings=root=>{
  root.innerHTML=`<section class="ctl-settings"><h1 class="page-title">设置</h1><section class="card"><div class="uc-hflex"><h2>外观</h2>${act('appearance',icon('sliders-horizontal')+' 外观与布局')}</div><div class="ctl-themes">${[['light','浅色'],['dark','深色'],['auto','跟随系统']].map(([mode,t])=>`<button class="${mode===S.theme?'on':''}" data-mode="${mode}"><div class="ctl-demo ${mode}"><div></div><div></div><div></div></div><span class="uc-flex">${t}</span></button>`).join('')}</div></section>
   <section class="card"><div class="uc-hflex"><h2>设备与登录</h2>${act('guide','连接指南')}</div><p class="subtitle">选择主机可登录 SSH、检测引擎或设置 GPU 监测。</p>
   <label class="uc-hflex" style="margin:16px 0">启动时选择<select class="field" style="width:55%" id="lv-default">${S.hosts.map(h=>option(h.id,h.name,h.id===S.default)).join('')}</select></label>
   ${S.hosts.map(h=>act('device:'+h.id,`${icon(h.local?'laptop':'server')}${esc(h.name)}<span style="margin-left:auto" class="muted">${h.local?'本机':h.monitor?'监测 GPU':'未监测'} · ${h.saved?'钥匙串':h.local?'本机凭据':'SSH'}</span>${icon('chevron-right')}`,'uc-row')).join('')}
   ${S.removed?.length?act('restoreDevices','已移除的设备（'+S.removed.length+'）','btn ghost'):''}
   </section>${act('about','关于 Unify Coding')}</section>`;
  const initial=root.querySelector('#lv-default');
  initial.onchange=async()=>{
   const next=initial.value;initial.disabled=true;
   try{await rpc('preferences',{default:next});S.default=next;toast('已更新默认设备')}
   catch(e){initial.value=S.default;report(e)}finally{initial.disabled=false}
  };
  root.querySelectorAll('[data-mode]').forEach(b=>b.onclick=()=>UC.appearance(b.dataset.mode))
 };
})();
