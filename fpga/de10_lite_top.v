// DE10-Lite wrapper. 40-pin header: GPIO[7:0]=uo, GPIO[15:8]=uio, GPIO[23:16]=ui.
module de10_lite_top (
    input  wire        MAX10_CLK1_50,
    input  wire [1:0]  KEY,           // KEY0 = reset (pressed = low)
    output wire [9:0]  LEDR,
    inout  wire [35:0] GPIO
);
    wire [4:0] clocks;
    wire       clk = clocks[0];       // 60 MHz = 50 * 6 / 5
    wire       locked;

    altpll #(
        .intended_device_family("MAX 10"), .operation_mode("NORMAL"),
        .inclk0_input_frequency(20000), .clk0_multiply_by(6),
        .clk0_divide_by(5), .clk0_duty_cycle(50), .clk0_phase_shift("0"),
        .compensate_clock("CLK0"), .width_clock(5),
        .port_inclk0("PORT_USED"), .port_clk0("PORT_USED"),
        .port_locked("PORT_USED")
    ) u_pll (
        .inclk({1'b0, MAX10_CLK1_50}), .clk(clocks), .locked(locked)
    );

    reg [2:0] rst_sync;
    always @(posedge clk or negedge locked) begin
        if (!locked) rst_sync <= 3'b000;
        else         rst_sync <= {rst_sync[1:0], KEY[0]};
    end

    wire [7:0] uo_out, uio_out, uio_oe;

    tt_um_faaple_chameleon u_chip (
        .ui_in(GPIO[23:16]), .uo_out(uo_out),
        .uio_in(GPIO[15:8]), .uio_out(uio_out), .uio_oe(uio_oe),
        .ena(1'b1), .clk(clk), .rst_n(rst_sync[2])
    );

    assign GPIO[7:0] = uo_out;
    genvar i;
    generate for (i = 0; i < 8; i = i + 1) begin : bidir
        assign GPIO[8 + i] = uio_oe[i] ? uio_out[i] : 1'bz;
    end endgenerate
    assign GPIO[35:16] = 20'bz;

    assign LEDR = {uo_out[3:0], 4'b0, rst_sync[2], locked};
endmodule
