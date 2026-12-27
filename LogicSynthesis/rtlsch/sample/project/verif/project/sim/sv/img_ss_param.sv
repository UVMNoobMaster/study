// img_ss_param : values of the ini file of a scenario
class img_ss_param extends uvm_object;

  string       raw       = "ramp_32x8.bin";
  int unsigned width     = 32;
  int unsigned height    = 8;
  int unsigned frames    = 1;
  bit          crop_en;
  bit          scale_en;
  int unsigned col_start;
  int unsigned col_end;

  `uvm_object_utils( img_ss_param )

  function new( string name = "img_ss_param" );
    super.new( name );
  endfunction : new

  // lines look like: width=32
  virtual function void read( string path );
    int    fd;
    int    n;
    int    value;
    string line;
    string key;
    string text;
    fd = $fopen( path, "r" );
    if( fd==0 ) begin
      `uvm_fatal( "PARAM", { "not readable: ", path } )
    end
    while( $fgets( line, fd )>0 ) begin
      n = split( line, key, text );
      value = text.atoi();
      if( n==2 ) begin
        set_value( key, text, value );
      end
    end
    $fclose( fd );
    `uvm_info( "PARAM", convert2string(), UVM_LOW )
  endfunction : read

  // number of parts: 2 for a line with a value
  virtual function int split( string line, output string key, output string text );
    int at;
    at = -1;
    key = "";
    text = "";
    for( int i=0; i<line.len(); i++ ) begin
      if( line[i]=="#" ) begin
        break;
      end
      if( line[i]=="=" ) begin
        at = i;
      end else if( line[i]>" " ) begin
        if( at<0 ) begin
          key = { key, string'( line[i] ) };
        end else begin
          text = { text, string'( line[i] ) };
        end
      end
    end
    return at<0 ? 1 : 2;
  endfunction : split

  virtual function void set_value( string key, string text, int value );
    case( key )
      "raw": begin
        raw = text;
      end
      "width": begin
        width = value;
      end
      "height": begin
        height = value;
      end
      "frames": begin
        frames = value;
      end
      "crop_en": begin
        crop_en = value!=0;
      end
      "scale_en": begin
        scale_en = value!=0;
      end
      "col_start": begin
        col_start = value;
      end
      "col_end": begin
        col_end = value;
      end
      default: begin
        `uvm_warning( "PARAM", { "unknown name: ", key } )
      end
    endcase
  endfunction : set_value

  // width of the output image
  virtual function int unsigned out_width();
    int unsigned right;
    int unsigned n;
    right = col_end<width ? col_end : width-1;
    n = crop_en ? right-col_start+1 : width;
    return scale_en ? n/2 : n;
  endfunction : out_width

  virtual function string convert2string();
    return $sformatf( "raw=%s width=%0d height=%0d frames=%0d crop_en=%0b scale_en=%0b col_start=%0d col_end=%0d", raw, width, height, frames, crop_en, scale_en, col_start, col_end );
  endfunction : convert2string

endclass : img_ss_param
