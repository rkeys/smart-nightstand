# Pi and dial: a nightstand alarm and meditation player

A round knob on your nightstand that shows the time, sets your alarm, and plays bedtime meditations to your Bluetooth headphones. A Raspberry Pi in the room does the audio.

- **Alarm:** turn the knob to set it, click to turn it on or off. Click to snooze (10, 5, 2, then 1 minute), double click to turn it off. It skips weekends unless you turn it on.
- **Meditations:** turn to pick one, click to play or pause. They play only in your headphones, never out loud, and each one stops when it ends.
- **Volume:** while a meditation plays, swipe to the volume page and turn the knob.
- **Optional:** a calendar page, and a click on the clock that toggles a lamp.

This is the code from my video. I'm sharing it as-is: I'm not reviewing pull requests or answering issues. Fork it and make it your own.

## What you need

| Part | Notes |
| --- | --- |
| Raspberry Pi with Wi-Fi and Bluetooth | Tested on a Pi 3 B+. A Pi Zero 2 W, 3, 4 or 5 should work too, as should any Debian or Ubuntu computer with Bluetooth (untested). |
| microSD card and the Pi's power supply | A weak power supply makes the Pi drop Wi-Fi. |
| [Elecrow CrowPanel 1.28inch-HMI ESP32 Rotary Display](https://tidd.ly/4za7Jzg)* | The knob. It's an ESP32-S3 with a 240×240 round touchscreen and a dial. Other ESP32 boards may work after changing the screen and dial settings (untested). |
| Bluetooth headphones | Tested with AirPods. |
| A speaker for the alarm | Either a speaker Home Assistant can play to (Sonos, Google/Nest, and so on), or a speaker plugged into the Pi's headphone jack or USB (untested). |
| Home Assistant | For the time, and the optional speaker, lamp and calendar. |

\* This is an affiliate link: I earn a small commission if you buy through it, at no extra cost to you. Thank you for supporting my work!

**Which speaker?** A speaker plugged into the Pi rings from the Pi's own clock, so it still rings when Wi-Fi or Home Assistant is down. A speaker in Home Assistant needs both to be up. The Pi Zero 2 W and Pi 5 have no headphone jack, so they'd need a USB speaker or USB audio adapter.

## How it fits together

```
 knob ──── your Wi-Fi ────> Pi ── Bluetooth ──> headphones
   │                         └── headphone jack or USB ──> speaker (optional)
   └──> Home Assistant: time, and the optional speaker, lamp and calendar
```

The knob talks to the Pi directly. Every request is signed with a pairing key the Pi makes when you install it, so other devices on your Wi-Fi can't control the Pi. Home Assistant isn't in between, so the alarm and meditations keep working when it's down.

## Setup

### 1. The Pi

1. With [Raspberry Pi Imager](https://www.raspberrypi.com/software/), install **Raspberry Pi OS Lite** (64-bit, or 32-bit on older Pis). In its settings, set:
   - the hostname to `bedroom-pi`
   - your Wi-Fi and Wireless LAN country
   - your time zone (the same one Home Assistant uses)
   - SSH, so you can log in from your computer
2. Log in (`ssh <your user>@bedroom-pi.local`) and run:

   ```sh
   sudo apt install -y git
   git clone https://github.com/rkeys/pi-and-dial.git
   bash pi-and-dial/pi/install.sh
   ```

   It installs everything, then asks a few questions: it pairs your headphones (have them ready in pairing mode) and asks whether a speaker is plugged into the Pi. At the end it shows the **pairing key**. Keep it for step 3.
3. Copy an MP3 alarm sound to `~/alarm.mp3`, and your meditations to `~/Music`. From a Mac or Linux computer, for example:

   ```sh
   scp my-alarm.mp3 <your user>@bedroom-pi.local:alarm.mp3
   rsync -av ~/Meditations/ <your user>@bedroom-pi.local:Music/
   ```

   Titles and album art come from the files' tags. The first scan of a big folder takes a few minutes.

AirPods tip: use a pair that isn't on your Apple ID (forget them on your iPhone first), or your iPhone and Mac will keep taking them back.

More detail, including pairing headphones by hand: [pi/README.md](pi/README.md).

### 2. The knob

1. Open the install page, **https://rkeys.github.io/pi-and-dial/**, in Chrome or Edge on a computer.
2. Plug in the knob with a USB-C data cable, click **Connect**, then **Install**.
3. Enter your Wi-Fi name and password when it asks.

### 3. Home Assistant

1. Within 15 minutes of the knob powering on, Home Assistant shows it under **Settings > Devices & services** as discovered. Click **Add**. (Missed it? Unplug the knob and plug it back in.)
2. Open the knob's device page and paste the pairing key into **Pi pairing key**. The meditation list shows up on the knob within a few seconds.
   - If it says "Pi not connected", change **Pi address** to the Pi's IP address. Run `hostname -I` on the Pi to find it.
   - To see the key again, run `bash ~/pi-and-dial/pi/install.sh --show-key` on the Pi.

That's it for the basics. Turn the knob to the alarm page, set a time and click to turn it on.

### Optional extras

All of these are on the knob's device page in Home Assistant. The speaker and lamp also need one more setting: on **Settings > Devices & services > ESPHome**, click the knob's **Configure** and turn on **Allow the device to perform Home Assistant actions**.

- **Play the alarm on a speaker in Home Assistant.** Put the speaker's entity ID in **Alarm speaker**, for example `media_player.bedroom_speaker`. It plays the Pi's `~/alarm.mp3` unless you put something else in **Alarm sound** (a URL, or any media ID that speaker can play).
- **Toggle a lamp from the clock page.** Put a light or script in **Clock press**, for example `light.bedside_lamp`. A click on the clock page toggles it, even with the screen dark. Use a script to do more, like turning it on dim red.
- **Calendar page.** Follow the steps at the top of [home-assistant/nightstand_calendar.yaml](home-assistant/nightstand_calendar.yaml). Without it, the knob doesn't show a calendar page.
- **Skip weekends** is on by default. It turns the alarm off on Friday at noon and back on Sunday at noon. You can still turn the alarm on over the weekend from the knob. Turn **Skip weekends** off if you want an alarm every day.

The knob also fires `esphome.nightstand_alarm`, `esphome.nightstand_alarm_snooze`, `esphome.nightstand_alarm_resume` and `esphome.nightstand_alarm_off` events in Home Assistant, for your own automations (a sunrise light before the alarm, for example).

## Using it

Swipe left and right to change pages: volume (while a meditation plays), meditation, clock, alarm, calendar. The screen turns off a few seconds after you stop touching it; turning or touching the knob wakes it.

| Page | Turn | Click |
| --- | --- | --- |
| Clock | Wakes the screen | Toggles the lamp (if set) |
| Alarm | Changes the time by 5 minutes | Turns the alarm on or off |
| Meditation | Picks a meditation | Plays, pauses or switches |
| Volume | Changes the headphone volume | |
| Calendar | Scrolls | |

While the alarm rings, any click snoozes and a double click turns it off for the day.

The meditation list is shuffled into a new order each night at noon. Next and previous on your headphones skip between meditations.

## Updating

- **Pi:** `cd ~/pi-and-dial && git pull && bash pi/install.sh`
- **Knob:** when there's new firmware, Home Assistant offers it as an update on the knob's device page.

## Troubleshooting

| On the knob | What to do |
| --- | --- |
| "Add the pairing key" | The key in **Pi pairing key** doesn't match the Pi's. Paste it again from `install.sh --show-key`. |
| "Pi not connected" | Check that the Pi is on (`systemctl --user status bedroom-pi` on the Pi), then try the Pi's IP address in **Pi address**. |
| The clock shows `--:--` | The knob gets the time from Home Assistant. Check that it's connected there. |
| A meditation won't play | The Pi only plays if the headphones connect. Take them out of the case, then try again. |

## Security

The pairing key stops other devices on your Wi-Fi from controlling the Pi, and a captured request can't be replayed. The connection isn't encrypted, so someone already on your Wi-Fi could see which meditation is playing. Album art and the alarm sound are served without the key, so a speaker in Home Assistant can play the sound. Don't forward port 8080 on your router.

## License

[MIT](LICENSE). The code comes with no warranty: use it at your own risk.
