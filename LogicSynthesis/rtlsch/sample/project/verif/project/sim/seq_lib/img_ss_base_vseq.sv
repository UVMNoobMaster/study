// img_ss_base_vseq : base of the virtual sequences, holds the run phase open
class img_ss_base_vseq extends uvm_sequence;

  `uvm_object_utils( img_ss_base_vseq )
  `uvm_declare_p_sequencer( img_ss_virtual_sequencer )

  function new( string name = "img_ss_base_vseq" );
    super.new( name );
    set_automatic_phase_objection( 1 );
  endfunction : new

  virtual task body();
    `uvm_info( "SEQ", { get_type_name(), " starts" }, UVM_LOW )
  endtask : body

  // clock and reset
  virtual task reset();
    clk_rst_vip_seq seq;
    `uvm_do_on( seq, p_sequencer.clk_rst_sequencer )
  endtask : reset

  virtual task write_csr( bit [31:0] addr, bit [31:0] data );
    apb_vip_seq seq;
    `uvm_create_on( seq, p_sequencer.apb_sequencer )
    seq.write = 1'b1;
    seq.addr = addr;
    seq.data = 64'( data );
    `uvm_send( seq )
  endtask : write_csr

  virtual task check_csr( bit [31:0] addr, bit [31:0] want );
    apb_vip_seq seq;
    `uvm_create_on( seq, p_sequencer.apb_sequencer )
    seq.write = 1'b0;
    seq.addr = addr;
    `uvm_send( seq )
    if( seq.data[31:0]!==want ) begin
      `uvm_error( "CSR", $sformatf( "addr=0x%0h read=0x%08h expected=0x%08h", addr, seq.data[31:0], want ) )
    end
  endtask : check_csr

  // settings of the scenario: column range first, then the enable bits
  virtual task set_csr();
    img_ss_param p;
    bit [31:0]   columns;
    bit [31:0]   enables;
    p = p_sequencer.param;
    columns = { 8'd0, p.col_end[11:0], p.col_start[11:0] };
    enables = { 30'd0, p.scale_en, p.crop_en };
    write_csr( 32'h4, columns );
    write_csr( 32'h0, enables );
    check_csr( 32'h4, columns );
    check_csr( 32'h0, enables );
  endtask : set_csr

  // the same frame on every lane
  virtual task send_frame( int unsigned frame, int unsigned gap );
    string dir;
    if( !$value$plusargs( "RAW_DIR=%s", dir ) ) begin
      dir = ".";
    end
    for( int i=0; i<NUM_LANE; i++ ) begin
      fork
        automatic int lane = i;
        send_lane( lane, { dir, "/", p_sequencer.param.raw }, frame, gap );
      join_none
    end
    wait fork;
  endtask : send_frame

  virtual task send_lane( int lane, string path, int unsigned frame, int unsigned gap );
    axis_seq seq;
    `uvm_create_on( seq, p_sequencer.rx_sequencer[lane] )
    seq.raw_path = path;
    seq.width = p_sequencer.param.width;
    seq.height = p_sequencer.param.height;
    seq.frame = frame;
    seq.gap = gap;
    `uvm_send( seq )
  endtask : send_lane

endclass : img_ss_base_vseq
