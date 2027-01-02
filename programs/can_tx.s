; CAN data frame at 500 kbit/s. TXD=8, RXD=0 (through a transceiver).
; The chip does bit stuffing and CRC15. Host queues: {SOF, ID[10:4]},
; {ID[3:0], RTR, IDE, r0, DLC[3]}, {DLC[2:0], 00000}, then the data bytes.
; Status after the frame: 1 = acknowledged, 2 = no ACK, 3 = arbitration lost
; (queue the frame again). It does not wait for bus idle before starting.
      cfg pins, 8
      cfg period, 120
      cfg stuff, 0x15    ; after 5 equal bits, either level
      cfg poly0, 0xD1    ; 0x4599 bit-reversed = 0x4CD1
      cfg poly1, 0x4C
      cfg crcfmt, 15     ; 15 bits, starts at zero, not inverted
next: jcond txe 1 next
      cfg mode, 2        ; NRZ with stuffing
      cfg crc, 4
      cfg watch, 0x80      ; arbitration: compare TXD with RXD (pin 0)
      pull
      xfer tx, 8, crc, msb ; SOF, ID[10:4]
      pull
      xfer tx, 5, crc, msb ; ID[3:0], RTR
      wait 95              ; past the sample point of RTR
      jcond lost 1 lose
      cfg watch, 0         ; end of the arbitration field
      xfer tx, 3, crc, msb ; IDE, r0, DLC[3]
      pull
      xfer tx, 3, crc, msb
data: jcond txe 1 end
      pull
      xfer tx, 8, crc, msb
      jmp data
end:  xfer tx, crc
      xfer tx, 1, one    ; CRC delimiter (a pending stuff bit goes first)
      cfg mode, 0        ; stuffing off
      xfer tx, 1, one    ; ACK slot
      wait 80
      jpin 0 0 ack
      cfg status, 2
      jmp tail
ack:  cfg status, 1
tail: xfer tx, 8, one    ; ACK delimiter, end of frame, intermission
      xfer tx, 3, one
      xfer tx, eop
      jmp next
lose: cfg status, 3        ; another node won: drop the rest of this frame
drain: jcond txe 1 next
      pull
      jmp drain
