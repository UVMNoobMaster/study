// axis_scoreboard : compares the output of one lane with the expected frames
//   exp/<test>/exp_<frame>.bin holds 32 bits per pixel, the lowest byte first
class axis_scoreboard extends uvm_scoreboard;

  `uvm_analysis_imp_decl( _in )
  `uvm_analysis_imp_decl( _out )

  uvm_analysis_imp_in # ( axis_item, axis_scoreboard )        in_imp;
  uvm_analysis_imp_out # ( img_ss_uvc_item, axis_scoreboard ) out_imp;

  axis_config  cfg;
  bit [31:0]   expected[$];
  int unsigned lines_in;
  int unsigned pixels;
  int unsigned mismatches;
  int unsigned frame;
  int unsigned line;
  int unsigned column;

  `uvm_component_utils( axis_scoreboard )

  function new( string name, uvm_component parent );
    super.new( name, parent );
    in_imp = new( "in_imp", this );
    out_imp = new( "out_imp", this );
  endfunction : new

  virtual function void build_phase( uvm_phase phase );
    super.build_phase( phase );
    `uvm_info( "PHASE", "build_phase", UVM_LOW )
    if( !uvm_config_db # ( axis_config )::get( this, "", "cfg", cfg ) ) begin
      `uvm_fatal( "NOCFG", "no axis_config" )
    end
  endfunction : build_phase

  virtual function void read_frame( int unsigned number );
    string    path;
    int       fd;
    bit [7:0] b[4];
    int       n;
    path = $sformatf( "%s/exp_%03d.bin", cfg.exp_dir, number );
    fd = $fopen( path, "rb" );
    if( fd==0 ) begin
      `uvm_fatal( "EXP", { "not readable: ", path } )
    end
    expected.delete();
    for( int i=0; i<cfg.out_width*cfg.height; i++ ) begin
      for( int k=0; k<4; k++ ) begin
        n = $fgetc( fd );
        b[k] = n[7:0];
      end
      expected.push_back( { b[3], b[2], b[1], b[0] } );
    end
    $fclose( fd );
    `uvm_info( "EXP", $sformatf( "%s: %0d pixels", path, expected.size() ), UVM_LOW )
  endfunction : read_frame

  virtual function void write_in( axis_item item );
    lines_in++;
  endfunction : write_in

  virtual function void write_out( img_ss_uvc_item item );
    bit [31:0] want;
    bit        last;
    if( pixels==0&&column==0&&line==0 ) begin
      read_frame( frame );
    end
    if( column==0 ) begin
      `uvm_info( "COMPARE", $sformatf( "start frame=%0d line=%0d cycle=%0d", frame, line, item.cycle ), UVM_LOW )
    end
    want = expected[line*cfg.out_width+column];
    last = column==cfg.out_width-1;
    if( item.data!==want||item.last!==last ) begin
      mismatches++;
      `uvm_error( "COMPARE", $sformatf( "cycle=%0d frame=%0d line=%0d pixel=%0d RTL=0x%08h/%0b expected=0x%08h/%0b", item.cycle, frame, line, column, item.data, item.last, want, last ) )
    end
    pixels++;
    step();
  endfunction : write_out

  // position of the next pixel
  virtual function void step();
    column++;
    if( column==cfg.out_width ) begin
      column = 0;
      line++;
    end
    if( line==cfg.height ) begin
      line = 0;
      frame++;
      if( frame<cfg.frames ) begin
        read_frame( frame );
      end
    end
  endfunction : step

  virtual function bit finished();
    return frame>=cfg.frames;
  endfunction : finished

  virtual function void check_phase( uvm_phase phase );
    super.check_phase( phase );
    if( !finished() ) begin
      `uvm_error( "COMPARE", $sformatf( "only %0d pixels of %0d frames arrived", pixels, cfg.frames ) )
    end
  endfunction : check_phase

  virtual function void report_phase( uvm_phase phase );
    super.report_phase( phase );
    `uvm_info( "PHASE", "report_phase", UVM_LOW )
    `uvm_info( "COMPARE", $sformatf( "lane=%0d lines_in=%0d pixels=%0d mismatches=%0d", cfg.lane, lines_in, pixels, mismatches ), UVM_LOW )
  endfunction : report_phase

endclass : axis_scoreboard
