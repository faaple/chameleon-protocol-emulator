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
    input  wire        rx_ready,

    // Serial helper reporting.
    output wire        status_we,
    output wire [7:0]  status_data,
    output wire        underrun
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
               JMP   = 4'd11,
               JPIN  = 4'd12,
               JCOND = 4'd13,
               CFG   = 4'd14,
               XFER  = 4'd15;

    reg [5:0]  pc, delay;
    reg [11:0] x, waited;
    reg [7:0]  osr, isr, y;
    reg        sent;                  // bit last shifted out by out / outod

    wire [15:0] ir;
    wire [3:0]  op   = ir[15:12];
    wire [11:0] imm  = ir[11:0];
    wire [4:0]  pin  = ir[11:7];
    wire        flag = ir[6];
    wire [3:0]  idx  = 4'(pin - 5'd8);

    wire level;
    wire obit = flag ? osr[7] : osr[0];

    // PUSH with ir[11:8] != 0 is a compute instruction (see alu.v).
    wire compute   = (op == PUSH) && (ir[11:8] != 4'd0);
    wire has_delay = (op <= PUSH) && !compute;
    wire run_cycle = rst_n && (delay == 0);
    wire execute   = run_cycle && !stall;

    reg stall;
    always @* begin
        case (op)
            WAITP: stall = (level != flag);
            PULL:  stall = !tx_valid;
            PUSH:  stall = !compute && !rx_ready;
            WAIT:  stall = (waited < imm);
            XFER:  stall = !xfer_done;
            default: stall = 1'b0;
        endcase
    end

    // Serial helper (cfg / xfer).
    wire        xfer_done, osr_shift, isr_load, eop, error, crc_ok;
    wire [7:0]  isr_value;
    wire [23:0] pins_sync;
    wire [15:0] serial_mask, serial_value;     // pins 23..8
    wire        serial_drive, serial_release;
    wire        lost, watch_level;

    serial_unit u_serial_unit (
        .clk(clk), .rst_n(rst_n), .pins(pins_sync),
        .cfg_exec(run_cycle && op == CFG),
        .xfer_exec(run_cycle && op == XFER),
        .imm(imm), .osr(osr),
        .xfer_done(xfer_done), .osr_shift(osr_shift),
        .isr_load(isr_load), .isr_value(isr_value),
        .eop(eop), .error(error), .crc_ok(crc_ok), .underrun(underrun),
        .lost(lost), .watch_level(watch_level),
        .status_we(status_we), .status_data(status_data),
        .pin_mask(serial_mask), .pin_drive(serial_drive),
        .pin_release(serial_release), .pin_value(serial_value)
    );

    wire [7:0]  alu_isr, alu_osr, alu_y;
    wire [11:0] alu_x;

    alu u_alu (
        .sel(ir[11:8]), .k(ir[7:0]), .isr(isr), .osr(osr), .y(y), .x(x),
        .isr_next(alu_isr), .osr_next(alu_osr),
        .y_next(alu_y), .x_next(alu_x)
    );

    // jcond selects one of these with the pin field.
    reg cond_known, cond;
    wire clash = sent && !watch_level;     // released the line, read it low
    always @* begin
        cond_known = 1'b1;
        case (pin)
            5'd0: cond = !tx_valid;   // txe
            5'd1: cond = eop;
            5'd2: cond = crc_ok;
            5'd3: cond = isr[0];
            5'd4: cond = isr[1];
            5'd5: cond = error;
            5'd6: cond = (isr == 8'd0);   // zero
            5'd7: cond = clash;
            5'd8: cond = lost;
            default: begin cond = 1'b0; cond_known = 1'b0; end
        endcase
    end

    // Next program counter. Every jump keeps its target in ir[5:0].
    wire jump = (op == JMP) ||
                (op == DJNZ  && x != 0) ||
                (op == JPIN  && level == flag) ||
                (op == JCOND && cond_known && cond == flag);
    wire [5:0] pc_next = !rst_n   ? 6'd0 :
                         !execute ? pc :
                         jump     ? ir[5:0] : pc + 6'd1;

    program_memory u_program_memory (
        .clk        (clk),
        .we         (prog_we),
        .write_addr (prog_addr),
        .write_data (prog_data),
        .next_addr  (pc_next),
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
        .pins_sync  (pins_sync),
        .serial_drive   (serial_drive),
        .serial_release (serial_release),
        .serial_mask    (serial_mask),
        .serial_value   (serial_value),
        .pin_out    (pin_out),
        .pin_oe     (pin_oe)
    );

    assign tx_take  = run_cycle && (op == PULL) && tx_valid;
    assign rx_valid = run_cycle && (op == PUSH) && !compute && rx_ready;
    assign rx_data  = isr;

    always @(posedge clk) begin
        pc <= pc_next;

        if (!rst_n) begin
            delay  <= 0;
            x      <= 0;
            waited <= 0;
            osr    <= 0;
            isr    <= 0;
            y      <= 0;
            sent   <= 0;
        end else if (delay != 0) begin
            delay <= delay - 1'b1;
        end else if (stall) begin
            if (op == WAIT)
                waited <= waited + 1'b1;
            if (osr_shift)                    // xfer tx in progress
                osr <= imm[7] ? {osr[6:0], 1'b0} : {1'b0, osr[7:1]};
        end else begin
            delay <= has_delay ? ir[5:0] : 6'd0;

            case (op)
                OUT, OUTOD: begin
                    sent <= obit;
                    osr <= flag ? {osr[6:0], 1'b0} :
                                   {1'b0, osr[7:1]};
                end

                IN:
                    isr <= flag ? {isr[6:0], level} :
                                   {level, isr[7:1]};

                PULL:
                    osr <= tx_data;

                PUSH:
                    if (compute) begin
                        isr <= alu_isr;
                        osr <= alu_osr;
                        y   <= alu_y;
                        x   <= alu_x;
                    end

                WAIT:
                    waited <= 0;

                LDX:
                    x <= imm;

                DJNZ:
                    if (x != 0)
                        x <= x - 1'b1;

                XFER: begin
                    if (osr_shift)
                        osr <= imm[7] ? {osr[6:0], 1'b0} : {1'b0, osr[7:1]};
                    if (isr_load)
                        isr <= isr_value;
                end

                default: ;
            endcase
        end
    end
endmodule

`default_nettype wire
