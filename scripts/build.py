"""Build two Linux x86_64 Lambda zips entirely from pinned, prefetched wheels."""

import hashlib
import shutil
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path

root = Path(__file__).resolve().parents[1]
dist = root / "dist"
dist.mkdir(exist_ok=True)
wheelhouse = root / "wheelhouse"
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    subprocess.run(
        [
            sys.executable,
            "-m",
            "pip",
            "install",
            "--disable-pip-version-check",
            "--no-index",
            "--find-links",
            str(wheelhouse),
            "--only-binary=:all:",
            "--no-compile",
            "--no-deps",
            "--platform",
            "manylinux2014_x86_64",
            "--implementation",
            "cp",
            "--python-version",
            "3.13",
            "--abi",
            "cp313",
            "--target",
            str(work),
            "-r",
            str(root / "requirements-lambda.lock"),
        ],
        check=True,
    )
    shutil.copytree(
        root / "src" / "finding_desk",
        work / "finding_desk",
        ignore=shutil.ignore_patterns(
            "__pycache__", "web", "cli.py", "local.py", "filesystem.py", "sqlite.py"
        ),
    )
    for role in ("api", "import"):
        other = "api" if role == "import" else "import"
        dest = dist / (role + ".zip")
        with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
            for file in sorted(work.rglob("*")):
                if not file.is_file() or file.name == other + "_lambda.py" or file.suffix == ".pyc":
                    continue
                info = zipfile.ZipInfo(file.relative_to(work).as_posix(), (2026, 1, 1, 0, 0, 0))
                info.external_attr = 0o100644 << 16
                info.create_system = 3
                z.writestr(info, file.read_bytes(), compress_type=zipfile.ZIP_DEFLATED)
        with zipfile.ZipFile(dest) as z:
            assert z.testzip() is None
            assert "finding_desk/handlers/" + role + "_lambda.py" in z.namelist()
            assert any(
                "cp313" in s or "cpython-313" in s for s in z.namelist() if s.endswith(".so")
            )
            assert sum(i.file_size for i in z.infolist()) < 250 * 1024 * 1024
        print(dest.name, dest.stat().st_size, hashlib.sha256(dest.read_bytes()).hexdigest())
