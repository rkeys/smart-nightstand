# Smart Nightstand

In an effort to keep my phone out of my bedroom, I built a smart nightstand dial that replaces the jobs my phone used to do. This is the code behind it, from my video [I built this to get my phone out of my bedroom (& you can too) - YouTube](https://www.youtube.com/watch?v=8R2XDvenw1k).

Feel free to use it as-is, or fork it and make it yours.

<img src="docs/images/dial-demo.gif" alt="Turning and clicking the dial on the nightstand to pick and play a meditation" width="600">

## What it does

This replaces your clock, alarm, and calendar. It can play meditations, music, and alarms, and connects to Home Assistant for more advanced smart home automations.

It has two parts:

- **The dial** is a small round touchscreen you turn and click to control everything. It can be mounted to the side of your nightstand.
- **The Pi** is a small computer you can tuck out of sight. It's what stores and plays any audio files.

## What you need

| Part | Notes |
| --- | --- |
| [Elecrow CrowPanel 1.28inch-HMI ESP32 Rotary Display](https://tidd.ly/4za7Jzg)* | This is the dial. Other ESP32 boards may work but are untested. |
| For the mount (optional) | The two 3D-printed parts ([on Printables](https://go.rebeccakeys.com/dial-mount)), a 2-1/8" (54 mm) hole saw, 3 flat-head wood screws (#6 x 1/2") and a small screwdriver. It fits a nightstand side or other flat panel 17–22 mm (11/16"–7/8") thick. |
| Raspberry Pi with Wi-Fi and Bluetooth | I had an extra Pi 3 B+ and used that.<br><br>A Pi Zero 2 W, 3, 4 or 5 should work too, or any Debian or Ubuntu computer with Bluetooth. I haven't tested those. |
| microSD card and the Pi's power supply | The official power supply is best. A weak one can make the Pi drop Wi-Fi. |
| Bluetooth headphones | Any that pair over Bluetooth. |
| A speaker for the alarm | Any speaker Home Assistant can play to, like a Sonos, a Google Nest or a Bluetooth speaker. |
| Home Assistant | It plays the alarm, and runs the optional lights and calendar. |

\* This is an affiliate link, which sends me a small commission at no extra cost to you. Thank you for supporting my work!

## Setup

### Part 1: The Pi

1. Flash **Raspberry Pi OS Lite** onto your microSD card with [Raspberry Pi Imager](https://www.raspberrypi.com/software/) (64-bit, or 32-bit on older Pis).

   <img src="docs/images/pi-imager-os.png" alt="Raspberry Pi Imager with Raspberry Pi OS Lite (64-bit) in the list" width="437">

2. In the Imager's settings, set:
   1. Hostname: `bedroom-pi`
   2. Your Wi-Fi and Wireless LAN country
   3. Your time zone
   4. SSH turned ON, so you can log in from your computer
3. Put the card in the Pi and plug it in. Give it a couple of minutes to start up.
4. On your computer, open **Terminal** (Mac) or **PowerShell** (Windows) and log in to the Pi:

   ```sh
   ssh <your user>@bedroom-pi.local
   ```

5. Run these on the Pi to download and start the installer:

   ```sh
   sudo apt install -y git
   git clone https://github.com/rkeys/smart-nightstand.git
   bash smart-nightstand/pi/install.sh
   ```

6. Answer the installer's questions. Have your headphones ready, because it will ask you to put them in pairing mode.
   - **Important:** I recommend using a dedicated pair of headphones for this so you don't have issues with other devices competing for the connection.
7. At the end, the installer shows the Pi's **address** and a **pairing key**. Save both somewhere safe, like your password manager. You'll need them in part 3, and anyone on your Wi-Fi who has the key can control the Pi.
8. Open a new Terminal or PowerShell window on your computer (not logged in to the Pi) and run the command below to copy any audio files to the Pi. These could be meditations, music, etc. These assume your audio files are in a folder called `Audio` in your home folder, so change that if yours are somewhere else.

   Mac:

   ```sh
   rsync -av ~/Audio/ <your user>@bedroom-pi.local:Music/
   ```

   Windows:

   ```powershell
   scp -r $HOME\Audio <your user>@bedroom-pi.local:Music/
   ```

   Titles and album art come from the files themselves. If you're adding a lot, give the first scan a few minutes.

Want more detail, or need to pair headphones by hand? See [pi/README.md](pi/README.md).

### Part 2: The dial

<img src="docs/images/dial-mounted.jpg" alt="The dial mounted in the side of a wooden nightstand" width="457">

1. Open **https://rkeys.github.io/smart-nightstand/** in Chrome, Edge or Firefox on your computer (not Safari).
2. Plug in the dial with a USB-C cable that carries data (some only charge).
3. Click **Connect**, pick **USB JTAG/serial debug unit**, then click **Install**.
4. Type in your Wi-Fi name and password when it asks.

### Part 3: Home Assistant

1. Within 15 minutes of the dial turning on, Home Assistant will find it. Go to **Settings > Devices & services** and click **Add** on **Nightstand Dial**. If you miss the window, unplug the dial and plug it back in.

   ![The dial under Discovered in Home Assistant, with an Add button](docs/images/ha-discovered-knob.png)

2. Open the dial's device page: **Settings > Devices & services > ESPHome**, then click **Nightstand Dial**.
3. Under **Configuration**, paste the pairing key from part 1 into **Pi pairing key**. Your meditations or music show up on the dial a few seconds later.
   - If you lost the key, run `bash ~/smart-nightstand/pi/install.sh --show-key` on the Pi.

   ![The Pi address and Pi pairing key fields on the dial's device page](docs/images/ha-pi-pairing-key.png)

4. Troubleshooting: If the dial says "Pi not connected", it can't find the Pi by its name, `bedroom-pi.local`. Some Wi-Fi routers don't support names like that. In the same **Configuration** section, replace what's in **Pi address** with the Pi's IP address. To find it, run `hostname -I` on the Pi and use the first number.
5. Add the blueprint with this button, then click **Create automation**:

   [![Add the blueprint to your Home Assistant](https://my.home-assistant.io/badges/blueprint_import.svg)](https://my.home-assistant.io/redirect/blueprint_import/?blueprint_url=https%3A%2F%2Fgithub.com%2Frkeys%2Fsmart-nightstand%2Fblob%2Fmain%2Fhome-assistant%2Fsmart_nightstand_blueprint.yaml)

6. Fill in the automation, then click **Save**:

   | Option | Required? | What it does |
   | --- | --- | --- |
   | **Dial** | Yes | The nightstand dial you just set up. |
   | **Alarm speaker and sound** | Yes | Choose a speaker, then what it plays, like a radio station or a song you've uploaded. It stops when you snooze or turn the alarm off. |
   | **Alarm volume** | Yes (starts at 40%) | How loud the speaker plays the alarm. The speaker stays at this volume afterwards. |
   | **Wake-up script** | Optional | Runs once when the alarm goes off for more custom automations. Use it to wake up your house: fade a lamp up like a sunrise, open the blinds, or start the coffee. |
   | **Bedside lights** | Optional | To use the dial for toggling a nightlight, pick your target light here. Clicking the dial on the clock page turns it on or off. |
   | **Brightness** and **Color** | Optional | How bright and what color the bedside lights come on. I use a dim red light for jotting things down at night. |

7. Turn the dial to the alarm page, pick a time, and click to turn it on. You're set!

### Part 4: Mount the dial (optional)

You can leave the dial loose on your nightstand, but mounting it in the side looks cleanest and makes it easy to reach. The mount fits a 2-1/8" (54 mm) hole in any flat panel 17–22 mm thick.

1. 3D-print the two parts. The print settings are on [Printables](https://go.rebeccakeys.com/dial-mount).
2. Read **Before you drill** on Printables. The inside of the panel needs a flat, clear area 80 mm (3-1/4") wide.
3. Follow the install steps on [Printables](https://go.rebeccakeys.com/dial-mount) to drill the hole and screw the dial in.
4. Plug the dial into power.

### Extras

**Add a calendar page.** The steps are at the top of [home-assistant/nightstand_calendar.yaml](home-assistant/nightstand_calendar.yaml). Without it, the dial just doesn't show a calendar page.

**Skip weekends** is on by default for the alarm. It turns itself off Friday at noon and back on Sunday at noon. If you need an alarm every day, turn off **Skip weekends** on the dial's device page in Home Assistant.

## Using it

Swipe left and right to move between pages. The screen goes dark a few seconds after you stop touching it, and a turn or a touch wakes it back up.

| Page | Turn | Click |
| --- | --- | --- |
| Clock | Wakes the screen | Turns your lights on or off, if you set them |
| Alarm | Moves the time by 5 minutes | Turns the alarm on or off |
| Meditation | Scrolls through meditations or music | Plays, pauses, or switches |
| Volume (while one's playing) | Changes the headphone volume | |
| Calendar (if you added it) | Scrolls | |

The list gets shuffled into a new order every day at noon, so you're not always starting with the same one.

## Updating

On the Pi: `cd ~/smart-nightstand && git pull && bash pi/install.sh`

On the dial: When there's new firmware, Home Assistant will show an update on the dial's device page.

## Troubleshooting

| The dial says | Try this |
| --- | --- |
| "Add the pairing key" | The key in **Pi pairing key** doesn't match the Pi's. Copy it again with `install.sh --show-key`. |
| "Pi not connected" | Check the Pi is running (`systemctl --user status bedroom-pi` on the Pi), then put its IP address in the dial's **Pi address** setting. |
| `--:--` instead of the time | The dial gets the time from Home Assistant, so make sure it's connected there. |
| Nothing plays | The Pi won't play unless your headphones connect. Take them out of the case and try again. |

## About security

The pairing key means other devices on your Wi-Fi can't control the Pi, and someone can't record a message from the dial and send it again later. The connection itself isn't encrypted, though, so someone already on your Wi-Fi could see what's playing. Album art doesn't need the key, so the dial can load it. Keeping port 8080 closed on your router is recommended, so only devices on your home Wi-Fi can reach the Pi.

## License

[MIT](LICENSE)
