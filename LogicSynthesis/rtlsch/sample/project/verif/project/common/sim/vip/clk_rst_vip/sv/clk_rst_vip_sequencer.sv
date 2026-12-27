// clk_rst_vip_sequencer
class clk_rst_vip_sequencer extends uvm_sequencer # ( clk_rst_vip_item );

  `uvm_component_utils( clk_rst_vip_sequencer )

  function new( string name, uvm_component parent );
    super.new( name, parent );
  endfunction : new

endclass : clk_rst_vip_sequencer
