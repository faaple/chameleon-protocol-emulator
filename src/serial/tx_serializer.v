// Transmitter: bit timer, NRZI or Manchester, stuffing, CRC append, packet end.
`default_nettype none
module tx_serializer (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        nrzi,
    input  wire        stuff,
    input  wire        manch,       // Manchester: ~bit, then bit mid-period
    input  wire [3:0]  stuff_len,   // stuff after this many bits
    input  wire        stuff_both,  // 0: runs of ones, 1: runs of either level
    input  wire        arb,         // watch for a lost bit
    input  wire        line,        // the watched pin
    input  wire        arb_clear,
    output wire        lost_now,    // we sent a 1 and read a 0
    input  wire [7:0]  period,
    input  wire        exec,        // an "xfer tx" instruction is active
    input  wire        send_crc,
    input  wire        send_eop,
    input  wire        feed_crc,
    input  wire [3:0]  count,
    input  wire        data_bit,    // next bit to send
    input  wire        take_osr,    // data_bit comes from osr
    input  wire [31:0] crc,
    input  wire [5:0]  crc_width,
    input  wire        crc_invert,
    output reg         done,
    output reg         shift,       // consume one bit of osr
    output reg         crc_feed,
    output reg         drive,       // set D+ / D-
    output reg         dp,
    output reg         dm,
    output reg         release_pins,
    output reg         underrun,
    output wire        mid          // second Manchester half (background)
);
    reg [7:0] timer;
    reg [5:0] n;
    reg       mid_pending, mid_bit;
    reg [3:0] run;                  // length of the current run
    reg       last_bit;
    reg [1:0] tail;
    reg       level, sending, late, lost;

    // Sample three quarters of the way through each bit.
    wire [7:0] quarter = {2'b0, period[7:2]};
    wire hit = arb && sending && last_bit && !line && quarter != 0 &&
               ({1'b0, timer} == {1'b0, quarter} + 9'd1);
    // Registered, to keep the comparison out of the next-instruction path.
    assign lost_now = lost;

    wire ready    = (timer <= 8'd1);                  // bit boundary reached
    wire late_now = late || (timer == 0 && sending);
    wire has_crc  = (crc_width != 6'd0);
    wire [5:0] width = send_crc ? crc_width : {2'b0, count};
    wire pending  = stuff && run == stuff_len;
    wire nrz      = !nrzi && !manch;
    wire last = (n + 6'd1 >= width);
    assign mid = mid_pending && !lost_now &&
                 ({1'b0, timer} == {1'b0, period} - {2'b0, period[7:1]} + 9'd1);
    reg finish;                                       // Manchester packet end

    reg send, bit_value;
    wire base_level = sending ? level : 1'b0;         // idle is J
    wire next_level = nrzi ? (base_level ^ !bit_value) : bit_value;
    wire [3:0] base_run = sending ? run : 4'd0;
    wire same = stuff_both ? (base_run != 0 && bit_value == last_bit) : bit_value;
    wire [3:0] next_run = same ? (base_run == 4'd15 ? 4'd15 : base_run + 4'd1)
                               : (stuff_both ? 4'd1 : 4'd0);

    always @* begin
        done = 0; shift = 0; crc_feed = 0; drive = 0; dp = 0; dm = 0;
        release_pins = 0; send = 0; bit_value = 0; finish = 0;
        if (exec && lost_now) begin
            done = 1;                                 // give up: drive nothing
        end else if (exec && ready) begin
            if (pending) begin
                send = 1;                             // stuffed bit
                bit_value = stuff_both ? !last_bit : 1'b0;
            end else if (send_eop) begin
                if (nrz) begin
                    finish = 1; done = 1;             // just end the packet
                end else if (manch) begin
                    drive = 1; dp = (tail != 2'd3);   // TP_IDL, then 0/0
                    finish = (tail == 2'd3); done = finish;
                end else if (tail < 2'd2) begin
                    drive = 1;                        // SE0
                end else if (tail == 2'd2) begin
                    drive = 1; dm = 1;                // J
                end else begin
                    release_pins = 1; done = 1;
                end
            end else if (send_crc) begin
                if (has_crc) begin
                    send = 1; bit_value = crc[n[4:0]] ^ crc_invert;
                    done = last;
                end else done = 1;
            end else begin
                send = 1; bit_value = data_bit; shift = take_osr;
                crc_feed = feed_crc; done = last;
            end
        end
        if (send) begin
            drive = 1;
            dp = manch ? !bit_value : next_level;
            dm = !dp;
        end
        if (mid) begin
            dp = mid_bit; dm = !mid_bit;
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            timer <= 0; n <= 0; run <= 0; last_bit <= 0; tail <= 0;
            level <= 0; sending <= 0; late <= 0; underrun <= 0;
            mid_pending <= 0; mid_bit <= 0; lost <= 0;
        end else begin
            timer <= drive ? period : (timer != 0 ? timer - 8'd1 : 8'd0);
            late  <= drive ? 1'b0 : late_now;
            if (drive && sending && late_now)
                underrun <= 1'b1;
            if (drive) begin
                mid_pending <= send && manch;
                if (send) mid_bit <= bit_value;
            end else if (mid) begin
                mid_pending <= 1'b0;
            end
            if (send) begin
                sending <= 1'b1;
                level   <= next_level;
                run      <= next_run;
                last_bit <= bit_value;
            end
            if (exec && ready && !pending && !lost_now) begin
                if (send_eop && !nrz)
                    tail <= tail + 2'd1;              // wraps to 0 on release
                else if (send)
                    n <= done ? 6'd0 : n + 6'd1;
            end
            if (release_pins || finish) begin
                sending <= 1'b0; run <= 0;
            end
            if (hit) begin
                sending <= 1'b0; run <= 0; n <= 0; tail <= 0;
                mid_pending <= 1'b0;
            end
            if (arb_clear)  lost <= 1'b0;
            else if (hit)   lost <= 1'b1;
        end
    end
endmodule
`default_nettype wire
