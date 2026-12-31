; SPI controller, mode 0. MISO=0  MOSI=8  SCK=9  CS=10
      set 9, 0
      set 10, 1
      set 8, 0
next: pull
      set 10, 0
      ldx 7
bit:  out 8, msb [3]
      set 9, 1 [3]
      in 0, msb
      set 9, 0
      djnz bit
      push
      set 10, 1
      jmp next
