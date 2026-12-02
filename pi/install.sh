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
LOG=/tmp/pi-and-dial-install.log
RESTART_LIST=/tmp/pi-and-dial-restart.$$

# Colors, only when printing to a terminal
if [ -t 1 ]; then
  ACCENT=$'\e[38;5;173m'; DIM=$'\e[2m'; BOLD=$'\e[1m'; OFF=$'\e[0m'; CLEAR=$'\r\e[K'
else
  ACCENT=""; DIM=""; BOLD=""; OFF=""; CLEAR=$'\n'
fi

show_key() {
  local key
  key=$(sed -n 's/^key = "\(.*\)"/\1/p' "$CONFIG")
  echo "Pairing key: ${BOLD}${ACCENT}${key}${OFF}"
  echo
  echo "Save it somewhere safe, like your password manager. Anyone on your"
  echo "Wi-Fi who has it can control the Pi."
  echo
  echo "Next, in Home Assistant: Settings > Devices & services > ESPHome, click"
  echo "the knob, and paste the key into \"Pi pairing key\" under Configuration."
  echo "To see the key again: bash ~/pi-and-dial/pi/install.sh --show-key"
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

# --- Progress bar ------------------------------------------------------------

STEPS_TOTAL=5
steps_done=0

# One line: spinner, bar, percent and what's happening, e.g.
#   / [##########--------------]  40%  Installing the music player...
draw() {
  local width=24 filled bar rest
  filled=$((steps_done * width / STEPS_TOTAL))
  printf -v bar '%*s' "$filled" ''
  printf -v rest '%*s' $((width - filled)) ''
  printf '%s %s %s[%s%s%s%s]%s %3d%%  %s' "$CLEAR" "$1" "$ACCENT" "${bar// /#}" \
    "$DIM" "${rest// /-}" "$ACCENT" "$OFF" $((steps_done * 100 / STEPS_TOTAL)) "$2"
}

# run_step "message|another message|..." command [args...]
# Runs the command with its output going to $LOG, while the bar shows the
# messages in turn. If it fails, shows the end of the log and stops.
run_step() {
  local -a messages
  IFS='|' read -ra messages <<< "$1"
  shift
  "$@" >> "$LOG" 2>&1 &
  local pid=$! tick=0 spin='|/-\'
  while kill -0 "$pid" 2>/dev/null; do
    draw "${spin:tick % 4:1}" "${messages[tick / 25 % ${#messages[@]}]}..."
    sleep 0.1
    tick=$((tick + 1))
  done
  if ! wait "$pid"; then
    printf '\n\nSomething went wrong: %s\n\n' "${messages[0]}"
    tail -n 15 "$LOG"
    echo
    echo "The whole log is in $LOG"
    exit 1
  fi
  steps_done=$((steps_done + 1))
}

system_setup() {
  sudo loginctl enable-linger "$USER"
  sudo systemctl disable --now mpd.service mpd.socket 2>/dev/null || true
  sudo rfkill unblock bluetooth 2>/dev/null || true
}

# Copy a file into place; note the service to restart if it changed.
install_file() {
  if ! cmp -s "$1" "$2"; then
    cp "$1" "$2"
    [ -z "$3" ] || echo "$3" >> "$RESTART_LIST"
  fi
  return 0
}

copy_configs() {
  mkdir -p ~/Music ~/.config/mpd/playlists ~/.config/systemd/user \
    ~/.config/wireplumber/wireplumber.conf.d
  install_file mpd.conf ~/.config/mpd/mpd.conf mpd
  install_file wireplumber-bluetooth.conf \
    ~/.config/wireplumber/wireplumber.conf.d/80-bluetooth-headless.conf wireplumber
  sed "s|@HERE@|$HERE|" bedroom-pi.service > /tmp/bedroom-pi.service.$$
  install_file /tmp/bedroom-pi.service.$$ ~/.config/systemd/user/bedroom-pi.service
  rm -f /tmp/bedroom-pi.service.$$
  for unit in mpdris2.service mpris-proxy.service; do
    install_file "$unit" ~/.config/systemd/user/"$unit" "${unit%.service}"
  done
}

start_services() {
  systemctl --user daemon-reload
  systemctl --user enable --now pipewire pipewire-pulse wireplumber
  systemctl --user enable --now mpd mpdris2 mpris-proxy
  [ -f "$RESTART_LIST" ] || return 0
  sort -u "$RESTART_LIST" | while read -r service; do
    systemctl --user restart "$service"
  done
  rm -f "$RESTART_LIST"
}

# --- Install -----------------------------------------------------------------

: > "$LOG"
rm -f "$RESTART_LIST"
if ! sudo -n true 2>/dev/null; then
  echo "Installing needs your password for the Pi (the one you log in with)."
  sudo -v
fi
echo
run_step "Checking for package updates" sudo apt-get update -qq
run_step "Installing the music player|Installing Bluetooth audio|Installing tools for album art|Still installing, nearly there" \
  sudo DEBIAN_FRONTEND=noninteractive apt-get install -y mpd mpc mpv pipewire \
  pipewire-pulse wireplumber libspa-0.2-bluetooth pulseaudio-utils bluez mpdris2 \
  python3-mutagen python3-pil
run_step "Letting the Pi's services run at boot" system_setup
run_step "Copying settings files" copy_configs
run_step "Starting the audio services|Starting the music player" start_services
draw " " "Installed."
echo

# --- Questions (first install, or --setup) -----------------------------------

# Bluetooth devices with a name, as "Device <address> <name>" lines.
# Unnamed ones show their address as the name, so they're left out.
named_devices() {
  bluetoothctl devices 2>/dev/null |
    awk '$1 == "Device" && $3 != "" { name = $3; for (i = 4; i <= NF; i++) name = name " " $i;
         gsub(/-/, ":", name); if (name != $2) print }'
}

# Lists headphones as they're found, then pairs the chosen ones and puts
# them in the headphones list.
pair_headphones() {
  echo
  echo "Put your Bluetooth headphones in pairing mode, then press Enter."
  echo "(AirPods: open the case near the Pi and hold the button on the back"
  echo "until the light flashes white. Use a pair that isn't on your Apple ID,"
  echo "or your iPhone and Mac will keep taking them back.)"
  read -r
  bluetoothctl power on >/dev/null 2>&1 || true
  local paired
  paired=$(bluetoothctl devices Paired 2>/dev/null | awk '{print $2}')
  bluetoothctl --timeout 20 scan on >/dev/null 2>&1 &
  local scan=$! s line mac name
  local -A seen=()
  found=()
  echo "Looking for headphones. Press Enter once yours show up."
  for ((s = 20; s > 0; s--)); do
    while read -r line; do
      mac=$(awk '{print $2}' <<< "$line")
      [ -z "${seen[$mac]}" ] || continue
      seen[$mac]=1
      found+=("$line")
      name=${line#Device * }
      if grep -qxF "$mac" <<< "$paired"; then name="$name (already paired)"; fi
      printf '%s  %2d) %s  %s%s%s\n' "$CLEAR" "${#found[@]}" "$name" "$DIM" "$mac" "$OFF"
    done < <(named_devices)
    printf '%s  %sStill looking... %2d%s' "$CLEAR" "$DIM" "$s" "$OFF"
    if read -r -t 1; then break; fi
  done
  kill "$scan" 2>/dev/null || true
  wait "$scan" 2>/dev/null || true
  printf '%s' "$CLEAR"
  if [ ${#found[@]} -eq 0 ]; then
    echo "No headphones found. Try again with: bash install.sh --setup"
    return
  fi
  local choice
  read -rp "Which one? (number, or Enter to skip) " choice
  [[ "$choice" =~ ^[0-9]+$ ]] && [ "$choice" -ge 1 ] && [ "$choice" -le ${#found[@]} ] || return 0
  mac=$(awk '{print $2}' <<< "${found[$((choice - 1))]}")
  local note="Already paired."
  if ! bluetoothctl info "$mac" | grep -q "Paired: yes"; then
    note="Paired."
    echo "Pairing (up to 30 seconds)..."
    # bluetoothctl also prints every nearby device it sees; the check below
    # says whether pairing worked.
    timeout 30 bluetoothctl pair "$mac" >/dev/null 2>&1 || true
  fi
  bluetoothctl trust "$mac" >/dev/null 2>&1 || true
  timeout 15 bluetoothctl connect "$mac" >/dev/null 2>&1 || true
  if bluetoothctl info "$mac" | grep -q "Paired: yes"; then
    headphones+=("$mac")
    echo "$note"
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
sleep 2
if ! systemctl --user is-active --quiet bedroom-pi; then
  echo
  echo "The Bedroom Pi service didn't start. To see why, run:"
  echo "  journalctl --user -u bedroom-pi -e"
  exit 1
fi

# --- Done --------------------------------------------------------------------

# A few rows of confetti in random colors
confetti() {
  local colors=(173 179 108 137 222 174 110) bits=('*' '.' "'" '+' 'o' '`' '~' ',')
  local row col line
  for ((row = 0; row < $1; row++)); do
    line="   "
    for ((col = 0; col < 21; col++)); do
      if ((RANDOM % 3)); then
        line+="  "
      elif [ -n "$OFF" ]; then
        line+=$'\e[38;5;'"${colors[RANDOM % ${#colors[@]}]}m${bits[RANDOM % ${#bits[@]}]}$OFF "
      else
        line+="${bits[RANDOM % ${#bits[@]}]} "
      fi
    done
    echo "$line"
  done
}

message='   \o/   Your Pi is all set!   \o/   '
printf -v border '%*s' ${#message} ''
echo
confetti 3
echo "   ${ACCENT}.${border// /-}.${OFF}"
echo "   ${ACCENT}|${OFF}${BOLD}${message}${OFF}${ACCENT}|${OFF}"
echo "   ${ACCENT}'${border// /-}'${OFF}"
confetti 2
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
echo "If the knob says \"Pi not connected\", it can't find this Pi by its name,"
echo "$(hostname).local. On the same page in Home Assistant, put $ip"
echo "in \"Pi address\" under Configuration."
