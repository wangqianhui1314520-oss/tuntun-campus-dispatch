(() => {
'use strict';
const $=s=>document.querySelector(s), app=$('#tt-app'),pop=$('#tt-pop');
const esc=v=>String(v??'').replace(/[&<>"']/g,x=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[x]));
const alias={'home':'house','arrow-right-left':'arrow-left-right','alert-triangle':'triangle-alert','check-circle-2':'circle-check-big','more-horizontal':'ellipsis','help-circle':'circle-help'};
function icon(k,n=19){
 const map=window.TTicons;
 return `<svg width="${+n||19}" height="${+n||19}" viewBox="0 0 24 24" fill="none" aria-hidden="true" stroke="currentColor" stroke-width="1.85" stroke-linecap="round" stroke-linejoin="round">${map[alias[k]||k]||map.sparkles}</svg>`;
}
const pet=n=>`<span class="tt-pet pet${n}" aria-hidden="true"></span>`;
const mark=()=>Market.mark(s);
const STATUS={open:'待接单',claimed:'待确认',agreed:'待取件',picked:'配送中',arrived:'待收件',received:'待放款',settled:'已结算',cancelled:'已撤单',expired:'已超时',disputed:'争议中',refunded:'已退款'};
const links={home:['layout-dashboard','互助首页'],escrow:['arrow-right-left','互助大厅'],guard:['shield-check','授权守护'],credit:['medal','信用站'],diary:['book-heart','豚豚日记'],lab:['route','智能派单'],judge:['layout-dashboard','验收中心'],ops:['chart-column','运营中心'],more:['menu','更多']};
const actions={'owner:claimed':'确认接单人','helper:agreed':'出发取件','helper:picked':'确认送达','owner:arrived':'确认收件','owner:received':'授权放款'};
let s=null, noteTimer, loading=0, sequence=0, refreshTimer, stopped=false, showSignUp=false;
const company=location.pathname==='/enterprise';
const page=()=>location.hash.slice(1)||(company?'ops':'home');
const go=path=>{pop.close();if(page()===path)render();else location.hash=path};
function toast(message){
 const t=$('#tt-toast');
 (pop.open?pop:document.body).appendChild(t);
 t.textContent=message;t.classList.add('on');clearTimeout(noteTimer);
 noteTimer=setTimeout(()=>t.classList.remove('on'),3000)
}
function sheet(title,html){
 const t=$('#tt-toast');if(pop.contains(t))document.body.append(t);
 pop.innerHTML=`<div class="tt-between"><h2>${title}</h2><button type="button" class="tt-icon" data-tt="close" aria-label="关闭">${icon('x')}</button></div>${html}`;
 pop.showModal();
}
pop.addEventListener('click',e=>{if(e.target===pop){const r=pop.getBoundingClientRect();if(e.clientX<r.left||e.clientX>r.right||e.clientY<r.top||e.clientY>r.bottom)pop.close()}});
pop.addEventListener('close',()=>{const t=$('#tt-toast');if(pop.contains(t))document.body.append(t)});
async function request(path,data){
 const headers=company?{'X-Tuntun-Surface':'enterprise'}:{};
 if(data){headers['Content-Type']='application/json';if(s?.me)headers['X-Tuntun-User']=s.me.id}
 let res;
 try{res=await fetch('/api/'+path,{method:data?'POST':'GET',body:data?JSON.stringify(data):undefined,cache:'no-store',headers})}catch{throw new Error('连接中断，请检查本机服务。')}
 const r=await res.json().catch(()=>({error:'服务连接异常，请刷新后重试。'}));
 if(!res.ok||r.error)throw new Error(r.error||'操作未完成，请刷新。');return r
}
async function sync(paint=false){
 const tick=++sequence;
 const next=await request('plus');
 if(tick!==sequence)return;
 const changed=s?.me?.id!==next.me?.id,dirty=JSON.stringify(next)!==JSON.stringify(s);
 if(changed){pop.close();s=next;render();return}
 if(!paint||dirty){s=next;if(paint)render()}
}
async function act(path,body={}){
 loading++;sequence++;
 try{
  const who=s?.me?.id;
  const r=await request(path,body);
  await sync();
  if(who&&s?.me?.id!==who&&!['demo','logout','login','register'].includes(path))throw new Error('身份发生变化，请重新核对。');
  return r;
 }catch(err){
  try{await sync()}catch{}
  throw err;
 }finally{loading--}
}
async function ai(section,b){return (await act('insight/'+section,b)).insight}
window.TT={esc,icon,sheet,go,toast,act,ai,render,get state(){return s}};
function tasks(){
 const rows=[];
 for(const r of s.guard?.requests||[])if(r.cards.length)rows.push(['授权待确认',r.peerName+' · '+r.cards.length+' 项','guard','shield-check','gold']);
 for(const o of s.escrow?.orders||[]){
  const role=o.owner===s.me.id?'owner':o.helper===s.me.id?'helper':'';
  if(o.a2a?.invited)rows.push(['回应邀请',o.title,'escrow/'+o.id,'route','mint']);
  const todo=actions[role+':'+o.status];
  if(todo)rows.push([todo,o.title,'escrow/'+o.id,'package-check','blue']);
  if(o.status==='disputed'&&(role||s.admin))rows.push([role?'查看争议':'处理争议',o.title,'escrow/'+o.id,'scale','red']);
 }
 for(const r of s.credit?.pending||[])rows.push(['去评价',r.title,'credit/rate/'+r.id,'star','gold']);
 if(s.admin&&s.credit)for(const q of s.credit.queue.filter(x=>!x.result))rows.push(['信用复核',q.title,'credit/admin','shield-alert','red']);
 if(s.diary&&!s.diary.days[0]?.entry)rows.push(['写日记','记下今天的校园故事','diary/write','pen-line','pink']);
 return rows
}
const ttRow=(name,text,href,ic,cls='blue')=>`<a href="#${esc(href)}" class="tt-task"><span class="tt-spot ${cls}">${icon(ic)}</span><div><b>${esc(name)}</b><small>${esc(text)}</small></div>${icon('chevron-right',17)}</a>`;
function switcher(){
 sheet('切换体验身份',`<p class="tt-sub">这些虚构账号共用本机体验库。切换身份后，当前浏览器的其他标签页也会同步切换。</p><div class="tt-roles">${s.people.map((u,i)=>`<button data-tt="demo" data-as="${u.handle}" ${s.me?.id===u.id?'disabled':''}>${pet(i%3+1)}<span><b>${esc(u.nick)}</b><small>${u.role}</small></span>${s.me?.id===u.id?icon('check'):''}</button>`).join('')}</div>`)
}
function tools(){return Market.tools(s)}
const panel=(title,url,contents,more='查看全部')=>`<section class="tt-panel"><div class="tt-between"><h2>${title}</h2>${url?`<a class="tt-txt" href="${url}">${more} ${icon('chevron-right',15)}</a>`:''}</div>${contents}</section>`;
const blank=text=>`<p class="tt-blank">${esc(text)}</p>`;
function operations(){
 return panel('企业工作台',null,'<p class="tt-sub">仅企业管理员可访问。请使用已授权的企业账号登录。</p>'+(s.demo?'<button class="tt-btn" data-tt="demo" data-as="yun">体验管理员 · 云朵</button>':'<button class="tt-btn" data-tt="logout">退出并更换账号</button>'));
}
function auth(){
 const reg=showSignUp;
 app.innerHTML=`<main class="tt-auth"><section class="tt-authpic">${mark()}<div><small>校园互助 · 虚拟积分沙盒</small><h1>${s.edition==='12'?'你的资料，<br>由你来决定。':'顺路，<br>也顺手帮个忙。'}</h1><p>${s.edition==='12'?'设置可见范围，逐项确认好友请求。':'从第一笔互助，到一起写下的校园故事。'}</p></div><div class="tt-friends">${pet(2)}${pet(1)}${pet(3)}</div></section>
 <section class="tt-authform">${mark()}<form id="tt-login"><h1>${reg?'创建你的豚豚':company?'企业管理员登录':'欢迎回来'}</h1><p class="tt-sub">${reg?'请使用虚构昵称。':'登录账号，开始你的校园互助。'}</p>
 ${reg&&s.inviteRequired?'<label>邀请码<input name="invite" required autocomplete="off"></label>':''}
 <label>账号<input name="handle" required maxlength="24" pattern="[a-zA-Z0-9_]{3,24}" autocomplete="username" placeholder="3–24 位字母、数字或下划线"></label>
 <label>密码<input type="password" minlength="8" maxlength="100" name="password" required autocomplete="${reg?'new-password':'current-password'}" placeholder="至少 8 位"></label>
 ${reg?'<label>昵称<input name="nick" required maxlength="12" placeholder="大家怎么称呼你？"></label>':''}
 <button class="tt-btn" type="submit">${reg?'注册并登录':'登录'} ${icon('arrow-right')}</button>
 <button type="button" data-tt="reg" class="tt-txt">${reg?'已有账号？返回登录':'还没有账号？立即注册'}</button></form></section></main>`
}
function render(){
 if(!s)return;
 if(company&&page()==='home'){location.replace('/#home');return}
 Market.setUser(s);
 if(!s.me){Pilot.mount(s,"");if(!s.demo)return auth();app.innerHTML='<div class="tt-loading"><button class="tt-btn" data-tt="switch">选择体验身份</button></div>';return}
 const route=Market.route(s,page());
 const [p,...parts]=route.split('/'),sub=parts.join('/'),rows=tasks();
 document.title=Market.title(s,route)+' · 豚豚 ONE';
 if(p==='ops'&&s.admin&&s.enterprise){
  Pilot.mount({},'');
  document.title='企业工作台 · 豚豚 ONE';
  return Enterprise.mount(app,s,route);
 }
 app.innerHTML=Market.shell(s,route,rows);
 const root=$('#tt-page');
 if(p==='home')Market.home(root,s,rows,STATUS);
 else if(['guard','judge','lab'].includes(p))root.innerHTML=One.render(p,s,sub);
 else if(p==='ops')root.innerHTML=operations();
 else if(p==='messages')root.innerHTML=panel('消息与待办','/companion#messages',rows.map(t=>ttRow(...t)).join('')||blank('暂时没有需要处理的消息。'),'好友会话');
 else if(p==='more')root.innerHTML=Market.center(s,rows);
 else {
  const mod={escrow:window.Escrow,credit:window.Credit,diary:window.Diary}[p];
  if(!mod)throw new Error('页面资源未加载，请重试');
  mod.render(root,s,sub);
  if(route==='escrow/new')Market.fillDraft(s);
 }
 Market.finish(root,s,route);
 Pilot.mount(s,route);
}
document.addEventListener('submit',async e=>{
 if(e.target.id!=='tt-login')return;e.preventDefault();
 if(loading)return;
 const data=Object.fromEntries(new FormData(e.target));
 try{await act(showSignUp?'register':'login',data);showSignUp=false;render()}catch(e){toast(e.message)}
});
document.addEventListener('click',async e=>{
 if(e.target.closest('#tt-pop a'))pop.close();
 const b=e.target.closest('[data-tt]');
 if(!b)return;
 const a=b.dataset.tt;
 try{
 if(a==='reg'){showSignUp=!showSignUp;return auth()}
 if(a==='close')return pop.close();
 if(a==='todo')return sheet('全部待办',tasks().map(t=>ttRow(...t)).join('')||blank('暂无新待办。'));
 if(a==='account')return sheet('我的账号',`<p class="tt-sub">${esc(s.me.nick)} · @${esc(s.me.handle)}${s.admin?' · 运营管理员':''}</p>${tools()}${s.demo?'<button class="tt-nav-item" data-tt="switch">切换体验身份</button>':'<button class="tt-nav-item" data-tt="logout">退出登录</button>'}`);
 if(a==='switch')return switcher();
 if(a==='logout'||a==='demo'){
  if(loading)return toast('请等待当前操作结束。');
  pop.close(); await act(a,a==='demo'?{handle:b.dataset.as}:{});
  go(a==='demo'&&s?.admin&&s?.enterprise?'ops':'home');
 }
 if(a==='retry')location.reload()
 }catch(e){toast(e.message)}
});
window.addEventListener('hashchange',()=>{pop.close();render();window.scrollTo(0,0)});
async function poll(){
 if(loading||document.hidden||pop.open)return;
 const hold=document.querySelector('dialog[open],.modal,[data-hold],#tt-page form:not(.one-inline), #tt-page textarea:focus, #tt-page input:focus,#tt-page select:focus, #tt-login');
 try{
   if(hold){
     const who=s?.me?.id, seq=sequence, res=await request('plus');
     if(seq===sequence&&(who!==res.me?.id||s?.admin!==res.admin)){pop.close();s=res;render()}
   }else await sync(true);
   if(stopped){toast('已重新连接');stopped=false}
 }catch(e){if(!stopped)toast('连接中断，正在重试…');stopped=true}
}
document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll()});
window.addEventListener('DOMContentLoaded',async()=>{
 try{
  s=await request('plus');
  if(s.demo&&!s.me)await act('demo',{handle:page().split('/')[0]==='ops'?'yun':'xiaoman'});
  render();refreshTimer=setInterval(poll,3500);
 }catch(e){console.error(e);app.innerHTML=`<div class="tt-loading">${esc(e.message)}<button class="tt-btn" data-tt="retry">重新加载</button></div>`}
})
})();





