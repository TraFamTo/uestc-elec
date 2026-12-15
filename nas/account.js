'use strict';
window.accountSettings=(()=>{
  const $=id=>document.getElementById(id);
  const warning=document.createElement('aside');
  warning.id='defaultNotice';
  warning.hidden=true;
  warning.innerHTML='<span>正在使用初始账号和密码，请及时修改。</span><button type="button">修改账号</button>';
  document.querySelector('main').prepend(warning);
  const link=document.createElement('button');
  link.type='button';link.id='editAccount';
  link.textContent='修改看板用户名和密码';
  $('prefs').querySelector('.bar').after(link);
  const dlg=document.createElement('dialog');
  dlg.id='accountDialog';
  dlg.innerHTML=`<form id="accountForm">
  <div class="bar"><h2>看板账号</h2><button type="button" id="backPrefs">返回</button></div>
  <p>仅修改电费看板的登录信息，学校和极空间账号不受影响。</p>
  <label>用户名<input id="accountUser" autocomplete="username" required maxlength="40"></label>
  <label>当前看板密码<input id="accountOld" type="password" autocomplete="current-password" required></label>
  <label>新密码<input id="accountNew" type="password" minlength="10" maxlength="128" autocomplete="new-password" placeholder="至少 10 个字符，仅改用户名可留空"></label>
  <label>确认新密码<input id="accountRepeat" type="password" maxlength="128" autocomplete="new-password"></label>
  <p role="alert" id="accountError"></p>
  <button class="primary" type="submit">保存并重新登录</button></form>`;
  document.body.append(dlg);
  let name='',api;
  link.onclick=()=>{
    $('accountForm').reset();
    $('accountUser').value=name;
    $('accountError').textContent='';
    dlg.showModal();
  };
  warning.querySelector('button').onclick=()=>link.click();
  $('backPrefs').onclick=()=>dlg.close();
  dlg.addEventListener('close',()=>$('accountForm').reset());
  $('accountForm').onsubmit=async e=>{
    e.preventDefault();
    const btn=e.submitter||$('accountForm').querySelector('.primary');
    const password=$('accountNew').value;
    if(password!==$('accountRepeat').value){$('accountError').textContent='两次输入的新密码不一致。';return}
    btn.disabled=true;
    try{
      const result=await api('/account',{username:$('accountUser').value.trim(),current:$('accountOld').value,password});
      $('accountForm').reset();
      alert('看板账号已更新。请使用用户名 '+result.username+' 和修改后的登录信息重新登录。');
      location.reload();
    }catch(err){$('accountError').textContent=err.message;btn.disabled=false}
  };
  return (d,fn)=>{name=d.username;api=fn;warning.hidden=!d.initial};
})();
