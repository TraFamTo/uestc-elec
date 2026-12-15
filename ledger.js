'use strict';
// All timestamps use China Standard Time. Money is stored in fen, energy in Wh.
const Ledger = (() => {
  const day = 86400000;
  const stamp = time => Date.parse(time + '+08:00');
  const local = ms => new Date(ms + 8*3600000).toISOString().slice(0,16);
  const labels = {balance:'余额',credit:'充值或补贴',usage:'每日用电量'};
  function row(kind,time,raw){
    if(!Object.hasOwn(labels,kind)) throw Error('记录类型有误');
    let t = time.trim().replace(' ','T');
    if(kind==='usage') t=t.slice(0,10)+'T00:00';
    if(!/^\d{4}-\d\d-\d\dT\d\d:\d\d$/.test(t)|| !Number.isFinite(stamp(t)) || local(stamp(t))!==t) throw Error('请检查日期和时间');
    const amount=String(raw).trim();
    const precision=kind==='usage'?1000:100;
    if(!(kind==='usage'?/^\d+(\.\d{1,3})?$/:/^-?\d+(\.\d{1,2})?$/).test(amount)||Math.abs(Number(amount))>1e6 || (kind==='credit'&&Number(amount)<=0)) throw Error('请检查数值，入账金额应为正，金额最多两位小数，度数最多三位');
    return {kind,time:t,n:Math.round(Number(amount)*precision)};
  }
  const key=r=>r.time+'_'+r.kind;
  // Compare prior intervals only, in cents. Build local time buckets to
  // avoid scanning the entire history on every new sample.
  function median(a){
    const n=a.length;
    return (a[Math.floor(n/2)]+a[Math.floor((n-1)/2)])/2;
  }
  function detector(){
    const buckets=Array.from({length:24},()=>[]);
    return (start,end,net,manual,dismissed)=>{
      const len=end-start,mid=start+len/2;
      if(len<day/96 || len>day/8)return null;
      const hour=((mid+day/3)%day)/(day/24);
      const bin=Math.floor(hour);
      const prior=[];
      for(let i=-2;i<=2;i++){
        const b=buckets[(bin+24+i)%24];
        for(let j=b.length-1;j>=0&&b[j].mid>=mid-42*day;j--){
          const prev=b[j],diff=Math.abs(prev.hour-hour);
          if(Math.min(diff,24-diff)>1.5 || Math.abs(prev.len/len-1)>.2)continue;
          prior.push(prev);
        }
      }
      // Keep non-rising samples even if a model flags them. Dropping all
      // outliers here can reinforce a false prediction indefinitely.
      if(net<=0)buckets[bin].push({mid,hour,len,spent:-net});
      if(dismissed || (manual&&net<=0) || prior.length<12 ||
          new Set(prior.map(p=>Math.floor((p.mid+day/3)/day))).size<5)return null;
      const costs=prior.map(p=>p.spent*len/p.len).sort((a,b)=>a-b);
      const baseline=median(costs);
      const mad=median(costs.map(v=>Math.abs(v-baseline)).sort((a,b)=>a-b));
      const spread=Math.max(6,1.4826*mad);
      // observed change = integer payments - cost. Nearest plausible
      // integer under a robust location model with a reject option.
      const k=Math.round((baseline+net)/100)*100;
      const implied=k-net;
      if(k<100||implied<0||spread>22||Math.abs(implied-baseline)>Math.min(25,2.5*spread))return null;
      if(net<=0){
        if(baseline+net<Math.max(75,4*spread))return null;
        if(costs.filter(v=>v<=-net+Math.max(10,spread)).length>=costs.length*.1)return null;
      }
      return {candidate:k,baseline:Math.round(baseline),count:prior.length,spread:Math.round(spread)};
    };
  }
  function analyse(rows,dismissed=new Set()){
    const detect=detector();
    const all=rows.slice().sort((a,b)=>a.time.localeCompare(b.time)||a.kind.localeCompare(b.kind));
    const balances=all.filter(r=>r.kind==='balance'),usage=all.filter(r=>r.kind==='usage');
    const credits=all.filter(r=>r.kind==='credit');
    const intervals=[];
    // Group every payment with the first reading that includes it.
    // Keep the original timestamp intact for edits, export and recalculation.
    const posted=new Map();
    let j=0;
    for(let i=1;i<balances.length;i++){
      const a=balances[i-1],b=balances[i];
      let credit=0;
      while(j<credits.length&&credits[j].time<=b.time){
        if(credits[j].time>a.time){
          credit+=credits[j].n;
          posted.set(credits[j],b.time);
        }
        j++;
      }
      // A rise beyond recorded credits implies another inflow. With integer
      // payments we know its lower bound, not the exact sum or payment count.
      const net=b.n-a.n-credit;
      const minimum=net>0?Math.ceil(net/100)*100:0;
      const id=[a.time,b.time,a.n,b.n,credit].join('|');
      const model=detect(stamp(a.time),stamp(b.time),net,credit,dismissed.has(id));
      const candidate=model?.candidate||minimum;
      const cost=candidate?null:(-net||0);
      const days=(stamp(b.time)-stamp(a.time))/day;
      intervals.push({time:b.time,start:a.time,id,net,model,candidate,credit,minimum,days,cost,rate:cost===null?null:cost/days});
    }
    return {all,balances,usage,credits,intervals,posted};
  }
  function summary(intervals,last,credits=[],asOf=Date.now()){
    let days=0,spent=0,skipped=0;
    for(const r of intervals){
      if(r.cost===null){skipped++;continue}
      days+=r.days;
      spent+=r.cost;
    }
    const avg=days?spent/days:null;
    // Only add known deposits strictly after the last sample. Once a new
    // sample includes them they are accounted for by the balance itself.
    const extra=last?credits.filter(r=>r.time>last.time&&stamp(r.time)<=asOf)
      .reduce((sum,r)=>sum+r.n,0):0;
    const left=last&&avg>0?Math.max(0,(last.n+extra)/avg):null;
    return {days,spent,skipped,avg,extra,left};
  }
  function extract(s){
    if(s.includes('剩余电费'))s=s.slice(s.indexOf('剩余电费'));
    const hits=[...s.matchAll(/(?:电费余额|剩余电费|剩余金额|可用余额|当前余额|账户余额|房间余额|余额)\s*(?:[（(]元[)）])?\s*[:：]?\s*[¥￥]?\s*(-?\d+(?:\.\d{1,2})?)(?![\d.])\s*(元|度|kwh)?/gi)];
    if(hits.length!==1|| (hits[0][2]&&hits[0][2]!=='元')) throw Error('未找到唯一的金额余额，请核对并填写金额');
    return hits[0][1];
  }
  return {day,stamp,local,labels,row,key,analyse,summary,extract};
})();
if(typeof module!=='undefined') module.exports=Ledger;
