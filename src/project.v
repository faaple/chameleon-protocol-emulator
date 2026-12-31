/*
 * Copyright (c) 2024 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */

// Tiny Tapeout top level: engine plus an SPI host loader.
// Host SPI (mode 0, SCK <= clk/10): ui[7]=SCK ui[6]=MOSI ui[5]=CS_n uo[7]=MISO
// First byte of each CS-low frame is the command:
//   01 addr {hi lo}...  load program (only while stopped)
//   02 ctrl             bit 0: 1 = run, 0 = hold engine in reset
//   03 d0 [d1 ...]      queue bytes for PULL (16-byte FIFO, visible at CS rise)
//   04 xx xx            MISO: byte 2 = status, byte 3 = next received byte
//                       status = {0, underrun, pkt[1:0], rx_waiting, tx_space}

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

    wire       prog_we;
    wire [5:0] prog_addr;
    wire [15:0] prog_data;
    wire       engine_run;

    wire [7:0] tx_data;
    wire       tx_valid, tx_take;
    wire [7:0] rx_data;
    wire       rx_valid, rx_ready;
    wire [15:0] pin_out, pin_oe;
    wire        status_we, underrun;
    wire [7:0]  status_data;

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
        .clk        (clk),
        .rst_n      (rst_n),
        .selected   (selected),
        .byte_done  (byte_done),
        .byte_in    (byte_in),
        .prog_we    (prog_we),
        .prog_addr  (prog_addr),
        .prog_data  (prog_data),
        .engine_run (engine_run),
        .tx_data    (tx_data),
        .tx_valid   (tx_valid),
        .tx_take    (tx_take),
        .rx_data    (rx_data),
        .rx_valid   (rx_valid),
        .rx_ready   (rx_ready),
        .status_we  (status_we),
        .status_data(status_data),
        .underrun   (underrun),
        .shout_load (shout_load),
        .shout_data (shout_data)
    );

    engine u_engine (
        .clk       (clk),
        .rst_n     (rst_n && engine_run),
        .prog_we   (prog_we),
        .prog_addr (prog_addr),
        .prog_data (prog_data),
        .pins_in   ({uio_in, uo_out, ui_in}),
        .pin_out   (pin_out),
        .pin_oe    (pin_oe),
        .tx_data   (tx_data),
        .tx_valid  (tx_valid),
        .tx_take   (tx_take),
        .rx_data   (rx_data),
        .rx_valid  (rx_valid),
        .rx_ready  (rx_ready),
        .status_we   (status_we),
        .status_data (status_data),
        .underrun    (underrun)
    );

    assign uo_out  = {miso, pin_out[6:0]};
    assign uio_out = pin_out[15:8];
    assign uio_oe  = pin_oe[15:8];

    wire _unused = &{ena, pin_out[7], pin_oe[7:0], rise, fall, 1'b0};
endmodule

`default_nettype wire
