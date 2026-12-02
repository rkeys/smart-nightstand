#!/bin/bash
# Installs or updates the Bedroom Pi from this folder. Safe to run again.
#
#   bash install.sh             First time: installs everything and asks a few
#                               questions. After a git pull: updates.
#   bash install.sh --setup     Asks the questions again (new headphones,
#                               speaker, or pairing key).
#   bash install.sh --show-key  Shows the pairing key for the knob.
set -e
cd "$(dirname "$0")"
HERE=$(pwd)
CONFIG=config.toml

show_key() {
  local key
  key=$(sed -n 's/^key = "\(.*\)"/\1/p' "$CONFIG")
  echo "Pairing key: $key"
  echo "Paste it into the knob's \"Pi pairing key\" box in Home Assistant"
  echo "(Settings > Devices & services > ESPHome > the knob)."
}

if [ "$1" = "--show-key" ]; then
  [ -f "$CONFIG" ] || { echo "No config.toml yet. Run: bash install.sh"; exit 1; }
  show_key
  exit 0
fi

if ! python3 -c 'import sys; sys.exit(sys.version_info < (3, 11))'; then
  echo "This needs Python 3.11 or newer (Raspberry Pi OS Bookworm or later)."
  exit 1
fi

echo "== Packages =="
sudo apt-get update -qq
sudo apt-get install -y mpd mpc mpv pipewire pipewire-pulse wireplumber \
  libspa-0.2-bluetooth pulseaudio-utils bluez mpdris2 python3-mutagen python3-pil
sudo loginctl enable-linger "$USER"
sudo systemctl disable --now mpd.service mpd.socket 2>/dev/null || true
sudo rfkill unblock bluetooth 2>/dev/null || true

echo "== Config files =="
mkdir -p ~/Music ~/.config/mpd/playlists ~/.config/systemd/user \
  ~/.config/wireplumber/wireplumber.conf.d
restart=()
# Copy a file into place; note the service to restart if it changed.
install_file() {
  if ! cmp -s "$1" "$2"; then
    cp "$1" "$2"
    [ -n "$3" ] && restart+=("$3")
  fi
  return 0
}
install_file mpd.conf ~/.config/mpd/mpd.conf mpd
install_file wireplumber-bluetooth.conf \
  ~/.config/wireplumber/wireplumber.conf.d/80-bluetooth-headless.conf wireplumber
sed "s|@HERE@|$HERE|" bedroom-pi.service > /tmp/bedroom-pi.service.$$
install_file /tmp/bedroom-pi.service.$$ ~/.config/systemd/user/bedroom-pi.service bedroom-pi
rm -f /tmp/bedroom-pi.service.$$
for unit in mpdris2.service mpris-proxy.service; do
  install_file "$unit" ~/.config/systemd/user/"$unit" "${unit%.service}"
done

echo "== Services =="
systemctl --user daemon-reload
systemctl --user enable --now pipewire pipewire-pulse wireplumber
systemctl --user enable --now mpd mpdris2 mpris-proxy
for service in "${restart[@]}"; do
  [ "$service" = bedroom-pi ] || systemctl --user restart "$service"
done

# --- Questions (first install, or --setup) --------------------------------

# Puts headphones in the list after pairing them.
pair_headphones() {
  echo
  echo "Put your Bluetooth headphones in pairing mode, then press Enter."
  echo "(AirPods: open the case near the Pi and hold the button on the back"
  echo "until the light flashes white. Use a pair that isn't on your Apple ID,"
  echo "or your iPhone and Mac will keep taking them back.)"
  read -r
  bluetoothctl power on >/dev/null
  bluetoothctl --timeout 20 scan on >/dev/null 2>&1 &
  local scan=$! s
  for ((s = 20; s > 0; s--)); do
    printf '\rLooking for headphones... %2d ' "$s"
    sleep 1
  done
  wait "$scan" || true
  printf '\rLooking for headphones... done.\n'
  # Named devices only; unnamed ones show their address as the name.
  mapfile -t found < <(bluetoothctl devices |
    awk '$1 == "Device" && $3 != "" { name = $3; for (i = 4; i <= NF; i++) name = name " " $i;
         gsub(/-/, ":", name); if (name != $2) print }')
  if [ ${#found[@]} -eq 0 ]; then
    echo "No headphones found. Try again with: bash install.sh --setup"
    return
  fi
  local i=1
  for line in "${found[@]}"; do
    echo "  $i) ${line#Device * }  (${line:7:17})"
    i=$((i + 1))
  done
  local choice
  read -rp "Which one? (number, or Enter to skip) " choice
  [[ "$choice" =~ ^[0-9]+$ ]] && [ "$choice" -ge 1 ] && [ "$choice" -le ${#found[@]} ] || return
  local mac
  mac=$(echo "${found[$((choice - 1))]}" | awk '{print $2}')
  if bluetoothctl info "$mac" | grep -q "Paired: yes"; then
    echo "Already paired."
  else
    echo "Pairing $mac (up to 30 seconds)..."
    # bluetoothctl also prints every nearby device it sees; the check below
    # says whether pairing worked.
    timeout 30 bluetoothctl pair "$mac" >/dev/null 2>&1 || true
  fi
  bluetoothctl trust "$mac" >/dev/null || true
  timeout 15 bluetoothctl connect "$mac" >/dev/null 2>&1 || true
  if bluetoothctl info "$mac" | grep -q "Paired: yes"; then
    headphones+=("$mac")
    echo "Paired."
  else
    echo "Pairing didn't work. See \"Pair headphones by hand\" in the README."
  fi
}

choose_speaker() {
  speaker=""
  echo
  echo "The alarm can play on a speaker plugged into the Pi (headphone jack or"
  echo "USB), or on a speaker in Home Assistant (set up on the knob later)."
  echo "Only a speaker plugged into the Pi rings when Wi-Fi is down."
  local answer
  read -rp "Is a speaker plugged into the Pi? [y/N] " answer
  [[ "$answer" =~ ^[Yy] ]] || return 0
  mapfile -t sinks < <(pactl list short sinks | awk '$2 !~ /^bluez_output/ {print $2}')
  if [ ${#sinks[@]} -eq 0 ]; then
    echo "No speaker found. Plug it in and run: bash install.sh --setup"
    return 0
  fi
  local i=1
  for sink in "${sinks[@]}"; do
    echo "  $i) $sink"
    i=$((i + 1))
  done
  echo "(On a Pi 3 or 4, the headphone jack is the one with \"platform\" or"
  echo "\"stereo-fallback\" in its name. A USB speaker has \"usb\" in it.)"
  local choice
  read -rp "Which one? (number) " choice
  if [[ "$choice" =~ ^[0-9]+$ ]] && [ "$choice" -ge 1 ] && [ "$choice" -le ${#sinks[@]} ]; then
    speaker=${sinks[$((choice - 1))]}
  fi
}

if [ ! -f "$CONFIG" ] || [ "$1" = "--setup" ]; then
  key=""
  [ -f "$CONFIG" ] && key=$(sed -n 's/^key = "\([0-9a-f]*\)"$/\1/p' "$CONFIG")
  [ -n "$key" ] || key=$(python3 -c 'import secrets; print(secrets.token_hex(16))')

  headphones=()
  while true; do
    pair_headphones
    read -rp "Add a backup pair, used when these aren't around? [y/N] " more
    [[ "$more" =~ ^[Yy] ]] || break
  done
  choose_speaker

  # Leaves any other settings at their defaults; see config.example.toml.
  {
    echo "# Written by install.sh. Edit, then run: bash install.sh"
    echo "# All settings: config.example.toml"
    echo
    echo "[api]"
    echo "key = \"$key\""
    echo "port = 8080"
    echo
    echo "[alarm]"
    echo "speaker_sink = \"$speaker\""
    echo "sound = \"~/alarm.mp3\""
    echo "volume = 60"
    echo "max_minutes = 10"
    echo
    echo "[meditations]"
    echo "volume = 50"
    echo
    echo "[bluetooth]"
    printf 'headphones = ['
    sep=""
    for mac in "${headphones[@]}"; do printf '%s"%s"' "$sep" "$mac"; sep=", "; done
    echo "]"
  } > "$CONFIG"
  restart+=(bedroom-pi)
fi
chmod 600 "$CONFIG"

if grep -q '\[YOUR' "$CONFIG"; then
  echo
  echo "config.toml still has a [YOUR ...] placeholder. Fill it in"
  echo "(nano config.toml), or run: bash install.sh --setup"
  exit 1
fi

systemctl --user enable bedroom-pi >/dev/null 2>&1
systemctl --user restart bedroom-pi

echo
if [ ! -f ~/alarm.mp3 ]; then
  echo "Copy an MP3 alarm sound to ~/alarm.mp3 (it rings with nothing until you do)."
fi
grep -q '^headphones = \[\]' "$CONFIG" && \
  echo "No headphones yet: run bash install.sh --setup to pair them."
echo "Put meditations (MP3, M4A, FLAC, OGG, OPUS or WAV) in ~/Music."
echo
show_key
echo
ip=$(hostname -I | awk '{print $1}')
echo "The knob finds this Pi at $(hostname).local. If its \"Pi address\" box"
echo "says something else, change it to $(hostname).local or $ip."
echo
systemctl --user status bedroom-pi --no-pager | head -3
