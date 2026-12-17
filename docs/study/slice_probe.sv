// Passive observer for the first, single-row int8 MM in slice_trace.py.
// All events use u_seq.cyc at the sampling edge, before NBA updates.
module slice_probe (
  input logic clk, clk_f, rst,
  input logic [31:0] c,
  input logic start, go, done, issue, a_req, b_req, a_ret, b_ret, scale_in, weight_in,
  input logic [31:0] a_word, b_word,
  input logic pop, push, drain, grant,
  input logic [15:0] blk,
  input logic [31:0] nf, ns,
  input logic [47:0] acc,
  input logic [31:0] sw, sap, addr, data,
  input logic ram_we,
  input logic [11:0] ram_row,
  input logic [31:0] ram_data
);
  int issued, consumed, written;
  bit first = 1;
  always @(posedge clk) if (!rst && first) begin
    if (start) $display("PROBE %0d start", c);
    if (go) $display("PROBE %0d go", c);
    if (issue) begin
      issued <= issued + 1;
      if (issued < 8 || issued == 2047)
        $display("PROBE %0d issue %0d", c, issued);
    end
    if (consumed == 0 && nf < 8) begin
      if (a_req) $display("PROBE %0d A %x", c, a_word);
      if (b_req) $display("PROBE %0d B %x", c, b_word);
      if (a_ret) $display("PROBE %0d A_return", c);
      if (b_ret) $display("PROBE %0d B_return", c);
      if (scale_in) $display("PROBE %0d scale_in", c);
      if (weight_in) $display("PROBE %0d weight_in", c);
    end
    if (pop) begin
      if (consumed < 9 || consumed == 2047)
        $display("PROBE %0d pop %0d %0d %0d %0d", c, consumed, blk, nf, ns);
      consumed <= consumed + 1;
    end
    if (push && written == 0)
      $display("PROBE %0d fifo %0d %x %x", c, $signed(acc), sw, sap);
    if (drain && written == 0) $display("PROBE %0d drain", c);
    if (grant) begin
      $display("PROBE %0d write %x %x", c, addr, data);
      written <= written + 1;
    end
    if (done) begin
      first <= 0;
      $display("PROBE %0d done", c);
    end
  end

  // For m4 the destination 0x1404 maps to bank 4, sub-bank 0, row 0x140.
  // At a mid-cycle clk_f edge u_seq.cyc already points to the next core edge.
  always @(posedge clk_f)
    if (!rst && first && ram_we && ram_row == 'h140)
      $display("PROBE %0d.5 ram %x", c - 1, ram_data);
endmodule

bind otpu_slice slice_probe review02 (
  .clk, .clk_f, .rst(srst), .c(u_seq.cyc),
  .start(u_mxu.start), .go(urel), .done(d_mxu), .issue(mxu_breq),
  .a_req(a_req && a_rdy), .b_req(b_req && b_rdy && !b_tag),
  .a_word(a_addr), .b_word(b_addr),
  .a_ret(a_rvalid), .b_ret(b_rvalid && !b_rtag),
  .scale_in(u_mxu.r_cpl), .weight_in(u_mxu.f_cpl),
  .pop(mxu_pop), .blk(act_rblk), .nf(u_mxu.f_count), .ns(u_mxu.s_count),
  .push(u_mxu.rf_push), .acc(u_mxu.rowi[0]), .sw(u_mxu.rsw), .sap(u_mxu.rsa[0]),
  .drain(u_mxu.d_pop), .grant(w_en[W_MXU][0]),
  .addr(mxu_waddr[0]), .data(mxu_wdata[0]),
  .ram_we(u_tmem.g_one.g_bank[4].g_sub[0].g_pmp.g_sl[0].u_pb.we_a),
  .ram_row(u_tmem.g_one.g_bank[4].g_sub[0].g_pmp.pk_a[0]),
  .ram_data(u_tmem.g_one.g_bank[4].g_sub[0].g_pmp.pkd)
);
