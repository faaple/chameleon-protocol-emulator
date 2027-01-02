; SWD controller: connect, then write one register. SWCLK=9 SWDIO=16
; Queue 16 bytes in one frame: 9E E7, FF x 7, 00, request, 4 data bytes (LSB
; first), parity (bit 0). Pushes the ACK (bits 7:5); status 1 = OK, 2 = not.
      set 9, 0
next: jcond txe 1 next
      dir 16, out
      set 16, 1
      ldx 55               ; line reset
rst:  set 9, 1 [7]
      set 9, 0 [7]
      djnz rst
      mov osr, 10          ; 11 header bytes
      mov isr, osr
      mov y, isr
hdr:  pull
      ldx 7
hbit: out 16, lsb [7]
      set 9, 1 [7]
      set 9, 0
      djnz hbit
      mov isr, y
      jcond zero 1 ack
      add isr, 255
      mov y, isr
      jmp hdr
ack:  dir 16, in [7]       ; turnaround
      set 9, 1 [7]
      set 9, 0 [7]
      ldx 2
abit: in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz abit
      push
      and isr, 0xe0
      xor isr, 0x20
      jcond zero 0 fail
      set 9, 1 [7]
      set 9, 0 [7]
      dir 16, out          ; turnaround done
      mov osr, 3
      mov isr, osr
      mov y, isr
data: pull
      ldx 7
dbit: out 16, lsb [7]
      set 9, 1 [7]
      set 9, 0
      djnz dbit
      mov isr, y
      jcond zero 1 par
      add isr, 255
      mov y, isr
      jmp data
par:  pull
      out 16, lsb [7]
      set 9, 1 [7]
      set 9, 0 [7]
      cfg status, 1
      jmp next
fail: cfg status, 2
drop: pull                 ; discard the unused data
      jcond txe 0 drop
      jmp next
