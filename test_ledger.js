'use strict';
const assert=require('node:assert/strict');
const {analyse,summary,forecast,local,day,row}=require('./ledger.js');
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
let s=summary(a.intervals);
assert.equal(s.skipped,1);
assert.equal(s.spent,34);
assert.equal(s.days*24,2);
s=forecast(a.intervals,basic.at(-1));
assert.equal(s.hours,2);
assert.equal(Math.round(s.avg),408);
assert.equal(s.left,basic.at(-1).n/s.avg);
const credits=[row('credit',local(Date.parse(it.start+'+08:00')+300000),30),row('credit',it.time,20)];
a=analyse([...basic,...credits]);
assert.equal(a.intervals[1].cost,17);
assert.equal(a.intervals[1].candidate,0);
assert.equal(summary(a.intervals).spent,51);
s=forecast(a.intervals,basic.at(-1),credits);
assert.equal(s.extra,0);
assert.equal(s.left,basic.at(-1).n/s.avg);
assert.equal(forecast(a.intervals.slice(0,1),basic[1],credits,Date.UTC(2026,9,2)).extra,5000);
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
const predict=costs=>{
  const rows=series(costs);
  return forecast(analyse(rows).intervals,rows.at(-1));
};
const repeated=(hours,n)=>Array(hours).fill(n);
const week=(normal,recent)=>[...repeated(144,normal),...repeated(24,recent)];
assert.equal(predict([]).avg,null);
assert.equal(predict([0,0]).left,null);
assert.equal(predict([30,0]).avg,360);
assert.equal(predict([30,0]).sparse,true);
close(predict([...repeated(12,20),...repeated(24,30)]).avg,24*(12.5*20+40*30)/52.5);
const ordinary=[1,2,3,4,5,6,7].flatMap(n=>repeated(24,20+n));
const normal=predict([1000,...ordinary]);
assert.equal(normal.hours,168);
assert.equal(normal.shift,0);
close(normal.avg,24*(21*3+22*4+23*5+24*8+25*15+26*25+27*40)/100);
const heating=week(20,60);
assert.equal(predict(heating).shift,1);
close(predict(heating).avg,24*(.7*60+.3*20));
assert.equal(predict(week(60,10)).shift,-1);
assert.equal(predict(week(0,20)).shift,1);
assert.equal(predict(week(20,0)).shift,-1);
for(const rate of [10,30])assert.equal(predict(week(20,rate)).shift,0);
assert.equal(predict([...repeated(156,20),...repeated(12,80)]).shift,0);
assert.equal(predict(heating.slice(-71)).shift,0);
assert.equal(predict([...heating.slice(0,-1),-100]).shift,0);
const at=h=>local(Date.UTC(2026,9,10)+h*day/24);
const last={time:at(0),n:6500};
const spike=[span(at(-168),at(-24),1440),span(at(-24),at(-13),110),
  span(at(-13),at(-11),300),span(at(-11),at(0),110)];
assert.equal(forecast(spike,last).shift,0);
const sustained=[spike[0],span(at(-24),at(-13),330),span(at(-13),at(-11),60),span(at(-11),at(0),330)];
assert.equal(forecast(sustained,last).shift,1);
const gap=[span(at(-180),at(-12),1680),span(at(-12),at(0),240)];
const split=forecast(gap,last);
assert.equal(split.hours,168);
close(split.avg,24*(10*.8+20*.2));
assert.equal(forecast([span(at(-168),at(-24),1440),span(at(-24),at(0),2400)],last).shift,0);
const screen=require('./rand0.js')({rows:series(heating),book:{rows:[],dismissed:[]}});
assert.equal(screen.daily,'11.52 元');
assert.equal(screen.shift,1);
assert.equal(screen.sparse,false);
assert.equal(screen.remaining,'39天16小时');
console.log('PASS: seven-day weights, partial coverage, gaps, shift guards, heating, holidays and RAND 0');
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
