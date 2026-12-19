(()=>{
'use strict';
const label = {
  open:'待接单', claimed:'待确认人选', agreed:'待取件', picked:'配送中', arrived:'已送达',
  received:'待放款', disputed:'争议处理中', settled:'已结算', refunded:'已退款', expired:'超时退回', cancelled:'已取消'
};
const tasks = {
  create:'确认发布并冻结', pass:'婉拒本次邀请', claim:'回应邀请', accept:'确认人选', decline:'撤回申请', pickup:'确认取件', arrive:'确认送达',
  receive:'确认收件', release:'授权放款', cancel:'取消互助单', dispute:'提交争议', evidence:'补充举证', resolve:'确认裁决'
};
const actionText = {
  open:'发布时已冻结积分，等候同学申请。到期仍未取件，将自动解冻。',
  claimed:'接单人已申请，请发单人核对人选、地点和期限，再确认委托。',
  agreed:'取件前可取消并退回全部积分。请接单人在拿到物品后再确认取件。',
  picked:'已取件，暂停直接撤单。请接单人到达约定地点后标记送达。',
  arrived:'请当面核对物品。发单人确认收件后，还需单独授权放款。',
  received:'收件已确认，积分仍在托管。请发单人核对积分和收款人后授权放款。',
  disputed:'积分已暂扣，请双方在时间线核对举证，由非当事管理员裁决。',
  settled:'积分已结清，互评不会影响本单账款。',
  refunded:'经裁决，全额退回发单人。', cancelled:'取件前取消，冻结积分已全部退回。',expired:'未按期取件，担保已原路退回。'
};

const pad = x=>String(x).padStart(2,'0');
const localDate = t=>{const d=new Date(t*1000); return `${d.getFullYear()}-${pad(d.getMonth()+1)}-${pad(d.getDate())}T${pad(d.getHours())}:${pad(d.getMinutes())}`};
const date = t=>localDate(t).slice(5).replace('T',' ');
const fullDate = t=>localDate(t).replace('T',' ');
const esc = x=>window.TT.esc(x);
const i = (name,size=17)=>window.TT.icon(name,size);
const link = (path,text,kind='muted')=>`<a class="es-btn es-${kind}" href="#escrow${path?'/'+path:''}">${text}</a>`;
const badge = o=>`<span class="es-badge es-${o.status}">${label[o.status]}</span>`;
const mine = (o,u)=>[o.owner,o.helper].includes(u);
const goOrder = o=>`#escrow/${o.id}`;
const claimTip = c=>c ? `信用 ${c.score} · ${esc(c.level)}` : '';
const resetBtn=()=>link('',`${i('arrow-left')} 返回大厅`,'text');
const empty = t=>`<div class="es-empty">${i('package-open',28)} ${t}</div>`;
const price = n=>`<span class="es-price">${n} <small>积分</small></span>`;
const cut = (o,u)=>o.owner===u?'我发布的':o.helper===u?'我接的':'';
const action = (k,txt=tasks[k],kind='blue')=>`<button type="button" class="es-btn es-${kind}" data-es="${k}">${txt}</button>`;
const orderMatch = (o,q)=>[o.title,o.pickup,o.dropoff,o.ownerName,o.helperName,o.id].join(' ').toLowerCase().includes(q);
let current='', filter='', historyFilter='all', focusUid='', AI={}, term='', busy=false;
let journalTerm='', viaTerm='', toTerm='', reorderId='';
const has=(s,n)=>s.edition==='all'||s.edition===n;
const tab = (href,text,on)=>`<a href="#escrow${href?'/'+href:''}" class="es-tab${on?' es-active':''}" ${on?'aria-current="page"':''}>${text}</a>`;
function nav(s,sub) {
  const u=s.me.id, orders=s.escrow.orders;
  const active=fn=>orders.filter(o=>!o.closed && fn(o)).length;
  return `<nav class="es-tabs" aria-label="订单分类">${tab('','接单大厅',sub==='')}${tab('mine','全部订单',sub==='mine')}${tab('owner',`我的发单 <small>${active(o=>o.owner===u)}</small>`,sub==='owner')}${tab('helper',`我的接单 <small>${active(o=>o.helper===u)}</small>`,sub==='helper')}${tab('wallet','积分账本',sub==='wallet')}${s.admin?tab('admin','运营对账',sub==='admin'):''}</nav>`;
}
function hero(s, wallet=false) {
  const {wallet:w,limits:l}=s.escrow;
  if(wallet)return `<section class="es-hero es-balance">
    <div class="es-hero-main">
      <div class="es-small">可用积分 <button type="button" data-es="mask" aria-label="隐藏余额" aria-pressed="false">${i('eye',18)}</button><span class="es-chip">虚拟积分</span></div>
      <strong class="es-funds" data-funds="${w.available}">${w.available}</strong>
      <div class="es-pockets"><span>担保冻结 <b data-funds="${w.frozen}">${w.frozen}</b></span>
        <span>今日剩余额度 <b data-funds="${l.remaining}">${l.remaining}</b></span></div>
    </div>
    <span class="es-coin" aria-hidden="true">${i('sparkles',42)}</span>
    ${link('new',i('plus',18)+' 发起互助','dark')}
  </section>`;
  return `<section class="es-hero">
    <div class="es-hero-main">
      <span class="es-small">${i('wallet',19)} 担保账户 <span class="es-chip">虚拟积分</span></span>
      <div class="es-totals"><div><strong>${w.available}</strong><span>可用积分</span></div>
      <div><strong>${w.frozen}</strong><span>担保冻结</span></div>
      <div><strong>${l.remaining}</strong><span>今日剩余额度</span></div></div>
    </div>
    <div class="es-wallet-art" aria-hidden="true">
      <span>${i('hand-coins',36)}</span><b>${i('star',29)}</b><b>${i('star',18)}</b>
    </div>
    ${link('new',`${i('plus',18)} 发布互助单`,'dark')}
  </section>`;
}
function route(o) {
  return `<div class="es-route"><span><b>取</b>${esc(o.pickup)}</span><span><b>送</b>${esc(o.dropoff)}</span></div>`;
}
function category(t) {
  if(/茶|饮|豆浆|拿铁|咖啡|可可/.test(t)) return ['coffee','coral'];
  if(/饭|餐|面|食堂|午餐/.test(t)) return ['utensils','gold'];
  if(/书|教材|词典/.test(t)) return ['book-open','green'];
  if(/纸|资料|报告|印|海报|讲义/.test(t)) return ['file-text','sky'];
  return ['package','sand'];
}
function cardTime(o){
  if(o.closed)return '结束于 '+date(o.closed);
  const arrived=o.events?.find(e=>e.action==='arrive');
  if(arrived)return '已送达 · '+date(arrived.at);
  return date(o.deadline)+' 前送达';
}
function listCard(o,u,featured=false) {
  const helper=o.owner===u && o.helper;
  const [symbol,tone]=category(o.title);
  const invite=o.status==='open' && o.a2a?.invited;
  return `<a href="${goOrder(o)}" class="es-card es-ticket">
    <div class="es-row"><div class="es-meta">${badge(o)}${invite?'邀请我接单':cut(o,u)}</div>${price(o.points)}</div>
    <h3><span class="es-picto es-${tone}">${i(symbol,19)}</span>${esc(o.title)}</h3>
    ${featured?handoff(o):route(o)}
    <div class="es-meta">${i('clock-3',15)} ${cardTime(o)}</div>
    <div class="es-person"><div>${i('user',15)} ${esc(helper?o.helperName:o.ownerName)} <small>${claimTip(helper?o.helperCard:o.ownerCard)}</small></div><b>${invite?'回应邀请':'查看详情'} ${i('chevron-right',15)}</b></div>
    </a>`;
}
function list(s,sub) {
  const {orders}=s.escrow, u=s.me.id;
  const open=sub==='';
  const live=orders.filter(o=>!o.closed && mine(o,u) && o.status!=='open');
  const filters=open?[['','最新发布'],['match','顺路推荐'],['soon','即将到期'],['high','积分优先']]:[['','全部进度'],['active','进行中'],['disputed','有争议'],['closed','已结束']];
  const head=open?hero(s):`<div class="es-row es-orders-head"><h2>我的订单</h2>${link('new',i('plus',17)+' 发起互助','dark')}</div>`;
  return `${head}${nav(s,sub)}${open?One.prefs(s):''}
    ${open&&live.length?`<div class="es-live"><div class="es-row"><b>${i('bike',20)} 正在进行 · ${live.length}</b>${link('mine','看全部 '+i('chevron-right',15),'text')}</div>
      ${live.slice(0,2).map(o=>`<a href="${goOrder(o)}">${badge(o)} <b>${esc(o.title)}</b><span>${esc(o.dropoff)}</span>${i('chevron-right',16)}</a>`).join('')}</div>`:''}
    <div class="es-tool"><h2>${open?'待接单':sub==='mine'?'我的全部互助':sub==='owner'?'我发布的':'我负责的'} <small id="es-count" aria-live="polite"></small></h2>
      <label class="es-search">${i('search',17)}<input type="search" aria-label="搜索互助单" id="es-search" placeholder="搜单号、地点或需求" value="${esc(term)}"></label>
      <select aria-label="排序和筛选" id="es-filter">${filters.map(([v,t])=>`<option value="${v}" ${v===filter?'selected':''}>${t}</option>`).join('')}</select></div>
    ${open?`<div class="es-card" id="es-match" style="display:${filter==='match'?'flex':'none'}">
      <div class="es-split"><label>经过的取件地<input id="es-via" maxlength="36" value="${esc(viaTerm)}" placeholder="例如：图书馆"></label>
      <label>顺路目的地<input id="es-to" maxlength="36" value="${esc(toTerm)}" placeholder="例如：教学楼"></label></div>
      <p class="es-tip">仅在本机比较受邀订单，不读取定位。每命中一个地点加 40 分，另加发单人信用分的 20%。同分按截止时间排。</p>
    </div>`:''}<div id="es-results"></div>`;
}
function filtered(node,s,sub) {
  const u=s.me.id;
  const rows=s.escrow.orders.filter(o=>(sub===''?o.status==='open':sub==='mine'?mine(o,u):o[sub]===u) && orderMatch(o,term.trim().toLowerCase()))
    .filter(o=>filter==='active'?!o.closed:filter==='closed'?o.closed:filter==='disputed'?o.status==='disputed':true);
  const count=document.getElementById('es-count');
  const match=document.getElementById('es-match');
  count.textContent=String(rows.length);
  if(match)match.style.display=filter==='match'?'flex':'none';
  if(filter==='match'&&match){
    const via=match.querySelector('#es-via').value.trim(),to=match.querySelector('#es-to').value.trim();
    const candidates=rows.filter(o=>o.a2a?.invited).map(o=>{
      const hits=[];
      if(via&&o.pickup.includes(via))hits.push("取件地吻合");
      if(to&&o.dropoff.includes(to))hits.push("目的地吻合");
      return {o,hits,score:40*hits.length+(o.ownerCard?.score||0)/5}
    }).sort((a,b)=>b.score-a.score || a.o.deadline-b.o.deadline);
    count.textContent=String(candidates.length);
    node.innerHTML=candidates.length?`<div class="es-grid">${candidates.map(({o,hits,score})=>
      `<div style="display:grid;gap:6px"><p class="es-tip">${i('route')} ${hits.join(' · ')||(via||to?'地点未命中':'按信用排序')} · 匹配 ${score.toFixed(1)}</p>${listCard(o,u)}</div>`).join('')}</div>`:empty('暂无可接的互助单。');
    return;
  }
  if (filter==='high') rows.sort((a,b)=>b.points-a.points);
  else if(filter==='soon') rows.sort((a,b)=>a.deadline-b.deadline);
  else rows.sort((a,b)=>(!!a.closed-!!b.closed) || b.created-a.created);
  const featured=!sub?null:rows.find(o=>['agreed','picked','arrived'].includes(o.status));
  node.innerHTML=rows.length?`<div class="es-grid">${rows.map(o=>listCard(o,u,o===featured)).join('')}</div>`:
   empty(filter||term?'没有匹配的互助单。':sub===''?'暂无待接单。收到顺路邀请后，会在这里提醒你。':'暂无相关订单。');
}
function createPage(s) {
  const now=Math.floor(Date.now()/1000);
  const {limits:l,wallet:w}=s.escrow;
  const quick=(key,choices,unit)=>`<div class="es-quick">${choices.map(n=>`<input type="button" data-es="${key}" data-value="${n}" value="${n} ${unit}">`).join('')}</div>`;
  return `<div class="es-row">${resetBtn()}<span class="es-meta">${i('lock-keyhole',15)} 虚拟积分 · 确认后才会冻结</span></div>
  ${One.composer(s)}
  <form class="es-duo es-new es-form" data-kind="create" data-hold>
    <section class="es-card">
      <h2>核对任务卡</h2>
      <input type="hidden" name="key" value="${Array.from(crypto.getRandomValues(new Uint32Array(4))).join('-')}">
      <label>希望同学帮你做什么？<input required name="title" maxlength="40" placeholder="例如：帮我从二食堂带份午饭"></label>
      <div class="es-split es-places">
        <label><span><b>取</b> 取件地点</span><input name="pickup" required maxlength="36" placeholder="第二食堂"></label>
        <label><span><b>送</b> 交接地点</span><input name="dropoff" required maxlength="36" placeholder="图书馆东门"></label>
      </div>
      <div class="es-split">
        <div><label>最晚送达时间<input required type="datetime-local" name="deadline" min="${localDate(now+60)}" max="${localDate(now+30*86400)}" value="${localDate(now+3600)}"></label>
          ${quick('minutes',[30,45,60],'分钟')}</div>
        <div><label>担保积分<input type="number" required name="points" min="1" max="${l.single}" value="${Math.min(6,l.single)}" step="1"></label>
          ${quick('points',Array.from(new Set([4,6,8].map(n=>Math.min(n,l.single)))),'分')}</div>
      </div>
      <label>补充说明 · 选填<textarea name="detail" maxlength="240" rows="2" placeholder="如物品特征、交接方式。请勿填写号码或取件码。"></textarea></label>
      ${s.demo?One.consent('short','演练：改为发布后 15 秒截止，验证超时退回').replace('required',''):''}
      <p class="es-tip">${i('users',16)} 每轮最多询问 3 只豚豚，请只填写虚构公共交接点。</p>
    </section>
    <aside class="es-card es-checkout">
      <div class="es-row"><h2>确认授权</h2><span class="es-meta">${i('receipt',17)} 实时预览</span></div>
      <div class="es-preview">
        <div class="es-draft-title"><div id="es-draft-art" aria-hidden="true"></div><strong id="es-title"></strong></div>
        <div class="es-route"><span><b>取</b><span id="es-pickup"></span></span><span><b>送</b><span id="es-dropoff"></span></span></div>
        <span class="es-meta">${i('clock-3',16)} <span id="es-deadline"></span></span>
      </div>
      <div class="es-bill">
        <div class="es-row"><span>本次冻结</span><span class="es-price"><strong id="es-points"></strong> <small>积分</small></span></div>
        <div class="es-row es-meta"><span>当前可用 ${w.available} 分</span><span id="es-remaining" role="status"></span></div>
      </div>
      ${One.consent("spend",`允许冻结本单积分（单笔上限 ${l.single}，今日剩余 ${l.remaining}）`)}
      ${One.consent("share","允许向受邀方发送本单内容和公共交接点，不读取定位")}
      <button type="submit" class="es-btn es-blue">${i('lock-keyhole')} 确认发布并冻结积分</button>
      <details class="es-guide">
        <summary>${i('shield-check',17)} 积分如何保障？</summary>
        <ol><li><b>仅担保互助积分</b>不涉及餐费、代垫、充值或提现。</li>
        <li><b>双方确认后取件</b>同学申请，你确认人选。取件前可取消，到期未取自动解冻。</li>
        <li><b>收件与放款分两步</b>取件后有争议可举证；超过约定时间和末次进度 24 小时转仲裁。</li></ol>
      </details>
    </aside>
  </form>`;
}
function nextActions(o,s) {
  const owner=o.owner===s.me.id, helper=o.helper===s.me.id, closed=o.closed;
  if (closed) {
    const repeat=owner?action('again',i('rotate-ccw')+' 再发一单','muted'):'';
    if(o.status==='settled' && (owner||helper)) {
      const pend=s.credit?.pending?.some(r=>r.id===o.id);
      const credit=s.credit?`<a class="es-btn es-blue" href="#credit${pend?'/rate/'+o.id:''}">${pend?'去互评':'查看信用站'} ${i('arrow-right')}</a>`:'';
      const diary=has(s,'16')&&o.a2a?`<a class="es-btn es-${credit?'muted':'blue'}" href="#diary/story/${o.id}">写订单日记</a>`:'';
      return credit+diary+repeat;
    }
    return repeat;
  }
  const b=[];
  if(o.a2a?.invited && !owner) b.push(action('claim','确认或协商接单'),action('pass','这次不接','muted'));
  if(o.status==='claimed') {
    if(owner)b.push(action('accept'));
    if(owner||helper)b.push(action('decline',owner?'重新招募':'撤回申请','muted'));
  }
  if(o.status==='agreed' && helper)b.push(action('pickup'));
  if(o.status==='picked' && helper)b.push(action('arrive'));
  if(o.status==='arrived' && owner)b.push(action('receive'));
  if(o.status==='received' && owner)b.push(action('release',`授权放款 ${o.points} 积分`));
  if((['open','claimed','agreed'].includes(o.status)&&owner)||(helper&&o.status==='agreed'))b.push(action('cancel',tasks.cancel,'danger'));
  if(['picked','arrived','received'].includes(o.status) && (owner||helper))b.push(action('dispute','发起争议','danger'));
  if(o.status==='disputed' && (owner||helper))b.push(action('evidence'));
  if(o.status==='disputed' && !owner && !helper && s.admin)b.push(action('resolve','处理争议'));
  return b.join('');
}
function participant(o,role) {
  if(!o[role]) return '';
  const c=o[role+'Card'];
  return `<div class="es-human"><span>${role==='owner'?'发单人':'接单人'}</span><b>${esc(o[role+'Name'])}</b><span>${claimTip(c)}</span></div>
    ${c?.summary?`<p class="es-tip">${esc(c.summary)}</p>`:''}`;
}
// Build the tracker from actual milestones. Cancellation does not imply
// delivery, and a dispute can settle before the recipient has confirmed.
function tracker(o) {
  const event=k=>o.events.some(e=>e.action===k);
  const status=o.status;
  const claim=status==='claimed';
  let steps=[
    ['receipt-text','已发布'],
    ['hand-heart',claim?'待确认':status==='open'?'待接单':'已接单'],
    ['package',event('pickup')?'已取件':'取件'],
    ['bike',event('arrive')?'已送达':'送达'],
    ['hand-coins','结算']
  ];
  let current=({open:1,claimed:1,agreed:2,picked:3,arrived:3,received:4,settled:4})[status];
  if(status==='agreed')steps[2][1]='待取件';
  if(status==='picked')steps[3][1]='配送中';
  if(status==='arrived')steps[3][1]='待收件';
  if(status==='received')steps[4][1]='待放款';
  if(status==='settled')steps[4][1]='已结算';
  if(['cancelled','expired'].includes(status)){
    steps=steps.slice(0,event('accept')?2:1);
    steps.push(['circle-x',status==='cancelled'?'已取消':'已超时'],['rotate-ccw','已退回']);
    current=steps.length-1;
  }else if(status==='disputed'||event('resolve')){
    steps=steps.slice(0,event('arrive')?4:3);
    steps.push(['scale',status==='disputed'?'争议中':'已裁决']);
    if(o.closed)steps.push(['hand-coins',label[status]]);
    current=steps.length-1;
  }
  const awaiting=status==='open' && o.a2a && !o.a2a.done && o.a2a.wave>0;
  const note=awaiting?`第 ${o.a2a.wave} 轮邀请 · <span data-es-until="${o.a2a.until}"></span>`:o.closed?`结束于 ${date(o.closed)}`:`更新于 ${date(o.updated)}`;
  return `<section class="es-tracking">
    <div><h2>${label[status]}</h2><p>${note}</p></div>
    <ol aria-label="履约进度">${steps.map(([symbol,caption],index)=>`<li class="${index<current?'is-past':index===current?'is-now':'is-future'}" ${index===current?'aria-current="step"':''}>
      <span>${i(symbol,18)}</span>${caption}</li>`).join('')}</ol>
    </section>`;
}
function invitations(o,s){
  if(!o.a2a)return '';
  // Keep the active wave above earlier invitations without mutating the protocol log.
  const sends=[...o.a2a.sends].sort((a,b)=>b.wave-a.wave);
  return One.contacts({...o,a2a:{...o.a2a,sends}},s);
}
// Only depict confirmed endpoints: no GPS, estimated intermediate position or map request.
function handoff(o) {
  const icon=o.status==='picked'?'bike':o.status==='arrived'?'package-check':'route';
  const segment='M75 33H154Q172 33 172 50Q172 59 186 59H330Q348 59 348 68Q348 84 366 84H445';
  return `<div class="es-handoff">
    <div class="es-diagram" aria-hidden="true">
      <svg viewBox="0 0 520 118" preserveAspectRatio="none">
        <defs>
          <pattern id="es-blocks" width="155" height="122" patternUnits="userSpaceOnUse" patternTransform="rotate(-14)">
            <rect width="155" height="122" fill="#f8fdfc"/>
            <rect x="4" y="4" width="92" height="46" rx="8" fill="#dbede1"/>
            <rect x="104" y="4" width="47" height="114" rx="8" fill="#dbefe4"/>
            <rect x="4" y="58" width="92" height="60" rx="8" fill="#d8eed9"/>
            <path stroke="#c0d9cf" stroke-width="10" d="M14 16h68M14 36h58M118 12v54M138 14v34"/>
            <rect x="17" y="67" width="64" height="38" rx="18" fill="#b5dabe" stroke="#fff" stroke-width="2"/>
            <g fill="#a4d7b4"><circle cx="128" cy="90" r="10"/><circle cx="138" cy="102" r="8"/></g>
          </pattern>
        </defs>
        <rect width="520" height="118" fill="url(#es-blocks)"/>
        <path d="M336 -12Q285 70 350 134" fill="none" stroke="#b3e8ea" stroke-width="26"/>
        <path d="${segment}" fill="none" stroke="white" stroke-width="11"/>
        <path d="${segment}" fill="none" stroke-width="5" stroke="#07977a" stroke-dasharray="8 5"/>
      </svg>
      <span>${i(icon,20)}</span>
    </div>
    <div class="es-from"><b>取</b>${esc(o.pickup)}</div><div class="es-to"><b>送</b>${esc(o.dropoff)}</div>
    <small>交接示意 · 非实时定位</small>
  </div>`;
}
function details(s,o) {
  if(!o) return `${resetBtn()}${empty('未找到订单，可能已被其他同学接取或已结束。')}`;
  const actions=nextActions(o,s);
  const aiKey=`${s.me.id}-${o.id}-${o.rev}`;
  const back=s.admin && !mine(o,s.me.id)?'admin':o.owner===s.me.id?'owner':o.helper===s.me.id?'helper':'';
  const completed=o.closed!==null, paid=completed?o.paid:0;
  const events=o.events.map(e=>`<li><div class="es-row"><strong>${esc(e.label)}</strong><time>${date(e.at)}</time></div>
       <div class="es-meta">${esc(e.actorName)}${e.action==='resolve'?' · 仲裁员':''}</div>${e.note?`<p>${esc(e.note)}</p>`:''}</li>`).join('');
  return `<div class="es-row">${link(back,`${i('arrow-left')} ${back==='admin'?'运营对账':back?'我的订单':'接单大厅'}`,'text')}<span class="es-meta">${esc(o.id)}</span></div>
    ${tracker(o)}
    <div class="es-duo es-tracking-body"><div class="es-stack">
      <article class="es-card es-detail">
        <div class="es-row"><span class="es-meta">${i('receipt-text',16)} ${cut(o,s.me.id)|| (o.a2a?.invited?'发给我的邀请':'订单信息')}</span>${price(o.points)}</div>
        <h2>${esc(o.title)}</h2>
        ${!completed&&['agreed','picked','arrived'].includes(o.status)?handoff(o):route(o)}<div class="es-meta">${i('clock-3',16)} 约定期限 · ${fullDate(o.deadline)}</div>
        ${o.detail?`<p>${esc(o.detail)}</p>`:''}
        <div class="es-next">
          <b>${completed?`结单 · 支付 ${paid} 分，退回 ${o.points-paid} 分`:`担保中 · 已冻结 ${o.points} 积分`}</b>
          <p>${o.status==='settled'&&!s.credit?'积分已结清，本单担保结束。':o.status==='open'&&o.a2a?.done?'没有更多合适人选。可以撤单，也可以等待到期自动退回。':actionText[o.status]}</p>${o.fault?`<p>核实责任方：${o.fault===o.owner?'发单人':'接单人'}</p>`:''}
          ${!completed && ['picked','arrived','received'].includes(o.status)?`<p>若无新进度，${fullDate(Math.max(o.updated,o.deadline)+86400)} 后转仲裁。</p>`:''}
        </div>
        ${One.proposal(o)}
        ${actions?`<div class="es-buttons">${actions}</div>`:''}
        <div id="es-action"></div>
      </article>
      ${One.thread(o,s)}
      <section class="es-card es-detail"><h3>参与同学</h3>${participant(o,'owner')}${participant(o,'helper')}</section>
      </div>
      <aside class="es-stack">
      ${stateMachine(o)}${invitations(o,s)}<section class="es-card es-guide"><h3>${i('sparkles',19)} 豚豚担保管家</h3>
        <p class="es-tip">${s.ai?'分析时仅向 DeepSeek 发送角色、订单进度、时效、积分和规则，不发送举证原文。':'DeepSeek 暂未配置，当前仅显示订单记录。'}</p>
        <div id="es-advice" aria-live="polite">${AI[aiKey]?`<p><strong>AI 生成 · </strong>${esc(AI[aiKey])}</p>`:s.ai?action('advise',`${i('sparkles')} AI 分析本单`,'muted'):''}</div>
      </section>
      <section class="es-card es-detail"><h3>订单时间线</h3>
        <ol class="es-history">${events||`<li>发布并冻结 ${o.points} 积分<div class="es-meta">${date(o.created)}</div></li>`}</ol>
      </section></aside>
    </div>`;
}
function ask(k,o,s) {
  const evidence=['dispute','evidence','resolve'].includes(k);
  const hints={
    pass:'将婉拒邀请，不会影响信用。',claim:'请核对取件路线，可提议更改交接点、送达时间或积分。',
    accept:`同意由 ${esc(o.helperName)} 取件，请确认以下最终约定。`,
    pickup:'已拿到物品。取件后如有变动，需通过争议处理。',
    arrive:'已到达约定的交接地点。', receive:'我已当面核对并收件。此步不会转出积分。',
    cancel:`撤销后 ${o.points} 积分全部退回发单人，此订单结束。`,
    decline:'撤回本次申请，积分仍冻结，互助单重新开放。',
    release:`向 ${esc(o.helperName)} 支付全部 ${o.points} 积分。放款后订单结清，此操作不可撤销。`,
    dispute:'立即暂停结算，提交的说明对双方和管理员可见。', evidence:'追加材料将永久记录在订单时间线，双方和管理员可见。',
    resolve:'裁决后立即结算，结果不可撤销。'+(s.credit?'若核实违约，信用规则会记录扣分。':'')
  };
  return `<form class="es-form es-confirm" data-kind="${k}" data-hold>
    <h3>${k==='decline' && o.owner===s.me.id?'重新招募':tasks[k]}</h3>
    <p>${hints[k]}</p>${One.authorize(k,o,s)}
    ${k==='resolve'?`<label>支付接单人（积分）<input name="paid" required type="number" min="0" max="${o.points}" step="1" value="0"></label>
      <b id="es-refund">退回发单人 ${o.points} 积分</b>
      <label>核实违约责任<select name="fault"><option value="">不认定违约</option><option value="${esc(o.owner)}">发单人 · ${esc(o.ownerName)}</option><option value="${esc(o.helper)}">接单人 · ${esc(o.helperName)}</option></select></label>`:''}
    ${evidence?`<label>${k==='resolve'?'裁决依据':'情况说明'}<textarea name="note" required maxlength="300" rows="4" placeholder="补充事实、时间和依据，不填写私人信息或凭证"></textarea></label>`:''}
    <div class="es-buttons"><button class="es-btn es-blue">确认${k==='release'?`支付 ${o.points} 积分`:k==='resolve'?'并结算':'提交'}</button>${action('back','暂不操作','muted')}</div>
  </form>`;
}
function auditSummary(a){
  return `<section class="es-card es-audit">
    <div class="es-row"><h2>积分对账</h2><span class="es-badge es-${a.ok?'settled':'disputed'}">${i(a.ok?'circle-check':'circle-alert')} ${a.ok?'账实相符':'待核对'}</span></div>
    <div class="es-metrics">${[['开户发行',a.issued],['全站可用',a.available],['担保冻结',a.frozen],['账面差额',a.difference]].map(([k,v])=>`<div><small>${k}</small><b>${v}</b></div>`).join('')}</div>
    <p class="es-tip">${a.accounts} 个账户，${a.pending} 笔未结清。核对发行总额与可用、冻结之和，并逐笔比对订单与流水。${a.exceptions.length?'异常单：'+esc(a.exceptions.join('、')):''}</p>
  </section>`;
}
function administrative(s){
  const a=s.escrow.audit;
  if(!a)return empty('运营对账仅管理员可见。');
  const disputed=s.escrow.orders.filter(o=>o.status==='disputed');
  return `${nav(s,'admin')}${auditSummary(a)}
    <div class="es-row"><h2>争议处理 <small>${disputed.length}</small></h2></div>
    ${disputed.length?`<div class="es-grid">${disputed.map(o=>listCard(o,s.me.id)).join('')}</div>`:empty('没有待处理的争议。')}
    <section class="es-card es-audit">
      <div class="es-row"><h2>全部互助单</h2>${action('orders',`${i('download')} 导出订单`,'muted')}</div>
      <div class="es-controls"><label class="es-search">${i('search')}<input type="search" id="es-query" aria-label="搜索订单" placeholder="搜索单号、地点或用户" value="${esc(term)}"></label>
        <select id="es-flow" aria-label="筛选进度"><option value="">全部进度</option>${Object.entries(label).map(([v,t])=>`<option value="${v}" ${filter===v?'selected':''}>${t}</option>`).join('')}</select></div>
      <div id="es-admin"></div>
    </section>${journalPage(s,true)}`;
}
function auditRows(s){
  return s.escrow.orders.filter(o=>(!filter||o.status===filter)&&orderMatch(o,term.trim().toLowerCase()));
}
function adminOrders(s){
  const rows=auditRows(s);
  return rows.length?`<div class="es-scroll">${rows.map(o=>`<a class="es-audit-row" href="${goOrder(o)}">
  <div><b>${esc(o.title)}</b><small>${o.id}</small></div><span>${esc(o.ownerName)} → ${esc(o.helperName||'待定')}</span>
  ${badge(o)}<b>${o.points} 分</b></a>`).join('')}</div>`:empty('暂无匹配记录。');
}
// #13 积分流向瀑布图：按账本类别还原本人可用积分的形成过程，并核对账实。
function flowChart(s){
 const e=s.escrow,mine=e.ledger.filter(r=>r.uid===s.me.id);
 const sum=k=>mine.filter(r=>r.kind===k).reduce((a,r)=>a+Math.abs(r.delta),0);
 const issue=sum('issue'),pay=sum('pay'),reduce=sum('reduce'),refund=sum('refund'),hold=sum('hold'),extra=sum('extra');
 const inflow=issue+pay+reduce+refund,outflow=hold+extra,avail=e.wallet.available,frozen=e.wallet.frozen;
 const balanced=inflow-outflow===avail;
 const seq=[['开户',issue],['收入',pay],['退差',reduce],['退回',refund],['冻结',-hold],['补冻',-extra]];
 let cum=0;const bars=seq.map(([label,v])=>{const from=cum;cum+=v;return{label,v,from,to:cum}});
 const maxV=Math.max(avail,cum,...bars.map(b=>Math.max(b.from,b.to)),1);
 const W=680,top=18,bottom=196,H=bottom-top,n=bars.length+1,slot=(W-40)/n;
 const y=v=>bottom-v/maxV*H;
 let svg='';
 bars.forEach((b,i)=>{
  const x=20+i*slot+slot*0.18,w=slot*0.64;
  const hi=Math.max(b.from,b.to),lo=Math.min(b.from,b.to);
  const color=b.v>=0?'#3fae7a':'#e0654f';
  svg+=`<rect x="${x.toFixed(1)}" y="${y(hi).toFixed(1)}" width="${w.toFixed(1)}" height="${Math.max(2,y(lo)-y(hi)).toFixed(1)}" rx="4" fill="${color}" opacity=".9"/>`;
  svg+=`<text x="${(x+w/2).toFixed(1)}" y="${(y(hi)-5).toFixed(1)}" text-anchor="middle" class="es-flow-val">${b.v>=0?'+':''}${b.v}</text>`;
  svg+=`<text x="${(x+w/2).toFixed(1)}" y="${bottom+16}" text-anchor="middle" class="es-flow-lab">${b.label}</text>`;
  if(i<bars.length-1){const nx=20+(i+1)*slot+slot*0.18;svg+=`<line x1="${(x+w).toFixed(1)}" y1="${y(b.to).toFixed(1)}" x2="${nx.toFixed(1)}" y2="${y(b.to).toFixed(1)}" class="es-flow-link"/>`}
 });
 const fx=20+bars.length*slot+slot*0.18,fw=slot*0.64;
 svg+=`<rect x="${fx.toFixed(1)}" y="${y(avail).toFixed(1)}" width="${fw.toFixed(1)}" height="${Math.max(2,bottom-y(avail)).toFixed(1)}" rx="4" fill="#3b82c4"/>`;
 svg+=`<text x="${(fx+fw/2).toFixed(1)}" y="${(y(avail)-5).toFixed(1)}" text-anchor="middle" class="es-flow-val">${avail}</text>`;
 svg+=`<text x="${(fx+fw/2).toFixed(1)}" y="${bottom+16}" text-anchor="middle" class="es-flow-lab">可用</text>`;
 svg+=`<line x1="${(20+bars.length*slot-slot*0.18).toFixed(1)}" y1="${y(cum).toFixed(1)}" x2="${fx.toFixed(1)}" y2="${y(cum).toFixed(1)}" class="es-flow-link"/>`;
 return `<section class="es-card es-flow"><div class="es-row"><h3>${i('activity',17)} 积分流向</h3><span class="es-flow-check ${balanced?'ok':'bad'}">${balanced?i('circle-check',15)+' 账实相符':'账目待核对'}</span></div>
  <svg viewBox="0 0 ${W} 224" role="img" aria-label="积分流向瀑布图">${svg}<line x1="20" y1="${bottom}" x2="${W-20}" y2="${bottom}" class="es-flow-axis"/></svg>
  <div class="es-flow-legend"><span><i style="background:#3fae7a"></i>流入 +${inflow}</span><span><i style="background:#e0654f"></i>冻结流出 −${outflow}</span><span><i style="background:#3b82c4"></i>当前可用 ${avail}</span><span><i style="background:#f59e0b"></i>担保冻结中 ${frozen}</span></div>
  <p class="es-tip">期初赠送 + 互助收入 + 退差退回 − 冻结 − 补冻 = 当前可用。冻结积分仍在担保中，结清后放款或退回。</p></section>`;
}
// #13 状态机实况：高亮当前节点与已走过的路径。
function stateMachine(o){
 const reached=new Set(['open']);
 const map={claim:'claimed',accept:'agreed',pickup:'picked',arrive:'arrived',receive:'received',release:'settled',cancel:'cancelled'};
 for(const ev of o.events||[]){if(map[ev.action])reached.add(map[ev.action]);if(ev.action==='resolve')reached.add(o.status)}
 if(['expired','disputed','refunded'].includes(o.status))reached.add(o.status);
 const N={open:[46,32,'待响应'],claimed:[158,32,'已接单'],agreed:[270,32,'已确认'],picked:[382,32,'已取件'],arrived:[494,32,'已送达'],received:[606,32,'已收件'],settled:[606,118,'已放款'],cancelled:[158,118,'已撤单'],expired:[300,118,'已超时'],disputed:[494,118,'争议中'],refunded:[382,118,'已退回']};
 const E=[['open','claimed'],['claimed','agreed'],['agreed','picked'],['picked','arrived'],['arrived','received'],['received','settled'],['agreed','cancelled'],['agreed','expired'],['picked','disputed'],['arrived','disputed'],['received','disputed'],['disputed','refunded'],['disputed','settled']];
 const edges=E.map(([a,b])=>{const[x1,y1]=N[a],[x2,y2]=N[b];const hot=reached.has(a)&&reached.has(b);return `<line x1="${x1}" y1="${y1}" x2="${x2}" y2="${y2}" class="es-sm-edge ${hot?'hot':''}" marker-end="url(#${hot?'es-sm-arrow-hot':'es-sm-arrow'})"/>`}).join('');
 const nodes=Object.entries(N).map(([k,[x,y,label]])=>{const cls=k===o.status?'is-now':reached.has(k)?'is-past':'';return `<g class="es-sm-node ${cls}"><rect x="${x-42}" y="${y-15}" width="84" height="30" rx="9"/><text x="${x}" y="${y+4}" text-anchor="middle">${label}</text></g>`}).join('');
 return `<section class="es-card es-detail es-sm"><h3>${i('route',16)} 状态流转实况</h3>
  <svg viewBox="0 0 660 150" role="img" aria-label="订单状态流转图，当前：${esc(o.status)}"><defs><marker id="es-sm-arrow" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 z" fill="#d5d8de"/></marker><marker id="es-sm-arrow-hot" markerWidth="7" markerHeight="7" refX="6" refY="3" orient="auto"><path d="M0,0 L6,3 L0,6 z" fill="#3fae7a"/></marker></defs>${edges}${nodes}</svg>
  <p class="es-tip">当前状态：<b>${esc(o.status)}</b>。绿色为已走过，橙色为当前；争议可由管理员裁决为放款或退回。</p></section>`;
}
function journalPage(s,admin) {
  const l=s.escrow.limits;
  const usage=`<div class="es-use"><div class="es-row"><b>今日额度</b><span>已用 ${l.spent} / ${l.daily} 分</span></div><progress max="${l.daily}" value="${Math.min(l.daily,l.spent)}" aria-label="今日累计使用额度"></progress></div>`;
  return `${admin?'':hero(s,true)+nav(s,'wallet')+`<section class="es-settings">${usage}${One.limits(s)}</section>`+flowChart(s)}
    <section class="es-card es-audit"><div class="es-row"><h2>${admin?'全站':'我的'}积分流水</h2>
    ${action('export',`${i('download')} 导出流水`,'muted')}</div>
    <div class="es-controls">
      <label class="es-search">${i('search')}<input type="search" id="es-ledger-query" aria-label="搜索流水" placeholder="搜订单、流水号${admin?'或昵称':''}" value="${esc(journalTerm)}"></label>
      <select id="es-kind" aria-label="筛选流水类型">
        ${Object.entries({all:'全部流水',issue:'开户赠送',hold:'担保冻结',extra:'补冻差额',reduce:'调价退差',pay:'互助收入',refund:'解冻退回'}).map(([v,t])=>`<option value="${v}" ${v===historyFilter?'selected':''}>${t}</option>`).join('')}</select>
    </div>
    <p class="es-tip">发布时已扣减可用积分，放款不重复扣减。导出范围与当前筛选一致。</p>
    <div id="es-ledger"></div></section>`;
}
function journalRows(s,admin) {
  const q=journalTerm.trim().toLowerCase();
  const titles=new Map(s.escrow.orders.map(o=>[o.id,o.title]));
  return s.escrow.ledger.filter(r=>(admin||r.uid===s.me.id) && (historyFilter==='all'||historyFilter===r.kind)
    && (!q || [r.seq,r.id,titles.get(r.id),admin?r.nick:''].join(' ').toLowerCase().includes(q)));
}
function journals(s,admin) {
  const rows=journalRows(s,admin);
  const map=new Map(s.escrow.orders.map(o=>[o.id,o]));
  function summary(r){
    const o=map.get(r.id);
    if(!o)return '开户赠送积分';
    const status=!o.closed?label[o.status]:o.paid?'已支付 '+o.paid+' 分':'已全额退回';
    return esc(o.title)+(r.kind==='hold'?'<small>'+status+'</small>':'');
  }
  return rows.length?`<div class="es-scroll">${rows.map(r=>`<${r.id?`a href="#escrow/${r.id}"`:'div'} class="es-ledger-row">
     <span class="es-dot es-${r.kind}">${i(({issue:'wallet',hold:'lock-keyhole',extra:'lock-keyhole',reduce:'rotate-ccw',refund:'rotate-ccw',pay:'arrow-down-left'})[r.kind])}</span>
     <div><b>${r.label}${admin?' · '+esc(r.nick):''}</b><small>#${r.seq} · ${fullDate(r.at)} · ${r.id||'初始额度'}</small></div>
     <span>${summary(r)}</span><b class="${r.delta>0?'es-income':''}">${r.delta>0?'+':''}${r.delta}</b>
     </${r.id?'a':'div'}>`).join('')}</div>`:empty('暂无此类流水。');
}
function download(title,rows){
  const data=rows.map(row=>row.map(x=>{
    let v=String(x??'');
    if(typeof x==='string' && /^\s*[+\-=@\t\r\n]/.test(v))v="'"+v;
    return '"'+v.replaceAll('"','""')+'"';
  }).join(',')).join('\r\n');
  const a=document.createElement('a');
  a.href=URL.createObjectURL(new Blob(['\ufeff'+data],{type:'text/csv;charset=utf-8;'}));
  a.download=`豚豚-${title}-${localDate(Date.now()/1000).slice(0,10)}.csv`;
  a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),5000);
}
function validate(f,s,o) {
  if(!f)return;
  const points=Number(f.elements.points?.value), paid=Number(f.elements.paid?.value);
  if(f.dataset.kind==='create') {
    const {wallet:w,limits:l}=s.escrow;
    const field=f.elements;
    const short=!!field.short?.checked;
    const issue=(!Number.isInteger(points)||points<1||points>l.single)?`单笔可填 1–${l.single} 分`
      :points>l.remaining?'超过今日剩余额度':points>w.available?'可用积分不足':'';
    const deadline=new Date(field.deadline.value).getTime()/1000;
    const show=(id,value)=>{f.querySelector('#es-'+id).textContent=value};
    const [symbol,tone]=category(field.title.value);
    const art=f.querySelector('#es-draft-art');
    if(art.dataset.symbol!==symbol){
      art.dataset.symbol=symbol;
      art.innerHTML=`<span class="es-picto es-${tone}">${i(symbol,25)}</span>`;
    }
    show('title',field.title.value.trim()||'等待填写需求');
    show('pickup',field.pickup.value.trim()||'取件地点待填');
    show('dropoff',field.dropoff.value.trim()||'交接地点待填');
    show('deadline',short?'发布后 15 秒截止':deadline?fullDate(deadline)+' 前送达':'送达时间待填');
    show('points',field.points.value||'—');
    show('remaining',issue||`冻结后可用 ${w.available-points} 分`);
    f.querySelector('#es-remaining').classList.toggle('es-issue',!!issue);
    f.querySelector('[type=submit]').disabled=!!issue||busy;
    field.deadline.readOnly=short;
    for(const input of f.querySelectorAll('[data-es=minutes]'))input.disabled=short;
    for(const input of f.querySelectorAll('[data-es=points]'))input.setAttribute('aria-pressed',String(+input.dataset.value===points));
  }
  if(f.dataset.kind==='resolve'){
    f.querySelector('#es-refund').textContent=paid>=0&&paid<=o.points && Number.isInteger(paid)?`退回发单人 ${o.points-paid} 积分`:'请核对支付积分。';
  }
}
function render(root,s,sub='') {
  const T=window.TT;
  const u=s.me.id, admin=sub==='admin'&&s.admin;
  if(current!==sub||focusUid!==u) {
    term=filter=journalTerm=viaTerm=toTerm='';historyFilter='all';
    if(focusUid!==u)AI={};
    current=sub;focusUid=u;
  }
  const o=s.escrow.orders.find(row=>row.id===sub);
  const body=['','owner','helper','mine'].includes(sub)?list(s,sub):
    sub==='new'?createPage(s):sub==='wallet'?journalPage(s,false):sub==='admin'?administrative(s):details(s,o);
  root.innerHTML=`<div class="es-app">${body}</div>`;
  const $=q=>root.querySelector(q);
  function update(){
    if($('#es-results'))filtered($('#es-results'),s,sub);
    if($('#es-admin'))$('#es-admin').innerHTML=adminOrders(s);
    if($('#es-ledger'))$('#es-ledger').innerHTML=journals(s,admin);
  }
  update();
  if(reorderId){
    const prev=s.escrow.orders.find(r=>r.id===reorderId&&r.owner===u&&r.closed);
    reorderId='';
    // Copy only this owner's task details; never copy the request key, time or approvals.
    const f=$('[data-kind=create]');
    if(prev && f){
      for(const key of ['title','pickup','dropoff','points','detail'])f.elements[key].value=prev[key];
      $('#parse-hint').textContent='已带入上次的需求。请重新核对时间、地点与积分，确认前不会发布。';
    }
  }
  validate($('form.es-form'),s,o);
  const countdown=$('[data-es-until]');
  if(countdown){
    function tick(){
      if(!countdown.isConnected)return;
      const left=Math.ceil(+countdown.dataset.esUntil-Date.now()/1000);
      countdown.textContent=left>0?`剩余 ${pad(Math.floor(left/60))}:${pad(left%60)}`:'本轮已截止';
      if(left>0)setTimeout(tick,1000);
    }
    tick();
  }
  root.oninput=e=>{
    const {name,id,form,value,type}=e.target;
    if(['es-query','es-search'].includes(id)){term=value;update()}
    if(id==='es-via'){viaTerm=value;update()}
    if(id==='es-to'){toTerm=value;update()}
    if(id==='es-ledger-query'){journalTerm=value;update()}
    if(form?.classList.contains('es-form')){
      if(form.dataset.kind==='create')form.dataset.edited='1';
      // An edit after consent requires confirmation of the revised terms.
      if(type!=='checkbox'||name==='short'){
        for(const box of form.querySelectorAll('[type=checkbox][required]'))box.checked=false;
      }
      validate(form,s,o);
    }
  };
  root.onchange=e=>{
    if(['es-filter','es-flow'].includes(e.target.id)){filter=e.target.value;update()}
    if(e.target.id==='es-kind'){historyFilter=e.target.value;update()}
  };
  root.onclick=async e=>{
    const el=e.target.closest('[data-es]');
    if(!el||busy)return;
    const k=el.dataset.es;
    if(k==='mask'){
      const hidden=el.getAttribute('aria-pressed')!=='true';
      el.closest('.es-balance').querySelectorAll('[data-funds]').forEach(cell=>{
        cell.textContent=hidden?'•••':cell.dataset.funds;
      });
      el.setAttribute('aria-label',hidden?'显示余额':'隐藏余额');
      el.setAttribute('aria-pressed',String(hidden));
      el.innerHTML=i(hidden?'eye-off':'eye',18);
      return;
    }
    if(k==='again'&&o?.closed&&o.owner===u){
      reorderId=o.id;
      T.go('escrow/new');
      return;
    }
    if(k==='minutes'||k==='points'){
      const field=el.form.elements[k==='minutes'?'deadline':'points'];
      field.value=k==='minutes'?localDate(Math.ceil(Date.now()/60000)*60+Number(el.dataset.value)*60):el.dataset.value;
      field.dispatchEvent(new Event('input',{bubbles:true}));
      return;
    }
    if(k==='export') {
      const data=journalRows(s,admin);
      download('积分流水',[['流水号','时间','账户ID','昵称','订单号','操作','可用变化'],...data.map(r=>[r.seq,fullDate(r.at),r.uid,r.nick,r.id,r.label,r.delta])]);
      return;
    }
    if(k==='orders'&&admin) {
      const data=auditRows(s);
      download('互助单',[['单号','名称','发单人','接单人','担保','支付','退回','状态','创建时间','约定时间','结束时间'],
        ...data.map(r=>[r.id,r.title,r.ownerName,r.helperName,r.points,r.paid,r.closed?r.points-r.paid:'',label[r.status],fullDate(r.created),fullDate(r.deadline),r.closed?fullDate(r.closed):''])]);
      return;
    }
    if(k==='back'){$('#es-action').innerHTML='';return}
    if(k==='advise'){
      const box=$('#es-advice');
      box.setAttribute('data-hold','');
      el.disabled=true;
      el.textContent='正在请求 DeepSeek 分析…';
      try {
        const reply=await T.ai('escrow',{id:o.id});
        if(box.isConnected && T.state.me?.id===u && T.state.escrow.orders.some(r=>r.id===o.id&&r.rev===o.rev)){
          AI[`${u}-${o.id}-${o.rev}`]=reply;
          box.innerHTML=`<p><strong>AI 生成 · </strong>${esc(reply)}</p>`;
        } else if(box.isConnected) T.render();
      } catch(err){
        if(box.isConnected&&T.state.me?.id===u){
          el.disabled=false;el.textContent='再次分析';T.toast(err.message);
        }
      }
      finally{box.removeAttribute('data-hold')}
      return;
    }
    if(o && Object.hasOwn(tasks,k)){
      $('#es-action').innerHTML=ask(k,o,s);
      $('#es-action').scrollIntoView({block:'nearest',behavior:'smooth'});
    }
  };
  root.onsubmit=async e=>{
    e.preventDefault();
    if(busy)return;
    const f=e.target, k=f.dataset.kind;
    if(!Object.hasOwn(tasks,k))return;
    const body=Object.fromEntries(new FormData(f));
    for(const flag of ['meet','spend','share','short'])if(flag in body)body[flag]=true;
    if(k==='claim'||k==='pass')body.wave=o.a2a.wave;
    if(k==='claim'){
      body.points=Number(body.points);
      body.deadline=f.elements.deadline.value===localDate(o.deadline)?o.deadline:Math.floor(new Date(body.deadline).getTime()/1000);
    }
    if(k==='create'){
      body.points=Number(body.points);
      body.deadline=Math.floor(new Date(body.deadline).getTime()/1000);
    } else {
      Object.assign(body,{id:o.id,rev:o.rev});
      if(k==='resolve')body.paid=Number(body.paid);
    }
    busy=true;
    const b=f.querySelector('button:not([type=button])');
    b.disabled=true;
    try{
      const result=await T.act('escrow/'+k,body);
      if(f.isConnected){
        const path=k==='pass'||(k==='decline'&&o.helper===u)?'escrow':'escrow/'+result.id;
        if(path==='escrow/'+sub)T.render(); else T.go(path);
        T.toast(k==='create'?'已发布，积分已冻结':k==='release'?(s.credit?'已结算，双方可独立互评':'放款成功，订单已结清'):'操作已记录');
      }
    } catch(err){
      T.toast(err.message);
      // TT.act refreshes the cached state even when the server rejects
      // a race; use the new revision rather than retrying an old approval.
      if(f.isConnected && o){
        const updated=T.state?.escrow?.orders.find(r=>r.id===o.id);
        if(updated?.rev!==o.rev || updated?.a2a?.wave!==o.a2a?.wave)T.render();
      }
    } finally {
      busy=false;b.disabled=false;
      if(f.isConnected)validate(f,s,o);
    }
  };
}
window.Escrow={render};
})();
