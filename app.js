'use strict';
const $=id=>document.getElementById(id);
const {local,stamp,day,row,key,analyse,labels,extract}=Ledger;
const nas=window.elecNAS, managed=!!(window.qt||nas);
const storage='uestc-elec.manual.v1';
let bookBridge=null,writing=false,bookLoaded=false;
let mine=managed?[]:JSON.parse(localStorage.getItem(storage)||'[]');
let demo=false, view='balances', limit=12, editing=null, plotted=[];
const num=r=>(r.n/(r.kind==='usage'?1000:100)).toFixed(r.kind==='usage'?3:2);
const money=n=>(n/100).toFixed(2);
const signed=n=>(n>0?'+':'')+money(n);
const flow=(r,it)=>r.kind==='credit'?r.n:it?.cost==null?null:-it.cost;
const date=t=>t.slice(5).replace('T',' ');
const samples=[];
let balance=6580;
for(let i=0;i<30;i++){
  const time=local(Date.now()-(29-i)*day);
  const cost=180+Math.round(93*Math.sin(i*.71)+50*Math.cos(i*1.4))+i*3;
  if(i===15){samples.push(row('credit',time,50));balance+=5000}
  if(i===26)balance+=3000; // Unconfirmed group deposit in the example only.
  balance-=cost;
  samples.push(row('balance',time,money(balance)),row('usage',time,(cost/48).toFixed(2)));
}
const rejectKey='uestc-elec.no-credit.v1';
const dismissed=new Set(managed?[]:JSON.parse(localStorage.getItem(rejectKey)||'[]'));
const candidateText=it=>(it.model?'约 ':'至少 ')+it.candidate/100+' 元';
function auto(){return window.elecHistory||[]}
// Reuse the full-history inference when only the chart or range changes.
let memo=null;
function data(){
  const history=auto();
  if(!memo||memo.history!==history||memo.n!==history.length||memo.manual!==mine||memo.demo!==demo||memo.count!==dismissed.size){
    const result=analyse(demo?samples:history.concat(mine),demo?new Set():dismissed);
    result.usageByTime=Tariff.estimate(result.intervals);
    memo={history,n:history.length,manual:mine,demo,count:dismissed.size,result};
  }
  return memo.result;
}
async function save(rows,rejected=dismissed){
  if(writing)throw Error('正在保存，请稍候');
  writing=true;
  try{
    if(managed){
      if(!bookBridge||!bookLoaded)throw Error('手动账本尚未就绪，请检查窗口下方的提示');
      const payload=JSON.stringify({rows,dismissed:[...rejected]});
      const error=await new Promise(resolve=>bookBridge.saveManual(payload,resolve));
      if(error!=='')throw Error(error||'未能保存记录');
    }else{
      localStorage.setItem(storage,JSON.stringify(rows));
      localStorage.setItem(rejectKey,JSON.stringify([...rejected]));
    }
    if(rejected!==dismissed){
      dismissed.clear();
      for(const id of rejected)dismissed.add(id);
    }
    mine=rows;memo=null;demo=false;render();
  }finally{writing=false}
}
function markRejected(id,flag){
  const next=new Set(dismissed);
  if(flag)next.add(id);else next.delete(id);
  save(mine,next).catch(e=>alert(e.message));
}
function stateLabel(){
  const s=window.elecState;
  if(!s)return '本机记录';
  if(s.next && Date.now()>stamp(s.next)+120000)return '已过计划时间 · 请检查采集程序';
  return (s.next?'下次 '+s.next.slice(11)+' · ':'')+s.message+' · '+s.updated.slice(11);
}
function render(){
  const {all,balances,credits,usage,intervals,posted,usageByTime}=data();
  const last=balances.at(-1), span=Number($('range').value);
  $('dates').hidden=span!==-1;
  const cutoff=span===-1?stamp($('from').value+'T00:00'):span?Date.now()-span*day:-Infinity;
  const until=span===-1?stamp($('to').value+'T00:00')+day:Infinity;
  // A catch-up sample owns the whole interval since the last success,
  // including an interval starting before the chosen window.
  const filtered=intervals.filter(r=>stamp(r.time)>=cutoff&&stamp(r.time)<until);
  const {skipped,spent}=Ledger.summary(filtered);
  const {avg,extra,left,hours,shift,sparse}=Ledger.forecast(intervals,last,credits);
  const energy=filtered.map(r=>usageByTime.get(r.time)).filter(Boolean);
  const total=energy.reduce((sum,q)=>sum+q.kwh,0);
  const partial=energy.some(q=>q.partial);
  $('energySummary').innerHTML=energy.length?
    '所选时段　已计扣费 <b>'+money(spent)+' 元</b>　估算用电 <b>'+total.toFixed(3)+' 度</b>　成都居民阶梯及低谷电价'+
    (partial?' · 月初或历史用量不全':'')+(skipped?' · 待核对 '+skipped+' 段':''):'等待有效扣费区间';
  $('energySummary').hidden=view==='usage';
  const byTime=new Map(intervals.map(r=>[r.time,r]));
  const pending=filtered.filter(r=>r.candidate);
  const ready=avg!==null;
  const tentative=ready&&sparse;
  const warning='样本较少，估算可能不准';
  const basis=!ready?'暂无有效扣费区间':tentative?warning:
    shift?'用电明显'+(shift>0?'上升':'下降')+'，已提高近期权重':
    hours===168?'近 7 天加权平均':'加权平均 · 有效 '+hours.toFixed(1)+' 小时';
  $('period').title=$('perHour').title='从最新余额回看 7 天，按有效时长加权，不随图表范围变化。';
  $('hourly').textContent=ready?(avg/2400).toFixed(3):'—';
  $('perHour').textContent=basis;
  $('balance').textContent=last?money(last.n):'—';
  $('asof').textContent=last?'记录于 '+last.time.replace('T',' '):'等待首次采集';
  $('avg').textContent=ready?money(avg):'—';
  $('period').textContent=basis;
  const remainingHours=left===null?null:Math.round(left*24);
  $('left').textContent=left===null?'—':Math.floor(remainingHours/24)+'天'+remainingHours%24+'小时';
  $('left').classList.toggle('compact',$('left').textContent.length>7);
  $('left').title=left===null?'':'可用余额 '+money(last.n+extra)+' 元 ÷ 时均 '+(avg/2400).toFixed(4)+' 元，约 '+(left*24).toFixed(2)+' 小时';
  $('forecast').textContent=left===null?(ready?'暂无扣费，无法估算':'需要两条有效余额'):
    tentative?warning:extra?'含最新记录后入账 '+money(extra)+' 元':'按最新余额和日均电费估算';
  const panel=$('inflows');
  panel.hidden=!skipped;panel.replaceChildren();
  if(skipped){
    const latest=pending.at(-1);
    const note=document.createElement('span');
    note.textContent='发现 '+skipped+' 段疑似充值，已从均值中排除这些时段。最新一段 '+date(latest.time)+'，'+explanation(latest);
    panel.append(note);
    if(!demo){panel.append(reviewButton(latest));if(!latest.minimum)panel.append(rejectButton(latest))}
  }
  $('mode').textContent=demo?'返回我的记录':'查看示例';
  $('status').textContent=demo?'示例数据 · 不计入记录':stateLabel();
  $('status').className=demo?'demo':'';
  $('import').disabled=demo;$('export').disabled=!all.length;
  document.querySelectorAll('[data-view]').forEach(b=>b.classList.toggle('active',b.dataset.view===view));
  const cash=view==='intervals';
  $('cashLegend').hidden=!cash;
  const showCredits=$('withCredits').checked;
  const showBalanceRow=r=>byTime.get(r.time)?.cost!==0;
  if(cash){
    plotted=filtered.map(it=>({
      time:it.time,start:it.start,
      v:it.cost===null?null:-it.cost/100,
      credit:showCredits?it.credit/100:0
    })).filter(p=>p.v!==null||p.credit>0);
  }else if(view==='energy'){
    plotted=filtered.filter(r=>r.cost!==null).map(r=>{
      const q=usageByTime.get(r.time);
      return {time:r.time,start:r.start,v:q.kwh,source:q.source};
    });
  }else{
    plotted=(view==='balances'?balances:usage)
      .filter(r=>stamp(r.time)>=cutoff&&stamp(r.time)<until)
      .map(r=>({time:r.time,v:r.n/(view==='usage'?1000:100),inflow:view==='balances'?byTime.get(r.time):null}));
  }
  $('hint').textContent=({balances:'横轴按实际时间展开，悬停查看区间时均扣费。橙色方块为疑似充值，绿色方块为已入账。',
    intervals:'柱高表示区间总额，灰点表示 0 元。悬停可比较每小时扣费。',
    energy:'按扣费反推，跨时段按匀速用电估算。每月累计，缺失用量按 0 起算。悬停查看时段和档位。',
    usage:'仅展示独立录入或导入的每日用电量，避免与自动计算的用电量重复。'})[view];
  chart();


  const payments=new Map();
  for(const [r,t] of posted){
    if(!payments.has(t))payments.set(t,[]);
    payments.get(t).push(r);
  }
  const list=all.slice().reverse().filter(r=>!posted.has(r)&&
    (r.kind!=='balance'||showBalanceRow(r)||payments.has(r.time)));
  const lockedRows=new Set(auto());
  function record(r,t){
    const tr=document.createElement('tr');
    const locked=lockedRows.has(r)||demo;
    const it=r.kind==='balance'?byTime.get(r.time):undefined;
    const amount=flow(r,it);
    const q=it?usageByTime.get(it.time):null;
    const isCredit=r.kind==='credit';
    const label=isCredit?(r.n%100?'补贴或调整':'充值（已确认）'):labels[r.kind];
    const info=[r.kind==='usage'?r.time.slice(0,10):t.replace('T',' '),label,
      isCredit?'—':num(r)+(r.kind==='usage'?' 度':' 元'),
      amount===null?(it?.candidate?'待核对':'—'):signed(amount)+' 元',q?'≈ '+q.kwh.toFixed(3)+' 度':'—'];
    for(const s of info)tr.insertCell().textContent=s;
    if(q)tr.cells[4].title=q.source+(q.rate?' · '+q.rate.toFixed(4)+' 元/度':'');
    const cell=tr.cells[3];
    cell.className=amount>0?'paid':amount<0?'debit':'neutral';
    if(it)cell.title=date(it.start)+' 至 '+date(it.time)+'，共 '+(it.days*24).toFixed(2)+' 小时';
    if(isCredit){
      tr.className='payment';
      tr.title='原始入账时间 '+r.time.replace('T',' ');
    }
    const td=tr.insertCell();
    if(locked)td.textContent=demo?'示例':r.source==='screenshot'?'截图估时':'自动采集';
    else{
      for(const [name,fn] of [['编辑',()=>openForm(r)],['删除',()=>{if(confirm('删除这条记录？'))save(mine.filter(x=>x!==r)).catch(e=>alert(e.message))}]]){
        const btn=document.createElement('button');btn.textContent=name;btn.onclick=fn;td.append(btn);
      }
    }
    if(!demo&&it&&dismissed.has(it.id)){
      const undo=document.createElement('button');undo.textContent='撤销未充值';
      undo.onclick=()=>{markRejected(it.id,false)};td.append(undo);
    }
    $('rows').append(tr);
  }
  $('rows').replaceChildren();
  for(const r of list.slice(0,limit)){
    if(r.kind!=='balance'||showBalanceRow(r))record(r,r.time);
    if(r.kind!=='balance')continue;
    for(const credit of payments.get(r.time)||[])record(credit,r.time);
    const it=byTime.get(r.time);
    if(it?.candidate)$('rows').append(rechargeRow(it));
  }
  $('more').hidden=limit>=list.length;
}
function explanation(it){
  const known=it.credit?'本段已登记 '+money(it.credit)+' 元。':'';
  const change=it.net>0?'净增加 '+money(it.net)+' 元，若为整元充值，至少还需补 '+it.minimum/100+' 元。':'剩余扣费 '+money(-it.net)+' 元。';
  const model=it.model?'参考此前 '+it.model.count+' 个相近时段，通常扣费 '+money(it.model.baseline)+' 元，推测充值 '+it.candidate/100+' 元。':'';
  return known+change+model;
}
function reviewButton(it){
  const btn=document.createElement('button');
  btn.className='review';btn.textContent='核对充值';
  btn.onclick=()=>{
    const existing=mine.find(r=>r.kind==='credit'&&r.time===it.time);
    openForm(existing);
    $('title').textContent='核对充值';
    $('time').value=it.time;
    const base=existing?.n||0;
    $('value').value=money(base+it.candidate);
    $('help').textContent=date(it.start)+' 至 '+date(it.time)+'。'+explanation(it)
      +(base?'请修改原有的 '+money(base)+' 元并填入合计。':'请填实际未登记金额，多人充值可合计。')
      +'默认记在区间末端，可改为实际到账时间。';
    $('value').select();
  };
  return btn;
}
function rejectButton(it){
  const btn=document.createElement('button');
  btn.textContent='未充值';
  btn.onclick=()=>{
    if(!confirm('确认该时段没有充值，按实际余额差计算扣费？'))return;
    markRejected(it.id,true);
  };
  return btn;
}
function rechargeRow(it){
  const tr=document.createElement('tr');tr.className='recharge';
  const fields=[it.time.replace('T',' '),'疑似充值',it.net>0?'余额上涨':'历史推测',(it.model?'约 ':'至少 ')+signed(it.candidate)+' 元','—'];
  for(const v of fields)tr.insertCell().textContent=v;
  tr.cells[3].className='paid';
  tr.title=date(it.start)+' 至 '+date(it.time)+'。'+explanation(it);
  const td=tr.insertCell();
  if(demo)td.textContent='示例';
  else{
    td.append(reviewButton(it));
    if(!it.minimum)td.append(rejectButton(it));
  }
  return tr;
}
function chart(){
  const box=$('chart'), points=plotted;
  box.onpointermove=box.onpointerleave=null;
  const w=box.clientWidth,h=box.clientHeight;
  if(!points.length){
    const div=document.createElement('div');div.className='empty';
    div.textContent=view==='usage'?'还没有每日度数，可从学校用电记录录入。':view==='intervals'?'所选时段暂无已确认的区间记录。':'所选时间内还没有余额记录。';
    box.replaceChildren(div);return;
  }
  const unit=({balances:'元',intervals:'元',energy:'度',usage:'度'})[view];
  const T=30,B=h-34;
  const start=stamp(points[0].time),end=stamp(points.at(-1).time);
  const cash=view==='intervals';
  let min=Infinity,max=-Infinity;
  for(const r of points){
    min=Math.min(min,r.v||0);
    max=Math.max(max,r.v||0,cash?r.credit:-Infinity);
  }
  const pad=Math.max((max-min)*.12,.04);
  const low=view==='balances'?Math.floor((min-pad)*100)/100:cash&&min<0?Math.floor(min*112)/100:cash&&max===0?-0.02:0;
  const high=cash?(max>0?Math.ceil(max*112)/100:min<0?0:0.02):Math.ceil((max+pad)*100)/100;
  // Axis labels and plot marks have separate gutters. Map the time scale
  // to inset centers, so the full first and last bars stay inside the plot.
  const axisWidth=Math.max(low.toFixed(2).length,high.toFixed(2).length+(cash?1:0))*8;
  const L=Math.max(60,axisWidth+20),R=w-8;
  const wideTick=view!=='usage'&&points[0].time.slice(0,10)!==points.at(-1).time.slice(0,10);
  const inset=Math.max(wideTick?48:27,Math.max(fmtWidth({v:min}),fmtWidth({v:max}))/2+4);
  function fmtWidth(r){return (r.v||0).toFixed(unit==='度'?3:2).length*8}
  const first=L+inset,last=R-inset;
  // Keep real elapsed time even when the sampler missed readings.
  const positions=new Map(points.map(r=>[r,end===start?(L+R)/2:
    first+(stamp(r.time)-start)/(end-start)*(last-first)]));
  const x=r=>positions.get(r);
  function spacing(i){
    const cx=x(points[i]);
    return Math.min(i>0?cx-x(points[i-1]):Infinity,
      i+1<points.length?x(points[i+1])-cx:Infinity);
  }
  function nearest(px){
    let lo=0,hi=points.length-1;
    while(lo<hi){
      const mid=(lo+hi)>>1;
      if(px>(x(points[mid])+x(points[mid+1]))/2)lo=mid+1;
      else hi=mid;
    }
    return points[lo];
  }
  const y=v=>B-(v-low)/(high-low)*(B-T);
  const fmt=r=>r.v.toFixed(unit==='度'?3:2);
  function desc(r){
    const it=r.inflow;
    const from=r.start||it?.start;
    const parts=[(r.start?date(r.start)+' 至 ':'')+r.time.replace('T',' ')];
    if(cash){
      parts.push(r.v===null?'扣费待核对':'扣费 '+r.v.toFixed(2)+' 元');
      if(r.credit)parts.push('入账 +'+r.credit.toFixed(2)+' 元');
    }else{
      parts.push(fmt(r)+' '+unit);
      if(r.source)parts.push(r.source);
      if(it?.candidate)parts.push('疑似充值 '+candidateText(it));
      if(it?.credit)parts.push('已入账 '+money(it.credit)+' 元');
    }
    if(from){
      const minutes=(stamp(r.time)-stamp(from))/60000;
      const hours=Math.floor(minutes/60),rest=minutes%60;
      parts.push('间隔 '+[hours&&hours+' 小时',rest&&rest+' 分钟'].filter(Boolean).join(' '));
      const cost=cash?(r.v===null?null:-r.v):it?.cost==null?null:it.cost/100;
      if(cost!==null&&minutes>0)parts.push('时均扣费 '+(cost*60/minutes).toFixed(3)+' 元/小时');
    }
    return parts.join(' · ');
  }
  let svg='<svg role="img" aria-label="趋势图" width="'+w+'" height="'+h+'"><defs><linearGradient id="fill" x2="0" y2="1"><stop stop-color="#24b48a" stop-opacity=".22"/><stop offset="1" stop-color="#24b48a" stop-opacity=".01"/></linearGradient></defs>';
  function label(x,y,s,anchor='middle',color='#627871'){
    svg+='<text x="'+x+'" y="'+y+'" text-anchor="'+anchor+'" fill="'+color+'" font-size="12">'+s+'</text>';
  }
  label(L-8,13,unit,'end');
  const ticks=Array.from({length:5},(_,i)=>low+(high-low)*i/4);
  if(cash){
    const seen=new Set(['0.00']);
    for(const v of ticks){
      const key=v.toFixed(2);
      if(Math.abs(y(v)-y(0))<22||seen.has(key)||Number(key)===0)continue;
      seen.add(key);
      label(L-10,y(v)+4,(v>0?'+':'')+key,'end',v>0?'#087648':'#be393b');
      svg+='<path d="M'+L+' '+y(v)+'H'+R+'" stroke="#e0ebe7" stroke-dasharray="4 4"/>';
    }
    label(L-10,y(0)+4,'0','end');
    svg+='<path d="M'+L+' '+y(0)+'H'+R+'" stroke="#849b96" stroke-width="1.2"/>';
  }else for(const v of ticks){
    label(L-8,y(v)+4,v.toFixed(2),'end');
    svg+='<path d="M'+L+' '+y(v)+'H'+R+'" stroke="#e0ebe7" stroke-dasharray="4 4"/>';
  }
  const oneDay=points[0].time.slice(0,10)===points.at(-1).time.slice(0,10);
  const gap=oneDay||view==='usage'?66:105;
  let prev=-Infinity;
  for(const [i,r] of points.entries()){
    if(i>0&&i<points.length-1){
      if(x(r)-prev<gap||last-x(r)<gap)continue;
      // Prefer a nearby whole-hour reading over a less useful minute label.
      const next=points[i+1];
      if(!r.time.endsWith(':00')&&next.time.endsWith(':00')&&x(next)-x(r)<gap&&last-x(next)>=gap)continue;
    }
    const tick=view==='usage'?r.time.slice(5,10):start===end?date(r.time):oneDay?r.time.slice(11):date(r.time);
    label(x(r),B+22,tick);prev=x(r);
  }
  if(view==='balances'){
    const d=points.map((r,i)=>(i?'L':'M')+x(r)+' '+y(r.v)).join(' ');
    svg+='<path d="'+d+' V'+B+' H'+x(points[0])+' Z" fill="url(#fill)"/><path d="'+d+'" fill="none" stroke="#0b896d" stroke-width="2.6" stroke-linejoin="round"/>';
    const placed=[];
    for(const [i,r] of points.entries()){
      if(points.length>=100&&i<points.length-1)continue;
      const radius=Math.min(5,spacing(i)*.36);
      if(radius>=.8||i===points.length-1){
        svg+='<circle cx="'+x(r)+'" cy="'+y(r.v)+'" r="'+Math.max(.8,radius)+'" stroke="white" stroke-width="'+Math.min(2,radius*.5)+'" fill="#09765a"/>';
      }
      if(points.length<=4){
        const px=x(r),py=y(r.v)-15;
        const conflicts=points.some(q=>q!==r&&Math.abs(px-x(q))<fmtWidth(r)/2+9)
          ||placed.some(p=>Math.abs(p.x-px)<(p.w+fmtWidth(r))/2+10);
        if(!conflicts){label(px,py,fmt(r),'middle','#116853');placed.push({x:px,w:fmtWidth(r)})}
      }
    }
    for(const r of points){
      const it=r.inflow;
      if(!it?.candidate&&!it?.credit)continue;
      const color=it.candidate?'#dd880f':'#146958';
      svg+='<rect x="'+(x(r)-6)+'" y="'+(y(r.v)-6)+'" width="12" height="12" rx="3" fill="'+color+'" stroke="white" stroke-width="2"/>';
    }
  }else{
    function bar(r,value,color,kind,bw){
      const height=Math.max(1,Math.abs(y(value)-y(0)));
      svg+='<rect data-kind="'+kind+'" x="'+(x(r)-bw/2)+'" y="'+(value>0?y(0)-height:y(0))+'" width="'+bw+'" height="'+height+'" rx="'+Math.min(3,height/4)+'" fill="'+color+'"/>';
    }
    for(const [i,r] of points.entries()){
      const bw=Math.min(34,Math.max(.5,spacing(i)*.7));
      if(!cash){if(r.v>0)bar(r,r.v,'#19846d','usage',bw);continue}
      if(r.v<0)bar(r,r.v,'#d34c50','debit',bw);
      if(r.credit>0)bar(r,r.credit,'#13895e','credit',bw);
      if(r.v===0)svg+='<circle data-kind="zero" cx="'+x(r)+'" cy="'+y(0)+'" r="'+Math.min(3.6,bw*.45)+'" stroke="white" stroke-width="'+Math.min(1,bw*.25)+'" fill="#788a87"/>';
    }
  }
  box.innerHTML=svg+'<circle id="dot" r="5" fill="#12574b" visibility="hidden"/></svg><div hidden id="tooltip"></div>';
  const tip=$('tooltip'),dot=$('dot');
  box.onpointermove=e=>{
    const px=e.clientX-box.getBoundingClientRect().left;
    const r=nearest(px);
    tip.textContent=desc(r);tip.hidden=false;
    const hit=cash&&r.credit&&(r.v===null||!r.v||e.clientY-box.getBoundingClientRect().top<y(0))?r.credit:r.v;
    tip.style.top=y(hit)<h/2?(B-tip.offsetHeight-6)+'px':'4px';
    tip.style.left=Math.max(0,Math.min(w-tip.offsetWidth,x(r)-tip.offsetWidth/2))+'px';
    dot.setAttribute('cx',x(r));dot.setAttribute('cy',y(hit));dot.setAttribute('fill',cash&&hit<0?'#c33638':cash&&hit===0?'#788a87':'#087648');dot.setAttribute('visibility','visible');
  };
  box.onpointerleave=()=>{tip.hidden=true;dot.setAttribute('visibility','hidden')};
}
function formFields(){
  const kind=$('kind').value,usage=kind==='usage', t=$('time').value||local(Date.now());
  $('time').type=usage?'date':'datetime-local';
  $('time').value=usage?t.slice(0,10):t.length===10?t+'T00:00':t;
  $('field').textContent=labels[kind]+(usage?'（度）':'（元）');
  $('help').textContent=usage?'填写学校给出的当日用电量。':kind==='credit'?'填实际到账时间和金额。同一时间多人充值可填合计。充值若已计入最新余额，时间应不晚于该余额记录。':'可填写金额，或粘贴带有“剩余电费”的文字。';
  $('error').textContent='';
}
function openForm(r){
  editing=r;
  $('title').textContent=r?'编辑记录':'添加记录';
  $('kind').value=r?.kind||'credit';
  $('time').type='datetime-local';
  $('time').value=r?.time||local(Date.now());
  $('value').value=r?num(r):'';
  formFields();$('modal').showModal();$('value').focus();
}
$('form').onsubmit=async e=>{
  e.preventDefault();
  try{
    const kind=$('kind').value;
    let raw=$('value').value.trim();
    if(kind==='balance'&&/余额|电费/.test(raw))raw=extract(raw);
    const r=row(kind,$('time').value,raw);
    const rest=mine.filter(x=>x!==editing);
    if(rest.concat(auto()).some(x=>key(x)===key(r)))throw Error('此时间已有同类型记录');
    await save([...rest,r]);$('modal').close();
  }catch(e){$('error').textContent=e.message}
};
$('kind').onchange=formFields;
$('cancel').onclick=()=>$('modal').close();
$('add').onclick=()=>openForm();
$('mode').onclick=()=>{demo=!demo;limit=12;render()};
$('range').onchange=render;
$('withCredits').onchange=render;
$('more').onclick=()=>{limit+=30;render()};
$('tabs').onclick=e=>{if(e.target.dataset.view){view=e.target.dataset.view;render()}};
$('export').onclick=()=>{
  const {all,intervals,posted,usageByTime}=data();
  const flags=new Map(intervals.map(r=>[r.time,r]));
  const lines=all.map(r=>{
    const it=r.kind==='balance'?flags.get(r.time):null;
    const delta=flow(r,it);
    const q=it?usageByTime.get(it.time):null;
    const tag=it?.candidate?'疑似充值 '+candidateText(it):r.kind==='credit'?(r.n%100?'补贴或调整':'充值（已确认）'):'';
    return [r.time.replace('T',' '),r.kind,num(r),demo?'demo':r.source||'manual',tag,(posted.get(r)||r.time).replace('T',' '),delta===null?'':signed(delta),q?q.kwh.toFixed(3):'',q?.source||''].join(',');
  });
  const blob=new Blob(['\ufeff时间,类型,数值,来源,入账标记,区间时间,区间电费（元）,估算用电（度）,用电来源\r\n'+lines.join('\r\n')],{type:'text/csv;charset=utf-8'});
  const a=document.createElement('a');a.href=URL.createObjectURL(blob);a.download=(demo?'示例':'宿舍电费')+'.csv';a.click();
  setTimeout(()=>URL.revokeObjectURL(a.href),3000);
};
$('import').onclick=()=>$('file').click();
$('file').onchange=async e=>{
  const file=e.target.files[0];if(!file)return;
  try{
    const lines=(await file.text()).trim().split(/\r?\n/);
    if(!lines.shift().startsWith('时间,类型,数值'))throw Error('请按导出的 CSV 格式导入');
    const seen=new Map(mine.concat(auto()).map(r=>[key(r),r.n]));
    const items=[];
    for(const line of lines){
      const [time,kind,value,source]=line.split(',');
      if(source==='demo')throw Error('示例数据不能导入');
      const r=row(kind,time,value);
      if(seen.has(key(r))){
        if(seen.get(key(r))!==r.n)throw Error('记录冲突 '+time);
        continue;
      }
      seen.set(key(r),r.n);items.push(r);
    }
    if(!items.length)alert('没有新记录');
    else if(confirm('导入 '+items.length+' 条新记录？'))await save(mine.concat(items));
  }catch(e){alert(e.message)}
  finally{e.target.value=''}
};
let resizeFrame;
new ResizeObserver(()=>{
  cancelAnimationFrame(resizeFrame);
  resizeFrame=requestAnimationFrame(chart);
}).observe($('chart'));
function refresh(){
  if(managed||document.hidden||$('modal').open)return;
  for(const name of ['history','state']){
    const s=document.createElement('script');
    s.src=name+'.js?t='+Date.now();
    s.onload=()=>{s.remove();render()};
    s.onerror=()=>s.remove();document.head.append(s);
  }
}
$('from').value=local(Date.now()-7*day).slice(0,10);
$('to').value=local(Date.now()).slice(0,10);
$('from').onchange=$('to').onchange=()=>{if($('from').value>$('to').value)$('to').value=$('from').value;render()};
document.addEventListener('visibilitychange',refresh);
if(!managed){
  setInterval(refresh,60000);
  render();
}

// The tray keeps only this small snapshot in memory while the renderer is gone.
window.saveView=()=>JSON.stringify({
  view,range:$('range').value,from:$('from').value,to:$('to').value,
  credits:$('withCredits').checked,limit,scroll:scrollY,
  draft:$('modal').open?{id:editing?key(editing):null,kind:$('kind').value,
    time:$('time').value,value:$('value').value}:null,
  prefs:$('preferences').open?{room:$('roomName').value,minutes:$('minutes').value,display:$('display').value,
    rand:$('randSwitch')?.checked,threshold:$('threshold').value,enabled:$('enabled').checked,prompt:$('prompt').checked}:null
});
function restoreView(v){
  if(!['balances','intervals','energy','usage'].includes(v.view))return;
  view=v.view;limit=v.limit;
  $('range').value=v.range;$('from').value=v.from;$('to').value=v.to;
  $('withCredits').checked=v.credits;
  requestAnimationFrame(()=>{
    window.scrollTo(0,v.scroll);
    if(v.draft){
      const r=mine.find(r=>key(r)===v.draft.id);
      if(!v.draft.id||r){
        openForm(r);$('kind').value=v.draft.kind;formFields();
        $('time').value=v.draft.time;$('value').value=v.draft.value;
      }
    }else if(v.prefs){
      $('settings').click();
      $('roomName').value=v.prefs.room;
      for(const k of ['threshold','minutes','display'])$(k).value=v.prefs[k]??'';
      for(const k of ['prompt','enabled'])$(k).checked=v.prefs[k];
      if($('randSwitch')&&typeof v.prefs.rand==='boolean'){
        $('randSwitch').checked=v.prefs.rand;
        $('display').disabled=!v.prefs.rand;
      }
    }
  });
}
if(managed){
  const connect=bridge=>{
    bookBridge=bridge;
    let config,restored=false,latest;
    const schoolUpdate=()=>window.schoolLogin(latest,async path=>{
      if(path==='/logs')return {events:latest.events||[],busy:latest.busy};
      bridge.schoolCommand(path);
    });
    function update(payload){
      const d=JSON.parse(payload);
      config=d.config;
      latest=d;
      if(!nas&&window.schoolLogin)schoolUpdate();
      if(d.book&&(!bookLoaded||nas)){
        dismissed.clear();
        mine=d.book.rows;
        for(const id of d.book.dismissed)dismissed.add(id);
        bookLoaded=true;
        $('storageNote').textContent=nas?'数据保存在 NAS 中，建议定期导出 CSV 备份。':'自动余额和手动记录均保存在本机项目中。建议定期导出 CSV 备份。';
      }
      if(d.bookError){
        $('storageNote').textContent=d.bookError;
        $('storageNote').className='warn';
        $('status').textContent=d.bookError;
        return;
      }
      if(!bookLoaded)return;
      if(d.restore&&!restored){restored=true;restoreView(JSON.parse(d.restore))}
      if(d.rows)window.elecHistory=d.rows;
      window.elecState=d.state;
      $('room').textContent=config.room;
      $('refresh').disabled=d.busy;
      $('refresh').textContent=d.busy?'刷新中…':'↻ 刷新余额';
      render();
    }
    bridge.changed.connect(update);
    bridge.snapshot(update);
    if(bridge.weatherAction){
      const script=document.createElement("script");
      script.src="weather_ui.js";
      script.onload=()=>window.initWeather(bridge);
      document.head.append(script);
    }
    if(!nas&&bridge.schoolCommand){
      const schoolScript=document.createElement('script');
      schoolScript.src='nas/signin.js';
      schoolScript.onload=()=>{if(latest)schoolUpdate()};
      document.head.append(schoolScript);
    }
    if(bridge.quoteAction){
      const quoteScript=document.createElement('script');
      quoteScript.src='quote_ui.js';
      quoteScript.onload=()=>window.initQuote(bridge);
      document.head.append(quoteScript);
    }
    $('refresh').hidden=$('settings').hidden=false;
    $('refresh').onclick=()=>{demo=false;bridge.refresh()};
    $('settings').onclick=()=>{
      $('roomName').value=config.room;
      for(const k of ['threshold','minutes','display'])$(k).value=config[k]??'';
      for(const k of ['prompt','enabled'])$(k).checked=config[k];
      if($('randSwitch')){
        $('randSwitch').checked=!!config.display;
        $('display').value=config.display||localStorage.getItem('uestc-elec.rand.address')||'';
        $('display').disabled=!config.display;
      }
      $('preferences').showModal();
    };
    $('closeprefs').onclick=()=>$('preferences').close();
    $('prefs').onsubmit=e=>{
      e.preventDefault();
      const room=$('roomName').value.trim();
      if(!room)return;
      const display=$('display').disabled?'':$('display').value.trim();
      if($('randSwitch')?.checked&&!display){alert('启用 RAND 0 时请填写局域网 IP。');return}
      const octets=display.split('.').map(Number);
      if(display&&(!/^(10\.|192\.168\.|172\.(1[6-9]|2\d|3[01])\.)/.test(display)||octets.length!==4||octets.some(v=>v>255||v<0||!Number.isInteger(v))||octets.join('.')!==display||[0,255].includes(octets[3]))){
        alert('请输入有效的局域网 IPv4 地址，留空可关闭投屏。');return;
      }
      if($('randSwitch')&&$('display').value.trim())localStorage.setItem('uestc-elec.rand.address',$('display').value.trim());
      bridge.configure(JSON.stringify({room,display,minutes:+$('minutes').value,enabled:$('enabled').checked,prompt:$('prompt').checked,threshold:+$('threshold').value}));
      $('preferences').close();
    };
  };
  if(nas)connect(nas);
  else{
    const lib=document.createElement('script');
    lib.src='qrc:///qtwebchannel/qwebchannel.js';
    lib.onload=()=>new QWebChannel(qt.webChannelTransport,channel=>connect(channel.objects.desktop));
    document.head.append(lib);
  }
}
