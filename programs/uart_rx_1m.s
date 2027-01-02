; UART receive, 1000000 baud 8N1. RX=0
next: waitp 0, 1
      waitp 0, 0
      wait 87
      ldx 7
bit:  in 0, lsb
      wait 57
      djnz bit
      push
      jmp next
