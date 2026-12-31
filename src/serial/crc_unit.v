// CRC5 / CRC16 (USB, reflected). crc_now is the value after this cycle's
// received bit; the transmitter's bit is added on top of it at the clock edge.
`default_nettype none
module crc_unit (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        load,       // select a CRC and restart it
    input  wire [1:0]  load_kind,  // 0 off, 1 CRC5, 2 CRC16
    input  wire        rx_feed,
    input  wire        rx_bit,
    input  wire        tx_feed,
    input  wire        tx_bit,
    output reg  [1:0]  kind,
    output wire [15:0] crc_now,
    output wire        crc_ok
);
    reg [15:0] crc;
    wire on = (kind == 2'd1) || (kind == 2'd2);
    wire [15:0] poly = (kind == 2'd1) ? 16'h0014 : 16'hA001;

    function [15:0] step(input [15:0] c, input b, input [15:0] p);
        step = (c[0] ^ b) ? ((c >> 1) ^ p) : (c >> 1);
    endfunction

    assign crc_now = (rx_feed && on) ? step(crc, rx_bit, poly) : crc;
    assign crc_ok  = (kind == 2'd1 && crc_now == 16'h0006) ||
                     (kind == 2'd2 && crc_now == 16'hB001);

    always @(posedge clk) begin
        if (!rst_n) begin
            crc <= 0; kind <= 0;
        end else if (load) begin
            kind <= load_kind;
            crc  <= (load_kind == 2'd1) ? 16'h001F :
                    (load_kind == 2'd2) ? 16'hFFFF : 16'h0000;
        end else begin
            crc <= (tx_feed && on) ? step(crc_now, tx_bit, poly) : crc_now;
        end
    end
endmodule
`default_nettype wire
