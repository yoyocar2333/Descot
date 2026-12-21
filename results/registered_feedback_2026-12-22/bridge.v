// One enable per Joint boundary. Delivery has a registered output in both arms.
// Static launch descriptors are bound to actual port transfers. An external
// sign pair is required exactly one Joint measurement later. No decoder here.
module bridge(
    input wire clk, reset, return_reg,
    input wire [27:0] orders,
    input wire [104:0] launch,    // per lane {valid, port index, source/wire tag, dagger}
    input wire [84:0] signs,      // per lane {valid, source/wire tag, ZZ, X}
    input wire [124:0] grants,    // per lane {helper, source/wire tag, grant}
    output wire [111:0] ports,
    output wire [89:0] arrival,
    output wire [219:0] commands,
    output wire fault
);
    wire [27:0] take, transfer;
    wire [27:0] select_port [0:4];
    wire [214:0] bus;
    wire [4:0] mismatch;
    wire bank_fault;
    reg stopped;
    assign take = select_port[0]|select_port[1]|select_port[2]|select_port[3]|select_port[4];
    delivery producer(clk,reset,1'b1,orders,take,ports[27:0],ports[55:28],transfer,ports[111:84]);
    assign ports[83:56] = transfer;

    genvar i;
    generate for (i=0; i<5; i=i+1) begin: pipe
        wire [20:0] issue = launch[i*21 +: 21];
        wire [16:0] result = signs[i*17 +: 17];
        assign select_port[i] = issue[20] ? (28'b1 << issue[19:15]) : 0;
        wire sent = |(transfer & select_port[i]);
        reg [15:0] measured;
        reg [17:0] stage;
        wire bad_result = (measured[15] != result[16]) ||
                          (measured[15] && (measured[14:1] != result[15:2]));
        wire [17:0] pair_word = (measured[15] && !bad_result) ? {measured,result[1:0]} : 0;
        assign mismatch[i] = bad_result || (sent != issue[20]);
        always @(posedge clk) begin
            measured <= (!reset && sent) ? {1'b1,issue[14:0]} : 0;
            stage <= reset ? 0 : pair_word;
        end
        assign arrival[18*i +: 18] = return_reg ? stage : pair_word;
        assign bus[43*i +: 43] = {grants[25*i +: 25],arrival[18*i +: 18]};
    end endgenerate

    // Reject two descriptors requesting the same port. Sticky until plan reset.
    integer j,k;
    reg duplicate;
    always @* begin
        duplicate = 0;
        for (j=0; j<5; j=j+1)
            for (k=0; k<j; k=k+1)
                if (|(select_port[j] & select_port[k])) duplicate = 1;
    end
    wire [219:0] response;
    feedback bank(clk,reset,bus,response,bank_fault);
    assign fault = stopped || duplicate || (|ports[111:84]) || (|mismatch) || bank_fault;
    assign commands = fault ? 0 : response;
    always @(posedge clk) stopped <= reset ? 0 : fault;
endmodule

`ifdef CHECK_BRIDGE
module bench;
    reg clk=0, reset=1, return_reg;
    reg [342:0] tape;
    wire [422:0] out;
    bridge dut(clk,reset,return_reg,tape[27:0],tape[132:28],tape[217:133],tape[342:218],
               out[111:0],out[201:112],out[421:202],out[422]);
    integer f;
    initial begin
        f = $fopen("tape.hex","r");
        if (!f) $fatal(1,"missing tape");
        while (!$feof(f)) begin
            if ($fscanf(f,"%h %h %h\n",reset,return_reg,tape) != 3) $fatal(1,"bad line");
            #1;
            if (!reset) $display("%h",out);
            #1 clk=1;
            #1 clk=0;
        end
        $finish(0);
    end
endmodule
`endif
