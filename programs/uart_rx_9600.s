; UART receive, 9600 baud 8N1. RX=0
next: waitp 0, 1
      waitp 0, 0
      wait 4095
      wait 4095
      wait 1180
      ldx 7
bit:  in 0, lsb
      wait 4095
      wait 2151
      djnz bit
      push
      jmp next
