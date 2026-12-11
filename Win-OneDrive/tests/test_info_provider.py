"""Tests of OneDriveInfoProvider. No test uses the internet: fetch_feed() or
open_request() is replaced, except in RealOpenerTests, which run the real
open_request against a local HTTP server on 127.0.0.1.

feed.xml beside this file is a shortened copy of the real feed of 2026-12-11
(its first comment says what was left out). The hostile feeds are made from it
by hand in this file. A test that reads them is a real test of the parser, but
it proves nothing about what Microsoft's server answers today: the first run
under AutoPkg is that check.
"""
import base64
import email.message
import http.server
import threading
import io
import os
import sys
import unittest
import urllib.error
import urllib.request
from unittest import mock

TESTS_DIR = os.path.dirname(os.path.abspath(__file__))
RECIPE_DIR = os.path.dirname(TESTS_DIR)
SHARED_TESTS_DIR = os.path.join(os.path.dirname(RECIPE_DIR), "Win-SharedProcessors", "tests")
for folder in (SHARED_TESTS_DIR, RECIPE_DIR):
    if folder not in sys.path:
        sys.path.insert(0, folder)

from _win_support import ProcessorError, new_processor, run_processor  # noqa: E402  (installs the autopkglib stand-in)

import OneDriveInfoProvider as provider  # noqa: E402

PROVIDER = provider.OneDriveInfoProvider
FEED_PATH = os.path.join(TESTS_DIR, "feed.xml")
VERSION = "26.213.1101.0009"
STAGED = ("26.218.1108.0006", "26.228.1122.0003")
URL = "https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/OneDriveSetup.exe"
HASH_BASE64 = "TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ughI="
START = "https://g.live.com/1rewlive5skydrive/OneDriveProductionV2"
REDIRECT = "https://oneclient.sfx.ms/Win/Prod/" + "9ecf23b0adaa698b23d1ca121ae03db24a2cd5a2" + "_1.xml"


def feed():
    with open(FEED_PATH, "rb") as handle:
        return handle.read()


def changed(old, new, count=1):
    """The feed with `old` replaced by `new` (it must occur `count` times)."""
    text = feed().decode("utf-8")
    assert text.count(old) == count, (old, text.count(old))
    return text.replace(old, new).encode("utf-8")


def expected_hex():
    return base64.b64decode(HASH_BASE64).hex()


def headers(*locations):
    message = email.message.Message()
    for location in locations:
        message.add_header("Location", location)
    return message


class FakeResponse(io.BytesIO):
    def __init__(self, body, status=200):
        super().__init__(body)
        self.status = status
        self.asked = []

    def read(self, *args):
        self.asked.append(args)
        return super().read(*args)

    def __enter__(self):
        return self

    def __exit__(self, *args):
        self.close()


def redirect(code, *locations, url=START):
    return urllib.error.HTTPError(url, code, "Moved", headers(*locations), io.BytesIO(b""))


def serve(*answers):
    """A stand-in for open_request: each call takes the next answer (a response or an exception)
    and records the address that was asked for."""
    asked = []
    queue = list(answers)

    def open_request(request):
        asked.append(request.full_url)
        answer = queue.pop(0)
        if isinstance(answer, Exception):
            raise answer
        return answer
    return open_request, asked


def parse_fails(body, fragment):
    with unittest.TestCase().assertRaises(ValueError) as caught:
        provider.parse_feed(body)
    assert fragment in str(caught.exception), (fragment, str(caught.exception))
    return str(caught.exception)


class RealCopyTests(unittest.TestCase):
    def test_the_first_lines_say_that_it_is_a_shortened_copy(self):
        lines = feed().decode("utf-8").splitlines()
        self.assertEqual(lines[0], '<?xml version="1.0" encoding="utf-8"?>')
        self.assertTrue(lines[1].startswith("<!-- A shortened copy of the feed that " + START))
        self.assertIn("on 2026-12-11 (33342 bytes)", lines[1])
        self.assertLess(len(feed()), 8 * 1024)

    def test_the_copy_gives_the_version_the_address_and_the_hash_of_the_full_rollout(self):
        version, url, sha256, others = provider.parse_feed(feed())
        self.assertEqual(version, VERSION)
        self.assertEqual(url, URL)
        self.assertEqual(sha256, expected_hex())
        self.assertEqual(len(sha256), 64)
        self.assertTrue(sha256.startswith("4e52168f") and sha256.endswith("8212"))
        self.assertEqual(others, ["50", "1"])

    def test_the_staged_versions_are_in_the_copy_and_never_taken(self):
        text = feed().decode("utf-8")
        for staged in STAGED:
            self.assertIn('currentversion="%s"' % staged, text)
            self.assertNotEqual(provider.parse_feed(feed())[0], staged)

    def test_the_other_binaries_of_the_full_rollout_are_not_taken(self):
        text = feed().decode("utf-8")
        self.assertIn("/26.213.1101.0009/OneDriveSetup.exe", text)  # the "binary" element
        self.assertIn("/26.213.1101.0009/arm64/OneDriveSetup.exe", text)
        self.assertIn("/amd64/", provider.parse_feed(feed())[1])


class ParseFeedTests(unittest.TestCase):
    def test_the_installer_on_another_host_is_refused(self):
        parse_fails(changed('url="https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/',
                            'url="https://downloads.example.com/Win/Installers/26.213.1101.0009/amd64/'), "is not on oneclient.sfx.ms")

    def test_a_host_that_only_begins_like_the_right_one_is_refused(self):
        parse_fails(changed("https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/",
                            "https://oneclient.sfx.ms.example.com/Win/Installers/26.213.1101.0009/amd64/"), "is not on")
        parse_fails(changed("https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/",
                            "https://ONECLIENT.sfx.ms/Win/Installers/26.213.1101.0009/amd64/"), "is not on")

    def test_a_user_name_or_a_port_is_refused(self):
        for host in ("user@oneclient.sfx.ms", "oneclient.sfx.ms:443"):
            parse_fails(changed("https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/",
                                "https://%s/Win/Installers/26.213.1101.0009/amd64/" % host), "is not on")

    def test_http_is_refused(self):
        parse_fails(changed("https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/",
                            "http://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/"), "is not https")

    def test_an_address_of_another_version_is_refused(self):
        parse_fails(changed("/Win/Installers/26.213.1101.0009/amd64/", "/Win/Installers/26.204.1019.0009/amd64/"),
                    "the feed's version 26.213.1101.0009")
        parse_fails(changed("/Win/Installers/26.213.1101.0009/amd64/", "/Win/Installers/26.213.1101.9/amd64/"),
                    "not https://oneclient.sfx.ms/Win/Installers/26.213.1101.0009/amd64/OneDriveSetup.exe")

    def test_a_currentversion_that_the_address_does_not_hold_is_refused(self):
        parse_fails(changed('currentversion="26.213.1101.0009"', 'currentversion="26.213.1101.0010"'),
                    "the feed's version 26.213.1101.0010")

    def test_an_address_without_amd64_or_with_anything_more_is_refused(self):
        for new in ("/26.213.1101.0009/arm64/OneDriveSetup.exe\" /><!-- -->",
                    "/26.213.1101.0009/amd64/OneDriveSetup.exe?x=1",
                    "/26.213.1101.0009/amd64/OneDriveSetup.exe#x",
                    "/26.213.1101.0009/amd64/../amd64/OneDriveSetup.exe",
                    "/26.213.1101.0009/amd64/OneDriveSetup.msi"):
            with self.subTest(new=new):
                body = changed("/26.213.1101.0009/amd64/OneDriveSetup.exe", new)
                parse_fails(body, "not https://oneclient.sfx.ms/Win/Installers/")

    def test_a_missing_amd64binary_is_refused(self):
        text = feed().decode("utf-8")
        line = [item for item in text.splitlines() if "<amd64binary" in item and VERSION in item][0]
        parse_fails(text.replace(line + "\n", "").encode("utf-8"), "has 0 amd64binary elements")

    def test_two_amd64binary_elements_are_refused_even_when_they_are_the_same(self):
        text = feed().decode("utf-8")
        line = [item for item in text.splitlines() if "<amd64binary" in item and VERSION in item][0]
        parse_fails(text.replace(line, line + "\n" + line).encode("utf-8"), "has 2 amd64binary elements")

    def test_an_amd64binary_without_url_or_hash_is_refused(self):
        parse_fails(changed('url="' + URL + '"', ""), "has no url")
        parse_fails(changed('sha256hash="%s"' % HASH_BASE64, ""), "is not base64")

    def test_no_update_with_throttle_100_is_refused(self):
        parse_fails(changed('throttle="100"', 'throttle="99"'), "0 update elements with throttle 100")

    def test_two_updates_with_throttle_100_are_refused(self):
        parse_fails(changed('throttle="50"', 'throttle="100"'), "2 update elements with throttle 100")

    def test_no_update_at_all_is_refused(self):
        parse_fails(b'<?xml version="1.0" encoding="utf-8"?>\n<root></root>', "it has no update element")

    def test_an_update_deeper_than_the_root_does_not_count(self):
        body = changed("<root>", "<root><wrapper>").replace(b"</root>", b"</wrapper></root>")
        parse_fails(body, "it has no update element")

    def test_another_root_element_is_refused(self):
        body = changed("<root>", "<feed>").replace(b"</root>", b"</feed>")
        parse_fails(body, "its root element is 'feed'")

    def test_a_currentversion_of_another_shape_is_refused(self):
        for value in ("26.213.1101", "26.213.1101.0009.1", "v26.213.1101.0009", "26.213.1101.000a", "",
                      "26.213.1101.0009 ", "1234567890.1.1.1", "0.0.0.0000"):
            with self.subTest(value=value):
                body = changed('currentversion="26.213.1101.0009"', 'currentversion="%s"' % value)
                parse_fails(body, "currentversion")

    def test_an_entity_is_refused_and_never_expanded(self):
        body = (b'<?xml version="1.0"?>\n<!DOCTYPE root [<!ENTITY v "26.213.1101.0009">]>\n'
                b'<root><update throttle="100" currentversion="&v;"/></root>')
        parse_fails(body, "declares a document type")

    def test_a_nested_entity_bomb_is_refused_at_the_first_declaration(self):
        lines = ['<!ENTITY a0 "x">'] + ['<!ENTITY a%d "&a%d;&a%d;&a%d;&a%d;">' % (n, n - 1, n - 1, n - 1, n - 1)
                                       for n in range(1, 12)]
        body = ('<?xml version="1.0"?>\n<!DOCTYPE root [%s]>\n<root>&a11;</root>' % "".join(lines)).encode("ascii")
        parse_fails(body, "declares a document type")

    def test_an_external_entity_or_a_doctype_alone_is_refused(self):
        for doctype in ('<!DOCTYPE root SYSTEM "file:///etc/passwd">', "<!DOCTYPE root>",
                        '<!DOCTYPE root [<!ENTITY x SYSTEM "https://example.com/x">]>',
                        '<!DOCTYPE root [<!NOTATION n SYSTEM "x">]>'):
            with self.subTest(doctype=doctype):
                body = feed().replace(b"<root>", doctype.encode("ascii") + b"\n<root>", 1)
                parse_fails(body, "declares a document type")

    def test_xml_that_is_not_well_formed_is_refused(self):
        parse_fails(feed().replace(b"</root>", b""), "not well-formed XML")
        parse_fails(b"", "not well-formed XML")
        parse_fails(b"\xff\xfe<root/>", "not well-formed XML")

    def test_a_feed_larger_than_the_limit_is_refused(self):
        body = feed().replace(b"</root>", b"<!--" + b"x" * provider.MAX_FEED_BYTES + b"--></root>")
        parse_fails(body, "larger than")

    def test_a_hash_that_is_not_base64_of_32_bytes_is_refused(self):
        for value, fragment in (
                ("TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ugh!=", "is not base64"),
                ("TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ughI", "is not base64"),
                ("TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ugh==", "decodes to 31 bytes"),
                ("TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ughIA", "decodes to 33 bytes"),
                ("TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ughJ=", "canonical form"),
                ("TlIWj7R5XpaLm1iO-OBhDIav+k0PhZiH4bhoMz7ughI=", "is not base64"),
                (" TlIWj7R5XpaLm1iO+OBhDIav+k0PhZiH4bhoMz7ughI=", "is not base64"),
                ("4e52168fb4795e968b9b588ef8e0610c", "decodes to 24 bytes")):
            with self.subTest(value=value):
                parse_fails(changed('sha256hash="%s"' % HASH_BASE64, 'sha256hash="%s"' % value), fragment)

    def test_an_unknown_encoding_is_the_processors_own_refusal(self):
        for name in ("bogus", "utT-8", "x-mac-roman"):
            with self.subTest(name=name):
                parse_fails(changed('encoding="utf-8"', 'encoding="%s"' % name), "names an unknown encoding")

    def test_an_unknown_encoding_reaches_main_as_a_processor_error(self):
        processor, _ = new_processor(PROVIDER, {})
        with mock.patch.object(provider, "fetch_feed", return_value=(changed('encoding="utf-8"', 'encoding="bogus"'), REDIRECT)):
            with self.assertRaises(ProcessorError) as caught:
                processor.main()
        self.assertIn("names an unknown encoding", str(caught.exception))

    def test_only_bytes_are_parsed(self):
        parse_fails(feed().decode("utf-8"), "is not bytes")


class CheckRedirectTests(unittest.TestCase):
    def test_the_redirect_of_2026_12_11_is_accepted(self):
        self.assertEqual(provider.check_redirect(START, REDIRECT), REDIRECT)

    def test_a_relative_location_is_made_absolute_on_the_first_host_and_refused(self):
        with self.assertRaises(ValueError):
            provider.check_redirect(START, "/Win/Prod/feed_1.xml")

    def test_other_addresses_are_refused(self):
        for location in ("http://oneclient.sfx.ms/Win/Prod/a_1.xml", "https://example.com/Win/Prod/a_1.xml",
                         "https://oneclient.sfx.ms.example.com/Win/Prod/a_1.xml", "https://oneclient.sfx.ms:8443/Win/Prod/a_1.xml",
                         "https://user@oneclient.sfx.ms/Win/Prod/a_1.xml", "https://oneclient.sfx.ms/Win/Prod/a_1.xml?x=1",
                         "https://oneclient.sfx.ms/Win/Prod/a_1.xml#x", "https://oneclient.sfx.ms/Win/Prod/a_1.json",
                         "https://oneclient.sfx.ms/Win/Prod/sub/a_1.xml", "https://oneclient.sfx.ms/Win/Installers/a_1.xml",
                         "https://oneclient.sfx.ms/Win/Prod/a 1.xml", "", "x" * 3000):
            with self.subTest(location=location[:60]):
                with self.assertRaises(ValueError):
                    provider.check_redirect(START, location)


class FetchFeedTests(unittest.TestCase):
    def fetch(self, *answers):
        stand_in, asked = serve(*answers)
        with mock.patch.object(provider, "open_request", side_effect=stand_in):
            return provider.fetch_feed(), asked

    def fails(self, fragment, *answers):
        stand_in, asked = serve(*answers)
        with mock.patch.object(provider, "open_request", side_effect=stand_in):
            with self.assertRaises(ProcessorError) as caught:
                provider.fetch_feed()
        self.assertIn(fragment, str(caught.exception))
        return asked

    def test_the_redirect_and_the_feed_as_on_2026_12_11(self):
        (body, address), asked = self.fetch(redirect(302, REDIRECT), FakeResponse(feed()))
        self.assertEqual(body, feed())
        self.assertEqual(address, REDIRECT)
        self.assertEqual(asked, [START, REDIRECT])

    def test_a_direct_answer_of_the_fixed_address_is_accepted(self):
        (body, address), asked = self.fetch(FakeResponse(feed()))
        self.assertEqual((body, address, asked), (feed(), START, [START]))

    def test_a_redirect_to_another_host_is_refused_and_not_fetched(self):
        asked = self.fails("not to https on oneclient.sfx.ms", redirect(302, "https://example.com/Win/Prod/a_1.xml"))
        self.assertEqual(asked, [START])

    def test_a_redirect_to_http_is_refused(self):
        self.fails("not to https on oneclient.sfx.ms", redirect(302, REDIRECT.replace("https:", "http:")))

    def test_a_second_redirect_is_refused(self):
        asked = self.fails("a second redirect is not followed", redirect(302, REDIRECT),
                           redirect(302, REDIRECT, url=REDIRECT))
        self.assertEqual(asked, [START, REDIRECT])

    def test_a_redirect_without_or_with_two_locations_is_refused(self):
        self.fails("0 Location headers", redirect(302))
        self.fails("2 Location headers", redirect(302, REDIRECT, REDIRECT))

    def test_a_status_that_is_neither_200_nor_a_redirect_is_refused(self):
        self.fails("answered 404", urllib.error.HTTPError(START, 404, "Not Found", headers(), io.BytesIO(b"")))
        self.fails("answered 500", redirect(302, REDIRECT),
                   urllib.error.HTTPError(REDIRECT, 500, "Error", headers(), io.BytesIO(b"")))
        self.fails("answered 204, not 200", FakeResponse(b"", status=204))

    def test_a_feed_larger_than_the_limit_is_refused_and_the_read_is_limited(self):
        big = FakeResponse(b"x" * (provider.MAX_FEED_BYTES + 10))
        self.fails("larger than", big)
        self.assertEqual(big.asked, [(provider.MAX_FEED_BYTES + 1,)])
        (body, _), _ = self.fetch(FakeResponse(b"x" * provider.MAX_FEED_BYTES))
        self.assertEqual(len(body), provider.MAX_FEED_BYTES)

    def test_a_failed_connection_is_a_processor_error(self):
        self.fails("could not be fetched", urllib.error.URLError("no route"))
        self.fails("could not be fetched", OSError("reset"))

    def test_the_real_opener_follows_no_redirect(self):
        self.assertIsNone(provider.NoRedirect().redirect_request(None, None, 302, "Found", {}, REDIRECT))


class _Redirecting(http.server.BaseHTTPRequestHandler):
    """Answers every GET with 302 to the address that the test sets, and counts the requests."""
    target = None
    paths = []

    def do_GET(self):
        type(self).paths.append(self.path)
        if self.path == "/followed":
            body = b"<root/>"
            self.send_response(200)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(302)
        self.send_header("Location", type(self).target)
        self.send_header("Content-Length", "0")
        self.end_headers()

    def log_message(self, *args):
        pass


class RealOpenerTests(unittest.TestCase):
    """The real open_request (build_opener(NoRedirect)) against a local server: a 302 is
    never followed by the library, whatever its target."""

    def setUp(self):
        _Redirecting.paths = []
        self.server = http.server.HTTPServer(("127.0.0.1", 0), _Redirecting)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()
        self.base = "http://127.0.0.1:%d" % self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def open(self, target):
        _Redirecting.target = target
        request = urllib.request.Request(self.base + "/feed")
        with self.assertRaises(urllib.error.HTTPError) as caught:
            with provider.open_request(request):
                pass
        caught.exception.close()
        return caught.exception

    def test_a_redirect_to_another_host_is_not_followed(self):
        # Same server, other name: a library that follows would ask it a second time.
        err = self.open("http://localhost:%d/followed" % self.server.server_address[1])
        self.assertEqual(err.code, 302)
        self.assertEqual(_Redirecting.paths, ["/feed"])

    def test_a_redirect_to_http_on_the_same_server_is_not_followed(self):
        err = self.open(self.base + "/followed")
        self.assertEqual(err.code, 302)
        self.assertEqual(err.headers.get("Location"), self.base + "/followed")
        self.assertEqual(_Redirecting.paths, ["/feed"])

    def test_fetch_feed_with_the_real_opener_refuses_the_redirect_after_one_request(self):
        _Redirecting.target = self.base + "/followed"
        with mock.patch.object(provider, "FEED_URL", self.base + "/feed"):
            with self.assertRaises(ProcessorError) as caught:
                provider.fetch_feed()
        self.assertIn("not to https on oneclient.sfx.ms", str(caught.exception))
        self.assertEqual(_Redirecting.paths, ["/feed"])


class MainTests(unittest.TestCase):
    def run_on(self, body, address=REDIRECT):
        with mock.patch.object(provider, "fetch_feed", return_value=(body, address)):
            return run_processor(PROVIDER, {})

    def test_the_outputs_of_the_copy(self):
        processor, messages = self.run_on(feed())
        self.assertEqual(processor.env["url"], URL)
        self.assertEqual(processor.env["version"], VERSION)
        self.assertEqual(processor.env["expected_sha256"], expected_hex())
        self.assertIn("Feed read from %s." % REDIRECT, messages)
        self.assertIn("Full rollout (throttle 100): version %s, %s" % (VERSION, URL), messages)
        self.assertIn("Not used: 2 staged update element(s) with throttle 50, 1.", messages)

    def test_the_declared_outputs_and_no_inputs(self):
        self.assertEqual(sorted(PROVIDER.output_variables), ["expected_sha256", "url", "version"])
        self.assertEqual(PROVIDER.input_variables, {})

    def test_no_output_is_set_when_the_feed_is_refused(self):
        processor, _ = new_processor(PROVIDER, {})
        with mock.patch.object(provider, "fetch_feed", return_value=(changed('throttle="100"', 'throttle="9"'), REDIRECT)):
            with self.assertRaises(ProcessorError) as caught:
                processor.main()
        self.assertIn("OneDrive's feed (%s): it has 0 update elements" % REDIRECT, str(caught.exception))
        for name in PROVIDER.output_variables:
            self.assertNotIn(name, processor.env)

    def test_the_constants(self):
        self.assertEqual(provider.FEED_URL, START)
        self.assertEqual(provider.REDIRECT_HOST, "oneclient.sfx.ms")
        self.assertEqual(provider.INSTALLER_HOST, "oneclient.sfx.ms")
        self.assertEqual(provider.MAX_REDIRECTS, 1)
        self.assertEqual(provider.FULL_ROLLOUT_THROTTLE, "100")
        self.assertEqual(provider.installer_url(VERSION), URL)


if __name__ == "__main__":
    unittest.main()
