'use strict';
// This tour only navigates the existing screens. No API calls or user actions.
window.createGuide = function createGuide({state,render,example,esc,ico}) {
  const dialog=document.getElementById('guide'), frame=document.getElementById('focusRing');
  const key='tt_walkthrough_21';
  let steps=[],index=0,active=false,saved,raf;
  const seen=()=>{try{return document.cookie.split('; ').includes(key+'=seen')||localStorage.getItem(key)==='seen'}catch{return false}};
  function remember(){
    try{document.cookie=key+'=seen; Path=/; Max-Age=31536000; SameSite=Strict';localStorage.setItem(key,'seen')}catch{}
  }
  function begin(){
    if(active||!state()||document.querySelector('#popup[open]'))return;
    saved={top:scrollY,focus:document.activeElement};
    const peer=state().peer;
    const publish={view:'home',target:'.writing',title:'说清楚，从哪儿送到哪儿',body:'写下需求，点「填写订单」。核对地点、类型和时间，点「确认发布」后才会发出。',sample:true};
    const invite={view:'me',target:'[data-act="share"]',title:'邀请另一位搭子加入',body:'电脑和手机连上同一局域网。在「我的」点「同网邀请」，让朋友用手机扫码。另一台设备会有自己的账户。'};
    const help={view:'help',target:'.hallBar',title:peer?'接下顺路的求助':'换到接单人的设备',body:'在「帮忙接单」设置路线，点「开启接单」。收到邀请后选「我来帮忙」，再点「确认接单」。自己发的单不会出现在这里。'};
    const follow={view:'orders',target:'.filters',title:'在「我的订单」跟进交接',body:'接单后双方可留言。接单人依次点「已取到，出发」「确认送达」，发单人拿到物品后点「确认收到」。'};
    steps=peer?[help,follow,publish]:[publish,invite,help,follow];
    active=true;index=0;show();
  }
  function position(){
    if(!active||!index)return;
    const node=document.querySelector(steps[index-1].target);
    if(!node){frame.hidden=true;dialog.classList.remove('placed');return}
    const vw=document.documentElement.clientWidth,vh=innerHeight;
    const box=dialog.getBoundingClientRect(),rect=node.getBoundingClientRect();
    const narrow=vw<800;
    const pad=12, gap=20;
    const room=vh-box.height-(narrow?84:26)-gap;
    const fits=room>=rect.height+6;
    const near=Math.max(15,Math.round((room-rect.height)/2));
    const preferred=fits?Math.min(near+20,narrow?112:170):14;
    window.scrollTo(0,Math.max(0,scrollY+rect.top-preferred));
    const r=node.getBoundingClientRect();
    const lower=r.bottom+gap;
    const limit=vh-box.height-(narrow?80:16);
    let y=lower,x=r.left+(r.width-box.width)/2;
    let clear=true;
    // Short screens may not have room beneath the anchor.
    if(lower>limit){
      if(r.top-box.height-gap>10)y=r.top-box.height-gap;
      else if(!narrow&&r.right+gap+box.width<vw-pad){x=r.right+gap;y=r.top}
      else if(!narrow&&r.left-gap-box.width>pad){x=r.left-gap-box.width;y=r.top}
      else if(narrow&&lower<=vh-box.height-10)y=lower;
      else{clear=false;y=(vh-box.height)/2;x=(vw-box.width)/2}
    }
    Object.assign(dialog.style,{left:Math.max(pad,Math.min(x,vw-box.width-pad))+'px',top:Math.max(10,Math.min(y,vh-box.height-10))+'px'});
    frame.hidden=!clear;
    dialog.classList.toggle('placed',clear);
    Object.assign(frame.style,{top:(r.top-4)+'px',left:(r.left-4)+'px',width:(r.width+8)+'px',height:(r.height+8)+'px'});
  }
  function show(){
    const s=state(),peer=s.peer;
    const step=steps[index-1],last=index===steps.length;
    frame.hidden=true;
    dialog.className=index?'guideStep':'guideWelcome';
    dialog.removeAttribute('style');
    if(index)render(step.view);else if(dialog.open)render();
    const route=peer?['接单','交接','发单']:['发单','邀请','接单','交接'];
    dialog.innerHTML=index?
      `<div class="between"><span class="guideCount">${index} / ${steps.length}　${route[index-1]}</span>
      <button type="button" data-tour="skip">跳过引导</button></div>
      <div class="guideSteps" aria-hidden="true">${steps.map((_,i)=>`<i class="${i<index?'filled':''}"></i>`).join('')}</div>
      <h2 id="guideTitle">${step.title}</h2><p id="guideBody">${step.body}</p>
      ${step.sample?`<div class="guideExample">例如：${esc(example())}</div>`:''}
      <div class="between guideBtns"><button type="button" data-tour="prev">${ico('back',16)} 上一步</button>
      <button type="button" class="primary" data-tour="next">${last?(peer?'去帮忙接单':'去发单'):'下一步'} ${ico('arrow',17)}</button></div>`:
      `<div class="guideArt"><img src="/courier.svg" alt=""><button type="button" data-tour="skip" aria-label="跳过引导">跳过 ${ico('close',15)}</button></div>
      <div class="guideIntro"><h2 id="guideTitle">${peer?'一起顺路帮个忙':'欢迎使用'+esc(s.brand)}</h2>
      <p id="guideBody">${peer?'你已加入同网互助。先看看如何接单，再了解怎样发布自己的求助。':'用一部手机和一台电脑，了解一份求助如何从发布到送达。引导不会替你发单或接单。'}</p>
      <div class="guideRoute">${route.map((name,i)=>`<span>${ico(({发单:'edit',邀请:'qr',接单:'help',交接:'check'})[name],17)} ${name}</span>`).join(ico('right',13))}</div>
      <button type="button" class="primary wide" data-tour="next">开始引导 ${ico('arrow',18)}</button>
      <button type="button" class="guideSkip" data-tour="skip">直接使用</button></div>`;
    if(!dialog.open)dialog.showModal();
    dialog.querySelector('[data-tour=next]').focus({preventScroll:true});
    position()
  }
  function end(finish=false,navigating=false){
    if(!active)return;
    active=false;frame.hidden=true;remember();dialog.close();
    if(navigating)return;
    if(finish)history.replaceState(null,'',location.pathname+location.search+(state().peer?'#help':'#home'));
    render();
    if(finish){
      const el=document.querySelector(state().peer?'.hallBar':'#want');
      el?.scrollIntoView({block:'center'});if(!state().peer)el?.focus({preventScroll:true})
    }else{
      window.scrollTo(0,saved.top);
      if(saved.focus?.isConnected)saved.focus.focus({preventScroll:true})
    }
  }
  function layout(){
    if(!active||!index)return;
    cancelAnimationFrame(raf);raf=requestAnimationFrame(position)
  }
  dialog.addEventListener('cancel',e=>{e.preventDefault();end()});
  dialog.addEventListener('click',e=>{
    const key=e.target.closest('[data-tour]')?.dataset.tour;
    if(key==='skip')end();
    if(key==='prev'){index--;show()}
    if(key==='next'){if(index===steps.length)end(true);else {index++;show()}}
  });
  window.addEventListener('resize',layout);
  window.addEventListener('hashchange',()=>end(false,true));
  return {begin,layout,isOpen:()=>active,first(){
    const url=new URL(location.href),explicit=url.searchParams.get('guide')==='1';
    if(explicit){url.searchParams.delete('guide');history.replaceState(null,'',url.pathname+url.search+url.hash)}
    if(explicit||(!seen()&&['','#home','#help'].includes(location.hash)))begin()
  }};
};
