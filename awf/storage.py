"""Bounded official-source retrieval and immutable raw response archiving."""

from contextlib import contextmanager
from datetime import datetime, timezone
import hashlib
import json
import os
import sys
from pathlib import Path
import socket
import tempfile
import time
import threading
import urllib.error
import urllib.parse
import urllib.request


MAX_BYTES = 20 * 1024 * 1024
TIMEOUT_SECONDS = 20
ALLOWED_HOSTS = frozenset({"api.weather.gc.ca", "dd.weather.gc.ca", "dd.meteo.gc.ca",
                           "climate.weather.gc.ca", "eccc-msc.github.io",
                           "collaboration.cmc.ec.gc.ca", "www.canada.ca",
                           # US government sources for the daily upstream network (NOAA NCEI and NWS).
                           "www.ncei.noaa.gov", "api.weather.gov"})
TRANSIENT_HTTP = frozenset({408, 429, 500, 502, 503, 504})


class RetrievalError(RuntimeError):
    """The requested source could not be retrieved or verified."""


class CacheMiss(RetrievalError):
    """No cached response exists; distinct from a corrupt cached response."""


def _validate_url(url):
    try:
        parsed = urllib.parse.urlsplit(url)
        accepted = (parsed.scheme == "https" and parsed.hostname in ALLOWED_HOSTS
                    and not parsed.username and not parsed.password and parsed.port in (None, 443))
    except ValueError as error:
        raise RetrievalError("Invalid source URL") from error
    if not accepted:
        raise RetrievalError("Only HTTPS URLs on approved official source hosts are allowed")
    return url


class _OfficialRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, request, response, code, message, headers, newurl):
        _validate_url(newurl)
        return super().redirect_request(request, response, code, message, headers, newurl)


def _atomic_write(path, data):
    path = Path(path)
    if path.is_file() and path.read_bytes() == data:
        return False
    path.parent.mkdir(parents=True, exist_ok=True)
    name = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, prefix=".awf-", delete=False) as stream:
            name = stream.name
            stream.write(data)
            stream.flush()
            os.fsync(stream.fileno())
        # Windows can briefly lock a file (antivirus, indexer, cloud sync) and refuse the
        # rename with "Access is denied". Retry for a few seconds before giving up.
        for attempt in range(6):
            try:
                os.replace(name, path)
                break
            except PermissionError:
                if attempt == 5:
                    raise
                time.sleep(0.2 * 2 ** attempt)
    finally:
        if name is not None and os.path.exists(name):
            os.unlink(name)
    return True


def write_json(path, obj):
    """Atomically write stable JSON, leaving identical existing bytes untouched."""
    return _atomic_write(path, (json.dumps(obj, sort_keys=True, indent=2,
                                          ensure_ascii=False, allow_nan=False) + "\n").encode("utf-8"))


def _process_alive(pid):
    """True if a process with this id is running. Never signals the process."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.windll.kernel32
        handle = kernel.OpenProcess(0x1000, False, int(pid))      # PROCESS_QUERY_LIMITED_INFORMATION
        if not handle:
            return ctypes.GetLastError() == 5                     # access denied: exists, not ours
        try:
            code = ctypes.c_ulong()
            return bool(kernel.GetExitCodeProcess(handle, ctypes.byref(code))) and code.value == 259   # STILL_ACTIVE
        finally:
            kernel.CloseHandle(handle)
    try:
        os.kill(int(pid), 0)
    except ProcessLookupError:
        return False
    except PermissionError:
        return True
    return True


STALE_LOCK_HOURS = 6


def _stale(path):
    """A lock is stale if its process is gone or it is older than STALE_LOCK_HOURS."""
    try:
        info = json.loads(path.read_text(encoding="utf-8"))
        age = datetime.now(timezone.utc) - datetime.fromisoformat(info["started_at_utc"])
        return not _process_alive(info["pid"]) or age.total_seconds() > STALE_LOCK_HOURS * 3600
    except (OSError, ValueError, KeyError, TypeError):
        return False                                              # unreadable: leave for inspection


@contextmanager
def run_lock(path):
    """Refuse overlapping runs. A lock left by a run whose process has ended (killed,
    crashed, computer shut down) is reclaimed so unattended daily runs can continue."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    try:
        handle = path.open("x", encoding="utf-8")
    except FileExistsError as error:
        if not _stale(path):
            raise RetrievalError(f"Update lock already exists: {path}") from error
        print(f"Reclaiming stale update lock: {path.read_text(encoding='utf-8')}", file=sys.stderr)
        path.unlink(missing_ok=True)
        try:
            handle = path.open("x", encoding="utf-8")
        except FileExistsError as again:
            raise RetrievalError(f"Update lock already exists: {path}") from again
    try:
        with handle:
            json.dump({"pid": os.getpid(), "started_at_utc": datetime.now(timezone.utc).isoformat()}, handle)
        yield
    finally:
        path.unlink(missing_ok=True)


class Store:
    def __init__(self, root, directory="data/raw/operational"):
        self.root = Path(root).resolve()
        self.directory = self.root / directory
        self.manifest_path = self.directory / "manifest.json"
        # One lock per store makes manifest and object writes safe when downloads run in
        # parallel threads. Network requests happen outside the lock.
        self.lock = threading.RLock()
        self._cached = None  # (file stamp, parsed manifest)

    def _stamp(self):
        stat = self.manifest_path.stat()
        return stat.st_mtime_ns, stat.st_size

    def _manifest(self):
        """Parsed archive manifest, re-read only when the file changed on disk.

        Callers that modify the result must hold self.lock and write it back with
        _write_manifest, so the cached copy never drifts from the file.
        """
        with self.lock:
            if not self.manifest_path.exists():
                self._cached = None
                return {"schema_version": 1, "latest": {}, "revisions": {}}
            try:
                stamp = self._stamp()
                if self._cached is not None and self._cached[0] == stamp:
                    return self._cached[1]
                manifest = json.loads(self.manifest_path.read_text(encoding="utf-8"))
                if manifest["schema_version"] != 1 or not isinstance(manifest["latest"], dict) or not isinstance(manifest["revisions"], dict):
                    raise ValueError("Unrecognized archive manifest")
                self._cached = (stamp, manifest)
                return manifest
            except (OSError, ValueError, KeyError, TypeError) as error:
                self._cached = None
                raise RetrievalError("Cannot read operational archive manifest") from error

    def _write_manifest(self, manifest):
        with self.lock:
            try:
                write_json(self.manifest_path, manifest)
                self._cached = (self._stamp(), manifest)
            except BaseException:
                self._cached = None
                raise

    def _verified(self, source):
        try:
            path = (self.root / source["path"]).resolve()
            path.relative_to(self.root / "data/raw")
            body = path.read_bytes()
            if (source["http_status"] != 200 or len(body) != source["bytes"]
                    or hashlib.sha256(body).hexdigest() != source["sha256"]):
                raise ValueError("Cached response does not match its provenance")
            return body
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RetrievalError("Cached response integrity check failed") from error

    def _archive(self, body, source):
        digest = hashlib.sha256(body).hexdigest()
        path = self.directory / "objects" / digest
        with self.lock:
            if path.exists() and path.read_bytes() != body:
                raise RetrievalError("Archived content-addressed object is corrupt")
            _atomic_write(path, body)
            source = dict(source, sha256=digest, bytes=len(body), path=path.relative_to(self.root).as_posix())
            manifest = self._manifest()
            history = manifest["revisions"].setdefault(source["url"], [])
            original = next((item for item in history if item["sha256"] == digest), None)
            if original is None:
                history.append(source.copy())
            else:
                source = original.copy()
            if manifest["latest"].get(source["url"]) != source:
                manifest["latest"][source["url"]] = source
                self._write_manifest(manifest)
            return body, source

    def has_audit(self, url):
        """True when the local audit manifest lists this URL, whatever its integrity."""
        try:
            audit = json.loads((self.root / "data/raw/audit/manifest.json").read_text(encoding="utf-8"))
        except FileNotFoundError:
            return False
        except (OSError, ValueError) as error:
            raise RetrievalError("Cannot read audit manifest") from error
        return isinstance(audit, dict) and url in audit

    def import_audit(self, url):
        """Copy verified audit bytes, preserving their original retrieval time."""
        _validate_url(url)
        try:
            audit = json.loads((self.root / "data/raw/audit/manifest.json").read_text(encoding="utf-8"))
            entry = audit[url]
            body = self._verified(entry)
            source = {key: entry[key] for key in
                      ("url", "retrieved_at_utc", "http_status", "headers")}
            source["final_url"] = entry.get("final_url", url)
            _validate_url(source["final_url"])
            source["imported_from_audit"] = True
            source["audit_path"] = entry["path"]
        except (OSError, ValueError, KeyError, TypeError) as error:
            raise RetrievalError(f"No usable audit response for {url}") from error
        return self._archive(body, source)

    def fetch(self, url, refresh=False, offline=False):
        """Fetch or reuse verified bytes. Failure never replaces cached success."""
        _validate_url(url)
        with self.lock:
            cached = self._manifest()["latest"].get(url)
            cached = dict(cached) if cached is not None else None
        if cached is not None:
            body = self._verified(cached)
            if offline or not refresh:
                return body, cached
        if offline:
            raise CacheMiss(f"No archived response available offline for {url}")
        opener = urllib.request.build_opener(_OfficialRedirect())
        request = urllib.request.Request(url, headers={"User-Agent": "OntarioMonthlyOutlook/0.1", "Accept-Encoding": "identity"})
        for attempt in range(2):
            try:
                with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                    final_url = response.geturl()
                    _validate_url(final_url)
                    status = response.getcode()
                    if status != 200:
                        raise RetrievalError(f"Unexpected HTTP status {status}")
                    headers = dict(response.headers.items())
                    length = response.headers.get("Content-Length")
                    if length is not None and int(length) > MAX_BYTES:
                        raise RetrievalError("Source response exceeds the 20 MB limit")
                    chunks, total = [], 0
                    while True:
                        chunk = response.read(min(65536, MAX_BYTES + 1 - total))
                        if not chunk:
                            break
                        chunks.append(chunk)
                        total += len(chunk)
                        if total > MAX_BYTES:
                            raise RetrievalError("Source response exceeds the 20 MB limit")
                    body = b"".join(chunks)
                    if length is not None and int(length) != len(body):
                        raise RetrievalError("Source response has an incomplete Content-Length")
                    if not body:
                        raise RetrievalError("Source returned an empty response")
                source = {"url": url, "final_url": final_url, "retrieved_at_utc": datetime.now(timezone.utc).isoformat(),
                          "http_status": status, "headers": headers}
                archived = self._archive(body, source)
                check_id = hashlib.sha256(url.encode()).hexdigest()
                write_json(self.root / "logs/refresh_checks" / (check_id + ".json"),
                           {"url": url, "checked_at_utc": source["retrieved_at_utc"],
                            "sha256": archived[1]["sha256"], "http_status": status})
                return archived
            except urllib.error.HTTPError as error:
                if attempt == 0 and error.code in TRANSIENT_HTTP:
                    error.close()
                    continue
                error.close()
                raise RetrievalError(f"HTTP {error.code} fetching {url}") from error
            except (TimeoutError, socket.timeout, urllib.error.URLError) as error:
                reason = getattr(error, "reason", error)
                transient = isinstance(reason, (TimeoutError, ConnectionResetError, ConnectionAbortedError))
                transient = transient or (isinstance(reason, socket.gaierror) and reason.errno == socket.EAI_AGAIN)
                if attempt == 0 and transient:
                    continue
                raise RetrievalError(f"Source request failed for {url}: {error}") from error
            except (OSError, ValueError) as error:
                raise RetrievalError(f"Source request or archive failed for {url}: {error}") from error
        raise RetrievalError(f"Source request failed for {url}")

    def fetch_index(self, url):
        """Fetch a navigation listing without archiving it.

        Listings only locate archived data products; they carry no observations,
        and archiving every changed listing would grow the archive without bound.
        """
        _validate_url(url)
        opener = urllib.request.build_opener(_OfficialRedirect())
        request = urllib.request.Request(url, headers={"User-Agent": "OntarioMonthlyOutlook/0.1",
                                                       "Accept": "application/ld+json"})
        try:
            with opener.open(request, timeout=TIMEOUT_SECONDS) as response:
                _validate_url(response.geturl())
                body = response.read(MAX_BYTES + 1)
        except (urllib.error.URLError, TimeoutError, socket.timeout, OSError) as error:
            raise RetrievalError(f"Index request failed for {url}: {error}") from error
        if len(body) > MAX_BYTES:
            raise RetrievalError("Index response exceeds the 20 MB limit")
        return body

    def stable_observation_source(self, body, source):
        """Reuse provenance only when GeoJSON differs solely in response timeStamp.

        All raw revisions stay archived. Measurement, flag, link and schema changes
        remain substantive; the source returned here describes its own original bytes.
        """
        parsed = urllib.parse.urlsplit(source["url"])
        if parsed.hostname != "api.weather.gc.ca" or parsed.path != "/collections/climate-daily/items":
            return body, source
        current = json.loads(body)
        if current.get("type") != "FeatureCollection":
            return body, source
        current.pop("timeStamp", None)
        with self.lock:
            history = [dict(item) for item in self._manifest()["revisions"].get(source["url"], [])]
        for previous in history:
            prior_body = self._verified(previous)
            prior = json.loads(prior_body)
            prior.pop("timeStamp", None)
            if prior == current:
                return prior_body, previous
        return body, source
