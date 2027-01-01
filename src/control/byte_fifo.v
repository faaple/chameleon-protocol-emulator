// Byte FIFO of 2^AW entries. Written bytes become readable only after "commit", so the
// engine never sees a half-loaded packet. Writes to a full FIFO are dropped.
`default_nettype none
module byte_fifo #(parameter AW = 4) (
    input  wire       clk,
    input  wire       rst_n,
    input  wire       push,
    input  wire [7:0] push_data,
    input  wire       commit,
    input  wire       pop,
    output wire [7:0] head,
    output wire       valid,
    output wire       full
);
    reg [7:0] mem [0:(1<<AW)-1];
    reg [AW:0] wr, committed, rd;
    localparam [AW:0] ONE = 1, DEPTH = ONE << AW;
    wire [AW:0] used = wr - rd;

    assign full  = used == DEPTH;
    assign valid = committed != rd;
    assign head  = mem[rd[AW-1:0]];

    always @(posedge clk) begin
        if (push && !full)
            mem[wr[AW-1:0]] <= push_data;
        if (!rst_n) begin
            wr <= 0; committed <= 0; rd <= 0;
        end else begin
            if (push && !full) wr <= wr + ONE;
            if (commit)        committed <= wr;
            if (pop && valid)  rd <= rd + ONE;
        end
    end
endmodule
`default_nettype wire
