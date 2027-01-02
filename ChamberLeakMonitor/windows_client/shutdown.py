"""Cooperative shutdown. Only Tk's thread owns the UI and the audit DB."""
import asyncio
import logging
import threading
import time

log=logging.getLogger(__name__)


class AsyncWorker:
    _task=None

    def request_stop(self):
        self.stop.set()
        task=self._task
        if task is not None:
            try:task.get_loop().call_soon_threadsafe(task.cancel)
            except RuntimeError:pass  # loop already closed

    async def supervise(self,fn,*args):
        self._task=asyncio.current_task()
        try:
            if not self.stop.is_set():await fn(*args)
        except asyncio.CancelledError:
            if not self.stop.is_set():raise
        finally:
            self._task=None


class ExitSequence:
    def __init__(self,field,feed,local,invites,clock=time.monotonic):
        self.field,self.local,self.invites=field,local,invites
        self.clock=clock
        self.start=clock()
        self.workers={}
        self.issues=[]
        self.done=False
        self.draining=None
        self.stopped=None
        field.closing=True
        self.station=field.station
        if self.station:self.station.bench=False
        if feed:
            feed.stop.set()
            self.workers['카메라']=feed.worker
        if field.plug:self.workers['P110M']=field.plug.worker
        if self.station:self.workers['WSS']=self.station.worker

    def close_local(self):
        try:self.local.close()
        except Exception:
            log.exception('TLS cleanup')
            self.issues.append('TLS cleanup')

    def step(self):
        if self.done:return ''
        now=self.clock()
        field=self.field
        st=self.station
        if self.draining is None:
            field.collect_result()
            if field.pending:
                if now-self.start<11 and field.plug and field.plug.worker.is_alive():
                    return '진행 중인 전원 명령 결과 확인 중'
                field.disarm()
                field.complete(field.pending,'UNKNOWN')
                self.issues.append('전원 결과 미확인')
            if field.plug:
                field.disarm()
                field.plug.request_stop()
            self.draining=now
            self.offer_at=now
        if self.stopped is None:
            # A final status packet carries pending acknowledgements to the relay.
            flushing=st and st.connected and (st.result or st.pending or self.invites.busy)
            if flushing and now-self.draining<3:
                if now>=self.offer_at:
                    self.offer_at=now+.5
                    from .field_panel import EMPTY
                    st.offer(field.events.state,field.plug.snapshot() if field.plug else EMPTY,None)
                return '마지막 상태 및 제어 결과 전송 중'
            if st:
                if st.result or st.pending:self.issues.append('WSS 전송 미확인')
                st.request_stop()
            if self.local:
                worker=threading.Thread(target=self.close_local,daemon=True)
                self.workers['TLS']=worker
                worker.start()
            self.stopped=now
        waiting=[name for name,t in self.workers.items() if t and t.is_alive()]
        if self.invites.busy:waiting.append('등록·메일')
        if waiting and now-self.stopped<9:
            return '연결 정리 중 · '+', '.join(waiting)
        self.issues.extend(waiting)
        self.finish()
        return ''

    def abort(self):
        if self.done:return
        self.field.disarm()
        if self.field.plug:self.field.plug.request_stop()
        if self.station:self.station.request_stop()
        if self.local and 'TLS' not in self.workers:
            threading.Thread(target=self.close_local,daemon=True).start()
        self.finish()

    def finish(self):
        if self.done:return
        self.done=True
        try:
            with self.field.events.db:
                self.field.events.log('EXIT '+(', '.join(self.issues) or 'OK'))
        finally:
            self.field.shutdown()
