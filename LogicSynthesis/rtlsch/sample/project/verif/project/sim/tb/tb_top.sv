// tb_top : hands the interfaces of hw_top to the agents and starts the test
module tb_top;

  import uvm_pkg::*;
  import img_ss_param_pkg::*;
  import img_ss_pkg::*;
  `include "uvm_macros.svh"

  // waveform for GTKWave: +WAVES=<file>
  initial begin
    string waves;
    if( $value$plusargs( "WAVES=%s", waves ) ) begin
      $dumpfile( waves );
      $dumpvars( 0, hw_top );
    end
  end

  initial begin
    string test;
    // clock and reset
    uvm_config_db # ( virtual interface clk_rst_vip_if )::set( null, "*.tb_env.clk_rst_env.agent.*", "vif", hw_top.u_clk_rst_vip_if );
    // register access
    uvm_config_db # ( virtual interface apb_vip_if # ( .ADDR_WIDTH(ADDR_WIDTH), .DATA_WIDTH(DATA_WIDTH) ) )::set( null, "*.tb_env.apb_env.active_requester.*", "vif", hw_top.u_apb_vip_if );
    // Q-Channel
    uvm_config_db # ( virtual interface lpi_if )::set( null, "*.tb_env.q_env.agent.*", "vif", hw_top.u_lpi_if );
    // input streams
    uvm_config_db # ( virtual interface axis_if # ( .DW(DW) ) )::set( null, "*.tb_env.rx_env.agent_0.*", "vif", hw_top.u_axis_if_0 );
    uvm_config_db # ( virtual interface axis_if # ( .DW(DW) ) )::set( null, "*.tb_env.rx_env.agent_1.*", "vif", hw_top.u_axis_if_1 );
    // output streams
    uvm_config_db # ( virtual interface img_ss_uvc_if # ( .DW(DW) ) )::set( null, "*.tb_env.tx_agent_0.*", "vif", hw_top.u_img_ss_uvc_if_0 );
    uvm_config_db # ( virtual interface img_ss_uvc_if # ( .DW(DW) ) )::set( null, "*.tb_env.tx_agent_1.*", "vif", hw_top.u_img_ss_uvc_if_1 );
    // the name comes from +UVM_TESTNAME, also where the UVM library runs without DPI
    if( !$value$plusargs( "UVM_TESTNAME=%s", test ) ) begin
      test = "img_ss__bypass";
    end
    run_test( test );
  end

endmodule : tb_top
