// Transmitter: bit timer, NRZI, bit stuffing, CRC append and end-of-packet.
`default_nettype none
module tx_serializer (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        nrzi,
    input  wire        stuff,
    input  wire [7:0]  period,
    input  wire        exec,        // an "xfer tx" instruction is active
    input  wire        send_crc,
    input  wire        send_eop,
    input  wire        feed_crc,
    input  wire [3:0]  count,
    input  wire        data_bit,    // osr[0]
    input  wire [15:0] crc,
    input  wire [1:0]  crc_kind,
    output reg         done,
    output reg         shift,       // consume one bit of osr
    output reg         crc_feed,
    output reg         drive,       // set D+ / D-
    output reg         dp,
    output reg         dm,
    output reg         release_pins,
    output reg         underrun
);
    reg [7:0] timer;
    reg [4:0] n;
    reg [2:0] ones;
    reg [1:0] tail;
    reg       level, sending, late;

    wire ready    = (timer <= 8'd1);                  // bit boundary reached
    wire late_now = late || (timer == 0 && sending);
    wire has_crc  = (crc_kind == 2'd1) || (crc_kind == 2'd2);
    wire [4:0] width = send_crc ? ((crc_kind == 2'd1) ? 5'd5 : 5'd16)
                                : {1'b0, count};
    wire last = (n + 5'd1 >= width);

    reg send, bit_value;
    wire base_level = sending ? level : 1'b0;         // idle is J
    wire next_level = nrzi ? (base_level ^ !bit_value) : bit_value;
    wire [2:0] base_ones = sending ? ones : 3'd0;

    always @* begin
        done = 0; shift = 0; crc_feed = 0; drive = 0; dp = 0; dm = 0;
        release_pins = 0; send = 0; bit_value = 0;
        if (exec && ready) begin
            if (stuff && ones == 3'd6) begin
                send = 1;                             // stuffed zero
            end else if (send_eop) begin
                if (tail < 2'd2) begin
                    drive = 1;                        // SE0
                end else if (tail == 2'd2) begin
                    drive = 1; dm = 1;                // J
                end else begin
                    release_pins = 1; done = 1;
                end
            end else if (send_crc) begin
                if (has_crc) begin
                    send = 1; bit_value = !crc[n[3:0]];
                    done = last;
                end else done = 1;
            end else begin
                send = 1; bit_value = data_bit; shift = 1;
                crc_feed = feed_crc; done = last;
            end
        end
        if (send) begin
            drive = 1; dp = next_level; dm = !next_level;
        end
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            timer <= 0; n <= 0; ones <= 0; tail <= 0;
            level <= 0; sending <= 0; late <= 0; underrun <= 0;
        end else begin
            timer <= drive ? period : (timer != 0 ? timer - 8'd1 : 8'd0);
            late  <= drive ? 1'b0 : late_now;
            if (drive && sending && late_now)
                underrun <= 1'b1;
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
                    n <= done ? 5'd0 : n + 5'd1;
            end
            if (release_pins) begin
                sending <= 1'b0; ones <= 0;
            end
        end
    end
endmodule
`default_nettype wire
