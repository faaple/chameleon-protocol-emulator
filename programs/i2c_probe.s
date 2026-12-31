; I2C address probe, about 100 kHz. SDA=16 SCL=17 (need pull-ups)
; pushed byte, bit 0: 0 = ACK, 1 = NACK (host ignores other bits)
next: pull
      dir 16, out      ; START
      wait 298
      dir 17, out
      ldx 7
      wait 144         ; keeps the first SCL low at 4.7 us or more
bit:  outod 16, msb
      wait 148
      dir 17, in
      waitp 17, 1      ; honours clock stretching
      wait 296
      dir 17, out
      wait 144
      djnz bit
      dir 16, in       ; release SDA for ACK
      wait 148
      dir 17, in
      waitp 17, 1
      wait 148
      in 16, msb       ; ACK lands in bit 0
      wait 148
      dir 17, out
      push
      dir 16, out      ; STOP
      wait 298
      dir 17, in
      waitp 17, 1
      wait 298
      dir 16, in
      wait 298
      jmp next
