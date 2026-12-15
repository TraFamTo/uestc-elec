'use strict';
const assert=require('node:assert/strict');
const {analyse,summary,local,day,row}=require('./ledger.js');
function series(costs,start=50000){
  const out=[];
  for(let i=0;i<=costs.length;i++){
    const time=local(Date.UTC(2026,9,1)+i*day/24);
    out.push({kind:'balance',time,n:start});
    start-=costs[i]||0;
  }
  return out;
}
const basic=series([17,-4983,17]);
let a=analyse(basic),it=a.intervals[1];
assert.equal(it.minimum,5000);
assert.equal(it.cost,null);
let s=summary(a.intervals,basic.at(-1));
assert.equal(s.skipped,1);
assert.equal(s.spent,34);
assert.equal(s.days*24,2);
assert.equal(Math.round(s.avg),408);
assert.equal(s.left,basic.at(-1).n/s.avg);
const credits=[row('credit',local(Date.parse(it.start+'+08:00')+300000),30),row('credit',it.time,20)];
a=analyse([...basic,...credits]);
assert.equal(a.intervals[1].cost,17);
assert.equal(a.intervals[1].candidate,0);
s=summary(a.intervals,basic.at(-1),credits);
assert.equal(s.spent,51);
assert.equal(s.extra,0);
assert.equal(s.left,basic.at(-1).n/s.avg);
assert.equal(summary(a.intervals,basic[1],credits).extra,5000);
assert.equal(analyse(series([-1])).intervals[0].candidate,100);
assert.equal(analyse(series([20])).intervals[0].candidate,0);
assert.equal(analyse(series([0])).intervals[0].candidate,0);
const stable=Array.from({length:240},(_,i)=>120+(i*7%11)-5);
function check(cents,costs=stable){
  return analyse(series([...costs,cents])).intervals.at(-1)
}
for(const n of [100,200,500,3000,5000,10000]){
  const r=check(120-n);
  assert.equal(r.candidate,n);
  assert(r.model);
}
assert.equal(check(120).candidate,0);
assert.equal(check(80).candidate,0);
assert.equal(check(20,stable.slice(0,72)).candidate,0);
assert.equal(check(20,stable.map((v,i)=>i%2?20:120)).candidate,0);
const hidden=series([...stable,20]),flag=analyse(hidden).intervals.at(-1);
assert.equal(flag.model.candidate,100);
assert.equal(analyse(hidden,new Set([flag.id])).intervals.at(-1).cost,20);
assert.equal(analyse([...hidden,row('credit',flag.time,1)]).intervals.at(-1).cost,120);
assert.equal(analyse(series(stable)).intervals.filter(x=>x.candidate).length,0);
console.log('PASS: integer deposits, combined credits, low history, volatile use, 240 stable hours, correction and forecast');
const {estimate}=require('./tariff.js');
const span=(start,time,cost)=>({start,time,cost});
const close=(a,b)=>assert(Math.abs(a-b)<1e-6,a+' vs. '+b);
const usage=items=>[...estimate(items).values()];
const q=(a,b,c)=>usage([span(a,b,c)])[0].kwh;
close(q('2026-12-10T13:00','2026-12-10T14:00',33),.33/.5224);
close(q('2026-12-10T23:00','2026-12-11T01:00',2535),100);
close(q('2026-07-01T00:00','2026-07-01T03:00',1750),100);
close(q('2026-07-01T06:00','2026-07-01T08:00',3487),100);
close(q('2026-12-01T10:00','2026-12-01T14:00',17272),300);
close(q('2026-07-01T10:00','2026-07-01T14:00',16072),300);
const carry=year=>usage([
  span(year+'-01-01T08:00',year+'-01-01T10:00',5224),
  span(year+'-02-01T08:00',year+'-02-01T10:00',13060)
])[1].kwh;
close(carry(2027),250);
assert(carry(2026)<250);
close(q('2026-10-31T23:00','2026-11-01T01:00',4285),200);
assert.equal(usage([span('2026-12-01T08:00','2026-12-01T10:00',null)]).length,0);
close(q('2026-12-01T08:00','2026-12-01T10:00',0),0);
console.log('PASS: monthly tiers, summer, off-peak, crossing seasons, 2027 rollover, zero and unknown');
