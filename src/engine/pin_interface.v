`default_nettype none

module pin_interface (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [23:0] pins_in,

    input  wire [4:0]  pin_select,
    input  wire [3:0]  pin_index,

    input  wire        write_out,
    input  wire        write_oe,
    input  wire        out_value,
    input  wire        oe_value,

    // Serial helper drives a pair of pins (bits 23..8).
    input  wire        serial_drive,
    input  wire        serial_release,
    input  wire [15:0] serial_mask,
    input  wire [15:0] serial_value,

    output wire        pin_level,
    output wire [23:0] pins_sync,
    output reg  [15:0] pin_out,
    output reg  [15:0] pin_oe
);
    reg [23:0] sync1, sync2;

    // Two-stage input synchronizer, retained from the original design.
    always @(posedge clk) begin
        if (!rst_n) begin
            sync1 <= 24'b0;
            sync2 <= 24'b0;
        end else begin
            sync1 <= pins_in;
            sync2 <= sync1;
        end
    end

    assign pin_level = sync2[pin_select];
    assign pins_sync = sync2;

    // Serial drive first, then the instruction's own write on top of it.
    reg [15:0] next_out, next_oe;
    always @* begin
        next_out = pin_out;
        next_oe  = pin_oe;
        if (serial_drive) begin
            next_out = (pin_out & ~serial_mask) | (serial_value & serial_mask);
            next_oe  = pin_oe | serial_mask;
        end
        if (serial_release)
            next_oe = next_oe & ~serial_mask;
        if (write_out)
            next_out[pin_index] = out_value;
        if (write_oe)
            next_oe[pin_index] = oe_value;
    end

    always @(posedge clk) begin
        if (!rst_n) begin
            pin_out <= 16'h00FF;
            pin_oe  <= 16'h00FF;
        end else begin
            pin_out <= next_out;
            pin_oe  <= next_oe;
        end
    end
endmodule

`default_nettype wire
