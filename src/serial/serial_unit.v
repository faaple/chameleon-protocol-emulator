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
    input  wire        data_bit,
    output wire        xfer_done,
    output wire        osr_shift,
    output wire        isr_load,
    output wire [7:0]  isr_value,
    output wire        eop,
    output wire        error,
    output wire        crc_ok,
    output wire        underrun,
    output wire        status_we,
    output wire [7:0]  status_data,
    output wire [15:0] pin_mask,      // pins 23..8
    output wire        pin_drive,
    output wire        pin_release,
    output wire [15:0] pin_value
);
    localparam C_MODE = 4'd0, C_PINS = 4'd1, C_PERIOD = 4'd2,
               C_CRC = 4'd3, C_STATUS = 4'd4;

    wire [3:0] creg = imm[11:8];
    wire [7:0] cval = imm[7:0];

    reg       nrzi, stuff, manch;
    reg [4:0] base;
    reg [7:0] period;

    always @(posedge clk) begin
        if (!rst_n) begin
            nrzi <= 1'b1; stuff <= 1'b1; manch <= 1'b0; base <= 5'd16; period <= 8'd40;
        end else if (cfg_exec) begin
            case (creg)
                C_MODE:   {manch, stuff, nrzi} <= cval[2:0];
                C_PINS:   base <= cval[4:0];
                C_PERIOD: period <= cval;
                default: ;
            endcase
        end
    end

    assign status_we   = cfg_exec && (creg == C_STATUS);
    assign status_data = cval;

    wire is_rx = imm[11];
    wire tx_done, rx_done, tx_feed, tx_bit_dp, tx_bit_dm;
    wire rx_feed, rx_bit;
    wire [1:0] crc_kind;
    wire [31:0] crc;
    wire tx_drive, tx_mid;

    crc_unit u_crc (
        .clk(clk), .rst_n(rst_n),
        .load(cfg_exec && creg == C_CRC), .load_kind(cval[1:0]),
        .rx_feed(rx_feed), .rx_bit(rx_bit),
        .tx_feed(tx_feed), .tx_bit(data_bit),
        .kind(crc_kind), .crc_now(crc), .crc_ok(crc_ok)
    );

    tx_serializer u_tx (
        .clk(clk), .rst_n(rst_n), .nrzi(nrzi), .stuff(stuff), .manch(manch), .period(period),
        .exec(xfer_exec && !is_rx),
        .send_crc(imm[5]), .send_eop(imm[6]), .feed_crc(imm[4]),
        .count(imm[3:0]), .data_bit(data_bit),
        .crc(crc), .crc_kind(crc_kind),
        .done(tx_done), .shift(osr_shift), .crc_feed(tx_feed),
        .drive(tx_drive), .mid(tx_mid), .dp(tx_bit_dp), .dm(tx_bit_dm),
        .release_pins(pin_release), .underrun(underrun)
    );

    wire [23:0] shifted = pins >> base;
    wire [23:0] mask    = 24'd3 << base;
    wire [23:0] value   = {22'd0, tx_bit_dm, tx_bit_dp} << base;

    rx_deserializer u_rx (
        .clk(clk), .rst_n(rst_n), .nrzi(nrzi), .stuff(stuff), .period(period),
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

    wire _unused = &{shifted[23:2], mask[7:0], value[7:0], 1'b0};
endmodule
`default_nettype wire
