// axis_config : settings of the input stream of one lane
class axis_config extends uvm_object;

  uvm_active_passive_enum is_active = UVM_ACTIVE;
  int unsigned            lane;
  int unsigned            out_width;
  int unsigned            height;
  int unsigned            frames;
  string                  exp_dir;

  `uvm_object_utils( axis_config )

  function new( string name = "axis_config" );
    super.new( name );
  endfunction : new

endclass : axis_config
