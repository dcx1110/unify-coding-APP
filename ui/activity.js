// Only daily aggregates are kept, in memory, for the lifetime of this window.
(()=>{
 const {S,host,esc,icon,badge,rpc,modal,closeModal,actions:A}=UC;
 const engines=['Codex','Claude','AGY'], periods={90:'近 90 天',180:'近 180 天',365:'过去一年'};
 const dayKey=d=>[d.getFullYear(),String(d.getMonth()+1).padStart(2,'0'),String(d.getDate()).padStart(2,'0')].join('-');
 const level=n=>!n?0:n<5?1:n<10?2:n<19?3:4;
 const cache=new Map(), queue=[];
 let period=365,engine='',scope='',running=0,renderTimer;
 const selected=()=>scope===S.host?host(scope):undefined;
 const hosts=()=>selected()?[selected()]:S.hosts;
 const visible=item=>!selected()||item.host===scope;
 UC.homeScope=()=>({label:selected()?.name||'全部设备',action:'activityHosts'});
 function choose(title,items,current,select){
  const panel=modal(title,items.map(([id,label,glyph])=>`<button class="uc-row ac-choice" aria-pressed="${id===current}">${glyph||''}<span class="cut">${esc(label)}</span>${id===current?icon('check',17):''}</button>`).join(''),390);
  panel.querySelectorAll('button').forEach((btn,i)=>btn.onclick=()=>{closeModal();select(items[i][0])});
 }
 A.activityHosts=()=>choose('选择设备',[['','全部设备',icon('layers-3')],...S.hosts.map(h=>[h.id,h.name,icon(h.local?'laptop':'server')])],scope,id=>{
  scope=id;if(id)S.host=id;
  UC.go('home')
 });
 A.activityEngine=()=>choose('按工具筛选',[['','全部工具'],...engines.map(a=>[a,UC.name(a),badge(UC.name(a),23)])],engine,id=>{engine=id;paint()});
 A.activityPeriod=()=>choose('选择时间范围',[365,180,90].map(n=>[n,periods[n]]),period,n=>{period=n;paint()});

 // Never create an SSH connection to populate the calendar. Standalone hosts
 // are eligible only after inspection. The adapter reads its local cache.
 function load(h,force=false){
  if(!h.local&&!S.compat&&(!h.online||!h.info?.python))return;
  const now=Date.now(),prev=cache.get(h.id);
  if(prev?.busy||(!force&&prev?.day===dayKey(new Date())&&now-prev.at<60000))return;
  const entry={...prev,busy:true,failed:false};
  cache.set(h.id,entry);
  queue.push({h,entry});
  pump()
 }
 function pump(){
  while(queue.length&&running<2){
   const {h,entry}=queue.shift();
   if(cache.get(h.id)!==entry)continue;
   running++;
   rpc('activity',{alias:h.alias}).then(data=>{
    if(!Array.isArray(data.rows))throw Error();
    entry.rows=data.rows;entry.partial=!!data.partial
   }).catch(()=>{entry.failed=true}).finally(()=>{
    running--;entry.busy=false;entry.at=Date.now();entry.day=dayKey(new Date());
    pump();schedule()
   })
  }
 }
 function schedule(){
  clearTimeout(renderTimer);renderTimer=setTimeout(paint,80)
 }
 function refresh(force=false){
  for(const id of cache.keys())if(!host(id))cache.delete(id);
  if(!selected())scope='';
  for(const h of hosts())load(h,force);
  paint()
 }
 function summary(){
  const end=new Date();end.setHours(12,0,0,0);
  const days=new Map();
  for(let i=1-period;i<=0;i++){
   const d=new Date(end);d.setDate(d.getDate()+i);
   days.set(dayKey(d),{d,n:0,items:[]})
  }
  let total=0,busy=false,partial=false,failed=false,available=false;
  for(const h of hosts()){
   const data=cache.get(h.id);
   if(!data){partial=true;continue}
   busy||=data.busy;failed||=data.failed;partial||=data.partial||data.failed;
   if(!data.rows)continue;
   available=true;
   for(const item of data.rows){
    const day=days.get(item.date);
    if(!day||engine&&item.agent!==engine)continue;
    day.items.push({...item,h});day.n+=item.count;total+=item.count
   }
  }
  return {days:[...days.values()],total,busy,partial,failed,available}
 }
 const tooltip=document.createElement('div');
 tooltip.className='ac-tooltip';tooltip.hidden=true;document.body.appendChild(tooltip);
 const hide=()=>{tooltip.hidden=true};
 window.addEventListener('resize',hide);
 document.addEventListener('scroll',hide,true);
 document.addEventListener('click',hide,true);
 function paint(){
  const el=document.getElementById('activity');
  if(!el)return;
  const {days,total,busy,partial,failed,available}=summary();
  const count=days.filter(x=>x.n>0).length,offset=(days[0].d.getDay()+6)%7,cols=Math.ceil((offset+period)/7);
  let previous=-4;
  const months=days.map(({d},i)=>{
   const c=Math.floor((i+offset)/7)+1;
   if((d.getDate()!==1&&i!==0)||(!i&&d.getDate()>15)||c-previous<3||c>=cols)return '';
   previous=c;return `<span style="grid-column:${c}">${d.getMonth()+1} 月</span>`
  }).join('');
  const cells=days.map(({d,n},i)=>`<button class="ac-day ac-${level(n)}" aria-label="${dayKey(d)} · ${n?n+' 条消息':'暂无记录'}" data-uc="activityDay:${i}" tabindex="${i===period-1?0:-1}" style="grid-row:${(i+offset)%7+1};grid-column:${Math.floor((i+offset)/7)+1}"></button>`).join('');
  const note=busy?'正在更新':failed?'部分读取失败':!available?'未同步':!count?'暂无记录':partial?'部分记录':'';
  const calendar=el.querySelector('.ac-calendar'),left=calendar?.scrollLeft;
  const focus=el.contains(document.activeElement)?document.activeElement.dataset.uc:null;
  hide();
  el.innerHTML=`<div class="uc-hflex ac-header">
   <div class="ac-total"><strong>${available?total.toLocaleString('en-US'):'—'}</strong> 条消息<span>活跃 ${available?count:'—'} 天</span></div>
   <div class="uc-flex"><button data-uc="activityEngine" class="uc-flex">${UC.name(engine)||'全部工具'}${icon('chevron-down',13)}</button><button data-uc="activityPeriod" class="uc-flex">${periods[period]}${icon('chevron-down',13)}</button></div>
  </div>
  <div class="ac-body"><div class="ac-labels">${['一','','三','','五','','日'].map(x=>`<span>${x}</span>`).join('')}</div>
  <div class="ac-calendar" style="--cols:${cols}"><div class="ac-grid ac-months">${months}</div><div class="ac-grid ac-days">${cells}</div></div></div>
  <div class="uc-hflex ac-footer">
   <button class="uc-flex" data-uc="activityHelp">${icon('circle-help',13)}工作活跃度${note?' · '+note:''}</button>
   <span class="uc-flex">少 ${[0,1,2,3,4].map(i=>`<i class="ac-${i}"></i>`).join('')} 多</span>
  </div>`;
  const next=el.querySelector('.ac-calendar');
  next.scrollLeft=left??next.scrollWidth;
  if(focus){
   const active=el.querySelector('[data-uc="'+focus+'"]');
   if(active?.matches('.ac-day'))tabStop(el,active);
   active?.focus({preventScroll:true})
  }
 }
 function tabStop(el,btn){
  el.querySelector('.ac-day[tabindex="0"]').tabIndex=-1;
  btn.tabIndex=0
 }
 function bind(el){
  function show(e){
   const t=e.target;
   if(!t.matches('.ac-day'))return hide();
   tooltip.textContent=t.getAttribute('aria-label');tooltip.hidden=false;
   const box=t.getBoundingClientRect();
   tooltip.style.left=Math.max(10,Math.min(innerWidth-10-tooltip.offsetWidth,box.x+(box.width-tooltip.offsetWidth)/2))+'px';
   tooltip.style.top=(box.top<50?box.bottom+6:box.top-tooltip.offsetHeight-7)+'px'
  }
  el.onpointerover=el.onfocusin=show;
  el.onpointerleave=el.onfocusout=hide;
  el.onkeydown=e=>{
   const delta={ArrowLeft:-7,ArrowRight:7,ArrowUp:-1,ArrowDown:1}[e.key];
   if(!delta||!e.target.matches('.ac-day'))return;
   e.preventDefault();
   const btn=el.querySelectorAll('.ac-day')[Number(e.target.dataset.uc.split(':')[1])+delta];
   if(btn){tabStop(el,btn);btn.focus()}
  };
  refresh()
 }
 A.activityDay=id=>{
  const i=Number(id),day=summary().days[i];
  if(!day)return;
  const {d,n,items}=day;
  const rows=items.sort((a,b)=>b.count-a.count);
  const title=`${d.getFullYear()} 年 ${d.getMonth()+1} 月 ${d.getDate()} 日 · 周${'日一二三四五六'[d.getDay()]}`;
  const panel=modal(title,`<div class="ac-detail"><span>已记录的主动发送</span><div><b>${n}</b> 条消息</div></div>
   ${rows.map(({agent,cwd,h,count},index)=>{
    const p=S.projects.find(p=>p.host===h.id&&p.dir===cwd);
    return `<button class="uc-row ac-project" data-index="${index}" title="${esc(cwd)}">${badge(UC.name(agent),32)}<span class="cut">${esc(p?.name||cwd.split('/').filter(Boolean).at(-1)||cwd)}<small class="cut">${UC.name(agent)} · ${esc(h.name)}</small></span><b>${count} 条</b>${icon('chevron-right',14)}</button>`
   }).join('')||'<p class="subtitle">当前范围内，当天没有可用的消息记录。</p>'}
   <div class="uc-footer"><button class="btn" data-uc="activityDay:${i-1}" ${i===0?'disabled':''}>${icon('chevron-left',14)}前一天</button><button class="btn" data-uc="activityDay:${i+1}" ${i===period-1?'disabled':''}>后一天${icon('chevron-right',14)}</button></div>`);
  panel.querySelectorAll('[data-index]').forEach(btn=>btn.onclick=()=>{
   const item=rows[+btn.dataset.index];
   UC.newChat({host:item.h.id,cwd:item.cwd,agent:item.agent})
  })
 };
 A.activityHelp=()=>{
  const panel=modal('工作活跃度',`<div class="ac-help">
   <p>按 Mac 本地日期统计所选设备与工具中可识别的用户消息。每格一天，点击可查看项目和工具。消息数不代表工时或产出。</p>
   <p>本机读取 CLI 历史。${S.compat?'远程仅读取已同步到本机的图形会话缓存。':'远程设备需先「连接并检测」，仅在已连接且有 Python 3 时读取统计。'}历史裁剪、权限、工具格式或读取上限可能导致统计不完整。</p>
   ${['无记录','1 – 4 条','5 – 9 条','10 – 18 条','19 条及以上'].map((v,i)=>`<div class="uc-flex"><i class="ac-${i}"></i>${v}</div>`).join('')}
   <div class="ac-source">${hosts().map(h=>{
    const item=cache.get(h.id);
    const state=item?.busy?'正在读取':!item?'未同步':item.failed?'读取失败':item.partial?'部分记录':'已读取';
    return `<div class="uc-hflex"><span class="cut">${esc(h.name)}</span><span>${state}</span></div>`
   }).join('')}</div></div><div class="uc-footer"><button class="btn primary">${icon('refresh-cw')}刷新活跃度</button></div>`);
  panel.querySelector('button').onclick=()=>{closeModal();refresh(true)}
 };
 document.addEventListener('visibilitychange',()=>{if(!document.hidden&&S.page==='home')refresh()});
 let today=dayKey(new Date());
 setInterval(()=>{
  const next=dayKey(new Date());
  if(next!==today&&!document.hidden&&S.page==='home'&&document.getElementById('mask').hidden){
   today=next;refresh()
  }
 },60000);
 UC.activity={selected,visible,refresh,bind,inspected(h){if(S.page==='home'&&!S.compat&&!h.local)load(h,true)}}
})();
