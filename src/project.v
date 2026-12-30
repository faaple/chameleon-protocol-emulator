/*
 * Copyright (c) 2024 Your Name
 * SPDX-License-Identifier: Apache-2.0
 */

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

  localparam DIV = 434;  // 50 MHz / 115200
  
  reg [9:0] frame, cnt;
  reg [3:0] n;

  always @(posedge clk) begin
    if (!rst_n) begin
      frame <= 10'h3FF;
      cnt <= 0;
      n <= 0;
    end else if (cnt == DIV-1) begin
      cnt <= 0;
      if (n == 9) begin
        n <= 0;
        frame <= {1'b1, ui_in, 1'b0};
      end else begin
        n <= n + 1;
        frame <= {1'b1, frame[9:1]};
      end 
    end else begin
      cnt <= cnt + 1;
    end
  end

  assign uo_out = {3'b0, frame[0], 4'b0};
  assign uio_out = 8'b0;
  assign uio_oe = 8'b0;

endmodule
