#!/usr/bin/env python3
import struct
import smbus
import subprocess
import time

# Global settings
I2C_ADDR = 0x36
CHARGE_GPIO = 16  # BCM number: 1 = charging disabled, 0 = charging enabled


def read_word(bus, register):
    try:
        read = bus.read_word_data(I2C_ADDR, register)
    except OSError:
        # If there is a collision, wait a tiny bit and try one more time
        time.sleep(0.1)
        read = bus.read_word_data(I2C_ADDR, register)
    return struct.unpack("<H", struct.pack(">H", read))[0]


def read_charge_gpio():
    # pinctrl uses the BCM number, so it does not depend on the kernel's GPIO numbering.
    # It only reads the level and does not change the pin.
    try:
        result = subprocess.run(["pinctrl", "lev", str(CHARGE_GPIO)],
                                capture_output=True, text=True, check=True)
        return result.stdout.strip()
    except (subprocess.CalledProcessError, FileNotFoundError) as e:
        print(f"Error reading GPIO value: {e}")
        return None


bus = smbus.SMBus(1)  # /dev/i2c-1

voltage = read_word(bus, 2) * 1.25 / 1000 / 16
capacity = min(read_word(bus, 4) / 256, 100)
gpio_value = read_charge_gpio()

print(" ")
print("********************")
print(f"GPIO {CHARGE_GPIO} value is: {gpio_value}")

if gpio_value == "1":
    print("Charging disabled")
if gpio_value == "0":
    print("Charging enabled")

print("********************")
print("Voltage:%5.2fV" % voltage)

if 3.87 <= voltage <= 4.25:
    print("Voltage Level Full")
elif 3.7 <= voltage < 3.87:
    print("Voltage Level High")
elif 3.55 <= voltage < 3.7:
    print("Voltage Level Medium")
elif 3.4 <= voltage < 3.55:
    print("Voltage Level Low")
elif voltage < 3.4:
    print("Voltage Level Critical")
else:
    print("Voltage Level Unknown")

print("Battery:%5i%%" % capacity)

if capacity == 100:
    print("Battery FULL")
if capacity < 20:
    print("Battery Low")

print("********************")
print(" ")
