// Parallel dedicated port interfaces. One enabled edge per model boundary.
// No input tape for completion, success or inventory. Fixed-success contract.
module delivery #(parameter N=28) (
    input wire clk, reset, registered_valid,
    input wire [N-1:0] order, take,
    output wire [N-1:0] produced, valid, transfer, error
);
    genvar f;
    generate for (f=0; f<N; f=f+1) begin: port
        reg [3:0] left;
        reg held;
        assign produced[f] = left == 1;
        assign valid[f] = held || (!registered_valid && produced[f]);
        assign error[f] = (order[f] && (held || left != 0)) || (take[f] && !valid[f]);
        assign transfer[f] = !reset && !error[f] && take[f] && valid[f];
        always @(posedge clk) begin
            if (reset) begin
                left <= 0;
                held <= 0;
            end else begin
                left <= (order[f] && !error[f]) ? 10 : (left==0 ? 0 : left-1);
                held <= (held || produced[f]) && !transfer[f];
            end
        end
    end endgenerate
endmodule

`ifdef TEST_DELIVERY
module bench;
    reg clk=0, reset=1, registered_valid;
    reg [55:0] request;
    wire [111:0] response;
    delivery dut(clk,reset,registered_valid,request[27:0],request[55:28],
                 response[27:0],response[55:28],response[83:56],response[111:84]);
    integer fd;
    initial begin
        fd = $fopen("input.hex","r");
        if (!fd) $fatal(1,"missing input");
        while (!$feof(fd)) begin
            if ($fscanf(fd,"%h %h %h\n",reset,registered_valid,request) != 3) $fatal(1,"bad input");
            #1;
            if (!reset) $display("%h",response);
            #1 clk=1;
            #1 clk=0;
        end
        $finish(0);
    end
endmodule
`endif
