; UART command responder, no host needed. RX=0 TX=8, 115200 at 60 MHz.
; Receives a byte: '?' is answered with 'K', anything else is echoed with
; bit 5 flipped (upper <-> lower case).
next: waitp 0, 1
      waitp 0, 0
      wait 778
      ldx 7
rx:   in 0, lsb
      wait 518
      djnz rx
      mov y, isr
      xor isr, 0x3f        ; '?'
      jcond zero 1 ask
      mov isr, y
      xor isr, 0x20
      mov osr, isr
      jmp send
ask:  mov osr, 0x4b        ; 'K'
send: set 8, 0
      wait 518
      ldx 7
tx:   out 8, lsb
      wait 518
      djnz tx
      set 8, 1
      wait 517
      jmp next
