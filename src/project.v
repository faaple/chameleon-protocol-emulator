/*
 * Copyright (c) 2024 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */

// Tiny Tapeout top level: engine plus an SPI host loader.
// Host SPI (mode 0, SCK <= clk/10): ui[7]=SCK ui[6]=MOSI ui[5]=CS_n uo[7]=MISO
// First byte of each CS-low frame is the command:
//   01 addr {hi lo}...  load program (only while stopped)
//   02 ctrl             bit 0: 1 = run, 0 = hold engine in reset
//   03 data             give one byte to PULL (dropped if one is waiting)
//   04 xx xx            MISO: byte 2 = {0, rx_full, tx_free}, byte 3 = rx byte

`default_nettype none

module tt_um_faaple_chameleon (
    input  wire [7:0] ui_in,    // Dedicated inputs
    output wire [7:0] uo_out,   // Dedicated outputs
    input  wire [7:0] uio_in,   // IOs: Input path
    output wire [7:0] uio_out,  // IOs: Output path
    output wire [7:0] uio_oe,   // IOs: Enable path (active high: 0=input, 1=output)
    input  wire       ena,      // always 1 when the design is powered, so you can ignore it
    input  wire       clk,      // clock
    input  wire       rst_n     // reset_n - low to reset
);

    reg [2:0] sck_s, cs_s;
    reg [1:0] mosi_s;
    always @(posedge clk) begin
        if (!rst_n) begin
            sck_s <= 3'b000; cs_s <= 3'b111; mosi_s <= 2'b00;
        end else begin
            sck_s  <= {sck_s[1:0], ui_in[7]};
            cs_s   <= {cs_s[1:0], ui_in[5]};
            mosi_s <= {mosi_s[0], ui_in[6]};
        end
    end
    wire selected = !cs_s[1];
    wire rise = selected && sck_s[1] && !sck_s[2];
    wire fall = selected && !sck_s[1] && sck_s[2];

    reg [2:0] nbit;
    reg [1:0] nbyte;              // 0 = command, saturates at 3
    reg [6:0] shin;
    reg [7:0] shout, cmd, hi, tx_reg, rx_reg;
    reg [5:0] addr;
    reg       phase, run, tx_full, rx_full, had_rx;
    reg       prog_we;
    reg [5:0] prog_addr;
    reg [15:0] prog_data;

    wire [7:0] byte_in = {shin, mosi_s[1]};
    wire       byte_done = rise && nbit == 3'd7;

    wire       tx_take, rx_valid;
    wire [7:0] rx_data;

    always @(posedge clk) begin
        prog_we <= 1'b0;
        if (!rst_n) begin
            nbit <= 0; nbyte <= 0; shin <= 0; shout <= 0; cmd <= 0; hi <= 0;
            tx_reg <= 0; rx_reg <= 0; addr <= 0; phase <= 0; run <= 0;
            tx_full <= 0; rx_full <= 0; had_rx <= 0;
            prog_addr <= 0; prog_data <= 0;
        end else begin
            if (tx_take) tx_full <= 1'b0;
            if (rx_valid) begin rx_reg <= rx_data; rx_full <= 1'b1; end

            if (!selected) begin
                nbit <= 0; nbyte <= 0; phase <= 0; shout <= 0;
            end else begin
                if (rise) begin
                    shin <= byte_in[6:0];
                    nbit <= nbit + 1'b1;
                end
                // shift on falling edges, but not right after a byte load
                if (fall && nbit != 0) shout <= {shout[6:0], 1'b0};
                if (byte_done) begin
                    if (nbyte != 2'd3) nbyte <= nbyte + 1'b1;
                    shout <= 0;
                    if (nbyte == 0) begin
                        cmd <= byte_in;
                        if (byte_in == 8'h04) begin
                            shout  <= {6'b0, rx_full, !tx_full};
                            had_rx <= rx_full;
                        end
                    end else case (cmd)
                        8'h01:
                            if (nbyte == 1) addr <= byte_in[5:0];
                            else if (!phase) begin hi <= byte_in; phase <= 1'b1; end
                            else begin
                                phase <= 1'b0;
                                prog_we <= !run;
                                prog_addr <= addr;
                                prog_data <= {hi, byte_in};
                                addr <= addr + 1'b1;
                            end
                        8'h02: if (nbyte == 1) run <= byte_in[0];
                        8'h03: if (nbyte == 1 && !tx_full) begin
                                   tx_reg <= byte_in; tx_full <= 1'b1;
                               end
                        8'h04:
                            if (nbyte == 1) shout <= had_rx ? rx_reg : 8'h00;
                            else if (nbyte == 2 && had_rx) rx_full <= 1'b0;
                        default: ;
                    endcase
                end
            end
        end
    end

    wire [15:0] pin_out, pin_oe;
    engine core (
        .clk(clk), .rst_n(rst_n && run),
        .prog_we(prog_we), .prog_addr(prog_addr), .prog_data(prog_data),
        .pins_in({uio_in, uo_out, ui_in}),
        .pin_out(pin_out), .pin_oe(pin_oe),
        .tx_data(tx_reg), .tx_valid(tx_full), .tx_take(tx_take),
        .rx_data(rx_data), .rx_valid(rx_valid), .rx_ready(!rx_full)
    );

    assign uo_out  = {shout[7], pin_out[6:0]};   // pin 15 is taken by MISO
    assign uio_out = pin_out[15:8];
    assign uio_oe  = pin_oe[15:8];

    wire _unused = &{ena, pin_out[7], pin_oe[7:0], 1'b0};
endmodule

// `default_nettype wire
