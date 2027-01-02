; SPI target, mode 3, one byte per CS. SCK=1 MOSI=2 CS=3 MISO=11
next: waitp 3, 1
      pull
      waitp 3, 0
      ldx 7
bit:  waitp 1, 0
      out 11, msb
      waitp 1, 1
      in 2, msb
      djnz bit
      push
      jmp next
