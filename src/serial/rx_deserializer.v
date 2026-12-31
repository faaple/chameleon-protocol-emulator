// Receiver: clock recovery, SYNC detect, NRZI decode, bit unstuffing.
// Runs in the background once armed. The *_now outputs include this cycle.
`default_nettype none
module rx_deserializer (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       nrzi,
    input  wire       stuff,
    input  wire [7:0] period,
    input  wire       dp,
    input  wire       dm,
    input  wire       exec,       // an "xfer rx" instruction is active
    input  wire       arm,        // ...of the "sync" kind
    output wire       done,
    output wire       take,       // byte_now is consumed into isr
    output reg  [7:0] byte_now,
    output reg        eop_now,
    output reg        error_now,
    output reg        crc_feed,
    output reg        crc_bit
);
    localparam OFF = 2'd0, HUNT = 2'd1, DATA = 2'd2;

    reg [1:0] state, state_now;
    reg [7:0] phase, shreg, byte_reg;
    reg [2:0] ones, count;
    reg [1:0] zeros;
    reg       prev_line, prev_bit, valid, eop, error;

    reg [7:0] phase_now, shreg_now;
    reg [2:0] ones_now, count_now;
    reg [1:0] zeros_now;
    reg       prev_line_now, prev_bit_now, valid_now, bit_value;

    always @* begin
        state_now = state; phase_now = phase; shreg_now = shreg;
        byte_now = byte_reg; ones_now = ones; count_now = count;
        zeros_now = zeros; prev_line_now = prev_line;
        prev_bit_now = prev_bit; valid_now = valid; eop_now = eop;
        error_now = error; crc_feed = 0; crc_bit = 0; bit_value = 0;

        if (state != OFF) begin
            if (dp != prev_line) begin                // resync on every edge
                prev_line_now = dp; phase_now = 0;
            end else begin
                phase_now = ({1'b0, phase} + 9'd1 >= {1'b0, period}) ?
                            8'd0 : phase + 8'd1;
            end
            if (phase_now == (period >> 1)) begin
                if (!dp && !dm) begin                 // SE0
                    if (state == DATA) begin
                        eop_now = 1; state_now = OFF;
                        error_now = error || (count != 0);
                    end
                end else begin
                    bit_value = nrzi ? (dp == prev_bit) : dp;
                    prev_bit_now = dp;
                    if (state == HUNT) begin
                        if (bit_value && zeros == 2'd3) begin
                            state_now = DATA; ones_now = 3'd1;
                            shreg_now = 0; count_now = 0;
                        end
                        zeros_now = bit_value ? 2'd0 :
                                    (zeros == 2'd3 ? 2'd3 : zeros + 2'd1);
                    end else if (stuff && ones == 3'd6) begin
                        error_now = error || bit_value;
                        ones_now = 0;
                    end else begin
                        ones_now = !bit_value ? 3'd0 :
                                   (ones == 3'd7 ? 3'd7 : ones + 3'd1);
                        crc_feed = 1; crc_bit = bit_value;
                        shreg_now = {bit_value, shreg[7:1]};
                        count_now = count + 3'd1;
                        if (count == 3'd7) begin
                            error_now = error || valid;   // overrun
                            byte_now = shreg_now; valid_now = 1;
                        end
                    end
                end
            end
        end
    end

    wire arming = exec && arm && (state == OFF);
    assign take = exec && !arm && valid_now;
    assign done = exec && (arm ? (!arming && state_now == DATA)
                               : (valid_now || eop_now));

    always @(posedge clk) begin
        if (!rst_n) begin
            state <= OFF; phase <= 0; shreg <= 0; byte_reg <= 0;
            ones <= 0; count <= 0; zeros <= 0; prev_line <= 0;
            prev_bit <= 0; valid <= 0; eop <= 0; error <= 0;
        end else begin
            state <= state_now; phase <= phase_now; shreg <= shreg_now;
            byte_reg <= byte_now; ones <= ones_now; count <= count_now;
            zeros <= zeros_now; prev_line <= prev_line_now;
            prev_bit <= prev_bit_now; valid <= take ? 1'b0 : valid_now;
            eop <= eop_now; error <= error_now;
            if (arming) begin
                state <= HUNT; zeros <= 0; prev_bit <= 0; prev_line <= 0;
                phase <= 0; valid <= 0; eop <= 0; error <= 0;
            end
        end
    end
endmodule
`default_nettype wire
