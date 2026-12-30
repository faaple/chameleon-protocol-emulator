// Protocol engine. Must match model.py cycle for cycle.
`default_nettype none
module engine (
    input  wire        clk,
    input  wire        rst_n,        // synchronous, active low
    // program loader (use while rst_n is low)
    input  wire        prog_we,
    input  wire [5:0]  prog_addr,
    input  wire [15:0] prog_data,
    // pins 23..0
    input  wire [23:0] pins_in,
    output reg  [15:0] pin_out,      // pins 23..8
    output reg  [15:0] pin_oe,       // pins 23..8
    // host bytes
    input  wire [7:0]  tx_data,
    input  wire        tx_valid,
    output wire        tx_take,
    output wire [7:0]  rx_data,
    output wire        rx_valid,
    input  wire        rx_ready
);
    localparam SET = 4'd0, DIR = 4'd1, OUT = 4'd2, OUTOD = 4'd3, IN = 4'd4,
               WAITP = 4'd5, PULL = 4'd6, PUSH = 4'd7, WAIT = 4'd8,
               LDX = 4'd9, DJNZ = 4'd10, JMP = 4'd11;

    reg [15:0] mem [0:63];
    always @(posedge clk) if (prog_we) mem[prog_addr] <= prog_data;

    reg [5:0]  pc, delay;
    reg [11:0] x, waited;
    reg [7:0]  osr, isr;
    reg [23:0] sync1, sync2;

    wire [15:0] ir    = mem[pc];
    wire [3:0]  op    = ir[15:12];
    wire [11:0] imm   = ir[11:0];
    wire [4:0]  pin   = ir[11:7];
    wire        flag  = ir[6];
    wire [3:0]  idx   = pin - 5'd8;          // index into pin_out / pin_oe
    wire        level = sync2[pin];
    wire        obit  = flag ? osr[7] : osr[0];
    wire        has_delay = op <= PUSH;
    wire        run   = rst_n && delay == 0;

    reg stall;
    always @* begin
        case (op)
            WAITP:   stall = level != flag;
            PULL:    stall = !tx_valid;
            PUSH:    stall = !rx_ready;
            WAIT:    stall = waited < imm;
            default: stall = 1'b0;
        endcase
    end

    assign tx_take  = run && op == PULL && tx_valid;
    assign rx_valid = run && op == PUSH && rx_ready;
    assign rx_data  = isr;

    always @(posedge clk) begin
        if (!rst_n) begin
            pc <= 0; delay <= 0; x <= 0; waited <= 0; osr <= 0; isr <= 0;
            sync1 <= 0; sync2 <= 0;
            pin_out <= 16'h00FF; pin_oe <= 16'h00FF;
        end else begin
            sync1 <= pins_in;
            sync2 <= sync1;
            if (delay != 0) begin
                delay <= delay - 1'b1;
            end else if (stall) begin
                if (op == WAIT) waited <= waited + 1'b1;
            end else begin
                pc <= pc + 1'b1;
                delay <= has_delay ? ir[5:0] : 6'd0;
                case (op)
                    SET: pin_out[idx] <= flag;
                    DIR: pin_oe[idx] <= flag;
                    OUT, OUTOD: begin
                        osr <= flag ? {osr[6:0], 1'b0} : {1'b0, osr[7:1]};
                        if (op == OUT) pin_out[idx] <= obit;
                        else begin pin_out[idx] <= 1'b0; pin_oe[idx] <= !obit; end
                    end
                    IN:   isr <= flag ? {isr[6:0], level} : {level, isr[7:1]};
                    PULL: osr <= tx_data;
                    WAIT: waited <= 0;
                    LDX:  x <= imm;
                    DJNZ: if (x != 0) begin x <= x - 1'b1; pc <= imm[5:0]; end
                    JMP:  pc <= imm[5:0];
                    default: ;
                endcase
            end
        end
    end
endmodule
`default_nettype wire
