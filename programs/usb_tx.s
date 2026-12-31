; Low-speed USB data packet. D+=16, D-=17, 40 clocks/bit at 60 MHz.
; Host queues the whole packet first: 0x80 (SYNC), PID, 0..8 data bytes
      cfg mode, 3        ; NRZI + bit stuffing
      cfg pins, 16
      cfg period, 40
next: jcond txe 1 next
      cfg crc, 2         ; CRC16, reset
      pull
      xfer tx, 8         ; SYNC
      pull
      xfer tx, 8         ; PID
data: jcond txe 1 end
      pull
      xfer tx, 8, crc
      jmp data
end:  xfer tx, crc
      xfer tx, eop
      jmp next
