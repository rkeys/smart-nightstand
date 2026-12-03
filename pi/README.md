# Bedroom Pi

The Pi side of the nightstand dial: it plays meditations to Bluetooth headphones. (The alarm is the dial's, and it plays on a speaker through Home Assistant.) Setup is in the [main README](../README.md); this page has the details.

## How it works

`bedroom_pi.py` runs as a user service (`bedroom-pi`) and listens on port 8080 for the dial.

**Meditations.** The Pi lists the audio files in `~/Music` (MP3, M4A, FLAC, OGG, OPUS, WAV), with titles and album art from their tags. It connects the headphones before playing, doesn't play if they don't connect, and pauses if they disconnect, so nothing plays out loud. Each meditation stops when it ends, and when the dial's alarm goes off. Next and previous on the headphones move to the neighboring meditation in the list (or a random one, if you turn on MPD's random mode with `mpc random on`).

## Files

| File | What it is |
| --- | --- |
| `bedroom_pi.py` | The script: talks to the dial, plays meditations, serves album art. |
| `install.sh` | Installs packages and config files and asks the setup questions. Run it again after every `git pull`. |
| `config.example.toml` | Every setting, explained. `install.sh` writes `config.toml` (not committed). |
| `bedroom-pi.service` | Runs the script at boot. |
| `mpd.conf` | MPD, the music player. Runs as your user so it can reach the headphones, and only accepts connections from the Pi itself. |
| `wireplumber-bluetooth.conf` | Lets the audio service use Bluetooth when nobody is logged in at the Pi's own screen. Without it, connecting headphones fails with `br-connection-profile-unavailable`. |
| `mpdris2.service`, `mpris-proxy.service` | Headphone buttons: press to pause, double press for next, triple press for previous. |
| `tests/` | Tests for the parts that don't need a Pi: `python3 -m unittest discover tests` |

## Settings

`install.sh` asks for the important ones. To change anything else, edit `~/smart-nightstand/pi/config.toml` (all the options are in `config.example.toml`), then run `bash install.sh` again.

- **New headphones or pairing key:** `bash install.sh --setup` asks the questions again and keeps the same pairing key.
- **New pairing key:** delete the `key = ...` line from `config.toml`, run `bash install.sh --setup`, and paste the new key into the dial.
- **Meditation starting volume:** `volume` under `[meditations]`. Switching mid-play or resuming keeps whatever you've set. To find your level, play a meditation, set the headphones where you like them, and run `pactl get-sink-volume @DEFAULT_SINK@`.

## Pair headphones by hand

If `install.sh` can't pair them:

```sh
bluetoothctl
  power on
  scan on        # put the headphones in pairing mode, wait for them to appear
  pair <address>
  trust <address>
  connect <address>
  scan off
  exit
pactl list short sinks   # a bluez_output line means they're ready
```

Then put the address in `headphones` in `config.toml` (for example `headphones = ["AA:BB:CC:DD:EE:FF"]`) and run `bash install.sh`. List more than one pair to try each in turn.

## Checking on it

- Status: `systemctl --user status bedroom-pi --no-pager`
- Log: `journalctl --user -u bedroom-pi -f`
- Are the headphones connected? `pactl list short sinks` shows a `bluez_output` line.

## The dial's requests

For anyone changing the dial or writing their own controller. Every request except album art needs `?ts=<unix time>&sig=<hex>` on the URL, where `sig` is HMAC-SHA256 with the pairing key over `"<ts>\n<METHOD>\n<path>\n<body>"`. The Pi refuses a request with 401 if the signature is wrong (probably the wrong pairing key), and with 403 if `ts` is more than two minutes off its own clock or the same signature was already used.

| Request | What it does |
| --- | --- |
| `GET /status` | What's playing (`state`: `playing`, `paused`, `stopped` or `connecting`; `id`; `title`; headphone `volume` or null) and the list version. |
| `GET /meditations` | `items`: one `id\|title` line per meditation, in tonight's shuffled order (new each day at noon). The headphones' next and previous follow the same order. `art_url`: replace `{id}` to get a 150×150 JPEG. |
| `POST /meditation` | `{"action": "press" \| "play" \| "pause" \| "resume" \| "stop", "id": "..."}`, or `{"action": "volume", "level": 0-100}`. `press` pauses if anything is playing, resumes if `id` is paused, and otherwise plays `id`. `play` with no `id` plays a random one. |
| `GET /art/<id>.jpg` | Album art. No signature needed. |
