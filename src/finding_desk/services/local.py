from pathlib import Path
from queue import Queue
from threading import Thread

from ..adapters.filesystem import Files
from ..adapters.sqlite import SQLite
from ..domain.schema import utc
from .desk import LOG, Desk


class Local(Desk):
    def __init__(self, root, clock=utc):
        self.queue = Queue()
        super().__init__(SQLite(Path(root) / "records.sqlite3"), Files(root), clock, self.queue.put)

    def start(self):
        self.worker = Thread(target=self._consume, daemon=True)
        self.worker.start()
        for iid in self.files.pending_candidates():
            if not self.store.receipt(iid):
                self.queue.put(iid)

    def _consume(self):
        while True:
            iid = self.queue.get()
            try:
                if iid is None:
                    return
                self.process(iid)
            except Exception:
                LOG.error('{"action":"process","import_id":"%s","code":"REPLAY_REQUIRED"}', iid)
            finally:
                self.queue.task_done()

    def close(self):
        self.queue.put(None)
        self.worker.join()
