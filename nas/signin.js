'use strict';
window.schoolLogin=(()=>{
  const notice=document.createElement('aside');
  notice.id='schoolNotice';notice.hidden=true;
  notice.innerHTML='<div><strong></strong><span></span></div><div class="schoolActions"><button class="primary">重新登录</button><button id="separateLogin">新标签页登录</button><button id="stopLogin">取消登录</button></div>';
  document.querySelector('main').prepend(notice);
  const btn=notice.querySelector('.primary'),stop=notice.querySelector('#stopLogin'),note=notice.querySelector('span');
  const separate=notice.querySelector('#separateLogin');
  const panel=document.getElementById('schoolWindow'),controls=document.getElementById('schoolControls');
  const direct=location.hostname!=='127.0.0.1'&&!/Electron|zspace|zfrontier|极空间|; wv\b/i.test(navigator.userAgent);
  const update=()=>window.dispatchEvent(new Event('elec-refetch'));
  let attempted=location.search==='?returned=1',child=null,pending,leave;
  if(attempted)history.replaceState(null,'',location.pathname);
  function closePanel(){
    panel.close();
    panel.replaceChildren();
    leave=null;
    update();
  }
  panel.addEventListener('cancel',e=>{e.preventDefault();leave?.()});
  function inline(replace){
    attempted=true;
    clearTimeout(pending);
    panel.replaceChildren(controls.content.cloneNode(true));
    if(!panel.open)panel.showModal();
    leave=window.mountSchool(replace,closePanel,()=>inline(true));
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
    notice.hidden=!d.auth;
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
