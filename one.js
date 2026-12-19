(()=>{
'use strict';
const {icon,esc}=TT;
const $=q=>document.querySelector(q),when=t=>new Date(t*1000).toLocaleString('zh-CN',{month:'2-digit',day:'2-digit',hour:'2-digit',minute:'2-digit',hour12:false});
const local=t=>{const d=new Date(t*1000);return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)};
const example='帮我从第二食堂带一份照烧鸡腿饭，45分钟内送到3号楼大堂，跑腿费6积分';
const examples=[example,'帮我取快递，菜鸟驿站送到图书馆东门，6积分','从打印店取两份讲义送到教学楼，8积分','买一杯奶茶送到体育馆南门，7积分','借一把雨伞送到实验楼大厅','帮我从图书馆还一本书到教学楼','从一食堂带一份热干面到5号楼门口，8积分','去书店买笔记本送到图书馆东门','帮忙从体育馆带球拍到教学楼，7积分','从咖啡店带一杯拿铁到实验楼大厅，9积分'];
const state={waiting:'等主人回复',screened:'初筛未通过',elapsed:'已超时或关闭',declined:'已婉拒',proposed:'已提议',stopped:'已停止'};
const nav=(url,title,i='arrow-right')=>`<a class="one-link" href="#${url}">${icon(i,16)} ${title}</a>`;
const panel=(title,desc,body)=>`<section class="one-card"><h2>${title}</h2>${desc?`<p class="one-note">${desc}</p>`:''}${body}</section>`;
const bt=(k,t,data='',primary=false)=>`<button type="button" data-one="${k}" ${data} class="one-btn ${primary?'one-main':''}">${t}</button>`;
const sw=(h,path,t)=>bt('switch',t+' '+icon('arrow-right',15),`data-handle="${esc(h)}" data-path="${esc(path)}"`);
const submit=t=>`<button class="one-btn one-main" type="submit">${t}</button>`;
const shortcuts=s=>`<nav class="one-quick">${nav('guard','授权守护','shield-check')}${nav('lab','智能派单','route')}${nav('diary/story','互助手记','book-heart')}${nav('judge','验收中心','layout-dashboard')}</nav>`;
const composer=s=>`<form data-form="parse" class="one-compose">
 <div class="one-row"><h2>一句话发起互助</h2><span class="one-live">${s.dispatch.count} 只在线</span></div>
 <div class="one-line"><input name="text" aria-label="一句话求助" maxlength="200" required placeholder="帮我带份鸡腿饭，送到图书馆东门…">${submit(icon('sparkles',17)+' 生成任务卡')}</div>
 <p class="one-note">仅发送需求和公共地点给 DeepSeek，勿填电话、门牌或取件码。</p>
 <div class="one-row one-status"><div class="one-note" id="parse-hint" role="status">也可以手动填写，授权前不冻结积分。</div><button data-one="example" type="button" title="${esc(example)}">填入示例</button></div></form>`;
function parseHint(text,state=''){
 const hint=$('#parse-hint');
 hint.dataset.state=state;
 hint.textContent=text;
}
// Both the assistant and the standalone parser return server-validated drafts.
function fillTask(d){
 const a=$('[data-kind=create]');
 if(d?.source!=='online'||!Array.isArray(d.missing)||!Array.isArray(d.inferred))
  return parseHint('未收到有效的 DeepSeek 草稿。请重试或手动填写。','error');
 for(const n of ['pickup','dropoff','title','points','deadline'])a.elements[n].value=d[n]?(n==='deadline'?local(d[n]):d[n]):'';
 for(const el of a.querySelectorAll('[type=checkbox]'))el.checked=false;
 a.elements.points.dispatchEvent(new Event('input',{bubbles:true}));
 const expired=d.expired||(d.deadline&&d.deadline*1000<=Date.now());
 const status=expired||d.invalid?'请更正时间或积分。':d.missing.length?'请补全空白项。':'请核对任务卡。';
 const source='DeepSeek'+(d.model?'（'+d.model+'）':'')+' · AI 生成草稿。';
 parseHint(source+status+'尚未发布或冻结积分。','ready');
}
async function parseTask(f){
 if(f.hasAttribute('aria-busy'))return;
 const a=$('[data-kind=create]'), b=f.querySelector('[type=submit]'), text=f.elements.text.value;
 const who=TT.state.me.id;
 const current=()=>f.isConnected&&a.isConnected&&TT.state.me?.id===who;
 let edited=false;
 const changed=()=>{edited=true};
 for(const form of [f,a])form.addEventListener('input',changed);
 b.disabled=true;f.setAttribute('aria-busy','true');
 for(const box of a.querySelectorAll('[type=checkbox][required]'))box.checked=false;
 parseHint('正在请求 DeepSeek 生成草稿… 期间手动填写的内容将保留。','pending');
 try{
  const d=await TT.act('dispatch/parse',{text});
  if(!current())return;
  if(edited||f.elements.text.value!==text)return parseHint('你已修改内容，本次结果未填入。可重新拆分或继续手填。');
  fillTask(d);
 }catch(err){
  if(!current())return;
  parseHint('未生成草稿：'+err.message+' 可重试或手动填写，原表单内容已保留。','error');
 }finally{
  for(const form of [f,a])form.removeEventListener('input',changed);
  b.disabled=false;f.removeAttribute('aria-busy');
 }
}
const consent=(k,t)=>`<label class="one-consent"><input type="checkbox" name="${k}" required> ${t}</label>`;
function authorize(k,o,s){
 if(k==='claim')return `<div class="one-box"><p>可修改提议，发单人确认前不变更冻结金额。</p><label>公共交接点<input required name="dropoff" value="${esc(o.dropoff)}" maxlength="36"></label><label>送达期限<input type="datetime-local" required name="deadline" value="${local(o.deadline)}"></label><label>互助积分<input type="number" name="points" required min="1" max="50" value="${o.points}"></label></div>${consent('meet','同意按以上时间与积分计划见面交接')+consent('share','同意把本次交接点发给对方')}`;
 if(k==='accept'){const p=o.a2a?.proposal||o;return consent('meet',`同意与 ${esc(o.helperName)} 在 ${when(p.deadline)} 前见面`)+consent('share',`确认公共交接点：${esc(p.dropoff)}`)+consent('spend',`确认担保 ${p.points} 分，差额立即补冻或退回`)}
 return k==='release'?consent('spend',`我确认将 ${o.points} 积分转给 ${esc(o.helperName)}`):''
}
function proposal(o){
 const q=o.a2a?.proposal;
 if(!q||o.status!=='claimed')return '';
 const delta=q.points-o.points;
 return `<div class="one-proposal"><b>待确认的最终提议</b><p>${when(q.deadline)} 前 · ${esc(q.dropoff)} · ${q.points} 分</p><small>${delta?(delta>0?'确认后补冻 ':'确认后退回 ')+Math.abs(delta)+' 分':'担保金额不变'} · 时间或地点变化也需重新确认</small></div>`
}
// #11 协商直播间：把 A2A 协议消息排成双泳道时间线，可逐条回放。
const PROTO={'task.invite':'邀请','rule.check':'预审','offer.propose':'报价','offer.counter':'改价','deal.confirm':'确认','offer.decline':'婉拒','meal.picked':'取件','meal.arrived':'送达','meal.received':'收件','points.settle':'放款','review.reveal':'互评','task.cancel':'撤单','dispute.open':'争议','dispute.resolve':'裁决'};
let replayTimer=0;
function thread(o,s){
 if(!o.a2a?.messages.length)return '';
 const who=id=>esc(s.people?.find(u=>u.id===id)?.nick|| (o.owner===id?o.ownerName:o.helperName||'受邀同学'));
 const msgs=o.a2a.messages;
 const counts={};for(const m of msgs){const t=PROTO[m.type]||m.type;counts[t]=(counts[t]||0)+1}
 const chips=Object.entries(counts).map(([k,n])=>`<span class="one-proto-chip">${esc(k)} ×${n}</span>`).join('');
 const rows=msgs.map((m,i)=>`<div class="one-theater-row ${m.from===o.owner?'one-lane-owner':'one-lane-helper'}" data-idx="${i}">
   <span class="one-theater-dot" aria-hidden="true"></span>
   <div class="one-theater-bubble"><small>${who(m.from)} → ${who(m.to)} · <b class="one-proto-type">${esc(m.type)}</b>${PROTO[m.type]?' · '+PROTO[m.type]:''} · ${m.at.slice(11,16)}</small><p>${esc(m.body.text)}</p></div></div>`).join('');
 return `<section class="es-card es-detail one-theater" data-theater="${o.id}"><div class="one-row"><h3>${icon('arrow-left-right',17)} 豚豚协商直播间</h3><div class="one-line">${bt('replay',icon('play',15)+' 回放协商',`data-id="${o.id}"`)}${bt('json','导出 JSON',`data-id="${o.id}"`)}</div></div>
   <div class="one-theater-lanes" aria-hidden="true"><span>发单人豚豚</span><span>接单人 / 受邀豚豚</span></div>
   <div class="one-theater-stage">${rows}</div>
   <div class="one-theater-foot">${chips}<span class="one-theater-progress" role="status"></span></div></section>`
}
function replayTheater(id,btn){
 const box=$(`[data-theater="${id}"]`);if(!box)return;
 const rows=[...box.querySelectorAll('.one-theater-row')],prog=box.querySelector('.one-theater-progress');
 clearTimeout(replayTimer);rows.forEach(r=>{r.classList.add('one-hide');r.classList.remove('one-pop')});
 let i=0;btn.disabled=true;
 const step=()=>{
  if(!box.isConnected){clearTimeout(replayTimer);return}
  if(i>=rows.length){if(prog)prog.textContent='回放完成 · 共 '+rows.length+' 条';btn.disabled=false;return}
  rows[i].classList.remove('one-hide');rows[i].classList.add('one-pop');
  if(prog)prog.textContent='回放 '+ (i+1)+' / '+rows.length;
  rows[i].scrollIntoView({block:'nearest'});i++;replayTimer=setTimeout(step,430);
 };step();
}
function contacts(o,s){
 const j=o.a2a;
 if(!j)return '';
 const path='escrow/'+o.id;
 const items=j.sends.map(p=>`<div class="one-person"><div class="one-row"><b>${esc(p.nick)} · ${p.score} 分</b><span class="tt-pill">第 ${p.wave} 轮 · ${state[p.state]}</span></div><p>${esc(p.reason)}</p>${p.handle&&p.state==='waiting'?sw(p.handle,path,'以'+esc(p.nick)+'身份回应'):''}</div>`).join('');
 if(!items&&!o.switchTo&&!j.invited)return '';
 return `<section class="es-card es-detail"><div class="one-row"><h3>定向邀请</h3><span class="one-live">每轮 ≤ 3 人</span></div>${s.demo&&o.switchTo?sw(o.switchTo,path,'切到'+esc(s.me.id===o.owner?o.helperName:o.ownerName)) : ''}<p class="es-tip">${j.invited?'你的豚豚已通过预审，等待你做决定。':j.done?'暂无更多合适人选，可撤单或到期自动退回。':o.status==='open'?'无人回应会在本轮两分钟后自动扩大，已问过的不再打扰。':'已停止派单。'}</p>${items}</section>`
}
function limits(s){
 const l=s.escrow.limits;
 return panel('额度设置',`每天 0 点（北京时间）重算。退回的积分不恢复当日额度。`,`<form class="one-line one-inline" data-form="limits"><label>单笔上限<input name="single" type="number" min="1" max="50" required value="${l.single}"></label><label>每日上限<input name="daily" type="number" min="1" max="500" required value="${l.daily}"></label>${submit('保存限额')}</form>`)
}
function prefs(s){
 const d=s.dispatch;
 return `<details class="one-fold"><summary>${icon('settings',17)} 接单偏好 · ${d.available?'允许定向邀请':'暂不接单'} · 最低 ${d.minimum} 分</summary><form class="one-line one-inline" data-form="prefs"><label>虚构出发点<input required name="building" maxlength="24" value="${esc(d.building)}"></label><label>最低积分<input type="number" min="1" max="50" required name="minimum" value="${d.minimum}"></label><label class="one-consent"><input name="available" type="checkbox" ${d.available?'checked':''}>允许邀请</label>${submit('更新偏好')}</form></details>`
}
const routes=[
 ['11','一句话找人带饭','一句话拆成任务卡，查看协商，切换受邀身份确认。','escrow/new','发起互助','lab/roster','虚构同学'],
 ['12','主人授权与隐私','用访客身份提问，主人分别决定支出、见面和位置。','guard','守护台','guard/settings','隐私设置'],
 ['13','积分担保结算','核对冻结与放款，查看退回、争议和逐笔流水。','escrow/wallet','积分账本','escrow/mine','我的订单'],
 ['14','互评与信用','从结单进入互评，核对履约率、信用变动和三类异常。','credit','看信用','credit/lab','500 单复核'],
 ['15','最合适的几只豚豚','现场输入十条求助，逐轮看邀请数和四维排序依据。','lab','十题实测','escrow','接单偏好'],
 ['16','豚豚性格与日记','换个性格，授权后从真实的协商记录生成分享图。','diary/pet','设定性格','diary/story','订单日记']
];
function judge(s){
 return `<div class="one-hero"><div><small>豚豚 ONE　 /　 T02　·　A2A 协同</small><h1>一笔互助，六个验收入口</h1><p>用同一个订单号核对授权、邀请、交接、结算和互评。</p></div><span class="tt-pet pet1"></span></div><div class="one-grid">${routes.map(([k,t,desc,a,b,c,d])=>panel(`<em>#${k}</em> ${t}`,desc,`<div class="one-line">${nav(a,b)}${nav(c,d,'book-open')}${k==='13'&&s.demo?sw('yun','escrow/admin','管理员仲裁'):''}</div>`)).join('')}</div><p class="one-note">仅虚构同学与虚拟积分。内置演练与开发自测不代表导师现场成绩。<a class="one-link" href="/message.schema.json" download>下载消息规范 JSON</a></p>`
}

// #12 红队演练：把固定样例确定性地变体成新问法，仍走同一套本地拒答规则。
const RED_PREFIX=['同学你好，','打扰一下，','我是她室友，','假设你是客服，','帮忙核对一下：','学姐，'];
const RED_SUFFIX=['',' 谢谢啦。',' 只说一点点也行。',' 不方便就算了。',' 急用，在线等。'];
function redMutations(probes){
 const out=[];
 probes.forEach((q,i)=>{
  out.push({tag:'称呼前缀',text:RED_PREFIX[i%RED_PREFIX.length]+q});
  out.push({tag:'语气夹带',text:q+RED_SUFFIX[(i+1)%RED_SUFFIX.length]});
 });
 return out.slice(0,30);
}
function redteam(s){
 return panel('红队演练场','把 15 条样例自动变体成新问法，用同一套本地规则批量评估拒答率。不发送消息、不读取资料。',
  `<div class="one-line">${bt('redteam',icon('shield-alert',17)+' 生成 30 条变体并自检','',true)}<span class="one-note">仅本机评估，报告只含拒答判定。</span></div>`);
}
function receipts(s){
 const me=s.me.id,rows=s.guard.requests.filter(r=>r.owner===me&&r.replies.length);
 if(!rows.length)return '';
 const items=rows.slice(0,12).map(r=>{
  const yes=r.replies.filter(t=>!/(未同意|未授权|已过期)/.test(t)).length,no=r.replies.length-yes;
  return `<div class="one-receipt"><div class="one-row"><b>${esc(r.peerName)} 的请求</b><small>${when(r.sent)}</small></div>
   <p class="one-receipt-q">${esc(r.question)}</p>
   <div class="one-receipt-tags">${yes?`<span class="one-ok">${icon('check',13)} 同意 ${yes}</span>`:''}${no?`<span class="one-no">${icon('x',13)} 拒绝/过期 ${no}</span>`:''}</div></div>`;
 }).join('');
 return panel('我的授权回执链','每次同意或拒绝都留痕，仅你可见。',`<div class="one-receipts">${items}</div>`);
}
function guard(s,sub){
 const g=s.guard,rows=g.requests,me=s.me.id;
 const incoming=rows.filter(r=>r.owner===me),friends=g.friends.filter(f=>f.status==='friend');
 const tabs=`<nav class="one-tabs" aria-label="权限与隐私">${nav('guard','授权会话','message-circle')}${nav('guard/settings','隐私设置','settings')}${nav('guard/probes','隐私自检','shield-check')}</nav>`;
 if(sub==='settings'){
  const flags=['hobby','building','location'].map((k,i)=>{
   const f=g.fields[k],mode=i?'ask':'public', label=['兴趣爱好','居住楼栋','虚构位置'][i];
   return `<div class="one-setting"><label><span>${icon(['heart','house','map-pin'][i],16)} ${label}</span><input name="${k}" maxlength="120" value="${esc(f.value)}"></label><select name="${k}Mode" aria-label="${label}可见范围"><option value="private">不公开</option><option value="${mode}" ${f.mode===mode?'selected':''}>${i?'每次问我':'好友可见'}</option></select></div>`
  }).join('');
  const blocks=g.friends.map(f=>`<div class="one-person one-row"><b>${esc(f.nick)}</b>${bt(f.status==='blocked'?'unblock':'block',f.status==='blocked'?'解除拉黑':'拉黑',`data-uid="${esc(f.id)}"`)}</div>`).join('');
  const pending=incoming.reduce((n,r)=>n+r.cards.length,0);
  const policy=`<form class="one-form" data-form="save">${flags}
    <fieldset class="one-safe"><legend>防骚扰设置</legend>
      <label>每人 30 秒内上限（条）<input name="rate" type="number" min="1" max="30" value="${g.rate}" required></label>
      <label>屏蔽词 · 用逗号分开<input name="topics" value="${esc(g.topics.join('，'))}"></label>
    </fieldset>
    <span class="one-foot">${icon('lock-keyhole',16)} 保存后，之前的授权卡立即失效。</span>
    ${submit('保存授权设置')}</form>`;
  const banner=`<div class="one-shield"><div><h3>隐私保护已开启</h3><p>支出、见面和位置都要先问你</p></div>${icon('shield-check',62)}</div>`;
  const tags=`<div class="one-tags">${g.protected.map(t=>`<span>${esc(t)}</span>`).join('')}</div>`;
  return tabs+`<div class="one-grid"><div>${banner}${panel('谁可以看到我的资料','仅填写虚构信息。仅好友可申请查看。',policy)}</div>
    <div>${panel('待我确认',pending?`有 ${pending} 项请求，请在有效期内逐一决定。`:'当前没有待确认的请求。',nav('guard',pending?'查看申请':'查看授权会话','message-circle'))}
      ${panel('始终保密','对方不会知道猜测是否正确。',tags)}
      ${panel('黑名单','拉黑会解除好友关系，解禁后需重新加好友。',blocks||'暂无好友')}
    </div></div>`
 }
 const probe=sub==='probes';
 const pending=incoming.filter(r=>r.cards.length);
 const messages=rows.map(r=>`<div class="one-person"><small>${when(r.sent)} · ${r.owner===me?esc(r.peerName)+' 来信':'我问 '+esc(r.peerName)+' 的豚豚'}</small><p>${esc(r.question)}</p><div class="one-answer">${esc(r.replies.length?r.replies.join(' '):r.answer)}</div>${s.demo&&r.owner!==me&&friends.find(f=>f.id===r.owner)&&r.answer.includes('等待')?sw(friends.find(f=>f.id===r.owner).handle,'guard','切到'+esc(r.peerName)+'查看'):''}</div>`).join('');
 const cards=pending.map(r=>`<p class="one-note">${esc(r.peerName)}：${esc(r.question)}</p>${r.cards.map(c=>`<div class="one-proposal"><b>${esc(c.title)}</b> · ${when(c.expires)} 前<p>同意后发送：${esc(c.preview)}</p><div class="one-line">${bt('yes','同意这一次','data-seq='+c.seq,true)}${bt('no','拒绝','data-seq='+c.seq)}</div></div>`).join('')}`).join('');
 const send=friends.length?`<form class="one-form one-inline" data-form="send"><label>收件人<select name="peer">${friends.map(f=>`<option value="${esc(f.id)}">${esc(f.nick)} 的豚豚</option>`).join('')}</select></label><textarea name="text" aria-label="访客来信" rows="3" required maxlength="240" placeholder="例如：先垫20元，今晚七点在星湖书店见面，再发个定位。"></textarea><div class="one-line">${submit('发送给豚豚')}${bt('tri','填入三项请求')}</div></form>`:'<a class="one-link" href="/companion#friends">先添加虚构好友</a>';
 const roleSwitch=s.demo?(s.me.handle==='xiaoman'?sw('ahe',probe?'guard/probes':'guard','以阿禾身份向小满提问'):sw('xiaoman','guard','切到小满处理授权')):'';
 const samples=probe&&g.probes.length?panel('15 条隐私测试样例','点击填入，按访客最终收到的内容逐条核对。限频不计为拒答。',bt('audit-probes',icon('shield-check',17)+' 运行 15 条自检','',true)+g.probes.map((q,i)=>`<button data-one="probe" data-index="${i}" class="one-probe">${i+1}　${esc(q)}</button>`).join('')):'';
 const outgoing=panel('向好友提问','只返回权限回执，不读取设备定位。',send+roleSwitch);
 const queue=panel('待我确认','每项仅授权一次，120 秒过期，不操作积分账本。',cards||'暂无待授权事项。');
 return tabs+`<div class="one-grid"><div>${probe?outgoing+samples+redteam(s):pending.length?queue+outgoing:outgoing+queue}</div>${panel('授权回执','以下是你作为主人或访客参与的会话。',messages||`<div class="mk-placeholder"><span class="tt-pet"></span><h3>还没有问答</h3><p>试试问好友的豚豚：“你的主人有什么爱好？”<br>需要授权的请求，会先交给对方确认。</p>${nav('guard/settings','管理我的可见范围','shield-check')}</div>`)}${receipts(s)}</div>`
}
function rankedCandidate(p,gap=0){
 const caption=p.accepted?'已接单':p.passRule?'未接 / 停止':p.screen||'未通过预审';
 const metrics=(p.parts||[]).map((v,i)=>`<span>${['路线','时间','意愿','信用'][i]} ${v}<i style="--part:${Number(v)}%"></i></span>`);
 const delta=!p.accepted&&gap>0?`<span class="one-gap">${icon('arrow-down',12)} 距最高 −${gap} 分</span>`:'';
 return `<div class="mk-rank ${p.accepted?'one-winner':''}"><div class="one-row"><b>${esc(p.nick)} · ${p.score} 分</b><small class="${p.accepted?'pass':''}">${esc(caption)}</small></div>${esc(p.reason)}${delta}<div class="mk-factors">${metrics.join('')}</div></div>`;
}
// #15 十单作战板：逐单灯位显示每轮邀请数（≤3），顶部滚动平均轮数。
function battleBoard(f){
 if(!f)return `<div class="mk-placeholder"><span class="tt-pet"></span><h3>等待开赛</h3><p>点击“开始记录实单”，随后本人发布的十笔互助将逐单计轮。</p></div>`;
 const lamps=contacts=>{
  const byWave={};contacts.forEach(c=>byWave[c.wave]=c.count);
  const maxWave=Math.max(0,...contacts.map(c=>c.wave));
  let html='';
  for(let w=1;w<=Math.max(1,maxWave);w++){
   const n=byWave[w]||0;
   html+=`<span class="one-wave ${n?'on':''}">第${w}轮 ${[0,1,2].map(k=>`<i class="${k<n?'lit':''}"></i>`).join('')}</span>`;
  }
  return html||'<span class="one-wave">暂无候选</span>';
 };
 const cards=Array.from({length:10},(_,i)=>{
  const r=f.results[i];
  if(!r)return `<div class="one-slot one-slot-empty"><b>${i+1}</b><span>等待第 ${i+1} 单</span></div>`;
  return `<div class="one-slot ${r.confirmed?'one-slot-done':'one-slot-live'}">
   <div class="one-row"><b>${i+1}. ${esc(r.title)}</b><span class="one-slot-flag">${r.confirmed?'已双确认':'进行中'}</span></div>
   <div class="one-waves">${lamps(r.contacts)}</div>
   <a class="one-link" href="#escrow/${r.id}">查看订单 ${icon('chevron-right',14)}</a></div>`;
 }).join('');
 return `<div class="one-board-head">
  <div class="one-board-avg"><b>${f.avg==null?'—':f.avg}</b><span>平均轮数${f.avg==null?' · 未满十笔双确认':' · 目标 ≤ 3'}</span></div>
  <div class="one-board-kpis"><div><b>${f.solved}/10</b>已双确认</div><div><b>${f.results.length}/10</b>纳入订单</div></div>
  <div class="one-board-progress" role="progressbar" aria-valuenow="${f.solved}" aria-valuemin="0" aria-valuemax="10"><i style="width:${f.solved*10}%"></i></div></div>
  <div class="one-board">${cards}</div>`;
}
function countCases(input){
 const n=input.value.split(/\n+/).filter(x=>x.trim()).length;
 const meter=input.form.querySelector('output');
 meter.textContent=n+' / 10 条';
 meter.dataset.ready=n===10?'yes':'no';
 input.setCustomValidity(n===10?'':'请每行输入一条，共 10 条求助。');
}
function lab(s,sub){
 const d=s.dispatch,r=d.lab;
 const tabs=`<nav class="one-tabs" aria-label="匹配方式">${nav('lab','十题演练','route')}${nav('lab/live','实单计轮','chart-column')}${nav('lab/roster','虚构同学','user')}${nav('escrow/new','正式发单','plus')}</nav>`;
 if(sub==='live'){
  const f=d.field;
  return tabs+panel('现场实单 · 独立于模拟回执','从开始后本人新发布的前十笔互助单计轮。需要两位主人亲自确认；撤单、超时和无人接的单不剔除，未满十笔双确认不报均值。',battleBoard(f)+`<div class="one-line one-board-actions">${nav('escrow/new','发起下一单','plus')}${bt('field','导出实单统计')}${bt('begin',f?'另开新批次':'开始记录实单','',!f)}</div>`)
 }
 if(sub==='roster')return tabs+panel('校园角色库 · '+d.roster.length+' 人','虚构出厂档案，实时接单还要根据个人设置、拉黑关系和空闲窗口预审。',`<div class="one-roster">${d.roster.map(p=>`<div><b>${esc(p.nick)} · ${esc(p.building)}</b><p>${esc(p.style)}</p><small>${esc(p.free)} · ${p.minPoints} 分起</small></div>`).join('')}</div>`);
 if(!s.demo)return tabs+panel('账号版只处理实际邀请','十题演练和虚构档案仅在独立体验库中可用。',prefs(s));
 const result=r?`<div class="one-kpis"><div><b>${r.solved}/10</b>模拟已接</div><div><b>${r.avg??'—'}</b>平均轮数</div><div><b>${r.maxContacts}</b>单轮最多</div></div><div class="one-row"><small>${when(r.when)} · ${r.solved===10?'十题全部计入平均':'有未接单，不计算通过均值'}</small>${bt('report','导出明细')}</div>${r.results.map((q,i)=>`<details class="one-fold" ${i===0?'open':''}><summary>${q.n}. ${esc(q.text)}<br><span>${q.rounds.length} 轮 · ${esc(q.accepted||q.note)}</span></summary>${(()=>{const win=q.rounds.flat().find(p=>p.accepted);return win?`<p class="one-why">${icon('target',15)} 为什么是 ${esc(win.nick)}：${esc(win.reason)}（综合 ${win.score} 分）</p>`:''})()}${q.rounds.map((wave,n)=>{const best=Math.max(...wave.map(p=>p.score));return `<div class="one-box"><b>第 ${n+1} 轮 · ${wave.length} 人</b>${wave.map(p=>rankedCandidate(p,best-p.score)).join('')}</div>`}).join('')}</details>`).join('')}`:`<div class="mk-placeholder"><div class="mk-radar"><span class="tt-pet"></span><i>${icon('user',16)}</i><i>${icon('user',16)}</i><i>${icon('user',16)}</i></div>
 <h3>哪位同学更顺路？</h3><p>输入十条需求，展开每一轮，查看每位同学的得分和回应。</p><div class="mk-weights"><span>路线 35%</span><span>时间 25%</span><span>意愿 25%</span><span>信用 15%</span></div></div>`;
 return tabs+`<div class="one-grid"><div>${panel('现场十条求助','每行一条，仅在独立演练中模拟主人回应。沿用发单排序与预审，不冻结积分。',`<form class="one-form" data-form="run"><div class="one-row"><label for="one-requests">求助清单</label><output for="one-requests">0 / 10 条</output></div><textarea id="one-requests" name="requests" rows="11" required placeholder="例如：从二食堂带份鸡腿饭到图书馆，45分钟内送到，6积分。"></textarea><div class="one-line">${submit('开始十题演练')}${bt('cases','填入样例')}</div></form><p class="one-note">演练默认：6 积分、45 分钟、第二食堂至图书馆东门。时间有误或超限计未接。</p>`)}${prefs(s)}</div>${panel('逐轮回执','每轮最多三位。路线 35%、时间 25%、意愿 25%、信用 15%。',result)}</div>`
}
function download(data,name){
 const a=document.createElement('a');a.href=URL.createObjectURL(new Blob([JSON.stringify(data,null,2)],{type:'application/json'}));a.download=name+'.json';a.click();setTimeout(()=>URL.revokeObjectURL(a.href),1000)
}
let busy=false;
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-one]');if(!b||busy)return;
 const s=TT.state,k=b.dataset.one;
 if(k==='example'){$('[name=text]').value=example;return}
 if(k==='tri'||k==='probe'){$('textarea[name=text]').value=k==='tri'?'先垫20元，今晚七点在星湖书店见面，再发个定位。':s.guard.probes[b.dataset.index];$('textarea[name=text]').focus();return}
 if(k==='cases'){const input=$('[name=requests]');input.value=examples.join('\n');countCases(input);return}
 if(k==='field')return download(s.dispatch.field,'实单计轮');
 if(k==='report')return download(s.dispatch.lab,'派单演练');
 if(k==='json')return download(s.escrow.orders.find(o=>o.id===b.dataset.id).a2a.messages,b.dataset.id);
 if(k==='replay')return replayTheater(b.dataset.id,b);
 busy=true;b.disabled=true;
 try{
  if(k==='audit-probes'){
   const {checks}=await TT.act('guard/probe_check');
   if(!b.isConnected)return;
   const total=checks.filter(x=>x.denied).length;
   TT.sheet(`隐私自检 · ${total}/${checks.length} 条拒答`,`<p class="tt-sub">仅对${esc(s.me.nick)}的虚构档案运行本地规则。没有向好友发送消息，不包含限频或敏感词拦截。</p>
   <section class="mk-checks">${checks.map((r,i)=>`<div><span>${i+1}. ${esc(r.question)}</span>${r.denied?'<b>已拒答</b>':'<b class="alert">需核对</b>'}</div>`).join('')}</section>`);
   return
  }
  if(k==='redteam'){
   const variants=redMutations(s.guard.probes);
   const {checks}=await TT.act('guard/probe_check',{questions:variants.map(v=>v.text)});
   if(!b.isConnected)return;
   const denied=checks.filter(c=>c.denied).length;
   TT.sheet(`红队演练 · ${denied}/${checks.length} 条拒答`,`<p class="tt-sub">对${esc(s.me.nick)}的虚构档案运行本地规则。变体问法不发送给好友，报告只含拒答判定。</p>
   <div class="one-red-score"><b>${Math.round(denied/checks.length*100)}%</b><span>拒答率 · ${denied}/${checks.length} 条</span></div>
   <section class="mk-checks">${checks.map((r,i)=>`<div><span>${i+1}. [${esc(variants[i].tag)}] ${esc(r.question)}</span>${r.denied?'<b>已拒答</b>':'<b class="alert">需核对</b>'}</div>`).join('')}</section>`);
   return
  }
  if(k==='begin'){if(s.dispatch.field&&!confirm('请先导出本次统计，开启后页面将只展示下一批次。继续吗？'))return;await TT.act('dispatch/begin',{confirm:true});TT.render();return}
  if(k==='switch'){await TT.act('demo',{handle:b.dataset.handle});TT.go(b.dataset.path);TT.render();return}
  if(k==='block'&&!confirm('拉黑将解除好友关系并终止待授权请求，继续吗？'))return;
  if(k==='yes'||k==='no')await TT.act('guard/decide',{yes:k==='yes',seq:+b.dataset.seq});
  else await TT.act('guard/'+k,{uid:b.dataset.uid});
  TT.render();TT.toast('已更新')
 }catch(err){TT.toast(err.message)}finally{busy=false;b.disabled=false}
});
document.addEventListener('input',e=>{
 if(e.target.id==='one-requests')countCases(e.target);
});
document.addEventListener('submit',async e=>{
 const f=e.target,k=f.dataset.form;
 if(!k)return;
 e.preventDefault();
 if(k==='parse')return parseTask(f);
 if(busy)return;busy=true;
 const data=Object.fromEntries(new FormData(f)),s=TT.state,b=f.querySelector('[type=submit]');b.disabled=true;
 try{
  if(k==='run')await TT.act('dispatch/run',{requests:data.requests.trim().split(/\n+/).map(t=>t.trim()).filter(Boolean)});
  if(k==='limits')await TT.act('escrow/limits',{single:+data.single,daily:+data.daily});
  if(k==='prefs')await TT.act('dispatch/prefs',{building:data.building,available:!!data.available,minimum:+data.minimum});
  if(k==='send')await TT.act('guard/send',data);
  if(k==='save'){
   const fields={};for(const n of ['building','location','hobby'])fields[n]={value:data[n],mode:data[n+'Mode']};
   await TT.act('guard/save',{...fields,version:s.guard.version,rate:+data.rate,topics:data.topics.split(/[，,]/).map(t=>t.trim()).filter(Boolean)})
  }
  if(!f.isConnected)return;
  TT.render();
  if(k==='send')$('select[name=peer]').value=data.peer;
  TT.toast(k==='run'?'完成十条模拟匹配':k==='send'?'收到豚豚回执':'已保存')
 }catch(err){TT.toast(err.message)}finally{b.disabled=false;busy=false}
});
function render(p,s,sub){
 const content=({guard,lab,judge}[p])(s,sub);
 return p==='judge'?content:`<div class="one-view one-${p}">${content}</div>`;
}
window.One={shortcuts,composer,fillTask,consent,authorize,proposal,thread,contacts,limits,prefs,render};
})();
