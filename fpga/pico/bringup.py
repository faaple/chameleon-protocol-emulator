# Run one test at a time from the MicroPython REPL, e.g.  import bringup; bringup.flash()
import time
import chip

def _start(name0, name1=None):
    chip.stop()
    chip.owner(0)
    chip.load(0, name0)
    if name1:
        chip.load(1, name1)
    chip.run(3 if name1 else 1)
    chip.recv(0)                      # drop stale bytes
    if name1:
        chip.recv(1)

def link():
    """No wires beyond the Pico: status of an idle engine should be 0x01."""
    chip.stop()
    chip.frame(5, 0)
    print("status", hex(chip.frame(4, 0, 0)[1]))

def uart():
    """CP2102: RXD <- uo0, TXD -> ui0, GND. Open a terminal at 115200."""
    _start("uart_tx", "uart_rx")
    chip.send(0, *b"hello from the chip\r\n")
    print("type in the terminal; Ctrl-C to stop")
    while True:
        for b in chip.recv(1):
            chip.send(0, b)
            print("received", hex(b))
        time.sleep_ms(1)

def _spi(*data):
    _start("spi_burst")
    chip.send(0, *data)
    time.sleep_ms(2)
    return [hex(b) for b in chip.recv(0)]

def flash():
    """W25Q64 JEDEC ID. CLK<-uo1 CS<-uo2 DI<-uo0 DO->ui0."""
    print(_spi(0x9F, 0, 0, 0))        # expect ?, 0xef, 0x40, 0x17

def bme_spi():
    """BME280 chip ID over SPI. SCK<-uo1 CSB<-uo2 SDI<-uo0 SDO->ui0."""
    print(_spi(0xD0, 0))              # expect ?, 0x60

def bme_i2c():
    """BME280 address probe. SDA=uio0, SCL=uio1 (pull-ups needed)."""
    _start("i2c_probe")
    for address in (0x76, 0x77):
        chip.send(0, address << 1)
        time.sleep_ms(2)
        got = chip.recv(0)
        print(hex(address), "ACK" if got and not got[0] & 1 else "no answer", got)
