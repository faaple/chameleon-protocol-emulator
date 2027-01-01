// Transmitter: bit timer, NRZI or Manchester, stuffing, CRC append, packet end.
`default_nettype none
module tx_serializer (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        nrzi,
    input  wire        stuff,
    input  wire        manch,       // Manchester: ~bit, then bit mid-period
    input  wire [7:0]  period,
    input  wire        exec,        // an "xfer tx" instruction is active
    input  wire        send_crc,
    input  wire        send_eop,
    input  wire        feed_crc,
    input  wire [3:0]  count,
    input  wire        data_bit,    // osr[0]
    input  wire [31:0] crc,
    input  wire [1:0]  crc_kind,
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
    reg [2:0] ones;
    reg [1:0] tail;
    reg       level, sending, late;

    wire ready    = (timer <= 8'd1);                  // bit boundary reached
    wire late_now = late || (timer == 0 && sending);
    wire has_crc  = (crc_kind != 2'd0);
    wire [5:0] width = !send_crc ? {2'b0, count} :
                       (crc_kind == 2'd1) ? 6'd5 :
                       (crc_kind == 2'd2) ? 6'd16 : 6'd32;
    wire last = (n + 6'd1 >= width);
    assign mid = mid_pending &&
                 ({1'b0, timer} == {1'b0, period} - {2'b0, period[7:1]} + 9'd1);
    reg finish;                                       // Manchester packet end

    reg send, bit_value;
    wire base_level = sending ? level : 1'b0;         // idle is J
    wire next_level = nrzi ? (base_level ^ !bit_value) : bit_value;
    wire [2:0] base_ones = sending ? ones : 3'd0;

    always @* begin
        done = 0; shift = 0; crc_feed = 0; drive = 0; dp = 0; dm = 0;
        release_pins = 0; send = 0; bit_value = 0; finish = 0;
        if (exec && ready) begin
            if (stuff && ones == 3'd6) begin
                send = 1;                             // stuffed zero
            end else if (send_eop) begin
                if (manch) begin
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
                    send = 1; bit_value = !crc[n[4:0]];
                    done = last;
                end else done = 1;
            end else begin
                send = 1; bit_value = data_bit; shift = 1;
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
            timer <= 0; n <= 0; ones <= 0; tail <= 0;
            level <= 0; sending <= 0; late <= 0; underrun <= 0;
            mid_pending <= 0; mid_bit <= 0;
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
                ones    <= !bit_value ? 3'd0 :
                           (base_ones == 3'd7 ? 3'd7 : base_ones + 3'd1);
            end
            if (exec && ready && !(stuff && ones == 3'd6)) begin
                if (send_eop)
                    tail <= tail + 2'd1;              // wraps to 0 on release
                else if (send)
                    n <= done ? 6'd0 : n + 6'd1;
            end
            if (release_pins || finish) begin
                sending <= 1'b0; ones <= 0;
            end
        end
    end
endmodule
`default_nettype wire
