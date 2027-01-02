; UART transmit, 1000000 baud 8N1 (60 clocks per bit). TX=8
next: pull
      set 8, 0
      wait 57
      ldx 7
bit:  out 8, lsb
      wait 57
      djnz bit
      set 8, 1
      wait 56
      jmp next
