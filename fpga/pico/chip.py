# MicroPython host driver for the Pico 2.
# GP16=MISO GP17=CS GP18=SCK GP19=MOSI
from machine import Pin, SPI

cs = Pin(17, Pin.OUT, value=1)
spi = SPI(0, baudrate=1_000_000, polarity=0, phase=0,
          sck=Pin(18), mosi=Pin(19), miso=Pin(16))

def frame(*data):
    out, back = bytes(data), bytearray(len(data))
    cs(0)
    spi.write_readinto(out, back)
    cs(1)
    return back

def stop():
    frame(2, 0)

def load(engine, name):
    with open("hex/%s.hex" % name) as f:
        words = [int(line, 16) for line in f if line.strip()]
    frame(5, engine)
    frame(1, 0, *[b for w in words for b in (w >> 8, w & 255)])

def owner(mask):
    frame(6, mask >> 8, mask & 255)

def run(mask):
    frame(2, mask)

def send(engine, *data):
    frame(5, engine)
    frame(3, *data)

def recv(engine):
    frame(5, engine)
    got = []
    while len(got) < 32:
        _, status, data = frame(4, 0, 0)
        if not status & 2:
            break
        got.append(data)
    return got
