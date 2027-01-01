; SWD controller: read a register. SWCLK=9 SWDIO=16
; Queue in one frame: 9E E7, FF x 7, 00, then the request (11 bytes, LSB first).
; The first line reset is generated here, so the frame fits a 16-byte FIFO.
; Returns: ACK (bits 7:5), 4 data bytes, parity (bit 7).
      set 9, 0
next: jcond txe 1 next
      dir 16, out
      set 16, 1
      ldx 55             ; line reset: 56 clocks with SWDIO high
rst:  set 9, 1 [7]
      set 9, 0 [7]
      djnz rst
send: pull
      ldx 7
sbit: out 16, lsb [7]
      set 9, 1 [7]
      set 9, 0
      djnz sbit
      jcond txe 0 send
      dir 16, in [7]     ; turnaround
      set 9, 1 [7]
      set 9, 0 [7]
      ldx 2
ack:  in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz ack
      push
      ldx 7
d0:   in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz d0
      push
      ldx 7
d1:   in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz d1
      push
      ldx 7
d2:   in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz d2
      push
      ldx 7
d3:   in 16, lsb
      set 9, 1 [7]
      set 9, 0 [7]
      djnz d3
      push
      in 16, lsb         ; parity
      set 9, 1 [7]
      set 9, 0 [7]
      push
      set 9, 1 [7]       ; turnaround
      set 9, 0 [7]
      jmp next
