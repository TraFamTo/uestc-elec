from dashboard import application, Dashboard, ROOT, QTimer
from PySide6.QtCore import QEventLoop
def wait(ms):
    loop=QEventLoop()
    QTimer.singleShot(ms,loop.quit)
    loop.exec()
app=application()
app.setApplicationName('UestcElecTest')
host=Dashboard(app,True)
host.show()
wait(1900)
page=host.win.page()
def js(text):
    results=[]
    page.runJavaScript(text,lambda v:results.append(v))
    for i in range(100):
        wait(30)
        if results:return results[0]
    raise AssertionError('timeout')
js("window.elecHistory=[50,49.5,49,48.5].map((v,i)=>row('balance',local(Date.now()-(3-i)*3600000),v));render()")
print(js("document.querySelector('#settings').hidden"))
assert js("!document.querySelector('#settings').hidden")
assert js("!!document.querySelector('#chart svg')")
def separate():
    assert js("""(()=>{
        const rect=n=>n.getBoundingClientRect();
        const labels=Array.from(document.querySelectorAll('#chart text'),rect);
        const marks=Array.from(document.querySelectorAll('#chart rect,#chart circle:not(#dot)'),rect);
        const overlap=(a,b)=>a.left<b.right&&a.right>b.left&&a.top<b.bottom&&a.bottom>b.top;
        return labels.length>0&&labels.every((a,i)=>!labels.slice(i+1).some(b=>overlap(a,b))&&!marks.some(b=>overlap(a,b)));
    })()""")
separate()

js("document.querySelector('[data-view=intervals]').click()")
wait(300)
separate()

host.win.resize(720,680)
wait(300)
separate()
js("document.querySelector('[data-view=balances]').click()")
wait(300)
separate()
host.win.resize(1100,800)
wait(300)
js("""$('mode').click();""")
assert js("document.querySelectorAll('#rows tr.recharge').length===1")
assert js("document.querySelector('#rows tr.recharge').innerText.includes('疑似充值')")
js("$('mode').click()")
js("$('settings').click();$('minutes').value=35;$('prefs').requestSubmit()")
wait(300)
assert host.config['minutes']==35
js("$('refresh').click()")
wait(600)
print(host.state)
assert host.state['message']=='测试刷新成功'
js("$('mode').click();$('range').value='7';render();document.querySelector('[data-view=intervals]').click()")
assert js("!!document.querySelector('#chart rect')")
js("""$('mode').click(); $('range').value='0';
localStorage.clear();mine=[];dismissed.clear();
window.elecHistory=[];
let v=50000;for(let i=0;i<=241;i++){
  window.elecHistory.push({kind:'balance',time:local(Date.now()-(241-i)*day/24),n:v});
  v-=i===240?20:120;
}render();""")
assert js("document.querySelector('#rows tr.recharge').innerText.includes('约 +1.00 元')")
js("$('rows').querySelector('.review').click()")
assert js("$('value').value==='1.00'")
js("$('form').requestSubmit()")
for _ in range(100):
    if js("!writing"):break
    wait(20)
assert js("!document.querySelector('#rows tr.recharge')&&$('rows').innerText.includes('充值（已确认）')")
assert js("$('hourly').textContent==='1.200'&&$('avg').textContent==='28.80'")
js("""localStorage.clear();mine=[];
const t0=Date.now()-6*3600000;
window.elecHistory=[0,1,6].map((v,i)=>row('balance',local(t0+v*3600000),[80,79,74][i]));
view='balances';render();""")
assert js("""(()=>{
    const xs=[...document.querySelectorAll('#chart circle:not(#dot)')].map(el=>Number(el.getAttribute('cx')));
    return xs.length===3 && Math.abs(6*(xs[1]-xs[0])-(xs[2]-xs[0]))<.01;
})()""")
assert js("$('hourly').textContent==='1.000'")
js("view='intervals';render()")
assert js("plotted.length===2 && plotted.at(-1).v===-5 && (stamp(plotted.at(-1).time)-stamp(plotted.at(-1).start))===5*3600000")
assert js("document.querySelectorAll('#chart rect').length===2")
js("$('range').value='0.25';window.elecHistory[0].time=local(Date.now()-10*3600000);window.elecHistory.splice(1,1);render()")
assert js("plotted.length===1&&plotted[0].v===-6&&$('hourly').textContent==='0.600'")
print('PASS: 5-hour gap, elapsed time, restart capture and range crossing')
# Uneven testing intervals followed by two hourly samples. All have the same rate.
js("""$('range').value='0';mine=[];view='balances';
window.elecHistory=[0,3,4,5,60,120,180].map(m=>row('balance',local(t0+m*60000),(8000-m)/100));
render();
window.hoverAt=f=>{
  const el=$('chart'),box=el.getBoundingClientRect();
  const dots=[...el.querySelectorAll('circle:not(#dot)')];
  const cx=d=>Number(d.getAttribute('cx'));
  const px=cx(dots[0])+(cx(dots.at(-1))-cx(dots[0]))*f;
  el.dispatchEvent(new PointerEvent('pointermove',{clientX:box.left+px,clientY:box.top+50}));
  return $('tooltip').textContent;
};""")
for width in (1100,720):
    host.win.resize(width,800)
    wait(260)
    separate()
    assert js("""(()=>{
      const xs=[...$('chart').querySelectorAll('circle:not(#dot)')].map(d=>Number(d.getAttribute('cx')));
      return xs.length===7&&Math.abs((xs[6]-xs[5])/(xs[1]-xs[0])-20)<.001&&
        Math.abs((xs[5]-xs[4])-(xs[6]-xs[5]))<.01;
    })()""")
    assert js("hoverAt(3/180).includes('间隔 3 分钟')&&$('tooltip').textContent.includes('0.600 元/小时')")
    assert js("hoverAt(2/3).includes(window.elecHistory[5].time.replace('T',' '))&&$('tooltip').textContent.includes('0.600 元/小时')")
    assert js("hoverAt(-.2).includes(window.elecHistory[0].time.replace('T',' '))")
    assert js("hoverAt(1.2).includes(window.elecHistory[6].time.replace('T',' '))")
host.win.resize(1100,800)
wait(260)
for tab in ('intervals','energy'):
    js("view='"+tab+"';render()")
    separate()
    assert js("""(()=>{
      const rects=[...$('chart').querySelectorAll('rect')];
      const xs=rects.map(d=>+d.getAttribute('x')+d.getAttribute('width')/2);
      return xs.length===6&&Math.abs((xs[5]-xs[4])/(xs[1]-xs[0])-60)<.001&&
        +rects[5].getAttribute('width')>+rects[1].getAttribute('width');
    })()""")
js("window.elecHistory=window.elecHistory.slice(0,1);view='balances';render()")
separate()
assert js("hoverAt(.5).includes('80.00 元')&&!$('chart').innerHTML.includes('NaN')")
print('PASS: minute/hour spacing, hover, local bar widths and single reading')
# Signed cash flow, same sampling time, charges during a zero-cost interval.
js("""$('range').value='0';
const ts=i=>local(t0+i*3600000);
window.elecHistory=[80,80,129.83,159.83,159.73].map((v,i)=>row('balance',ts(i),v));
mine=[row('credit',ts(1.5),50),row('credit',ts(3),30)];view='intervals';render();""")
wait(250)
separate()
assert js("document.querySelectorAll('#chart [data-kind=zero]').length===2")
assert js("document.querySelectorAll('#chart [data-kind=debit]').length===2")
assert js("document.querySelectorAll('#chart [data-kind=credit]').length===2")
assert js("document.querySelectorAll('#rows tr').length===5")
assert js("""(()=>{
  const rows=[...$('rows').rows], get=s=>rows.find(r=>r.cells[3].textContent===s);
  const pos=get('+50.00 元'), neg=get('-0.17 元');
  return pos&&neg&&pos.cells[0].innerText===neg.cells[0].innerText&&
    pos.cells[3].className==='paid'&&neg.cells[3].className==='debit'&&
    get('+30.00 元')&&!get('0.00 元')&&!get('-0.00 元')&&
    !rows.some(r=>r.cells[0].textContent===ts(1).replace('T',' '));
})()""")
assert js("Math.abs(+$('hourly').textContent-.0675)<.0006")
host.win.resize(1100,1020)
js("window.scrollTo(0,document.body.scrollHeight)")
wait(350)

js("$('withCredits').click()")
assert js("!document.querySelector('#chart [data-kind=credit]')&&plotted.length===4")
js("view='balances';render()")
assert js("plotted.length===5&&document.querySelectorAll('#chart circle:not(#dot)').length===5")
js("view='intervals';mine=[];window.elecHistory=window.elecHistory.slice(0,2);render()")
assert js("document.querySelector('#chart [data-kind=zero]')!==null&&!$('chart').innerHTML.includes('NaN')&&$('rows').rows.length===1")
print('PASS: signed amounts, same timestamps, zero table filter, both charts and weighted consumption')
assert js("$('hourly').textContent==='0.000'&&$('avg').textContent==='0.00'&&$('left').textContent==='—'")
js("""window.elecHistory=[row('balance','2026-12-10T13:00',80),row('balance','2026-12-10T13:15',79.75)];
view='energy';render();""")
wait(300)
assert js("$('avg').textContent==='24.00'&&$('hourly').textContent==='1.000'&&$('left').textContent==='3天8小时'")
assert js("$('period').textContent.includes('样本较少')&&$('energySummary').textContent.includes('0.479 度')")
assert js("!$('price')&&plotted.length===1&&Math.abs(plotted[0].v-0.25/0.5224)<1e-6")
separate()
print('PASS: 15-minute forecast, zero cost, tier conversion and small sample warning')
js("""window.elecHistory=Array.from({length:169},(_,i)=>({
  kind:'balance',time:local(Date.now()-(168-i)*day/24),
  n:50000-20*Math.min(144,i)-60*Math.max(0,i-144)
}));view='balances';render()""")
for span in ('0','0.25','30'):
    js("$('range').value='"+span+"';render()")
    assert js("$('avg').textContent==='11.52'&&$('hourly').textContent==='0.480'&&$('left').textContent==='39天16小时'")
    assert js("$('period').textContent.includes('上升')")
    assert js("plotted.length") == (6 if span=='0.25' else 169)
print('PASS: forecast remains independent of chart range')
js("view='energy';render()")
js("""openForm();$('value').value='62.35';window.savedView=window.saveView();$('modal').close();view='balances';render();restoreView(JSON.parse(window.savedView));render()""")
wait(300)
assert js("view==='energy'&&$('modal').open&&$('value').value==='62.35'")
js("$('modal').close()")
print("PASS: restore view and draft")
host.win.close()
assert not host.win.isVisible()
host.show()
assert host.win.isVisible()
host.win.close()
app.quit()
print('PASS')
