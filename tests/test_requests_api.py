"""Execute the shipped Lua client in LuaJIT with simulated HTTP/TLS boundaries.

Run: python -m unittest discover -s tests -v
Dependencies: python -m pip install -r requirements-dev.txt
No calls to a real server; all credentials and responses are synthetic.
"""
import json
from pathlib import Path
import unittest
from urllib.parse import urlsplit, parse_qs

ROOT = Path(__file__).resolve().parents[1]
PLUGIN = ROOT / "koreader/plugins/bookorbitrequests.koplugin"
from lupa.luajit21 import LuaRuntime

KEY = "bok_" + "A" * 49


class ClientHarness:
    def __init__(self):
        self.lua = LuaRuntime(unpack_returned_tuples=True)
        self.status = 200
        self.raw = '{"items":[],"total":0}'
        self.content_type = "application/json"
        self.requests = []
        self.transmitted = []
        self.throw = False
        self.time = 100
        self.lua.globals().py_decode = self.decode
        self.lua.globals().py_encode = self.encode
        self.lua.globals().py_http = self.http
        self.lua.globals().py_time = lambda: self.time
        self.lua.execute('''
            null = {}
            tls_state = { names = {"books.example.com"}, chain_ok = true }
            tls_params = nil
            local raw_socket = {}
            function raw_socket:connect() return 1 end
            function raw_socket:settimeout() return 1 end
            function raw_socket:close() return 1 end
            local tls = {}
            function tls:sni(host) tls_state.sni = host; return 1 end
            function tls:settimeout() return 1 end
            function tls:close() tls_state.closed = true; return 1 end
            function tls:dohandshake()
                if tls_state.chain_ok then return 1 end
                return nil, "certificate verify failed"
            end
            function tls:getpeercertificate()
                return { extensions = function()
                    return { ["2.5.29.17"] = { dNSName = tls_state.names, iPAddress = tls_state.ips } }
                end }
            end
            package.preload["rapidjson"] = function()
                return { null = null, decode = py_decode, encode = py_encode }
            end
            package.preload["socket"] = function()
                return { tcp = function() return raw_socket end, gettime = py_time }
            end
            package.preload["ssl"] = function()
                return { wrap = function(sock, params) tls_params = params; return tls end }
            end
            package.preload["socket.http"] = function() return { request = py_http, PROXY = "saved-proxy" } end
            package.preload["socketutil"] = function()
                return { block_timeout=7, total_timeout=23,
                    set_timeout=function(self, block, total) self.block_timeout=block; self.total_timeout=total end }
            end
            package.preload["ltn12"] = function()
                return { source = { string = function(value)
                    local sent = false
                    return function() if not sent then sent = true; return value end end
                end } }
            end
        ''')
        self.null = self.lua.globals().null
        self.api = self.lua.execute((PLUGIN / "bookorbit_requests_api.lua").read_text(encoding="utf-8"))
        self.client = self.api.new(self.to_lua({"server_url": "https://books.example.com", "api_key": KEY}))

    def to_lua(self, value):
        if value is None:
            return self.lua.globals().null
        if isinstance(value, dict):
            return self.lua.table_from({k: self.to_lua(v) for k, v in value.items()})
        if isinstance(value, list):
            return self.lua.table_from([self.to_lua(v) for v in value])
        return value

    def from_lua(self, value):
        if hasattr(value, "items"):
            items = list(value.items())
            if all(isinstance(k, int) for k, _ in items):
                return [self.from_lua(value[i]) for i in range(1, len(items) + 1)]
            return {k: self.from_lua(v) for k, v in items}
        return value

    def decode(self, raw):
        return self.to_lua(json.loads(raw))

    def encode(self, value, _opts=None):
        return json.dumps(self.from_lua(value), ensure_ascii=False)

    def http(self, request):
        self.requests.append(request)
        assert self.lua.eval('require("socket.http").PROXY') is None
        assert request["redirect"] is False
        parsed = urlsplit(request["url"])
        conn = request["create"]()
        connected = conn.connect(conn, parsed.hostname, parsed.port or 443)
        if isinstance(connected, tuple) and connected[0] is None:
            return connected
        if self.throw:
            raise RuntimeError("SENSITIVE ERROR " + KEY)
        body = request["source"]() if request["source"] else None
        self.transmitted.append({"url": request["url"], "method": request["method"],
                                 "headers": self.from_lua(request["headers"]),
                                 "body": json.loads(body) if body else None})
        # Deliberately split HTTP chunks through SSE lines and UTF-8 strings.
        for start in range(0, len(self.raw), 97):
            accepted = request["sink"](self.raw[start:start + 97], None)
            if isinstance(accepted, tuple) and accepted[0] is None:
                return accepted
        request["sink"](None, None)
        return 1, self.status, self.to_lua({"content-type": self.content_type})

    def call(self, name, arg=None):
        method = self.client[name]
        result = method(self.client, self.to_lua(arg)) if arg is not None else method(self.client)
        if isinstance(result, tuple):
            return result
        return result, None

    def response(self, value, status=200):
        self.raw = json.dumps(value)
        self.status = status


class RequestApiTests(unittest.TestCase):
    def setUp(self):
        self.h = ClientHarness()

    def test_https_origin_normalization_and_rejections(self):
        normalize = self.h.api.normalizeServerUrl
        self.assertEqual(normalize(" https://Books.Example.com:443/api/v1/koreader/ "), "https://books.example.com:443")
        for url in ["http://books.example.com", "https://user:pass@books.example.com", "https://books.example.com?x=1",
                    "https://books.example.com#frag", "https://books.example.com/other", "https://books.example.com:0",
                    "https://books.example.com:65536", "https://books.example.com\\@evil.example", "https://bad..example"]:
            self.assertIsNone(normalize(url), url)

    def test_reject_unconfigured_without_transport(self):
        self.h.client = self.h.api.new(self.h.to_lua({"server_url": "http://example.com", "api_key": KEY}))
        result, err = self.h.call("test")
        self.assertIsNone(result)
        self.assertIn("HTTPS", err)
        self.assertEqual(self.h.requests, [])

    def test_chain_san_and_hostname_enforced_before_headers(self):
        self.h.lua.globals().tls_state.names = self.h.to_lua(["wrong.example.com"])
        result, err = self.h.call("test")
        self.assertIsNone(result)
        self.assertIn("securely", err)
        self.assertEqual(self.h.transmitted, [])
        self.assertEqual(self.h.lua.globals().tls_params.verify, "peer")
        self.assertEqual(self.h.lua.globals().tls_params.cafile, "data/ca-bundle.crt")
        self.assertEqual(self.h.lua.globals().tls_state.sni, "books.example.com")

    def test_chain_failure_prevents_transmission(self):
        self.h.lua.globals().tls_state.chain_ok = False
        self.assertIsNone(self.h.call("test")[0])
        self.assertEqual(self.h.transmitted, [])

    def test_wildcard_only_matches_single_dns_label(self):
        self.h.lua.globals().tls_state.names = self.h.to_lua(["*.example.com"])
        self.assertTrue(self.h.call("test")[0])
        for name in ["*.com", "*.*.com", "books.example.com\x00.evil.com"]:
            self.h.lua.globals().tls_state.names = self.h.to_lua([name])
            self.assertIsNone(self.h.call("test")[0])
        self.h.client.server_url = "https://deep.books.example.com"
        self.h.lua.globals().tls_state.names = self.h.to_lua(["*.example.com"])
        self.assertIsNone(self.h.call("test")[0])

    def test_test_connection_uses_read_only_list_with_key_and_restores_state(self):
        self.assertTrue(self.h.call("test")[0])
        req = self.h.transmitted[0]
        self.assertEqual(req["method"], "GET")
        self.assertEqual(req["headers"]["X-Api-Key"], KEY)
        self.assertNotIn("Authorization", req["headers"])
        self.assertNotIn("x-auth-key", req["headers"])
        query = parse_qs(urlsplit(req["url"]).query)
        self.assertEqual(query["limit"], ["1"])
        self.assertEqual(self.h.lua.eval('require("socket.http").PROXY'), "saved-proxy")
        self.assertEqual(self.h.lua.eval('require("socketutil").block_timeout'), 7)
        self.assertEqual(self.h.lua.eval('require("socketutil").total_timeout'), 23)

    def test_redirect_does_not_follow_or_send_second_request(self):
        self.h.status = 302
        result, err = self.h.call("test")
        self.assertIsNone(result)
        self.assertIn("redirected", err)
        self.assertEqual(len(self.h.requests), 1)

    def test_transport_errors_are_static_and_state_restored(self):
        self.h.throw = True
        result, err = self.h.call("test")
        self.assertIsNone(result)
        self.assertNotIn(KEY, err)
        self.assertNotIn("SENSITIVE", err)
        self.assertEqual(self.h.lua.eval('require("socket.http").PROXY'), "saved-proxy")
        self.assertEqual(self.h.lua.eval('require("socketutil").total_timeout'), 23)

    def test_http_error_does_not_reflect_secret_or_server_html(self):
        for status, expected in [(401, "expired"), (403, "permission"), (500, "HTTP 500")]:
            self.h.response({"message": "secret " + KEY}, status)
            result, err = self.h.call("test")
            self.assertIsNone(result)
            self.assertIn(expected, err)
            self.assertNotIn(KEY, err)

    def test_bounded_response(self):
        self.h.raw = "x" * (2 * 1024 * 1024 + 1)
        result, err = self.h.call("test")
        self.assertIsNone(result)
        self.assertIn("too much data", err)

    def test_sse_multiline_crlf_nulls_duplicates_and_status(self):
        self.h.content_type = "text/event-stream; charset=utf-8"
        self.h.raw = ': hello\r\nevent: provider-status\r\ndata: {"provider":"slow","outcome":"timeout"}\r\n\r\n'
        self.h.raw += 'data: {"provider":"google","providerId":"abc",\r\ndata: "title":"Café", "authors":["Author"],"isbn13":null}\r\n\r\n'
        self.h.raw += 'data: {"provider":"google","providerId":"abc","title":"Café"}'
        result, err = self.h.call("search", {"title": "Café & paper", "author": "A/B"})
        self.assertIsNone(err)
        self.assertEqual(len(result), 1)
        self.assertEqual(result[1].title, "Café")
        self.assertIsNone(result[1].isbn13)
        query = parse_qs(urlsplit(self.h.transmitted[0]["url"]).query)
        self.assertEqual(query["title"], ["Café & paper"])
        self.assertEqual(query["author"], ["A/B"])
        self.assertEqual(query["mediaKind"], ["ebook"])

    def test_search_distinguishes_no_match_from_provider_failure(self):
        self.h.content_type = "text/event-stream"
        self.h.raw = ": keepalive\n\n"
        result, err = self.h.call("search", {"title": "Unknown"})
        self.assertEqual(len(result), 0)
        self.assertIsNone(err)
        self.h.raw = 'event: provider-status\ndata: {"outcome":"success"}\n\n'
        result, err = self.h.call("search", {"title": "Unknown"})
        self.assertEqual(len(result), 0)
        self.assertIsNone(err)
        self.h.raw = 'event: provider-status\ndata: {"outcome":"failed"}\n\n'
        result, err = self.h.call("search", {"title": "Unknown"})
        self.assertIsNone(result)
        self.assertIn("providers", err)

    def test_bad_sse_and_wrong_content_type_are_rejected(self):
        self.h.content_type = "text/event-stream"
        self.h.raw = "data: not json\n\n"
        self.assertIsNone(self.h.call("search", {"title": "Book"})[0])
        self.h.content_type = "text/html"
        self.h.raw = "<html>login</html>"
        self.assertIsNone(self.h.call("search", {"title": "Book"})[0])

    def test_availability_mapping_null_scrubbing_and_limit(self):
        self.h.response([{"ownedBookId": None, "existingRequestId": 15, "existingRequestStatus": "pending", "alreadySubscribed": False}])
        candidate = {"displayTitle": "Display", "title": "Raw", "authors": ["First", "Second"], "provider": "google", "providerId": "x", "isbn13": "123"}
        result, err = self.h.call("availability", [candidate])
        self.assertIsNone(err)
        self.assertIsNone(result[1].ownedBookId)
        self.assertFalse(result[1].alreadySubscribed)
        item = self.h.transmitted[-1]["body"]["items"][0]
        self.assertEqual(item, {"title": "Display", "author": "First", "providerKey": "google", "providerId": "x", "isbn13": "123", "mediaKind": "ebook"})
        count = len(self.h.requests)
        self.assertIsNone(self.h.call("availability", [candidate] * 51)[0])
        self.assertEqual(len(self.h.requests), count)

    def test_create_maps_only_safe_ebook_fields(self):
        self.h.response({"request": {"id": 42, "status": "pending"}, "subscribed": True})
        candidate = {"title": "Book", "authors": ["Author"], "provider": "google", "providerId": "abc", "publishedYear": 2024,
                     "language": "de", "userId": 1, "selfServe": True, "targetLibraryId": 999, "api_key": KEY, "mediaKind": "audiobook"}
        result, err = self.h.call("create", candidate)
        self.assertIsNone(err)
        self.assertTrue(result.subscribed)
        body = self.h.transmitted[-1]["body"]
        self.assertEqual(body, {"title": "Book", "authors": ["Author"], "providerKey": "google", "providerId": "abc",
                               "publishedYear": 2024, "mediaKind": "ebook", "preferredFormats": ["epub"]})

    def test_long_unicode_metadata_stays_valid_utf8_and_within_dto(self):
        self.h.response({"request": {"id": 42}, "subscribed": False})
        result, err = self.h.call("create", {"title": "é" * 300, "authors": ["A" * 300] * 70, "publishedYear": 10000})
        self.assertIsNone(err)
        body = self.h.transmitted[-1]["body"]
        self.assertLessEqual(len(body["title"].encode()), 500)
        self.assertEqual(len(body["authors"]), 50)
        self.assertEqual(len(body["authors"][0]), 255)
        self.assertNotIn("publishedYear", body)

    def test_list_pagination_and_validation(self):
        self.h.response({"items": [{"id": 4, "title": "Book", "matchedBookId": None}], "total": 51})
        result, err = self.h.call("list", {"page": 3, "limit": 20})
        self.assertIsNone(err)
        self.assertEqual(result.total, 51)
        self.assertIsNone(result["items"][1].matchedBookId)
        query = parse_qs(urlsplit(self.h.transmitted[-1]["url"]).query)
        self.assertEqual(query["page"], ["3"])
        self.assertEqual(query["limit"], ["20"])
        self.h.response({"wrong": []})
        self.assertIsNone(self.h.call("list", {"page": 1})[0])


if __name__ == "__main__":
    unittest.main(verbosity=2)
