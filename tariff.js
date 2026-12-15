'use strict';
// Chengdu low-voltage residential estimate. Time inputs are China local time.
// Quotas and marginal rates are kept separate. All hours count toward quotas.
const Tariff=(()=>{
  const Ledger=typeof module!=='undefined'?require('./ledger.js'):{stamp:t=>Date.parse(t+"+08:00")};
  const hour=3600000,day=24*hour;
  const first=0.5224;
  function monthOf(t){
    const d=new Date(t);
    return d.getUTCFullYear()*12+d.getUTCMonth();
  }
  function startMonth(id){
    const d=new Date(0);
    d.setUTCFullYear(Math.floor(id/12),id%12,1);
    return d.valueOf();
  }
  function quota(id){
    const month=id%12+1;
    return id>=2026*12+6 && month>=7 && month<=9?[260,200]:[180,100];
  }
  function reset(state,id){
    if(state.id===id)return;
    const carry=id>=2027*12 && id%12!==0 && state.id===id-1;
    const [a,b]=quota(id);
    state.one=a+(carry?state.one:0);
    state.two=b+(carry?state.two:0);
    state.id=id;
    state.incomplete=id%12!==0&&id>=2027*12&&!!state.incomplete;
  }
  // Number of tariff valley milliseconds up to a wall-clock instant.
  function valley(t){
    const midnight=Math.floor(t/day)*day,h=t-midnight;
    return midnight/3+Math.min(h,7*hour)+Math.max(0,h-23*hour);
  }
  function segments(a,b){
    const parts=[];
    let t=a;
    while(t<b){
      const id=monthOf(t),month=id%12+1,end=Math.min(b,startMonth(id+1));
      const fraction=(valley(end)-valley(t))/(end-t);
      const night=month>=6&&month<=10?0.175:0.2535;
      const base=first+(night-first)*fraction;
      parts.push({id,fraction,base,share:(end-t)/(b-a)});
      t=end;
    }
    return parts;
  }
  function bill(state,parts,kwh,labels){
    let yuan=0;
    for(const p of parts){
      reset(state,p.id);
      const q=kwh*p.share;
      const a=Math.min(state.one,q),b=Math.min(state.two,q-a),c=q-a-b;
      state.one=Math.max(0,state.one-a);
      state.two=Math.max(0,state.two-b);
      yuan+=q*p.base+b*.10+c*.30;
      if(labels){
        if(a>1e-8)labels.add(1);
        if(b>1e-8)labels.add(2);
        if(c>1e-8)labels.add(3);
      }
    }
    return yuan;
  }
  function estimate(intervals){
    const out=new Map(),state={};
    // Shift timestamps to wall time to keep the result independent of the PC timezone.
    for(const it of intervals){
      const a=Ledger.stamp(it.start)+8*hour,b=Ledger.stamp(it.time)+8*hour;
      if(!(b>a))continue;
      const parts=segments(a,b);
      const id=parts[0].id,initial=state.id===undefined;
      reset(state,id);
      if(initial&&(a>startMonth(id)||(id>=2027*12&&id%12!==0)))state.incomplete=true;
      if(it.cost===null){
        for(const p of parts){reset(state,p.id);state.incomplete=true}
        continue;
      }
      // Uniform power across the interval. Invert the piecewise linear bill
      // even when the interval crosses a bracket, a night window or a month.
      const yuan=it.cost/100;
      let lo=0,hi=yuan/.175;
      for(let i=0;i<40&&hi-lo>1e-10;i++){
        const mid=(lo+hi)/2;
        if(bill({...state},parts,mid)<yuan)lo=mid;else hi=mid;
      }
      const kwh=(lo+hi)/2,tiers=new Set(),partial=state.incomplete;
      bill(state,parts,kwh,tiers);
      const period=parts.every(p=>p.fraction===1)?'低谷':parts.every(p=>p.fraction===0)?'常规':'跨时段';
      const source='居民阶梯估算 · '+period+(tiers.size?' · 第'+[...tiers].join('/')+'档':'');
      out.set(it.time,{kwh,source,partial,rate:kwh?yuan/kwh:0});
    }
    return out;
  }
  return {estimate};
})();
if(typeof module!=='undefined')module.exports=Tariff;
