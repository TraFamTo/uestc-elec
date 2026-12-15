'use strict';
// Run using the Node runtime already distributed with Playwright.
const fs=require('node:fs');
const Ledger=require('./ledger.js');
function stats({rows,book,asOf}){
  const {balances,intervals,credits}=Ledger.analyse(rows.concat(book.rows),new Set(book.dismissed));
  const last=balances.at(-1);
  if(!last)throw Error('no readings');
  const time=asOf??Date.now();
  const valid=intervals.filter(r=>Ledger.stamp(r.time)>=time-30*Ledger.day);
  const {avg,left,days}=Ledger.summary(valid,last,credits,time);
  const hours=left===null?null:Math.round(left*24);
  return {balance:(last.n/100).toFixed(2),date:last.time.slice(5).replace('T',' '),
    daily:avg===null?'暂无':(avg/100).toFixed(2)+' 元',
    remaining:hours===null?'暂无估算':Math.floor(hours/24)+'天'+hours%24+'小时',
    sparse:days<1||valid.filter(r=>r.cost!==null).length<3};
}
function send(ip,bytes){
  if(bytes.length!==5000)throw Error('wrong frame length');
  const socket=new WebSocket('ws://'+ip+'/display/bw');
  let finished=false;
  const done=ok=>{
    if(finished)return;
    finished=true;
    socket.close();
    setTimeout(()=>process.exit(ok?0:1),180);
  };
  setTimeout(()=>done(false),4500);
  socket.onerror=()=>done(false);
  socket.onclose=()=>done(false);
  socket.onmessage=e=>{
    try{if(JSON.parse(e.data).type!=='key')done(false)}catch{done(false)}
  };
  socket.onopen=()=>{
    socket.send(bytes);
    setTimeout(()=>done(socket.bufferedAmount===0),1000);
  };
}
if(require.main===module){
  const buf=fs.readFileSync(0);
  if(process.argv[2]==='stats')process.stdout.write(JSON.stringify(stats(JSON.parse(buf))));
  else if(process.argv[2]==='send')send(process.argv[3],buf);
}
module.exports=stats;
