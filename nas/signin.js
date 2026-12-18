'use strict';
window.schoolLogin=(()=>{
  const local=!!window.qt;
  const notice=document.createElement('aside');
  notice.id='schoolNotice';notice.hidden=true;
  notice.innerHTML='<div><strong></strong><span></span></div><div class="schoolActions"><button class="primary">重新登录</button><button id="separateLogin">新标签页登录</button><button id="stopLogin">取消登录</button></div>';
  document.querySelector('main').prepend(notice);
  const btn=notice.querySelector('.primary'),stop=notice.querySelector('#stopLogin'),note=notice.querySelector('span');
  const separate=notice.querySelector('#separateLogin');
  const panel=document.getElementById('schoolWindow'),controls=document.getElementById('schoolControls');
  const direct=location.hostname!=='127.0.0.1'&&!/Electron|zspace|zfrontier|极空间|; wv\b/i.test(navigator.userAgent);
  const update=()=>window.dispatchEvent(new Event('elec-refetch'));
  const tools=document.createElement('div');
  tools.id='schoolTools';
  tools.innerHTML='<span id="schoolState" role="status">学校登录 · 待验证</span><button id="openLogs">采集日志</button><button id="reauth">重新登录学校</button>';
  const heading=document.querySelector('main > .heading');
  heading.append(tools);
  tools.prepend(document.getElementById('status'));
  const state=tools.querySelector('#schoolState'),reauth=tools.querySelector('#reauth');
  const log=document.createElement('dialog');
  log.id='collectionLog';
  log.setAttribute('aria-labelledby','logTitle');
  log.innerHTML='<div class="bar"><h2 id="logTitle">采集日志</h2><button id="reloadLogs">刷新日志</button><button id="closeLogs">关闭</button></div><p id="logNote" role="status"></p><ol></ol>';
  document.body.append(log);
  const logNote=log.querySelector('#logNote'),items=log.querySelector('ol');
  let requestApi,manual=false,logTimer;
  async function showLogs(){
    clearTimeout(logTimer);
    if(!log.open){log.showModal();logNote.textContent='正在读取…'}
    const refresh=log.querySelector('#reloadLogs');
    if(refresh.disabled)return;
    refresh.disabled=true;
    try{
      const data=await requestApi('/logs');
      logNote.textContent='北京时间 · 最近 100 条'+(data.busy?' · 采集中…':data.events.length?'':' · 暂无记录');
      items.replaceChildren();
      for(const event of data.events){
        const li=document.createElement('li');
        li.dataset.result=event.result;
        for(const value of [event.time,event.source,event.message,event.seconds+' 秒']){
          const span=document.createElement('span');span.textContent=value;li.append(span);
        }
        items.append(li);
      }
    }catch{logNote.textContent='读取日志失败，请重试。'}
    finally{refresh.disabled=false;if(log.open)logTimer=setTimeout(showLogs,5000)}
  }
  log.addEventListener('close',()=>clearTimeout(logTimer));
  log.querySelector('#closeLogs').onclick=()=>log.close();
  tools.querySelector('#openLogs').onclick=log.querySelector('#reloadLogs').onclick=showLogs;
  reauth.onclick=()=>inline(false,true);
  let attempted=location.search==='?returned=1',child=null,pending,leave;
  if(attempted)history.replaceState(null,'',location.pathname);
  function closePanel(){
    manual=false;
    panel.close();
    panel.replaceChildren();
    leave=null;
    update();
  }
  panel?.addEventListener('cancel',e=>{e.preventDefault();leave?.()});
  function inline(replace,fresh=false){
    manual=fresh;
    attempted=true;
    clearTimeout(pending);
    panel.replaceChildren(controls.content.cloneNode(true));
    if(!panel.open)panel.showModal();
    leave=window.mountSchool(replace,closePanel,()=>inline(true,fresh),fresh);
  }
  function newTab(replace){
    attempted=true;
    clearTimeout(pending);
    try{child=window.open(replace?'/school?retry=1':'/school','elecNasSchool')}
    catch{child=null}
    if(!child){inline(replace);return}
    note.textContent='正在打开云中成电，若新窗口空白可在当前页登录。';
    pending=setTimeout(()=>{
      // Some embedded clients create an empty window without loading the page.
      if(!notice.hidden&&!panel.open)inline(replace);
    },4500);
  }
  window.addEventListener('message',e=>{
    if(e.origin!==location.origin||!child||e.source!==child)return;
    if(e.data==='school-ready'){
      clearTimeout(pending);
      note.textContent='请在新标签页登录云中成电。';
    }else if(e.data==='school-updated'){
      clearTimeout(pending);child=null;update();
    }
  });
  return (d,api)=>{
    requestApi=api;
    const session=d.schoolState;
    state.dataset.session=session;
    state.textContent='学校'+(d.loginActive?'登录中':d.firstLogin?'未登录':
      session==='valid'?'已登录':session==='expired'?'登录已过期':d.checked?'登录暂时无法验证':'登录待验证');
    if(d.checked&&!d.loginActive)state.textContent+=' · '+d.checked.slice(11);
    state.title=d.checked?'最近检查于 '+d.checked.replace('T',' ')+'（北京时间）':'等待采集';
    reauth.disabled=d.busy||d.loginActive;
    if(local){
      notice.className='localLogin';
      notice.hidden=!d.auth&&!d.loginActive;
      notice.querySelector('strong').textContent=d.loginActive?'正在登录学校':'学校登录已失效';
      note.textContent=d.loginActive?'请在独立的学校认证窗口完成登录。':'重新登录后将自动刷新余额。';
      separate.hidden=true;
      btn.hidden=d.loginActive;
      stop.hidden=!d.loginActive;
      reauth.onclick=btn.onclick=()=>api('reauth');
      stop.onclick=()=>api('cancelLogin');
      return;
    }
    notice.hidden=!d.auth;
    if(manual)return;
    if(!d.auth){
      clearTimeout(pending);attempted=false;child=null;
      if(panel.open)leave?.();
      return;
    }
    const active=d.loginActive;
    notice.querySelector('strong').textContent=d.firstLogin?'请先登录学校账号':'学校登录已失效';
    btn.textContent=active?'结束并重试':'当前页登录';
    btn.onclick=()=>inline(active);
    separate.hidden=!direct||active;
    separate.onclick=()=>newTab(false);
    stop.hidden=!active;
    stop.onclick=async()=>{
      clearTimeout(pending);
      try{await api('/signin/stop',{});note.textContent='正在关闭旧窗口…';update()}
      catch(e){note.textContent=e.message}
    };
    if(active){
      attempted=true;
      note.textContent='已有认证任务。画面未加载时可在当前页结束并重试。';
    }else if(!attempted&&!d.busy&&!document.hidden){
      if(direct)newTab(false);else inline(false);
    }else if(d.busy)note.textContent='正在刷新，登录页将等待刷新结束。';
    else note.textContent='可直接在本页登录云中成电，完成后余额将自动刷新。';
  };
})();
