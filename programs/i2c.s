; I2C controller, 100 kHz, clock stretching honoured. SDA=16 SCL=17
; Write: queue {addr<<1, data...}      Read: queue {addr<<1|1, count-1}
; One SPI frame per transaction. Register read = write the register number,
; then read. Status 2 = a byte was not acknowledged.
next: jcond txe 1 next
      dir 16, out          ; START
      wait 296
      dir 17, out
      pull
      mov isr, osr
      mov y, isr           ; remember the address byte
send: ldx 7
bit:  outod 16, msb
      wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      dir 17, out
      djnz bit
      dir 16, in           ; ACK from the target
      wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      in 16, msb
      dir 17, out
      jcond isr0 1 fail
      mov isr, y
      jcond isr0 1 read
      jcond txe 1 stop
      pull
      jmp send
read: pull
      mov isr, osr
      mov y, isr           ; bytes still wanted after this one
rd:   dir 16, in
      ldx 7
rbit: wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      in 16, msb
      dir 17, out
      djnz rbit
      push
      mov isr, y
      jcond zero 1 last    ; leave SDA released: NACK
      dir 16, out          ; ACK
last: wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      dir 17, out
      mov isr, y
      jcond zero 1 stop
      add isr, 255
      mov y, isr
      jmp rd
fail: cfg status, 2
stop: dir 16, out
      wait 296
      dir 17, in
      waitp 17, 1
      wait 296
      dir 16, in
      wait 296
      jmp next
