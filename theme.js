/* 浅色 / 深色双主题：首次跟随系统偏好，手动选择保存在本机 localStorage。不读写业务数据。 */
(() => {
'use strict';
const KEY='tuntun-theme',root=document.documentElement;
const mq=window.matchMedia?window.matchMedia('(prefers-color-scheme: dark)'):null;
const SUN='<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><circle cx="12" cy="12" r="4"></circle><path d="M12 2v2M12 20v2M4.93 4.93l1.42 1.42M17.66 17.66l1.41 1.41M2 12h2M20 12h2M6.34 17.66l-1.41 1.41M19.07 4.93l-1.41 1.41"></path></svg>';
const MOON='<svg width="19" height="19" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="1.9" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true"><path d="M12 3a6 6 0 0 0 9 9 9 9 0 1 1-9-9Z"></path></svg>';
const saved=()=>{try{return localStorage.getItem(KEY)==='dark'?'dark':localStorage.getItem(KEY)==='light'?'light':null}catch(e){return null}};
function paint(t,persist){
  const dark=t==='dark';
  root.dataset.theme=dark?'dark':'light';
  if(persist){try{localStorage.setItem(KEY,dark?'dark':'light')}catch(e){}}
  const btn=document.getElementById('tt-theme-toggle');
  if(btn){
    btn.innerHTML=dark?SUN:MOON;
    const label=dark?'切换到浅色主题':'切换到深色主题';
    btn.setAttribute('aria-label',label);btn.title=label;btn.setAttribute('aria-pressed',String(dark));
  }
  const meta=document.querySelector('meta[name=theme-color]');
  if(meta)meta.setAttribute('content',dark?'#0f141c':'#ffda36');
}
function mount(){
  if(!document.body)return;
  let btn=document.getElementById('tt-theme-toggle');
  if(!btn){
    btn=document.createElement('button');
    btn.id='tt-theme-toggle';btn.type='button';
    btn.addEventListener('click',()=>paint(root.dataset.theme==='dark'?'light':'dark',true));
    document.body.appendChild(btn);
  }
  paint(root.dataset.theme==='dark'?'dark':'light',false);
}
paint(saved()||(mq&&mq.matches?'dark':'light'),false);
if(mq&&mq.addEventListener)mq.addEventListener('change',e=>{if(!saved())paint(e.matches?'dark':'light',false)});
if(document.readyState==='loading')document.addEventListener('DOMContentLoaded',mount);else mount();
})();