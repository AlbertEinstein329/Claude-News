"""Downloads from the short list of hosts in data/sources.json, over HTTPS and without an account."""

import json
import os
import re
import shutil
import ssl
import subprocess
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path

from .common import PLUGIN_ROOT, load_data

SECONDS = 25


class WebError(Exception):
    """Why a download failed, in a few words that can go in the report."""


class _SameHosts(urllib.request.HTTPRedirectHandler):
    def __init__(self, allowed):
        self.allowed = allowed

    def redirect_request(self, request, response, code, message, headers, address):
        if not self.allowed(address):
            raise WebError("it sent us to another site")
        return super().redirect_request(request, response, code, message, headers, address)


class Web:
    def __init__(self):
        self.hosts = set(load_data("sources.json")["hosts"])
        # Tests and evals keep saved copies here and never touch the network.
        self.saved = os.environ.get("EVAL_RADAR_FEEDS")
        with open(PLUGIN_ROOT / ".claude-plugin" / "plugin.json", encoding="utf-8") as file:
            self.agent = "ai-setup-radar/" + json.load(file)["version"]
        self.opener = urllib.request.build_opener(_SameHosts(self.allowed))

    def allowed(self, address):
        parts = urllib.parse.urlsplit(address)
        return parts.scheme == "https" and parts.hostname in self.hosts

    def text(self, address, limit=3_000_000):
        """The page as text, up to `limit` bytes. Raises WebError."""
        if not self.allowed(address):
            raise WebError("this address isn't on the list of sources")
        if self.saved:
            return self._from_disk(address)
        request = urllib.request.Request(address, headers={"User-Agent": self.agent, "Accept": "*/*"})
        try:
            with self.opener.open(request, timeout=SECONDS) as response:
                stop, parts, size = time.monotonic() + SECONDS, [], 0
                while size < limit:
                    part = response.read(min(65_536, limit - size))
                    if not part:
                        break
                    parts.append(part)
                    size += len(part)
                    if time.monotonic() > stop:
                        raise WebError("it took too long")
                return b"".join(parts).decode("utf-8", "replace")
        except urllib.error.HTTPError as error:
            if error.code in (403, 429) and "api.github.com" in address:
                raise WebError("GitHub's hourly limit for requests without an account is used up") from None
            raise WebError(f"HTTP {error.code}") from None
        except (urllib.error.URLError, OSError, ValueError) as error:
            reason = getattr(error, "reason", error)
            if isinstance(reason, ssl.SSLCertVerificationError):
                return self._with_curl(address, limit)
            if "403" in str(reason) or "Tunnel" in str(reason):
                raise WebError("this network blocks it") from None
            if isinstance(reason, TimeoutError) or "timed out" in str(reason):
                raise WebError("it took too long") from None
            raise WebError("no connection") from None

    def _with_curl(self, address, limit):
        """Python from python.org on macOS comes without certificates. curl uses the system's, so nothing is skipped."""
        program = shutil.which("curl")
        if not program:
            raise WebError("Python has no certificates to check the site with")
        done = subprocess.run([program, "--silent", "--fail", "--proto", "=https", "--max-time", str(SECONDS),
                               "--user-agent", self.agent, address], stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                              stderr=subprocess.DEVNULL)
        if done.returncode:
            raise WebError("the site's certificate couldn't be checked")
        return done.stdout[:limit].decode("utf-8", "replace")

    def json(self, address):
        try:
            return json.loads(self.text(address))
        except ValueError:
            raise WebError("the answer had another format") from None

    def _from_disk(self, address):
        parts = urllib.parse.urlsplit(address)
        file = Path(self.saved, parts.netloc, *parts.path.strip("/").split("/"))
        first = next(iter(urllib.parse.parse_qsl(parts.query)), ("", ""))[1]
        own = file.with_name(file.name + "__" + re.sub(r"[^\w.-]+", "_", first))
        for name in (own, file):
            if name.is_file():
                return name.read_text(encoding="utf-8")
        raise WebError("HTTP 404")
