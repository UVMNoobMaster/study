// axis_seq : sends one frame of a raw file, line by line
//   raw file: 32 bits per pixel, the lowest byte first, frame after frame
class axis_seq extends uvm_sequence # ( axis_item );

  string       raw_path;
  int unsigned width;
  int unsigned height;
  int unsigned frame;
  int unsigned gap;

  `uvm_object_utils( axis_seq )

  function new( string name = "axis_seq" );
    super.new( name );
  endfunction : new

  virtual task body();
    int       fd;
    int       code;
    int       n;
    bit [7:0] b[4];
    fd = $fopen( raw_path, "rb" );
    if( fd==0 ) begin
      `uvm_fatal( "RAW", { "not readable: ", raw_path } )
    end
    code = $fseek( fd, frame*width*height*4, 0 );
    if( code!=0 ) begin
      `uvm_error( "RAW", $sformatf( "%s has no frame %0d", raw_path, frame ) )
    end
    for( int y=0; y<height; y++ ) begin
      `uvm_create( req )
      req.frame = frame;
      req.line = y;
      req.gap = gap;
      for( int x=0; x<width; x++ ) begin
        for( int k=0; k<4; k++ ) begin
          n = $fgetc( fd );
          b[k] = n[7:0];
        end
        req.pixel.push_back( { b[3], b[2], b[1], b[0] } );
      end
      `uvm_send( req )
    end
    $fclose( fd );
  endtask : body

endclass : axis_seq
