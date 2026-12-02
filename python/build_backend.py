"""Build the pure-Python SDK from this folder alone, with no package index. Adapted from aSecret's python/build_backend.py."""

import base64
import csv
import hashlib
import io
import json
import os
import re
import tempfile
from pathlib import Path
from zipfile import ZIP_STORED, ZipFile, ZipInfo

import tomllib

PROJECT = Path(__file__).resolve().parent


def build_wheel(wheel_directory, config_settings=None, metadata_directory=None):
    version = tomllib.loads((PROJECT / "pyproject.toml").read_text("utf-8"))["project"]["version"]
    if not re.fullmatch(r"\d+\.\d+\.\d+", version):
        raise ValueError("Expected a numeric aSecret release version")
    dist = f"asecret_sdk-{version}.dist-info"
    name = f"asecret_sdk-{version}-py3-none-any.whl"
    files = {}
    for module in ("__init__.py", "_wire.py", "_authorization.py", "_loopback.py", "types.py", "py.typed"):
        files["asecret_sdk/" + module] = (PROJECT / "asecret_sdk" / module).read_bytes()
    meta = (
        "Metadata-Version: 2.4\nName: asecret-sdk\nVersion: "
        + version
        + "\nSummary: Private storage for AI agents: connect a Python agent to aSecret"
        "\nAuthor-email: \"aSecret, part of aGroup\" <contact@asecret.sh>"
        "\nProject-URL: Homepage, https://asecret.sh"
        "\nProject-URL: Source, https://github.com/asecret-org/clients"
        "\nRequires-Python: >=3.10\nLicense-Expression: MIT"
        "\nLicense-File: LICENSE\nDescription-Content-Type: text/markdown\n\n"
        + (PROJECT / "README.md").read_text("utf-8")
    )
    files[dist + "/METADATA"] = meta.encode()
    files[dist + "/licenses/LICENSE"] = (PROJECT / "LICENSE").read_bytes()
    files[dist + "/WHEEL"] = (
        b"Wheel-Version: 1.0\nGenerator: aSecret\nRoot-Is-Purelib: true\nTag: py3-none-any\n"
    )
    record = io.StringIO(newline="")
    rows = csv.writer(record, lineterminator="\n")
    for path, data in sorted(files.items()):
        digest = base64.urlsafe_b64encode(hashlib.sha256(data).digest()).rstrip(b"=").decode("ascii")
        rows.writerow((path, "sha256=" + digest, len(data)))
    rows.writerow((dist + "/RECORD", "", ""))
    files[dist + "/RECORD"] = record.getvalue().encode()
    out = Path(wheel_directory)
    out.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=out, delete=False) as tmp:
        stage = Path(tmp.name)
    try:
        with ZipFile(stage, "w") as archive:
            for path, data in files.items():
                entry = ZipInfo(path, (2026, 11, 21, 0, 0, 0))
                entry.create_system = 3
                entry.external_attr = 0o100644 << 16
                entry.compress_type = ZIP_STORED
                archive.writestr(entry, data)
        stage.chmod(0o644)
        os.replace(stage, out / name)
    finally:
        stage.unlink(missing_ok=True)
    return name


if __name__ == "__main__":
    print(build_wheel(PROJECT / "dist"))
