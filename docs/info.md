<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

A small programmable engine runs 16-bit instructions from a 64-word program memory to drive and sample pins with cycle-exact timing. A host loads programs and exchanges bytes over SPI. `cfg` and `xfer` drive a serial helper (`src/serial`) for NRZI, bit stuffing, CRC and receive timing. 16-byte FIFOs buffer both directions. The host protocol is defined in `src/project.v`, the instruction set in `isa.py`.

Two engines run independently. SPI commands `05 n` (select engine), `02 m` (run mask) and `06 hi lo` (bit i gives pin 8+i to engine 1) are described in `src/project.v`.

## How to test

Use a 60 MHz clock. Over SPI (mode 0, SCK at most 6 MHz): stop the engine (`02 00`), load an assembled program (`01 00` then words, high byte first), run (`02 01`), then send bytes (`03 xx`) or read them (`04 00 00`).

Engine 0 has a 128-byte transmit FIFO so a minimum Ethernet frame fits; engine 1 has 16 bytes.

#### Protocols (programs/)

UART, SPI, I2C, PS/2 (host and device), JTAG IDCODE read, SWD register read, USB packets, 10BASE-T transmit, CAN transmit (stuffing and CRC done by the host, `hostlib.py`).

#### Programmable CRC and stuffing

`cfg poly0..3` (bit-reversed polynomial), `cfg crcfmt` (bit 7 invert, bit 6 start at ones, bits 5:0 width), `cfg res0..3` (expected residue), then `cfg crc, 4`. `cfg stuff` sets the run length (bits 3:0) and whether both level

#### Compute instructions

`mov`, `xor`, `and`, `add` on the shift registers, a scratch register `y` and the loop counter, plus `jcond zero`. With them the chip can match addresses and build replies without the host (`programs/uart_responder.s`, `programs/i2c_target_match.s`).

#### Firmware variants

| Area | Programs |
|---|---|
| UART | `uart_*_9600`, `uart_*_1m`, `uart_*_parity` (host computes parity), `uart_rx_check` (framing) |
| SPI | `spi_mode0..3`, `spi_target_mode0..3`, `spi_target_burst` (mode 0) |
| I2C | `i2c` (100 kHz), `i2c_400k`: register write and read (write pointer, then read) |
| Debug | `swd_write`, `jtag_shift` (whole bytes) |
| PS/2 | `ps2_send` (host to device) |

#### Arbitration loss

`cfg watch` names the pin that carries the bus level. `jcond clash` is true when the last shifted-out bit was 1 but that pin reads 0; with bit 7 set, `xfer tx` checks every bit itself, stops driving and sets `jcond lost`. See `programs/can_tx.s` and `programs/i2c_multi_write.s`.

## External hardware

A microcontroller as SPI host. I2C needs pull-up resistors.