'use strict';
// Same controls as the desktop. The server owns the persistent ledger.
window.elecNAS=(()=>{
  let signal,revision,inFlight=false,epoch=0,timer;
  let quoteSignal,quoteTimer,quoteSeq=0,quoteState={};
  let weatherSignal,weatherTimer,weatherSeq=0,weatherState={},frameSeq=0,weatherWriting=false;
  function weatherUpdate(data){
    const {saved,warning,...state}=data;
    weatherState=state;
    weatherSignal?.(JSON.stringify(data));
    clearTimeout(weatherTimer);
    if(data.busy)weatherTimer=setTimeout(()=>weatherAction(),800);
  }
  async function weatherAction(raw){
    if(weatherWriting)return;
    const seq=++weatherSeq;
    weatherWriting=!!raw;
    clearTimeout(weatherTimer);
    try{
      const data=await api('/weather',raw?JSON.parse(raw):undefined);
      if(seq===weatherSeq)weatherUpdate(data);
    }catch(e){
      if(seq!==weatherSeq)return;
      weatherUpdate({...weatherState,busy:false,warning:e.message});
      if(raw)weatherTimer=setTimeout(()=>weatherAction(),1500);
    }finally{if(raw)weatherWriting=false}
  }
  async function weatherFrames(raw,done){
    const seq=++frameSeq;
    try{
      const frames=await api('/weather/frames',JSON.parse(raw));
      if(seq===frameSeq)done(JSON.stringify(frames));
    }catch(e){if(seq===frameSeq)alert('预览加载失败，请重新打开预览。')}
  }
  function quoteUpdate(data){
    quoteState=data;
    quoteSignal?.(JSON.stringify(data));
    clearTimeout(quoteTimer);
    if(data.busy)quoteTimer=setTimeout(()=>quoteAction(),700);
  }
  async function quoteAction(raw){
    const seq=++quoteSeq;
    clearTimeout(quoteTimer);
    try{
      const data=await api('/quote',raw?JSON.parse(raw):undefined);
      if(seq===quoteSeq)quoteUpdate(data);
    }catch(e){
      if(seq!==quoteSeq)return;
      quoteUpdate({...quoteState,busy:false,ok:false,info:'请求未确认，请重新验证连接。'});
      if(raw)quoteTimer=setTimeout(()=>quoteAction(),1500);
    }
  }
  async function api(path,data){
    const response=await fetch(path,data===undefined?{cache:'no-store'}:{
      method:'POST',headers:{'Content-Type':'application/json','X-Elec':'1'},body:JSON.stringify(data)
    });
    const payload=await response.json();
    if(!response.ok)throw Error(payload.error||'请求失败，请重新打开看板。');
    return payload;
  }
  function poll(ms){ clearTimeout(timer);timer=setTimeout(load,ms); }
  async function load(){
    if(document.hidden||inFlight||writing||$('modal').open||$('preferences').open||demo){
      poll(3000);return;
    }
    inFlight=true;
    const seq=epoch,q=quoteSeq,w=weatherSeq;
    let delay=30000;
    try{
      const d=await api('/snapshot');
      if(seq!==epoch||writing||$('modal').open||$('preferences').open||demo){delay=2000;return}
      if(revision===d.revision)delete d.book;
      revision=d.revision;
      window.accountSettings(d,api);
      window.schoolLogin(d,api);
      if(q===quoteSeq)quoteUpdate(d.quote);
      if(w===weatherSeq&&!weatherWriting)weatherUpdate(d.weather);
      signal(JSON.stringify(d));
      if(d.busy||d.auth)delay=d.busy?1200:5000;
    }catch(e){
      $('status').textContent='NAS 连接失败，请检查网络或重新登录';
      delay=8000;
    }finally{inFlight=false;poll(delay)}
  }
  async function action(path,d){
    epoch++;
    try{await api(path,d);poll(400)}
    catch(e){alert(e.message);poll(1500)}
  }
  window.addEventListener('elec-refetch',()=>poll(80));
  document.addEventListener('visibilitychange',()=>{if(!document.hidden)poll(100)});
  return {
    weatherChanged:{connect:f=>{weatherSignal=f}},
    weatherSnapshot:f=>f(JSON.stringify(weatherState)),
    weatherAction,weatherFrames,
    weatherTemplate:f=>api('/weather/template').then(v=>f(JSON.stringify(v))).catch(()=>{
      document.getElementById('weatherPanel').close();
      alert('无法打开气象设置，请重试。');
    }),
    quoteChanged:{connect:f=>{quoteSignal=f}},
    quoteSnapshot:f=>f(JSON.stringify(quoteState)),
    quoteAction,
    changed:{connect:f=>{signal=f}},
    snapshot:()=>{document.querySelector('#prompt').closest('label').hidden=true;load()},
    saveManual:(raw,done)=>{
      epoch++;
      api('/manual',{book:JSON.parse(raw),revision}).then(d=>{revision=d.revision;done('')},e=>done(e.message));
    },
    refresh:()=>action('/refresh',{}),
    configure:s=>action('/config',JSON.parse(s))
  };
})();
