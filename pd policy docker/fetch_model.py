"""Download and verify the host checkpoint before building the policy image."""

import hashlib
import json
from pathlib import Path
import tempfile
from urllib.request import urlopen


def verify(path, source):
    if path.stat().st_size != source["bytes"]:
        raise ValueError(f"Unexpected size for {path.name}")
    with path.open("rb") as stream:
        if hashlib.file_digest(stream, "sha256").hexdigest() != source["sha256"]:
            raise ValueError(f"SHA-256 mismatch for {path.name}")


def main():
    root = Path(__file__).resolve().parent
    sources = json.loads((root / "model-sources.json").read_text())
    model = root / "model"
    model.mkdir(exist_ok=True)
    for source in sources:
        target = model / Path(source["path"]).name
        if not target.exists():
            with tempfile.TemporaryDirectory(dir=model) as temporary:
                pending = Path(temporary) / target.name
                with urlopen(source["url"], timeout=120) as response, pending.open("wb") as stream:
                    while chunk := response.read(1024 * 1024):
                        stream.write(chunk)
                verify(pending, source)
                pending.replace(target)
        verify(target, source)
        print(f"Verified {target.name}")


if __name__ == "__main__":
    main()
