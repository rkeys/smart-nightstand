# Nightstand dial

ESPHome firmware for the [Elecrow CrowPanel 1.28inch-HMI ESP32 Rotary Display](https://tidd.ly/4za7Jzg)*: an ESP32-S3 with a 240×240 round touchscreen (GC9A01A screen, CST816 touch) and a turning ring you can also press. Most people should use the install page in the [main README](../README.md) and never touch these files.

\* This is an affiliate link, which sends me a small commission at no extra cost to you. Thank you for supporting my work!

| File | What it is |
| --- | --- |
| `nightstand-dial.yaml` | The firmware: pages, alarm, meditations, and talking to the Pi. |
| `nightstand-dial.factory.yaml` | What the install page builds: the file above plus Wi-Fi setup from the browser and firmware updates through Home Assistant. |

## Settings

On the dial's device page in Home Assistant, under **Configuration**. They're saved on the dial.

| Setting | What it does |
| --- | --- |
| Pi address | Where the Pi is. Defaults to `bedroom-pi.local`; use the Pi's IP address if the dial can't find it by name. |
| Pi pairing key | The key the Pi's installer showed at the end. To see it again, run `bash ~/smart-nightstand/pi/install.sh --show-key` on the Pi. |

The alarm speaker and sound, and the bedside lights, are set in the blueprint ([home-assistant/smart_nightstand_blueprint.yaml](../home-assistant/smart_nightstand_blueprint.yaml)), which acts on the events the dial sends.

The dial fires these Home Assistant events, which your own automations can use too: `esphome.nightstand_alarm` (the alarm goes off), `esphome.nightstand_alarm_snooze`, `esphome.nightstand_alarm_resume` (it goes off again after a snooze), `esphome.nightstand_alarm_off` and `esphome.nightstand_clock_press` (a click on the clock page).

Under **Controls** are the alarm time, the alarm on/off switch and **Skip weekends**, which turns the alarm off Friday at noon and back on Sunday at noon. The screen backlight shows up there too.

**Screen brightness:** 60% when it's bright in the room, 25% when it's dark. By default that follows the sun (`sun.sun`). If a `binary_sensor.nightstand_bright_screen` exists in Home Assistant, the dial follows that instead, and anything but `on` means dim.

## Other boards

The alarm, meditation and Home Assistant parts work on any ESP32 that runs ESPHome. The screen, touch, dial and backlight sections (pins, display driver, and the page layout drawn for a 240×240 round screen) are written for this board. Another board would need those rewritten. That's untested.

## Building it yourself

To change the firmware, adopt the dial in the ESPHome Device Builder add-on (it offers to when it finds the dial), or copy `nightstand-dial.yaml` into it. The file has no network firmware updates, so nobody on your Wi-Fi can replace the firmware. To update yours over Wi-Fi, add this with your own key:

```yaml
ota:
  - platform: esphome
    password: !secret ota_password
```

The first install of your own build needs the USB cable.
