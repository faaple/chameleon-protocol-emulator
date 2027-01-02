// Serial helper used by cfg / xfer: settings, CRC, transmitter, receiver.
// Low-speed USB: D+ = pin 'base', D- = base + 1, J = (0,1).
`default_nettype none
module serial_unit (
    input  wire        clk,
    input  wire        rst_n,
    input  wire [23:0] pins,          // synchronised inputs
    input  wire        cfg_exec,
    input  wire        xfer_exec,
    input  wire [11:0] imm,
    input  wire [7:0]  osr,
    output wire        xfer_done,
    output wire        osr_shift,
    output wire        isr_load,
    output wire [7:0]  isr_value,
    output wire        eop,
    output wire        error,
    output wire        crc_ok,
    output wire        underrun,
    output wire        lost,
    output wire        watch_level,
    output wire        status_we,
    output wire [7:0]  status_data,
    output wire [15:0] pin_mask,      // pins 23..8
    output wire        pin_drive,
    output wire        pin_release,
    output wire [15:0] pin_value
);
    localparam C_MODE = 4'd0, C_PINS = 4'd1, C_PERIOD = 4'd2,
               C_CRC = 4'd3, C_STATUS = 4'd4,
               C_FORMAT = 4'd9, C_STUFF = 4'd10, C_WATCH = 4'd15;
    // 5..8: polynomial bytes 0..3, 11..14: residue bytes 0..3

    wire [3:0] creg = imm[11:8];
    wire [7:0] cval = imm[7:0];

    reg       nrzi, stuff, manch;
    reg [4:0] base;
    reg [7:0] period;
    reg [3:0] stuff_len;
    reg       stuff_both;
    reg [4:0] watch;          // pin compared with the bit being sent
    reg       arb;            // let xfer tx stop itself when a bit is lost

    // xfer tx options: imm[7] MSB first, imm[8] send ones (no osr)
    wire data_bit = imm[8] ? 1'b1 : imm[7] ? osr[7] : osr[0];

    always @(posedge clk) begin
        if (!rst_n) begin
            nrzi <= 1'b1; stuff <= 1'b1; manch <= 1'b0; base <= 5'd16; period <= 8'd40;
            stuff_len <= 4'd6; stuff_both <= 1'b0;
            watch <= 5'd0; arb <= 1'b0;
        end else if (cfg_exec) begin
            case (creg)
                C_MODE:   {manch, stuff, nrzi} <= cval[2:0];
                C_PINS:   base <= cval[4:0];
                C_PERIOD: period <= cval;
                C_STUFF:  {stuff_both, stuff_len} <= cval[4:0];
                C_WATCH:  begin watch <= cval[4:0]; arb <= cval[7]; end
                default: ;
            endcase
        end
    end

    assign status_we   = cfg_exec && (creg == C_STATUS);
    assign status_data = cval;

    wire is_rx = imm[11];
    wire tx_done, rx_done, tx_feed, tx_bit_dp, tx_bit_dm;
    wire rx_feed, rx_bit;
    wire [5:0] crc_width;
    wire       crc_invert;
    wire       poly_byte = (creg >= 4'd5) && (creg <= 4'd8);
    wire       res_byte  = (creg >= 4'd11) && (creg <= 4'd14);
    wire [3:0] byte_base = poly_byte ? creg - 4'd5 : creg - 4'd11;
    wire [31:0] crc;
    wire tx_drive, tx_mid;

    crc_unit u_crc (
        .clk(clk), .rst_n(rst_n),
        .load(cfg_exec && creg == C_CRC), .load_kind(cval[2:0]),
        .cfg_poly(cfg_exec && poly_byte), .cfg_residue(cfg_exec && res_byte),
        .cfg_format(cfg_exec && creg == C_FORMAT),
        .cfg_byte(byte_base[1:0]), .cfg_value(cval),
        .rx_feed(rx_feed), .rx_bit(rx_bit),
        .tx_feed(tx_feed), .tx_bit(data_bit),
        .width(crc_width), .invert(crc_invert), .crc_now(crc), .crc_ok(crc_ok)
    );

    tx_serializer u_tx (
        .clk(clk), .rst_n(rst_n), .nrzi(nrzi), .stuff(stuff), .manch(manch), .period(period),
        .stuff_len(stuff_len), .stuff_both(stuff_both),
        .arb(arb), .line(watch_level),
        .arb_clear(cfg_exec && creg == C_WATCH), .lost_now(lost),
        .exec(xfer_exec && !is_rx),
        .send_crc(imm[5]), .send_eop(imm[6]), .feed_crc(imm[4]),
        .count(imm[3:0]), .data_bit(data_bit), .take_osr(!imm[8]),
        .crc(crc), .crc_width(crc_width), .crc_invert(crc_invert),
        .done(tx_done), .shift(osr_shift), .crc_feed(tx_feed),
        .drive(tx_drive), .mid(tx_mid), .dp(tx_bit_dp), .dm(tx_bit_dm),
        .release_pins(pin_release), .underrun(underrun)
    );

    wire [23:0] shifted = pins >> base;
    wire [31:0] all_pins = {8'd0, pins};
    assign watch_level = all_pins[watch];
    wire [23:0] mask    = 24'd3 << base;
    wire [23:0] value   = {22'd0, tx_bit_dm, tx_bit_dp} << base;

    rx_deserializer u_rx (
        .clk(clk), .rst_n(rst_n), .nrzi(nrzi), .stuff(stuff), .period(period),
        .stuff_len(stuff_len), .stuff_both(stuff_both),
        .dp(shifted[0]), .dm(shifted[1]),
        .exec(xfer_exec && is_rx), .arm(imm[6]),
        .done(rx_done), .take(isr_load), .byte_now(isr_value),
        .eop_now(eop), .error_now(error),
        .crc_feed(rx_feed), .crc_bit(rx_bit)
    );

    assign pin_drive = tx_drive || tx_mid;
    assign xfer_done = is_rx ? rx_done : tx_done;
    assign pin_mask  = mask[23:8];
    assign pin_value = value[23:8];

    wire _unused = &{byte_base[3:2], shifted[23:2], mask[7:0], value[7:0], 1'b0};
endmodule
`default_nettype wire
