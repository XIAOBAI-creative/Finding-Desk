import os
import tempfile
from pathlib import Path

from ..domain.schema import DIGEST, MAX, check_digest, missing


class Files:
    def __init__(self, root):
        self.folder = Path(root) / "incoming"
        self.folder.mkdir(parents=True, exist_ok=True)

    def path(self, iid):
        return self.folder / (check_digest(iid) + ".json")

    def put(self, iid, raw):
        dest = self.path(iid)
        fd, tmp = tempfile.mkstemp(dir=self.folder)
        try:
            with os.fdopen(fd, "wb") as handle:
                handle.write(raw)
                handle.flush()
                os.fsync(handle.fileno())
            try:
                os.link(tmp, dest)  # atomic, fails if the destination already exists
            except FileExistsError:
                return False
            return True
        finally:
            os.unlink(tmp)

    def exists(self, iid):
        path = self.path(iid)
        return path.is_file() and not path.is_symlink()

    def read(self, iid):
        if not self.exists(iid):
            raise missing()
        with self.path(iid).open("rb") as handle:
            return handle.read(MAX + 1)

    def pending_candidates(self):
        for p in self.folder.glob("*.json"):
            if DIGEST.fullmatch(p.stem) and self.exists(p.stem):
                yield p.stem
