// 16-byte FIFO. Written bytes become readable only after "commit", so the
// engine never sees a half-loaded packet. Writes to a full FIFO are dropped.
`default_nettype none
module byte_fifo (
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
    reg [7:0] mem [0:15];
    reg [4:0] wr, committed, rd;

    assign full  = (wr - rd) == 5'd16;
    assign valid = committed != rd;
    assign head  = mem[rd[3:0]];

    always @(posedge clk) begin
        if (push && !full)
            mem[wr[3:0]] <= push_data;
        if (!rst_n) begin
            wr <= 0; committed <= 0; rd <= 0;
        end else begin
            if (push && !full) wr <= wr + 5'd1;
            if (commit)        committed <= wr;
            if (pop && valid)  rd <= rd + 5'd1;
        end
    end
endmodule
`default_nettype wire
