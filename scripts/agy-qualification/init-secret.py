"""Initialize exactly one fresh bind-mountable qualification secret volume."""

import os
from pathlib import Path

directory = Path("/run/secrets")
for name, content in (
    ("qualification-unlock", os.urandom(32).hex().encode()),
    ("qualification-canary", b"synthetic boundary canary\n"),
):
    fd = os.open(directory / name, os.O_WRONLY | os.O_CREAT | os.O_EXCL, 0o400)
    with os.fdopen(fd, "wb") as stream:
        os.fchown(stream.fileno(), 10002, 10002)
        stream.write(content)
