`default_nettype none

module engine (
    input  wire        clk,
    input  wire        rst_n,

    // Program loader (normally used while rst_n is low).
    input  wire        prog_we,
    input  wire [5:0]  prog_addr,
    input  wire [15:0] prog_data,

    // Pins 23..0.
    input  wire [23:0] pins_in,
    output wire [15:0] pin_out,
    output wire [15:0] pin_oe,

    // Host byte interface.
    input  wire [7:0]  tx_data,
    input  wire        tx_valid,
    output wire        tx_take,
    output wire [7:0]  rx_data,
    output wire        rx_valid,
    input  wire        rx_ready
);
    localparam SET   = 4'd0,
               DIR   = 4'd1,
               OUT   = 4'd2,
               OUTOD = 4'd3,
               IN    = 4'd4,
               WAITP = 4'd5,
               PULL  = 4'd6,
               PUSH  = 4'd7,
               WAIT  = 4'd8,
               LDX   = 4'd9,
               DJNZ  = 4'd10,
               JMP   = 4'd11;

    reg [5:0]  pc, delay;
    reg [11:0] x, waited;
    reg [7:0]  osr, isr;

    wire [15:0] ir;
    wire [3:0]  op   = ir[15:12];
    wire [11:0] imm  = ir[11:0];
    wire [4:0]  pin  = ir[11:7];
    wire        flag = ir[6];
    wire [3:0]  idx  = pin - 5'd8;

    wire level;
    wire obit = flag ? osr[7] : osr[0];

    wire has_delay = op <= PUSH;
    wire run_cycle = rst_n && (delay == 0);
    wire execute   = run_cycle && !stall;

    reg stall;
    always @* begin
        case (op)
            WAITP: stall = (level != flag);
            PULL:  stall = !tx_valid;
            PUSH:  stall = !rx_ready;
            WAIT:  stall = (waited < imm);
            default: stall = 1'b0;
        endcase
    end

    program_memory u_program_memory (
        .clk        (clk),
        .we         (prog_we),
        .write_addr (prog_addr),
        .write_data (prog_data),
        .read_addr  (pc),
        .instruction(ir)
    );

    wire pin_write_out = execute &&
                         ((op == SET) || (op == OUT) || (op == OUTOD));
    wire pin_write_oe  = execute && ((op == DIR) || (op == OUTOD));

    wire pin_out_value = (op == SET) ? flag :
                         (op == OUT) ? obit : 1'b0;
    wire pin_oe_value  = (op == DIR) ? flag : !obit;

    pin_interface u_pin_interface (
        .clk        (clk),
        .rst_n      (rst_n),
        .pins_in    (pins_in),
        .pin_select (pin),
        .pin_index  (idx),
        .write_out  (pin_write_out),
        .write_oe   (pin_write_oe),
        .out_value  (pin_out_value),
        .oe_value   (pin_oe_value),
        .pin_level  (level),
        .pin_out    (pin_out),
        .pin_oe     (pin_oe)
    );

    assign tx_take  = run_cycle && (op == PULL) && tx_valid;
    assign rx_valid = run_cycle && (op == PUSH) && rx_ready;
    assign rx_data  = isr;

    always @(posedge clk) begin
        if (!rst_n) begin
            pc     <= 0;
            delay  <= 0;
            x      <= 0;
            waited <= 0;
            osr    <= 0;
            isr    <= 0;
        end else if (delay != 0) begin
            delay <= delay - 1'b1;
        end else if (stall) begin
            if (op == WAIT)
                waited <= waited + 1'b1;
        end else begin
            pc    <= pc + 1'b1;
            delay <= has_delay ? ir[5:0] : 6'd0;

            case (op)
                OUT, OUTOD:
                    osr <= flag ? {osr[6:0], 1'b0} :
                                   {1'b0, osr[7:1]};

                IN:
                    isr <= flag ? {isr[6:0], level} :
                                   {level, isr[7:1]};

                PULL:
                    osr <= tx_data;

                WAIT:
                    waited <= 0;

                LDX:
                    x <= imm;

                DJNZ:
                    if (x != 0) begin
                        x  <= x - 1'b1;
                        pc <= imm[5:0];
                    end

                JMP:
                    pc <= imm[5:0];

                default: ;
            endcase
        end
    end
endmodule

`default_nettype wire
