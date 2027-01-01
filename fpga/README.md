# DE10-Lite bring-up

1. PC: `python fpga/make_hex.py`
2. Quartus Prime Lite: open `fpga/de10_lite.qpf`, compile, check Timing Analyzer
   has no negative slack, then program the `.sof` over USB-Blaster.
3. Copy `fpga/pico/chip.py`, `bringup.py` and the `hex/` folder to the Pico 2.

## Wiring (40-pin header pin numbers)

| Signal | Header pin | Connect to |
|---|---|---|
| MISO (uo7) | 8 | Pico GP16 |
| CS (ui5) | 24 | Pico GP17 |
| SCK (ui7) | 26 | Pico GP18 |
| MOSI (ui6) | 25 | Pico GP19 |
| GND | 12 or 30 | Pico and every module |
| 3.3 V | 29 | flash / BME280 VCC |
| uo0 (TX, MOSI) | 1 | CP2102 RXD, or flash DI |
| uo1 (SCK) | 2 | flash CLK |
| uo2 (CS) | 3 | flash CS |
| ui0 (RX, MISO) | 19 | CP2102 TXD, or flash DO |
| uio0 (SDA) | 9 | BME280 SDA |
| uio1 (SCL) | 10 | BME280 SCL |

Never connect 5 V (header pin 11) or a 5 V signal to any GPIO.
W25Q64: /WP and /HOLD must be high. KEY0 resets the design.
