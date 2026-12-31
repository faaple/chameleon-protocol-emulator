; I2C target (engine 1): ACKs any address and reports it. SDA=18 SCL=19
      set 18, 0
      set 19, 0
next: waitp 19, 1
      waitp 18, 1
      waitp 18, 0        ; START
      ldx 7
      waitp 19, 0
bit:  waitp 19, 1
      in 18, msb
      waitp 19, 0
      djnz bit
      dir 18, out        ; ACK
      waitp 19, 1
      waitp 19, 0
      dir 18, in
      push
      jmp next
