; UART transmit with a parity bit (8E1 / 8O1), 115200. TX=8
; Host queues pairs: data byte, then the parity bit in bit 0.
next: pull
      set 8, 0
      wait 518
      ldx 7
bit:  out 8, lsb
      wait 518
      djnz bit
      pull
      out 8, lsb
      wait 519
      set 8, 1
      wait 517
      jmp next
