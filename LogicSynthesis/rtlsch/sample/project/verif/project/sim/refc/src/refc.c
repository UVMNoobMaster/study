/* refc : reference model of img_ss
 *
 *   refc.exe <scenario.ini> <input.bin> <directory/exp_NNN.bin>
 *
 * NNN is the number of the frame, 0 for the first. The files hold 32 bits per
 * pixel, the lowest byte first. The model does the same as the RTL:
 *   crop  : only the columns col_start to col_end come out
 *   scale : two neighbours become one pixel, (a>>1)+(b>>1)
 */
#include <stdint.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

typedef struct {
  int width;
  int height;
  int crop_en;
  int scale_en;
  int col_start;
  int col_end;
} param_t;

static int read_param( const char *path, param_t *p ) {
  FILE *fp;
  char line[256];
  char key[64];
  char text[128];
  int value;

  memset( p, 0, sizeof( param_t ) );
  fp = fopen( path, "r" );
  if( fp==NULL ) {
    fprintf( stderr, "refc: not readable: %s\n", path );
    return 1;
  }
  while( fgets( line, sizeof( line ), fp )!=NULL ) {
    if( line[0]=='#'||sscanf( line, " %63[^= ] = %127s", key, text )!=2 ) {
      continue;
    }
    value = atoi( text );
    if( strcmp( key, "width" )==0 ) {
      p->width = value;
    } else if( strcmp( key, "height" )==0 ) {
      p->height = value;
    } else if( strcmp( key, "crop_en" )==0 ) {
      p->crop_en = value;
    } else if( strcmp( key, "scale_en" )==0 ) {
      p->scale_en = value;
    } else if( strcmp( key, "col_start" )==0 ) {
      p->col_start = value;
    } else if( strcmp( key, "col_end" )==0 ) {
      p->col_end = value;
    }
  }
  fclose( fp );
  if( p->width<=0||p->height<=0 ) {
    fprintf( stderr, "refc: width and height are needed: %s\n", path );
    return 1;
  }
  return 0;
}

/* number in the name of the output file, exp_012.bin is frame 12 */
static long frame_number( const char *path ) {
  const char *name;

  name = strrchr( path, '/' );
  name = name==NULL ? path : name+1;
  while( *name!='\0'&&( *name<'0'||*name>'9' ) ) {
    name++;
  }
  return strtol( name, NULL, 10 );
}

static uint32_t read_pixel( const uint8_t *raw ) {
  return (uint32_t)raw[0]|(uint32_t)raw[1]<<8|(uint32_t)raw[2]<<16|(uint32_t)raw[3]<<24;
}

static void write_pixel( FILE *fp, uint32_t pixel ) {
  int k;

  for( k=0; k<4; k++ ) {
    fputc( (int)( pixel>>( 8*k )&0xffu ), fp );
  }
}

static void run_model( const param_t *p, const uint8_t *image, FILE *fp ) {
  uint32_t pixel;
  uint32_t previous;
  int inside;
  int second;
  int x;
  int y;

  for( y=0; y<p->height; y++ ) {
    second = 0;
    previous = 0;
    for( x=0; x<p->width; x++ ) {
      inside = !p->crop_en||( x>=p->col_start&&x<=p->col_end );
      if( !inside ) {
        continue;
      }
      pixel = read_pixel( image+4*( (long)y*p->width+x ) );
      if( !p->scale_en ) {
        write_pixel( fp, pixel );
      } else if( second ) {
        write_pixel( fp, ( previous>>1 )+( pixel>>1 ) );
      }
      previous = pixel;
      second = !second;
    }
  }
}

int main( int argc, char **argv ) {
  param_t p;
  uint8_t *image;
  size_t size;
  long frame;
  FILE *fp;

  if( argc!=4 ) {
    fprintf( stderr, "usage: refc.exe <scenario.ini> <input.bin> <directory/exp_NNN.bin>\n" );
    return 2;
  }
  if( read_param( argv[1], &p )!=0 ) {
    return 1;
  }
  frame = frame_number( argv[3] );
  size = (size_t)p.width*(size_t)p.height*4;
  image = malloc( size );
  fp = fopen( argv[2], "rb" );
  if( image==NULL||fp==NULL ) {
    fprintf( stderr, "refc: not readable: %s\n", argv[2] );
    return 1;
  }
  if( fseek( fp, frame*(long)size, SEEK_SET )!=0||fread( image, 1, size, fp )!=size ) {
    fprintf( stderr, "refc: %s has no frame %ld\n", argv[2], frame );
    return 1;
  }
  fclose( fp );
  fp = fopen( argv[3], "wb" );
  if( fp==NULL ) {
    fprintf( stderr, "refc: not writable: %s\n", argv[3] );
    return 1;
  }
  run_model( &p, image, fp );
  fclose( fp );
  free( image );
  return 0;
}
