; 115200 8N1 at 60 MHz. RX = pin 0
next: waitp 0, 1
      waitp 0, 0
      wait 778        ; to the middle of data bit 0
      ldx 7
bit:  in 0, lsb
      wait 518
      djnz bit
      push
      jmp next
