; Any CRC can be programmed: CRC-8/MAXIM (1-Wire) appended to queued bytes.
; NRZ on pin 8, 40 clocks per bit.
      cfg mode, 0
      cfg pins, 8
      cfg period, 40
      cfg poly0, 0x8C
      cfg crcfmt, 8
next: jcond txe 1 next
      cfg crc, 4
data: pull
      xfer tx, 8, crc
      jcond txe 0 data
      xfer tx, crc
      xfer tx, eop
      jmp next
