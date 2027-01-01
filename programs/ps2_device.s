; PS/2 device, about 12.5 kHz. CLK=22 DATA=23 (open drain).
; Host queues 2 bytes: data, then {1 (stop), parity} in bits 1:0.
      set 22, 0
      set 23, 0
next: jcond txe 1 next
      pull
      dir 23, out        ; start bit
      wait 1200
      dir 22, out
      wait 2400
      dir 22, in
      wait 1200
      ldx 7
bit:  outod 23, lsb
      wait 1200
      dir 22, out
      wait 2400
      dir 22, in
      wait 1200
      djnz bit
      pull
      outod 23, lsb      ; parity
      wait 1200
      dir 22, out
      wait 2400
      dir 22, in
      wait 1200
      outod 23, lsb      ; stop
      wait 1200
      dir 22, out
      wait 2400
      dir 22, in
      wait 1200
      jmp next
