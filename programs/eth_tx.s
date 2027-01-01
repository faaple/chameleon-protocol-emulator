; 10BASE-T transmit only. D+=20 D-=21 (to an external driver), 6 clocks/bit.
; Queue in one frame: 7 x 0x55, 0xD5, then 60+ bytes. FCS is added here.
      cfg mode, 4        ; Manchester
      cfg pins, 20
      cfg period, 6
      set 20, 0
      set 21, 0
      dir 20, out
      dir 21, out
next: ldx 234            ; about 16 ms between link pulses
idle: jcond txe 0 send
      wait 4095
      djnz idle
      set 20, 1 [5]      ; 100 ns link pulse
      set 20, 0
      jmp next
send: cfg crc, 3         ; CRC32
      ldx 7
pre:  pull
      xfer tx, 8
      djnz pre
data: pull
      xfer tx, 8, crc
      jcond txe 0 data
      xfer tx, crc
      xfer tx, eop
      jmp next
