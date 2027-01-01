; JTAG controller: read IDCODE. TDI=8 TCK=9 TMS=10 TDO=0. Any byte starts it.
      set 9, 0
      set 8, 0
next: pull
      set 10, 1
      ldx 4
rst:  set 9, 1 [7]       ; 5 clocks with TMS=1: Test-Logic-Reset
      set 9, 0 [7]
      djnz rst
      set 10, 0          ; Run-Test/Idle
      set 9, 1 [7]
      set 9, 0 [7]
      set 10, 1          ; Select-DR
      set 9, 1 [7]
      set 9, 0 [7]
      set 10, 0          ; Capture-DR, then Shift-DR
      set 9, 1 [7]
      set 9, 0 [7]
      set 9, 1 [7]
      set 9, 0 [7]
      ldx 7
b0:   set 9, 1 [7]
      in 0, lsb
      set 9, 0 [7]
      djnz b0
      push
      ldx 7
b1:   set 9, 1 [7]
      in 0, lsb
      set 9, 0 [7]
      djnz b1
      push
      ldx 7
b2:   set 9, 1 [7]
      in 0, lsb
      set 9, 0 [7]
      djnz b2
      push
      ldx 7
b3:   set 9, 1 [7]
      in 0, lsb
      set 9, 0 [7]
      djnz b3
      push
      jmp next
