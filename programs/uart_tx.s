; 115200 8N1 at 60 MHz (521 cycles/bit). TX = pin 8
      set 8, 1          ; Initialize TX idle state
next: pull
      set 8, 0
      wait 518
      ldx 7
bit:  out 8, lsb
      wait 518
      djnz bit
      set 8, 1
      wait 517
      jmp next
