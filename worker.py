"""A single collection attempt, including optional sign-in, then release Edge and Python."""
import sys
from threading import Event, Thread
from common import messages, send
from portal import collect, LoginRequired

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
            value=collect(stop=stop.is_set)
        except LoginRequired:
            if '--prompt' not in sys.argv or stop.is_set():
                send(message='登录过期，请开启登录弹窗再刷新')
                return
            send(waiting=True)
            value=collect(visible=True,stop=stop.is_set)
        send(message='刷新成功',value=value)
    except InterruptedError:send(message='已停止')
    except TimeoutError:send(message='读取超时，未写入')
    except (KeyError,TypeError,ValueError):send(message='返回格式异常，未写入')
    except Exception:send(message='未获取余额，请检查网络或登录')

if __name__=='__main__':run()
