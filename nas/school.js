'use strict';
window.mountSchool=function mountSchool(replace,onReturn,onRetry,fresh=false){
const note=document.getElementById('schoolStatus'),retry=document.getElementById('retry');
const screenBox=document.getElementById('schoolScreen');
let session=null,rfb=null,timer,finished=false,connected=false;
const started=Date.now();
async function timedFetch(path,options){
  const controller=new AbortController();
  const timeout=setTimeout(()=>controller.abort(),10000);
  try{return await fetch(path,{...options,signal:controller.signal})}
  finally{clearTimeout(timeout)}
}
async function request(path,d,keepalive=false){
  const r=await timedFetch(path,{method:'POST',headers:{'Content-Type':'application/json','X-Elec':'1'},
    body:JSON.stringify(d),keepalive});
  const object=await r.json();
  if(!r.ok)throw Error(object.error||'请求失败，请重试。');
  return object;
}
function cancel(){
  window.removeEventListener('pagehide',cancel);
  if(finished)return;
  finished=true;clearTimeout(timer);
  const closing=session?request('/signin/cancel',{id:session.id},true).catch(()=>{}):null;
  if(rfb)rfb.disconnect();
  return closing;
}
async function back(){
  await Promise.race([cancel(),new Promise(r=>setTimeout(r,1200))]);
  if(onReturn){onReturn();return}
  if(window.opener&&!window.opener.closed){
    window.opener.postMessage('school-updated',location.origin);
    window.close();
  }else location.replace('/?returned=1');
}
function fail(msg){
  if(finished)return;
  cancel();note.textContent=msg;retry.hidden=false;
  screenBox.hidden=true;
}
retry.onclick=()=>{cancel();if(onRetry)onRetry();else location.replace('/school?retry=1')};
document.getElementById('return').onclick=back;
window.addEventListener('pagehide',cancel);

// noVNC accepts an ordered byte channel. Keep one request in flight at a time.
class DisplayChannel {
  constructor(id){
    Object.assign(this,{id,readyState:0,protocol:'',binaryType:'arraybuffer',onopen:null,
      onmessage:null,onclose:null,onerror:null,queue:[],sequence:0});
    setTimeout(()=>this.pump(),0);
  }
  send(data){this.queue.push(new Uint8Array(data).slice())}
  close(){this.readyState=3;this.queue=[]}
  async pump(){
    if(this.readyState===3)return;
    this.readyState=1;
    this.onopen?.();
    try{
      while(this.readyState===1&&!finished){
        const body=new Blob(this.queue,{type:'application/octet-stream'});
        this.queue=[];
        const response=await timedFetch('/signin/display',{method:'POST',headers:{
          'X-Elec':'1','X-Session':this.id,'X-Sequence':String(this.sequence++)
        },body,cache:'no-store'});
        if(!response.ok)throw Error('display closed');
        const data=await response.arrayBuffer();
        if(data.byteLength&&this.readyState===1)this.onmessage?.({data});
      }
    }catch{
      if(this.readyState!==3){this.close();this.onclose?.({code:1006})}
    }
  }
}
let disconnected=0;
async function watch(){
  try{
    const state=await request('/signin/state',{id:session.id});
    if(finished)return;
    if(state.finished){
      if(state.success){note.textContent='登录成功，正在返回看板…';back();return}
      fail('未完成登录，请查看采集日志或点击“重试”。');return;
    }
    if(state.ready&&!rfb){
      note.textContent='正在连接学校浏览器…';
      const {default:RFB}=await import('/novnc/core/rfb.js');
      if(finished)return;
      rfb=new RFB(screenBox,new DisplayChannel(session.id),{credentials:{password:session.code}});
      rfb.scaleViewport=true;
      rfb.addEventListener('connect',()=>{
        connected=true;
        note.textContent='请在下方核对学校认证域名后登录。认证成功会自动返回。';
      });
      rfb.addEventListener('disconnect',()=>{if(finished)return;disconnected=Date.now();note.textContent='正在检查登录结果…'});
    }
    if(disconnected&&Date.now()-disconnected>4000){fail('画面连接中断，请重试。');return}
    if(!connected&&Date.now()-started>35000){fail('学校浏览器启动超时，请重试。');return}
    timer=setTimeout(watch,connected?1800:650);
  }catch(e){console.error('Display initialization',e.name);fail('无法打开认证画面，请重试或返回看板。')}
}
async function start(){
  while(!finished){
    const info=await request('/signin',{replace,fresh});
    if(info.wait){
      if(Date.now()-started>25000){fail('上次任务仍在退出，请稍后重试。');return}
      note.textContent='正在结束上一次登录…';
      await new Promise(r=>setTimeout(r,500));continue;
    }
    if(info.done){back();return}
    session=info;
    if(finished)request('/signin/cancel',{id:session.id},true).catch(()=>{});
    else watch();
    return;
  }
}
start().catch(e=>fail(e.message));
return back;
};
if(document.body.id==='schoolPage'){
  const replace=location.search==='?retry=1';
  if(replace)history.replaceState(null,'','/school');
  if(window.opener)window.opener.postMessage('school-ready',location.origin);
  window.mountSchool(replace);
}
