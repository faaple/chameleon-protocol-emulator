; PS/2 host-to-device command. CLK=22 DATA=23 (open drain).
; Queue 2 bytes: data, then {1 (stop), odd parity} in bits 1:0.
; Status 1 when the device has acknowledged.
next: jcond txe 1 next
      pull
      dir 22, out          ; hold CLK low for over 100 us
      wait 4095
      wait 2500
      dir 23, out          ; request to send
      dir 22, in
      waitp 22, 1
      ldx 7
bit:  waitp 22, 0
      outod 23, lsb
      waitp 22, 1
      djnz bit
      pull
      waitp 22, 0
      outod 23, lsb        ; parity
      waitp 22, 1
      waitp 22, 0
      outod 23, lsb        ; stop: releases DATA
      waitp 22, 1
      waitp 23, 0          ; device acknowledges
      waitp 22, 0
      waitp 22, 1
      cfg status, 1
      jmp next
