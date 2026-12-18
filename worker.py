"""A single collection attempt, including optional sign-in, then release Edge and Python."""
import sys
from threading import Event, Thread
from common import messages, send
from portal import collect, LoginRequired, QueryError, failure

def run():
    stop=Event()
    def listen():
        try:
            for cmd in messages():
                if cmd.get('action')=='stop':break
        finally:stop.set()
    Thread(target=listen,daemon=True).start()
    try:
        try:
            if '--fresh' in sys.argv:
                value=collect(visible=True,fresh=True,stop=stop.is_set)
            else:
                value=collect(stop=stop.is_set,on_sso=lambda:send(renewing=True))
        except LoginRequired:
            if '--prompt' not in sys.argv or stop.is_set():
                send(message='登录过期，请开启登录弹窗再刷新',expired=True)
                return
            send(waiting=True)
            value=collect(visible=True,stop=stop.is_set)
        send(message='刷新成功',value=value)
    except InterruptedError:send(message='登录已取消，可重新登录',cancelled=True)
    except QueryError as e:send(message=failure(e))
    except OSError:send(message='无法访问学校浏览器配置')
    except (KeyError,TypeError,ValueError):send(message='返回格式异常，未写入')
    except Exception as e:
        if stop.is_set() or type(e).__name__=='TargetClosedError':send(message='登录已取消，可重新登录',cancelled=True)
        else:send(message='采集浏览器'+failure(e))

if __name__=='__main__':run()
