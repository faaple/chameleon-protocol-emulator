`default_nettype none

// 64 x 16 program memory in flip-flops.
//
// The read is selected by a one-hot register holding the decoded address, so
// the address decode happens at the END of the previous cycle. Selecting with
// the binary pc instead made pc drive a large multiplexer tree, which was the
// critical path in place-and-route. The instruction still appears in the same
// cycle as before.
module program_memory (
    input  wire        clk,
    input  wire        we,
    input  wire [5:0]  write_addr,
    input  wire [15:0] write_data,
    input  wire [5:0]  next_addr,      // the value pc takes at this clock edge
    output wire [15:0] instruction     // the word at pc
);
    reg [15:0] mem [0:63];
    reg [63:0] select;                 // one-hot copy of pc

    always @(posedge clk) begin
        if (we)
            mem[write_addr] <= write_data;
        select <= 64'd1 << next_addr;
    end

    // Balanced AND-OR tree: node 1 is the root, nodes 64..127 are the words.
    wire [15:0] node [1:127];
    genvar i;
    generate
        for (i = 0; i < 64; i = i + 1) begin : leaf
            assign node[64 + i] = mem[i] & {16{select[i]}};
        end
        for (i = 1; i < 64; i = i + 1) begin : merge
            assign node[i] = node[2 * i] | node[2 * i + 1];
        end
    endgenerate

    assign instruction = node[1];
endmodule

`default_nettype wire
