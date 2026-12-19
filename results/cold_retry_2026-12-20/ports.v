// External production status. One independent interface per declared site.
// A completion can bypass storage. Failed attempts restart locally at once.
module ports #(parameter N=28) (
    input wire clk, reset,
    input wire [N-1:0] order, complete, accepted, take,
    output wire [N-1:0] start, available, transfer, error
);
    genvar f;
    generate for (f=0; f<N; f=f+1) begin: port
        reg [3:0] left;
        reg held;
        wire due = left == 1;
        wire retry = due && complete[f] && !accepted[f];
        assign available[f] = held || (due && complete[f] && accepted[f]);
        assign error[f] = (complete[f] != due) || (accepted[f] && !complete[f]) ||
                          (order[f] && (held || left != 0)) || (take[f] && !available[f]);
        assign start[f] = !reset && !error[f] && (order[f] || retry);
        assign transfer[f] = !reset && !error[f] && available[f] && take[f];
        always @(posedge clk) begin
            if (reset) begin
                left <= 0;
                held <= 0;
            end else if (!error[f]) begin
                left <= start[f] ? 10 : (left == 0 ? 0 : left - 1);
                held <= available[f] && !take[f];
            end
        end
    end endgenerate
endmodule

`ifdef CHECK_PORTS
module bench;
    reg clk=0, reset=1;
    reg [111:0] request;
    wire [111:0] response;
    ports dut(clk,reset,request[27:0],request[55:28],request[83:56],request[111:84],
              response[27:0],response[55:28],response[83:56],response[111:84]);
    integer file_id;
    initial begin
        file_id = $fopen("ports.hex","r");
        if (!file_id) $fatal(1,"missing trace");
        while (!$feof(file_id)) begin
            if ($fscanf(file_id,"%h %h\n",reset,request) != 2) $fatal(1,"bad trace");
            #1;
            if (!reset) $display("%h",response);
            #1 clk=1;
            #1 clk=0;
        end
        $finish(0);
    end
endmodule
`endif
