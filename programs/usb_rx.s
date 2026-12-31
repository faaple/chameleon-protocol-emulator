; Low-speed USB receive. Pushes PID and all following bytes (CRC included).
; status: 1 = good packet, 2 = bad
      cfg mode, 3
      cfg pins, 16
      cfg period, 40
next: cfg crc, 0
      xfer rx, sync
      xfer rx, 8          ; PID
      push
      jcond isr0 0 hand   ; handshake packets carry no CRC
      jcond isr1 1 data
      cfg crc, 1          ; token: CRC5
      jmp body
data: cfg crc, 2          ; data: CRC16
body: xfer rx, 8
      jcond eop 1 done
      push
      jmp body
done: jcond err 1 bad
      jcond crcok 1 good
bad:  cfg status, 2
      jmp next
hand: xfer rx, 8          ; should end at once with EOP
      jcond eop 0 bad
      jcond err 1 bad
good: cfg status, 1
      jmp next
