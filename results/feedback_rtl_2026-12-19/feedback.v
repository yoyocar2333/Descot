// One lane accepts one *decoded* ZZ/X result at a time. The static grant
// identifies the reserved helper and the expected (source operation, wire).
// On bypass the pair and grant arrive together. No clock-to-QEC conversion.
module feedback #(parameter N=5) (
    input wire clk, reset,
    input wire [43*N-1:0] in_words,
    output wire [44*N-1:0] out_words,
    output reg fault
);
    reg [N-1:0] held;
    reg [16:0] saved [0:N-1];
    reg [15:0] frame [0:N-1];
    reg stopped;
    wire [N-1:0] valid, grant, live;
    wire [16:0] pair_data [0:N-1];
    wire [13:0] expected [0:N-1];
    wire [9:0] helper [0:N-1];

    genvar i;
    generate for (i=0; i<N; i=i+1) begin: lane
        wire [42:0] word = in_words[43*i +: 43];
        assign {helper[i], expected[i], grant[i], valid[i]} = word[42:17];
        assign live[i] = held[i] | valid[i];
        assign pair_data[i] = held[i] ? saved[i] : word[16:0];
        wire [13:0] tag = pair_data[i][16:3];
        wire dagger = pair_data[i][2];
        wire zz = pair_data[i][1];
        wire issue = grant[i] && !fault && !reset;
        // Exactly one of S-dagger, S, or equal-time pad. X selects Z
        // at the next boundary, including on the pad branch.
        wire [26:0] cmd = issue ?
            {helper[i], tag, dagger & zz, ~dagger & zz, ~zz} : 27'b0;
        assign out_words[44*i +: 44] = {held[i], frame[i], cmd};
        always @(posedge clk) begin
            if (reset || fault) begin
                held[i] <= 0;
                saved[i] <= 0;
                frame[i] <= 0;
            end else begin
                held[i] <= live[i] && !grant[i];
                if (valid[i]) saved[i] <= word[16:0];
                frame[i] <= issue ? {1'b1, tag, pair_data[i][0]} : 16'b0;
            end
        end
    end endgenerate

    // Reject an overwrite, absent/mistagged pair, shared data patch or
    // double-booked helper. A fault inhibits the whole bank until reset.
    integer a, b;
    always @* begin
        fault = stopped;
        for (a=0; a<N; a=a+1) begin
            if ((held[a] && valid[a]) ||
                (grant[a] && (!live[a] || pair_data[a][16:3] != expected[a])))
                fault = 1;
            for (b=0; b<a; b=b+1) begin
                if ((live[a] && live[b] && pair_data[a][7:3] == pair_data[b][7:3]) ||
                    (grant[a] && grant[b] && helper[a] == helper[b]))
                    fault = 1;
            end
        end
    end
    always @(posedge clk) stopped <= reset ? 1'b0 : fault;
endmodule

`ifdef REPLAY
module bench;
    reg clk = 0, reset = 1;
    reg [214:0] request = 0;
    wire [219:0] response;
    wire fault;
    feedback dut(clk,reset,request,response,fault);
    integer f, fields;
    initial begin
        f = $fopen("stimulus.hex", "r");
        if (!f) $fatal(1,"missing stimulus");
        while (!$feof(f)) begin
            fields = $fscanf(f, "%h %h\n", reset, request);
            if (fields != 2) $fatal(1,"bad request");
            #1;
            if (!reset) $display("%h", {fault,response});
            #1 clk=1;
            #1 clk=0;
        end
        $finish(0);
    end
endmodule
`endif
