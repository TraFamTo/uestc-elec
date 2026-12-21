'use strict';
window.initWeather = bridge => {
  const el=id=>document.getElementById(id);
  el('prefs').querySelector('.bar').insertAdjacentHTML('afterend',
    '<button type="button" id="weatherOpen">气象服务与投屏 <span>›</span></button>');
  document.querySelector('main>.cards').insertAdjacentHTML('beforebegin',
    '<div hidden id="weatherLine"><b id="weatherCurrent"></b><span id="weatherPlace"></span><span id="weatherTime"></span><button id="weatherCheck">↻ 刷新气温</button><button id="weatherShow">气象服务 ›</button></div>');
  const panel=document.createElement('dialog');
  panel.id='weatherPanel';
  panel.setAttribute('aria-label','气象服务');
  document.body.append(panel);
  const host=panel.appendChild(document.createElement('div'));
  const root=host.attachShadow({mode:'open'});
  const $=id=>root.getElementById(id);
  const sources={nmc:'中央气象台',open:'Open-Meteo'};
  const ident=s=>[s.source,s.province,s.city,s.district].join('/');
  let state,areas,defaults,saved,latest,timer,points=[],values=[],current=23,ready=false,querying=false;
  function usable(v){
    if(!v)return false;
    const age=Date.now()-Date.parse(v.at.replace(' ','T')+'+08:00');
    return age>=-600000 && age<=7200000;
  }
  function same(a,b){return Object.keys(defaults).every(k=>a[k]===b[k])}
  function home(){
    if(!state)return;
    const {config:s,data:v,error,busy}=state;
    el('weatherLine').hidden=!s.enabled;
    el('weatherCurrent').textContent=!error&&usable(v)?v.value.toFixed(1)+' °C':busy?'正在查询气温…':'室外 --';
    el('weatherPlace').textContent=s.district+' · '+sources[s.source]+(s.source==='open'?' 估算':'');
    const warn=error||v&&!usable(v);
    const previous=warn&&v?'上次结果 '+(usable(v)?v.value.toFixed(1)+' °C · ':''):'';
    el('weatherTime').textContent=previous+(v?v.at.slice(5):'')+(warn?'  '+(error||'已过期'):'');
    el('weatherTime').className=warn?'wIssue':'';
    el('weatherCheck').textContent=busy?'查询中…':'↻ 刷新气温';
    el('weatherCheck').disabled=!!busy;
    el('weatherOpen').firstChild.textContent='气象服务 · '+(s.enabled?s.district:'已关闭');
  }
  function update(packet){
    const obj=JSON.parse(packet);
    if(!obj.config)return;
    state=obj;
    saved=state.config;
    home();
    if(!state.busy&&querying&&state.cached&&!state.error&&!panel.open){
      el("weatherTime").textContent+=" · 10 分钟内复用";
    }
    if(!ready){if(!state.busy)querying=false;return}
    if(state.saved){apply(saved);notify('气象设置已保存在本机')}
    else if(panel.open)render();
    if(state.warning)notify(state.warning);
    if(!state.busy&&querying){
      if(state.cached&&!state.error&&panel.open)notify('10 分钟内已查询，显示最近结果');
      querying=false;
    }
  }
  function send(op,config){
    bridge.weatherAction(JSON.stringify({op,config}));
  }
  function init(payload){
    const obj=JSON.parse(payload);
    root.innerHTML=obj.html;
    areas=obj.areas;defaults=obj.defaults;
    ready=true;
    bind();
    new ResizeObserver(draw).observe($('graph'));
    apply(saved);
  }
  function openPanel(){
    if(!state)return;
    panel.showModal();
    panel.scrollTop=0;
    if(!ready)bridge.weatherTemplate(init);
    else apply(saved);
  }
  el('weatherShow').onclick=el('weatherOpen').onclick=openPanel;
  el('weatherCheck').onclick=()=>{querying=true;send('query',saved)};
  bridge.weatherChanged.connect(update);
  bridge.weatherSnapshot(update);
  setInterval(()=>{home();if(ready&&panel.open)render()},60000);
function list(el,items,selected){
  el.replaceChildren(...items.map(item=>new Option(item==='市辖区'||item==='县'?$('province').value:item,item)));
  el.value=items.includes(selected)?selected:items[0];
  el.title=el.selectedOptions[0]?.text||'';
}
function regions(s={}){
  const prov=$('province').value;
  list($('city'),Object.keys(areas[prov]),s.city);
  districts(s.district);
}
function districts(chosen){
  const a=areas[$('province').value][$('city').value];
  list($('district'),a.length?a:['全市'],chosen);
}
function read(){
  return {enabled:$('enabled').checked,source:root.querySelector('input[name="provider"]:checked').value,
    province:$('province').value,city:$('city').value,district:$('district').value,quote:$('quote').checked,rand:$('rand').checked};
}
function apply(s){
  for(const id of ['enabled','quote','rand'])$(id).checked=s[id];
  root.querySelector('[value="'+s.source+'"]').checked=true;
  list($('province'),Object.keys(areas),s.province);regions(s);render();
}
function notify(t){
  $('toast').textContent=t;$('toast').hidden=false;clearTimeout(timer);timer=setTimeout(()=>$('toast').hidden=true,2600);
}
function place(s){
  const city=['市辖区','县'].includes(s.city)?s.province:s.city;
  const name=city.startsWith('省直辖')||city.startsWith('自治区直辖')?s.province:city;
  return name+' · '+s.district;
}
function render(){
  const s=read(),active=s.enabled,dirty=!same(s,saved),currentTarget=ident(s)===ident(saved)&&saved.enabled;
  const result=currentTarget?state:state.preview&&ident(state.preview.config)===ident(s)?state.preview:{};
  const v=active?result.data:null;
  latest=v||null;
  const busy=state.busy&&active;
  const issue=active&&result.error;
  const visible=usable(v)&&!issue;
  $('controls').disabled=!active;
  $('cadence').textContent=active?'跟随余额刷新，自动查询最多每小时一次，10 分钟内复用结果。':'关闭后不查询气温，投屏恢复纯电费布局。';
  $('cancel').disabled=!dirty;
  $('save').disabled=!dirty;
  $('change').textContent=dirty?'有未保存的更改':'本机设置';
  $('change').classList.toggle('dirty',dirty);
  $('reload').disabled=!!busy||!active;
  $('reloadLabel').textContent=busy?'查询中…':!currentTarget?'查询此地区':issue?'重新查询':'刷新气温';
  $('demo').textContent=!active?'已关闭':busy?'查询中':issue||v&&!visible?v?'上次结果':'查询失败':!v?'待查询':s.source==='nmc'?'天气实况':'模型估算';
  $('stamp').textContent=v?(s.source==='open'?'估算 ':'发布 ')+v.at.slice(5):!active?'已暂停':busy?'正在获取':'暂无数据';
  $('provider').textContent=sources[s.source];
  $('provider').title=s.source==='open'?'https://open-meteo.com/ · CC BY 4.0':'https://www.nmc.cn/';
  $('place').textContent=place(s);
  $('place').title=s.province+' / '+place(s);
  $('temp').textContent=visible?v.value.toFixed(1):'--';
  $('high').textContent=visible&&v.high!=null?v.high+'°':'--';
  $('low').textContent=visible&&v.low!=null?v.low+'°':'--';
  $('sky').textContent=visible?v.description:!active?'已暂停':busy?'正在查询':'暂无气温';
  $('notice').textContent=(issue?issue+(usable(v)?' 上次结果 '+v.value.toFixed(1)+' °C · '+v.at.slice(5):''):'')|| (v&&!visible?'数据已超过 2 小时，温度位置显示 --。':!currentTarget&&active&&!v&&!busy?'点击「查询此地区」预览，或保存设置后自动查询。':'');
  $('notice').hidden=!$('notice').textContent;
  $('chartTitle').textContent=v&&!visible?'上次记录的 24 小时':'近 24 小时气温';
  $('infoText').textContent=(v?v.site+' · ':'')+'北京时间，箭头表示今日预报高低温。'+(s.source==='open'?'气温由 Open-Meteo 提供，按 CC BY 4.0 使用。':'数据来自中央气象台，曲线按整点记录。');
  $('showRand').checked=s.rand;$('showQuote').checked=s.quote;
  values=v?v.series.map(p=>p[1]):[];
  draw();if($('screen').open)faces();
}
function hour(i){return latest.series[i][0].slice(-5)}
function draw(){
  const w=Math.max(210,$('graph').clientWidth),h=158,l=34,r=w-21,t=13,b=h-28;
  $('tip').hidden=true;points=[];current=23;
  const nums=values.filter(Number.isFinite);
  $('graph').tabIndex=nums.length?0:-1;
  if(!nums.length){
    $('plot').innerHTML='<div style="display:grid;place-items:center;height:158px;color:#6b837b;background:#f4f8f6;border-radius:9px">'+(!read().enabled?'启用气温采集后显示走势':state.busy?'正在读取逐小时气温…':'暂无逐小时数据')+'</div>';return;
  }
  const min=Math.floor(Math.min(...nums))-1,max=Math.ceil(Math.max(...nums))+1;
  const step=Math.ceil((max-min)/4),base=Math.floor((max+min-4*step)/2);
  const x=i=>l+(r-l)*i/23,y=v=>b-(b-t)*(v-base)/(4*step);
  let xml='<svg viewBox="0 0 '+w+' '+h+'" aria-hidden="true"><defs><linearGradient id="area" x1="0" x2="0" y1="0" y2="1"><stop stop-color="#33ae8d" stop-opacity=".27"/><stop offset="1" stop-color="#47c69d" stop-opacity=".015"/></linearGradient></defs>';
  for(let k=0;k<=4;k++){
    const val=base+k*step,Y=y(val);
    xml+='<path d="M'+l+' '+Y+'H'+r+'" stroke="#dcebe5" stroke-dasharray="4 4"/><text x="'+(l-9)+'" y="'+(Y+4)+'" text-anchor="end">'+val+'°</text>';
  }
  for(const i of w<355?[0,8,16,23]:[0,4,8,12,16,20,23]){
    xml+='<text x="'+x(i)+'" y="153" text-anchor="middle">'+hour(i)+'</text>';
  }
  points=values.map((v,i)=>[x(i),v==null?b:y(v)]);
  let start=0;
  while(start<24){
    if(values[start]==null){start++;continue}
    let end=start;
    while(end+1<24&&values[end+1]!=null)end++;
    const d='M'+points.slice(start,end+1).map(p=>p.join(' ')).join(' L');
    xml+='<path d="'+d+'V'+b+'H'+x(start)+'Z" fill="url(#area)"/><path d="'+d+'" stroke="#158169" stroke-linejoin="round" stroke-width="2.5" fill="none"/>';
    for(const i of new Set([start,end,values.indexOf(Math.min(...nums))])){
      if(i<start||i>end)continue;
      xml+='<circle cx="'+x(i)+'" cy="'+y(values[i])+'" r="4.3" fill="#158169" stroke="white" stroke-width="1.7"/>';
    }
    start=end+1;
  }
  $('plot').innerHTML=xml+'<g id="cursor" visibility="hidden"><line y1="10" y2="130" stroke="#649a8a" stroke-dasharray="3 3"/><circle r="5" fill="#0e755c" stroke="white" stroke-width="2"/></g></svg>';
}
function inspect(i){
  if(!points.length)return;
  current=Math.max(0,Math.min(23,i));
  const [x,y]=points[current],tip=$('tip'),cursor=$('cursor');
  cursor.setAttribute('visibility','visible');cursor.setAttribute('transform','translate('+x+' 0)');
  cursor.lastElementChild.setAttribute('cy',y);
  cursor.lastElementChild.style.display=values[current]==null?'none':'';
  tip.textContent=latest.series[current][0]+'  '+(values[current]==null?'缺测':values[current].toFixed(1)+' °C');
  tip.hidden=false;tip.style.left=Math.min($('graph').clientWidth-tip.offsetWidth,Math.max(0,x-tip.offsetWidth/2))+'px';tip.style.top=(y<43?y+10:y-38)+'px';
}
function hide(){if($('cursor'))$('cursor').setAttribute('visibility','hidden');$('tip').hidden=true}
function point(e){if(points.length)inspect(Math.round((e.clientX-$('graph').getBoundingClientRect().left-points[0][0])/(points[1][0]-points[0][0])))}
function faces(){
 const s=read(),v=latest,selected=ident(s)===ident(saved)&&saved.enabled?state:state.preview;
 const ok=usable(v)&&!selected?.error&&!state.busy;
 const temp=ok?v.value.toFixed(1)+'°C':'--';
 $('screenInfo').textContent=place(s)+' · '+sources[s.source]+' · '+(ok?v.at:'气温暂不可用')+'。预览不会向设备发送数据。';
 const stats=data(),last=stats.balances.at(-1);
 const details=Ledger.forecast(stats.intervals,last,stats.credits,Date.now());
 const req={temp,quote:s.quote,rand:s.rand,balance:el('balance').textContent,date:last?last.time.slice(5).replace('T',' '):'--',
  daily:el('avg').textContent+' 元',remaining:el('left').textContent,sparse:details.sparse,shift:details.shift};
 bridge.weatherFrames(JSON.stringify(req),result=>{
   const frames=JSON.parse(result);
   for(const k of ['quote','rand'])$(k+'Face').src=frames[k];
 });
}
function bind(){
$('exit').onclick=()=>panel.close();
$('reload').onclick=()=>{querying=true;send('query',read())};
$('preview').onclick=()=>{faces();$('screen').showModal()};
$('close').onclick=()=>$('screen').close();
$('showRand').onchange=e=>{$('rand').checked=e.target.checked;render()};
$('showQuote').onchange=e=>{$('quote').checked=e.target.checked;render()};
$('province').onchange=e=>{e.target.title=e.target.value;regions()};
$('city').onchange=e=>{e.target.title=e.target.selectedOptions[0].text;districts()};
$('district').onchange=e=>e.target.title=e.target.value;
$('controls').addEventListener('change',render);
$('enabled').onchange=render;
$('reset').onclick=()=>{apply(defaults);notify('已恢复默认选项，保存后生效')};
$('cancel').onclick=()=>{apply(saved);notify('已撤销更改')};
$('save').onclick=()=>send('save',read());
$('graph').onpointermove=point;$('graph').onpointerdown=point;$('graph').onpointerleave=hide;$('graph').onblur=hide;
$('graph').onkeydown=e=>{if(['ArrowLeft','ArrowRight'].includes(e.key)){e.preventDefault();inspect(current+(e.key==='ArrowLeft'?-1:1))}if(e.key==='Escape')hide()};

}
};
