"""Extract each built function to an isolated temporary directory on Linux x86_64."""

import subprocess
import sys
import tempfile
from pathlib import Path
from zipfile import ZipFile

root = Path(__file__).resolve().parents[1]
for role in ("api", "import"):
    with tempfile.TemporaryDirectory() as work:
        with ZipFile(root / "dist" / (role + ".zip")) as z:
            assert z.testzip() is None
            z.extractall(work)
        code = """
import importlib,sys,os
def audit(name,args):
    if name in ('socket.connect','socket.getaddrinfo'): raise AssertionError('No network allowed')
sys.addaudithook(audit)
sys.path.insert(0,os.getcwd())
module=importlib.import_module('finding_desk.handlers.'+sys.argv[1]+'_lambda')
from finding_desk.domain.schema import parse
assert len(parse(open(sys.argv[2],'rb').read(),'2026-12-10T00:00:00Z').findings)==4
if sys.argv[1]=='api':
    assert module.handler({},None)['statusCode']==403
else:
    assert module.handler({'Event':'s3:TestEvent'},None)=={'processed':0}
print('PASS',sys.argv[1],'isolated handler import, report parser and safe event')
"""
        subprocess.run(
            [sys.executable, "-I", "-S", "-c", code, role, str(root / "tests/fixtures/A.json")],
            cwd=work,
            check=True,
        )
