"""Common schedule and status for Qt and Docker. Call while holding the owner lock."""
import time
from datetime import datetime
from common import CN

ACTIONS={'connect','check','off','clear','device','bind','create','test','send','plan','interval'}
EVENTS={'scheduled':'定时采集','manual':'手动刷新','expired':'学校登录过期','recovered':'登录恢复','retry':'重试'}

class Schedule:
    def init_schedule(self):
        self.state=dict(enabled=False,saved=False,auto=False,auth='未设置')
        self.due=None
        self.pending=None
        self.expired=False
        self.retry_due=None

    def update_next(self):
        self.state['retryAt']=datetime.fromtimestamp(self.retry_due,CN).strftime('%m-%d %H:%M') if self.retry_due else ''

    def wake_command(self):
        # Idle health checks never upload old ledger entries.
        if self.retry_due and self.state.get('auto'):
            return dict(op='retry',expired=self.expired)
        return dict(op='check')

    def complete_action(self,result):
        if result.get('reset'):self.state.clear()
        if result.get('resetTarget'):self.state.pop('uploaded',None)
        if self.op in EVENTS:
            result['info']=EVENTS[self.op]+' · '+result['info']
        self.state.update(result,busy=False)
        if self.op=='connect' and self.state.get('auth')=='验证中':
            self.state['auth']='暂时无法验证'
        t=time.time()
        if not self.state.get('enabled'):
            self.due=self.pending=self.retry_due=None
        else:
            auto=self.state.get('auto')
            if not auto or self.op in EVENTS or self.op in ('plan','send'):
                self.retry_due=None
            limited=max(self.state.get('limited',0),t+result.get('delay',0))
            self.due=max(t+3600,limited)
            if auto and self.op in EVENTS and self.op!='retry' and result.get('retry'):
                self.retry_due=max(t+60,limited)
            if self.retry_due:self.retry_due=max(self.retry_due,limited)
        self.update_next()

    def collected(self,manual,expired=False):
        recovered=self.expired and not expired
        self.expired=expired
        if self.state.get('auto') or (self.state.get('busy') and self.op=='boot'):
            self.retry_due=None
            op='expired' if expired else 'recovered' if recovered else 'manual' if manual else 'scheduled'
            self.run(dict(op=op))
