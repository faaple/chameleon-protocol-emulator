/*
 * Copyright (c) 2024 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */

// Tiny Tapeout top level: engine plus an SPI host loader.
// Host SPI (mode 0, SCK <= clk/10): ui[7]=SCK ui[6]=MOSI ui[5]=CS_n uo[7]=MISO
// First byte of each CS-low frame is the command:
//   01 addr {hi lo}...  load the selected engine's program (while it is stopped)
//   02 ctrl             bit 0 / bit 1: run engine 0 / 1 (02 03 starts both)
//   03 d0 [d1 ...]      queue bytes for the selected engine, visible at CS rise
//                       (engine 0: 128 bytes, engine 1: 16)
//   04 xx xx            MISO: byte 2 = status, byte 3 = next received byte
//                       status = {0, underrun, pkt[1:0], rx_waiting, tx_space}
//   05 n                select engine n for 01 / 03 / 04 (default 0)
//   06 hi lo            pin owner: bit i = 1 lets engine 1 drive pin 8+i

`default_nettype none

module tt_um_faaple_chameleon (
    input  wire [7:0] ui_in,
    output wire [7:0] uo_out,
    input  wire [7:0] uio_in,
    output wire [7:0] uio_out,
    output wire [7:0] uio_oe,
    input  wire       ena,
    input  wire       clk,
    input  wire       rst_n
);
    wire       selected, rise, fall, byte_done;
    wire [7:0] byte_in;
    wire       shout_load;
    wire [7:0] shout_data;
    wire       miso;

    wire [1:0]  run, prog_we, tx_push, rx_pop, status_read;
    wire [15:0] owner, prog_data, rx_head, status;
    wire [5:0]  prog_addr;
    wire [15:0] out0, oe0, out1, oe1;

    spi_slave u_spi_slave (
        .clk        (clk),
        .rst_n      (rst_n),
        .sck_in     (ui_in[7]),
        .mosi_in    (ui_in[6]),
        .cs_n       (ui_in[5]),
        .miso_out   (miso),
        .selected   (selected),
        .rise       (rise),
        .fall       (fall),
        .byte_done  (byte_done),
        .byte_in    (byte_in),
        .shout_load (shout_load),
        .shout_data (shout_data)
    );

    command_controller u_command_controller (
        .clk(clk), .rst_n(rst_n), .selected(selected),
        .byte_done(byte_done), .byte_in(byte_in),
        .run(run), .owner(owner), .prog_we(prog_we),
        .prog_addr(prog_addr), .prog_data(prog_data),
        .tx_push(tx_push), .rx_pop(rx_pop), .status_read(status_read),
        .rx_head(rx_head), .status(status),
        .shout_load(shout_load), .shout_data(shout_data)
    );

    wire [23:0] pins = {uio_in, uo_out, ui_in};

    engine_channel #(.TX_AW(7)) u_ch0 (
        .clk(clk), .rst_n(rst_n), .run(run[0]),
        .prog_we(prog_we[0]), .prog_addr(prog_addr), .prog_data(prog_data),
        .pins_in(pins), .pin_out(out0), .pin_oe(oe0),
        .tx_push(tx_push[0]), .tx_byte(byte_in), .tx_commit(!selected),
        .rx_pop(rx_pop[0]), .rx_head(rx_head[7:0]),
        .status_read(status_read[0]), .status(status[7:0])
    );
    engine_channel #(.TX_AW(4)) u_ch1 (
        .clk(clk), .rst_n(rst_n), .run(run[1]),
        .prog_we(prog_we[1]), .prog_addr(prog_addr), .prog_data(prog_data),
        .pins_in(pins), .pin_out(out1), .pin_oe(oe1),
        .tx_push(tx_push[1]), .tx_byte(byte_in), .tx_commit(!selected),
        .rx_pop(rx_pop[1]), .rx_head(rx_head[15:8]),
        .status_read(status_read[1]), .status(status[15:8])
    );

    wire [15:0] pin_out = (out1 & owner) | (out0 & ~owner);
    wire [15:0] pin_oe  = (oe1 & owner) | (oe0 & ~owner);

    assign uo_out  = {miso, pin_out[6:0]};
    assign uio_out = pin_out[15:8];
    assign uio_oe  = pin_oe[15:8];

    wire _unused = &{ena, pin_out[7], pin_oe[7:0], rise, fall, 1'b0};
endmodule

`default_nettype wire
