# Bedroom Pi

The Pi side of the nightstand knob: it plays meditations to Bluetooth headphones and, if a speaker is plugged in, rings the alarm. Setup is in the [main README](../README.md); this page has the details.

## How it works

`bedroom_pi.py` runs as a user service (`bedroom-pi`) and listens on port 8080 for the knob.

**Alarm.** The knob sends its alarm time and on/off state when they change and once a minute. The Pi saves them and, with a speaker plugged in, rings at that time from its own clock, so the alarm still goes off if Wi-Fi, Home Assistant or the knob is down. The knob also tells the Pi when its alarm goes off, as a backup; the Pi rings once either way. The speaker stays muted except while the alarm rings. When the alarm goes off, any meditation still playing stops.

It doesn't ring if the Pi loses power, or restarts while the internet is down (it has no battery-backed clock, so it won't know the time).

**Meditations.** The Pi lists the audio files in `~/Music` (MP3, M4A, FLAC, OGG, OPUS, WAV), with titles and album art from their tags. It connects the headphones before playing, doesn't play if they don't connect, and pauses if they disconnect, so nothing plays out loud. Each meditation stops when it ends. Next and previous on the headphones move to the neighboring meditation in the list (or a random one, if you turn on MPD's random mode with `mpc random on`).

## Files

| File | What it is |
| --- | --- |
| `bedroom_pi.py` | The script: talks to the knob, rings the alarm, plays meditations, serves album art. |
| `install.sh` | Installs packages and config files and asks the setup questions. Run it again after every `git pull`. |
| `config.example.toml` | Every setting, explained. `install.sh` writes `config.toml` (not committed). |
| `bedroom-pi.service` | Runs the script at boot. |
| `mpd.conf` | MPD, the music player. Runs as your user so it can reach the headphones, and only accepts connections from the Pi itself. |
| `wireplumber-bluetooth.conf` | Lets the audio service use Bluetooth when nobody is logged in at the Pi's own screen. Without it, connecting headphones fails with `br-connection-profile-unavailable`. |
| `mpdris2.service`, `mpris-proxy.service` | Headphone buttons: press to pause, double press for next, triple press for previous. |
| `tests/` | Tests for the parts that don't need a Pi: `python3 -m unittest discover tests` |

## Settings

`install.sh` asks for the important ones. To change anything else, edit `~/pi-and-dial/pi/config.toml` (all the options are in `config.example.toml`), then run `bash install.sh` again.

- **New headphones, speaker or pairing key:** `bash install.sh --setup` asks the questions again and keeps the same pairing key.
- **New pairing key:** delete the `key = ...` line from `config.toml`, run `bash install.sh --setup`, and paste the new key into the knob.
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
- Is a speaker found? `pactl list short sinks`

## The knob's requests

For anyone changing the knob or writing their own controller. Every request except album art and the alarm sound needs `?ts=<unix time>&sig=<hex>` on the URL, where `sig` is HMAC-SHA256 with the pairing key over `"<ts>\n<METHOD>\n<path>\n<body>"`. The Pi refuses a request with 401 if the signature is wrong (probably the wrong pairing key), and with 403 if `ts` is more than two minutes off its own clock or the same signature was already used.

| Request | What it does |
| --- | --- |
| `GET /status` | The alarm, what's playing (`state`: `playing`, `paused`, `stopped` or `connecting`; `id`; `title`; headphone `volume` or null), the list version, and the alarm sound's URL. |
| `GET /meditations` | `items`: one `id\|title` line per meditation, sorted by title. `art_url`: replace `{id}` to get a 150×150 JPEG. |
| `POST /alarm` | `{"time": "07:00:00", "enabled": true}` |
| `POST /alarm/ring` | `{"scheduled": true}` when the knob's alarm goes off (rings once per alarm), `{}` to ring now. |
| `POST /alarm/stop` | Stops ringing. |
| `POST /meditation` | `{"action": "press" \| "play" \| "pause" \| "resume" \| "stop", "id": "..."}`, or `{"action": "volume", "level": 0-100}`. `press` pauses if anything is playing, resumes if `id` is paused, and otherwise plays `id`. `play` with no `id` plays a random one. |
| `GET /art/<id>.jpg` | Album art. No signature needed. |
| `GET /alarm-sound.mp3` | `~/alarm.mp3` repeated to last `max_minutes`, for a speaker in Home Assistant. No signature needed. |
