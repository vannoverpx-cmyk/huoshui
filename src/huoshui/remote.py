"""Bounded HTTP/1.1 reads from a single configured, trusted origin."""

import http.client as http
import json
import re
import ssl
import time
from urllib.parse import quote, urlsplit

from .storage import BLOCK, VaultError, require
from .tree import validate_tree

FORMAT = "huoshui-http-v1"
INDEX_LIMIT = 8 * 1024 * 1024
DEFAULT_BUDGET = 10 * 1024**3
TIMEOUT = 30


class TemporaryHTTPError(VaultError):
    """A gateway rejected the GET before any response body was staged."""


def endpoint(url, allow_http=False):
    require(
        isinstance(url, str)
        and 0 < len(url) <= 2048
        and url.isascii()
        and not re.search(r"[\x00-\x20\x7f\\?#@]", url),
        "use a public ASCII URL without credentials, query or fragment",
    )
    try:
        parsed = urlsplit(url)
        require(
            parsed.scheme == "https"
            or (parsed.scheme == "http" and allow_http is True),
            "HTTPS required; cleartext needs explicit --allow-http",
        )
        require(
            parsed.hostname
            and re.fullmatch(r"[a-zA-Z0-9.:-]+", parsed.hostname)
            and not parsed.netloc.endswith(":")
            and parsed.port != 0,
            "invalid endpoint",
        )
        require(
            parsed.path.startswith("/")
            and all(
                re.fullmatch(r"[-a-zA-Z0-9._~]+", part) and part not in (".", "..")
                for part in parsed.path[1:].split("/")
            ),
            "use a simple absolute manifest path",
        )
    except ValueError as exc:
        raise VaultError("invalid endpoint") from exc
    return parsed


def unique(items):
    result = {}
    for name, value in items:
        require(name not in result, "duplicate JSON key")
        result[name] = value
    return result


def parse_manifest(data, budget):
    try:
        record = json.loads(data.decode("utf-8"), object_pairs_hook=unique)
    except (ValueError, RecursionError) as exc:
        raise VaultError("invalid remote JSON") from exc
    require(
        isinstance(record, dict)
        and set(record) == {"format", "files", "dirs"}
        and record["format"] == FORMAT,
        "unknown manifest schema",
    )

    validate_tree(record)
    files, dirs = record["files"], record["dirs"]
    require(dirs == sorted(dirs), "directories must be sorted")
    require(
        sum(m["size"] for m in files.values()) <= budget,
        "dataset exceeds configured byte budget",
    )
    for path in [*dirs, *files]:
        require(
            len(quote(path)) <= 4096 and len(path.split("/")) <= 128,
            "remote path too long",
        )
    return files, dirs


class HTTPSource:
    def __init__(self, url, *, allow_http=False, max_bytes=DEFAULT_BUDGET):
        self.url = endpoint(url, allow_http)
        require(type(max_bytes) is int and max_bytes > 0, "invalid byte budget")
        self.budget = max_bytes
        self.prefix = self.url.path.rsplit("/", 1)[0] + "/"
        self.context = (
            ssl.create_default_context() if self.url.scheme == "https" else None
        )

        if self.context:
            # Require a matching subjectAltName, never a CN-only fallback.
            self.context.hostname_checks_common_name = False

    def _read(self, path, limit, output=None):
        if self.context:
            conn = http.HTTPSConnection(
                self.url.hostname, self.url.port, timeout=TIMEOUT, context=self.context
            )
        else:
            conn = http.HTTPConnection(
                self.url.hostname, self.url.port, timeout=TIMEOUT
            )
        data = bytearray()
        count = 0
        try:
            conn.request(
                "GET",
                path,
                headers={
                    "Accept-Encoding": "identity",
                    "Cache-Control": "no-cache",
                    "Connection": "close",
                },
            )
            with conn.getresponse() as response:
                if (
                    response.status in (502, 503, 504)
                    and "Retry-After" not in response.headers
                ):
                    raise TemporaryHTTPError(
                        f"HTTP {response.status}; expected 200 (redirects disabled)"
                    )
                require(
                    response.status == 200,
                    f"HTTP {response.status}; expected 200 (redirects disabled)",
                )
                headers = response.headers
                require(
                    "Content-Range" not in headers
                    and all(
                        s.lower() == "identity"
                        for s in headers.get_all("Content-Encoding", [])
                    ),
                    "partial or encoded response",
                )
                lengths = headers.get_all("Content-Length", [])
                transfer = headers.get_all("Transfer-Encoding", [])
                require(
                    (
                        len(lengths) == 1
                        and not transfer
                        and re.fullmatch(r"[0-9]{1,20}", lengths[0])
                    )
                    or (
                        not lengths
                        and len(transfer) == 1
                        and transfer[0].lower() == "chunked"
                        and response.chunked
                    ),
                    "expected one Content-Length or chunked framing",
                )
                if lengths:
                    declared = int(lengths[0])
                    require(
                        declared <= limit and (output is None or declared == limit),
                        "unexpected response length",
                    )
                deadline = time.monotonic() + 3600
                while True:
                    require(time.monotonic() < deadline, "transfer time exceeded")
                    block = response.read1(min(BLOCK, limit - count + 1))
                    if not block:
                        break
                    count += len(block)
                    require(count <= limit, "response exceeds limit")
                    if output is None:
                        data.extend(block)
                    else:
                        output.write(block)
                require(not lengths or count == declared, "truncated response")
                require(output is None or count == limit, "incomplete object")
        except ssl.SSLCertVerificationError as exc:
            raise VaultError("TLS certificate or hostname verification failed") from exc
        except (OSError, http.HTTPException, ValueError) as exc:
            raise VaultError(
                "remote read or staging failed; check connection and storage"
            ) from exc
        finally:
            conn.close()
        return data

    def index(self):
        self.files, self.dirs = parse_manifest(
            self._read(self.url.path, INDEX_LIMIT), self.budget
        )
        return self.files, self.dirs

    def copy_to(self, name, output):
        self._read(
            self.prefix + quote(name, safe="/"), self.files[name]["size"], output
        )

    def confirm(self):
        fresh = parse_manifest(self._read(self.url.path, INDEX_LIMIT), self.budget)
        require(fresh == (self.files, self.dirs), "remote manifest changed; retry")
