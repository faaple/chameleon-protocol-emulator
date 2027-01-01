// One protocol engine with its own program memory, FIFOs and status bits.
`default_nettype none
module engine_channel #(parameter TX_AW = 4) (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        run,
    input  wire        prog_we,
    input  wire [5:0]  prog_addr,
    input  wire [15:0] prog_data,
    input  wire [23:0] pins_in,
    output wire [15:0] pin_out,
    output wire [15:0] pin_oe,
    // host side
    input  wire        tx_push,
    input  wire [7:0]  tx_byte,
    input  wire        tx_commit,
    input  wire        rx_pop,
    output wire [7:0]  rx_head,
    input  wire        status_read,
    output wire [7:0]  status       // {0, underrun, pkt[1:0], rx_waiting, tx_space}
);
    wire [7:0] tx_data, rx_data, status_data;
    wire       tx_valid, tx_take, tx_full, rx_valid, rx_full, rx_avail;
    wire       status_we, underrun;
    reg  [1:0] pkt_status;

    byte_fifo #(.AW(TX_AW)) u_tx_fifo (
        .clk(clk), .rst_n(rst_n), .push(tx_push), .push_data(tx_byte),
        .commit(tx_commit), .pop(tx_take),
        .head(tx_data), .valid(tx_valid), .full(tx_full)
    );
    byte_fifo #(.AW(4)) u_rx_fifo (
        .clk(clk), .rst_n(rst_n), .push(rx_valid), .push_data(rx_data),
        .commit(1'b1), .pop(rx_pop),
        .head(rx_head), .valid(rx_avail), .full(rx_full)
    );
    engine u_engine (
        .clk(clk), .rst_n(rst_n && run),
        .prog_we(prog_we), .prog_addr(prog_addr), .prog_data(prog_data),
        .pins_in(pins_in), .pin_out(pin_out), .pin_oe(pin_oe),
        .tx_data(tx_data), .tx_valid(tx_valid), .tx_take(tx_take),
        .rx_data(rx_data), .rx_valid(rx_valid), .rx_ready(!rx_full),
        .status_we(status_we), .status_data(status_data), .underrun(underrun)
    );

    always @(posedge clk) begin
        if (!rst_n) pkt_status <= 0;
        else begin
            if (status_read) pkt_status <= 0;
            if (status_we)   pkt_status <= status_data[1:0];   // never lost
        end
    end

    assign status = {1'b0, underrun, pkt_status, rx_avail, !tx_full};
    wire _unused = &{status_data[7:2], 1'b0};
endmodule
`default_nettype wire
