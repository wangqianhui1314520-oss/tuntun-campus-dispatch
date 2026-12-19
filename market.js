/* Campus storefront. Order authority always stays in the server-side state machine. */
(() => {
'use strict';
const {icon,esc}=TT, $=q=>document.querySelector(q);
const editionNames={all:'校园互助',11:'顺路带饭',12:'授权守护',13:'担保结算',14:'互评信用',15:'智能派单',16:'豚豚日记'};
const sections={
 '12':['guard/settings','每一次分享，都由你决定','分别确认支出、见面和位置。授权仅对本次请求有效。','shield-check','guard','授权会话'],
 '13':['escrow/wallet','每一分，都有去向','发单时冻结，收到后再放款。有分歧时可申请仲裁。','wallet','escrow/new','发起互助'],
 '14':['credit','互相评价，一起守信','履约和评价共同计分，双方互评后揭晓。信用只用于校园互助。','medal','credit/rules','查看信用规则'],
 '15':['lab','找到顺路的那几位','根据绕路、时间、意愿和信用排序，每轮最多邀请 3 位同学。','route','escrow/new','发起互助'],
 '16':['diary/story','今天的故事，交给豚豚','选择一种性格，为每次互助留下一页自己的日记。','book-heart','diary/pet','选择性格']
};
const links={
 home:['首页','house'], escrow:['接单大厅','shopping-bag'], 'escrow/new':['发起互助','circle-plus'], 'escrow/mine':['我的订单','receipt-text'], 'escrow/wallet':['积分账本','wallet'],
 guard:['授权守护','shield-check'],'guard/settings':['隐私设置','settings'],'guard/probes':['隐私自检','lock-keyhole'],
 lab:['智能派单','route'],'lab/live':['实单计轮','chart-column'],'lab/roster':['虚构同学','users-round'],
 credit:['信用站','medal'],'credit/lab':['模拟复盘','list-checks'],diary:['豚豚日记','book-heart'],'diary/story':['订单手记','book-open'], 'diary/pet':['性格设置','smile'],
 judge:['验收中心','layout-dashboard'], ops:['企业工作台','chart-column'],messages:['消息','message-circle'],more:['我的','circle-user-round']
};
function route(s,raw){
 const id=s.edition, p=raw.split('/')[0];
 if(['home','messages','more'].includes(p))return p;
 if(p==='ops'||(p==='judge'&&id==='all')||(p==='lab'&&(id==='all'||id==='15')))return raw;
 if(['guard','escrow','credit','diary'].includes(p)&&s[p])return raw;
 return 'home';
}
const title=(s,path)=>path==='home'?editionNames[s.edition]:(links[path]||links[path.split('/')[0]]||links.home)[0];
function mark(s){
 return `<a href="#home" class="tt-mark"><img src="/tuntun.svg" alt=""><b>豚豚</b><small>ONE</small>${s.edition!=='all'?`<em>${editionNames[s.edition]}</em>`:''}</a>`;
}
function anchor(k,cap){
 const [label,i]=links[k];return `<a href="#${k}" class="tt-nav-item">${icon(i,21)}${cap||label}${icon('chevron-right',16)}</a>`;
}
const companions=()=>`<button type="button" class="tt-nav-item" data-pilot="open">${icon('sparkles',21)}豚豚助手</button><a class="tt-nav-item" href="/companion#messages">${icon('message-circle',21)}好友消息</a><a class="tt-nav-item" href="/companion#me">${icon('settings',21)}账号与隐私</a>`;
function tools(s){
 return `${anchor('more','全部服务')+ (s.edition==='all'?anchor('judge'):'') + (s.escrow?anchor('escrow/wallet'):'') + (s.admin?anchor('ops'):'')}
 ${companions()}`;
}
function menu(s,path,mobile){
 const privacy=s.edition==='12', orders=privacy?'guard':'escrow/mine';
 const items=['home',orders,'messages','more'];
 if(!mobile)items.splice(1,0,privacy?'guard/probes':'escrow');
 const current=path===sections[s.edition]?.[0]?'home':items.includes(path)?path:
   /^(escrow|guard)\//.test(path)?orders:'more';
 return items.map(k=>{
  const [label,ic]=links[k];
  const t=k===orders?(privacy?'授权':mobile?'订单':'我的订单'):label;
  return `<a href="#${k}" class="mk-navlink" ${current===k?'aria-current="page"':''}>${mobile?icon(ic,21):''}<span>${t}</span></a>`;
 }).join('');
}
function shell(s,path,rows){
 const switcher=s.demo?`<button class="tt-switch" data-tt="switch" aria-label="切换体验身份">${icon('arrow-left-right',15)}<span>切换身份</span></button>`:'';
 return `<div class="tt-area"><header class="tt-top"><div class="mk-top">
 ${mark(s)}<nav aria-label="服务导航" class="mk-nav">${menu(s,path,false)}</nav>
 <div class="mk-account">
 ${(s.edition==='all'||s.edition==='11')&&path==='home'?`<button type="button" data-mk="spot" class="mk-spot" title="更换公共交接点">${icon('map-pin',16)}<span>${spot}</span>${icon('chevron-down',14)}</button>`:''}
 <button class="mk-helper" data-pilot="open">${icon('sparkles',16)} 问豚豚</button>${switcher}
 <button class="tt-icon" data-tt="todo" aria-label="全部待办">${icon('bell',21)}${rows.length?'<i></i>':''}</button>
 <button class="tt-user" data-tt="account" aria-label="我的账号"><span class="tt-head">${esc(s.me.nick.slice(0,1))}</span><b>${esc(s.me.nick)}</b>${icon('chevron-down',14)}</button></div>
 </div></header><div class="tt-wrap"><main id="tt-page"></main></div>
 <footer class="mk-footer"><span>${icon('shield-check',15)} ${s.demo?'体验账号':'账号版'} · ${s.escrow?'虚拟积分 · ':''}仅使用虚构资料</span>
 <a href="#${s.edition==='all'?'judge':'more'}">${s.edition==='all'?'六题验收中心':'全部服务'} ${icon('chevron-right',14)}</a></footer></div>
 <nav class="mk-mobile" aria-label="移动导航">${menu(s,path,true)}</nav>`;
}
function center(s,rows){
 const list=Object.keys(links).filter(k=>!['home','more','messages'].includes(k)&&route(s,k)===k&&(k!=='ops'||s.admin)&&(s.demo||k!=='lab/roster'));
 return `<div class="mk-profile">
 <div class="mk-welcome"><span class="tt-head">${esc(s.me.nick.slice(0,1))}</span><div><h1>${esc(s.me.nick)}</h1><p>${esc(s.me.bot)} · ${esc(s.me.style)}型</p></div>
 ${s.demo?'<button data-tt="switch" class="one-btn">切换身份</button>':'<button data-tt="logout" class="one-btn">退出登录</button>'}</div>
 <div class="mk-balances">${s.escrow?`<a href="#escrow/wallet"><b>${s.escrow.wallet.available}</b>可用积分</a><a href="#escrow/wallet"><b>${s.escrow.wallet.frozen}</b>担保中</a>`:''}
 ${s.credit?`<a href="#credit"><b>${s.credit.score}</b>互助信用</a>`:''}
 ${s.diary?`<a href="#diary"><b>${s.diary.entries}</b>日记篇数</a>`:''}
 <button data-tt="todo"><b>${rows.length}</b>我的待办</button></div></div>
 <section class="one-card"><h2>全部服务</h2><div class="mk-grid">${list.map(k=>anchor(k)).join('')}</div></section>
 <section class="one-card"><h2>我的同伴</h2><div class="mk-grid">${companions()}${!s.admin&&s.demo?`<a class="tt-nav-item" href="/enterprise#ops" target="_blank" rel="noopener">${icon("chart-column",21)}企业端体验</a>`:""}</div></section>`;
}
// The catalogue is a collection of request templates, not commercial offers.
// ID, label, section, pickup, minutes, effort points, sentence, descriptive line.
const menuItems=[
 [9,'照烧鸡腿饭','美食','二食堂',45,6,'带一份照烧鸡腿饭','热饭热菜'],
 [1,'冰拿铁','茶饮','咖啡店',30,5,'带一杯拿铁','课间咖啡'],
 [2,'代取快递','快递','菜鸟驿站',40,6,'取快递','顺路取件'],
 [0,'红烧牛肉面','美食','一食堂',40,7,'带一碗红烧牛肉面','食堂面档'],
 [4,'珍珠奶茶','茶饮','奶茶店',30,5,'带一杯奶茶','人气饮品'],
 [5,'打印讲义','打印','打印店',35,4,'打印一份讲义','上课必备'],
 [3,'热干面','美食','一食堂',30,5,'带一碗热干面','武汉风味'],
 [8,'借一把雨伞','借物','教学楼',25,4,'借一把雨伞','雨天应急'],
 [6,'鸡肉汉堡','美食','三食堂',35,6,'带一份鸡肉汉堡','轻松简餐'],
 [7,'冰柠檬茶','茶饮','奶茶店',25,4,'带一杯柠檬茶','清爽解渴']
];
const cats=['全部','美食','茶饮','快递','打印','借物'];
const spots=['图书馆东门','教学楼南门','实验楼大厅','体育馆南门','大学生活动中心','校南门','校东门','校西门'];
let expanded=false,who,spot,cat,query,sort,draft,typed;
function setUser(s){
 const next=s.me?.id||null;
 if(next===who)return;
 expanded=false;who=next;spot=spots[0];cat=cats[0];query='';sort='recommend';draft=null;typed='';
}
function art(id){
 const x=[0,50,100][id%3],y=[0,50,100][Math.floor(id/3)];
 return `<div aria-hidden="true" class="mk-image ${id===9?'rice':''}" style="--x:${x}%;--y:${y}%"><small class="mk-origin">${id===9?'餐品示意':'AI 生成'}</small></div>`;
}
function products(){
 const items=menuItems.filter(v=>(cat==='全部'||cat===v[2])&&[v[1],v[2],v[3],v[6],v[7]].join(' ').includes(query.trim()));
 if(sort!=='recommend')items.sort((a,b)=>a[sort==='points'?5:4]-b[sort==='points'?5:4]);
 return (expanded?items:menuItems.slice(0,4)).map(([id,name,kind,from,min,points,,hint])=>`<button type="button" class="mk-card" data-mk="choose" data-id="${id}" aria-label="选择${name}">
 ${art(id)}<div class="mk-info"><div class="mk-name">${name}</div>
 <div class="mk-desc"><span>${icon('map-pin',14)}${from}</span><span>${icon('clock',14)}${min} 分钟内</span></div>
 <div class="mk-cost"><span><strong>${points}</strong> 积分</span><i>${icon('plus',20)}</i></div></div></button>`).join('')||
 `<div class="mk-empty">${icon('search',24)} 暂无匹配的代取项目。<button data-mk="reset">显示全部</button><a href="#escrow/new">自己填写需求 →</a></div>`;
}
const hues=[['#ffac40','#ff5718'],['#54c2ff','#2664e2'],['#ffdb59','#f58d0e'],['#60e2c8','#0ba883'],['#ae99ff','#6155ed'],['#ff99b7','#f04a76']];
let serial=0;
function stamp(n){
 const [light,dark]=hues[n],id='art'+(++serial),fill=`fill="url(#${id})"`;
 const art=[
 `<path d="M11 33C12 20 21 11 35 11s23 9 24 22z" fill="#ffe4aa"/><path d="M10 33h49c0 11-7 20-15 22v3H25v-3c-10-4-14-13-15-22z" ${fill}/><rect x="7" y="30" width="55" height="7" rx="3.5" fill="#ff8030"/><path d="M21 24c1-4 6-8 12-8" stroke="#fff" stroke-width="5" stroke-linecap="round"/><path d="M42 26 53 5M49 27 62 10" stroke="#91451e" stroke-width="4.5" stroke-linecap="round"/><path d="M18 40q2 7 8 9" stroke="#ffce94" stroke-width="4" stroke-linecap="round" fill="none"/>`,
 `<path d="m33 4 23 9q3 1 3 5v11q-1 19-26 31Q9 49 9 30V18q0-4 3-5z" ${fill}/><path d="m33 8 2 48Q13 46 13 28V16z" fill="white" opacity=".14"/><path d="M22 31l8 8 14-17" fill="none" stroke="#fff" stroke-width="6" stroke-linecap="round" stroke-linejoin="round"/>`,
 `<rect x="6" y="14" width="47" height="42" rx="9" fill="#e48904" transform="rotate(-9 6 14)"/><rect x="7" y="14" width="50" height="40" rx="9" fill="#ffeb9b" transform="rotate(-5 7 14)"/><rect x="6" y="17" width="54" height="40" rx="9" ${fill}/><path d="M13 22h21" stroke="#ffec98" stroke-width="3" stroke-linecap="round"/><rect x="38" y="29" width="24" height="15" rx="6" fill="#fff5da"/><circle cx="46" cy="36.5" r="3.2" fill="#e68f13"/>`,
 `<path d="m17 36-6 22 10-2 6 7 8-18 7 18 6-7 10 2-8-22" fill="#159c84"/><circle cx="34" cy="27" r="24" ${fill}/><circle cx="34" cy="27" r="19.5" fill="none" stroke="white" opacity=".45" stroke-width="2"/><path d="m34 12 4.8 9.4 10 1.5-7.4 7.1 1.9 10.3-9.3-4.9-9.1 4.9 1.7-10.3-7.4-7.1 10-1.5z" fill="white"/>`,
 `<path d="M9 16 26 9l14 7 16-6 1 38-17 7-15-7-16 7z" fill="#d7ceff"/><path d="M25 10v38l15 7V16z" fill="#bfb2fe"/><path d="M7 45h35q13 2 15-10" fill="none" stroke="#8272ed" stroke-width="4" stroke-linecap="round" stroke-dasharray="3 7"/><path d="M18 21a17 17 0 1 1 34 0q0 13-17 27-17-16-17-27" ${fill}/><circle cx="35" cy="21" r="7.5" fill="white"/>`,
 `<rect x="10" y="7" width="45" height="52" rx="8" fill="#c74779"/><rect x="14" y="8" width="43" height="48" rx="7" fill="#ffe1ec"/><rect x="11" y="4" width="45" height="48" rx="8" ${fill}/><path d="m21 6 0 44" stroke="white" opacity=".45" stroke-width="2.5"/><path d="M38 24c-7-10-18 3 0 13 18-10 7-23 0-13" fill="white"/><path d="M42 51h8v12l-4-3-4 3z" fill="#ed5683"/>`
 ][n];
 return `<svg class="stamp" viewBox="0 0 68 67" aria-hidden="true"><defs><linearGradient id="${id}" x1=".3" y1="0" x2=".65" y2="1"><stop stop-color="${light}"/><stop offset="1" stop-color="${dark}"/></linearGradient></defs>${art}</svg>`
}
const allModules=[
 ['escrow/new','顺路带饭','带饭'],['guard/settings','隐私守护','隐私'],['escrow/wallet','积分账本','积分'],
 ['credit','互助信用','信用'],['lab','智能匹配','匹配'],['diary','豚豚日记','日记']
];
function quick(s){
 const indices=s.edition==='all'?[0,1,2,3,4,5]:[0,2,3];
 const entries=indices.map(n=>{
  const [path,title,short]=allModules[n];
  return `<a href="#${path}">${stamp(n)}<b>${title}</b><em>${short}</em></a>`;
 });
 if(s.edition==='11')entries.push(`<a href="#escrow/mine"><i class="mk-receipt">${icon('receipt-text',31)}</i><b>我的订单</b><em>订单</em></a>`);
 return `<nav class="mk-shelf" aria-label="常用服务">${entries.join('')}</nav>`
}
function progress(s,status){
 // No simulated tracking, locations or ETA. Read only the authorised order projection.
 const active=s.escrow.orders.filter(o=>!o.closed&&(o.owner===who||o.helper===who||o.a2a?.invited));
 const o=active.find(x=>x.status!=='disputed'&&!x.a2a?.invited)||active[0];
 const head=(label,href,more)=>`<div class="mk-bar"><h2>${label}</h2><a href="#${href}">${more}${icon('chevron-right',15)}</a></div>`;
 if(!o){
  const wallet=s.escrow.wallet;
  return head('我的互助','escrow/mine','全部订单')+`<div class="mk-live mk-first">
    <a href="#escrow/wallet"><i>${icon('wallet',23)}</i><span>可用积分<b>${wallet.available}</b></span><span>担保冻结<b>${wallet.frozen}</b></span>${icon('chevron-right',15)}</a>
    <div class="mk-steps"><span>填写需求</span><i></i><span>本人授权</span><i></i><span>确认收件</span></div>
    <a class="mk-start" href="#escrow/new">${icon('plus',17)} 发起互助</a></div>`
 }
 const phases=['open','claimed','agreed','picked','arrived','received'];
 const index=phases.indexOf(o.status), labels=index<2?['发出邀请','确认接单','取件','送达']:['已接单','取件','送达','结算'];
 const step= Math.max(0,index<2?index:index-2);
 const date=new Date(o.deadline*1000),time=date.toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false});
 const eta=(date.toDateString()!==new Date().toDateString()?(date.getMonth()+1)+'/'+date.getDate()+' ':'')+time;
 const label=o.a2a?.invited?'待回应':status[o.status];
 const stage=labels.map((t,k)=>`<span class="${k===step?'now':k<step?'done':''}"><i>${k===step?icon(o.status==='picked'?'bike':'clock',17):k<step?icon('check',11):''}</i>${t}</span>`).join('');
 return head('进行中','escrow/mine','全部订单')+`<a class="mk-live" href="#escrow/${esc(o.id)}">
  <div class="mk-summary"><i>${icon(index<0?'scale':o.status==='picked'?'bike':'package',24)}</i>
  <div><b>${esc(o.title)}</b><small>${esc(o.pickup)} → ${esc(o.dropoff)}</small></div><em>${esc(label)}</em></div>
  ${index<0?'<p>积分仍在担保中，等待管理员处理。</p>':`<div class="mk-timeline">${stage}</div>`}
  <div class="mk-due">${index>=0&&index<4?`<span>约定 <b>${esc(eta)}</b> 前送达</span>`:`<span>担保 <b>${o.points}</b> 积分</span>`}<strong>查看进度 ${icon('chevron-right',15)}</strong></div></a>`
}
function filters(){
 return `<div class="mk-toolbar" id="mk-options">
 <div class="mk-cats" aria-label="筛选分类">${cats.map(c=>`<button data-mk="filter" data-cat="${c}" aria-pressed="${cat===c}">${c}</button>`).join('')}</div>
 <label class="mk-find">${icon('search',16)}<input id="mk-query" type="search" maxlength="40" value="${esc(query)}" placeholder="搜服务或地点" aria-label="搜索代取服务"></label>
 <label class="mk-sort">${icon('sliders-horizontal',15)}<select id="mk-sort" aria-label="代取排序">${[['recommend','综合排序'],['points','积分优先'],['time','时间优先']].map(([v,t])=>`<option value="${v}" ${sort===v?'selected':''}>${t}</option>`).join('')}</select></label>
 </div>`
}
function market(s,status){
 const h=new Date().getHours(),greet=h<6?'夜深了':h<11?'早上好':h<14?'中午好':h<18?'下午好':'晚上好';
 return `<section class="tt-hero mk-hero"><div class="mk-content">
 <div class="mk-hi">${icon(h>=18||h<6?'moon':'sun',19)} <span>${greet}，${esc(s.me.nick)}</span></div>
 <h1><span>今天</span>需要<em>帮什么忙</em>？</h1>
 <form id="mk-ask" class="one-inline">${icon('sparkles',21)}<input name="task" maxlength="200" value="${esc(typed)}" aria-label="一句话求助" aria-describedby="mk-notice" placeholder="帮我从二食堂带份鸡腿饭…" autocomplete="off"><button>生成任务卡 ${icon('arrow-right',17)}</button></form>
 <div class="mk-suggest"><span>试试</span>${['代取快递','带杯咖啡','带份午饭'].map((t,i)=>`<button data-mk="example" data-id="${[2,1,9][i]}">${t}</button>`).join('')}</div>
 <small id="mk-notice" class="mk-ai-note">由 DeepSeek 解析需求，仅填写公共地点，勿输入隐私。</small>
 </div><img class="mk-rider" alt="骑着小黄车的豚豚" src="/rider.png" fetchpriority="high"><small class="mk-origin">AI 生成</small></section>
 ${quick(s)}
 <div class="mk-floor ${expanded?'expanded':''}">
 <section class="mk-store"><div class="mk-bar"><h2>${expanded?'全部互助':'常用互助'}</h2>
 <button data-mk="catalogue" aria-expanded="${expanded}" aria-controls="mk-options">${expanded?'收起筛选':'查看全部'} ${icon(expanded?'chevron-up':'chevron-right',16)}</button></div>
 ${filters()}<div class="mk-products">${products()}</div></section>
 <section class="mk-status">${progress(s,status)}</section></div>
 <p class="mk-legal">虚拟积分仅用于互助担保，不含餐品费用。餐品需提前下单，双方确认后才可交接。</p>`;
}
function home(root,s,rows,status){
 const info=sections[s.edition];
 if(!info){root.innerHTML=market(s,status);return}
 const [path,main,desc,ic,cta,label]=info;
 const [area,sub='']=path.split('/');
 root.innerHTML=`<section class="mk-intro"><i>${icon(ic,32)}</i><div><h1>${main}</h1><p>${desc}</p></div><a href="#${cta}">${label} ${icon('arrow-right',17)}</a></section><div id="feature"></div>`;
 const target=root.querySelector('#feature');
 if(['lab','guard'].includes(area))target.innerHTML=One.render(area,s,sub);
 else ({credit:window.Credit,diary:window.Diary,escrow:window.Escrow})[area].render(target,s,sub);
}
function finish(root,s,path){
 const current=path==='home'?sections[s.edition]?.[0]:path;
 for(const a of root.querySelectorAll('.one-tabs a'))if(a.hash==='#'+current)a.setAttribute('aria-current','page');
 if(current&&['guard','lab','ops'].includes(current.split('/')[0])&&path!=='home'){
  root.insertAdjacentHTML('afterbegin',`<h1 class="mk-page-heading">${links[current.split('/')[0]][0]}</h1>`);
 }
}
function queue(text,detail='',task=null){
 const card=$('[data-kind=create]');
 if(card&&(card.dataset.edited||card.elements.title.value||$('[data-form=parse]')?.elements.text.value)){
  if(!confirm('用新草稿替换当前互助单？你需要重新核对并授权。'))return;
 }
 draft={text,detail,who,task};typed='';TT.go('escrow/new');
}
function fillDraft(s){
 if(!draft||draft.who!==s.me.id)return;
 const f=$('[data-form=parse]'),a=$('[data-kind=create]');
 if(!f||!a)return;
 const {text,detail,task}=draft;draft=null;
 f.elements.text.value=text;
 if(a.elements.detail)a.elements.detail.value=detail;
 if(task)One.fillTask(task);
 else f.requestSubmit();
}
function phrase(item,to=spot,n=1){
 const [,,kind,from,min,points,task]=item;
 return `帮我从${from}${task.replace('一',String(n))}，${min}分钟内送到${to}，跑腿费${points}积分`;
}
function choose(item){
 const [id,name,kind,from,min,pts,,hint]=item;
 const food=['美食','茶饮'].includes(kind),many=food||kind==='打印';
 TT.sheet('确认代取需求',`<form id="mk-config" data-id="${id}">
 <div class="mk-selected">${art(id)}<div><small>${hint} · ${from}</small><h3>${name}</h3><strong>${pts} 积分</strong></div></div>
 ${many?`<div class="mk-options"><b>数量</b><div class="mk-count"><button type="button" aria-label="减少" data-mk="minus" disabled>−</button><output>1</output><button type="button" aria-label="增加" data-mk="plus">+</button></div></div>`:''}
 <label class="mk-options"><b>交接点</b><select name="dest">${spots.map(t=>`<option ${t===spot?'selected':''}>${t}</option>`).join('')}</select></label>
 <div class="mk-options"><b>期望送达</b>${min} 分钟内</div>
 <label class="mk-note">给同学的备注<input name="note" maxlength="50" placeholder="选填，不要填写取件码或私人信息"></label>
 <p>${food?'已自行下单，仅代取，不含餐费。':''}下一步可修改任务卡，确认前不扣积分。</p>
 <p>需求和公共取送点将发给 DeepSeek 生成任务卡，备注不会发送给模型。</p>
 <button class="mk-submit" type="submit">生成任务卡 ${icon('arrow-right',17)}</button></form>`);
}
function updateList(){
 const results=$('.mk-products');
 if(results)results.innerHTML=products();
}
const find=b=>menuItems.find(v=>v[0]===Number(b.dataset.id));
document.addEventListener('input',e=>{
 if(e.target.id==='mk-query'){query=e.target.value;updateList()}
 if(e.target.name==='task'&&e.target.closest('#mk-ask'))typed=e.target.value;
});
document.addEventListener('change',e=>{
 if(e.target.id==='mk-sort'){sort=e.target.value;updateList()}
});
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-mk]');if(!b)return;
 const k=b.dataset.mk;
 if(k==='catalogue'){
  expanded=!expanded;
  const floor=b.closest('.mk-floor');
  floor.classList.toggle('expanded',expanded);
  b.setAttribute('aria-expanded',String(expanded));
  b.innerHTML=(expanded?'收起筛选':'查看全部')+icon(expanded?'chevron-up':'chevron-right',16);
  floor.querySelector('h2').textContent=expanded?'全部互助':'常用互助';
  updateList();
  floor.scrollIntoView({block:'start'});return
 }
 if(k==='choose')return choose(find(b));
 if(k==='filter'||k==='reset'){
  cat=b.dataset.cat||'全部';
  if(k==='reset')query=$('#mk-query').value='';
  document.querySelectorAll('[data-mk=filter]').forEach(el=>el.setAttribute('aria-pressed',String(el.dataset.cat===cat)));
  updateList();
 }else if(k==='example'){
  const input=$('#mk-ask input');typed=input.value=phrase(find(b));input.focus();input.select()
 }else if(k==='spot'){
  TT.sheet('选择公共交接点',`<p class="tt-sub">代取时默认送到这里。虚构地点，不读取定位。</p><div class="mk-spots">${spots.map(t=>`<button data-mk="place" data-place="${t}" aria-pressed="${t===spot}">${icon('map-pin',17)}${t}${t===spot?icon('check',17):''}</button>`).join('')}</div>`);
 }else if(k==='place'){
  spot=b.dataset.place;$('#tt-pop').close();TT.render()
 }else if(k==='plus'||k==='minus'){
  const output=$('#mk-config output'),n=Math.max(1,Math.min(9,Number(output.value)+(k==='plus'?1:-1)));
  output.value=n;$('[data-mk=plus]').disabled=n===9;$('[data-mk=minus]').disabled=n===1;
 }
});
document.addEventListener('submit',e=>{
 const f=e.target;
 if(f.id==='mk-ask'){
  e.preventDefault();
  const t=f.elements.task.value.trim();
  if(t)queue(t);else TT.go('escrow/new');
 }
 if(f.id==='mk-config'){
  e.preventDefault();
  const item=find(f),num=Number(f.querySelector('output')?.value||1);
  spot=f.elements.dest.value;
  const note=f.elements.note.value.trim();
  queue(phrase(item,spot,num),[item[1]+(num>1?' × '+num:''),['茶饮','美食'].includes(item[2])?'已下单，仅代取':'',note].filter(Boolean).join('；'));
 }
});
window.Market={queue,title,route,tools,home,center,mark,shell,finish,setUser,fillDraft};
})();









