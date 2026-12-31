// Decodes host SPI frames. See project.v for the command list.
`default_nettype none
module command_controller (
    input  wire        clk,
    input  wire        rst_n,
    input  wire        selected,
    input  wire        byte_done,
    input  wire [7:0]  byte_in,

    output reg  [1:0]  run,
    output reg  [15:0] owner,        // 1 = engine 1 drives pin 8+i
    output reg  [1:0]  prog_we,
    output reg  [5:0]  prog_addr,
    output reg  [15:0] prog_data,

    output wire [1:0]  tx_push,
    output wire [1:0]  rx_pop,
    output wire [1:0]  status_read,
    input  wire [15:0] rx_head,      // {engine 1, engine 0}
    input  wire [15:0] status,

    output wire        shout_load,
    output wire [7:0]  shout_data
);
    reg [1:0] nbyte;
    reg [7:0] cmd, hi;
    reg [5:0] addr;
    reg       phase, had_rx, sel;

    wire data_byte = selected && byte_done && nbyte != 0;
    wire [1:0] pick = sel ? 2'b10 : 2'b01;
    wire [7:0] head = sel ? rx_head[15:8] : rx_head[7:0];
    wire [7:0] stat = sel ? status[15:8] : status[7:0];
    wire read_cmd = selected && byte_done && nbyte == 0 && byte_in == 8'h04;

    assign tx_push     = (data_byte && cmd == 8'h03) ? pick : 2'b00;
    assign rx_pop      = (data_byte && cmd == 8'h04 && nbyte == 2 && had_rx) ?
                         pick : 2'b00;
    assign status_read = read_cmd ? pick : 2'b00;
    assign shout_load  = read_cmd || (data_byte && nbyte == 1 && cmd == 8'h04);
    assign shout_data  = (nbyte == 0) ? stat : (had_rx ? head : 8'h00);

    always @(posedge clk) begin
        prog_we <= 2'b00;
        if (!rst_n) begin
            nbyte <= 0; cmd <= 0; hi <= 0; addr <= 0; phase <= 0; had_rx <= 0;
            sel <= 0; run <= 0; owner <= 0; prog_addr <= 0; prog_data <= 0;
        end else if (!selected) begin
            nbyte <= 0;
            phase <= 0;
        end else if (byte_done) begin
            if (nbyte != 2'd3)
                nbyte <= nbyte + 1'b1;
            if (nbyte == 0) begin
                cmd <= byte_in;
                if (byte_in == 8'h04)
                    had_rx <= stat[1];
            end else begin
                case (cmd)
                    8'h01:
                        if (nbyte == 1) begin
                            addr <= byte_in[5:0];
                        end else if (!phase) begin
                            hi <= byte_in; phase <= 1'b1;
                        end else begin
                            phase     <= 1'b0;
                            prog_we   <= pick & ~run;
                            prog_addr <= addr;
                            prog_data <= {hi, byte_in};
                            addr      <= addr + 1'b1;
                        end
                    8'h02: if (nbyte == 1) run <= byte_in[1:0];
                    8'h05: if (nbyte == 1) sel <= byte_in[0];
                    8'h06:
                        if (nbyte == 1)      owner[15:8] <= byte_in;
                        else if (nbyte == 2) owner[7:0]  <= byte_in;
                    default: ;
                endcase
            end
        end
    end
endmodule
`default_nettype wire
