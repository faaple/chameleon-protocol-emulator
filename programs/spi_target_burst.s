; SPI target, mode 0, any number of bytes per CS. SCK=1 MOSI=2 CS=3 MISO=11
; One reply byte is fetched ahead, and is discarded if CS rises first.
next: waitp 3, 1
      waitp 3, 0
byte: pull
      ldx 7
      out 11, msb          ; first bit before the first clock
poll: jpin 1 1 rose
      jpin 3 1 next        ; CS released: frame over
      jmp poll
bit:  out 11, msb
      waitp 1, 1
rose: in 2, msb
      waitp 1, 0
      djnz bit
      push
      jmp byte
