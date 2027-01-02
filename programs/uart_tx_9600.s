; UART transmit, 9600 baud 8N1 (6250 clocks per bit). TX=8
next: pull
      set 8, 0
      wait 4095
      wait 2151
      ldx 7
bit:  out 8, lsb
      wait 4095
      wait 2151
      djnz bit
      set 8, 1
      wait 4095
      wait 2150
      jmp next
