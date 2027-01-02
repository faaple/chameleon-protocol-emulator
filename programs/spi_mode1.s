; SPI controller, mode 1 (CPOL=0, CPHA=1). CS is held for all
; queued bytes. MISO=0 MOSI=8 SCK=9 CS=10
      set 9, 0
next: jcond txe 1 next
      set 10, 0
byte: pull
      ldx 7
bit:  set 9, 1
      out 8, msb [3]
      set 9, 0 [3]
      in 0, msb
      djnz bit
      push
      jcond txe 0 byte
      set 10, 1 [7]
      jmp next
