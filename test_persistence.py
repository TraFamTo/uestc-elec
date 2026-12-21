"""Regression test. Test data live only in a temporary project, never in the real ledger."""
from pathlib import Path
import sys, tempfile, shutil, subprocess, os

def child(phase):
    from dashboard import application, Dashboard, QTimer
    from PySide6.QtCore import QEventLoop
    app=application()
    app.setApplicationName("UestcElecLedgerRegression")
    def wait(ms):
        loop=QEventLoop()
        QTimer.singleShot(ms,loop.quit)
        loop.exec()
    ui=Dashboard(app)
    ui.win.show()
    def js(expr):
        out=[]
        ui.win.page().runJavaScript(expr,out.append)
        for _ in range(200):
            wait(10)
            if out:return out[0]
        raise AssertionError("no renderer response")
    def expect(expr):
        for _ in range(70):
            if js(expr):return
            wait(30)
        raise AssertionError(phase+' '+expr+' '+str(js("$('error').textContent")))
    expect("!!document.querySelector('#settings:not([hidden])') && !!document.querySelector('#rows tr')")
    js("$('range').value='0';render()")
    if phase=='confirm':
        expect("!!document.querySelector('#rows .review')")
        js("$('rows').querySelector('.review').click();$('form').requestSubmit()")
        expect("!$('modal').open && !$('rows').querySelector('.review') && mine.length===1")
    elif phase=='discard':
        expect("mine.length===1 && mine[0].n===200 && data().intervals[0].cost===100")
        js("window.confirm=()=>true;document.querySelector('#rows .payment button:last-child').click()")
        expect("!writing && mine.length===0 && !!document.querySelector('#rows .review')")
        js("markRejected('test-dismissal',true)")
        expect("!writing && dismissed.has('test-dismissal')")
    elif phase=='check-delete':
        expect("mine.length===0 && dismissed.has('test-dismissal') && !!document.querySelector('#rows .review')")
        js("markRejected('test-dismissal',false)")
        expect("!writing && !dismissed.size")
        from unittest.mock import patch
        with patch('manual.os.replace',side_effect=PermissionError):
            js("document.querySelector('#rows .review').click();$('form').requestSubmit()")
            expect("!writing && $('modal').open && $('error').textContent.length>0 && mine.length===0")
        import manual
        assert manual.load(ui.manual_path)==dict(rows=[],dismissed=[])
    else:
        expect("!$('rows').querySelector('.review') && mine.length===1 && mine[0].n===100")
        expect("document.querySelectorAll('#rows .payment').length===1 && data().intervals[0].cost===0")
        if phase=='edit':
            js("openForm(mine[0]);$('value').value='2';$('form').requestSubmit()")
            expect("!$('modal').open && mine.length===1 && mine[0].n===200")
    print('PASS',phase,flush=True)
    QTimer.singleShot(0,ui.win.close)
    QTimer.singleShot(3000,app.quit)
    app.exec()

if __name__=='__main__':
    if len(sys.argv)>1:
        if os.environ.get('ELEC_TEST_DIR')!=str(Path(__file__).resolve().parent):
            raise SystemExit('Use python test_persistence.py without arguments')
        child(sys.argv[1])
    else:
        root=Path(__file__).resolve().parent
        with tempfile.TemporaryDirectory(prefix='elec-regression-') as d:
            work=Path(d)
            (work/'nas').mkdir()
            shutil.copyfile(root/'nas'/'signin.js',work/'nas'/'signin.js')
            for f in ['dashboard.py','common.py','tray_icon.py','index.html','style.css','app.js','quote_ui.js','weather_ui.js','ledger.js','tariff.js','test_persistence.py','manual.py']:
                if (root/f).exists():shutil.copyfile(root/f,work/f)
            (work/'history.js').write_text('window.elecHistory=[{"kind":"balance","time":"2026-11-02T08:00","n":2500},{"kind":"balance","time":"2026-11-02T09:00","n":2600}];',encoding='utf8')
            (work/'state.js').write_text('window.elecState=null;',encoding='utf8')
            for phase in ['confirm','reopen','edit','discard','check-delete']:
                proc=subprocess.run([sys.executable,'-X','utf8','test_persistence.py',phase],cwd=work,
                    env={**os.environ,'ELEC_TEST_DIR':str(work.resolve()),'QT_QPA_PLATFORM':'offscreen','QTWEBENGINE_CHROMIUM_FLAGS':'--disable-gpu'},
                    capture_output=True,timeout=25)
                if proc.returncode:
                    print(proc.stderr.decode('utf8','replace')[-800:])
                    raise SystemExit(1)
                print('PASS',phase)
