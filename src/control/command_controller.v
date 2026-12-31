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

    output reg  [7:0] tx_data,
    output reg        tx_valid,
    input  wire       tx_take,

    input  wire [7:0] rx_data,
    input  wire       rx_valid,
    output wire       rx_ready,

    output wire       shout_load,
    output wire [7:0] shout_data
);
    reg [1:0] nbyte;
    reg [7:0] cmd, hi, rx_reg;
    reg [5:0] addr;
    reg       phase, rx_full, had_rx;

    // The SPI shifter loads status after command 04, then the saved RX byte
    // after the following byte. These are combinational indications so the
    // SPI shifter and command state update on the same clock edge.
    assign rx_ready = !rx_full;

    assign shout_load =
        selected && byte_done &&
        ((nbyte == 0 && byte_in == 8'h04) ||
         (nbyte == 1 && cmd == 8'h04));

    assign shout_data =
        (nbyte == 0) ? {6'b0, rx_full, !tx_valid} :
        (had_rx ? rx_reg : 8'h00);

    always @(posedge clk) begin
        prog_we <= 1'b0;

        if (!rst_n) begin
            nbyte     <= 0;
            cmd       <= 0;
            hi        <= 0;
            rx_reg    <= 0;
            addr      <= 0;
            phase     <= 0;
            engine_run<= 0;
            tx_data   <= 0;
            tx_valid  <= 0;
            rx_full   <= 0;
            had_rx    <= 0;
            prog_addr <= 0;
            prog_data <= 0;
        end else begin
            if (tx_take)
                tx_valid <= 1'b0;

            if (rx_valid) begin
                rx_reg  <= rx_data;
                rx_full <= 1'b1;
            end

            if (!selected) begin
                nbyte <= 0;
                phase <= 0;
            end else if (byte_done) begin
                if (nbyte != 2'd3)
                    nbyte <= nbyte + 1'b1;

                if (nbyte == 0) begin
                    cmd <= byte_in;
                    if (byte_in == 8'h04)
                        had_rx <= rx_full;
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

                        8'h03:
                            if (nbyte == 1 && !tx_valid) begin
                                tx_data  <= byte_in;
                                tx_valid <= 1'b1;
                            end

                        8'h04:
                            if (nbyte == 2 && had_rx)
                                rx_full <= 1'b0;

                        default: ;
                    endcase
                end
            end
        end
    end
endmodule

`default_nettype wire
