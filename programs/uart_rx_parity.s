; UART receive with parity, 115200. Pushes the data, then the parity bit in
; bit 7; the host checks it. RX=0
next: waitp 0, 1
      waitp 0, 0
      wait 778
      ldx 7
bit:  in 0, lsb
      wait 518
      djnz bit
      push
      in 0, lsb
      push
      jmp next
