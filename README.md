# Pi and dial

In an effort to keep my phone out of my bedroom, I built a smart nightstand dial that replaces the jobs my phone used to do. This is the code behind it, from my video [LINK TO VIDEO].

Feel free to use this as-is or fork it and make it yours.

## What it does

This replaces your clock, alarm, and calendar. It can play meditations, music, and alarms, and connects to Home Assistant for more advanced smart home automations.

## What you need

| Part | Notes |
| --- | --- |
| Raspberry Pi with Wi-Fi and Bluetooth | I had an extra Pi 3 B+, and used that. A Pi Zero 2 W, 3, 4 or 5 should work too, or any Debian or Ubuntu computer with Bluetooth. I haven't tested those. |
| microSD card and the Pi's power supply | Official power supply recommended to avoid Wi-Fi issues. |
| [Elecrow CrowPanel 1.28inch-HMI ESP32 Rotary Display](https://tidd.ly/4za7Jzg)* | This is an ESP32-S3 with a round touchscreen and a dial. Other ESP32 boards may work if you rewrite the screen and dial settings, but I haven't tested. |
| Bluetooth headphones | Any that pair over Bluetooth. |
| A mount for the knob (optional) | [My 3D-printable mount on Printables](https://go.rebeccakeys.com/go/dial-mount). |
| A speaker for the alarm | Any speaker Home Assistant can play to, like a Sonos, a Google Nest or bluetooth speaker. |
| Home Assistant | This runs the alarm, plus optional add-ons like calendar and light automations. |


\* This is an affiliate link, which sends me a small commission at no extra cost to you. Thank you for supporting my work!

## How it fits together

```
 knob ──── your Wi-Fi ────> Pi ── Bluetooth ──> headphones
   └──> Home Assistant: time, the alarm speaker, and the optional lights and calendar
```

For meditations, the knob talks to the Pi directly. Home Assistant isn't in the middle, so they keep working if it goes down. The alarm is different: the knob keeps the time and goes off on its own, but the sound plays through Home Assistant. **Important: If your Wi-Fi or Home Assistant is down in the morning, the alarm won't make a sound.** The knob has no speaker of its own.

## Setup

There are three parts: the Pi, the knob, and Home Assistant. Do them in this order.

### Part 1: The Pi

1. Flash **Raspberry Pi OS Lite** onto the microSD card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) (64-bit, or 32-bit on older Pis). In the Imager's settings, set:
   - the hostname to `bedroom-pi`
   - your Wi-Fi and Wireless LAN country
   - your time zone (match Home Assistant's)
   - SSH turned on, so you can log in from your computer
2. Put the card in the Pi and plug it in. Give it a couple of minutes to start up.
3. If you're using AirPods, pick a pair that isn't on your Apple ID, and forget them on your iPhone. Otherwise your iPhone and Mac will keep stealing them back.
4. On your computer, open **Terminal** (Mac) or **PowerShell** (Windows) and log in to the Pi:

   ```sh
   ssh <your user>@bedroom-pi.local
   ```

5. Run these on the Pi to download and launch the installer:

   ```sh
   sudo apt install -y git
   git clone https://github.com/rkeys/pi-and-dial.git
   bash pi-and-dial/pi/install.sh
   ```

6. Answer the installer's questions. Have your headphones ready, because it will ask you to put them in pairing mode.
7. At the end, the installer shows the Pi's **address** and a **pairing key**. Save both somewhere safe, like your password manager. You'll need them in part 3, and anyone on your Wi-Fi who has the key can control the Pi.
8. Copy your meditations to the Pi. Open a new Terminal or PowerShell window on your computer (not logged in to the Pi) and run the one for your computer. These assume your meditations are in a folder called `Meditations` in your home folder, so change that if yours are somewhere else.

   Mac:

   ```sh
   rsync -av ~/Meditations/ <your user>@bedroom-pi.local:Music/
   ```

   Windows:

   ```powershell
   scp -r $HOME\Meditations <your user>@bedroom-pi.local:Music/
   ```

   Titles and album art come from the files themselves. If you're adding a lot, give the first scan a few minutes.

Want more detail, or need to pair headphones by hand? It's all in [pi/README.md](pi/README.md).

### Part 2: The knob

1. Open **https://rkeys.github.io/pi-and-dial/** in Chrome, Edge or Firefox on your computer (not Safari).
2. Plug in the knob with a USB-C cable that carries data (some only charge).
3. Click **Connect**, pick **USB JTAG/serial debug unit**, then click **Install**.
4. Type in your Wi-Fi name and password when it asks.
5. If you printed the [mount](https://go.rebeccakeys.com/go/dial-mount), put the knob in it.

### 3. Part 3: Home Assistant

1. Within 15 minutes of the knob turning on, Home Assistant finds it. Go to **Settings > Devices & services** and click **Add** on the knob. If you miss the window, unplug the knob and plug it back in.

   ![The knob under Discovered in Home Assistant, with an Add button](docs/images/ha-discovered-knob.png)

2. Open the knob's device page: **Settings > Devices & services > ESPHome**, then click the knob.
3. Under **Configuration**, paste the pairing key from part 1 into **Pi pairing key**. Your meditations show up on the knob a few seconds later. (Lost the key? Run `bash ~/pi-and-dial/pi/install.sh --show-key` on the Pi.)

   ![The Pi address and Pi pairing key fields on the knob's device page](docs/images/ha-pi-pairing-key.png)

4. If the knob says "Pi not connected", it can't find the Pi by its name, `bedroom-pi.local`. Some Wi-Fi routers don't support names like that. In the same **Configuration** section, replace what's in **Pi address** with the Pi's IP address. To find it, run `hostname -I` on the Pi and use the first number, something like `192.168.1.23`.
5. Add the blueprint with this button, then click **Create automation**:

   [![Add the blueprint to your Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Frkeys%2Fpi-and-dial%2Fblob%2Fmain%2Fhome-assistant%2Fnightstand_knob_blueprint.yaml)

6. Fill in the automation, then click **Save**:
   - **Knob:** your nightstand knob.
   - **Alarm speaker and sound:** pick a speaker, then what it plays, like a radio station or a song. It stops when you snooze or turn the alarm off. Want your own MP3? Upload it under **Media** in Home Assistant's sidebar first.
   - **Alarm volume:** how loud the speaker plays the alarm. The speaker stays at this volume afterwards.
   - **Wake-up script**, **Bedside lights**, **Brightness** and **Color** are optional. More on them below.
7. Turn the knob to the alarm page, pick a time, and click to turn it on. You're set.

### Extras

**Run a script when the alarm goes off.** Pick a script in **Wake-up script** and it runs as the alarm starts. You can use it to wake up your house: fade a lamp up like a sunrise, open the blinds, or start the coffee. It runs once each morning, not again after a snooze.

**Turn on your lights from the clock.** In the blueprint's automation, pick one or more lights in **Bedside lights**, and set how bright and what color they come on. Clicking the knob on the clock page turns them on or off, even with the screen dark.

**Add a calendar page.** The steps are at the top of [home-assistant/nightstand_calendar.yaml](home-assistant/nightstand_calendar.yaml). Without it, the knob just doesn't show a calendar page.

**Skip weekends** is on to start. Your alarm turns itself off Friday at noon and back on Sunday at noon. If you need an alarm every day, turn it off.

## Using it

Swipe left and right to move between pages. The screen goes dark a few seconds after you stop touching it, and a turn or a touch wakes it back up.

| Page | Turn | Click |
| --- | --- | --- |
| Clock | Wakes the screen | Turns your lights on or off, if you set them |
| Alarm | Moves the time by 5 minutes | Turns the alarm on or off |
| Meditation | Picks a meditation | Plays, pauses, or switches |
| Volume (while one's playing) | Changes the headphone volume | |
| Calendar (if you added it) | Scrolls | |

The meditation list gets shuffled into a new order every day at noon, so you're not always starting with the same one.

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

The pairing key means other devices on your Wi-Fi can't control the Pi, and someone can't record a message from the knob and send it again later. The connection itself isn't encrypted, though, so someone already on your Wi-Fi could see which meditation is playing. Album art doesn't need the key, so the knob can load it. Please don't open port 8080 on your router.

## License

[MIT](LICENSE)
