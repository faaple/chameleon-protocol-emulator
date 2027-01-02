; JTAG controller. TDI=8 TCK=9 TMS=10 TDO=0. Queue (command, value) pairs:
;   0  clock the 8 value bits out on TMS (LSB first) to move the TAP
;   1  shift 8 bits through TDI/TDO with TMS=0; pushes the TDO byte
;   2  same, but TMS=1 on the last bit (leaves the Shift state)
      set 9, 0
next: pull
      mov isr, osr
      jcond zero 1 tms
      xor isr, 1
      jcond zero 1 data
      pull                 ; last byte
      set 10, 0
      ldx 6
lbit: out 8, lsb [3]
      set 9, 1 [3]
      in 0, lsb
      set 9, 0
      djnz lbit
      set 10, 1
      out 8, lsb [3]
      set 9, 1 [3]
      in 0, lsb
      set 9, 0
      push
      jmp next
data: pull
      set 10, 0
      ldx 7
bit:  out 8, lsb [3]
      set 9, 1 [3]
      in 0, lsb
      set 9, 0
      djnz bit
      push
      jmp next
tms:  pull
      ldx 7
tbit: out 10, lsb [3]
      set 9, 1 [3]
      set 9, 0
      djnz tbit
      jmp next
