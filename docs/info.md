<!---

This file is used to generate your project datasheet. Please fill in the information below and delete any unused
sections.

You can also include images in this folder and reference them in the markdown. Each image must be less than
512 kb in size, and the combined size of all images must be less than 1 MB.
-->

## How it works

The Chameleon Protocol Emulator is a hardware design implemented in Verilog.
It emulates the target communication protocol by processing input signals
and generating the corresponding output responses.

A small programmable engine runs 16-bit instructions from a 64-word program memory to drive and sample pins with cycle-exact timing. A host loads programs and exchanges bytes over SPI. The protocol is defined in `src/project.v`, the instruction set in `isa.py`.

## How to test

Use a 60 MHz clock. Over SPI (mode 0, SCK at most 6 MHz): stop the engine (`02 00`), load an assembled program (`01 00` then words, high byte first), run (`02 01`), then send bytes (`03 xx`) or read them (`04 00 00`).

## External hardware

A microcontroller as SPI host. I2C needs pull-up resistors.