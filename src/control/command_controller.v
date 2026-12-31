`default_nettype none

module command_controller (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       selected,
    input  wire       byte_done,
    input  wire [7:0] byte_in,

    output reg        prog_we,
    output reg  [5:0] prog_addr,
    output reg  [15:0] prog_data,
    output reg        engine_run,

    output wire [7:0] tx_data,
    output wire       tx_valid,
    input  wire       tx_take,

    input  wire [7:0] rx_data,
    input  wire       rx_valid,
    output wire       rx_ready,

    input  wire       status_we,
    input  wire [7:0] status_data,
    input  wire       underrun,

    output wire       shout_load,
    output wire [7:0] shout_data
);
    reg [1:0] nbyte;
    reg [7:0] cmd, hi;
    reg [5:0] addr;
    reg       phase, had_rx;
    reg [1:0] pkt_status;           // last "cfg status", cleared when read

    wire [7:0] rx_head;
    wire       rx_avail, rx_full, tx_full;
    wire       data_byte = selected && byte_done && nbyte != 0;

    // 03 d0 d1 ...: the bytes appear to the engine when CS rises.
    byte_fifo u_tx_fifo (
        .clk(clk), .rst_n(rst_n),
        .push(data_byte && cmd == 8'h03), .push_data(byte_in),
        .commit(!selected), .pop(tx_take),
        .head(tx_data), .valid(tx_valid), .full(tx_full)
    );

    byte_fifo u_rx_fifo (
        .clk(clk), .rst_n(rst_n),
        .push(rx_valid), .push_data(rx_data),
        .commit(1'b1), .pop(data_byte && cmd == 8'h04 && nbyte == 2 && had_rx),
        .head(rx_head), .valid(rx_avail), .full(rx_full)
    );

    assign rx_ready = !rx_full;

    // Status byte: {0, underrun, pkt_status[1:0], rx_waiting, tx_space}
    assign shout_load =
        selected && byte_done &&
        ((nbyte == 0 && byte_in == 8'h04) ||
         (nbyte == 1 && cmd == 8'h04));

    assign shout_data =
        (nbyte == 0) ? {3'b0, underrun, pkt_status, rx_avail, !tx_full} :
        (had_rx ? rx_head : 8'h00);

    always @(posedge clk) begin
        prog_we <= 1'b0;

        if (!rst_n) begin
            nbyte     <= 0;
            cmd       <= 0;
            hi        <= 0;
            addr      <= 0;
            phase     <= 0;
            engine_run<= 0;
            had_rx    <= 0;
            pkt_status <= 0;
            prog_addr <= 0;
            prog_data <= 0;
        end else begin
            if (!selected) begin
                nbyte <= 0;
                phase <= 0;
            end else if (byte_done) begin
                if (nbyte != 2'd3)
                    nbyte <= nbyte + 1'b1;

                if (nbyte == 0) begin
                    cmd <= byte_in;
                    if (byte_in == 8'h04) begin
                        had_rx     <= rx_avail;
                        pkt_status <= 0;
                    end
                end else begin
                    case (cmd)
                        8'h01: begin
                            if (nbyte == 1) begin
                                addr <= byte_in[5:0];
                            end else if (!phase) begin
                                hi    <= byte_in;
                                phase <= 1'b1;
                            end else begin
                                phase     <= 1'b0;
                                prog_we   <= !engine_run;
                                prog_addr <= addr;
                                prog_data <= {hi, byte_in};
                                addr      <= addr + 1'b1;
                            end
                        end

                        8'h02:
                            if (nbyte == 1)
                                engine_run <= byte_in[0];

                        default: ;
                    endcase
                end
            end

            if (status_we)          // after the read-clear, so none is lost
                pkt_status <= status_data[1:0];
        end
    end
endmodule

`default_nettype wire
