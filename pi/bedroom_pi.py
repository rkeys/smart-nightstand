#!/usr/bin/env python3
"""Bedroom Pi: the morning alarm and bedtime meditations.

The nightstand knob is the controller and screen; this script does the
audio. The knob talks to it directly over the home network (HTTP on port
8080). Home Assistant isn't involved, so the alarm and meditations keep
working when Home Assistant is down.

Every request from the knob is signed with the pairing key that install.sh
made (see "Requests" below). Requests without a valid signature are refused.
Only album art and the alarm sound are served without one, so that a
speaker in Home Assistant can play the sound.

Alarm: the knob sends its alarm time and on/off state (POST /alarm) when
they change and once a minute. The Pi saves them and, if a speaker is
plugged into it, rings at that time from its own clock, so the alarm still
goes off if Wi-Fi or the knob is down. The knob also sends /alarm/ring when
its alarm goes off, as a backup; the Pi rings once either way. The speaker
stays muted except while the alarm rings.

Meditations: the audio files in ~/Music are listed for the knob's meditation
page (GET /meditations), with album art. POST /meditation connects the
headphones and plays, pauses, resumes, or sets their volume. Playback only
starts if the headphones connect, and pauses if they disconnect, so nothing
plays out loud. The queue holds every meditation in the knob's order, and
single mode is turned on before each play or resume, so a meditation stops
when it ends instead of moving on to the next one. Next and previous (from
the headphones' buttons) still move through the queue.

Requests: the knob adds ?ts=<unix time>&sig=<hex> to the URL, where sig is
HMAC-SHA256(key, "<ts>\\n<METHOD>\\n<path>\\n<body>"). The Pi accepts a
request only if ts is within two minutes of its own clock and the same
signature hasn't been used before, so a captured request can't be sent
again later. A wrong key gets 401; a stale or repeated request gets 403.
"""

import datetime as dt
import hashlib
import hmac
import http.server
import io
import json
import math
import random
import re
import signal
import socket
import socketserver
import subprocess
import sys
import threading
import time
import tomllib
import urllib.parse
from pathlib import Path

HERE = Path(__file__).resolve().parent
CONFIG_FILE = HERE / "config.toml"
STATE_FILE = HERE / "state.json"
ART_DIR = HERE / "art"

AUDIO_TYPES = {".mp3", ".m4a", ".flac", ".ogg", ".opus", ".wav"}
# Ring an alarm the Pi missed (for example it was restarting) only if it's
# at most this late.
LATE_WINDOW = dt.timedelta(minutes=30)
# How far the knob's clock and the Pi's may differ for a signed request.
MAX_CLOCK_DIFFERENCE = 120  # seconds
MAX_BODY = 4096  # bytes


def load_config(path=CONFIG_FILE):
    config = tomllib.loads(path.read_text())
    api = config.setdefault("api", {})
    alarm = config.setdefault("alarm", {})
    meditations = config.setdefault("meditations", {})
    bluetooth = config.setdefault("bluetooth", {})
    api.setdefault("port", 8080)
    alarm.setdefault("speaker_sink", "")
    alarm.setdefault("sound", "~/alarm.mp3")
    alarm.setdefault("volume", 60)
    alarm.setdefault("max_minutes", 10)
    meditations.setdefault("music_dir", "~/Music")
    meditations.setdefault("volume", 50)
    meditations.setdefault("art_size", 150)
    bluetooth.setdefault("headphones", [])
    return config


def run(*cmd, timeout=30, input=None):
    try:
        return subprocess.run(cmd, capture_output=True, text=True,
                              timeout=timeout, input=input).stdout
    except (OSError, subprocess.TimeoutExpired) as e:
        print(f"{cmd[0]} failed: {e}", file=sys.stderr)
        return ""


def headphone_sink():
    for line in run("pactl", "list", "short", "sinks").splitlines():
        fields = line.split("\t")
        if len(fields) > 1 and fields[1].startswith("bluez_output"):
            return fields[1]
    return None


def stop_at_end():
    """Single mode, so playback stops when the meditation ends.

    Set before every play and resume in case something else turned it off.
    "on", not "oneshot", which turns itself off after one track. Repeat must
    be off too, or single mode plays the same meditation again.
    """
    run("mpc", "single", "on")
    run("mpc", "repeat", "off")


def sink_volume(sink):
    """A sink's volume in percent (left channel), or None."""
    match = re.search(r"(\d+)%", run("pactl", "get-sink-volume", sink))
    return int(match.group(1)) if match else None


def mpd_status():
    """(state, file) where state is playing, paused or stopped."""
    lines = run("mpc", "-f", "%file%", "status").splitlines()
    if len(lines) >= 2 and lines[1].startswith("["):
        return lines[1][1:lines[1].index("]")], lines[0]
    return "stopped", None


def meditation_id(path):
    """Short ID that stays the same as long as the file isn't renamed."""
    return hashlib.sha1(path.encode()).hexdigest()[:8]


def local_ip():
    """This Pi's address on the home network."""
    s = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
    try:
        s.connect(("192.0.2.1", 1))  # nothing is sent; this just picks a route
        return s.getsockname()[0]
    except OSError:
        return socket.gethostname() + ".local"
    finally:
        s.close()


class Signer:
    """Checks the knob's request signatures."""

    def __init__(self, key, clock=time.time):
        self.key = key.encode()
        self.clock = clock
        self.lock = threading.Lock()
        self.used = {}  # signature -> time it was used

    def sign(self, ts, method, path, body):
        message = f"{ts}\n{method}\n{path}\n{body}".encode()
        return hmac.new(self.key, message, hashlib.sha256).hexdigest()

    def check(self, method, path, query, body):
        """None if the request is signed with the pairing key and fresh.

        Otherwise why not: "key" (missing or wrong signature, so probably
        the wrong pairing key), "clock" (the knob's clock is off) or "repeat"
        (this exact request was already used).
        """
        try:
            ts = query["ts"][0]
            sig = query["sig"][0].lower()
            age = abs(self.clock() - int(ts))
        except (KeyError, IndexError, ValueError):
            return "key"
        if not hmac.compare_digest(sig, self.sign(ts, method, path, body)):
            return "key"
        if age > MAX_CLOCK_DIFFERENCE:
            return "clock"
        with self.lock:
            now = self.clock()
            self.used = {s: t for s, t in self.used.items()
                         if now - t <= 2 * MAX_CLOCK_DIFFERENCE}
            if sig in self.used:
                return "repeat"
            self.used[sig] = now
        return None


class Alarm:
    def __init__(self, config):
        self.config = config["alarm"]
        self.speaker = self.config["speaker_sink"]
        self.sound = Path(self.config["sound"]).expanduser()
        self.max_ring = dt.timedelta(minutes=self.config["max_minutes"])
        self.lock = threading.Lock()
        self.player = None
        self.ring_started = None
        saved = json.loads(STATE_FILE.read_text()) if STATE_FILE.exists() else {}
        self.time = saved.get("time")  # "HH:MM:SS" from the knob
        self.enabled = saved.get("enabled", False)
        self.rang_for = saved.get("rang_for")  # ISO datetime of the last alarm rung
        self.last_alarm = saved.get("last_alarm")  # ISO datetime it actually rang

    def save(self):
        STATE_FILE.write_text(json.dumps({
            "time": self.time,
            "enabled": self.enabled,
            "rang_for": self.rang_for,
            "last_alarm": self.last_alarm,
        }))

    def status(self):
        return {
            "time": self.time,
            "enabled": self.enabled,
            "ringing": self.player is not None,
            "last": self.last_alarm,
            "speaker": bool(self.speaker),
        }

    def speaker_mute(self, muted):
        if self.speaker:
            run("pactl", "set-sink-mute", self.speaker, "1" if muted else "0")

    def latest_occurrence(self, now):
        """The most recent alarm datetime at or before now, today or yesterday."""
        if not self.time:
            return None
        t = dt.time.fromisoformat(self.time)
        today = dt.datetime.combine(now.date(), t)
        return today if today <= now else today - dt.timedelta(days=1)

    def set_config(self, data):
        dt.time.fromisoformat(data["time"])  # reject anything that isn't a time
        with self.lock:
            changed = (data["time"], bool(data["enabled"])) != (self.time, self.enabled)
            if not changed:
                return  # the knob re-sends every minute
            self.time = data["time"]
            self.enabled = bool(data["enabled"])
            # Only ring for future alarms: setting the alarm to 6:50 at 7:00
            # shouldn't ring right away.
            self.rang_for = self.latest_occurrence(dt.datetime.now()).isoformat()
            self.save()

    def scheduled(self):
        """The knob's alarm went off. Ring unless the Pi's own timer already did."""
        # A few seconds of slack in case the Pi's clock is slightly behind.
        self.ring(self.latest_occurrence(dt.datetime.now() + dt.timedelta(seconds=30)))

    def check_timer(self):
        now = dt.datetime.now()
        occurrence = self.latest_occurrence(now)
        if self.enabled and occurrence and now <= occurrence + LATE_WINDOW:
            self.ring(occurrence)

    def ring(self, occurrence=None):
        """Ring now. With an occurrence, ring only once for that alarm."""
        with self.lock:
            if self.player or (occurrence and occurrence.isoformat() == self.rang_for):
                return
            if occurrence:
                self.rang_for = occurrence.isoformat()
            self.last_alarm = dt.datetime.now().astimezone().isoformat()
            self.save()
            # Stop a meditation so it isn't still playing in the headphones.
            run("mpc", "stop")
            if not self.speaker:
                return  # the alarm plays on a speaker in Home Assistant instead
            self.speaker_mute(False)
            run("pactl", "set-sink-volume", self.speaker, f"{self.config['volume']}%")
            try:
                self.player = subprocess.Popen([
                    "mpv", "--no-video", "--really-quiet", "--loop-file=inf",
                    f"--audio-device=pulse/{self.speaker}", str(self.sound),
                ])
                self.ring_started = time.monotonic()
            except OSError as e:
                print(f"Couldn't play the alarm: {e}", file=sys.stderr)

    def stop(self):
        with self.lock:
            if not self.player:
                return
            self.player.terminate()
            self.player.wait()
            self.player = None
            self.speaker_mute(True)

    def tick(self):
        if self.player and (
            self.player.poll() is not None
            or time.monotonic() - self.ring_started > self.max_ring.total_seconds()
        ):
            self.stop()
        self.check_timer()

    def looped_sound(self):
        """The alarm MP3 repeated to last max_minutes, for a speaker in HA.

        Speakers play a URL once, so the file itself is made long enough.
        MP3 files can be joined end to end once their tags are removed.
        """
        data = strip_mp3_tags(self.sound.read_bytes())
        seconds = mp3_seconds(self.sound) or 10
        repeats = max(1, min(600, math.ceil(self.max_ring.total_seconds() / seconds)))
        return data, repeats


def strip_mp3_tags(data):
    """MP3 audio without its ID3 tags, so copies can be joined."""
    if data[:3] == b"ID3" and len(data) > 10:
        size = 0
        for b in data[6:10]:
            size = (size << 7) | (b & 0x7F)
        footer = 10 if data[5] & 0x10 else 0
        data = data[10 + size + footer:]
    if len(data) >= 128 and data[-128:-125] == b"TAG":
        data = data[:-128]
    return data


def mp3_seconds(path):
    try:
        import mutagen
        return mutagen.File(path).info.length
    except Exception:
        return None


class Meditations:
    def __init__(self, config):
        self.music_dir = Path(config["meditations"]["music_dir"]).expanduser()
        self.start_volume = config["meditations"]["volume"]
        self.art_size = config["meditations"]["art_size"]
        self.headphones = config["bluetooth"]["headphones"]
        self.lock = threading.Lock()
        self.command_lock = threading.Lock()  # one knob press at a time
        self.scan_lock = threading.Lock()
        self.items = {}  # id -> (path relative to music_dir, title)
        self.signature = None
        self.version = ""  # changes whenever the list does
        self.connecting = False
        self.last = ("stopped", None)  # MPD's (state, file) at the last change
        self.current = {"state": "stopped", "id": None, "title": None, "volume": None}
        ART_DIR.mkdir(exist_ok=True)

    def scan(self):
        """Re-read the music folder if files were added, removed or changed."""
        if not self.scan_lock.acquire(blocking=False):
            return  # a scan is already running
        try:
            self._scan()
        finally:
            self.scan_lock.release()

    def _scan(self):
        files = sorted(
            p for p in self.music_dir.rglob("*")
            # rsync writes partial files under hidden names
            if p.suffix.lower() in AUDIO_TYPES and not p.name.startswith(".")
        )
        signature = [(str(p), p.stat().st_mtime) for p in files]
        if signature == self.signature:
            return
        items = {}
        for p in files:
            rel = str(p.relative_to(self.music_dir))
            item_id = meditation_id(rel)
            art_path = ART_DIR / f"{item_id}.jpg"
            title, art = read_tags(p)
            items[item_id] = (rel, title)
            if not art_path.exists() or art_path.stat().st_mtime < p.stat().st_mtime:
                save_art(art, art_path, self.art_size)
        for old in ART_DIR.glob("*.jpg"):
            if old.stem not in items:
                old.unlink()
        with self.lock:
            self.items = items
            self.signature = signature
            self.version = hashlib.sha1(
                json.dumps(sorted((i, t) for i, (_, t) in items.items())).encode()
            ).hexdigest()[:8]

    def ordered(self):
        """[(id, (path, title))] sorted by title: the knob's and the queue's order."""
        with self.lock:
            return sorted(self.items.items(), key=lambda kv: kv[1][1].lower())

    def listing(self, base_url):
        return {
            "version": self.version,
            # One "id|title" line per meditation, sorted by title.
            "items": "\n".join(f"{i}|{title}" for i, (_, title) in self.ordered()),
            "art_url": f"{base_url}/art/{{id}}.jpg",
        }

    def refresh(self):
        """Update what /status reports. Called whenever something changes."""
        state, path = mpd_status()
        if self.connecting:
            state = "connecting"
        item_id = meditation_id(path) if path else None
        with self.lock:
            title = self.items.get(item_id, (None, None))[1]
        sink = headphone_sink()
        self.current = {
            "state": state,
            "id": item_id if title else None,
            "title": title,
            # The headphones' volume in percent, or None when they aren't connected.
            "volume": sink_volume(sink) if sink else None,
        }

    def command(self, data):
        with self.command_lock:
            try:
                self._command(data)
            except Exception as e:
                print(f"Meditation command failed: {e}", file=sys.stderr)
            finally:
                self.refresh()

    def _command(self, data):
        action, item_id = data["action"], data.get("id") or None
        state, path = mpd_status()
        if action == "press":
            if state == "playing":
                action = "pause"
            elif state == "paused" and path and meditation_id(path) == item_id:
                action = "resume"
            else:
                action = "play"
        if action == "pause":
            run("mpc", "pause")
        elif action == "resume":
            stop_at_end()
            run("mpc", "play")
        elif action == "stop":
            run("mpc", "stop")
        elif action == "play":
            self.play(item_id)

    def play(self, item_id):
        with self.lock:
            if item_id not in self.items:
                if not self.items:
                    return
                item_id = random.choice(list(self.items))
            path = self.items[item_id][0]
        # Switching mid-play keeps the volume you've set; starting from
        # silence resets it.
        starting = mpd_status()[0] != "playing"
        sink = self.connect_headphones()
        if not sink:
            return
        queue = self.fill_queue()
        stop_at_end()
        if starting:
            # With Bluetooth headphones, the sink volume is the headphones'
            # own volume. MPD's volume scales on top of it, so keep that at 100.
            run("pactl", "set-sink-volume", sink, f"{self.start_volume}%")
            run("mpc", "volume", "100")
        if path in queue:
            # Jumping within the queue switches straight over, even mid-play.
            run("mpc", "play", str(queue.index(path) + 1))
        else:
            print(f"{path} isn't in MPD's library yet", file=sys.stderr)

    def fill_queue(self):
        """Make the queue every meditation in the knob's order; return it.

        Only rebuilt when files were added or removed, so switching between
        meditations doesn't clear it.
        """
        wanted = [path for _, (path, _) in self.ordered()]
        queue = run("mpc", "-f", "%file%", "playlist").splitlines()
        if queue != wanted:
            run("mpc", "update", "--wait", timeout=120)  # pick up new files first
            run("mpc", "clear")
            run("mpc", "add", input="\n".join(wanted) + "\n")
            queue = run("mpc", "-f", "%file%", "playlist").splitlines()
        return queue

    def connect_headphones(self):
        """Connect the headphones if needed; return their sink name, or None."""
        sink = headphone_sink()
        if not sink:
            self.connecting = True
            self.refresh()
            try:
                for mac in self.headphones:
                    run("bluetoothctl", "connect", mac, timeout=20)
                    for _ in range(10):
                        sink = headphone_sink()
                        if sink:
                            break
                        time.sleep(1)
                    if sink:
                        break
            finally:
                self.connecting = False
        if not sink:
            print("Headphones didn't connect, not playing", file=sys.stderr)
            return None
        run("pactl", "set-default-sink", sink)
        return sink

    def guard(self):
        """Pause if the headphones disconnect mid-meditation.

        Also picks up volume changes made another way (for example
        reconnecting restored a different level).
        """
        if mpd_status()[0] == "playing" and not headphone_sink():
            run("mpc", "pause")
        self.refresh()

    def set_level(self, level):
        """The knob's volume page: set the headphones to level percent."""
        sink = headphone_sink()
        if sink:
            level = max(0, min(100, int(level)))
            run("pactl", "set-sink-volume", sink, f"{level}%")
        self.refresh()

    def player_changed(self):
        """Called whenever MPD's player changes state or track."""
        state, path = mpd_status()
        # In single mode, MPD ends a meditation by moving to the next one and
        # pausing at its start. Stop instead, so nothing reports the next one
        # as paused. A real pause stays on the same meditation.
        if self.last[0] == "playing" and state == "paused" and path != self.last[1]:
            run("mpc", "stop")
            state, path = "stopped", None
        self.last = (state, path)
        self.refresh()

    def watch(self):
        """Update the state whenever MPD's player changes."""
        while True:
            try:
                proc = subprocess.Popen(["mpc", "idleloop", "player"],
                                        stdout=subprocess.PIPE, text=True)
                self.last = mpd_status()
                self.refresh()
                for _ in proc.stdout:
                    self.player_changed()
            except OSError as e:
                print(f"Can't watch MPD: {e}", file=sys.stderr)
            time.sleep(5)  # MPD stopped or restarted; try again


def read_tags(path):
    """(title, embedded cover image bytes or None)."""
    import mutagen
    from mutagen.id3 import ID3
    from mutagen.mp4 import MP4Tags
    title = art = None
    try:
        tags = mutagen.File(path).tags
        if isinstance(tags, ID3):
            if tags.getall("TIT2"):
                title = str(tags.getall("TIT2")[0])
            if tags.getall("APIC"):
                art = tags.getall("APIC")[0].data
        elif isinstance(tags, MP4Tags):
            title = (tags.get("\xa9nam") or [None])[0]
            art = bytes(tags["covr"][0]) if tags.get("covr") else None
        elif tags:
            title = (tags.get("title") or [None])[0]
    except Exception as e:
        print(f"Couldn't read tags from {path}: {e}", file=sys.stderr)
    return clean_title(title, path.stem), art


def clean_title(title, fallback):
    # "|" and newlines separate fields in the list sent to the knob.
    title = re.sub(r"[|\n]", " ", title or fallback)
    title = re.sub(r"\s*\(\d+ of \d+\)\s*$", "", title)
    return " ".join(title.split()) or fallback


def save_art(data, path, size):
    from PIL import Image, ImageOps
    image = None
    if data:
        try:
            image = Image.open(io.BytesIO(data)).convert("RGB")
        except Exception:
            pass
    if image is None:
        image = Image.new("RGB", (size, size), "#2E2A24")
    image = ImageOps.fit(image, (size, size))
    tmp = path.with_suffix(".tmp")
    # Baseline JPEG (Pillow's default): ESPHome can't decode progressive ones.
    image.save(tmp, "JPEG", quality=85)
    tmp.replace(path)


class App:
    """Ties the alarm, meditations and the knob's requests together."""

    def __init__(self, config):
        self.config = config
        self.port = config["api"]["port"]
        self.signer = Signer(config["api"]["key"])
        self.alarm = Alarm(config)
        self.meditations = Meditations(config)

    def base_url(self):
        return f"http://{local_ip()}:{self.port}"

    def status(self):
        return {
            "alarm": self.alarm.status(),
            "meditation": self.meditations.current,
            "list": self.meditations.version,
            "sound_url": f"{self.base_url()}/alarm-sound.mp3",
        }

    def handle(self, method, path, body):
        """(HTTP status, JSON reply) for a signed request."""
        if method == "GET" and path == "/status":
            return 200, self.status()
        if method == "GET" and path == "/meditations":
            return 200, self.meditations.listing(self.base_url())
        data = json.loads(body) if body else {}
        if not isinstance(data, dict):
            return 400, {"error": "expected a JSON object"}
        if method == "POST" and path == "/alarm":
            self.alarm.set_config(data)
            return 200, self.alarm.status()
        if method == "POST" and path == "/alarm/ring":
            # "scheduled": the knob's alarm went off (ring once per alarm).
            # Otherwise ring now, for example when a snooze ends.
            if data.get("scheduled"):
                self.alarm.scheduled()
            else:
                self.alarm.ring()
            return 200, self.alarm.status()
        if method == "POST" and path == "/alarm/stop":
            self.alarm.stop()
            return 200, self.alarm.status()
        if method == "POST" and path == "/meditation":
            if data.get("action") == "volume":
                # Quick, and handled in order: turning the dial sends a stream
                # of levels and the last one must win.
                self.meditations.set_level(data.get("level", 0))
            elif data.get("action") in ("press", "play", "pause", "resume", "stop"):
                # Connecting the headphones can take a while; reply now.
                threading.Thread(target=self.meditations.command, args=(data,),
                                 daemon=True).start()
            else:
                return 400, {"error": "unknown action"}
            return 202, self.meditations.current
        return 404, {"error": "not found"}


class Server(http.server.ThreadingHTTPServer):
    daemon_threads = True

    def server_bind(self):
        # The standard version looks up the Pi's full host name, which can
        # hang for half a minute when the network isn't up yet at boot.
        socketserver.TCPServer.server_bind(self)
        self.server_name, self.server_port = self.server_address[:2]


def make_handler(app):
    class Handler(http.server.BaseHTTPRequestHandler):
        protocol_version = "HTTP/1.1"

        def log_message(self, *args):
            pass

        def reply(self, status, body, content_type="application/json"):
            if isinstance(body, (dict, list)):
                body = json.dumps(body).encode()
            self.send_response(status)
            self.send_header("Content-Type", content_type)
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            if self.command != "HEAD":
                self.wfile.write(body)

        def do_HEAD(self):
            self.do_GET()

        def do_GET(self):
            url = urllib.parse.urlsplit(self.path)
            # Album art and the alarm sound don't need a signature.
            match = re.fullmatch(r"/art/([0-9a-f]{8})\.jpg", url.path)
            if match:
                art = ART_DIR / f"{match.group(1)}.jpg"
                if art.exists():
                    return self.reply(200, art.read_bytes(), "image/jpeg")
                return self.reply(404, {"error": "not found"})
            if url.path == "/alarm-sound.mp3":
                return self.send_sound()
            self.signed(url, "")

        def do_POST(self):
            url = urllib.parse.urlsplit(self.path)
            try:
                length = int(self.headers.get("Content-Length") or 0)
            except ValueError:
                length = -1
            if not 0 <= length <= MAX_BODY:
                self.close_connection = True
                return self.reply(413, {"error": "body too large"})
            body = self.rfile.read(length).decode("utf-8", "replace")
            self.signed(url, body)

        def signed(self, url, body):
            query = urllib.parse.parse_qs(url.query)
            problem = app.signer.check(self.command, url.path, query, body)
            if problem == "key":
                # The knob shows "Add the pairing key" for this one only.
                return self.reply(401, {"error": "wrong or missing pairing key"})
            if problem:
                return self.reply(403, {"error": f"refused ({problem})"})
            try:
                status, reply = app.handle(self.command, url.path, body)
            except (ValueError, KeyError, TypeError) as e:
                status, reply = 400, {"error": str(e)}
            self.reply(status, reply)

        def send_sound(self):
            try:
                data, repeats = app.alarm.looped_sound()
            except OSError:
                return self.reply(404, {"error": "no alarm sound"})
            self.send_response(200)
            self.send_header("Content-Type", "audio/mpeg")
            self.send_header("Content-Length", str(len(data) * repeats))
            self.end_headers()
            if self.command == "HEAD":
                return
            try:
                for _ in range(repeats):
                    self.wfile.write(data)
            except (BrokenPipeError, ConnectionResetError):
                pass  # the speaker stopped playing

    return Handler


def main():
    try:
        config = load_config()
    except FileNotFoundError:
        sys.exit("No config.toml. Run: bash install.sh")
    if not config["api"].get("key"):
        sys.exit("No pairing key in config.toml. Run: bash install.sh")
    app = App(config)
    app.alarm.speaker_mute(True)

    server = Server(("", app.port), make_handler(app))
    threading.Thread(target=server.serve_forever, daemon=True).start()
    threading.Thread(target=app.meditations.watch, daemon=True).start()
    # The first scan reads every file and can take minutes on a new library.
    threading.Thread(target=app.meditations.scan, daemon=True).start()
    print(f"Listening on port {app.port}", flush=True)

    stopping = threading.Event()
    signal.signal(signal.SIGTERM, lambda *_: stopping.set())
    signal.signal(signal.SIGINT, lambda *_: stopping.set())
    ticks = 0
    while not stopping.wait(5):
        ticks += 1
        try:
            app.alarm.tick()
            app.meditations.guard()
            if ticks % 12 == 0:  # every minute
                app.meditations.scan()
        except Exception as e:
            print(f"Error: {e}", file=sys.stderr)

    app.alarm.stop()
    server.shutdown()


if __name__ == "__main__":
    main()
