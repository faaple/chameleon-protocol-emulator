; PS/2 receiver. CLK=22 DATA=23. Pushes the byte, then parity in bit 7.
next: waitp 22, 1
      waitp 22, 0        ; start bit
      waitp 22, 1
      ldx 7
bit:  waitp 22, 0
      in 23, lsb
      waitp 22, 1
      djnz bit
      push
      waitp 22, 0
      in 23, lsb         ; parity
      waitp 22, 1
      push
      waitp 22, 0        ; stop
      jmp next
