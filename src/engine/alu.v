// Register moves and small arithmetic. Encoded as PUSH with ir[11:8] != 0,
// ir[7:0] = constant. Each takes one cycle and never stalls.
`default_nettype none
module alu (
    input  wire [3:0]  sel,
    input  wire [7:0]  k,
    input  wire [7:0]  isr,
    input  wire [7:0]  osr,
    input  wire [7:0]  y,
    input  wire [11:0] x,
    output reg  [7:0]  isr_next,
    output reg  [7:0]  osr_next,
    output reg  [7:0]  y_next,
    output reg  [11:0] x_next
);
    always @* begin
        isr_next = isr; osr_next = osr; y_next = y; x_next = x;
        case (sel)
            4'd1:  osr_next = isr;               // mov osr, isr
            4'd2:  isr_next = osr;               // mov isr, osr
            4'd3:  x_next   = {4'd0, isr};       // mov x, isr
            4'd4:  osr_next = k;                 // mov osr, k
            4'd5:  isr_next = x[7:0];            // mov isr, x
            4'd6:  isr_next = isr ^ k;           // xor isr, k
            4'd7:  isr_next = isr & k;           // and isr, k
            4'd8:  isr_next = isr + k;           // add isr, k
            4'd9:  y_next   = isr;               // mov y, isr
            4'd10: isr_next = isr ^ y;           // xor isr, y
            4'd11: isr_next = isr + y;           // add isr, y
            4'd12: isr_next = y;                 // mov isr, y
            default: ;
        endcase
    end
endmodule
`default_nettype wire
