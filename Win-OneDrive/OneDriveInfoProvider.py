#!/usr/local/autopkg/python
"""Find the address, the version and the SHA-256 of the current OneDrive
installer for Windows (the 64-bit OneDriveSetup.exe) in Microsoft's update feed
for the production ring.

What the feed showed on 2026-12-11 (read by the writer; nothing of this
processor has run under AutoPkg):

    https://g.live.com/1rewlive5skydrive/OneDriveProductionV2
        answered 302, with one Location on https://oneclient.sfx.ms/Win/Prod/
        (a file name of 40 hex digits, an underscore, a number and .xml)
    that address
        answered 200 with an XML document of 33342 bytes: a root element
        "root" with three "update" elements and an XML signature element.
        Each "update" has the attributes throttle and currentversion (and
        others); throttle was 100 for one of them (currentversion
        26.213.1101.0009) and 50 and 1 for the two others (newer versions;
        read here as rollouts to part of the PCs, not from a Microsoft
        definition of throttle). Each "update" has one "amd64binary"
        element with the attributes url, sha256hash (the SHA-256 in base64)
        and sha1hash, beside "binary", "arm64binary", patch and codec
        elements.

The processor takes the one "update" whose throttle is 100, read here as the
version of the whole production ring (no Microsoft document that defines
throttle was read). An update with a lower throttle is never taken. Of that "update" it takes currentversion
and its one "amd64binary".

It outputs:

    url              the address of the 64-bit OneDriveSetup.exe that the feed
                     names, rebuilt from the fixed host and the checked path
    version          currentversion as the feed writes it (26.213.1101.0009);
                     the recipe compares it with the signed file's own version
    expected_sha256  the feed's SHA-256 of that file, as lower-case hex

The feed and the installer come from the same vendor. The hash ties the
downloaded file to the feed; it does not help if the feed itself is changed.
The feed carries an XML signature, which this processor does NOT verify. The
Authenticode signature of the file (a later step of the recipe) is the check
that does not depend on the feed or on either web server.

How strict it is:

  - The first request goes to the fixed address above. A redirect is not
    followed by the library: it is read. At most one redirect is accepted, and
    only to https on oneclient.sfx.ms, with no user name, no port, no query, no
    fragment, and a path of /Win/Prod/<letters, digits, "_", "-", ".">.xml. A
    second redirect, a redirect to any other address, or a status other than
    200 (or a redirect) is an error.
  - Each answer has a size limit (MAX_FEED_BYTES). Each connect and each
    socket read waits at most FETCH_TIMEOUT_SECONDS; there is no limit on the
    total time of an answer.
  - The XML is refused when it declares a document type, an entity or a
    notation, refers to an external entity, or is not well-formed: no entity
    is ever expanded. The root element must be "root".
  - Exactly one "update" child of the root must have throttle="100"; none or
    two is an error. Its currentversion must be four numbers of at most nine
    digits each, joined by dots, with a digit that is not zero.
  - That "update" must have exactly one "amd64binary" child. Its url must be
    exactly https://oneclient.sfx.ms/Win/Installers/<currentversion>/amd64/OneDriveSetup.exe,
    and its sha256hash must be canonical base64 of exactly 32 bytes.
  - No output is set unless every check passed.
"""
import base64
import binascii
import http.client
import re
import urllib.error
import urllib.parse
import urllib.request
import xml.etree.ElementTree as ElementTree
import xml.parsers.expat

from autopkglib import Processor, ProcessorError

__all__ = [
    "OneDriveInfoProvider",
    "fetch_feed",
    "check_redirect",
    "refuse_declarations",
    "parse_feed",
    "installer_url",
    "sha256_hex",
    "open_request",
]

FEED_URL = "https://g.live.com/1rewlive5skydrive/OneDriveProductionV2"
FEED_HOST = "g.live.com"
# The one host that the feed's address may redirect to, and the host of the installer.
REDIRECT_HOST = "oneclient.sfx.ms"
INSTALLER_HOST = "oneclient.sfx.ms"
REDIRECT_PATH_PATTERN = re.compile(r"/Win/Prod/[0-9A-Za-z_.-]{1,200}\.xml")
INSTALLER_PATH = "/Win/Installers/{version}/amd64/OneDriveSetup.exe"
REDIRECT_CODES = (301, 302, 303, 307, 308)
MAX_REDIRECTS = 1
MAX_LOCATION_CHARS = 2048
# The feed was 33342 bytes on 2026-12-11. More than this is not the feed.
MAX_FEED_BYTES = 1024 * 1024
FETCH_TIMEOUT_SECONDS = 120
USER_AGENT = "autopkg-OneDriveInfoProvider"
# The throttle read as the full rollout (an observation of the feed, not a definition).
FULL_ROLLOUT_THROTTLE = "100"
ROOT_ELEMENT = "root"
UPDATE_ELEMENT = "update"
BINARY_ELEMENT = "amd64binary"
SHA256_BYTES = 32

VERSION_PATTERN = re.compile(r"[0-9]{1,9}(?:\.[0-9]{1,9}){3}", re.ASCII)
LOCATION_PATTERN = re.compile(r"[^\x00-\x20\x7f]+")
BASE64_PATTERN = re.compile(r"[A-Za-z0-9+/]+={0,2}", re.ASCII)


class NoRedirect(urllib.request.HTTPRedirectHandler):
    """A redirect is read, not obeyed: it becomes an HTTPError that holds the
    headers, and the processor decides whether to make the second request."""

    def redirect_request(self, req, fp, code, msg, headers, newurl):
        return None


def open_request(request):
    """Send the request without following redirects."""
    opener = urllib.request.build_opener(NoRedirect)
    return opener.open(request, timeout=FETCH_TIMEOUT_SECONDS)


def _location_values(headers):
    if headers is None:
        return []
    get_all = getattr(headers, "get_all", None)
    if get_all is not None:
        return list(get_all("Location") or [])
    value = headers.get("Location")
    return [] if value is None else [value]


def check_redirect(base, location):
    """The absolute address of a redirect to the feed's file, or ValueError.
    Only https on REDIRECT_HOST with a path of REDIRECT_PATH_PATTERN is accepted."""
    if not isinstance(location, str) or not location or len(location) > MAX_LOCATION_CHARS:
        raise ValueError("the Location is empty or longer than %d characters" % MAX_LOCATION_CHARS)
    if not LOCATION_PATTERN.fullmatch(location):
        raise ValueError("the Location has a space or a control character")
    address = urllib.parse.urljoin(base, location)
    parts = urllib.parse.urlsplit(address)
    if parts.scheme != "https" or parts.hostname != REDIRECT_HOST or parts.netloc != REDIRECT_HOST:
        raise ValueError("the redirect leads to %s, not to https on %s" % (address[:100], REDIRECT_HOST))
    if parts.query or parts.fragment or "?" in address or "#" in address:
        raise ValueError("the redirect leads to an address with a query or a fragment")
    if not REDIRECT_PATH_PATTERN.fullmatch(parts.path):
        raise ValueError("the redirect leads to the path %r, not to /Win/Prod/<name>.xml" % parts.path[:100])
    return "https://%s%s" % (REDIRECT_HOST, parts.path)


def _read_body(response, what):
    status = getattr(response, "status", 200)
    if status != 200:
        raise ProcessorError("%s answered %s, not 200." % (what, status))
    body = response.read(MAX_FEED_BYTES + 1)
    if len(body) > MAX_FEED_BYTES:
        raise ProcessorError("%s is larger than %d bytes." % (what, MAX_FEED_BYTES))
    return body


def fetch_feed():
    """The feed's bytes, and the address that answered them. The one place
    where the network is used: tests replace this function or open_request."""
    url = FEED_URL
    for hop in range(MAX_REDIRECTS + 1):
        what = "OneDrive's feed (%s)" % url
        request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})
        try:
            with open_request(request) as response:
                return _read_body(response, what), url
        except urllib.error.HTTPError as err:
            code, reason, values = err.code, err.reason, _location_values(err.headers)
            err.close()
            if code not in REDIRECT_CODES:
                raise ProcessorError("%s answered %s %s." % (what, code, reason))
            if hop >= MAX_REDIRECTS:
                raise ProcessorError("%s answered %s: a second redirect is not followed." % (what, code))
            if len(values) != 1:
                raise ProcessorError("%s answered %s with %d Location headers, not exactly one."
                                     % (what, code, len(values)))
            try:
                url = check_redirect(url, values[0])
            except ValueError as err2:
                raise ProcessorError("%s answered %s: %s. Stop and tell the owner." % (what, code, err2))
        except (urllib.error.URLError, OSError, http.client.HTTPException, ValueError) as err:
            raise ProcessorError("%s could not be fetched: %s" % (what, err))
    raise ProcessorError("OneDrive's feed: no answer after %d redirect." % MAX_REDIRECTS)  # not reached


def _refuse(*_args):
    raise ValueError("declares a document type, an entity or a notation, or refers to an external entity")


def refuse_declarations(body):
    """ValueError when the XML is not well-formed or declares a document type,
    an entity or a notation, or refers to an external entity. Nothing is
    expanded: the first declaration stops the parser."""
    parser = xml.parsers.expat.ParserCreate()
    parser.SetParamEntityParsing(xml.parsers.expat.XML_PARAM_ENTITY_PARSING_NEVER)
    parser.StartDoctypeDeclHandler = _refuse
    parser.EntityDeclHandler = _refuse
    parser.UnparsedEntityDeclHandler = _refuse
    parser.NotationDeclHandler = _refuse
    parser.ExternalEntityRefHandler = _refuse
    parser.SkippedEntityHandler = _refuse
    try:
        parser.Parse(body, True)
    except xml.parsers.expat.ExpatError as err:
        raise ValueError("it is not well-formed XML: %s" % err)
    except LookupError as err:
        # An encoding name in the XML declaration that Python does not know.
        raise ValueError("it names an unknown encoding: %s" % err)


def installer_url(version):
    return "https://%s%s" % (INSTALLER_HOST, INSTALLER_PATH.format(version=version))


def sha256_hex(value):
    """The lower-case hex of a SHA-256 given in canonical base64, or ValueError."""
    if not isinstance(value, str) or not BASE64_PATTERN.fullmatch(value):
        raise ValueError("the sha256hash is not base64")
    try:
        raw = base64.b64decode(value, validate=True)
    except (binascii.Error, ValueError):
        raise ValueError("the sha256hash is not base64")
    if len(raw) != SHA256_BYTES:
        raise ValueError("the sha256hash decodes to %d bytes, not %d" % (len(raw), SHA256_BYTES))
    if base64.b64encode(raw).decode("ascii") != value:
        raise ValueError("the sha256hash is not written in the canonical form of base64")
    return raw.hex()


def _check_installer_url(value, version):
    if not isinstance(value, str):
        raise ValueError("the %s element has no url" % BINARY_ELEMENT)
    parts = urllib.parse.urlsplit(value)
    if parts.scheme != "https":
        raise ValueError("the url of %s is not https: %s" % (BINARY_ELEMENT, value[:100]))
    if parts.netloc != INSTALLER_HOST:
        raise ValueError("the url of %s is not on %s: %s" % (BINARY_ELEMENT, INSTALLER_HOST, value[:100]))
    expected = installer_url(version)
    if value != expected:
        raise ValueError("the url of %s is %s, not %s (the feed's version %s and /amd64/)"
                         % (BINARY_ELEMENT, value[:120], expected, version))
    return expected


def parse_feed(body):
    """(version, url, sha256 hex, the throttles of the other updates) of the
    feed's bytes, or ValueError."""
    if not isinstance(body, bytes):
        raise ValueError("the feed is not bytes")
    if len(body) > MAX_FEED_BYTES:
        raise ValueError("the feed is larger than %d bytes" % MAX_FEED_BYTES)
    refuse_declarations(body)
    try:
        root = ElementTree.fromstring(body)
    except ElementTree.ParseError as err:
        raise ValueError("it is not well-formed XML: %s" % err)
    if root.tag != ROOT_ELEMENT:
        raise ValueError("its root element is %r, not %r" % (root.tag[:40], ROOT_ELEMENT))
    updates = root.findall(UPDATE_ELEMENT)
    if not updates:
        raise ValueError("it has no %s element" % UPDATE_ELEMENT)
    full = [update for update in updates if update.get("throttle") == FULL_ROLLOUT_THROTTLE]
    others = [update.get("throttle") for update in updates if update.get("throttle") != FULL_ROLLOUT_THROTTLE]
    if len(full) != 1:
        raise ValueError("it has %d %s elements with throttle %s, not exactly one"
                         % (len(full), UPDATE_ELEMENT, FULL_ROLLOUT_THROTTLE))
    update = full[0]
    version = update.get("currentversion")
    if not isinstance(version, str) or not VERSION_PATTERN.fullmatch(version):
        raise ValueError("the currentversion of the %s with throttle %s is %r, not four numbers"
                         % (UPDATE_ELEMENT, FULL_ROLLOUT_THROTTLE, str(version)[:40]))
    if not re.search(r"[1-9]", version):
        raise ValueError("the currentversion %s has no digit other than zero" % version)
    binaries = update.findall(BINARY_ELEMENT)
    if len(binaries) != 1:
        raise ValueError("the %s of version %s has %d %s elements, not exactly one"
                         % (UPDATE_ELEMENT, version, len(binaries), BINARY_ELEMENT))
    binary = binaries[0]
    url = _check_installer_url(binary.get("url"), version)
    sha256 = sha256_hex(binary.get("sha256hash"))
    return version, url, sha256, others


class OneDriveInfoProvider(Processor):
    description = __doc__
    input_variables = {}
    output_variables = {
        "url": {"description": "The address of the 64-bit OneDriveSetup.exe that the feed names for the full rollout."},
        "version": {
            "description": "The feed's currentversion of the full rollout, as written (such as 26.213.1101.0009)."
        },
        "expected_sha256": {"description": "The feed's SHA-256 of the 64-bit OneDriveSetup.exe (lower-case hex)."},
    }

    def main(self):
        body, address = fetch_feed()
        try:
            version, url, sha256, others = parse_feed(body)
        except ValueError as err:
            raise ProcessorError("OneDrive's feed (%s): %s." % (address, err))

        self.env["url"] = url
        self.env["version"] = version
        self.env["expected_sha256"] = sha256
        self.output("Feed read from %s." % address)
        self.output("Full rollout (throttle %s): version %s, %s" % (FULL_ROLLOUT_THROTTLE, version, url))
        if others:
            self.output("Not used: %d staged %s element(s) with throttle %s."
                        % (len(others), UPDATE_ELEMENT, ", ".join(str(item) for item in others)))
        self.output("Feed's SHA-256: %s" % sha256)


if __name__ == "__main__":
    processor = OneDriveInfoProvider()
    processor.execute_shell()
