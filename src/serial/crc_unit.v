// CRC of 1..32 bits, reflected form. Presets: 1 CRC5, 2 CRC16 (USB), 3 CRC32.
// Kind 4 uses the programmed polynomial, width, init, inversion and residue.
// crc_now includes this cycle's received bit.
`default_nettype none
module crc_unit (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        load,        // select a CRC and restart it
    input  wire [2:0]  load_kind,
    input  wire        cfg_poly,    // write one byte of the custom settings
    input  wire        cfg_residue,
    input  wire        cfg_format,
    input  wire [1:0]  cfg_byte,
    input  wire [7:0]  cfg_value,
    input  wire        rx_feed,
    input  wire        rx_bit,
    input  wire        tx_feed,
    input  wire        tx_bit,
    output wire [5:0]  width,       // 0 = off
    output wire        invert,      // send the CRC inverted
    output wire [31:0] crc_now,
    output wire        crc_ok
);
    reg [31:0] crc, user_poly, user_residue;
    reg [7:0]  format;              // {invert, init_ones, width[5:0]}
    reg [2:0]  kind;

    wire on = (kind != 3'd0);
    wire [31:0] poly    = (kind == 3'd1) ? 32'h00000014 :
                          (kind == 3'd2) ? 32'h0000A001 :
                          (kind == 3'd3) ? 32'hEDB88320 : user_poly;
    wire [31:0] residue = (kind == 3'd1) ? 32'h00000006 :
                          (kind == 3'd2) ? 32'h0000B001 :
                          (kind == 3'd3) ? 32'hDEBB20E3 : user_residue;

    assign width  = (kind == 3'd1) ? 6'd5  : (kind == 3'd2) ? 6'd16 :
                    (kind == 3'd3) ? 6'd32 : (kind == 3'd4) ? format[5:0] : 6'd0;
    assign invert = (kind == 3'd4) ? format[7] : 1'b1;

    function [31:0] step(input [31:0] c, input b, input [31:0] p);
        step = (c[0] ^ b) ? ((c >> 1) ^ p) : (c >> 1);
    endfunction

    assign crc_now = (rx_feed && on) ? step(crc, rx_bit, poly) : crc;
    assign crc_ok  = on && (crc_now == residue);

    wire [31:0] user_init = format[6] ? (32'hFFFFFFFF >> (6'd32 - format[5:0]))
                                      : 32'h0;

    always @(posedge clk) begin
        if (!rst_n) begin
            crc <= 0; kind <= 0; user_poly <= 0; user_residue <= 0; format <= 0;
        end else begin
            if (cfg_poly)    user_poly[{cfg_byte, 3'b0} +: 8]    <= cfg_value;
            if (cfg_residue) user_residue[{cfg_byte, 3'b0} +: 8] <= cfg_value;
            if (cfg_format)  format <= cfg_value;
            if (load) begin
                kind <= load_kind;
                crc  <= (load_kind == 3'd1) ? 32'h0000001F :
                        (load_kind == 3'd2) ? 32'h0000FFFF :
                        (load_kind == 3'd3) ? 32'hFFFFFFFF :
                        (load_kind == 3'd4) ? user_init : 32'h0;
            end else begin
                crc <= (tx_feed && on) ? step(crc_now, tx_bit, poly) : crc_now;
            end
        end
    end
endmodule
`default_nettype wire
