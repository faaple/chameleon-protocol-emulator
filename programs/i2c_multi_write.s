; I2C write, 100 kHz, for a bus with other controllers. SDA=16 SCL=17
; Queue {addr<<1, data...}. Status 1 = done, 2 = NACK, 3 = arbitration lost.
      cfg watch, 16        ; "clash" = we released SDA but it is low
next: jcond txe 1 next
      waitp 17, 1
      waitp 16, 1
      dir 16, out          ; START
      wait 296
      dir 17, out
send: pull
      ldx 7
bit:  outod 16, msb
      wait 296
      dir 17, in
      waitp 17, 1
      jcond clash 1 lose
      wait 296
      dir 17, out
      djnz bit
      dir 16, in           ; ACK
      wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      in 16, msb
      dir 17, out
      jcond isr0 1 fail
      jcond txe 0 send
      cfg status, 1
stop: dir 16, out
      wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      dir 16, in
      wait 296
      jmp next
fail: cfg status, 2
      jmp stop
lose: cfg status, 3        ; both lines are already released
drain: jcond txe 1 next
      pull
      jmp drain
