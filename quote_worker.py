"""One private request from the desktop tray. Only a filtered result crosses back."""
import hashlib
import re
import time
from common import now, messages, send, ROOT
from quote_api import devices, Device, Problem
from quote_card import SAMPLE, battery_label, card
from quote_store import Store, defaults
from quote_schedule import EVENTS

def tag(value):
    return hashlib.sha256(value.encode()).hexdigest() if value else ''

def minute(value,maximum=720):
    if type(value)!=int or not 1<=value<=maximum:
        raise Problem('请填写范围内的整数分钟。')
    return value

def read_intervals(client):
    settings=client.call('settings')
    intervals=settings.get('settings',settings)['interval']
    return {k:minute(intervals[k+'Ms']//60000) for k in ('battery','power')}

def snapshot(config):
    return dict(enabled=config['enabled'], saved=bool(config['key']), device=tag(config['device']),
                task=tag(config['task']), auto=config['auto'],
                tested=config['tested'], limited=config['limited'])

def execute(cmd,store,folder=ROOT):
    op=cmd['op']
    out=dict(info='',ok=False)
    cfg=defaults()
    def commit(**changes):
        updated={**cfg,**changes}
        store.save(updated)
        cfg.update(changes)
    def run():
        if op=='clear':
            store.clear()
            out.update(reset=True,auth='未设置')
            return '已清除本机密钥及绑定，设备上的卡片保留。'
        cfg.update(store.read())
        if op=='connect':
            token=cmd.get('token','').strip()
            if token and not re.fullmatch(r'[!-~]{12,1024}',token):
                raise Problem('密钥格式不正确，请只填写 Key。')
            if token and cfg['key']!=token:
                commit(**{**defaults(),'key':token,'enabled':True})
                out.update(reset=True)
            elif cfg['key']:
                commit(enabled=True)
            else:raise Problem('请先输入 API 密钥。')
        if op=='off':
            commit(enabled=False,auto=False)
            out.update(reset=True)
            return '已停止连接和上传，保留加密密钥。'
        if not cfg['enabled']:
            return '密钥已加密保存。' if cfg['key'] else '尚未连接。'
        if op=='plan':
            auto=cmd['auto'] is True
            if auto and not (cfg['tested'] and cfg['task'] and cfg['device']):
                raise Problem('请先发送测试图并确认显示正常。')
            commit(auto=auto)
            return '定时采集和手动刷新成功后都会立即上传。' if auto else '自动上传已关闭。'
        if op in EVENTS and not cfg['auto']:
            return '自动上传已关闭。'
        if cfg['limited']>time.time():
            out['auth']='暂时无法验证'
            raise Problem('Dot 限流中，稍后再试。',429)
        out.update(auth='暂时无法验证',checked=now())
        ids=devices(cfg['key'])
        out.update(auth='有效',devices=[dict(id=tag(i),title='Quote/0 · '+i[-4:]) for i in ids],
                   level='--',low=False,read=None)
        if op not in EVENTS and op not in ('send','test'):
            out.update(power=None,battery=None)
        if op!='interval':out.update(cards=[])
        if op=='device':
            chosen=next((i for i in ids if tag(i)==cmd.get('id')),None)
            if not chosen:raise Problem('请选择列表中的设备。')
            if chosen!=cfg['device']:
                commit(device=chosen,task='',tested=False,auto=False)
                out['resetTarget']=True
        elif not cfg['device'] and len(ids)==1:
            commit(device=ids[0])
        if cfg['device'] not in ids:
            if cfg['auto']:commit(auto=False)
            raise Problem('未找到已绑定的设备，请重新选择。' if cfg['device'] else
                          '请选择一台设备。' if ids else '账号下未找到 Quote/0。')
        client=Device(cfg['key'],cfg['device'])
        try:
            status=client.call('status')['status']
            out.update(level=battery_label(status.get('battery')),read=now(),
                       low=status.get('current')=='电量过低')
        except Problem as e:
            if e.code in (401,403,429):raise
        except (KeyError,TypeError,AttributeError):pass
        if op=='interval':
            current=read_intervals(client)
            if current!=cmd.get('before'):
                out.update(current)
                raise Problem('设备间隔已变化，请核对后重试。')
            change={k+'Ms':minute(cmd[k])*60000 for k in current if current[k]!=cmd[k]}
            if change:client.call('settings',{'interval':change})
            out.update(read_intervals(client))
            if any(out[k]!=cmd[k] for k in current):
                raise Problem('设备间隔尚未确认，请刷新核对。')
            return '设备间隔已保存并读回，休眠设备将在唤醒后应用。'
        uploading=op in EVENTS or op in ('test','send')
        if not uploading:
            try:out.update(read_intervals(client))
            except Problem as e:
                if e.code in (401,403,429):raise
            except (KeyError,ValueError,TypeError):pass
        revision,items=client.cards()
        if op=='create':
            task=client.create(revision)
            commit(task=task,tested=False,auto=False)
            out['resetTarget']=True
            _,items=client.cards()
        tasks=[i['taskKey'] for i in items]
        out['cards']=[dict(id=tag(t),title='图片卡 '+str(n)+' · '+t[-4:]) for n,t in enumerate(tasks,1)]
        if op=='bind':
            chosen=next((i for i in tasks if tag(i)==cmd.get('id')),None)
            if not chosen:raise Problem('请重新读取并选定图片卡。')
            if cfg['task']!=chosen:
                commit(task=chosen,tested=False,auto=False)
                out['resetTarget']=True
        if cfg['task'] not in tasks:
            if cfg['task']:commit(task='',auto=False,tested=False)
            raise Problem('请选择并绑定一张循环图片卡。' if tasks else '请先创建专用循环图片卡。')
        if not uploading:
            return '连接正常，已绑定图片卡。'
        if op=='send' and not cfg['tested']:raise Problem('请先发送模拟测试图。')
        expired=op=='expired' or (op=='retry' and cmd.get('expired'))
        if expired:data=dict(date=now()[5:].replace('T',' '))
        elif op=='test':data=SAMPLE
        else:
            from rand0 import summary
            try:data=summary(folder)
            except Exception:raise Problem('没有可用的余额记录，请先刷新余额。') from None
            if cmd.get("temperature"):data["temperature"]=cmd["temperature"]
        image=card(data,out['level'],op=='test',expired)
        client.display(cfg['task'],image,immediate=True)
        out['uploaded']=now()
        if op=='test' and not cfg['tested']:commit(tested=True)
        label='模拟图' if op=='test' else '登录提醒' if expired else '电费图'
        return label+'已提交云端，已请求换屏。'
    try:
        out['info']=run()
        out['ok']=True
    except Problem as e:
        if e.code==401:out.update(auth='无效',checked=now())
        if e.code==429 and e.retry:
            until=time.time()+max(2,e.retry)
            try:commit(limited=until)
            except Exception:pass
            out['delay']=max(2,e.retry)
        if e.code in (None,429) or e.code>=500:
            out['retry']=True
        out['info']=str(e)
    except Exception:
        out['info']='操作失败，请检查加密存储、依赖和设备响应。'
    out.update(snapshot(cfg))
    return out

if __name__=='__main__':
    send(**execute(next(messages()),Store()))
