; CAN, raw transmit only, 500 kbit/s (120 clocks/bit). TXD=8 (to a transceiver)
; The HOST does stuffing and CRC15 (see hostlib.py); the chip only times bits.
next: jcond txe 1 next
byte: pull
      ldx 6
bit:  out 8, msb
      wait 117
      djnz bit
      out 8, msb
      wait 115
      jcond txe 0 byte
      jmp next
