/* rtlsch text : shows the files of RTL, UPF and SDC with coloured words and
   marked lines. Only the visible lines are in the page, so that long files
   stay fast. */
var RX = ( function () {
  'use strict';

  var esc = RC.esc;
  var LINE = 18;    // height of a line, as in the style sheet
  var MORE = 12;    // lines above and below the visible ones
  var MANY = 2000;  // lines that a search shows at most
  var SORT = 12;    // a list with more files is in the order of their names

  function set( text ) {
    var out = Object.create( null );
    text.split( ' ' ).forEach( function ( w ) { out[w] = 1; } );
    return out;
  }

  var SV = set( 'accept_on alias always always_comb always_ff always_latch and assert assign assume automatic before begin bind bins bit break buf byte case casex casez chandle checker class clocking const constraint context continue cover covergroup coverpoint cross deassign default defparam design disable dist do edge else end endcase endchecker endclass endclocking endfunction endgenerate endgroup endinterface endmodule endpackage endprimitive endprogram endproperty endsequence endspecify endtask enum event eventually expect export extends extern final first_match for force foreach forever fork forkjoin function generate genvar global highz0 highz1 if iff ignore_bins illegal_bins implements implies import initial inout input inside instance int integer interconnect interface intersect join join_any join_none let localparam logic longint matches modport module nand negedge new nor not null or output package packed parameter posedge primitive priority program property protected pure rand randc randcase randomize real realtime ref reg reject_on release repeat restrict return s_always s_eventually sequence shortint shortreal signed solve specify static string strong struct super supply0 supply1 table tagged task this throughout time timeprecision timeunit tri tri0 tri1 triand trior type typedef union unique unique0 unsigned until use uwire var virtual void wait wand weak while wildcard wire with within wor xnor xor' );
  var TCL = set( 'after append array break catch concat continue default dict else elseif error eval expr for foreach foreach_in_collection global if incr info join lappend lassign lindex linsert list llength lrange lreplace lreverse lsearch lsort namespace proc puts regexp regsub return set source split string subst switch then unset upvar variable while' );

  // ------------------------------------------------------------------------
  // colours of words
  // ------------------------------------------------------------------------
  function tag( cls, text ) {
    return '<span class="'+cls+'">'+esc( text )+'</span>';
  }

  /** For every line of SystemVerilog: does it begin inside a comment? */
  function inside( lines ) {
    var open = false;
    return lines.map( function ( t ) {
      var was = open;
      var i = 0;
      var m;
      var re = /"(?:[^"\\]|\\.)*"|\/\/|\/\*/g;
      if( !open&&t.indexOf( '/*' )<0 ) {
        return was;
      }
      while( i>=0&&i<t.length ) {
        if( open ) {
          i = t.indexOf( '*/', i );
          open = i<0;
          i = i<0 ? -1 : i+2;
        } else {
          re.lastIndex = i;
          m = re.exec( t );
          open = !!m&&m[0]==='/*';
          i = !m||m[0]==='//' ? -1 : re.lastIndex;
        }
      }
      return was;
    } );
  }

  /** A line of SystemVerilog. Names become elements <u>, to be clicked. */
  function sv( text, open ) {
    var re = /(\/\/.*$)|(\/\*)|("(?:[^"\\]|\\.)*"?)|(`[A-Za-z_]\w*|\$[A-Za-z_]\w*)|(\d*'[sS]?[bodhBODH][0-9a-fA-FxXzZ?_]+|'[01xXzZ]\b|\b\d[\d_]*(?:\.\d+)?(?:[munpf]?s)?\b)|([A-Za-z_][\w$]*)/g;
    var out = '';
    var i = 0;
    var k;
    var m;
    if( open ) {
      k = text.indexOf( '*/' );
      if( k<0 ) {
        return tag( 'cm', text );
      }
      i = k+2;
      out = tag( 'cm', text.slice( 0, i ) );
    }
    re.lastIndex = i;
    m = re.exec( text );
    while( m ) {
      out += esc( text.slice( i, m.index ) );
      i = re.lastIndex;
      if( m[2] ) {
        k = text.indexOf( '*/', m.index+2 );
        i = k<0 ? text.length : k+2;
        re.lastIndex = i;
        out += tag( 'cm', text.slice( m.index, i ) );
      } else if( m[6] ) {
        out += SV[m[0]] ? tag( 'kw', m[0] ) : '<u>'+m[0]+'</u>';
      } else {
        out += tag( m[1] ? 'cm' : ( m[3] ? 'st' : ( m[4] ? 'mc' : 'nu' ) ), m[0] );
      }
      m = i<text.length ? re.exec( text ) : null;
    }
    return out+esc( text.slice( i ) );
  }

  /** A line of UPF or SDC. words: the commands that are known */
  function tcl( text, words ) {
    var re = /(;\s*#.*$)|("(?:[^"\\]|\\.)*"?)|(\$\{[^}]*\}|\$[A-Za-z_][\w:]*)|(-[A-Za-z_]\w*)|(\d+(?:\.\d+)?)|([A-Za-z_]\w*)/g;
    var out = '';
    var i = 0;
    var m;
    var before;
    var cls;
    if( /^\s*#/.test( text ) ) {
      return tag( 'cm', text );
    }
    m = re.exec( text );
    while( m ) {
      before = m.index ? text[m.index-1] : ' ';
      out += esc( text.slice( i, m.index ) );
      i = re.lastIndex;
      cls = m[1] ? 'cm' : ( m[2] ? 'st' : ( m[3] ? 'mc' : '' ) );
      if( m[4]&&/[\s{[]/.test( before ) ) {
        cls = 'op';
      } else if( m[5]&&/[\s{[]/.test( before ) ) {
        cls = 'nu';
      } else if( m[6]&&/[\s{[;]/.test( before ) ) {
        cls = words[m[6]] ? 'cd' : ( TCL[m[6]] ? 'kw' : '' );
      }
      out += cls ? tag( cls, m[0] ) : esc( m[0] );
      m = re.exec( text );
    }
    return out+esc( text.slice( i ) );
  }

  // ------------------------------------------------------------------------
  // one text tab
  // ------------------------------------------------------------------------
  /** o: { name, files: [{ n, t }], sv: is SystemVerilog, words: commands,
           pick( file, line, word ), move( step ) for the arrow keys } */
  function Viewer( o ) {
    var self = this;
    var el = document.createElement( 'section' );
    var short = RT.tails( o.files.map( function ( f ) { return f.n; } ) );
    this.o = o;
    this.el = el;
    this.words = set( ( o.words||[] ).join( ' ' ) );
    this.files = o.files.map( function ( f ) { return { n: f.n, t: f.t, lines: null, open: null, cols: 0 }; } );
    this.f = 0;
    this.hits = [];
    this.map = {};
    this.at = -1;
    this.top = 0;
    this.found = false;
    el.className = 'tx';
    el.setAttribute( 'aria-label', o.name+' の記述' );
    el.innerHTML = '<div class="txh"><select class="txf" aria-label="ファイル"></select><input class="txq" type="search" placeholder="記述を検索" aria-label="'+o.name+' の記述を検索"><button data-mv="-1" title="前の該当箇所" aria-label="前の該当箇所">‹</button><span class="txn"></span><button data-mv="1" title="次の該当箇所" aria-label="次の該当箇所">›</button></div>'
      +'<div class="txw"><div class="txb" tabindex="0"><div class="txs"></div></div><div class="txr"></div></div><div class="txi off"></div>';
    this.body = el.querySelector( '.txb' );
    this.sheet = el.querySelector( '.txs' );
    this.list = el.querySelector( '.txf' );
    this.list.innerHTML = short.map( function ( n, i ) { return [n, i]; } ).sort( function ( p, q ) {
      return short.length>SORT&&p[0]!==q[0] ? ( p[0]<q[0] ? -1 : 1 ) : p[1]-q[1];
    } ).map( function ( q, k, all ) {
      // 2/5: how many there are, and in which order they are read
      var nth = all.length>1&&all.length<=SORT ? ( k+1 )+'/'+all.length+' ' : '';
      return '<option value="'+q[1]+'">'+nth+esc( q[0] )+'</option>';
    } ).join( '' );
    this.list.onchange = function () { self.show( Number( self.list.value ), 1 ); };
    this.body.onscroll = function () {
      if( self.body.clientHeight ) {
        self.top = self.body.scrollTop;
      }
      self.draw();
    };
    this.body.onclick = function ( ev ) { self.click( ev ); };
    this.body.onkeydown = function ( ev ) {
      var d = { ArrowDown: 1, ArrowUp: -1 }[ev.key];
      var moved = d&&o.move&&o.move( d );
      if( moved ) {
        ev.preventDefault();
      }
    };
    el.querySelectorAll( '[data-mv]' ).forEach( function ( b ) { b.onclick = function () { self.step( Number( b.dataset.mv ) ); }; } );
    this.find = el.querySelector( '.txq' );
    this.find.oninput = function () { self.search( self.find.value ); };
    this.find.onkeydown = function ( ev ) {
      if( ev.key==='Enter' ) {
        self.step( ev.shiftKey ? -1 : 1 );
      }
    };
    this.count();
  }

  Viewer.prototype.file = function ( f ) {
    var q = this.files[f];
    if( q&&!q.lines ) {
      q.lines = String( q.t||'' ).replace( /\r/g, '' ).split( '\n' );
      q.cols = q.lines.reduce( function ( most, t ) { return Math.max( most, t.length+3*( t.split( '\t' ).length-1 ) ); }, 0 );
      q.open = this.o.sv ? inside( q.lines ) : null;
    }
    return q;
  };

  /** Show a file, with a line in the upper third of the window. */
  Viewer.prototype.show = function ( f, line ) {
    var q = this.file( f );
    if( !q ) {
      return;
    }
    this.f = f;
    this.list.value = String( f );
    this.list.title = q.n;
    this.sheet.style.height = q.lines.length*LINE+'px';
    this.sheet.style.minWidth = 'calc('+( q.cols+4 )+'ch + 56px)';
    this.top = Math.max( 0, ( line-1 )*LINE-( this.body.clientHeight||360 )/3 );
    this.body.scrollTop = this.top;
    this.body.scrollLeft = 0;
    this.last = '';
    this.ruler();
    this.draw();
  };

  /** What is on the screen: { n: name of the file, y: position } */
  Viewer.prototype.spot = function () {
    return { n: this.files[this.f] ? this.files[this.f].n : '', y: Math.round( this.top ) };
  };

  /** Go back to such a place, if the file is still there. */
  Viewer.prototype.back = function ( at ) {
    var f = this.files.map( function ( q ) { return q.n; } ).indexOf( at.n );
    if( f>=0 ) {
      this.show( f, 1 );
      this.top = at.y;
      this.body.scrollTop = at.y;
      this.draw();
    }
  };

  /** The text is on the page again: a scroll position does not survive that. */
  Viewer.prototype.wake = function () {
    if( !this.sheet.style.height ) {
      this.show( this.f, 1 );
    }
    if( this.body.clientHeight&&Math.abs( this.body.scrollTop-this.top )>1 ) {
      this.body.scrollTop = this.top;
    }
    this.draw();
  };

  /** Is a line on the screen? */
  Viewer.prototype.sees = function ( f, a ) {
    var y = ( a-1 )*LINE-this.top;
    return !!this.body.clientHeight&&f===this.f&&y>=0&&y<=this.body.clientHeight-LINE;
  };

  /** Put the visible lines into the page. */
  Viewer.prototype.draw = function () {
    var q = this.file( this.f );
    var from;
    var to;
    var out = [];
    var i;
    var m;
    var key;
    if( !q||!this.body.clientHeight ) {
      return;
    }
    from = Math.max( 0, Math.floor( this.body.scrollTop/LINE )-MORE );
    to = Math.min( q.lines.length, Math.ceil( ( this.body.scrollTop+this.body.clientHeight )/LINE )+MORE );
    key = this.f+':'+from+':'+to+':'+this.at+':'+this.hits.length;
    if( key===this.last ) {
      return;
    }
    this.last = key;
    for( i=from; i<to; i++ ) {
      m = this.map[this.f+':'+( i+1 )]||'';
      out.push( '<div class="ln'+m+'" data-l="'+( i+1 )+'" style="top:'+i*LINE+'px"><i>'+( i+1 )+'</i>'+( this.o.sv ? sv( q.lines[i], q.open[i] ) : tcl( q.lines[i], this.words ) )+'</div>' );
    }
    this.sheet.innerHTML = out.join( '' );
  };

  /** Mark lines. hits: [{ f, a, b, s: strong }], go: 'first' to scroll to the
      first strong one, 'stay' to leave the text where it is */
  Viewer.prototype.mark = function ( hits, go, found ) {
    var seen = {};
    var self = this;
    this.found = !!found;
    if( !found ) {
      this.find.value = '';
    }
    this.hits = [];
    hits.forEach( function ( h ) {
      var k = h.f+':'+h.a+':'+h.b;
      if( seen[k] ) {
        seen[k].s = seen[k].s||h.s;
        return;
      }
      seen[k] = { f: h.f, a: h.a, b: h.b, s: h.s };
      self.hits.push( seen[k] );
    } );
    this.hits.sort( function ( x, y ) { return x.f-y.f||x.a-y.a||x.b-y.b; } );
    this.at = this.hits.map( function ( h ) { return h.s; } ).indexOf( true );
    if( this.at<0&&this.hits.length ) {
      this.at = 0;
    }
    // the first of the strong ones that was given is the most telling one
    if( hits.length&&hits[0].s ) {
      this.at = this.hits.indexOf( seen[hits[0].f+':'+hits[0].a+':'+hits[0].b] );
    }
    this.paint();
    if( go==='first'&&this.at>=0 ) {
      this.look();
    }
  };

  /** Classes of the marked lines. */
  Viewer.prototype.paint = function () {
    var self = this;
    this.map = {};
    this.hits.forEach( function ( h, i ) {
      var l;
      var k;
      // a block of lines counts as a whole, but very long ones only begin it
      for( l=h.a; l<=Math.min( h.b, h.a+400 ); l++ ) {
        k = h.f+':'+l;
        if( i===self.at ) {
          self.map[k] = ' hi now';
        } else if( !self.map[k]||h.s ) {
          self.map[k] = self.map[k]===' hi now' ? ' hi now' : ( h.s ? ' hi' : self.map[k]||' lo' );
        }
      }
    } );
    this.last = '';
    this.count();
    this.say( this.o.tell ? this.o.tell( this.hits[this.at]||null ) : '' );
    this.ruler();
    this.draw();
  };

  /** Bring the present hit onto the screen. */
  Viewer.prototype.look = function () {
    var h = this.hits[this.at];
    if( h&&!this.sees( h.f, h.a ) ) {
      this.show( h.f, h.a );
    }
  };

  Viewer.prototype.step = function ( d ) {
    if( this.hits.length ) {
      this.at = ( this.at+d+this.hits.length )%this.hits.length;
      this.paint();
      this.look();
    }
  };

  Viewer.prototype.count = function () {
    var n = this.hits.length;
    var some = n>0;
    this.el.querySelector( '.txn' ).textContent = some ? ( this.at+1 )+' / '+n+( this.more ? '+' : '' ) : ( this.found ? '0 件' : '' );
    this.el.querySelectorAll( '[data-mv]' ).forEach( function ( b ) { b.disabled = n<2; } );
  };

  /** Small marks beside the scroll bar for all hits of the file. */
  Viewer.prototype.ruler = function () {
    var q = this.file( this.f );
    var self = this;
    var all = this.hits.filter( function ( h ) { return h.f===self.f; } ).slice( 0, 300 );
    this.el.querySelector( '.txr' ).innerHTML = q ? all.map( function ( h ) {
      return '<i class="'+( h.s ? 'hi' : 'lo' )+'" style="top:'+( 100*( h.a-1 )/q.lines.length ).toFixed( 2 )+'%"></i>';
    } ).join( '' ) : '';
  };

  Viewer.prototype.search = function ( text ) {
    var out = [];
    var want = text.toLowerCase();
    var self = this;
    this.more = false;
    if( want.length>1 ) {
      this.files.forEach( function ( x, f ) {
        self.file( f ).lines.forEach( function ( t, i ) {
          if( t.toLowerCase().indexOf( want )>=0 ) {
            if( out.length<MANY ) {
              out.push( { f: f, a: i+1, b: i+1, s: true } );
            } else {
              self.more = true;
            }
          }
        } );
      } );
      // begin in the file that is open
      out = out.filter( function ( h ) { return h.f===self.f; } ).concat( out.filter( function ( h ) { return h.f!==self.f; } ) );
    }
    this.mark( out, 'first', want.length>1 );
    this.more = false;
  };

  Viewer.prototype.click = function ( ev ) {
    var row = ev.target.closest( '.ln' );
    var word = ev.target.closest( 'u' );
    // words that are being selected for copying are no click
    if( row&&!String( window.getSelection() ) ) {
      this.o.pick( this.f, Number( row.dataset.l ), word ? word.textContent : '' );
    }
  };

  /** Explanation below the text. */
  Viewer.prototype.say = function ( html ) {
    var box = this.el.querySelector( '.txi' );
    box.innerHTML = html;
    box.classList.toggle( 'off', !html );
    this.draw();
  };

  return { Viewer: Viewer, sv: sv, tcl: tcl, inside: inside, set: set };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RX;
}
