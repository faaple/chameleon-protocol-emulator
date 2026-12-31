`default_nettype none

module program_memory (
    input  wire        clk,
    input  wire        we,
    input  wire [5:0]  write_addr,
    input  wire [15:0] write_data,
    input  wire [5:0]  read_addr,
    output wire [15:0] instruction
);
    reg [15:0] mem [0:63];

    // Synchronous write, asynchronous read. This matches the original engine.
    always @(posedge clk) begin
        if (we)
            mem[write_addr] <= write_data;
    end

    assign instruction = mem[read_addr];
endmodule

`default_nettype wire
