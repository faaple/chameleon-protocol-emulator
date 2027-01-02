; UART receive, 115200, with framing check: a byte whose stop bit is low is
; dropped and reported as status 2. RX=0
next: waitp 0, 1
      waitp 0, 0
      wait 778
      ldx 7
bit:  in 0, lsb
      wait 518
      djnz bit
      jpin 0 1 good        ; middle of the stop bit
      cfg status, 2
      jmp next
good: push
      jmp next
