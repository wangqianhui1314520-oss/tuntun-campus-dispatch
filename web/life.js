(()=>{
'use strict';
const $=s=>document.querySelector(s), esc=s=>String(s??'').replace(/[<>&"']/g,c=>'&#'+c.charCodeAt(0)+';');
const shapes={
 home:'M3 10 12 3l9 7v10a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z',
 help:'M20 11c-1.6 2.5-4.3 4.3-8 7-4-3-8.8-6-8.8-10a4.8 4.8 0 0 1 8.8-2.6A4.8 4.8 0 0 1 20.8 8c0 1-.2 2-.8 3ZM6 21h12',
 orders:'M5 3h14v18l-3.5-2-3.5 2-3.5-2L5 21ZM9 8h6m-6 5h5',
 me:'M16.5 7.5a4.5 4.5 0 1 1-9 0 4.5 4.5 0 0 1 9 0ZM4 21a8 6 0 0 1 16 0',
 pin:'M19 10c0 5-7 11-7 11S5 15 5 10a7 7 0 1 1 14 0ZM14 10a2 2 0 1 1-4 0 2 2 0 1 1 4 0Z',
 arrow:'M4 12h16m-6-6 6 6-6 6',right:'m9 5 7 7-7 7',back:'M20 12H4m7-7-7 7 7 7',swap:'M3 8h17l-4-4M21 16H4l4 4',
 time:'M21 12a9 9 0 1 1-18 0 9 9 0 0 1 18 0ZM12 7v5l3 2',
 close:'m6 6 12 12M6 18 18 6',spark:'M10 4l2.4 6L19 13l-6.6 2.4L10 22l-2.4-6.6L1 13l6.6-3ZM19 2v6m-3-3h6',
 edit:'m15 5 4 4M5 15 17 3a1.5 1.5 0 0 1 2 0l2 2a1.5 1.5 0 0 1 0 2L9 19l-6 2ZM14 20h7',
 chat:'M21 11a9 8 0 1 1-16 5l-2 4 5-2M8 11h.1m4 0h.1m4 0h.1',
 check:'m4 12 5 5L20 6',plus:'M5 12h14M12 5v14',window:'M3 5h18v14H3ZM3 9h18M12 9v10',
 qr:'M3 3h6v6H3zm12 0h6v6h-6zM3 15h6v6H3zm12 0h2v2h-2zm6 0v6h-6',
 shield:'m12 2 8 3v6q0 6-8 11-8-5-8-11V5zM8 11l3 3 5-5',list:'M4 6h16M4 12h16M4 18h16',
 send:'M2 10 22 2l-8 20-3-9zM11 13 22 2',refresh:'M21 4v6h-6M3 20v-6h6M20 10a8 8 0 0 0-15-3m-1 7a8 8 0 0 0 15 3'
};
const ico=(key,n=20)=>`<svg width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="${shapes[key]}"/></svg>`;
const types=['带饭','取件','打印','借物','其他'],files=['food','parcel','print','borrow','more'],names=['帮我带饭','代取快递','打印送达','借个物品','其他帮忙'];
const stateNames={waiting:'等待接单',accepted:'已接单',moving:'配送中',delivered:'待确认',done:'已完成',cancelled:'已取消',expired:'已过期'};
const active=o=>['accepted','moving','delivered'].includes(o.status),ongoing=o=>active(o)||o.status==='waiting';
const main=$('#page'),dlg=$('#popup');
if(location.hash.startsWith('#join=')){sessionStorage.setItem('tt_join',location.hash.slice(6));history.replaceState(null,'',location.pathname+'#help')}
const join=sessionStorage.getItem('tt_join')||'';
let S,page,oid,seq=0,busy=false,poll=false,toastTimer,filter='all',role='all',category='all',draft={},version='',textDraft='',offline=false,serverOffset=0;
const picture=(kind)=>`<img class="kind" src="/${files[types.indexOf(kind)]||'more'}.svg" alt="">`;
const avatar=(idx,sz=44)=>`<span class="avatar c${idx}" style="--sz:${sz}px"><svg width="100%" height="100%" viewBox="0 0 52 52" aria-hidden="true"><path d="M2 52q6-16 24-15 19-1 24 15" fill="currentColor"/><path d="M11 21Q8 4 26 4t15 17v6q-1 14-15 14T11 27" fill="${['#ffdfb8','#ffebcc','#f5c295'][idx%3]}"/><path d="${['M9 25Q3 5 20 5Q32-3 40 6Q47 14 41 25L37 15Q28 20 18 14Z','M11 27Q4 8 16 7Q21-4 32 5Q49 5 41 28L37 16 29 20 30 15 16 18Z','M9 30Q-1 7 21 4T42 30L35 16Q19 22 16 16L14 30Z'][idx%3]}" fill="#303042"/><g fill="#25283c"><circle cx="20" cy="25" r="1.65"/><circle cx="32" cy="25" r="1.65"/></g><path d="M22 31q4 4 8 0" stroke="#bc623e" stroke-width="1.8" stroke-linecap="round" fill="none"/><path d="M16 29h2m16 0h2" stroke="#ffa695" stroke-width="3" stroke-linecap="round"/></svg></span>`;
const button=(action,label,cl='mutebtn',extra='')=>`<button type="button" class="${cl}" data-act="${action}" ${extra}>${label}</button>`;
const options=(arr,value)=>arr.map(x=>`<option ${x===value?'selected':''}>${esc(x)}</option>`).join('');
const point=(k,label,val)=>`<label class="point"><span><i class="dot ${k}"></i>${label}</span><select name="${k}" required><option value="">请选择地点</option>${options(S.places,val)}</select></label>`;
const localTime=ms=>{let d=new Date(ms);return new Date(ms-d.getTimezoneOffset()*60000).toISOString().slice(0,16)};
const now=()=>Date.now()+serverOffset;
const eta=o=>o.deadline.slice(0,10)===localTime(now()).slice(0,10)?'今天 '+o.deadline.slice(-5):o.deadline.slice(5);
const invites=()=>S.orders.filter(o=>o.side==='invite'),mine=()=>S.orders.filter(o=>o.side!=='invite');
const current=()=>S.orders.find(x=>x.id===oid);
const toast=msg=>{let t=$('#flash');t.textContent=msg;t.classList.add('show');clearTimeout(toastTimer);toastTimer=setTimeout(()=>t.classList.remove('show'),3600)};
function popup(title,body){dlg.innerHTML=`<div class="between"><h2 id="pop-title">${title}</h2>${button('close',ico('close'),'iconbtn','aria-label="关闭"')}</div>${body}`;if(!dlg.open)dlg.showModal()}
function confirm(title,body,buttonText,action){popup(title,`<p class="copy">${body}</p><div class="end">${button('close','返回')}${button(action,buttonText,'primary')}</div>`)}
async function call(data,path='live'){
 const r=await fetch('/api/'+path,{signal:window.AbortSignal?.timeout?.(path==='parse'?26000:12000),method:'POST',headers:{'Content-Type':'application/json','X-Join':join},body:JSON.stringify(data),cache:'no-store'});
 let obj=await r.json();if(!r.ok)throw Error(obj.error||'服务暂不可用');return obj
}
function nav(){
 const m=S.me;$('#brand').textContent=S.brand;
 $('#nav').innerHTML=[['home','首页'],['help','帮忙接单'],['orders','我的订单'],['me','我的']].map(([k,t])=>`<a href="#${k}" class="${(page==='detail'?'orders':page)===k?'selected':''}">${ico(k)}${t}${k==='help'&&invites().length?'<b class="cnt">'+invites().length+'</b>':''}</a>`).join('');
 $('#identity').innerHTML=avatar(m.avatar,34)+`<b>${esc(m.name)}</b>${ico('right',15)}`;
 $('#bottom').innerHTML=`<span>${ico('shield',15)} 校园互助 · 请勿公开个人联系方式</span>${S.peer?'':'<a href="/admin" target="_blank" rel="noopener">企业工作台</a>'}`;
 document.title=({home:'发起求助',help:'帮忙接单',orders:'我的订单',me:'个人账户',detail:'订单详情'}[page]||'互助')+' · '+S.brand;
}
function card(o,compact=false){
 const side=o.side==='owner',inv=o.side==='invite';
 return `<article class="order ${compact?'compact':''}"><a href="#detail/${o.id}" class="orderBody"><div class="between"><b class="line">${picture(o.kind)} ${esc(o.kind)} <small>${side?'我发起的':inv?'来自 '+esc(o.owner):'我帮忙的'}</small></b><span class="status ${o.status}">${inv?'邀请你接单':stateNames[o.status]}</span></div><h3>${esc(o.text)}</h3><div class="trip"><span><i class="dot start"></i>${esc(o.start)}</span>${ico('arrow',17)}<span><i class="dot end"></i>${esc(o.end)}</span></div><div class="between muted"><span class="line">${ico('time',15)} ${eta(o)} 前</span>${o.helper?`<span>${side?esc(o.helper)+' 帮忙':'已接此单'}</span>`:o.status==='waiting'&&!inv?`<span>${o.pending?o.pending+' 人待回应':'正在匹配'}</span>`:''}</div>
 ${inv?`<p class="why">${esc(o.why)}<br>请在 ${esc(o.respondBy)} 前回应</p>`:''}</a>
 <div class="between cardActions">${inv?button('pass','暂不方便','link','data-key="'+o.id+'"'):`<small>${o.messages.length?'有 '+o.messages.length+' 条留言':o.created.slice(5)}</small>`}${inv?button('askclaim','我来帮忙 '+ico('arrow',16),'primary','data-key="'+o.id+'"'):`<a class="link" href="#detail/${o.id}">查看进度 ${ico('right',15)}</a>`}</div></article>`
}
function dock(){
 let activeList=mine().filter(ongoing);
 return `<div class="panel activity"><div class="between"><h2>当前订单${activeList.length?`<small>${activeList.length}</small>`:''}</h2><a href="#orders" class="sub">全部订单 ${ico('right',15)}</a></div>
 ${activeList.length?activeList.slice(0,3).map(o=>card(o,true)).join(''):`<div class="empty mini"><div class="paper">${ico('orders',39)}</div><b>还没有进行中的订单</b><small>发布求助后，在这里查看接单进度</small></div>`}</div>
 <div class="helpAd"><div class="between"><div><h2>我也来搭把手</h2><p>${invites().length?invites().length+' 份邀请等你回应':'看看有没有顺路的求助'}</p></div><span class="heart">${ico('help',34)}</span></div><a href="#help" class="dark">帮忙接单 ${ico('arrow',18)}</a></div>`
}
function home(){
 return `<section class="banner"><div class="heroText"><span class="eyebrow">${ico('pin',16)} 校园互助站</span><h1>有事，找个搭子<span>！</span></h1><p>带饭、取件、打印，找顺路的人帮忙</p></div><img src="/courier.svg" alt=""></section>
 <section class="categories">${names.map((n,i)=>`<button data-act="kind" data-index="${i}">${picture(types[i])}<span>${n}</span></button>`).join('')}</section>
 <div class="columns homecols"><section class="panel request"><div class="between"><h2><i></i>发布求助</h2>${S.ai.enabled?`<label class="aiLabel">${ico('spark',16)} Kimi 智能填写<input type="checkbox" id="useAi" checked><i></i></label>`:'<small>本地填写</small>'}</div>
 <div class="writing"><textarea aria-label="求助内容" id="want" placeholder="想请搭子帮什么忙？比如：帮我从一食堂带份午饭到图书馆，半小时内送到。" maxlength="300">${esc(draft.text)}</textarea><div class="between"><span class="sub" id="count">${draft.text?.length||0}/300</span>${button('clear','清空','link')}</div></div>
 <div id="aiNotice" class="sub">${S.ai.enabled?'开启后会将求助内容和地点列表发送至 Kimi，发布前可修改。':'取送地点和时间可在下一步确认。'}</div>
 <div class="between startRow"><span class="line">${ico('shield',16)} 只邀请在线且愿意帮忙的人</span>${button('preview','填写订单 '+ico('arrow',19),'primary big')}</div></section>
 <aside class="stack" id="activity">${dock()}</aside></div>`
}
function orderForm(t){
 draft.text=t.text;draft.token=cryptoId();
 let date=localTime(now()+3600000);
 let warning='';
 if(t.deadline&&!t.inferred?.includes('截止时间')){
   date=localTime(now()).slice(0,11)+t.deadline;
   if(/明天|明早|明晚/.test(t.text)||new Date(date).getTime()<now()&&/(小时|分钟|一刻钟).{0,2}(内|后)/.test(t.text))date=localTime(now()+86400000).slice(0,11)+t.deadline;
   if(new Date(date).getTime()<now())warning='这个时间已经过去，请改选送达时间。'
 }
 const est=t.parser?.source==='kimi'?'Kimi 已填写':('本地填写'+(t.parser?.note?' · '+t.parser.note:''));
 popup('确认互助订单',`<form id="publish"><p class="summary">${esc(t.text)}</p><div class="note">${esc(est)} · 请核对后发布</div>
 <label>互助类型<select name="kind">${options(types,draft.kind||t.kind)}</select></label>
 <div class="formgrid">${point('start','取件地点',t.start)}${point('end','送达地点',t.end)}</div>
 <label>期望送达时间<input name="due" type="datetime-local" required value="${date}" min="${localTime(now())}"></label>
 <div class="quick">${[30,60,120].map(n=>button('preset',n===30?'30 分钟内':n/60+' 小时内','mutebtn',`data-n="${n}"`)).join('')}</div>
 <p class="hint" id="dueNote">${warning}</p><p class="sub">发布后等待其他账号接单。接单前可取消，平台不收款。</p>
 <div class="end">${button('close','返回修改')}<button type="submit" class="primary">确认发布 ${ico('send',17)}</button></div></form>`)
}
const cryptoId=()=>Array.from(crypto.getRandomValues(new Uint8Array(16)),x=>x.toString(16).padStart(2,'0')).join('');
function chips(list,selected,action){return `<div class="chips">${list.map(([k,t])=>button(action,esc(t),selected===k?'chip on':'chip','data-key="'+k+'"')).join('')}</div>`}
function empty(title,msg,action=''){return `<div class="empty"><div class="paper">${ico('orders',38)}</div><b>${title}</b><small>${msg}</small>${action}</div>`}
function hall(){
 const m=S.me,items=invites().filter(o=>category==='all'||o.kind===category);
 const running=mine().find(o=>o.side==='helper'&&active(o));
 return `<div class="pageTitle"><div><h1>帮忙接单</h1><p>${m.available?'接单后请按时送达。':'开启接单，查找顺路的求助。'}</p></div>${button('refresh',ico('refresh',18)+' 刷新')}</div>
 <div class="hallBar"><div class="line">${avatar(m.avatar,52)}<div><h2>${esc(m.name)} · ${m.busy?'帮忙中':m.available?'接单中':'休息中'}</h2><div class="sub">${esc(m.place)} → ${esc(m.dest)}　·　可用 ${m.minutes} 分钟　${button('profile','修改路线','link')}</div></div></div>${button('willing',m.available?'暂停接单':'开启接单',m.available?'light':'dark')}</div>
 ${running?`<h2 class="sectionHead">我正在帮忙</h2>${card(running)}`:''}
 <div class="between sectionHead"><h2>接单邀请 <small>${invites().length}</small></h2><span class="online">自动更新</span></div>${chips([['all','全部'],...types.map(x=>[x,x])],category,'category')}
 ${items.length?`<div class="tilegrid">${items.map(o=>card(o)).join('')}</div>`:empty(!m.available?'开启接单，顺路帮个忙':m.busy?'先完成手上的订单':'暂时没有合适的邀请',!m.available?'开启后，将根据路线、时间、意愿和信用为你匹配。':'你发布的订单不会出现在这里。有新邀请时将自动显示。',m.available?'':button('willing','开启接单','primary'))}`
}
function orders(){
 let rows=mine().filter(o=>(role==='all'||o.side===role)&&(filter==='all'||(filter==='active'?active(o):filter==='closed'?['cancelled','expired'].includes(o.status):o.status===filter)));
 return `<div class="pageTitle"><div><h1>我的订单</h1><p>查看我发起的求助和接下的任务。</p></div><a class="primary" href="#home">${ico('plus',17)} 发起求助</a></div>
 <div class="between filters">${chips([['all','全部'],['waiting','待接单'],['active','进行中'],['done','已完成'],['closed','已关闭']],filter,'filter')}<select aria-label="订单角色" id="role">${[['all','全部角色'],['owner','我发起的'],['helper','我帮忙的']].map(([v,t])=>`<option value="${v}" ${v===role?'selected':''}>${t}</option>`).join('')}</select></div>
 ${rows.length?`<div class="tilegrid">${rows.map(o=>card(o)).join('')}</div>`:empty('这里还没有订单','换个筛选条件，或发起一条新求助。','<a class="primary" href="#home">去发布</a>')}`
}
function personal(){
 const m=S.me;
 return `<div class="pageTitle"><h1>个人账户</h1>${button('guide',ico('list',16)+' 使用引导')}</div><div class="columns"><div class="stack">
 <section class="panel"><div class="between"><div class="line">${avatar(m.avatar,64)}<div><h2>${esc(m.name)}</h2><small>${m.username?'账号 · '+esc(m.username):'设备账户 · '+m.id.slice(-6).toUpperCase()}</small></div></div>${button('profile',ico('edit',15)+' 编辑资料')}</div>
 <div class="numbers"><a href="#orders" data-act="asked"><b>${m.asked}</b>完成求助</a><a href="#orders" data-act="helped"><b>${m.helped}</b>帮忙完成</a><span><b>${m.credit}</b>互助信用</span></div></section>
 <div class="panel"><div class="between"><h2>接单设置</h2>${button('willing',m.available?'暂停接单':'开启接单',m.available?'dark':'primary')}</div><dl><dt>顺路路线</dt><dd>${esc(m.place)} → ${esc(m.dest)}</dd><dt>可用时间</dt><dd>${m.minutes} 分钟</dd><dt>偏好</dt><dd>${m.likes.length===types.length?'不限':m.likes.map(esc).join('、')||'不限'}</dd><dt>接单意愿</dt><dd>${m.will>=95?'尽量帮忙':m.will>=70?'有空就接':'偏好顺路'}</dd></dl>
 <a class="dark wide" href="#help">我来帮忙接单 ${ico('arrow',17)}</a></div></div>
 <aside class="stack"><div class="panel"><h2>账户管理</h2><p class="copy">${m.username?'使用账号密码可在本机其他浏览器找回订单。':'当前身份保存在本浏览器。'+(S.peer?'清除浏览器数据会失去本设备身份。':'绑定账号后可在本机其他浏览器登录。')}</p>
 ${S.peer?'':m.username?button('logout','退出登录','mutebtn wide'):`<div class="line">${button('bind','绑定账号','primary')}${button('signin','登录已有账号')}</div>`}</div>
 ${S.peer?'':`<div class="panel"><h2>邀请搭子</h2><p class="copy">同一局域网内的朋友可以扫码加入，使用自己的设备发布求助或接单。</p>${button('share',ico('qr')+(S.share?' 查看邀请二维码':' 同网邀请'),'primary wide')}${S.share?button('stopshare','关闭同网邀请','link wide'):''}</div>`}</aside></div>`
}

const back=`<a class="back" href="#orders">${ico('back',18)} 我的订单</a>`;
function detail(){
 const o=current();
 if(!o)return back+empty('当前没有这份订单','邀请可能已过期、被接走，或订单属于其他账号。','<a href="#help" class="primary">查看接单邀请</a>');
 if(o.side==='invite')return '<a class="back" href="#help">← 帮忙接单</a>'+card(o);
 const owner=o.side==='owner',k=o.status,steps=['waiting','accepted','moving','delivered','done'],idx=steps.indexOf(k);
 const title=({waiting:'等待接单',accepted:owner?esc(o.helper)+' 已接单':'你已接单',moving:'正在送达',delivered:owner?'已送达，请确认收到':'已送达，等待对方确认',done:'互助完成',expired:'已过期',cancelled:'订单已取消'})[k];
 const tip=({waiting:o.pending?'已邀请 '+o.pending+' 位顺路的搭子，正在等待回应。':'暂时没有合适的接单人，有人接单后会自动更新。',accepted:owner?'对方正在准备，具体交接位置可以留言沟通。':'可以先联系对方确认细节，取到物品后再点出发。',moving:owner?'可以留言约定在哪儿碰面。':'到达约定地点，完成交接后请标记送达。',delivered:owner?'请在拿到物品后确认。如果还没收到，请先留言联系对方。':'你可以继续留言，提醒对方查收。',done:'感谢彼此的信任与帮助。',expired:'超过期望送达时间，尚未有人接单。',cancelled:o.events.at(-1)?.body})[k];
 const controls=owner?(k==='waiting'?button('cancel','取消订单','light')+(S.peer?'':button('share',ico('qr',17)+' 邀请朋友加入','dark')):k==='delivered'?button('askfinish','确认收到','dark'):''):(k==='accepted'?button('withdraw','退回订单','light')+button('pickup','已取到，出发 '+ico('arrow',18),'dark'):k==='moving'?button('askarrive','确认送达','dark'):'');
 let person=owner?o.helper:o.owner, who=owner?o.helperAvatar:o.ownerAvatar;
 return back+`<section class="stage"><div class="between"><div><h1>${title}</h1><p>${esc(tip)}</p></div><div class="line">${controls}</div></div>
 ${idx>=0?`<div class="track">${steps.map((v,i)=>`<div class="${i<=idx?'reached':''}"><i>${i<=idx?ico('check',14):''}</i>${['已发布','已接单','配送中','已送达','已完成'][i]}</div>`).join('')}</div>`:''}</section>
 <div class="columns"><section class="stack">
 ${person?`<div class="panel"><div class="between"><div class="line">${avatar(who,46)}<div><small>${owner?'接单人':'发单人'}</small><h2>${esc(person)}</h2></div></div><span class="sub">${ico('chat',17)} 订单留言</span></div>
 ${active(o)||o.messages.length?`<div class="messages">${o.messages.map(m=>`<div class="msg ${m.own?'own':''}"><small>${m.own?'我':esc(m.name)}　${m.time.slice(5)}</small><span>${esc(m.body)}</span></div>`).join('')||'<p class="sub">只有订单双方可以看到留言。</p>'}</div>`:''}
 ${active(o)?`<form id="chat"><input name="body" aria-label="订单留言" placeholder="给对方留言…" value="${esc(textDraft)}" maxlength="160" required><button class="primary" type="submit">发送 ${ico('send',16)}</button></form>`:''}
 ${k==='done'&&(owner||o.stars)?`<div class="feedback">${o.stars?'本次服务评价　'+'★'.repeat(o.stars):'这次帮忙怎么样？'+[1,2,3,4,5].map(n=>button('rate','★','star',`aria-label="${n} 星" data-n="${n}"`)).join('')}</div>`:''}</div>`:''}
 <div class="panel"><div class="between"><h2 class="line">${picture(o.kind)} ${esc(o.kind)}</h2><small>${owner?'我发起的':'我帮忙的'}</small></div><h3 class="description">${esc(o.text)}</h3>
 <div class="stops"><div><i class="dot start"></i>取件地点 <b>${esc(o.start)}</b></div><div><i class="dot end"></i>送达地点 <b>${esc(o.end)}</b></div></div>
 <dl><dt>期望送达</dt><dd>${o.deadline} 前</dd><dt>下单时间</dt><dd>${o.created}</dd><dt>订单编号</dt><dd>${o.id}</dd></dl></div></section>
 <aside class="panel"><h2>订单进度</h2><ol class="history">${o.events.slice().reverse().map(e=>`<li><b>${esc(e.body)}</b><small>${e.time}</small></li>`).join('')}</ol></aside></div>`
}
function edit(){
 const m=S.me;
 popup('个人资料与接单偏好',`<form id="profile">
 <div class="avatars">${[0,1,2,3,4,5].map(i=>`<label><input type="radio" name="avatar" value="${i}" aria-label="头像 ${i+1}" ${m.avatar===i?'checked':''}>${avatar(i,40)}</label>`).join('')}</div>
 <label>昵称<input value="${esc(m.name)}" name="name" maxlength="12" required placeholder="怎么称呼你？"></label>
 <div class="formgrid">${point('place','我从这里出发',m.place)}${point('dest','我准备去',m.dest)}</div>
 <div class="formgrid"><label>可用时间（分钟）<select name="minutes">${options([30,60,120,240],m.minutes)}</select></label><label>接单意愿<select name="will"><option value="50" ${m.will<70?'selected':''}>偏好顺路</option><option value="85" ${m.will>=70&&m.will<95?'selected':''}>有空就接</option><option value="100" ${m.will>=95?'selected':''}>尽量帮忙</option></select></label></div>
 <p class="legend">优先接哪些订单？</p><div class="likes">${types.map(x=>`<label><input type="checkbox" name="likes" value="${x}" ${m.likes.includes(x)?'checked':''}><span>${x}</span></label>`).join('')}</div>
 <div class="end">${button('close','返回')}<button type="submit" class="primary">保存资料</button></div></form>`)
}
function account(name){
 const bind=name==='bind';
 popup(bind?'绑定账号':'登录已有账号',`<form id="${name}"><p class="copy">${bind?'绑定后，你的个人资料和已有订单都会保留。':'登录后可查看这个账号的订单。'}</p>
 <label>账号<input name="username" required minlength="4" maxlength="24" autocomplete="username" placeholder="4–24 位，字母开头，可用数字和下划线"></label><label>密码<input type="password" name="password" required minlength="8" maxlength="96" autocomplete="${bind?'new':'current'}-password" placeholder="至少 8 位"></label>
 ${bind?'<label>再次输入密码<input name="repeat" type="password" required autocomplete="new-password"></label>':''}
 <div class="end">${button('close','取消')}<button type="submit" class="primary">${bind?'确认绑定':'登录'}</button></div></form>`)
}
let pending=null,aiChoice=true;
const guide=window.createGuide({
 state:()=>S,esc,ico,render:view=>render(true,view),
 example:()=>`帮我从${S.places[0]}带份午饭到${S.places[1]}，一小时内送到。`
});
function render(fresh=false,guideView=""){
 if(!S)return;
 const [p,id]=(guideView||location.hash.slice(1)).split('/');
 const next=['home','orders','help','me','detail'].includes(p)?p:'home';
 if(next!==page||id!==oid){fresh=true;if(!guideView&&!guide.isOpen()&&page==='detail')textDraft='';if(dlg.open)dlg.close()}
 const focus=document.activeElement?.name==='body',pos=focus?document.activeElement.selectionStart:null;
 page=next;oid=id;nav();
 if(!fresh&&page==='home'&&$('#activity')){$('#activity').innerHTML=dock();return}
 main.innerHTML=({home,orders,help:hall,me:personal,detail})[page]();
 if(page==='home'&&draft.kind)document.querySelector(`[data-index="${types.indexOf(draft.kind)}"]`)?.classList.add('chosen');
 const messages=$('.messages');if(messages)messages.scrollTop=messages.scrollHeight;
 if(!fresh&&focus&&$('#chat input')){$('#chat input').focus({preventScroll:true});$('#chat input').setSelectionRange(pos,pos)}
 if(page==='home'&&$('#useAi')&&!aiChoice){$('#useAi').checked=false;$('#aiNotice').textContent='仅在本机识别，下一步可以手动修改。'}
 if(fresh)window.scrollTo(0,0)
}
function update(data,notify=false,force=false){
 serverOffset=data.clock*1000-Date.now();
 const fingerprint=JSON.stringify([data.me,data.orders,data.places,data.brand,data.ai,data.share,data.limit]);
 let prev=S;S=data;
 if(prev&&prev.me.id!==S.me.id){draft={};textDraft='';force=true;if(dlg.open)dlg.close()}
 if(offline){offline=false;$('.offline')?.remove();toast('已重新连接');force=true}
 if(!force&&version===fingerprint)return;
 version=fingerprint;
 if(notify&&prev){
  const old=new Map(prev.orders.map(o=>[o.id,o]));
  for(const o of data.orders){
   const b=old.get(o.id);
   if(o.side==='invite'&&!b){toast('收到一份新的接单邀请');break}
   if(!b)continue;
   if(o.status!==b.status){toast(o.status==='accepted'?o.helper+' 已接单':'订单更新：'+stateNames[o.status]);break}
   if(o.messages.length>b.messages.length&&!o.messages.at(-1).own){toast('收到 '+o.messages.at(-1).name+' 的留言');break}
  }
 }
 if(guide.isOpen()){guide.layout();return}
 render(force);
 if(!prev)guide.first()
}
function fail(err){
 let s=err.message==='Failed to fetch'?'连接中断，请检查网络后重试。':err.message;
 if(!dlg.open)return toast(s);
 let e=$('#error');if(!e){e=document.createElement('p');e.id='error';e.setAttribute('role','alert');$('#pop-title').parentElement.after(e)}
 e.textContent=s;dlg.scrollTop=0
}
async function refresh(manual=false){
 if(poll||busy)return;
 poll=true;const serial=++seq;
 try{
  let data=await call({act:'feed'});
  if(serial===seq){update(data,true,manual);if(manual)toast('已刷新')}
 }catch(e){
  if(serial===seq){
   if(!S)main.innerHTML=empty('暂未连接',esc(e.message),button('refresh','重新连接','primary'));
   else if(!offline||manual)fail(e);
   if(S&&!$('.offline'))document.querySelector('header').insertAdjacentHTML('afterend','<div class="offline">暂时失去连接，订单进度可能不是最新的。正在重连…</div>');
   offline=true
  }
 }finally{poll=false}
}
async function run(fn){
 if(busy)return;
 busy=true;seq++;
 try{await fn()}catch(e){fail(e)}finally{busy=false}
}
async function change(act,fields={},message=''){
 const data=await call({act,as:S.me.id,...fields});
 if(dlg.open)dlg.close();
 let target='';
 if(act==='publish'){draft={};target='detail/'+data.newId}
 if(act==='claim')target='detail/'+fields.id;
 if(act==='withdraw'||act==='pass'&&page==='detail')target='help';
 if(act==='chat')textDraft='';
 if(act==='logout'||act==='signin'){draft={};role=filter=category='all';target='me'}
 if(target)history.pushState(null,'','#'+target);
 update(data,false,act==='publish'||act==='signin'||act==='logout');
 if(message)toast(message)
}
function ask(action,id){
 const item=S.orders.find(o=>o.id===id);
 if(!item)return toast('邀请已更新');
 pending={id,round:item.round};
 const info={
 askclaim:['接下这份求助？',`${esc(item.start)} → ${esc(item.end)}，请在 ${eta(item)} 前送达。接单后可以给对方留言。`,'确认接单','claim'],
 cancel:['取消这份求助？','所有接单邀请将撤回。','确认取消','doCancel'],
 withdraw:['退回这份求助？','订单将重新匹配，双方的留言会清空。','确认退回','doWithdraw'],
 askarrive:['已送到约定地点？','确认后会提醒对方查收。','已送达','arrive'],
 askfinish:['已经收到物品？','确认后订单将完成，双方将结束留言。','确认完成','finish']
 };
 confirm(...info[action])
}
async function share(){
 const d=await call({action:'start'},'share');
 S.share=d.url;
 popup('同网邀请',`<p class="copy">请朋友连接同一可信局域网，扫码进入「帮忙接单」。也可以将下方链接直接发给对方。</p><img class="qr" src="data:image/svg+xml;base64,${d.qr}" alt="同网加入二维码"><input aria-label="邀请链接" id="invite" value="${esc(d.url)}" readonly><p class="copy">保持主机运行。任何获得链接的人都能加入，请勿公开分享。</p><div class="end">${button('close','关闭窗口')}${button('copy','复制链接','primary')}</div>`);
 if(page==='me')render()
}
async function preview(b){
 const text=$('#want').value.replace(/\s+/g,' ').trim();if(!text){$('#want').focus();return toast('请先写下你需要的帮助')}
 let ai=$('#useAi')?.checked===true,old=b.innerHTML;
 draft.text=text;
 b.disabled=true;b.textContent=ai?'正在智能填写…':'正在填写…';$('#want').readOnly=true;
 try{let t=await call({text,ai},'parse');if(page==='home')orderForm(t)}
 finally{b.disabled=false;b.innerHTML=old;if($('#want'))$('#want').readOnly=false}
}
document.addEventListener('click',e=>{
 const b=e.target.closest('[data-act]');if(!b)return;
 const {act:a,key:k,index:i,n}=b.dataset;
 if(a==='asked'||a==='helped'){role=a==='asked'?'owner':'helper';filter='done';return}
 e.preventDefault();
 if(a==='close')return dlg.close();
 if(a==='refresh')return refresh(true);
 if(busy)return;
 if(a==='kind'||a==='clear'){
  const w=$('#want');
  draft.kind=a==='kind'?types[+i]:'';
  document.querySelectorAll('.categories button').forEach(el=>el.classList.toggle('chosen',el===b));
  if(a==='clear'){draft={};w.value='';$('#count').textContent='0/300'}
  w.placeholder=draft.kind?['想吃什么？从哪家食堂带到哪里？','包裹在哪儿？需要送到哪里？','打印几份？单面还是双面？送到哪里？','想借什么物品？在哪儿交接？','说说你想请搭子做什么…'][+i]:'想请搭子帮什么忙？';
  w.focus();return
 }
 if(a==='preset'){dlg.querySelector('[name=due]').value=localTime(now()+Number(n)*60000);$('#dueNote').textContent='';return}
 if(a==='category'||a==='filter'){if(a==='category')category=k;else filter=k;return render()}
 if(a==='guide')return guide.begin();
 if(a==='profile')return edit();
 if(a==='bind'||a==='signin')return account(a);
 if(a==='logout')return confirm('退出当前账号？','订单会保留，重新登录即可继续查看。','退出登录','doLogout');
 if(a==='share'&&!S.share)return confirm('开启同网邀请？','将开启局域网服务，持邀请链接的朋友可用自己的设备加入。请在可信的 Wi-Fi 或内网下使用。','开启并显示二维码','openShare');
 if(a==='stopshare')return confirm('关闭同网邀请？','已加入的设备也会断开，进行中的订单仍会保留。','确认关闭','doStop');
 if(['askclaim','cancel','withdraw','askarrive','askfinish'].includes(a))return ask(a,k||oid);
 run(async()=>{
  if(a==='preview')return preview(b);
  if(a==='share'||a==='openShare')return share();
  if(a==='copy'){const inp=$('#invite');inp.select();try{await navigator.clipboard.writeText(inp.value);b.textContent='已复制'}catch{b.textContent=document.execCommand('copy')?'已复制':'请手动复制'}return}
  if(a==='doStop'){await call({action:'stop'},'share');dlg.close();S.share='';render();return toast('已关闭同网邀请')}
  if(a==='willing')return change('available',{value:!S.me.available},S.me.available?'已暂停接单':'已开启接单');
  if(a==='doLogout')return change('logout',{},'已退出');
  if(a==='pass')return change('pass',{id:k,round:S.orders.find(o=>o.id===k)?.round},'已婉拒');
  if(a==='pickup')return change('pickup',{id:oid},'已通知对方你已出发');
  if(a==='rate')return change('rate',{id:oid,stars:+n},'感谢反馈');
  if(['claim','doCancel','doWithdraw','arrive','finish'].includes(a))return change(({doCancel:'cancel',doWithdraw:'withdraw'})[a]||a,pending,'订单已更新')
 })
});
document.addEventListener('input',({target:t})=>{
 if(t.id==='want'){draft.text=t.value;$('#count').textContent=t.value.length+'/300'}
 if(t.name==='body')textDraft=t.value;
 if(t.name==='due')$('#dueNote').textContent=''
});
document.addEventListener('change',({target:t})=>{
 if(t.id==='role'){role=t.value;render()}
 if(t.id==='useAi')aiChoice=t.checked;
 if(t.id==='useAi')$('#aiNotice').textContent=t.checked?'开启后会将求助内容和地点列表发送至 Kimi，发布前可修改。':'仅在本机识别，下一步可以手动修改。'
});
document.addEventListener('submit',e=>{
 e.preventDefault();
 let f=e.target,d=new FormData(f),v=Object.fromEntries(d);
 run(async()=>{
  if(f.id==='publish')return change('publish',{...draft,...v,due:Math.floor(new Date(v.due).getTime()/1000)},'求助已发布');
  if(f.id==='profile')return change('profile',{...v,avatar:+v.avatar,will:+v.will,minutes:+v.minutes,likes:d.getAll('likes')},'资料已保存');
  if(f.id==='chat')return change('chat',{id:oid,body:v.body});
  if(f.id==='bind'&&v.password!==v.repeat)throw Error('两次密码不一致');
  if(f.id==='bind'||f.id==='signin')return change(f.id,{username:v.username,password:v.password},f.id==='bind'?'账号已绑定':'已登录')
 })
});
window.addEventListener('hashchange',()=>render(true));
window.addEventListener('focus',()=>refresh());
document.addEventListener('visibilitychange',()=>{if(!document.hidden)refresh()});
refresh();setInterval(()=>refresh(),2300)
})();
