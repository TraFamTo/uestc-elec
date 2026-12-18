'use strict';
window.initQuote=bridge=>{
  const el=id=>document.getElementById(id);
  const rand=el('display').parentElement;
  rand.firstChild.textContent='局域网 IP';
  rand.insertAdjacentHTML('beforebegin','<label class="check"><input id="randSwitch" type="checkbox">启用 RAND 0 投屏</label>');
  el('randSwitch').onchange=()=>{el('display').disabled=!el('randSwitch').checked};
  el('prefs').querySelector('.bar').insertAdjacentHTML('afterend',
    '<button type="button" id="openQuote">Quote/0 云端投屏设置 <span>›</span></button>');
  el('status').insertAdjacentHTML('beforebegin','<button hidden id="qBadge" aria-live="polite"></button>');
  document.body.insertAdjacentHTML('beforeend',`
    <dialog id="quoteDialog" aria-labelledby="qTitle">
      <div class="bar"><h2 id="qTitle">Quote/0 云端投屏</h2><button id="qClose">关闭</button></div>
      <div id="qState" aria-live="polite"><b id="qAuth"></b><div id="qInfo"></div></div>
      <div class="qRow">
        <label class="check"><input type="checkbox" id="qOn">开启 Quote/0 连接</label>
        <button id="qClear">清除密钥</button>
      </div>
      <div id="qSetup">
        <label for="qKey">Dot API 密钥</label>
        <div class="qRow">
          <input type="password" id="qKey" maxlength="1024" autocomplete="off" spellcheck="false" placeholder="输入 API Key">
          <button class="primary" id="qConnect">保存并验证</button>
        </div>
        <p>${window.elecNAS?'密钥加密保存在 NAS。':'密钥由当前 Windows 账户加密保存。'}留空验证已保存的密钥。</p>
      </div>
      <div id="qDetails" hidden>
        <div class="qGrid">
          <label>设备<select id="qDevice"></select></label>
          <label>循环列表 · Image API<select id="qCard"></select></label>
        </div>
        <div class="qRow">
          <button id="qNew">＋ 新建专用卡片</button>
          <button id="qTest">发送模拟图</button>
          <button id="qSend">发送当前电费</button>
        </div>
        <p id="qBattery"></p>
        <div class="qDivider"></div>
        <div class="qRow">
          <label class="check"><input id="qAuto" type="checkbox">每次采集成功后自动投屏</label>
        </div>
        <p>定时采集、手动刷新或重新登录成功后，立即把电费图上传至 Dot 云端。余额不变也会上传。设备休眠时，等唤醒后再换屏。</p>
        <div id="qHistory"></div>
        <details id="qTiming">
          <summary>设备唤醒与轮播间隔</summary>
          <div class="qRow">
            <label class="qMinutes">电池 <input id="qBat" type="number" min="1" max="720" required> 分</label>
            <label class="qMinutes">插电 <input id="qPower" type="number" min="1" max="720" required> 分</label>
            <button id="qWrite">应用到设备</button>
          </div>
          <p>影响整台设备的所有卡片。要调整余额采集频率，请返回采集设置。</p>
        </details>
      </div>
    </dialog>`);
  const dialog=el('quoteDialog');
  let status={},pending=false;
  function action(op,extra={}){
    if(status.busy||pending)return;
    pending=true;
    el('qInfo').textContent='正在处理…';
    bridge.quoteAction(JSON.stringify({op,...extra}));
  }
  function list(id,items,selected,empty){
    const select=el(id);
    select.replaceChildren(new Option(empty,''));
    for(const item of items||[])select.add(new Option(item.title,item.id));
    select.value=selected||'';
    select.disabled=status.busy||!items?.length;
  }
  function paint(reset=false){
    const s=status;
    const enabled=!!s.enabled;
    const active=enabled&&s.auth==='有效';
    const badge=el('qBadge');
    badge.hidden=!enabled;
    badge.textContent='Quote/0 · API 密钥'+(s.auth||'验证中');
    badge.className=active?'valid':s.auth==='无效'?'invalid':'unknown';
    badge.title=[s.checked?'验证于 '+s.checked.replace('T',' '):'',s.info].filter(Boolean).join(' · ');
    el('qOn').checked=enabled;
    el('qAuth').textContent=enabled?'API 密钥'+(s.auth||'验证中')+(s.checked?' · '+s.checked.slice(11):''):'连接已关闭';
    el('qInfo').textContent=s.info||'开启连接后验证设备，再选择一张专用卡片。';
    el('qState').className=s.ok===false&&!s.busy?'attention':'';
    el('qClear').hidden=!s.saved&&s.ok!==false;
    el('qSetup').hidden=!enabled;
    el('qKey').placeholder=s.saved?'已加密保存，输入新密钥可替换':'输入 Dot API Key';
    el('qConnect').textContent=s.saved?'保存 / 验证':'保存并验证';
    el('qDetails').hidden=!active;
    for(const b of dialog.querySelectorAll('button:not(#qClose),input'))b.disabled=!!s.busy;
    list('qDevice',s.devices,s.device,'选择设备');
    list('qCard',s.cards,s.task,s.cards?.length?'选择并绑定卡片':'暂无图片卡');
    el('qNew').disabled=s.busy||!s.device;
    el('qTest').disabled=s.busy||!s.task;
    el('qSend').disabled=s.busy||!s.tested;
    el('qAuto').disabled=s.busy||!s.tested;
    el('qBattery').textContent=s.device?'设备电量 '+(s.level||'--')+(s.low?' · 电量过低':'')+(s.read?' · 云端读取 '+s.read.slice(11):''):'';
    el('qHistory').textContent=[s.uploaded?'上次提交 '+s.uploaded.replace('T',' '):'',
      s.auto&&s.retryAt?'下次重试 '+s.retryAt:s.auto?'跟随采集':'自动投屏已关闭'].filter(Boolean).join('　');
    el('qTiming').hidden=!(s.power&&s.battery);
    if(reset){
      el('qAuto').checked=!!s.auto;
      el('qBat').value=s.battery||'';
      el('qPower').value=s.power||'';
    }
  }
  function update(raw){
    const old=status;
    status=JSON.parse(raw);
    const reset=!status.busy&&(pending||old.device!==status.device||old.task!==status.task||
      old.auto!==status.auto||old.power!==status.power||old.battery!==status.battery);
    if(!status.busy)pending=false;
    paint(reset);
  }
  bridge.quoteChanged.connect(update);
  bridge.quoteSnapshot(update);
  el('openQuote').onclick=el('qBadge').onclick=()=>{
    el('qKey').value='';
    paint(true);
    dialog.showModal();
    dialog.scrollTop=0;
  };
  el('qClose').onclick=()=>dialog.close();
  dialog.onclose=()=>{el('qKey').value=''};
  el('qOn').onchange=()=>{
    const on=el('qOn').checked;
    el('qSetup').hidden=!on;
    el('qKey').value='';
    if(!on)action('off');
    else if(status.saved)action('connect');
    else{el('qKey').focus();el('qInfo').textContent='输入密钥并保存后开启连接。'}
  };
  el('qConnect').onclick=()=>{
    const token=el('qKey').value.trim();
    if(!token&&!status.saved){el('qInfo').textContent='请先填写密钥。';return}
    if(token&&status.saved&&!confirm('更换密钥会重置卡片绑定并停止自动上传，继续吗？'))return;
    el('qKey').value='';
    action(token?'connect':'check',{token});
  };
  el('qKey').onkeydown=e=>{if(e.key==='Enter')el('qConnect').click()};
  el('qClear').onclick=()=>{
    if(confirm('删除本机保存的密钥和设备绑定？设备上的卡片会保留。')){
      el('qKey').value='';action('clear');
    }
  };
  el('qDevice').onchange=e=>{if(e.target.value)action('device',{id:e.target.value});else paint()};
  el('qCard').onchange=e=>{if(e.target.value)action('bind',{id:e.target.value});else paint()};
  el('qNew').onclick=()=>{if(confirm('在当前设备的轮播末尾添加一张图片卡，并切换绑定？'))action('create')};
  el('qTest').onclick=()=>{if(confirm('用模拟电费图替换选中卡片的画面？'))action('test')};
  el('qSend').onclick=()=>{if(confirm('将当前真实电费图提交至 Dot 云端，替换选中卡片的画面？'))action('send')};
  el('qAuto').onchange=()=>{
    const auto=el('qAuto').checked;
    if(auto&&!status.auto&&!confirm('确认模拟图显示正常，并允许每次采集后向 Dot 云端上传余额、日均、预计时长、采集时间和设备电量？')){
      el('qAuto').checked=false;return;
    }
    action('plan',{auto});
  };
  el('qWrite').onclick=()=>{
    if(!el('qBat').reportValidity()||!el('qPower').reportValidity())return;
    const battery=+el('qBat').value,power=+el('qPower').value;
    if(confirm('更改整台设备的刷新间隔？\n电池 '+status.battery+' → '+battery+' 分钟\n插电 '+status.power+' → '+power+' 分钟'))
      action('interval',{battery,power,before:{battery:status.battery,power:status.power}});
  };
};
