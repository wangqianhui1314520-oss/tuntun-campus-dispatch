(() => {
  'use strict';
  const account = document.querySelector('.ad-account');
  const root = document.getElementById('admin');
  const $ = s => root.querySelector(s);
  const esc = v => String(v ?? '').replace(/[&<>"']/g, c => `&#${c.charCodeAt(0)};`);
  const types = ['带饭','取件','打印','借物','其他'];
  const axes = ['距离','时间','意愿','信用'];
  const paths = {
    orders:'M9 5H5v16h14V5h-4M9 3h6v4H9z M9 12h6m-6 4h4',
    clock:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0 M12 7v5l3 2',
    settings:'M4 7h6m4 0h6M4 17h10m4 0h2M14 7a2 2 0 1 1-4 0 2 2 0 1 1 4 0M18 17a2 2 0 1 1-4 0 2 2 0 1 1 4 0',
    backup:'M3 4h18v5H3zM5 9v11h14V9m-9 4h4',
    logs:'M3 11a9 9 0 1 1 2 7M3 5v6h6M12 7v5l4 2',
    ai:'M10 3q0 9 9 9-9 0-9 9 0-9-8-9 8 0 8-9ZM19 2v6m-3-3h6',
    right:'M9 6l6 6-6 6',
    stop:'M21 12a9 9 0 1 1-18 0 9 9 0 1 1 18 0M6 6l12 12',
    users:'M16 21v-2a5 5 0 0 0-5-5H7a5 5 0 0 0-5 5v2 M13 7a4 4 0 1 1-8 0 4 4 0 1 1 8 0 M17 4a3 3 0 0 1 0 6m1 5q4 1 4 6',
    pin:'M20 10c0 6-8 12-8 12S4 16 4 10a8 8 0 0 1 16 0 M15 10a3 3 0 1 1-6 0 3 3 0 1 1 6 0',
    send:'M2 10 22 2l-8 20-3-9z M11 13 22 2',
    check:'M21 12a9 9 0 1 1-9-9q2 0 4 1 M8 11l4 4 9-10',
    search:'M17 10a7 7 0 1 1-14 0 7 7 0 1 1 14 0 M15 15l6 6',
    lock:'M5 10h14v11H5z M8 10V7a4 4 0 0 1 8 0v3 M12 15v2',
    plus:'M12 5v14M5 12h14',out:'M14 8l4 4-4 4m4-4H6 M10 3H3v18h7',
    download:'M12 3v12m-5-5 5 5 5-5M4 16v5h16v-5',upload:'M12 15V3m-5 5 5-5 5 5M4 16v5h16v-5',
    reload:'M20 10a8 8 0 1 0-1 7M20 4v6h-6',close:'M6 6l12 12M6 18 18 6'
  };
  const icon = k => `<svg aria-hidden="true" viewBox="0 0 24 24"><path d="${paths[k]}"/></svg>`;
  const btn = (a,t,k='',cls='') => `<button type="button" class="${cls}" data-act="${a}">${k?icon(k):''}${t}</button>`;
  const field = (label,name,v='',attrs='') => `<label>${label}<input name="${name}" value="${esc(v)}" required ${attrs}></label>`;
  const pwd = (label,key='password') => field(label,key,'',`type="password" autocomplete="${key==='password'?'current':'new'}-password"`);
  const tabs = [
    ['orders','订单运营',orders], ['settings','派单配置',settings], ['ai','AI 设置',modelSettings],
    ['backup','备份管理',backup], ['logs','操作日志',audit]
  ];
  const statuses = new Map([
    ['waiting','待接单'], ['accepted','已接单'], ['moving','进行中'], ['delivered','待确认'],
    ['done','已完成'], ['cancelled','已取消'], ['expired','已过期']
  ]);
  const active = ['waiting','accepted','moving','delivered'];
  const newOps = () => ({data:null, updated:'', loading:false, error:'', search:'', status:'', kind:'', page:1});
  let ops=newOps(), aiState, cfg, version, logs, tab=0, busy=false, dirty=false, timer;
  const size=10;
  root.innerHTML='<div class="ad-shell"></div><dialog aria-labelledby="ad-title"></dialog><div class="ad-toast" role="status" hidden></div>';
  const shell=$('.ad-shell'), dlg=$('dialog'), toast=$('.ad-toast');
  account.innerHTML=btn('password','修改口令','lock')+btn('logout','退出','out');
  function notify(msg){ clearTimeout(timer); toast.textContent=msg; toast.hidden=false; timer=setTimeout(()=>toast.hidden=true,3000); }
  async function api(route,body){
    const r=await fetch('/api/'+route,body===undefined?{cache:'no-store'}:{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    const data=await r.json().catch(()=>null);
    if(!r.ok) throw Object.assign(new Error(data?.error||`请求失败 (${r.status})`),{status:r.status,route});
    if(['admin','config'].includes(route)&&(!data?.config||data.version==null)) throw Error('配置响应异常，请刷新重试');
    return data;
  }
  function login(msg=''){
    account.hidden=true;
    ops=newOps(); pending=null; aiState=null; toast.hidden=true;
    dlg.close(); dlg.innerHTML=''; cfg=null; logs=[]; dirty=false; tab=0;
    shell.innerHTML=`<form class="ad-card ad-login" data-form="login"><i>${icon('lock')}</i><h1>企业工作台登录</h1><p>首次登录口令请查看启动窗口。</p>${pwd('管理口令')}<div role="alert">${esc(msg)}</div><button class="primary">登录工作台</button></form>`;
    $('input').focus();
  }
  // 配置、备份和导入共用相同的业务字段，其他数据不随配置传输。
  function businessConfig({brand,places,coords,weights,limit}={}){
    return {brand,places,coords,weights,limit};
  }
  function show(data){
    cfg=businessConfig(data.config);
    version=data.version;
    logs=data.logs??[];
    if(data.ai) aiState=data.ai;
    dlg.close(); dlg.innerHTML=''; dirty=false;
    account.hidden=false;
    shell.innerHTML=`<div class="ad-row ad-heading"><h1>企业工作台</h1>
      <div class="ad-actions"><small id="ad-sync"></small>${btn('refresh','刷新','reload','primary')}</div></div>
      <div class="ad-stats" aria-label="汇总"></div>
      <section class="ad-card ad-workspace">
        <div class="ad-tabs" role="group" aria-label="工作台功能">
          ${tabs.map(([key,t],i)=>`<button type="button" data-act="tab" data-tab="${key}" data-i="${i}" aria-pressed="${tab===i}">${icon(key)}${t}</button>`).join('')}
        </div>
        <div class="ad-panel">${tabs[tab][2]()}</div>
      </section>`;
    if(tab===0) return refreshOrders();
    $('#ad-sync').textContent='配置版本 '+version;
    const model=aiState?.offline?'离线':aiState?.enabled?'已启用':aiState?.configured?'已暂停':'未配置';
    stats([['pin','服务地点',cfg.places.length],['send','每轮邀请上限',cfg.limit+' 人'],
      ['ai','AI 解析',model],['logs','操作日志',logs.length]]);
  }
  function stats(items){
    $('.ad-stats').innerHTML=items.map(([k,t,n,hint])=>`<div class="ad-card" data-stat="${k}">
      <div>${t}<div class="ad-number"><strong>${esc(n??'—')}</strong>${hint==null?'':`<small>${esc(hint)} 在线</small>`}</div></div>
      <i>${icon(k)}</i></div>`).join('');
  }

  function orders(){
    return `<div class="ad-row ad-tools">
      <div class="ad-actions">
        <div class="ad-search">${icon('search')}<input type="search" id="order-search" aria-label="搜索订单" placeholder="搜索单号、内容、昵称或地点" value="${esc(ops.search)}"></div>
        <select id="order-status" aria-label="订单状态"></select>
        <select id="order-kind" aria-label="订单类型"></select>
        ${btn('order-reset','重置','','link')}
      </div>
      <small id="order-count" role="status"></small>
    </div>
    <div class="ops-error" role="alert"></div>
    <div class="order-list" id="order-list"></div>`;
  }
  async function refreshOrders(){
    const state=ops;
    if(state.loading) return paintOrders();
    state.loading=true;
    state.error='';
    paintOrders();
    try{
      const data=await api('ops');
      check(Array.isArray(data?.orders)&&Number.isInteger(data.members)&&Number.isInteger(data.online),'订单响应异常，请重试');
      state.data=data;
      state.updated=new Date().toLocaleTimeString('zh-CN',{hour12:false});
    }catch(e){
      if(e.status===401 && state===ops) return login('登录已过期，请重新登录');
      state.error=e.message||'订单加载失败';
    }finally{
      state.loading=false;
      // 请求中可以切换功能或退出，旧会话的结果不回写新界面。
      if(state===ops && tab===0) paintOrders();
    }
  }
  function paintOrders(){
    const {data,updated,error,loading}=ops;
    const list=data?.orders||[];
    const counts=new Map(), kinds=new Set(types);
    for(const o of list){
      counts.set(o.status,(counts.get(o.status)||0)+1);
      if(o.kind) kinds.add(o.kind);
    }
    const count=s=>counts.get(s)||0;
    stats([['orders','订单总数',data?.orders.length],['clock','待接单',data&&count('waiting')],
      ['send','履约中',data&&(count('accepted')+count('moving')+count('delivered'))],
      ['check','已完成',data&&count('done')],['users','用户总数',data?.members,data?.online]]);
    $('#ad-sync').textContent=loading?'正在刷新…':updated?'更新于 '+updated:'';
    $('[data-act=refresh]').disabled=loading;
    $('.ops-error').textContent=error ? '刷新失败：'+error+(data?'。下方为上次加载的订单，请刷新后再处理。':'') : '';
    $('#order-status').innerHTML='<option value="">全部状态</option>'+Array.from(statuses,([k,t])=>
      `<option value="${k}">${t} (${count(k)})</option>`).join('');
    if(ops.kind) kinds.add(ops.kind);
    $('#order-kind').innerHTML='<option value="">全部类型</option>'+Array.from(kinds,k=>
      `<option value="${esc(k)}">${esc(k)}</option>`).join('');
    $('#order-status').value=ops.status;
    $('#order-kind').value=ops.kind;
    $('#order-list').setAttribute('aria-busy',String(loading));
    orderRows();
  }
  function filterOrders(){
    ops.search=$('#order-search').value;
    ops.status=$('#order-status').value;
    ops.kind=$('#order-kind').value;
    ops.page=1;
    orderRows();
  }
  function badge(status){
    const label=statuses.get(status);
    return `<span class="order-badge ${label?status:''}">${esc(label||'未知状态')}</span>`;
  }
  function orderRows(){
    const box=$('#order-list'), q=ops.search.trim().toLowerCase();
    $('[data-act=order-reset]').disabled=!(ops.search||ops.status||ops.kind);
    const counter=$('#order-count');
    if(!ops.data){
      counter.textContent='';
      box.innerHTML=ops.loading?'<div class="ad-empty" role="status">正在加载订单…</div>':
        `<div class="ad-empty">${btn('order-retry','重新加载','reload')}</div>`;
      return;
    }
    const list=ops.data.orders;
    const ids=[];
    list.forEach((o,i)=>{
      if(ops.status && o.status!==ops.status || ops.kind && o.kind!==ops.kind) return;
      if(!q || [o.id,o.kind,o.text,o.start,o.end,o.owner,o.helper].some(v=>String(v??'').toLowerCase().includes(q))) ids.push(i);
    });
    counter.textContent=ids.length===list.length ? '共 '+ids.length+' 单' : '筛选结果 '+ids.length+' / '+list.length+' 单';
    if(!ids.length){
      box.innerHTML=`<div class="ad-empty" role="status"><i>${icon(list.length?'search':'orders')}</i>
        <h2>${list.length?'没有符合条件的订单':'暂无订单'}</h2>
        <p>${list.length?'请更换关键词，或重置筛选条件。':'用户发布求助后，订单进度和邀请记录会显示在这里。'}</p></div>`;
      return;
    }
    const pages=Math.ceil(ids.length/size);
    ops.page=Math.min(ops.page,pages);
    const first=(ops.page-1)*size;
    box.innerHTML=`<table aria-label="订单列表">
      <thead><tr>${['订单信息','起点 / 终点','发起人 / 接单人','创建 / 截止时间','订单状态','操作'].map(t=>`<th scope="col">${t}</th>`).join('')}</tr></thead>
      <tbody>${ids.slice(first,first+size).map(i=>{
        const o=list[i];
        return `<tr data-i="${i}" data-order-id="${esc(o.id)}">
          <td class="order-subject"><div><b>${esc(o.kind)}</b><small>${esc(o.id)}</small></div><div class="order-text">${esc(o.text)}</div></td>
          <td data-label="路线"><div class="order-route"><div>${esc(o.start)}</div><div>${esc(o.end)}</div></div></td>
          <td data-label="用户"><div>${esc(o.owner)}</div><small>${esc(o.helper||'未接单')}</small></td>
          <td data-label="时间"><time>${esc(o.created)}</time><time>${esc(o.deadline)}</time></td>
          <td class="order-state">${badge(o.status)}</td>
          <td><button type="button" data-act="order-detail" aria-haspopup="dialog" ${ops.loading?'disabled':''}>查看详情${icon('right')}</button></td>
        </tr>`;
      }).join('')}</tbody></table>
      <div class="ad-row ad-foot"><span role="status">共 ${ids.length} 单</span>
        <div class="ad-actions"><button data-act="order-prev" ${ops.page===1?'disabled':''}>上一页</button>
        ${ops.page} / ${pages}<button data-act="order-next" ${ops.page===pages?'disabled':''}>下一页</button></div>
      </div>`;
  }
  function orderDetail(i){
    const o=ops.data.orders[i];
    if(!o || ops.loading) return;
    const facts=[['发起人',o.owner],['接单人',o.helper||'未接单'],['起点',o.start],['终点',o.end],['创建时间',o.created],['截止时间',o.deadline]];
    dlg.innerHTML=`<div class="order-detail" data-i="${i}">
      <div class="ad-row"><h2 id="ad-title">订单详情 ${badge(o.status)}</h2>
        <button type="button" data-act="cancel" aria-label="关闭详情">${icon('close')}</button></div>
      <div class="detail-body">
        <small>订单编号：${esc(o.id)}</small>
        <div class="detail-text"><b>${esc(o.kind)}</b>${esc(o.text)}</div>
        <dl>${facts.map(([k,v])=>`<div><dt>${k}</dt><dd>${esc(v)}</dd></div>`).join('')}</dl>
        <h3>${icon('logs')}订单时间线</h3>
        <ol id="order-timeline">${(o.events??[]).map(e=>`<li><time>${esc(e.time)}</time><div>${esc(e.body)}</div></li>`).join('')||'<li>暂无进度记录</li>'}</ol>
        <h3>${icon('send')}邀请记录</h3>
        <div id="order-rounds">${(o.rounds??[]).map((round,n)=>`<section>
          <h4>第 ${n+1} 轮 <small>${round.length} 位受邀用户</small></h4>
          ${round.map(c=>`<div class="candidate"><b>${esc(c.name)}</b><span>${esc(c.reply||"待回复")}</span>
            <div>${esc(c.reason||'暂无匹配说明')}</div></div>`).join('')}
        </section>`).join('')||'<p>暂无派单记录</p>'}</div>
      </div>
      <div class="ad-end">${active.includes(o.status)&&!ops.error?btn('order-close','关闭异常订单','stop','danger'):''}${btn('cancel','返回列表','','primary')}</div>
    </div>`;
    if(!dlg.open) dlg.showModal();
    dlg.querySelector('button').focus();
  }
  function confirmClose(i){
    const o=ops.data.orders[i];
    if(!o || !active.includes(o.status) || ops.loading || ops.error) return;
    modal('确认关闭异常订单？','order-close',`
      <p>订单 ${esc(o.id)} · ${esc(o.owner)} · ${esc(o.kind)}</p>
      <div class="close-summary">${esc(o.text)}</div>
      <p>关闭后，双方将无法继续处理此订单。请核对订单并说明原因。</p>
      <label>关闭原因（必填）<textarea required name="reason" rows="4" placeholder="请填写具体的异常情况"></textarea></label>`,
      '确认关闭',i);
    $('[name=reason]').focus();
  }

  function modelSettings(){
    const a=aiState||{}, ready=a.configured, locked=a.offline;
    return `<div class="ad-pad ai-settings">
       <div class="ad-row"><h2>Kimi 求助解析</h2><span class="modelState">${locked?'强制离线':a.enabled?'已配置 · 已启用':ready?'已暂停':'未配置'}</span></div>
       <p>模型　<b>kimi-k3.1-pro</b>　 · 　服务　https://llm.markyin.com/v1</p>
       <p>只发送求助文字和地点名称。候选资料、坐标、接单与评价留在本机。服务按接口用量计费。模型不可用时会明确标注本地解析。</p>
       ${locked?'':`<label for="aiSecret">${ready?'更换本机密钥':'本机密钥'}</label><input type="password" id="aiSecret" autocomplete="new-password" maxlength="512" placeholder="${ready?'留空可验证已保存的密钥':'请输入服务商密钥'}">
       <p>密钥保存在当前用户的 Windows 凭据管理器。导出配置不含密钥。保存前将验证服务连接。</p>
       <div class="ad-actions">
       ${btn('ai-save','验证并启用','check','primary')}${btn('ai-test','验证连接','send')}
       ${ready?btn(a.enabled?'ai-off':'ai-on',a.enabled?'暂停调用':'恢复调用')+btn('ai-forget','移除密钥'):''}</div>`}
       <div role="alert" aria-live="polite"></div></div>`;
  }
  function manageModel(action){
    if(action==='forget'&&!confirm('从此 Windows 账户移除该模型密钥？其他使用相同凭据的副本也将停用。'))return;
    run(async()=>{
      const input=$('#aiSecret'), key=input.value.trim();
      if(action==='save'&&!key)throw Error('请输入待保存的密钥');
      const testing=['test','save'].includes(action);
      $('.ai-settings [role=alert]').textContent=testing?'正在验证服务连接，请稍候…':'正在保存…';
      input.value='';
      const data=await api('ai',{action,...(testing?{key}:{})});
      await load();
      $('.ai-settings [role=alert]').textContent='';
      const done=document.createElement('div');done.className='modelOK';done.setAttribute('role','status');
      done.textContent=[data.message,({save:'已保存并启用',off:'已暂停模型调用',on:'已恢复模型调用',forget:'已移除本机密钥',test:key?'本次仅验证连接，未保存':''})[action]].filter(Boolean).join(' · ');
      $('.ai-settings').appendChild(done);
    });
  }
  function modal(title,key,html,submit,index=''){
    dlg.innerHTML=`<form data-form="${key}" data-i="${index}"><div class="ad-row"><h2 id="ad-title">${title}</h2><button type="button" data-act="cancel" aria-label="关闭">${icon('close')}</button></div>${html}<div role="alert"></div><div class="ad-end">${btn('cancel','取消')}<button class="primary">${submit}</button></div></form>`;
    if(!dlg.open) dlg.showModal();
  }
  const placeRow=(v,i)=>`<div class="ad-place"><input aria-label="地点名称" name="place" required value="${esc(v)}">${['X','Y'].map((k,j)=>`<input aria-label="${k} 米" type="number" min="-50000" max="50000" required name="coord${j}" value="${esc(cfg.coords?.[i]?.[j]??0)}">`).join('')}${i>=0&&i<4?'<small>固定位置</small>':btn('remove','移除','','link')}</div>`;
  function settings(){return `<form data-form="settings"><div class="ad-grid ad-settings"><div><h2>品牌与地点</h2>${field('品牌名称','brand',cfg.brand)}<h3>服务地点</h3><p>依次填写地点名称、X 坐标、Y 坐标。请以同一位置为原点，单位为米。</p><div class="ad-places">${cfg.places.map(placeRow).join('')}</div>${btn('place','添加地点','plus')}</div><div><h2>匹配规则</h2><h3>匹配权重（%）</h3><div class="ad-bar">${cfg.weights.map(n=>`<div style="width:${Number(n)}%"></div>`).join('')}</div><div class="ad-grid">${axes.map((t,i)=>field(t,'weight',cfg.weights[i],'type="number" min="0" max="100"')).join('')}</div><p class="ad-total">权重合计 ${cfg.weights.reduce((a,b)=>a+Number(b),0)}% · 目标 100%</p>${field('每轮最多邀请人数','limit',cfg.limit,'type="number" min="1" max="3"')}</div></div><div role="alert"></div><div class="ad-end">${btn('reset','放弃修改')}<button class="primary">保存配置</button></div></form>`;}
  function backup(){return `<div class="ad-pad"><h2>配置备份</h2><p>备份包含品牌、地点坐标、匹配权重和每轮邀请人数，不含口令、密钥、订单或操作日志。导入确认后将替换当前配置。</p><div class="ad-actions">${btn('export','导出 JSON','download','primary')}${btn('import','导入备份','upload')}<input type="file" accept=".json,application/json" hidden></div></div>`;}
  function audit(){return `<div class="ad-pad"><h2>操作日志 · ${logs.length}</h2>${logs.map(l=>`<div class="ad-log"><time>${esc(l.time)}</time>${esc(l.event)}</div>`).join('')||'<p>暂无操作日志</p>'}</div>`;}
  let pending;
  function check(ok,msg){if(!ok) throw Error(msg);}
  function validate(c){
    const text=v=>typeof v==='string'&&v.trim();
    const score=n=>Number.isInteger(n)&&n>=0&&n<=100;
    check(text(c?.brand),'请填写品牌名称');
    check(Array.isArray(c.places)&&c.places.length>=4&&c.places.every(text)&&new Set(c.places.map(v=>v.trim())).size===c.places.length,'至少保留四个地点，名称须非空且不重复');
    check(Array.isArray(c.weights)&&c.weights.length===4&&c.weights.every(score)&&c.weights.reduce((a,b)=>a+b,0)===100,'四项权重须为整数且合计 100%');
    check(Number.isInteger(c.limit)&&c.limit>0&&c.limit<=3,'邀请人数须为 1–3 的整数');
    check(Array.isArray(c.coords)&&c.coords.length===c.places.length&&c.coords.every(pair=>
      Array.isArray(pair)&&pair.length===2&&pair.every(n=>Number.isInteger(n)&&Math.abs(n)<=50000)),
      '请为每个地点填写 X、Y 坐标，范围为 -50000 至 50000 米的整数');
  }
  function download(c){
    const a=document.createElement('a'); a.href=URL.createObjectURL(new Blob([JSON.stringify(c,null,2)],{type:'application/json'}));
    a.download=`dispatch-${Date.now()}.json`; a.click(); setTimeout(()=>URL.revokeObjectURL(a.href),30000);
  }
  async function run(fn){
    if(busy)return;
    busy=true; root.setAttribute('aria-busy','true'); shell.inert=dlg.inert=true;
    const alert=(dlg.open?dlg:shell).querySelector('[role=alert]:not(.ops-error)');
    if(alert) alert.textContent='';
    try{await fn();}catch(e){
      if(e.status===401&&cfg) login('登录已过期，请重新登录');
      else if(e.status===409 && pending && e.route==='config'){
        const box=alert||$('.ad-panel').insertBefore(document.createElement('div'),$('.ad-panel').firstChild);
        box.setAttribute('role','alert'); box.innerHTML=`版本冲突，未保存。重新加载会放弃本次修改。<div class="ad-actions">${btn('draft','导出本次配置')}${btn('latest','加载最新版本')}</div>`;
      }else if(alert)alert.textContent=e.message;else notify(e.message);
    }finally{
      busy=false; shell.inert=dlg.inert=false; root.removeAttribute('aria-busy');
      if(!cfg) $('input')?.focus();
    }
  }
  async function load(){show(await api('admin'));}
  async function save(c){
    validate(c); pending=c;
    const data=await api('config',{config:c,version});
    show(data);
    document.getElementById('company').textContent=cfg.brand;
    document.title='企业工作台 · '+cfg.brand;
    pending=null;
    notify('配置已保存');
  }
  const discard=()=>!dirty||confirm('放弃尚未保存的修改？');
  function cancelModal(){
    const form=dlg.querySelector('form[data-form=order-close]');
    if(form) return orderDetail(Number(form.dataset.i));
    dlg.close();
    dlg.innerHTML='';
  }
  account.addEventListener('click',handleClick);
  root.addEventListener('click',handleClick);
  function handleClick(e){
    const b=e.target.closest('[data-act]') || e.target.closest('[data-order-id]')?.querySelector('[data-act=order-detail]');
    if(!b || b.disabled || busy)return;
    const a=b.dataset.act,i=Number(b.closest('[data-i]')?.dataset.i);
    if(a==='tab'&&i===tab) return;
    if(['refresh','tab','logout','reset'].includes(a)&&!discard())return;
    if(a.startsWith('ai-'))return manageModel(a.slice(3));
    switch(a){
      case 'tab':tab=i;show({config:cfg,version,logs});break;
      case 'reset':show({config:cfg,version,logs});break;
      case 'order-retry':return refreshOrders();
      case 'refresh':
        if(tab===0) return refreshOrders();
        run(load);break;
      case 'latest':run(load);break;
      case 'order-reset':
        $('#order-search').value=$('#order-status').value=$('#order-kind').value='';
        filterOrders();break;
      case 'order-prev':case 'order-next':ops.page+=a==='order-prev'?-1:1;orderRows();break;
      case 'order-detail':orderDetail(i);break;
      case 'order-close':confirmClose(i);break;
      case 'draft':download(pending);break;
      case 'logout':run(async()=>{await api('logout',{});login();});break;
      case 'password':modal('修改管理口令','password',pwd('当前口令')+pwd('新口令','newPassword')+pwd('确认新口令','repeat'),'确认修改');break;
      case 'cancel':cancelModal();break;
      case 'place':$('.ad-places').insertAdjacentHTML('beforeend',placeRow('',-1));$('.ad-place:last-child input').focus();dirty=true;break;
      case 'remove':b.closest('.ad-place').remove();dirty=true;break;
      case 'export':download(cfg);break;
      case 'import':$('input[type=file]').click();break;
    }
  }
  root.addEventListener('input',({target:t})=>{
    if(t.id==='order-search') return filterOrders();
    if(t.form?.dataset.form==='settings')dirty=true;
    if(t.name==='weight'){
      const w=new FormData(t.form).getAll('weight').map(Number);
      root.querySelectorAll('.ad-bar div').forEach((el,i)=>el.style.width=Math.max(0,w[i])+'%');
      $('.ad-total').textContent=`权重合计 ${w.reduce((a,b)=>a+b,0)}% · 目标 100%`;
    }
  });
  root.addEventListener('change',({target:t})=>{
    if(t.id==='order-status'||t.id==='order-kind') return filterOrders();
    if(t.type==='file'&&t.files.length)run(async()=>{
      const file=t.files[0];t.value='';let obj;
      try{obj=JSON.parse(await file.text());}catch{throw Error('请选用有效的 JSON 备份文件');}
      const c=businessConfig(obj?.config??obj??{});
      validate(c);
      pending=c;
      modal('确认导入备份','import',`<p>${esc(c.brand)} · ${c.places.length} 个地点 · 每轮最多邀请 ${esc(c.limit)} 人</p><p>导入后将覆盖当前配置，建议先导出备份。</p>`,'确认覆盖');
    });
  });
  root.addEventListener('submit',e=>{
    e.preventDefault();const f=e.target,d=new FormData(f),v=Object.fromEntries(d);
    run(async()=>{
      switch(f.dataset.form){
        case 'order-close':{
          const order=ops.data.orders[Number(f.dataset.i)], reason=v.reason.trim();
          check(reason,'请填写关闭原因，不能仅输入空格');
          check(order && active.includes(order.status) && !ops.error && !ops.loading,'订单状态已变化，请刷新后再试');
          const result=await api('ops',{id:order.id,reason});
          check(result?.ok===true,'关闭结果未确认，请刷新核对订单状态');
          dlg.close();
          dlg.innerHTML='';
          notify('异常订单已关闭');
          // 关闭成功后不再允许操作旧快照，即使随后的刷新失败。
          ops.data=null;
          ops.updated='';
          refreshOrders();
          break;
        }
        case 'login':await api('login',{password:v.password});await load();break;
        case 'password':check(v.newPassword===v.repeat,'两次输入的新口令不一致');await api('password',{password:v.password,newPassword:v.newPassword});dlg.close();dlg.innerHTML='';notify('口令已修改');break;
        case 'settings':{
          const places=d.getAll('place').map(name=>name.trim());
          const ys=d.getAll('coord1');
          const coords=d.getAll('coord0').map((x,i)=>[Number(x),Number(ys[i])]);
          await save({brand:v.brand.trim(),places,coords,weights:d.getAll('weight').map(Number),limit:Number(v.limit)});
          break;
        }
        case 'import':await save(pending);break;
      }
    });
  });
  dlg.oncancel=e=>{e.preventDefault();if(!busy)cancelModal();};
  window.addEventListener('beforeunload',e=>{if(dirty){e.preventDefault();e.returnValue='';}});
  shell.innerHTML='<p class="ad-empty">正在加载管理后台…</p>';
  run(async()=>{try{await load();}catch(e){login(e.status===401?'':e.message);}});
})();
