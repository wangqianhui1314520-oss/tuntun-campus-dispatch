/* A single per-login assistant. Keep form state out of the polling page tree. */
(() => {
'use strict';
const {icon,esc}=TT, $=q=>document.querySelector(q);
const wide=matchMedia('(min-width: 1080px)');
const meal=['utensils','帮我带一份鸡腿饭','帮我从第二食堂带一份照烧鸡腿饭，45分钟内送到图书馆东门，6积分'];
const parcel=['package','顺路取个快递','帮我从菜鸟驿站取快递，40分钟内送到图书馆东门，6积分'];
const track=['bike','我的订单到哪了？'];
const balance=['wallet','我现在有多少积分？'];
const privacy=['eye','我有哪些信息是公开的？'];
const prompts={
 all:[meal,track,privacy],
 11:[meal,parcel,track],
 12:[privacy,['shield-check','有哪些申请等我确认？'],['lock-keyhole','怎样隐藏我的位置？']],
 13:[balance,['receipt-text','为什么我少了8积分？'],['scale','怎么申请退款？']],
 14:[['medal','我的信用分怎么算？'],['star','为什么这单没加分？'],['scale','我想申诉']],
 15:[['route','谁适合帮我取快递？','帮我找一个最合适的人取快递'],['utensils','试试匹配带饭的同学',meal[2].replace('帮我从','帮我匹配从')],track],
 16:[['book-heart','帮我写一篇今天的日记吧'],['archive','记忆管理'],['heart','互助故事能分享吗？']]
};
const intros={
 all:'告诉我想带什么，或问问订单进度。',11:'说说带什么、从哪取、送到哪。',12:'我可以帮你核对权限，也能收紧可见范围。',13:'一起核对积分流水、冻结和退款。',14:'查看分数变化，了解互评与申诉。',15:'说出需求，我来找顺路的同学。',16:'从今天的互助里，挑一件写进日记。'
};
const parts={11:'跑腿',12:'隐私',13:'账本',14:'信用',15:'匹配',16:'日记'};
const button=(key,label,ic)=>`<button type="button" data-pilot="${key}" title="${label}" aria-label="${label}">${icon(ic,18)}</button>`;
document.body.insertAdjacentHTML('beforeend',`
 <button id="pilot-launch" hidden data-pilot="open" aria-label="打开豚豚助手" aria-controls="pilot"><img src="/tuntun.svg" alt=""><b>AI</b></button>
 <div id="pilot-shade" data-pilot="toggle" hidden></div>
 <aside id="pilot" aria-label="豚豚助手" hidden>
  <header><img src="/tuntun.svg" alt=""><div><h2>豚豚助手</h2><span id="pilot-mode"></span></div>
   ${button('clear','清空对话','trash-2') + button('settings','助手设置','settings') + button('toggle','收起助手','x')}
  </header>
  <div id="pilot-log" role="log" aria-live="polite"></div>
  <div id="pilot-tips"></div>
  <form id="pilot-form">
   <textarea id="pilot-input" rows="2" maxlength="500" aria-label="发给豚豚助手" placeholder="和豚豚说说你想做什么…" required></textarea>
   <button type="submit" id="pilot-send" aria-label="发送">${icon('arrow-up',21)}</button>
  </form>
  <div id="pilot-note"></div>
 </aside>`);
const panel=$('#pilot'), log=$('#pilot-log'), launch=$('#pilot-launch'), input=$('#pilot-input'), pop=$('#tt-pop');
let owner, route, pageType, opened=false, busy=false, error='', cache='', pendingJournal, linked=false, generation=0;
let preferred=null, defaultOpen=false;
function display(reset=false){
 const on=!!owner&&opened, overlay=on&&!wide.matches;
 document.body.classList.toggle('pilot-open',on);
 document.body.classList.toggle('pilot-overlay',overlay);
 $('#tt-app').inert=overlay;
 const bar=$('.tt-top [data-pilot="open"]');
 if(bar){bar.setAttribute('aria-expanded',String(on));bar.setAttribute('aria-controls','pilot')}
 panel.hidden=!on;
 launch.hidden=!owner||on||!!(wide.matches&&bar?.getClientRects().length);
 $('#pilot-shade').hidden=!overlay;
 if(overlay){panel.setAttribute('role','dialog');panel.setAttribute('aria-modal','true')}
 else {panel.removeAttribute('role');panel.removeAttribute('aria-modal')}
 if(on&&reset)log.scrollTop=log.scrollHeight;
}
function toggle(show){
 if(wide.matches)preferred=show;
 opened=show;display(true);
 if(show){if(wide.matches)input.focus();else panel.querySelector('[data-pilot=toggle]').focus()}
 else (launch.hidden?$('.tt-top [data-pilot="open"]'):launch)?.focus({preventScroll:true});
}
function context(s,path){
 if(path==='home')return s.edition;
 if(path==='escrow/wallet'||path==='escrow/admin')return '13';
 if(path.startsWith('escrow/')&&s.edition==='13')return '13';
 return ({guard:'12',escrow:'11',credit:'14',lab:'15',diary:'16'})[path.split('/')[0]]||s.edition;
}
// Use verified task fields, not the assistant's free text, for price and route.
const changes=[['timer','改时间','送达时间改为'],['map-pin','换地点','交接点改为'],['coins','改积分','跑腿费改为']];
function taskCard(t){
 const task=t.task, incomplete=task.missing?.length||task.invalid||task.expired;
 const [ic,label]=({'取件':['package','快递代取'],'带饭':['utensils','带饭互助'],'打印':['file-text','打印代取']})[task.kind]||['shopping-bag','互助任务'];
 const guessed=k=>task.inferred?.includes(k)?'（暂估）':'';
 const deadline=t.facts.find(([k])=>k==='截止时间')?.[1]||'待补充';
 const photo=['all','11'].includes(TT.state.edition)&&/鸡腿饭/.test(task.title||'');
 const spot=(name,k)=>`<div><small>${name}${guessed(k)}</small><strong>${esc(task[k]||'待补充')}</strong></div>`;
 return `<div class="pilot-task">
  <header>${icon(ic,17)} ${label}<span>${incomplete?'需补充':'待核对'}</span></header>
  <div class="pilot-subject">${photo?'<img src="/rice.png" alt="">':`<i>${icon(ic,24)}</i>`}
   <div><strong>${esc(task.title||'待补充内容')}</strong>
    <div>${icon('clock',14)} ${esc(deadline)}${guessed('deadline')} · ${icon('coins',14)} ${task.points?esc(task.points)+' 积分':'积分待补充'}${guessed('points')}</div>
   </div></div>
  <div class="pilot-route">${spot('取件点','pickup')}${icon('arrow-right',19)}${spot('交接点','dropoff')}</div>
 </div>`;
}
function turn(t,i){
 const source='DeepSeek · '+(parts[t.module]||'在线对话');
 const card=t.task&&t.module==='11';
 const details=card?taskCard(t):t.facts.length?`<dl>${t.facts.map(([k,v])=>`<div><dt>${esc(k)}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>`:'';
 const actions=t.actions.map(a=>`<button data-turn="${i}" data-pilot-path="${esc(a.path)}">${esc(a.label)} ${icon('chevron-right',14)}</button>`).join('');
 return `<div class="pilot-question">${esc(t.text)}</div><div class="pilot-from"><img src="/tuntun.svg" alt=""> 豚豚 <small>${source}</small></div>
 <div class="pilot-answer"><p>${esc(t.reply)}</p>
 ${details}${actions?`<div class="pilot-actions">${actions}</div>`:''}</div>
 ${card?`<div class="pilot-safe">${icon('shield-check',14)}仅为草稿，授权前不会发单或冻结积分</div>`:''}`;
}
function draw(s){
 const {turns,configured}=s.pilot, has=turns.length>0;
 const key=JSON.stringify([s.me.nick,pageType,s.pilot,busy,error]);
 if(cache===key)return;
 cache=key;
 $('#pilot-mode').textContent=configured?'DeepSeek · 在线模式':'DeepSeek · 未配置';
 $('#pilot-mode').classList.toggle('unconfigured',!configured);
 $('#pilot-note').innerHTML=icon('shield-check',14)+'由 DeepSeek 在线生成，请勿输入私密信息';
 $('#pilot-note').classList.add('managed');
 panel.querySelector('[data-pilot=clear]').disabled=!has||busy;
 panel.querySelector('[data-pilot=settings]').disabled=busy;
 const suggestions=prompts[pageType].map(([ic,t],i)=>`<button type="button" data-prompt="${i}" ${busy?'disabled':''}>${icon(ic,16)}<span>${t}</span>${icon('chevron-right',15)}</button>`).join('');
 log.innerHTML=(has?turns.map(turn).join(''):`<div class="pilot-intro"><h3>你好，${esc(s.me.nick)}！</h3><p>${intros[pageType]}</p></div>
 <h4>你可以这样问</h4><div class="pilot-prompts">${suggestions}</div>`)
 + (busy?'<p class="pilot-wait">豚豚正在整理…</p>':'')
 + (error?`<p class="pilot-error" role="alert">${esc(error)}</p>`:'');
 const last=turns[turns.length-1];
 $('#pilot-tips').innerHTML=last?.module==='11'&&last.task&&['all','11'].includes(pageType)
   ?changes.map(([ic,label],i)=>`<button type="button" data-pilot-edit="${i}" ${busy?'disabled':''}>${icon(ic,14)} ${label}</button>`).join('')
   :has?suggestions:'';
 input.readOnly=busy;$('#pilot-send').disabled=busy;
 log.scrollTop=log.scrollHeight;
}
function mount(s,path){
 const next=s.me?.id;
 if(owner!==next){
  generation++;owner=next;opened=false;linked=false;busy=false;pendingJournal=null;
  cache=error=input.value='';log.replaceChildren();$('#pilot-tips').replaceChildren();
  const form=$('#pilot-config');if(form){pop.close();form.remove()}
  display();
 }
 if(!owner){preferred=null;return}
 const changed=route!==path;
 defaultOpen=path!=='home'||!['all','11'].includes(s.edition);
 route=path;pageType=context(s,path);
 if(wide.matches)opened=preferred??defaultOpen;
 if(location.hash!=='#assistant')linked=false;
 else if(!linked){linked=true;opened=true;if(wide.matches)preferred=true}
 display(changed);
 draw(s);
 if(pendingJournal){
  const f=$('[data-dyform=save]');
  if(path==='diary/write'&&f&&!f.elements.entry.value&&!f.elements.title.value){
   f.elements.title.value=pendingJournal.title;
   f.elements.entry.value=pendingJournal.entry;
   f.querySelector('[data-draft]').textContent=' · 助手草稿，请核对后保存';
  }else if(f)TT.toast('已有手记，保留原文。');
  pendingJournal=null;
 }
}
async function ask(){
 const text=input.value.trim(), who=owner, seq=generation;
 const current=()=>seq===generation&&who===TT.state.me?.id;
 if(!text||busy||!owner)return;
 busy=true;error='';draw(TT.state);
 try{
  const r=await TT.act('pilot/ask',{text,route});
  if(!current())return;
  if(r.source!=='error'&&input.value.trim()===text)input.value='';
  if(r.changed&&(route.startsWith('guard')||(route==='home'&&TT.state.edition==='12')))TT.render();
 }catch(e){if(current())error=e.message}
 finally{
  if(current()){busy=false;draw(TT.state);if(opened&&wide.matches&&!pop.open)input.focus({preventScroll:true})}
 }
}
function settings(){
 const cfg=TT.state.pilot;
 return TT.sheet('助手设置',`<form id="pilot-config" data-managed>
 <strong>DeepSeek · ${esc(cfg.model)}</strong>
 <p>${cfg.configured?'模型由服务端配置，可测试连接。':'服务端尚未配置模型，请联系管理员。'} 测试仅向 DeepSeek 发送「你好」。</p>
 <p>每次提问都调用在线模型。对话、公共取送点或回答所需的脱敏摘要会发给 DeepSeek，不发送完整账本、权限资料值或他人私信。模型中断时可原样重试。发单、授权和放款仍需本人确认。</p>
 <output id="pilot-result" role="status"></output>
 <div><button type="button" data-pilot="test">测试连接</button></div>
 </form>`);
}
async function testConnection(){
 const f=$('#pilot-config'),out=$('#pilot-result'),b=f?.querySelector('[data-pilot=test]');
 if(!b||b.disabled)return;
 b.disabled=true;out.textContent='正在连接 DeepSeek…';
 try{
  const r=await TT.act('pilot/test',{});
  if(f.isConnected&&pop.open)out.textContent=r.reply+' · '+r.model;
 }catch(e){out.textContent=e.message}
 finally{b.disabled=false}
}
pop.addEventListener('close',()=>{if(!pop.open)$('#pilot-config')?.remove()});
$('#pilot-form').addEventListener('submit',e=>{e.preventDefault();ask()});
input.addEventListener('keydown',e=>{
 if(e.key==='Enter'&&!e.shiftKey&&!e.isComposing&&e.keyCode!==229){e.preventDefault();ask()}
});
document.addEventListener('submit',e=>{
 if(e.target.id==='pilot-config'){e.preventDefault();testConnection()}
});
document.addEventListener('keydown',e=>{
 if(e.key==='Escape'&&opened&&!pop.open&&!e.isComposing&&(!wide.matches||panel.contains(e.target))){e.preventDefault();toggle(false)}
});
document.addEventListener('click',async e=>{
 const b=e.target.closest('[data-pilot],[data-prompt],[data-pilot-path],[data-pilot-edit]');
 if(!b||!owner)return;
 const {pilot,prompt,pilotPath:path,turn:index}=b.dataset;
 if(b.dataset.pilotEdit!==undefined&&!busy){
  const change=changes[b.dataset.pilotEdit];
  if(change&&!input.value.trim())input.value=change[2];
  return input.focus();
 }
 if(pilot==='toggle')return toggle(false);
 if(pilot==='open'){pop.close();return toggle(true)}
 if(pilot==='settings')return settings();
 if(pilot==='test')return testConnection();
 if(pilot==='clear'){
  if(!confirm('清空本次对话和上下文？已保存的业务数据不会改变。'))return;
  try{await TT.act('pilot/clear');error='';draw(TT.state)}catch(err){TT.toast(err.message)}
 }else if(prompt!==undefined&&!busy){
  const [,short,full]=prompts[pageType][prompt];
  if(input.value.trim()){input.focus();return TT.toast('请先发送或清空输入框里的内容。')}
  input.value=full||short;ask();
 }else if(path){
  const t=TT.state.pilot.turns[index];
  if(!t?.actions.some(a=>a.path===path))return;
  if(!wide.matches)toggle(false);
  if(path==='draft'&&TT.state.escrow){
   if(t.source==='online'&&t.task)
    return Market.queue(t.draft||t.text,'',{...t.task,source:t.source,model:t.task.model||t.model});
   return TT.toast('请重新生成任务草稿。');
  }
  if(!/^(guard|escrow|credit|lab|diary)(\/[\w-]+)*$/.test(path)||Market.route(TT.state,path)!==path)return;
  if(path==='diary/write'&&t.journal){
   const f=$('[data-dyform=save]');
   if(f&&(f.elements.entry.value||f.elements.title.value||f.elements.note.value))return TT.toast('已保留编辑中的手记。');
   pendingJournal=t.journal;
  }
  TT.go(path);
 }
});
wide.addEventListener('change',()=>{opened=wide.matches&&(preferred??defaultOpen);display(true)});
window.Pilot={mount};
})();
