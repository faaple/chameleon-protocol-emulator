; SPI target, mode 2, one byte per CS. SCK=1 MOSI=2 CS=3 MISO=11
next: waitp 3, 1
      pull
      waitp 3, 0
      ldx 7
bit:  out 11, msb
      waitp 1, 0
      in 2, msb
      waitp 1, 1
      djnz bit
      push
      jmp next
