# Fix: the Pi no longer shuts down on power loss after a kernel update

**Hardware and system:** Raspberry Pi 5, Geekworm X1202 UPS, Raspberry Pi OS Bookworm, kernel `6.12.115+rpt-rpi-2712`
**Fixed:** November 2026

## Symptom

- Unplugging the power does nothing. The Pi keeps running on battery, and the UPS never switches off.
- Nothing warns you. The monitoring service has simply stopped.
- `battery.py` / `battery_v2.py` fails with `FileNotFoundError` at `gpiod.Chip(...)`.

## Cause

The scripts used fixed GPIO chip numbers (`gpiochip4`, `gpiochip0`). After a kernel update those devices no longer existed. On this system the GPIO header chip (`pinctrl-rp1`) had become `gpiochip15`.

`pld.py` crashed on start with `FileNotFoundError`. systemd retried 5 times, then gave up and left `power-monitor` in the `failed` state.

The `/sys/class/gpio/gpioNNN` numbers (`gpio585`, `gpio587`) depend on the kernel in the same way, so do not hardcode them either.

This had nothing to do with the PHP upgrade done around the same time.

## How to diagnose

```bash
systemctl status power-monitor --no-pager
journalctl -u power-monitor -n 30 --no-pager
uname -r
gpiodetect
grep -n gpiochip /home/pi/x1202/pld.py
```

In the `gpiodetect` output, look for the chip labelled `[pinctrl-rp1]`.

The service runs as user `pi` and calls `sudo systemctl poweroff`, so passwordless sudo must work:

```bash
sudo -k; sudo -n true && echo "passwordless sudo OK"
```

## Fix 1: power-loss shutdown (`pld.py`)

Find the chip by its label instead of its number. Replace

```python
chip = gpiod.Chip('gpiochip4')
```

with

```python
import glob
chip = next(c for c in map(gpiod.Chip, sorted(glob.glob('/dev/gpiochip*'))) if c.label() == 'pinctrl-rp1')
```

Or do it with one command (the original is kept as `pld.py.bak`):

```bash
sudo sed -i.bak "s|^chip = gpiod.Chip('gpiochip4')|import glob\nchip = next(c for c in map(gpiod.Chip, sorted(glob.glob('/dev/gpiochip*'))) if c.label() == 'pinctrl-rp1')|" /home/pi/x1202/pld.py
```

Then clear the failed state and restart:

```bash
sudo systemctl reset-failed power-monitor
sudo systemctl restart power-monitor
systemctl status power-monitor --no-pager
```

It should say `active (running)`. The script uses the libgpiod 1.x Python API (`get_line`), which is what Bookworm's package provides here.

## Fix 2: battery status (`battery_v3.py`)

`battery_v3.py` replaces the earlier versions:

- no `gpiod` and no chip number (the GPIO26 request was never used, so it is gone)
- reads the charging pin with `pinctrl lev 16`, which uses the fixed BCM number and does not change the pin

```bash
sudo python3 /home/pi/x1202/battery_v3.py
```

Example output:

```
GPIO 16 value is: 1
Charging disabled
********************
Voltage: 4.07V
Voltage Level Full
Battery:   86%
```

## Testing

1. **Charging control.** The pin should show `lo` (charging enabled), then `hi` (charging disabled):

   ```bash
   sudo bash /usr/local/bin/enable-charging.sh; pinctrl get 16; sudo bash /usr/local/bin/disable-charging.sh; pinctrl get 16
   ```

2. **Power loss.** Save your work and unplug the power. The Pi should shut down, then the UPS should switch off.
3. **Power return.** Plug the power back in. The Pi should boot, and `power-monitor` should start on its own.

`battery.service` showing `inactive (dead)` with `status=0/SUCCESS` is normal: it is a one-shot service.

## After every kernel update

Reboot, then check:

```bash
systemctl status power-monitor --no-pager
```

Pull the plug once to confirm the whole chain. The shutdown is triggered only by the power-loss signal, not by the battery level, so if `power-monitor` stops, nothing else shuts the Pi down before the battery runs out.
