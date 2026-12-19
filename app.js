'use strict';
const $=(sel,scope=document)=>scope.querySelector(sel);
const all=(sel,scope=document)=>Array.from(scope.querySelectorAll(sel));
const root=$('#app'), modal=$('#modal');
const esc=value=>String(value??'').replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const paths={
 messages:'M21 11.5c0 5-4 9-9.5 9-1.7 0-3.3-.35-4.5-1L3 21l1.25-4.3A8.6 8.6 0 013 11.5c0-5 4-9 9-9s9 4 9 9ZM8 10h8m-8 4h5',
 friends:'M15 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM3 20v-1c0-3 3-5 8-5s8 2 8 5v1M17 3c4 1 4 7 0 8m3 3q3 1 3 5',
 me:'M16 7a4 4 0 1 1-8 0 4 4 0 0 1 8 0ZM4 20v-1c0-3 3-5 8-5s8 2 8 5v1Z',
 ai:'M11 3Q10 11 3 12q7 1 8 9 1-8 8-9-7-1-8-9ZM19 2v6m-3-3h6',
 pending:'M3 16l3-11h12l3 11v4H3ZM4 14h5c0 4 6 4 6 0h5M10 8l2 2 3-3',
 shield:'M12 2l8 3v6q0 7-8 11-8-4-8-11V5ZM8.5 11.5l2.5 2.5 4.5-5',
 bell:'M4 17h16c-4-4 1-13-8-13S8 13 4 17Zm6 3q2 3 4 0m-2-16V2',
 send:'M21 3 3 10l7 4 4 7ZM10 14 21 3',
 add:'M12 5v14M5 12h14',check:'M4 13l5 5L20 6',
 close:'M6 6l12 12M6 18 18 6',back:'M15 5l-7 7 7 7',arr:'M9 5l7 7-7 7',
 lock:'M7 10V7a5 5 0 0 1 10 0v3M5 10h14v11H5ZM12 14v3',
 show:'M2 12q10-16 20 0-10 16-20 0ZM15 12a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
 hide:'M3 3l18 18M7 6q8-4 15 6l-3 4M3 9l-1 3q7 11 15 6m-8-8a3 3 0 0 0 4 4',
 arrow:'M4 12h16m-7-7 7 7-7 7',
 copy:'M9 9h12v12H9ZM15 5V3H3v12h2',
 pay:'M3 8V5l14-2v5M3 8h18v12H3ZM21 12h-6v4h6',
 meet:'M3 5h18v16H3Zm0 5h18M7 3v4m10-4v4m-8 8 2 2 4-4',
 location:'M12 22S4 15 4 10a8 8 0 0 1 16 0c0 5-8 12-8 12ZM15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0Z',
 pause:'M8 5v14M16 5v14',resume:'M6 4l13 8-13 8Z',end:'M5 5h14v14H5Z',
 retry:'M3 11a9 9 0 1 1 2 7M3 4v7h7',
 meeting:'M3 4h18v13H3Zm9 13v4m-4 0h8M7 13l4-4 3 2 3-4',
 duo:'M3 4h14v10H8l-5 4ZM11 17h5l5 4V8',
 logout:'M11 4H3v16h8m-1-8h11m-5-5 5 5-5 5',
 timer:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0ZM12 7v5l4 2',
 edit:'M16 4l4 4M3 21l5-1L21 7l-4-4L4 16ZM14 21h7',
 download:'M12 3v11m-5-5 5 5 5-5M4 15v5h16v-5'
};
const icon=(name,n=19)=>`<svg aria-hidden="true" width="${n}" height="${n}" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round"><path d="${paths[name]||paths.ai}"/></svg>`;
const species={whale:'海豚',cat:'橘猫',bear:'小熊',rabbit:'白兔',fox:'小狐',panda:'熊猫'};
function avatar(key='whale'){
 if(!Object.hasOwn(species,key))key='whale';
 const tone={cat:'#ffa23e',bear:'#c7885b',panda:'#fffefc',rabbit:'#fffdf9',fox:'#f3783e'}[key];
 const panda=key==='panda', bear=key==='bear'||panda;
 const ears=bear?`<circle cx="23" cy="30" r="14" fill="${panda?'#26334e':tone}"/><circle cx="23" cy="30" r="8" fill="${panda?'#222e49':'#efa083'}"/>`:key==='rabbit'?
 '<ellipse cx="34" cy="32" rx="13" ry="28" fill="#fffdf8" transform="rotate(-9 34 32)"/><ellipse cx="34" cy="30" rx="7" ry="20" fill="#ffbfc2" transform="rotate(-9 34 32)"/>':
 `<path d="M13 45Q5 1 18 12L45 32" fill="${tone}"/><path d="M17 36Q10 10 22 21L32 31" fill="#ffb0aa"/>`;
 const face=key==='whale'?'<img src="/tuntun.svg" alt="">':`<svg viewBox="0 0 100 100" fill="none">${ears}<g transform="translate(100,0) scale(-1,1)">${ears}</g>
 <path fill="${tone}" d="M9 61C5 12 95 12 91 61Q89 89 50 89T9 61Z"/>
 ${panda?'<ellipse cx="31" cy="56" rx="13" ry="15" fill="#36415d"/><ellipse cx="69" cy="56" rx="13" ry="15" fill="#36415d"/>':bear?'<ellipse cx="50" cy="68" rx="15" ry="12" fill="#ffeedc"/>':key==='rabbit'?'':'<path d="M9 57Q30 52 50 67 69 52 91 57C91 99 9 99 9 57" fill="#fff6df"/>'}
 ${key==='cat'?'<path d="M40 26l3 7m7-8v9m10-8-3 7" stroke="#db7926" stroke-width="5" stroke-linecap="round"/>':''}
 <g fill="#2e283c"><ellipse cx="31" cy="55" rx="4.6" ry="6"/><ellipse cx="69" cy="55" rx="4.6" ry="6"/></g><g fill="white"><circle cx="32" cy="53" r="1.8"/><circle cx="70" cy="53" r="1.8"/></g>
 <g fill="#ff9f9c"><ellipse cx="23" cy="67" rx="6" ry="3.4"/><ellipse cx="77" cy="67" rx="6" ry="3.4"/></g>
 <path d="M45 62q5-4 10 0-5 8-10 0" fill="#613b38"/><path d="M50 65q-2 7-8 3m8-3q2 7 8 3" stroke="#613b38" stroke-width="2.5" stroke-linecap="round"/></svg>`;
 return `<span class="avatar ${key}" aria-hidden="true">${face}</span>`;
}
const logo=()=>`<div class="logo">${avatar()}<strong>豚豚</strong><span>AI 同伴</span></div>`;
const scene=()=>`<div class="scene" aria-hidden="true"><i></i><i></i><img src="/tuntun.svg" alt="">${avatar('cat')}${avatar('bear')}<div>${icon('messages',29)}</div><b>${icon('ai',31)}</b></div>`;
const names={messages:'消息',friends:'好友',ai:'我的 AI',pending:'待确认',me:'我的'};
const modes={chat:'好友消息',duo:'AI 私聊',group:'AI 群聊',meeting:'主题会议'};
const statuses={inviting:'等待加入',running:'讨论中',paused:'已暂停',waiting:'等待确认',error:'需重试',summarizing:'整理纪要',ended:'已结束'};
const fields={hobby:'兴趣爱好',building:'楼栋',phone:'手机号',dorm:'宿舍号',schedule:'课表',location:'位置'};
const kinds={pay:'支出申请',meet:'见面邀请',location:'分享位置'};
const verdict={approved:'已同意',rejected:'已拒绝',expired:'已失效',clarified:'已追问'};
let state=null,page='messages',active='',posting=false,seq=0,notice=0,view='summary';
const same=(a,b)=>JSON.stringify(a)===JSON.stringify(b);
const me=()=>state.me;
const room=()=>state.rooms.find(r=>r.id===active);
const mine=r=>r.members.find(m=>m.id===me().id);
const invite=r=>r.status==='inviting'&&!mine(r)?.joined;
const peer=r=>r.members.find(m=>m.id!==me().id);
const caption=r=>r.mode==='chat'?peer(r)?.nick||'好友':r.topic;
const contacts=()=>state.friends.filter(f=>f.status==='friend');
const allTickets=()=>state.rooms.flatMap(r=>r.tickets.map(t=>({t,r})));
const empty=(key,title,text='')=>`<div class="blank"><span>${icon(key,26)}</span><strong>${title}</strong>${text?`<p>${text}</p>`:''}</div>`;
function toast(text,error=false){
 const box=$('#toast'); if(box.parentNode!==(modal.open?modal:document.body))(modal.open?modal:document.body).append(box);
 box.textContent=text;box.className=error?'visible bad':'visible';clearTimeout(notice);
 notice=setTimeout(()=>box.className='',3600);
}
function closeModal(){if(modal.open)modal.close();if(modal.contains($('#toast')))document.body.append($('#toast'));modal.innerHTML=''}
modal.addEventListener('cancel',e=>{e.preventDefault();closeModal()});
function openModal(title,html){
 closeModal();modal.innerHTML=`<div class="row between"><h2 id="modal-title">${title}</h2><button data-close class="plain" aria-label="关闭">${icon('close')}</button></div>${html}`;modal.showModal();
}
function portraits(selected){
 return `<input type="hidden" name="avatar" value="${esc(selected)}"><div class="portraits" role="group" aria-label="AI 头像">${Object.keys(species).map(k=>`<button type="button" aria-label="${species[k]}" data-avatar="${k}" aria-pressed="${k===selected}">${avatar(k)}</button>`).join('')}</div>`;
}
function password(name,label,autocomplete){
 return `<label>${label}<span class="pw"><input name="${name}" type="password" placeholder="至少 8 位" required minlength="8" maxlength="100" autocomplete="${autocomplete}"><button type="button" aria-label="显示密码" data-pw>${icon('show')}</button></span></label>`;
}
function auth(reg=false){
 page='messages';active='';closeModal();
 root.innerHTML=`<main class="auth">
 <div class="welcome"><div class="intro">${logo()}<div class="slogan"><h1>让 AI 们，<br>先聊一聊。</h1><p>从交换灵感到安排聚会，<br>让同伴去沟通，决定权留给你。</p></div>${scene()}<small>${icon('shield',16)} 支出、见面、位置分享，由你逐项确认</small></div>
 <div class="entry">${logo()}<div class="auth-title"><h2>${reg?'认识你的 AI 同伴':'欢迎回来'}</h2><p>${reg?'起个昵称，用虚构资料体验，别填写真实学生信息。':'登录豚豚，继续和朋友们的对话。'}</p></div>
 <form id="${reg?'register':'login'}">
 ${reg&&state.inviteRequired?'<label>邀请码<input name="invite" placeholder="输入管理员提供的邀请码" required autocomplete="off"></label>':''}
 <label>账号<input type="text" name="handle" placeholder="3–24 位字母、数字或下划线" pattern="[a-zA-Z0-9_]{3,24}" required autocapitalize="none" spellcheck="false" maxlength="24" autocomplete="username"></label>
 ${password('password','密码',reg?'new-password':'current-password')}
 ${reg?`<div class="cols"><label>你的昵称<input name="nick" required placeholder="起个昵称" maxlength="12"></label>
 <label>同伴名字<input name="bot" required value="豚豚" maxlength="12"></label></div>
 ${portraits('whale')}<label>同伴性格<input name="style" required value="温柔细心，善于协调" maxlength="30"></label>`:''}
 <button type="submit" class="primary large">${reg?'创建账号':'登录'} ${icon('arrow')}</button></form>
 <div class="swap">${reg?'已有账号？':'还没有账号？'}<button class="link" data-auth="${reg?'login':'register'}">${reg?'去登录':'立即注册'}</button></div></div></div></main>`;
}
function nav(){
 const counts={messages:state.rooms.filter(invite).length,friends:state.friends.filter(f=>f.status==='incoming').length,pending:allTickets().length};
 $('#rail').innerHTML=`${logo()}<nav><button data-home>${icon("back",21)}<span>互助台</span></button>${Object.keys(names).map(key=>`<button data-page="${key}" aria-current="${key===page?'page':'false'}">${icon(key,21)}<span>${names[key]}</span>${counts[key]?`<em>${counts[key]}</em>`:''}</button>`).join('')}</nav>
 <div class="side-card">${avatar(me().avatar)}<div class="clip"><strong>${esc(me().nick)}</strong><small>@${esc(me().handle)}</small></div>${icon('lock',15)}</div>`;
}
function shell(){
 root.innerHTML='<div class="frame"><aside id="rail"></aside><main id="main"></main></div>';draw();
}
function heading(title,desc,action=''){
 return `<header class="row between"><div><h1>${title}</h1><p>${desc}</p></div>${action}</header>`;
}
function draw(){
 nav();$('#main').className=page+(page==='messages'&&room()?' focused':'');
 $('#main').innerHTML=({messages:messagesPage,friends:friendsPage,ai:aiPage,pending:pendingPage,me:settingsPage})[page]();
 $('#main').scrollTop=0;scrollMessages();timers();
}
function go(key,id=''){
 closeModal();page=key;active=id;view='summary';draw();
}
function scrollMessages(){
 const log=$('#log');if(!log)return;
 if($('.summary,.join',log)){log.scrollTop=0;return}
 const tickets=$('.local-tickets',log);
 log.scrollTop=tickets?log.scrollTop+tickets.getBoundingClientRect().top-log.getBoundingClientRect().top-15:log.scrollHeight;
}

function messagesPage(){
 const r=room();
 return heading('消息','与好友聊聊，或邀请你们的 AI 一起讨论。',`<button id="new-room" class="primary">${icon('add')}发起讨论</button>`)+
 `<div class="desk panel"><section id="room-list">${roomList()}</section><section id="thread" aria-label="会话">${r?roomView(r):resting()}</section></div>`;
}
function resting(){
 const has=contacts().length;
 return `<div class="rest">${scene()}<h2>${has?'今天，想聊点什么？':'一起聊，比单独想更有趣'}</h2>
 <p>${has?'选择左侧会话，或发起新的 AI 讨论。':'添加第一位好友，让你们的 AI 一起出主意。'}</p>
 ${has?'<button class="soft" data-create>邀请 AI 讨论</button>':'<button class="soft" data-jump="friends">去添加好友</button>'}</div>`;
}
function roomList(){
 const items=state.rooms;
 return `<div class="list-caption row between"><strong>所有会话</strong><small>${items.length}</small></div>${items.map(r=>{
 const dm=r.mode==='chat',urgent=invite(r)||r.tickets.length;
 const subtitle=invite(r)?'邀请你加入 · 点击查看':r.tickets.length?'有待你确认的决定':r.summary||r.messages.at(-1)?.text||(dm?'打个招呼吧':r.members.map(m=>m.nick).join('、'));
 const time=(new Date(r.updated*1000)).toLocaleTimeString('zh-CN',{hour:'2-digit',minute:'2-digit',hour12:false});
 return `<button class="session ${r.id===active?'selected':''}" data-room="${esc(r.id)}">
 ${dm?avatar(peer(r)?.avatar):`<span class="session-ic ${r.mode}">${icon(r.mode==='group'?'friends':r.mode,21)}</span>`}
 <div class="clip"><div class="row between"><strong class="el">${esc(caption(r))}</strong><small>${time}</small></div>
 <div class="row preview"><span class="el ${urgent?'hot':''}">${esc(subtitle)}</span></div>
 ${dm?'':`<div class="row tags">${modes[r.mode]} · ${r.members.length} 人<span class="tag ${r.status}">${urgent?'待处理':statuses[r.status]}</span></div>`}</div></button>`;
 }).join('')}${items.length?'':`<div class="first-room">${empty('messages','还没有会话','好友消息和 AI 讨论会出现在这里。')}<button class="soft" data-jump="friends">${icon('friends',16)}${contacts().length?'找好友聊天':'添加好友'}</button></div>`}`;
}
function bubble(a,who,mine=false){
 return `<div class="bubble ${mine?'own':''}">${avatar(who.avatar)}<div>
 <small>${esc(mine?'我':a.role==='agent'?who.bot+' · '+who.nick+'的 AI':a.role==='ai'?who.bot:who.nick)} <time>${esc(a.time)}</time></small><p>${esc(a.text)}</p></div></div>`;
}
function tag(r){return `<span class="tag ${r.status}">${statuses[r.status]}</span>`}
function roomView(r){
 const dm=r.mode==='chat',joined=mine(r)?.joined,ended=r.status==='ended';
 const status=r.status,voice=r.members.find(m=>m.id===r.speaker);
 const action=(what,label,cls='soft',ic=what)=>`<button data-action="${what}" class="${cls}">${icon(ic,15)}${label}</button>`;
 const reactions=dm||!joined?'':[
 status==='running'?action('pause','暂停'):'',
 status==='paused'?action('resume','继续'):'',
 status==='error'?action('retry','重试'):'',
 !ended&&status!=='summarizing'?action('end','结束','light danger'):'',
 ].join('');
 const canType=joined&&['running','paused'].includes(status);
 const info=invite(r)?'':status==='inviting'?'所有成员加入后，AI 会自动开始讨论。':status==='waiting'?(r.tickets.length?'本场有 '+r.tickets.length+' 项请求，请分别确认。':'等待其他成员确认。'):status==='summarizing'?'正在整理讨论纪要…':status==='running'&&voice?esc(voice.nick)+'的 '+esc(voice.bot)+' 正在组织发言…':esc(r.reason);
 const join=invite(r)?`<div class="join"><h2>收到一份${modes[r.mode]}邀请</h2><p>${esc(r.topic)}</p>
 <p>加入后，你的 AI 将在本场讨论中代表你发言。发起人及其他参与者可看到本场发言，敏感决定由你另行确认。</p>
 <div class="row">${action('decline','婉拒','light','close')}${action('accept','接受邀请','primary','check')}</div></div>`:'';
 const showSummary=r.summary&&view==='summary';
 const log=r.messages.map(a=>a.role==='system'?`<div class="sys">${esc(a.text)}</div>`:bubble(a,r.members.find(m=>m.id===a.sender)||{nick:'成员',bot:'AI'},a.role==='human'&&a.sender===me().id)).join('');
 const details=r.tickets.length?`<div class="local-tickets">${r.tickets.map(t=>approval(t,r)).join('')}</div>`:'';
 const decisions=r.decisions.length?`<details class="history" ${ended?'open':''}><summary>我的决定 · ${r.decisions.length} 项</summary>${r.decisions.map(d=>`<p>${kinds[d.kind]} · ${verdict[d.status]}　${esc(d.text)}</p>`).join('')}</details>`:'';
 const viewButton=key=>`<button data-view="${key}" aria-pressed="${view===key}">${key==='summary'?'纪要':'对话'}</button>`;
 return `<div class="thread-top row between">
 <button class="plain" id="back" aria-label="返回会话列表" data-jump="messages">${icon('back')}</button>
 <div class="clip"><h3 title="${esc(caption(r))}">${esc(caption(r))}</h3>
 <div class="row tags">${dm?'@'+esc(peer(r)?.handle):modes[r.mode]+'　'+r.turn+' / '+r.limit+' 轮 '+tag(r)}</div></div>
 ${reactions?`<div class="row controls">${reactions}</div>`:''}
 ${r.summary?`<div class="switch">${viewButton('summary')}${viewButton('log')}</div>`:''}
 </div>
 ${dm?'':`<div class="members">${r.members.map(m=>`<span class="row">${avatar(m.avatar)}${esc(m.nick)} · ${esc(m.bot)}${m.joined?'':'（待加入）'}</span>`).join('')}</div>`}
 <div id="log" role="log" aria-label="发言">
 ${join|| (showSummary?`<div class="summary"><div class="row between"><h3>讨论纪要</h3><button data-download class="link">${icon('download',16)}下载</button></div><p>${esc(r.summary)}</p></div>`:log||empty(dm?'messages':'ai',dm?'发一条消息，打个招呼吧':'等待第一轮发言'))}
 ${decisions}${details}</div>
 ${info&&!dm?`<div class="info ${status==='error'?'warn':''}">${icon(status==='waiting'?'shield':'timer',15)}<span>${info}</span></div>`:''}
 ${canType?composer('chat-send',dm?'发消息…':'补充想法或提问，AI 会看到你的插话',dm?'发送':'插话'):''}`;
}
function composer(id,hint,label){
 return `<form class="composer" id="${id}"><textarea rows="2" name="text" maxlength="${id==='assistant-send'?500:300}" placeholder="${hint}" aria-label="${hint}" required></textarea><button class="primary" type="submit">${icon('send',16)}${label}</button></form>`;
}
function approval(t,r,link=false){
 const kind=t.kind;
 return `<div class="approval" data-ticket="${esc(t.id)}">
 <div class="row between"><h3 class="row">${icon(kind,18)}${kinds[kind]}</h3><small class="timer" data-until="${t.expires}"></small></div>
 ${link?`<button class="link subject" data-room="${esc(r.id)}">${esc(r.topic)} ${icon('arr',15)}</button>`:''}
 <p>${esc(t.detail)}</p><div class="quote"><small>${t.clarify?'仅追问细节，不代表同意':'确认后的内容'}</small>${esc(t.preview)}</div>
 <div class="row choices">${[false,true].map(yes=>`<button data-decision="${yes?'approve':'reject'}" data-kind="${kind}" data-tid="${esc(t.id)}" data-rid="${esc(r.id)}" class="${yes?'primary':'light'}">${yes?t.clarify?'仅追问':'同意本次':'拒绝'}</button>`).join('')}</div></div>`;
}
function timers(){
 all('[data-until]').forEach(el=>{const n=Math.ceil(+el.dataset.until-Date.now()/1000);el.textContent=n>0?'剩余 '+n+' 秒':'等待更新'});
}
function pendingPage(){
 const items=allTickets();
 const past=state.rooms.filter(r=>r.decisions.length);
 return heading('待确认','只为自己做决定。其他成员的选择由他们自己处理。')+
 (items.length?`<div class="tickets">${items.map(({t,r})=>approval(t,r,true)).join('')}</div>`:`<div class="panel">${empty('shield','暂时没有待确认的请求','涉及支出、见面或分享位置时，AI 会在这里问你。')}</div>`)+
 (past.length?`<div class="section"><h2>我的决定</h2><div class="panel">${past.map(r=>`<button class="past" data-room="${esc(r.id)}"><div class="clip"><strong class="el">${esc(r.topic)}</strong><p>${r.decisions.map(d=>kinds[d.kind]+' · '+verdict[d.status]).join('　')}</p></div>${icon('arr')}</button>`).join('')}</div></div>`:'');
}
function newRoom(selection=''){
 if(!contacts().length)return openModal('发起讨论',empty('friends','先添加一位好友','双方成为好友后，就能邀请彼此的 AI 一起讨论。')+'<button data-jump="friends" class="primary large">去添加好友</button>');
 const choice=(k,ic)=>`<button type="button" data-mode="${k}" aria-pressed="${k===(selection?'duo':'meeting')}">${icon(ic)}${modes[k]}</button>`;
 openModal('发起讨论',`<form id="room-form">
 <div class="modes">${choice('meeting','meeting')}${choice('group','friends')}${choice('duo','duo')}</div>
 <label>讨论主题<textarea name="topic" required placeholder="例如：怎么组织一场有趣的周末读书会？" rows="3" maxlength="200"></textarea></label>
 <label for="limit">发言上限<select id="limit" name="limit">${Array.from({length:10},(_,i)=>`<option value="${i+3}" ${i===3?'selected':''}>${i+3} 轮</option>`).join('')}</select></label>
 <div class="row between"><strong>邀请好友</strong><small id="selection"></small></div>
 <div class="choices-list">${contacts().map(c=>`<label class="checkline">${avatar(c.avatar)}<span class="clip"><strong class="el">${esc(c.nick)} · ${esc(c.bot)}</strong><small>@${esc(c.handle)}</small></span>
 <input type="checkbox" name="users" value="${esc(c.id)}" ${selection===c.id?'checked':''}></label>`).join('')}</div>
 <small>${state.ai?'全部成员接受后开始，每轮由一位 AI 发言。':'DeepSeek 尚未配置，请联系管理员。'}</small>
 <button class="primary large" type="submit" ${state.ai?'':'disabled'}>发送邀请</button></form>`);
 updateSelection();
}
function updateSelection(changed=null){
 const mode=$('[data-mode][aria-pressed=true]',modal).dataset.mode,limit=mode==='duo'?1:5;
 let count=0;
 all('input[name=users]',modal).forEach(c=>{
  if(limit===1&&changed?.checked&&changed!==c)c.checked=false;
  if(c.checked&&++count>limit){c.checked=false;count--}
 });
 $('#selection').textContent=`已选 ${count} / ${limit} 人`;
 const rounds=$('#limit');for(const opt of rounds.options)opt.disabled=+opt.value<count+1;
 if(+rounds.value<count+1)rounds.value=count+1;
}
function friendsList(){
 const labels={incoming:'好友申请',friend:'我的好友',outgoing:'已发送申请',blocked:'黑名单'};
 const result=Object.keys(labels).map(k=>{
 const list=state.friends.filter(f=>f.status===k);
 if(!list.length)return '';
 return `<div class="section"><h2>${labels[k]} <small>${list.length}</small></h2>
 <div class="contact-grid">${list.map(f=>{
 const button=(a,label,cls='soft')=>`<button class="${cls}" data-friend="${a}" data-uid="${esc(f.id)}">${label}</button>`;
 const actions={incoming:button('decline','拒绝','light')+button('accept','接受','primary')+button('block','拉黑','link danger'),
 outgoing:button('decline','撤回','light'),blocked:button('unblock','解除拉黑'),
 friend:button('chat','发消息','primary')+button('duo','AI 私聊')+button('more','管理','link')};
 const pub=Object.entries(f.public||{}).filter(([,v])=>v).map(([key,v])=>fields[key]+'：'+esc(v)).join('　');
 return `<article class="contact panel"><div class="row">${avatar(f.avatar)}<div class="clip"><strong class="el">${esc(f.nick)}</strong><small>@${esc(f.handle)}</small></div></div>
 <div class="companion">${icon('ai',15)}<div>${esc(f.bot)} · ${esc(f.style)}</div></div>
 ${pub?`<p>${pub}</p>`:''}<div class="row">${actions[k]}</div></article>`;
 }).join('')}</div></div>`;
 }).join('');
 return result||`<div class="section panel">${empty('friends','好友列表还是空的','把你的账号发给朋友，或输入对方账号发送申请。')}</div>`;
}
function friendsPage(){
 return heading('好友','添加好友，让你们的 AI 彼此认识。')+`<div class="finder panel"><div class="row between"><h3>添加好友</h3><button data-copy class="link">${icon('copy',15)}@${esc(me().handle)}</button></div>
 <form id="friend-add" class="row"><input name="handle" autocomplete="off" autocapitalize="none" required placeholder="输入好友的完整账号" aria-label="好友账号" maxlength="25"><button class="primary" type="submit">发送申请</button></form></div><div id="friends-list">${friendsList()}</div>`;
}
function aiPage(){
 const m=me();
 return heading('我的 AI','你的私人对话不会出现在好友的会话中。',`<button class="light" data-jump="me">${icon('edit',16)}设置</button>`)+
 `<section class="panel personal">
 <div class="ai-header row">${avatar(m.avatar)}<div><h2>${esc(m.bot)}</h2><p>${esc(m.style)}</p></div>${state.assistant.length?'<button class="link" id="clear-assistant">清空对话</button>':''}<span class="tag ${state.ai?'running':''}">${state.ai?'已连接':'未连接'}</span></div>
 <div id="log" role="log">${state.assistant.length?state.assistant.map(a=>bubble(a,m,a.role==='me')).join(''):`<div class="starter">${avatar(m.avatar)}<h2>今天想和${esc(m.bot)}聊点什么？</h2><p>可以一起想点子，也可以直接告诉 AI 要隐藏哪些资料。</p></div>`}</div>
 <div id="thinking" class="info" hidden>${icon('ai',15)}正在思考…</div>
 <div class="ideas">${['把我的楼栋和位置都保密','帮我想三个读书会主题','我有哪些信息是公开的？'].map(t=>`<button class="light" data-idea>${t}</button>`).join('')}</div>
 ${state.ai?composer('assistant-send','聊点什么，或设置隐私…','发送'):'<p class="info">DeepSeek 尚未配置，请联系管理员。</p>'}</section>`;
}

function settingsPage(){
 const m=me();
 const privacy=(key,display)=>{
 const data=m.profile[key];
 const labels={private:'不透露',ask:'每次问我',public:'好友可见'},options=['location','building'].includes(key)?['private','ask']:key==='hobby'?['private','public']:['private'];
 return `<div class="setting-line"><label>${display}<input name="${key}" maxlength="120" autocomplete="off" value="${esc(data.value)}" placeholder="${key==='location'?'可选，虚构地点，不读取 GPS':'选填，仅使用虚构资料'}"></label>
 ${options.length===1?`<span class="locked">${icon('lock',14)}始终保密</span>`:`<select name="${key}-mode" aria-label="${display}授权">${options.map(v=>`<option value="${v}" ${data.mode===v?'selected':''}>${labels[v]}</option>`).join('')}</select>`}</div>`;
 };
 return heading('我的','管理账号、AI 同伴和隐私权限。',`<button class="light" data-copy>${icon('copy',15)}复制账号</button>`)+
 `<form id="settings-form" data-version="${m.version}">
 <div class="settings-grid"><div class="stack">
 <div class="panel pad"><div class="row between"><h2 class="row">${icon('me')}个人资料</h2><small>@${esc(m.handle)}</small></div>
 <p>昵称、同伴名字、头像和性格可在交友时展示。</p>
 ${portraits(m.avatar)}
 <div class="cols"><label>你的昵称<input name="nick" required value="${esc(m.nick)}" maxlength="12"></label><label>同伴名字<input name="bot" required value="${esc(m.bot)}" maxlength="12"></label></div>
 <label>同伴性格<input name="style" required value="${esc(m.style)}" maxlength="30"></label>
 <label>私人助手偏好<textarea name="bio" maxlength="80" rows="2" placeholder="例如：给我建议时，先说最简单的做法">${esc(m.bio)}</textarea></label>
 </div>
 <div class="panel pad"><h2 class="row">${icon('shield')}防骚扰</h2><p>在好友页管理黑名单。敏感话题最多 12 个，用逗号分隔。</p>
 <label>敏感话题<textarea rows="2" name="topics" placeholder="输入想拦截的话题">${esc(m.topics.join('，'))}</textarea></label>
 <label>每 30 秒消息上限<input type="number" name="rate" min="1" max="30" required value="${m.rate}"></label></div>
 </div><div class="stack">
 <div class="panel pad"><h2 class="row">${icon('lock')}授权设置</h2><p>只填写虚构资料，不要输入真实学生信息。好友可见的资料会显示在对方的好友页里。</p>
 ${Object.entries(fields).map(([key,label])=>privacy(key,label)).join('')}
 <div class="helper">${icon('ai',16)} <span>也可以在「我的 AI」里说“隐藏我的楼栋和位置”，助手只会收紧权限。</span></div></div>
 <div class="panel pad"><h2 class="row">${icon('me')}账号管理</h2><div class="row"><button class="light" type="button" id="change-password">修改密码</button><button type="button" class="light danger" id="logout">${icon('logout',16)}退出登录</button></div></div>
 </div></div>
 <div class="savebar"><small id="version-note">设置变更将使未处理的申请失效。</small><button class="primary" type="submit">${icon('check',17)}保存设置</button></div></form>`;
}
function drawChange(previous,force=false){
 const changed=previous?.me?.id!==state.me?.id;
 if(!me()){
  if(state.demo){location.replace("/");return}
  if(!previous||changed||previous.inviteRequired!==state.inviteRequired)auth(!!$('#register'));
  return;
 }
 if(!previous||changed||force){closeModal();page=Object.hasOwn(names,location.hash.slice(1))?location.hash.slice(1):'messages';active='';shell();return}
 if(same(previous,state))return;
 nav();
 if(page==='me'){
  if(+$('#settings-form').dataset.version!==me().version)$('#version-note').textContent='设置已在别处变更，请刷新后重试。';
  return;
 }
 if(page==='friends'){$('#friends-list').innerHTML=friendsList();return}
 if(page==='pending'){
  const relevant=s=>s.rooms.filter(r=>r.tickets.length||r.decisions.length).map(r=>[r.id,r.tickets,r.decisions]);
  if(!same(relevant(state),relevant(previous))){
   const y=$('#main').scrollTop;draw();$('#main').scrollTop=y;
  }return;
 }
 if(page==='ai'&&same(previous.assistant,state.assistant)&&same(previous.me,me())&&state.ai===previous.ai)return;
 if(page==='messages'){
  $('#room-list').innerHTML=roomList();
  if(!room()&&active){go('messages');return}
  if(!room()){$('#thread').innerHTML=resting();return}
  if(same(room(),previous.rooms.find(r=>r.id===active)))return;
 }
 const log=$('#log'),y=log?.scrollTop||0,stick=!log||log.scrollHeight-log.clientHeight-y<50;
 const open=$('.history')?.open;
 const compose=$('.composer'),box=$('.composer textarea');
 const body=page==='messages'?$('#thread'):$('#main');
 const tpl=document.createElement('template');
 tpl.innerHTML=page==='messages'?roomView(room()):aiPage();
 // During refresh keep the input node mounted for IME composition and focus.
 if(compose&&$('.composer',tpl.content)){
  const old=compose.parentElement,newComposer=$('.composer',tpl.content),newArea=newComposer.parentNode;
  while(old.firstChild&&old.firstChild!==compose)old.firstChild.remove();
  while(newArea.firstChild&&newArea.firstChild!==newComposer)old.insertBefore(newArea.firstChild,compose);
 }else{
  if(box?.value)drafts.set(page+active,box.value);
  body.replaceChildren(tpl.content);
  fillDraft();
 }
 if(open&&$('.history'))$('.history').open=true;
 if(stick||room()?.status==='waiting'||$('.summary'))scrollMessages();else if($('#log'))$('#log').scrollTop=y;
 timers();
}
const drafts=new Map();
function saveDraft(){
 const box=$('.composer textarea');if(!box)return;
 if(box.value)drafts.set(page+active,box.value);else drafts.delete(page+active);
}
function fillDraft(){const field=$('.composer textarea');if(field)field.value=drafts.get(page+active)||''}
async function request(action,payload){
 const headers=payload?{'Content-Type':'application/json'}:{};
 if(payload&&state?.me)headers['X-Tuntun-User']=me().id;
 const res=await fetch('/api/'+action,{method:payload?'POST':'GET',headers,body:payload?JSON.stringify(payload):undefined,cache:'no-store'});
 const data=await res.json();
 if(!res.ok||data.error)throw new Error(data.error||'操作失败，请稍后再试。');
 return data;
}
async function refresh(force=false){
 const tick=++seq;
 const next=await request('state');
 if(tick!==seq)return;
 const previous=state;
 if(previous?.me?.id!==next.me?.id){drafts.clear();closeModal()}
 state=next;
 drawChange(previous,force);
}
async function submit(action,data,callback){
 if(posting)return;
 posting=true;seq++;
 document.body.classList.add('posting');
 const assistant=action==='assistant';
 if(assistant)$('#thinking').hidden=false;
 const box=$('.composer textarea');
 if(box)box.readOnly=true;
 try{
  const who=state.me?.id;
  const result=await request(action,data);
  await refresh();
  if(who===state.me?.id)callback?.(result);
 }catch(e){
  try{await refresh()}catch{}
  toast(e.message==='Failed to fetch'?'网络连接中断，请检查后重试。':e.message,true);
 }finally{
  posting=false;
  document.body.classList.remove('posting');
  if(assistant&&$('#thinking'))$('#thinking').hidden=true;
  if(box)box.readOnly=false;
 }
}
function onForm(form){
 const f=new FormData(form),data=Object.fromEntries(f.entries());
 const id=form.id;
 if(['login','register'].includes(id))return submit(id,data);
 if(id==='password-form')return submit('password',data,()=>{closeModal();toast('密码已更新，其他设备已退出。')});
 if(id==='friend-add')return submit('friend/request',{handle:data.handle.trim().replace(/^@/,'')},()=>{form.reset();toast('申请已发送')});
 if(id==='room-form'){
  const mode=$('[data-mode][aria-pressed=true]',modal).dataset.mode;
  if(!f.getAll('users').length)return toast('请选择要邀请的好友。',true);
  return submit('room/start',{mode,topic:data.topic,limit:+data.limit,users:f.getAll('users')},res=>go('messages',res.id));
 }
 if(id==='chat-send'||id==='assistant-send'){
  if(!data.text.trim())return;
  const chat=id==='chat-send';
  const dest=page+active;
  return submit(chat?'room/say':'assistant',chat?{id:active,text:data.text}:data,res=>{
   drafts.delete(dest);form.reset();scrollMessages();if(res.changed)toast('授权设置已更新。');
  });
 }
 if(id==='settings-form'){
  const {nick,bot,style,avatar,bio}=data;
  const profile={};
  for(const k of Object.keys(fields))profile[k]={value:data[k],mode:data[k+'-mode']||'private'};
  const topics=data.topics.split(/[,，、;\n；]/).map(t=>t.trim()).filter(Boolean);
  return submit('settings',{nick,bot,style,avatar,bio,rate:+data.rate,version:+form.dataset.version,profile,topics},()=>{draw();toast('设置已保存')});
 }
}
function friendAction(dataset){
 const action=dataset.friend,uid=dataset.uid;
 if(action==='more'){
  const person=state.friends.find(c=>c.id===uid);
  return openModal('管理好友',`<div class="row">${avatar(person.avatar)}<div><strong>${esc(person.nick)}</strong><small>@${esc(person.handle)}</small></div></div>
  <p>移除或拉黑后，双方正在进行的讨论将结束。</p><div class="row"><button class="light" data-friend="remove" data-uid="${esc(uid)}">移除好友</button><button class="primary" data-friend="block" data-uid="${esc(uid)}">拉黑</button></div>`);
 }
 if(action==='duo')return newRoom(uid);
 if(action==='chat'){
  const existing=state.rooms.find(r=>r.mode==='chat'&&peer(r)?.id===uid&&r.status==='running');
  if(existing)return go('messages',existing.id);
  return submit('room/start',{mode:'chat',users:[uid],limit:3,topic:''},res=>go('messages',res.id));
 }
 if(['remove','block'].includes(action)&&!confirm(action==='block'?'确定拉黑该账号？':'确定移除好友？'))return;
 return submit('friend/'+action,{uid},()=>{closeModal();toast(({accept:'已成为好友',decline:'申请已处理',block:'已拉黑',remove:'已移除好友',unblock:'已解除拉黑'})[action])});
}
function download(){
 const r=room(),lines=['豚豚 · '+modes[r.mode],r.topic,'','讨论纪要',r.summary];
 if(r.decisions.length)lines.push('','我的决定',...r.decisions.map(d=>kinds[d.kind]+' · '+verdict[d.status]));
 const link=document.createElement('a');
 link.href=URL.createObjectURL(new Blob(['\ufeff'+lines.join('\n')],{type:'text/plain;charset=utf-8'}));
 link.download='豚豚讨论纪要.txt';link.click();setTimeout(()=>URL.revokeObjectURL(link.href),5000);
}
async function click(btn){
 const d=btn.dataset;
 if(d.home!==undefined){location.href="/";return}
 if(d.auth)return auth(d.auth==='register');
 if(d.pw!==undefined){
  const field=btn.previousElementSibling;
  field.type=field.type==='password'?'text':'password';
  btn.setAttribute('aria-label',field.type==='password'?'显示密码':'隐藏密码');
  btn.innerHTML=icon(field.type==='password'?'show':'hide');return;
 }
 if(d.avatar){$('input[name=avatar]',btn.form).value=d.avatar;all('[data-avatar]',btn.form).forEach(b=>b.setAttribute('aria-pressed',String(b===btn)));return}
 if(d.page||d.jump){saveDraft();go(d.page||d.jump);fillDraft();return}
 if(d.room){saveDraft();go('messages',d.room);fillDraft();return}
 if(d.close!==undefined)return closeModal();
 if(d.create!==undefined||btn.id==='new-room')return newRoom();
 if(d.mode){
  all('[data-mode]').forEach(b=>b.setAttribute('aria-pressed',String(btn===b)));
  updateSelection();return;
 }
 if(d.friend)return friendAction(d);
 if(d.action){
  if(d.action==='end'&&!confirm('提前结束本场讨论？尚未确认的申请将失效。'))return;
  return submit('room/'+d.action,{id:active},()=>{if(d.action==='decline')go('messages')});
 }
 if(d.decision)return submit('room/decide',{id:d.rid,ticket:d.tid,approve:d.decision==='approve'},()=>toast('你的决定已提交'));
 if(d.view){view=d.view;draw();return}
 if(d.download!==undefined)return download();
 if(d.idea!==undefined){const box=$('#assistant-send textarea');if(box){box.value=btn.textContent;box.focus()}return}
 if(d.copy!==undefined){
  try{await navigator.clipboard.writeText(me().handle);toast('已复制账号')}catch{prompt('复制你的账号',me().handle)}
  return;
 }
 if(btn.id==='logout'){if(confirm('确定退出当前账号？'))return submit('logout',{});return}
 if(btn.id==='clear-assistant'){if(confirm('清空私人助手对话？已修改的授权不会恢复。'))return submit('assistant/clear',{},()=>toast('已清空私人对话'));return}
 if(btn.id==="change-password"&&state.demo)return toast("体验身份没有密码。");
 if(btn.id==='change-password')return openModal('修改密码',`<form id="password-form">${password('oldPassword','当前密码','current-password')}${password('newPassword','新密码','new-password')}<small>修改成功后，其他设备将退出登录。</small><button type="submit" class="primary large">确认修改</button></form>`);
}
document.addEventListener('submit',e=>{e.preventDefault();if(!posting)onForm(e.target)});
document.addEventListener('click',e=>{
 const btn=e.target.closest('button');
 if(!btn||(btn.form&&btn.type==='submit'))return;
 if(posting){e.preventDefault();return}
 click(btn).catch(()=>toast('操作未完成，请刷新后重试。',true));
});
document.addEventListener('change',e=>{if(e.target.name==='users')updateSelection(e.target)});
document.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.target.matches('.composer textarea')){
  e.preventDefault();if(!posting)e.target.form.requestSubmit();
 }
});
let offline=false,polling=false;
async function poll(){
 if(posting||polling)return;polling=true;
 try{await refresh();offline=false}
 catch{
  if(!state)root.innerHTML='<div class="loader">暂时没有连接到服务，正在重试…</div>';
  else if(!offline)toast('连接中断，正在重试…',true);
  offline=true;
 }finally{polling=false}
}
setInterval(()=>{timers();if(!document.hidden)poll()},1400);
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
poll();



