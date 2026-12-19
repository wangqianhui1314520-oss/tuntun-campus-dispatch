/* Corporate operator console. Order/credit decisions stay in the original reviewed forms. */
(() => {
'use strict';
const {icon,esc}=TT, $=q=>document.querySelector(q);
const editions={all:'校园互助',11:'顺路带饭',12:'授权守护',13:'担保结算',14:'互评信用',15:'智能派单',16:'豚豚日记'};
const status={open:'待接单',claimed:'待确认',agreed:'待取件',picked:'配送中',arrived:'已送达',received:'待放款',settled:'已结算',cancelled:'已撤单',expired:'已超时',disputed:'争议中',refunded:'已退款'};
const offers={waiting:'等待回应',screened:'预审未通过',elapsed:'本轮超时',stopped:'停止邀请',declined:'未达成',proposed:'已申请'};
const date=t=>new Date(t*1000).toLocaleString('zh-CN',{timeZone:'Asia/Shanghai',month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hourCycle:'h23'});
const empty=t=>`<p class="en-empty">${esc(t)}</p>`;
const badge=o=>`<b class="en-badge en-${esc(o.status)}">${esc(status[o.status]||o.status)}</b>`;
const jump=(href,t)=>`<a class="en-jump" href="#${href}">${t}${icon('arrow-up-right',15)}</a>`;
const heading=(label,right='')=>`<div class="en-line"><h2>${label}</h2>${right}</div>`;
const metric=(ic,name,value)=>`<div class="en-metric"><div><span>${name}</span><strong>${esc(value)}</strong></div><i>${icon(ic,22)}</i></div>`;
const stats=rows=>`<div class="en-metrics">${rows.map(row=>metric(...row)).join('')}</div>`;
const row=(link,ic,label,detail,value='')=>`<a class="en-action" href="#${link}"><i>${icon(ic,19)}</i><div><b>${esc(label)}</b><small>${esc(detail)}</small></div><span>${esc(value)}</span>${icon('chevron-right',16)}</a>`;
const marker=t=>`<span class="en-tag">${esc(t)}</span>`;
let actor='',query='',filter='',page=0,probe='',pending=false;
function trend(title,days,unit){
 const max=Math.max(1,...days.map(d=>d.count)),total=days.reduce((n,d)=>n+d.count,0);
 return `<section class="en-panel en-trend">${heading(title,marker('共 '+total+' '+unit))}
  <div class="en-bars">${days.map(d=>`<div><b>${d.count}</b><i style="height:${Math.max(3,111*d.count/max)}px"></i><small>${esc(d.date.slice(5))}</small></div>`).join('')}</div></section>`;
}
function overview(s){
 const a=s.escrow?.audit, e=s.enterprise, p=e.privacy;
 const q=s.credit?.queue.filter(t=>!t.result)||[],count=s.ops?.counts.disputed||0;
 const metrics=a?
  [['receipt-text','互助订单',s.escrow.orders.length],['users-round','注册用户',e.users],['wallet','担保冻结 · 积分',a.frozen],['coins','累计放款 · 积分',s.ops.volume]]:
  [['users-round','注册用户',e.users],['message-circle','访客来信',p.requests],['shield-check','授权卡总数',p.cards],['clock','等待本人确认',p.pending]];
 const actions=(a?row('escrow/admin','scale','担保仲裁','争议订单与履约核对',count+' 笔'):'')+
  (s.credit?row('credit/admin','shield-alert','信用复核','异常互评与申诉',q.length+' 笔'):'')+
  (a?row('escrow/admin','wallet','积分对账','账差 '+a.difference+' 积分',a.ok?'平衡':'待核对'):'')+
  (p&&!a?row('ops/privacy','shield-check','授权统计','按类型与处理结果汇总',p.cards+' 项'):'')+
  (!a||!s.credit?row('ops/knowledge','book-open','校园知识库','管理对外服务说明',e.knowledge.length+' 条'):'')+
  (!a?row('ops/models','sparkles','AI 服务','测试连接与查看调用统计'):'');
 return stats(metrics)+`<div class="en-pair">
  ${trend(a?'近七日发单量':'近七日访客来信',a?s.ops.days:p.days,a?'单':'条')}
  <section class="en-panel">${heading('运营处理')+actions}</section>
 </div>`+(a?`<section class="en-panel">${heading('最近更新的订单',jump('ops/orders','全部订单'))+table(s.escrow.orders.slice(0,5))}</section>`:guardSummary(p));
}
function table(list){
 if(!list.length)return empty('暂无符合条件的订单');
 return `<div class="en-table">
  <div class="en-tablehead"><span>订单信息</span><span>取件 / 交接</span><span>发单 / 接单</span><span>截止时间</span><span>积分</span><span>状态</span><span></span></div>
  ${list.map(o=>`<div class="en-order">
    <div><strong>${esc(o.title)}</strong><small>${esc(o.id)}</small></div>
    <div class="en-route"><span>${esc(o.pickup)}</span><span>${esc(o.dropoff)}</span></div>
    <div>${esc(o.ownerName)}<small>${esc(o.helperName||'待接单')}</small></div>
    <div>${date(o.deadline)}</div><div class="en-points">${o.points}</div>
    <div>${badge(o)}</div><a class="en-jump" href="#ops/orders/${esc(o.id)}" aria-label="查看 ${esc(o.title)} 详情">详情 ${icon('chevron-right',15)}</a>
  </div>`).join('')}</div>`;
}
function results(s){
 const term=query.trim().toLowerCase();
 const list=s.escrow.orders.filter(o=>(!filter||o.status===filter)&&(!term||
    [o.id,o.title,o.pickup,o.dropoff,o.ownerName,o.helperName].join(' ').toLowerCase().includes(term)));
 const size=10, pages=Math.max(1,Math.ceil(list.length/size));
 page=Math.max(0,Math.min(page,pages-1));
 return table(list.slice(page*size,(page+1)*size))+`<div class="en-pages"><span>共 ${list.length} 单</span>
  <button data-en-page="-1" ${page?'':'disabled'} aria-label="上一页">${icon('chevron-left')}</button>
  ${page+1} / ${pages}
  <button data-en-page="1" ${page<pages-1?'':'disabled'} aria-label="下一页">${icon('chevron-right')}</button></div>`;
}
function orders(s){
 return `<section class="en-panel">
   <div class="en-filter"><label>${icon('search',18)}<input type="search" aria-label="搜索订单" id="en-query" value="${esc(query)}" placeholder="搜索单号、内容、昵称或地点" maxlength="80"></label>
    <select aria-label="订单状态" id="en-status"><option value="">全部状态</option>${Object.entries(status).map(([k,v])=>`<option value="${k}" ${filter===k?'selected':''}>${v}</option>`).join('')}</select>
    <button type="button" data-en-reset>重置</button>${jump('escrow/admin','仲裁与对账')}</div>
   <div id="en-results">${results(s)}</div></section>`;
}
function detail(s,id){
 const o=s.escrow.orders.find(t=>t.id===id),back=`<a href="#ops/orders" class="en-back">${icon('arrow-left',16)} 返回订单</a>`;
 if(!o)return back+empty('订单不存在或已不在当前项目中。');
 const entries=s.enterprise.invites[id]||[];
 return back+`<section class="en-panel en-detail">
  <div class="en-line"><div><small>${esc(id)}</small><h2>${esc(o.title)} ${badge(o)}</h2></div>
   ${jump('escrow/'+esc(id),o.status==='disputed'?'前往仲裁':'查看履约详情')}</div>
  <dl>${[['发单人',o.ownerName],['接单人',o.helperName||'待接单'],['约定积分',o.points],['截止时间',date(o.deadline)],['取件点',o.pickup],['交接点',o.dropoff]].map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
  </section><div class="en-pair">
   <section class="en-panel">${heading('订单时间线',marker(o.events.length+' 条记录'))}
    <ol class="en-events">${o.events.map(r=>`<li><span>${date(r.at)}</span><b>${esc(r.label)}</b><small>${esc(r.actorName)}</small></li>`).join('')}</ol>
   </section><section class="en-panel">${heading('派单邀请',marker(entries.length+' 次'))}
   ${entries.length?entries.map((r,i)=>`<div class="en-offer"><span>第 ${r.wave} 轮</span><b>候选 ${i+1}</b><span>${esc(r.score)} 分</span><span>${esc(offers[r.state]||r.state)}</span></div>`).join(''):empty('这笔订单没有派单邀请记录')}
   <p class="en-note">仅展示轮次、匹配分和响应状态，不展示候选人的资料或私聊。</p></section></div>`;
}
function guardSummary(p){
 const kinds={pay:'支出',location:'位置',building:'楼栋',meet:'见面'};
 return `<section class="en-panel">${heading('授权分布',marker('共 '+p.cards+' 张授权卡'))}
  <div class="en-kind">${Object.entries(kinds).map(([k,label])=>`<div><span>${label}</span><b>${p.kinds[k]||0} 项</b><progress max="${Math.max(p.cards,1)}" value="${p.kinds[k]||0}"></progress></div>`).join('')}</div>
  <p class="en-note">${icon('lock-keyhole',15)} 仅统计操作数量，来信、答复、位置和档案内容均不展示。授权由本人逐项确认。</p></section>`;
}
function privacy(s){
 const p=s.enterprise.privacy;
 return stats([['clock','待本人确认',p.pending],['shield-check','已同意',p.approved],['ban','已拒绝',p.denied],['timer','已失效',p.expired]])+
  `<div class="en-pair">${trend('近七日访客来信',p.days,'条')+guardSummary(p)}</div>`;
}
function knowledge(s){
 const {knowledge:items,audit,cap}=s.enterprise;
 return `<div class="en-pair en-kb">
 <section class="en-panel">${heading('新增公开条目')}
  <p class="en-note">发布后，用户端 AI 可引用内容。仅填写公开的校园服务说明，不要包含个人信息、密钥或指令。</p>
  <form id="en-publish">
    <label>标题<input name="title" maxlength="36" placeholder="如：二食堂取餐窗口" required></label>
    <label>正文<textarea name="content" rows="4" maxlength="180" placeholder="填写经核实的说明，最多 180 字" required></textarea></label>
    <div class="en-line"><span class="en-note">${items.length>=cap?'已达上限，请先撤回旧条目。':'发布与撤回均会留存操作记录。'}</span>
     <button class="en-primary" type="submit" ${items.length>=cap?'disabled':''}>${icon('upload',16)} 确认发布</button></div>
  </form>
 </section>
 <section class="en-panel">${heading('校园知识库',marker('已发布 '+items.length+' / '+cap))}
  ${items.map(i=>`<article><div class="en-line"><h3>${esc(i.title)}</h3><button data-en-withdraw="${i.id}">撤回</button></div><p>${esc(i.content)}</p><small>发布于 ${date(i.published)}</small></article>`).join('')||empty('暂无公开条目。发布第一条校园服务说明后，它会显示在这里。')}
 </section></div>
 <section class="en-panel">${heading('操作日志',marker('最近 40 条'))}
 ${audit.map(r=>`<div class="en-audit"><small>${date(r.at)}</small><span>${esc(r.by)}</span><b>${r.op==='publish'?'发布':'撤回'}</b><span>#${r.id} · ${esc(r.title)}</span></div>`).join('')||empty('暂无操作记录')}</section>`;
}
function models(s){
 const m=s.enterprise.model;
 return stats([['activity','服务请求',m.calls],['circle-check','通过校验',m.success],['chart-pie','通过占比',m.calls?Math.round(m.success*100/m.calls)+'%':'—'],['book-open','公开知识条目',s.enterprise.knowledge.length]])+
 `<div class="en-pair"><section class="en-panel">${heading('DeepSeek 模型服务',marker(m.enabled?'密钥已配置':'待配置'))}
 <p class="en-note">当前模型：${esc(m.model)}。密钥由服务端管理，网页不保存也不显示密钥。</p>
 <div class="en-line en-test"><button class="en-primary" type="button" data-en-test ${pending?'disabled':''}>${icon('radio',17)} 测试连接</button>
 <output role="status" id="en-result">${esc(probe)}</output></div>
 <p class="en-note">测试仅发送「你好」，会产生一次模型请求。不会提交用户数据。</p></section>
 <section class="en-panel">${heading('调用说明')}
 <p class="en-note">统计本次服务进程启动以来的请求，包含测试和重试。通过校验表示结果符合指定格式，不代表用户已确认业务操作。重启服务后重新计数。</p>
 ${row('ops/knowledge','book-open','校园知识库','发布或撤回对外服务说明')}</section></div>`;
}
// The queue is only a projection of the signed-in operator's authorized snapshot.
// Never copy party names, conversation text or full profiles into the queue.
const groups={all:'全部',dispute:'争议仲裁',review:'信用复核',live:'履约中'};
let group='all',term='',latest=false;
function cases(s){
 const cases=[], byId=new Map();
 for(const o of s.escrow.orders){
  byId.set(o.id,o);
  if(o.closed!=null)continue;
  const type=o.status==='disputed'?'dispute':'live';
  cases.push({key:o.id,type,o,at:o.updated});
 }
 for(const q of s.credit?.queue||[]){
  const o=byId.get(q.id);
  if(!q.result&&o)cases.push({key:'case-'+q.seq,type:'review',at:q.created,q,o});
 }
 const rank={dispute:0,review:1,live:2};
 return cases.sort((a,b)=>latest?b.at-a.at:rank[a.type]-rank[b.type]||a.at-b.at);
}
const tag=({type,o})=>`<b class="en-chip en-${type}">${esc(type==='live'?status[o.status]:groups[type])}</b>`;
function thumb({o}){
 const cls=/饭|餐|面|豆浆|小吃/.test(o.title)?'utensils':/饮|可可|咖啡/.test(o.title)?'coffee':
   /打印|报告|资料|海报/.test(o.title)?'file-text':/书|教材/.test(o.title)?'book-open':'package';
 return `<i class="en-thumb en-${cls}">${icon(cls,24)}</i>`;
}
function focusCard(s,r){
 if(!r)return empty('没有对应的待办');
 const {o,q,type}=r, party=o.helper===s.me.id||o.owner===s.me.id;
 const dispute=type==='dispute', event=o.events.find(e=>['timeout','dispute'].includes(e.action));
 const note=q?q.reason:dispute?event?.note:'';
 const reason=q?'复核原因':dispute?'争议原因':'';
 const href=q?'credit/admin':'escrow/'+esc(o.id);
 const action=q?'去信用复核':dispute&&!party?'进入仲裁':'查看履约';
 return `<div class="en-line"><h2>订单详情</h2>${tag(r)}</div>
 <div class="en-feature">${thumb(r)}<div><h3>${esc(o.title)}</h3><small>订单号　${esc(o.id)}</small></div></div>
 <div class="en-cost">${icon('shield-check',18)} ${o.closed==null?'担保积分已冻结':esc(status[o.status])}<strong>${esc(o.points)}</strong>积分</div>
 <div class="en-stops"><div>${esc(o.pickup)}<small>取件点</small></div><div>${esc(o.dropoff)}<small>交接点</small></div></div>
 ${reason?`<div class="en-divider"><h3>${reason}</h3><p>${esc(note||'请在履约记录中核对。')}</p></div>`:''}
 <div class="en-divider"><h3>最近进度</h3>
  <ol class="en-track">${o.events.slice(-4).map(e=>`<li><span>${esc(e.label)}</span><small title="${date(e.at)}">${date(e.at).slice(-5)}</small></li>`).join('')}</ol>
 </div>
 <small class="en-private">${icon('lock-keyhole',13)} ${party&&dispute?'本单当事人不能参与仲裁':'此处隐藏双方账号与昵称'}</small>
 <div class="en-buttons"><a href="#ops/orders/${esc(o.id)}">全部记录</a><a href="#${href}" class="en-primary">${action} ${icon('arrow-right',16)}</a></div>`;
}
function entries(s,id){
 const search=term.trim().toLowerCase();
 const list=cases(s).filter(({type,o})=>(group==='all'||type===group)&&[o.title,o.pickup,o.dropoff,o.id].join(' ').toLowerCase().includes(search));
 const chosen=list.find(r=>r.key===id)||(id?null:list[0]);
 const rows=list.map(r=>`<a class="en-entry" href="#ops/follow/${esc(r.key)}" ${chosen===r?'aria-current="true"':''}>${thumb(r)}
  <div><strong>${esc(r.o.title)}</strong><small>${esc(r.o.pickup)} → ${esc(r.o.dropoff)}</small></div>
  <div>${tag(r)}<small>${date(r.at)}</small></div></a>`).join('');
 return {rows:rows||empty('没有符合条件的订单'),detail:focusCard(s,chosen),total:list.length};
}
function follow(s,id){
 const all=cases(s), {rows,detail,total}=entries(s,id);
 const tabs=Object.entries(groups).filter(([k])=>k!=='review'||s.credit).map(([k,label])=>{
  const count=k==='all'?all.length:all.filter(r=>r.type===k).length;
  return `<button type="button" data-en-group="${k}" aria-pressed="${group===k}">${label} <b>${count}</b></button>`;
 }).join('');
 const a=s.escrow.audit;
 return `<div class="en-queue ${id?'en-picked':''}">
 <section class="en-panel en-list">
 <div class="en-groups">${tabs}</div>
 <div class="en-filter">
  <label>${icon('search',17)}<input type="search" aria-label="搜索队列" id="en-term" value="${esc(term)}" placeholder="搜索单号、任务或地点" maxlength="80"></label>
  <button type="button" data-en-sort aria-pressed="${latest}">${icon('list-filter',15)} ${latest?'最新优先':'待办优先'}</button>
 </div>
 <div id="en-entries">${rows}</div>
 <div class="en-tally">${icon('list-checks',16)} <span aria-live="polite" id="en-total">共 ${total} 项</span>${jump('ops/orders','全部订单')}</div>
 </section>
 <div class="en-sheet"><a class="en-back" href="#ops">${icon('arrow-left',16)}返回队列</a>
 <section class="en-panel" id="en-focus">${detail}</section></div>
 </div>
 <div class="en-metrics en-summary">
 ${row('escrow/admin','wallet','积分对账','担保冻结 '+a.frozen+' 积分',a.ok?'账目平衡':'待核对')}
 ${row('ops/summary','chart-column','数据总览','近七日发单与运营数据')}
 </div>`;
}
function updateQueue(){
 const s=TT.state, target=$('#en-entries');
 if(!target||!s?.admin||!s.escrow)return;
 const {rows,detail,total}=entries(s,'');
 target.innerHTML=rows;
 $('#en-total').textContent='共 '+total+' 项';
 $('#en-focus').innerHTML=detail;
 if(location.hash.startsWith('#ops/follow/')){
  history.replaceState(null,'','#ops');
  $('#enterprise .en-queue').classList.remove('en-picked');
 }
}
function mount(app,s,route){
 const e=s.enterprise;
 if(!s.admin||!e){app.textContent='仅企业管理员可访问。';return}
 if(actor!==s.me.id){actor=s.me.id;query=filter=term=probe='';page=0;group='all';latest=pending=false}
 const [,part='',id='']=route.split('/');
 const pages=[
  ...(s.escrow?[
   ['','工作队列','list-checks',follow],['summary','数据总览','chart-column',overview],['orders','全部订单','receipt-text',orders]
  ]:[['','运营概览','layout-dashboard',overview]]),
  ...(e.privacy?[['privacy','授权统计','shield-check',privacy]]:[]),
  ['knowledge','知识库','book-open',knowledge],['models','AI 服务','sparkles',models]];
 const [current,label,,view]=pages.find(([k])=>k===part)||pages[0];
 const body=current==='orders'&&id?detail(s,id):view(s,part==='follow'?id:'');
 const count=s.escrow?cases(s).length:0;
 const trigger=`<button type="button" class="en-user" data-tt="${s.demo?'switch':'logout'}" aria-label="${s.demo?'切换体验身份':'退出登录'}">
   <b>${esc(s.me.nick.slice(0,1))}</b><span>${esc(s.me.nick)}<small>运营管理员</small></span>${icon(s.demo?'chevron-down':'log-out',15)}</button>`;
 const links=pages.map(([k,t,ic])=>`<a href="#ops${k?'/'+k:''}" ${k===current?'aria-current="page"':''}>${icon(ic,18)}${t}${!k&&s.escrow?`<b>${count}</b>`:''}</a>`).join('');
 const brand=`<a class="en-logo" href="#ops"><img src="/tuntun.svg" alt="">豚豚<b>ONE</b></a>`;
 const top=$('#en-entries')?.scrollTop||0;
 document.title=label+' · 豚豚企业工作台';
 app.innerHTML=`<div id="enterprise">
 <aside class="en-rail">${brand}
  <p>运营工作台</p><nav aria-label="企业服务">${links}</nav>
  ${s.escrow?`<p>交易与信任</p><a href="#escrow/admin">${icon('scale',18)}积分担保</a>`:''}
  ${s.credit?`<a href="#credit/admin">${icon('shield-alert',18)}信用复核</a>`:''}
  ${trigger}
 </aside>
 <header class="en-header"><div class="en-frame">
  ${brand}
  <span class="en-context"><b>企业运营</b>${icon('chevron-right',15)}${editions[s.edition]} · ${s.demo?'体验库':'账号版'}</span>
  <a class="en-return" href="#home">${icon('arrow-left',16)} 用户端</a>
  <a href="#ops/models" class="en-indicator ${e.model.enabled?'en-configured':''}">DeepSeek · ${e.model.enabled?'已配置':'待配置'}</a>
 </div></header>
 <main class="en-frame" id="tt-page">
  <div class="en-title"><h1>${label}${view===follow?`<b>${count}</b>`:''}</h1>
  <button type="button" data-en-refresh>${icon('refresh-cw',16)} 刷新</button></div>
  ${body}
 </main></div>`;
 if($('#en-entries'))$('#en-entries').scrollTop=top;
}
function showOrders(){
 const result=$('#en-results'),s=TT.state;
 if(s?.admin&&s.escrow&&result)result.innerHTML=results(s);
}
document.addEventListener('input',e=>{
 if(e.target.id==='en-term'){term=e.target.value;updateQueue()}
 if(e.target.id==='en-query'){query=e.target.value;page=0;showOrders()}
});
document.addEventListener('change',e=>{
 if(e.target.id==='en-status'){filter=e.target.value;page=0;showOrders()}
});
async function commit(op,body,button){
 button.disabled=true;
 try{
  await TT.act('enterprise/'+op,body);
  TT.render();TT.toast(op==='publish'?'知识条目已发布':'知识条目已撤回');
 }catch(err){TT.toast(err.message)}
 finally{button.disabled=false}
}
document.addEventListener('submit',e=>{
 const f=e.target;
 if(f.id!=='en-publish')return;
 e.preventDefault();
 const data=Object.fromEntries(new FormData(f));
 if(confirm('发布「'+data.title+'」？正文将供用户端 AI 参考。'))commit('publish',data,f.querySelector('[type=submit]'));
});
document.addEventListener('click',async e=>{
 const b=e.target.closest('#enterprise button');
 if(!b||b.disabled||!TT.state?.admin)return;
 const {enRefresh,enTest,enWithdraw,enPage,enReset}=b.dataset;
 if(b.dataset.enGroup){
  group=b.dataset.enGroup;
  document.querySelectorAll('[data-en-group]').forEach(el=>el.setAttribute('aria-pressed',String(el===b)));
  updateQueue();return;
 }
 if(b.dataset.enSort!==undefined){
  latest=!latest;b.setAttribute('aria-pressed',String(latest));
  b.innerHTML=icon('list-filter',15)+(latest?' 最新优先':' 待办优先');
  updateQueue();return;
 }
 if(enRefresh!==undefined){location.reload();return}
 if(enReset!==undefined){query=filter='';page=0;TT.render();return}
 if(enPage){page+=Number(enPage);showOrders();return}
 if(enWithdraw&&confirm('撤回该条目？之后的提问将不再引用它。'))return commit('withdraw',{id:Number(enWithdraw)},b);
 if(enTest!==undefined&&!pending){
  const uid=actor;
  pending=b.disabled=true;probe='正在测试…';$('#en-result').textContent=probe;
  let result;
  try{const r=await TT.act('pilot/test',{});result=r.reply+' · '+r.model}
  catch(err){result=err.message}
  if(actor===uid&&TT.state?.me?.id===uid){
   pending=false;probe=result;
   if($('#en-result'))TT.render();
  }
 }
});
window.Enterprise={mount};
})();
