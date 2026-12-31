`default_nettype none

module spi_slave (
    input  wire       clk,
    input  wire       rst_n,

    input  wire       sck_in,
    input  wire       mosi_in,
    input  wire       cs_n,

    output wire       miso_out,

    output wire       selected,
    output wire       rise,
    output wire       fall,
    output wire       byte_done,
    output wire [7:0] byte_in,

    input  wire       shout_load,
    input  wire [7:0] shout_data
);
    reg [2:0] sck_s, cs_s;
    reg [1:0] mosi_s;

    reg [2:0] nbit;
    reg [6:0] shin;
    reg [7:0] shout;

    always @(posedge clk) begin
        if (!rst_n) begin
            sck_s  <= 3'b000;
            cs_s   <= 3'b111;
            mosi_s <= 2'b00;
        end else begin
            sck_s  <= {sck_s[1:0], sck_in};
            cs_s   <= {cs_s[1:0], cs_n};
            mosi_s <= {mosi_s[0], mosi_in};
        end
    end

    assign selected  = !cs_s[1];
    assign rise      = selected &&  sck_s[1] && !sck_s[2];
    assign fall      = selected && !sck_s[1] &&  sck_s[2];
    assign byte_in   = {shin, mosi_s[1]};
    assign byte_done = rise && (nbit == 3'd7);
    assign miso_out  = shout[7];

    always @(posedge clk) begin
        if (!rst_n) begin
            nbit  <= 0;
            shin  <= 0;
            shout <= 0;
        end else if (!selected) begin
            nbit  <= 0;
            shin  <= 0;
            shout <= 0;
        end else begin
            if (rise) begin
                shin <= byte_in[6:0];
                nbit <= nbit + 1'b1;
            end

            // Shift MISO on falling edges. A byte boundary clears the
            // previous byte; a simultaneous load takes priority.
            if (fall && (nbit != 0))
                shout <= {shout[6:0], 1'b0};

            if (byte_done)
                shout <= 0;

            if (shout_load)
                shout <= shout_data;
        end
    end
endmodule

`default_nettype wire
