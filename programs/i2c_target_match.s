; I2C target that answers only to address byte 0xA0. SDA=18 SCL=19
      set 18, 0
      set 19, 0
next: waitp 18, 1
      waitp 18, 0
      jpin 19 1 start      ; SDA fell while SCL high: START
      jmp next
start: ldx 7
      waitp 19, 0
bit:  waitp 19, 1
      in 18, msb
      waitp 19, 0
      djnz bit
      mov y, isr
      xor isr, 0xa0
      jcond zero 0 next    ; not our address: leave SDA alone (NACK)
      mov isr, y
      dir 18, out          ; ACK
      waitp 19, 1
      waitp 19, 0
      dir 18, in
      push                 ; tell the host we were addressed
      jmp next
