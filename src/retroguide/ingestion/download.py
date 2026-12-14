"""Anonymous HTTPS access to public AWS S3 objects (no AWS credentials)."""
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen, Request
from urllib.error import URLError
import hashlib
import json
import logging
import tempfile
import time
from .sources import BUCKET, object_key, s3_uri, shard_name
from .io import sha256_file, write_json

LOG = logging.getLogger(__name__)


def download_shard(collection: str, index: int, root: Path, *, max_bytes: int = 1 << 30,
                   retries: int = 3, timeout: int = 60, opener=urlopen) -> Path:
    if max_bytes <= 0 or retries < 1 or timeout <= 0:
        raise ValueError("positive download limits required")
    name = shard_name(index)
    key = object_key(collection, name)
    dest = root / collection / "parquet" / name
    dest.parent.mkdir(parents=True, exist_ok=True)
    sidecar = dest.with_suffix(".parquet.source.json")
    uri = s3_uri(collection, name)
    if dest.exists() or sidecar.exists():
        if dest.is_file() and sidecar.is_file():
            meta = json.loads(sidecar.read_text())
            if (meta.get("source_uri") == uri and meta.get("bytes") == dest.stat().st_size
                    and dest.stat().st_size <= max_bytes and meta.get("sha256") == sha256_file(dest)):
                LOG.info("download_cache_hit", extra={"details": {"source_uri": uri}})
                return dest
        raise ValueError(f"existing unverified or corrupt cache: {dest}; remove both files to retry")
    url = f"https://{BUCKET}.s3.amazonaws.com/{key}"
    for attempt in range(1, retries + 1):
        temp = None
        try:
            with opener(Request(url, headers={"User-Agent": "RetroGuide/0.1"}), timeout=timeout) as response:
                declared = response.headers.get("Content-Length")
                if declared is not None and int(declared) > max_bytes:
                    raise ValueError("object exceeds configured byte limit")
                h = hashlib.sha256()
                size = 0
                with tempfile.NamedTemporaryFile(dir=dest.parent, delete=False) as out:
                    temp = Path(out.name)
                    while chunk := response.read(1024 * 1024):
                        size += len(chunk)
                        if size > max_bytes:
                            raise ValueError("download exceeds configured byte limit")
                        h.update(chunk)
                        out.write(chunk)
                if declared is not None and size != int(declared):
                    raise OSError("truncated download")
                with temp.open("rb") as fh:
                    if size < 8 or fh.read(4) != b"PAR1":
                        raise ValueError("not a Parquet object")
                    fh.seek(-4, 2)
                    if fh.read(4) != b"PAR1":
                        raise ValueError("missing Parquet footer magic")
                meta = {"collection": collection, "source_uri": uri, "https_url": url,
                        "sha256": h.hexdigest(), "bytes": size, "etag": response.headers.get("ETag"),
                        "last_modified": response.headers.get("Last-Modified"),
                        "downloaded_at": datetime.now(timezone.utc).isoformat()}
            temp.replace(dest)
            try:
                write_json(sidecar, meta)
            except OSError:
                dest.unlink(missing_ok=True)
                sidecar.unlink(missing_ok=True)
                raise
            LOG.info("download_complete", extra={"details": meta})
            return dest
        except (URLError, OSError) as exc:
            if attempt == retries:
                raise
            LOG.warning("download_retry", extra={"details": {"attempt": attempt, "error": str(exc)}})
            time.sleep(min(2 ** (attempt - 1), 8))
        finally:
            if temp is not None:
                temp.unlink(missing_ok=True)
    raise AssertionError("unreachable")
