"""Tests for the parts of bedroom_pi.py that don't need a Pi.

Run from the pi folder: python3 -m unittest discover tests
Needs Python 3.11 or newer. Doesn't play audio or touch Bluetooth.
"""

import hashlib
import hmac
import http.client
import json
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))
import bedroom_pi  # noqa: E402

KEY = "00112233445566778899aabbccddeeff"  # made-up key for the tests gitleaks:allow


def sign(ts, method, path, body, key=KEY):
    message = f"{ts}\n{method}\n{path}\n{body}".encode()
    return hmac.new(key.encode(), message, hashlib.sha256).hexdigest()


class SignerTest(unittest.TestCase):
    def setUp(self):
        self.now = 1_800_000_000
        self.signer = bedroom_pi.Signer(KEY, clock=lambda: self.now)

    def query(self, ts, sig):
        return {"ts": [str(ts)], "sig": [sig]}

    def test_accepts_a_good_signature(self):
        sig = sign(self.now, "POST", "/meditation", '{"a":1}')
        self.assertIsNone(self.signer.check("POST", "/meditation", self.query(self.now, sig), '{"a":1}'))

    def test_rejects_a_changed_body(self):
        sig = sign(self.now, "POST", "/meditation", '{"a":1}')
        self.assertIsNotNone(self.signer.check("POST", "/meditation", self.query(self.now, sig), '{"a":2}'))

    def test_rejects_a_changed_path_or_method(self):
        sig = sign(self.now, "POST", "/meditation", "")
        self.assertIsNotNone(self.signer.check("POST", "/meditations", self.query(self.now, sig), ""))
        self.assertIsNotNone(self.signer.check("GET", "/meditation", self.query(self.now, sig), ""))

    def test_rejects_the_wrong_key(self):
        sig = sign(self.now, "GET", "/status", "", key="ffeeddccbbaa99887766554433221100")
        self.assertIsNotNone(self.signer.check("GET", "/status", self.query(self.now, sig), ""))

    def test_rejects_an_old_or_future_request(self):
        for ts in (self.now - 121, self.now + 121):
            sig = sign(ts, "GET", "/status", "")
            self.assertIsNotNone(self.signer.check("GET", "/status", self.query(ts, sig), ""))
        ts = self.now - 100
        self.assertIsNone(self.signer.check("GET", "/status", self.query(ts, sign(ts, "GET", "/status", "")), ""))

    def test_rejects_a_repeated_request(self):
        sig = sign(self.now, "POST", "/meditation", "{}")
        self.assertIsNone(self.signer.check("POST", "/meditation", self.query(self.now, sig), "{}"))
        self.assertEqual(self.signer.check("POST", "/meditation", self.query(self.now, sig), "{}"), "repeat")

    def test_says_why(self):
        sig = sign(self.now - 500, "GET", "/status", "")
        self.assertEqual(self.signer.check("GET", "/status", self.query(self.now - 500, sig), ""), "clock")
        sig = sign(self.now, "GET", "/status", "", key="ff" * 16)
        self.assertEqual(self.signer.check("GET", "/status", self.query(self.now, sig), ""), "key")

    def test_rejects_missing_or_garbled_fields(self):
        self.assertIsNotNone(self.signer.check("GET", "/status", {}, ""))
        self.assertIsNotNone(self.signer.check("GET", "/status", {"ts": ["x"], "sig": ["y"]}, ""))

    def test_accepts_an_uppercase_signature(self):
        sig = sign(self.now, "GET", "/status", "").upper()
        self.assertIsNone(self.signer.check("GET", "/status", self.query(self.now, sig), ""))


class HelpersTest(unittest.TestCase):
    def test_clean_title(self):
        self.assertEqual(bedroom_pi.clean_title("Rain | Night\n(2 of 3)", "x"), "Rain Night")
        self.assertEqual(bedroom_pi.clean_title(None, "file name"), "file name")
        self.assertEqual(bedroom_pi.clean_title("   ", "fallback"), "fallback")

    def test_config_defaults(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.toml"
            path.write_text('[api]\nkey = "abc"\n')
            config = bedroom_pi.load_config(path)
        self.assertEqual(config["api"]["port"], 8080)
        self.assertEqual(config["bluetooth"]["headphones"], [])

    def test_example_config_loads(self):
        example = Path(bedroom_pi.__file__).parent / "config.example.toml"
        config = bedroom_pi.load_config(example)
        self.assertIn("[YOUR", config["api"]["key"])


class ServerTest(unittest.TestCase):
    """Runs the real HTTP handler, with the audio commands switched off."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        tmp = Path(self.tmp.name)
        self.saved = (bedroom_pi.ART_DIR, bedroom_pi.run)
        bedroom_pi.ART_DIR = tmp / "art"
        bedroom_pi.run = lambda *a, **k: ""
        (tmp / "Music").mkdir()

        config = {
            "api": {"key": KEY, "port": 0},
            "meditations": {"music_dir": str(tmp / "Music"), "volume": 50, "art_size": 150},
            "bluetooth": {"headphones": []},
        }
        self.app = bedroom_pi.App(config)
        self.app.meditations.items = {"abcd1234": ("a.mp3", "A title")}
        self.app.meditations.version = "v1"
        bedroom_pi.ART_DIR.mkdir(exist_ok=True)
        (bedroom_pi.ART_DIR / "abcd1234.jpg").write_bytes(b"jpeg")
        self.server = bedroom_pi.Server(("127.0.0.1", 0), bedroom_pi.make_handler(self.app))
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.port = self.server.server_address[1]

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        bedroom_pi.ART_DIR, bedroom_pi.run = self.saved
        self.tmp.cleanup()

    def request(self, method, path, body="", signed=True, key=KEY):
        url = path
        if signed:
            ts = int(time.time())
            url += f"?ts={ts}&sig={sign(ts, method, path, body, key)}"
        conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
        conn.request(method, url, body=body.encode() if body else None)
        response = conn.getresponse()
        data = response.read()
        conn.close()
        return response.status, data

    def test_status_needs_a_signature(self):
        self.assertEqual(self.request("GET", "/status", signed=False)[0], 401)
        self.assertEqual(self.request("GET", "/status", key="ff" * 16)[0], 401)
        status, data = self.request("GET", "/status")
        self.assertEqual(status, 200)
        reply = json.loads(data)
        self.assertEqual(reply["list"], self.app.meditations.list_version())

    def test_meditation_list(self):
        status, data = self.request("GET", "/meditations")
        reply = json.loads(data)
        self.assertEqual(status, 200)
        self.assertEqual(reply["items"], "abcd1234|A title")
        self.assertTrue(reply["art_url"].endswith("/art/{id}.jpg"))

    def test_order_is_shuffled_and_changes_at_noon(self):
        m = self.app.meditations
        m.items = {f"id{n:03}": (f"{n}.mp3", f"Title {n:03}") for n in range(50)}
        nights = iter(["2026-12-01", "2026-12-01", "2026-12-02"])
        m.night = lambda: next(nights)
        first, again, tomorrow = m.ordered(), m.ordered(), m.ordered()
        self.assertEqual(first, again)
        self.assertNotEqual(first, tomorrow)
        self.assertNotEqual(first, sorted(first, key=lambda kv: kv[1][1]))
        self.assertEqual(sorted(first), sorted(tomorrow))

    def test_list_version_changes_at_noon(self):
        m = self.app.meditations
        m.night = lambda: "2026-12-01"
        before = m.list_version()
        m.night = lambda: "2026-12-02"
        self.assertNotEqual(before, m.list_version())

    def test_art_needs_no_signature(self):
        self.assertEqual(self.request("GET", "/art/abcd1234.jpg", signed=False), (200, b"jpeg"))
        self.assertEqual(self.request("GET", "/art/ffffffff.jpg", signed=False)[0], 404)
        self.assertEqual(self.request("GET", "/art/../config.toml", signed=False)[0], 401)

    def test_repeated_request_is_403_not_401(self):
        ts = int(time.time())
        url = f"/status?ts={ts}&sig={sign(ts, 'GET', '/status', '')}"
        for expected in (200, 403):
            conn = http.client.HTTPConnection("127.0.0.1", self.port, timeout=5)
            conn.request("GET", url)
            self.assertEqual(conn.getresponse().status, expected)
            conn.close()

    def test_bad_body_is_refused(self):
        self.assertEqual(self.request("POST", "/meditation", "not json")[0], 400)
        self.assertEqual(self.request("POST", "/meditation", "[1, 2]")[0], 400)

    def test_alarm_requests_are_gone(self):
        # The alarm plays through Home Assistant now, not the Pi.
        for path in ("/alarm", "/alarm/ring", "/alarm/stop"):
            self.assertEqual(self.request("POST", path, "{}")[0], 404)
        self.assertEqual(self.request("GET", "/alarm-sound.mp3", signed=False)[0], 401)

    def test_unknown_action_and_path(self):
        self.assertEqual(self.request("POST", "/meditation", '{"action": "explode"}')[0], 400)
        self.assertEqual(self.request("POST", "/nothing", "{}")[0], 404)

    def test_meditation_command_replies_right_away(self):
        status, _ = self.request("POST", "/meditation", '{"action": "pause"}')
        self.assertEqual(status, 202)


if __name__ == "__main__":
    unittest.main()
