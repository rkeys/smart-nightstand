# Pi and dial

In an effort to keep my phone out of my bedroom, I built a smart nightstand dial that replaces the jobs my phone used to do. This is the code behind it, from my video [LINK TO VIDEO].

Feel free to use this as-is or fork it and make it yours.

## What it does

Turn the knob to set your alarm, click to turn it on or off. When it goes off in the morning, click to snooze (10 minutes, then 5, then 2, then 1) or double click to turn it off for the day. It skips weekends on its own, but you can still turn it on for a Saturday.

At night, turn to pick a meditation and click to play. It only ever plays in your headphones, never out loud, and it stops when the meditation ends instead of rolling into the next one. Swipe over to the volume page and turn the knob to make it quieter.

If you want them, you can also add a calendar page and have a click on the clock turn on a lamp. I use mine as a dim red nightlight for jotting things down at night.

## What you need

| Part | Notes |
| --- | --- |
| Raspberry Pi with Wi-Fi and Bluetooth | I use a Pi 3 B+, which is honestly more than this needs. A Pi Zero 2 W, 3, 4 or 5 should work too, or any Debian or Ubuntu computer with Bluetooth. I haven't tested those. |
| microSD card and the Pi's power supply | Use the official power supply. A weak one makes the Pi drop Wi-Fi. |
| [Elecrow CrowPanel 1.28inch-HMI ESP32 Rotary Display](https://tidd.ly/4za7Jzg)* | This is the knob. It's an ESP32-S3 with a round touchscreen and a dial. Other ESP32 boards might work if you rewrite the screen and dial settings, but I haven't tried. |
| Bluetooth headphones | I use AirPods. |
| A speaker for the alarm | Either a speaker Home Assistant can play to (Sonos, Nest and so on) or one plugged into the Pi. More on that below. |
| Home Assistant | The knob gets the time from it, plus the optional speaker, lamp and calendar. |

\* That's an affiliate link, so I earn a small commission if you buy through it, at no extra cost to you. Thank you for supporting my work!

**Picking a speaker.** A speaker plugged into the Pi (headphone jack or USB) rings even when your Wi-Fi or Home Assistant is down, because the Pi keeps its own copy of the alarm. A speaker in Home Assistant needs both to be working. I haven't tested the plugged-in option since I don't have a speaker for it. Also worth knowing: the Pi Zero 2 W and Pi 5 don't have a headphone jack, so you'd need a USB speaker or a USB audio adapter.

## How it fits together

```
 knob ──── your Wi-Fi ────> Pi ── Bluetooth ──> headphones
   │                         └── headphone jack or USB ──> speaker (optional)
   └──> Home Assistant: time, and the optional speaker, lamp and calendar
```

The knob talks to the Pi directly. Home Assistant isn't in the middle, so your alarm and meditations keep working if it goes down. Every message from the knob is signed with a pairing key the Pi makes during setup, so nothing else on your Wi-Fi can control the Pi.

## Setup

There are three parts: the Pi, the knob, and one step in Home Assistant.

### 1. The Pi

Flash **Raspberry Pi OS Lite** with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) (64-bit, or 32-bit on older Pis). In the Imager's settings, set:

- the hostname to `bedroom-pi`
- your Wi-Fi and Wireless LAN country
- your time zone (match Home Assistant's)
- SSH turned on, so you can log in from your computer

Then log in (`ssh <your user>@bedroom-pi.local`) and run:

```sh
sudo apt install -y git
git clone https://github.com/rkeys/pi-and-dial.git
bash pi-and-dial/pi/install.sh
```

The installer sets everything up and then asks you a few questions. Have your headphones ready, because it'll ask you to put them in pairing mode. At the end it shows you the Pi's **address** and a **pairing key**. Save both somewhere safe, like your password manager. You'll need them in step 3, and anyone on your Wi-Fi who has the key can control the Pi.

Last thing on the Pi: copy over an MP3 for your alarm sound, plus your meditations. From a Mac, for example:

```sh
scp my-alarm.mp3 <your user>@bedroom-pi.local:alarm.mp3
rsync -av ~/Meditations/ <your user>@bedroom-pi.local:Music/
```

Titles and album art come from the files themselves. If you're adding a lot, give the first scan a few minutes.

If you're using AirPods, pick a pair that isn't on your Apple ID (forget them on your iPhone first). Otherwise your iPhone and Mac will keep stealing them back.

Want more detail, or need to pair headphones by hand? It's all in [pi/README.md](pi/README.md).

### 2. The knob

1. Open **https://rkeys.github.io/pi-and-dial/** in Chrome, Edge or Firefox on your computer (not Safari).
2. Plug in the knob with a USB-C cable that carries data (some only charge), click **Connect**, pick **USB JTAG/serial debug unit**, then click **Install**.
3. Type in your Wi-Fi name and password when it asks.

### 3. Home Assistant

Within 15 minutes of the knob turning on, Home Assistant will find it. Go to **Settings > Devices & services**, and click **Add** on the knob. If you miss the window, unplug the knob and plug it back in.

Then open the knob's device page (**Settings > Devices & services > ESPHome**, then click the knob). Under **Configuration**, paste the pairing key from the Pi setup in step 1 into **Pi pairing key**. Your meditations show up on the knob a few seconds later.

If the knob says "Pi not connected", it can't find the Pi by its name, `bedroom-pi.local`. Some Wi-Fi routers don't support names like that. In the same **Configuration** section, replace what's in **Pi address** with the Pi's IP address. To find it, run `hostname -I` on the Pi and use the first number, something like `192.168.1.23`.

Lost the key? Run `bash ~/pi-and-dial/pi/install.sh --show-key` on the Pi.

You're set. Turn to the alarm page, pick a time, and click to turn it on.

### Extras

**Play the alarm on a speaker and turn on a lamp from the clock.** Add the blueprint with this button, then click **Create automation** and pick from the lists:

[![Add the blueprint to your Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Frkeys%2Fpi-and-dial%2Fblob%2Fmain%2Fhome-assistant%2Fnightstand_knob_blueprint.yaml)

- **Alarm speaker** plays the alarm when it goes off and stops when you snooze or turn it off.
- **Alarm sound** is what it plays. Leave it empty for the MP3 you put on the Pi, or pick anything your speaker can play, like a radio station.
- **Bedside lamp** turns on or off when you click the knob on the clock page, even with the screen dark. A script works too. Mine turns my bedside lamp on dim and red.

You can skip any of them.

**Add a calendar page.** The steps are at the top of [home-assistant/nightstand_calendar.yaml](home-assistant/nightstand_calendar.yaml). Without it, the knob just doesn't show a calendar page.

**Choose when the screen is bright.** The screen is brighter while the sun is up and dims at night. To pick your own rule, make a template binary sensor helper in Home Assistant called "Nightstand bright screen". Mine is on while the sun is up or a bedroom light is on. The knob follows it as soon as it exists.

**Skip weekends** is on to start. Your alarm turns itself off Friday at noon and back on Sunday at noon. If you need an alarm every day, turn it off.

And if you like building your own automations, the knob tells Home Assistant when the alarm goes off, snoozes, starts again and turns off, and when you click on the clock page (`esphome.nightstand_alarm`, `esphome.nightstand_alarm_snooze`, `esphome.nightstand_alarm_resume`, `esphome.nightstand_alarm_off` and `esphome.nightstand_clock_press`). I use the first one to fade my bedside light up like a sunrise.

## Using it

Swipe left and right to move between pages. The screen goes dark a few seconds after you stop touching it, and a turn or a touch wakes it back up.

| Page | Turn | Click |
| --- | --- | --- |
| Clock | Wakes the screen | Toggles your lamp, if you set one |
| Alarm | Moves the time by 5 minutes | Turns the alarm on or off |
| Meditation | Picks a meditation | Plays, pauses, or switches |
| Volume (while one's playing) | Changes the headphone volume | |
| Calendar (if you added it) | Scrolls | |

The meditation list gets shuffled into a new order every day at noon, so you're not always starting with the same one. The buttons on your headphones skip between them too.

## Updating

On the Pi: `cd ~/pi-and-dial && git pull && bash pi/install.sh`

On the knob: when there's new firmware, Home Assistant shows an update on the knob's device page. Click it.

## If something's off

| The knob says | Try this |
| --- | --- |
| "Add the pairing key" | The key in **Pi pairing key** doesn't match the Pi's. Copy it again with `install.sh --show-key`. |
| "Pi not connected" | Check the Pi is running (`systemctl --user status bedroom-pi` on the Pi), then put its IP address in the knob's **Pi address** setting. |
| `--:--` instead of the time | The knob gets the time from Home Assistant, so make sure it's connected there. |
| Nothing plays | The Pi won't play unless your headphones connect. Take them out of the case and try again. |

## About security

The pairing key means other devices on your Wi-Fi can't control the Pi, and someone can't record a message from the knob and send it again later. The connection itself isn't encrypted, though, so someone already on your Wi-Fi could see which meditation is playing. Album art and the alarm sound don't need the key, so a speaker in Home Assistant can play the sound. Please don't open port 8080 on your router.

## License

[MIT](LICENSE). It comes with no warranty, so use it at your own risk.
