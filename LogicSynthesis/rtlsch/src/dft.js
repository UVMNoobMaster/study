/* rtlsch dft : finds the circuits and the signals of the test in a design.
   DFT tools and designers leave traces: constraints that differ between the
   modes of the test and the normal operation, names, pins of library cells, and
   what a signal is made of and where it goes. Every conclusion keeps its
   reasons, so that the page can show them. A name that could mean something
   else is no more than a candidate.
   Tests    conclusions for one design
   modes()  constraints of all stages, sorted into test and normal operation
   mark()   puts the conclusions into a view
   bar(), pane(), brief() return HTML. No DOM access. */
var RJ = ( function () {
  'use strict';

  var esc = RC.esc;
  var has = RC.has;
  var pkey = RC.pkey;
  var WALK = 50000;    // blocks that are looked at
  var STEPS = 400000;  // questions that are asked about nets and blocks
  var MOST = 200;      // entries of a list
  var REASONS = 12;    // that are kept for a signal or a circuit

  // a group has a switch and a colour of its own
  var GROUP = {
    scan: { n: 'スキャンと共通', col: '#e6398b' }
   ,jtag: { n: 'JTAG', col: '#7c2d12' }
   ,bist: { n: 'BIST', col: '#0891b2' }
  };
  var GROUPS = ['scan', 'jtag', 'bist'];
  // kinds of signals, in the order of the list
  var SIGNAL = {
    mode: { g: 'scan', n: 'テストモード' }
   ,se: { g: 'scan', n: 'スキャンイネーブル' }
   ,data: { g: 'scan', n: 'スキャンデータ' }
   ,clk: { g: 'scan', n: 'テスト用クロック' }
   ,rst: { g: 'scan', n: 'テスト用リセット' }
   ,etc: { g: 'scan', n: 'そのほかのテスト用' }
   ,jtag: { g: 'jtag', n: 'JTAG' }
   ,bist: { g: 'bist', n: 'BIST' }
  };
  // kinds of circuits. thru: signals of the normal operation pass through them
  var BLOCK = {
    comp: { g: 'scan', tag: 'COMP', n: 'スキャン圧縮' }
   ,occ: { g: 'scan', tag: 'OCC', n: 'テスト時のクロック制御', thru: true }
   ,wrap: { g: 'scan', tag: 'WRAP', n: 'ラッパーセル', thru: true }
   ,mux: { g: 'scan', tag: 'TEST MUX', n: 'テスト用の切り替え', thru: true }
   ,sff: { g: 'scan', tag: 'SFF', n: 'スキャン FF', thru: true }
   ,lock: { g: 'scan', tag: 'LOCKUP', n: 'ロックアップラッチ' }
   ,etc: { g: 'scan', tag: 'TEST', n: 'そのほかのテスト回路' }
   ,tap: { g: 'jtag', tag: 'JTAG', n: 'JTAG (TAP、TDR、SIB)' }
   ,bscan: { g: 'jtag', tag: 'BSCAN', n: 'バウンダリスキャン', thru: true }
   ,bist: { g: 'bist', tag: 'BIST', n: 'BIST の制御' }
   ,coll: { g: 'bist', tag: 'BIST IF', n: 'メモリと BIST の切り替え', thru: true }
  };
  // what the inputs or outputs of a block without a telling name make of it
  var MADE = { jtag: 'tap', bist: 'bist' };
  // what a circuit gives to an output without a telling name
  var GIVES = { tap: 'jtag', bscan: 'jtag', bist: 'bist', coll: 'bist', comp: 'data' };

  function uniq( v, i, a ) {
    return a.indexOf( v )===i;
  }

  // ------------------------------------------------------------------------
  // names
  // ------------------------------------------------------------------------
  /** One of these words, between underscores */
  function words( list ) {
    return new RegExp( '(?:^|_)(?:'+list.join( '|' )+')(?=_|\\d|$)' );
  }

  /** 'ShiftWR_i' -> 'shift_wr': small letters, words apart, without the letter
      for the direction that some style guides put at the end */
  function plain( name ) {
    return name.replace( /\[[^\]]*\]/g, '' ).replace( /^.*\.(?=\w)/, '' )
      .replace( /([a-z\d])([A-Z])/g, '$1_$2' ).toLowerCase()
      .replace( /_n(?:i|o|io)$/, '_n' ).replace( /_(?:i|o|io)$/, '' );
  }

  // names of signals that leave no doubt
  var SURE = [
    ['bist', ['[a-z]*bist(?!ab)[a-z]*', 'bisr[a-z]*', 'bira[a-z]*']]
   ,['jtag', [
      '[a-z]*jtag(?!_?uart)[a-z]*', 'n?trst_?[nb]?', 'tdo_?(?:en|oe)_?n?'
     ,'(?:capture|shift|pause)_?[di]r(?:_?en)?', '(?:update|clock)_?dr(?:_?en)?'
     ,'test_logic_reset', 'bscan[a-z]*', 'boundary_?scan[a-z]*'
     ,'tap_?(?:state|tck|tms|tdi|tdo|trst|rst|reset)'
    ]]
   ,['mode', [
      'n?dft(?:rst|ram|cg|clk|mcp|lgc|cr)[a-z]*', 'dft_?(?:rst|reset)_?(?:dis|byp)[a-z]*'
     ,'dft_?ram_?(?:hold|byp)[a-z]*', 'dft_?(?:cgen|mcp_?hold)', 'rstbypass', 'cgbypass'
     ,'(?:test|tst|scan|atpg|dft)_?mode', '(?:test|tst|atpg|dft|scan_?test)_?en(?:a|able|b)?'
     ,'l_?test_?en', 'dft_?(?:sel|cfg|ctrl|ctl|tm)', 'iddq[a-z]*', 'atpg[a-z]*'
    ]]
   ,['rst', [
      '(?:scan|test|tst|atpg|dft)_?[ap]?(?:rst|reset)_?[nb]?'
     ,'[ap]?(?:rst|reset)_?(?:[nb]_)?(?:scan|test|tst|dft)'
    ]]
   ,['clk', [
      '(?:scan|test|tst|atpg|edt|dft)_?(?:clk|ck|clock)s?', '(?:clk|ck|clock)_?(?:scan|test|tst|atpg|dft)'
     ,'shift_?capture_?(?:clk|clock)', 'test_sc[ab]?'
    ]]
   ,['se', [
      'scan_?(?:en|ena|enable|enb)', 'scan_?shift(?:_?en(?:a|able)?)?', 'shift_?en(?:able)?_?scan'
     ,'test_sei?', 'dft_?(?:se|shift)(?:_?en)?', 'scan_?se', 'se_?scan'
    ]]
   ,['data', [
      'test_s[io]', 'dft_?sd?[io]', 'edt_?channels?(?:_?(?:in|out))?', 'scan_?(?:di|do|si|so)'
     ,'scan_?chains?(?:_?(?:in|out))?', 'scan_?data_?(?:in|out)'
    ]]
   ,['etc', [
      'edt_?(?:update|bypass|low_?power|configuration|reset|lockup|single|mask)[a-z]*'
     ,'tessent[a-z]*', 'test_?points?', 'lock_?up_?(?:latch|cell|ff|reg)', 'misr[a-z]*', 'dft[a-z]*'
    ]]
  ].map( function ( q ) { return [q[0], words( q[1] )]; } );

  // names that have a second meaning
  var MAYBE = [
    ['jtag', ['tck', 'tms', 'tdi', 'tdo', 'update_?ir', 'tdr']]
   ,['se', ['se', 'shift_?en(?:a|able)?']]
   ,['data', ['scan_?(?:in|out)(?:put)?s?', 'scan_?data', 'scan_?d(?:in|out)']]
   ,['clk', ['shift_?(?:clk|ck|clock)']]
   ,['mode', ['tm', 'tmode', '(?:rst|reset|cg|icg|clk_?gate)_?bypass']]
   ,['etc', [
      '(?:wrck|wrstn|wsi|wso|select_?wir)', '(?:capture|shift|update)_?wr', 'scan[a-z]*', '[a-z]*scan'
     ,'occ', 'edt[a-z]*', 'test', 'tst', 'wbr', 'extest', 'intest'
    ]]
  ].map( function ( q ) { return [q[0], words( q[1] )]; } );

  // the word test, but a picture or a value to be processed
  var OTHER = words( ['test_?(?:pattern|pat|image|img|bar|data|vector|case|bench)s?'] );

  // names that say more when others of them stand beside them: how many it takes
  var FAMILY = [
    { k: 'jtag', re: words( ['tck', 'tms', 'tdi', 'tdo', 'n?trst_?n?'] ), n: 2 }
   ,{ k: 'etc', re: words( ['wrck', 'wrstn', 'wsi', 'wso', 'select_?wir', '(?:capture|shift|update)_?wr'] ), n: 3 }
   ,{ k: 'data', re: words( ['scan_?(?:in|out)(?:put)?s?', 'scan_?d(?:in|out)'] ), n: 2, with_: ['se', 'mode', 'clk'] }
  ];

  // modules and instances
  var SURE_BLOCK = [
    ['bist', ['[a-z]*bist(?!ab)[a-z]*', 'bisr[a-z]*', 'bira[a-z]*']]
   ,['bscan', ['bscan[a-z]*', 'boundary_?scan[a-z]*', 'dw_bc']]
   ,['occ', [
      'tessent_occ[a-z]*', 'opcg[a-z]*', 'on_?(?:chip|product)_?clock[a-z]*', 'snps_(?:clk_(?:mux|chain)|occ)'
     ,'occ_?(?:ctrl|ctl|control|controller|clk[a-z]*|clock[a-z]*|top)'
     ,'(?:scan|test|tst|dft)_?(?:clk|clock)_?(?:ctrl|ctl|control|controller|mux|gen|sel)'
    ]]
   ,['comp', [
      'tessent_edt[a-z]*', 'edt_?(?:top|ctrl|controller|decomp[a-z]*|comp[a-z]*|bypass[a-z]*|logic)', 'sccomp[a-z]*'
     ,'scan_?(?:de)?comp[a-z]*', '(?:de)?compressor_scan[a-z]*', 'opmisr[a-z]*', 'misr[a-z]*'
    ]]
   ,['tap', [
      '[a-z]*jtag(?!_?uart)[a-z]*', 'tap_?(?:ctrl|ctl|control|controller|fsm|top|main)', 'dw_tap[a-z]*'
     ,'tessent_(?:tap|sib|tdr|bap|scanmux)[a-z]*', 'test_?data_?reg(?:ister)?'
    ]]
   ,['wrap', ['wbr(?:_?cell)?', 'dw_wc', 'wrapper_?(?:cell|chain)s?']]
   ,['lock', ['lock_?up_?(?:latch|cell|ff|reg)[a-z]*', 'dft_?lock_?up[a-z]*']]
   ,['etc', [
      'tessent[a-z]*', 'test_?points?', '(?:test|tst)_?(?:ctrl|ctl|control|controller|logic|mux|glue|wrap|wrapper|mode)'
     ,'iddq[a-z]*', 'atpg[a-z]*'
    ]]
  ].map( function ( q ) { return [q[0], words( q[1] )]; } ).concat( [['etc', /^(?:[a-z]\d*_|inst_)?dft/]] );
  // behind another name, dft can also stand for a design that has it inside
  var MAYBE_BLOCK = [
    ['tap', ['tap', 'tdr', 'sib']], ['comp', ['edt', '(?:de)?compactor']], ['occ', ['occ']], ['wrap', ['wir', 'wby']]
   ,['etc', ['scan[a-z]*', '[a-z]*scan', 'dft[a-z]*', 'test', 'tst']]
  ].map( function ( q ) { return [q[0], words( q[1] )]; } );
  // is a BIST block the one that decides, or a part around the memory?
  var CORE = words( ['ctrl', 'ctl', 'control', 'controller', 'engine', 'fsm', 'march'] );
  var AROUND = words( ['wrap', 'wrapper', 'collar', 'interface', 'intf', 'itf', 'if', 'mux', 'shell', 'bypass'] );
  // pins of cells
  var PIN = {
    si: /^(SI|SD|SCD|TI|SDI|SIN|SCAN_?IN)$/i, se: /^(SE|SCE|TE|SEN|SCAN_?EN|SMC)$/i, so: /^(SO|SCAN_?OUT|SDO)$/i
   ,ck: /^(CK|CKN|CP|CPN|CLK|CLKN|CLK_N|C|CN|G|GN)$/i, en: /^(E|EN|ENA|CE|GATE|CG|ENB)$/i, sel: /^(S|S0|SA|SEL|SEL0|SELECT)$/i
  };
  var PINS = { si: 'data', so: 'data', se: 'se', ck: 'clk' };
  var PIN_NAME = { si: 'スキャン入力', so: 'スキャン出力', se: 'スキャンイネーブル', ck: 'テスト用クロック' };
  var CELL = { FF: 'スキャン FF', gate: 'クロックゲート', '': 'セル' };

  // the last words of a clock and of a reset, not of what switches them
  var BEAT = [
    ['clk', /(?:^|_)(?:[a-z]*clk|clock|ck)\d*(?:_(?!en|sel|gat|req|ack|mode|div|mux|stop|on(?:_|$)|off)[a-z\d]+)*$/]
   ,['rst', /(?:^|_)(?:[a-z]*rst|reset)_?[nb]?\d*(?:_(?!en|sel|req|ack|mode|mux|dis|byp)[a-z\d]+)*$/]
  ];

  function first( list, name ) {
    var hit = list.filter( function ( q ) { return q[1].test( name ); } )[0];
    return hit ? hit[0] : '';
  }

  var seen = {};

  /** What a name says: { k: kind, sure }, null for nothing */
  function name( text ) {
    var t;
    var k;
    if( !has( seen, text ) ) {
      t = plain( text );
      k = first( SURE, t );
      seen[text] = k ? { k: k, sure: true } : null;
      if( !k&&!OTHER.test( t ) ) {
        k = first( MAYBE, t );
        seen[text] = k ? { k: k, sure: false } : null;
      }
    }
    return seen[text];
  }

  /** The same for a module or an instance. A number behind _test at the end is
      a new name for a block of the normal operation that has got a scan chain. */
  function blockName( text ) {
    var t = plain( text ).replace( /_test_\d+$/, '' );
    var k = first( SURE_BLOCK, t );
    if( k ) {
      return { k: k==='bist'&&AROUND.test( t )&&!CORE.test( t ) ? 'coll' : k, sure: true, core: CORE.test( t ) };
    }
    k = OTHER.test( t ) ? '' : first( MAYBE_BLOCK, t );
    return k ? { k: k, sure: false, core: false } : null;
  }

  // ------------------------------------------------------------------------
  // constraints of all modes
  // ------------------------------------------------------------------------
  var NORMAL = /(^|[^a-z])(func|functional|mission|normal|run)([^a-z]|$)|通常/i;
  var TESTING = /scan|shift|capture|test|bist|atpg|jtag|dft|stuck|transition|at_?speed|iddq|スキャン|テスト/i;

  /** Does a set of constraints belong to the test? By the name of its mode, else
      by the value at a pin with a telling name. */
  function isTest( text, C ) {
    if( NORMAL.test( text ) ) {
      return false;
    }
    if( TESTING.test( text ) ) {
      return true;
    }
    return Object.keys( C.fix ).some( function ( k ) {
      var f = C.fix[k];
      var n = f.o.n ? name( f.o.n ) : null;
      var on = /_n$/.test( plain( f.o.n||'' ) ) ? /^(0|zero)$/ : /^(1|one)$/;
      return !!n&&n.sure&&on.test( f.v );
    } );
  }

  /** The constraints that a design knows: [{ n: names of the modes, test, C, set:
      number in the flow or -1 }]. read( set ): what the reader makes of a set */
  function modes( D, C, read ) {
    var F = D.flow;
    var out = [];
    var at = {};
    if( !F||!F.stages.length ) {
      return C ? [{ n: '', test: isTest( '', C ), C: C, set: -1 }] : [];
    }
    F.stages.forEach( function ( t ) {
      t.modes.forEach( function ( m ) {
        var T = m.sdc<0 ? null : read( m.sdc );
        var title = m.n||t.n;
        if( T&&!has( at, m.sdc ) ) {
          at[m.sdc] = out.length;
          out.push( { n: title, test: isTest( m.id+' '+m.n+( m.id ? '' : ' '+t.id+' '+t.n ), T ), C: T, set: m.sdc } );
        } else if( T&&out[at[m.sdc]].n.split( '、' ).indexOf( title )<0 ) {
          out[at[m.sdc]].n += '、'+title;
        }
      } );
    } );
    if( C&&!out.some( function ( m ) { return m.C===C; } ) ) {
      out.push( { n: '画面で読んだ SDC', test: isTest( '', C ), C: C, set: -1 } );
    }
    return out;
  }

  // ------------------------------------------------------------------------
  // conclusions
  // ------------------------------------------------------------------------
  /** Path of the design, without the testbench around it */
  function front( D ) {
    return D.uvm ? [D.tops[0][0]].concat( D.uvm.dut ) : [D.tops[0][0]];
  }

  /** info: { modes: result of modes(), rules: of the definition file, base:
      what the DFT insertion has added, hand: { add, no } what the user has
      decided in the page } */
  function Tests( M, info ) {
    this.M = M;
    this.D = M.D;
    this.info = info;
    this.top = front( M.D );
    this.list = [];    // blocks: { path, key, mid, up, kids: { index: number }, shut }
    this.at = {};      // path -> number
    this.sig = {};     // 'path|net' -> signal
    this.part = {};    // 'path|net' -> [{ lo, w, s: signal }]
    this.box = {};     // path -> circuit
    this.el = {};      // 'path#R2', 'path#C0' -> signal, for registers and logic
    this.side = {};    // 'path#C0' -> { net: 1 } inputs that only the test uses
    this.signals = [];
    this.hints = {};   // 'path|net' -> [reason]: less than a proof
    this.no = {};      // names that are no test, by decision
    this.lost = [];    // names of the definition file that the design does not have
    this.todo = [];
    this.wait = {};
    this.steps = 0;
    this.cut = false;
    this.nc = {};
    this.walk();
    this.decided();
    this.blocks();
    this.constraints();
    this.cells();
    this.nets();
    this.added();
    this.run();
    this.weigh();
    this.run();
    this.finish();
  }

  var P = Tests.prototype;

  P.walk = function () {
    var self = this;
    var M = this.M;
    var here = M.at( this.top );
    var i = 0;
    function add( path, mid, up ) {
      self.at[pkey( path )] = self.list.length;
      self.list.push( { path: path, key: pkey( path ), mid: mid, up: up, kids: {}, shut: false } );
      return self.list.length-1;
    }
    if( here ) {
      add( this.top, here.mid, -1 );
    }
    while( i<this.list.length&&this.list.length<WALK ) {
      ( function ( q, n ) {
        M.mod( q.mid ).insts.forEach( function ( inst, k ) {
          // assertions that are bound to the design only listen
          if( !inst.b&&!M.mod( inst.m ).u ) {
            q.kids[k] = add( q.path.concat( [inst.n] ), inst.m, n );
          }
        } );
      }( this.list[i], i ) );
      i += 1;
    }
    this.cut = i<this.list.length;
  };

  function widthOf( mod, net ) {
    var p;
    if( has( mod.sig, net ) ) {
      return mod.sig[net][0];
    }
    p = mod.ports.filter( function ( q ) { return q.n===net; } )[0];
    return p ? p.w : 1;
  }

  /** Everything at the nets of a module: { net: { w, from: [], to: [] } }, with
      { t: 'P' } for a port of the module itself, { t: 'I', i, p } for a port of
      a block, { t: 'A', n } for an assignment from or to another name,
      { t: 'R', i, how: 'd' | 'ck' | 'rs' } and { t: 'C', i }. lo, w: bits of
      the net, far: first of the bits at the other side */
  P.wires = function ( mid ) {
    var M = this.M;
    var mod = M.mod( mid );
    var out = {};
    function at( net ) {
      if( !has( out, net ) ) {
        out[net] = { w: widthOf( mod, net ), from: [], to: [] };
      }
      return out[net];
    }
    if( has( this.nc, mid ) ) {
      return this.nc[mid];
    }
    this.nc[mid] = out;
    mod.ports.forEach( function ( p ) {
      var e = { t: 'P', lo: 0, w: p.w };
      if( p['if']||p.k ) {
        return;
      }
      if( p.d!=='o' ) {
        at( p.n ).from.push( e );
      }
      if( p.d!=='i' ) {
        at( p.n ).to.push( e );
      }
    } );
    mod.insts.forEach( function ( inst, i ) {
      M.mod( inst.m ).ports.forEach( function ( p ) {
        ( inst.c[p.n]&&inst.c[p.n].p||[] ).forEach( function ( s ) {
          var e = { t: 'I', i: i, p: p.n, lo: s[3], w: s.length>4 ? s[4] : s[1], far: s[0], fw: s[1] };
          if( p.d!=='i' ) {
            at( s[2] ).from.push( e );
          }
          if( p.d!=='o' ) {
            at( s[2] ).to.push( e );
          }
        } );
      } );
    } );
    mod.alias.forEach( function ( a ) {
      at( a[0] ).from.push( { t: 'A', n: a[3], lo: a[1], w: a[2], far: a[4], fw: a[2] } );
      at( a[3] ).to.push( { t: 'A', n: a[0], lo: a[4], w: a[2], far: a[1], fw: a[2] } );
    } );
    mod.regs.forEach( function ( r, i ) {
      var own = r.out.map( function ( o ) { return o[0]; } );
      r.out.forEach( function ( o ) { at( o[0] ).from.push( { t: 'R', i: i, lo: o[1], w: o[2] } ); } );
      r['in'].forEach( function ( o ) {
        at( o[0] ).to.push( { t: 'R', i: i, how: own.indexOf( o[0] )<0 ? 'd' : 'own', lo: o[1], w: o[2] } );
      } );
      at( r.ck[0] ).to.push( { t: 'R', i: i, how: 'ck', lo: r.ck[1], w: r.ck[2] } );
      if( r.rs ) {
        at( r.rs[0] ).to.push( { t: 'R', i: i, how: 'rs', lo: r.rs[1], w: r.rs[2] } );
      }
    } );
    mod.comb.forEach( function ( c, i ) {
      c.out.forEach( function ( o ) { at( o[0] ).from.push( { t: 'C', i: i, lo: o[1], w: o[2] } ); } );
      c['in'].forEach( function ( o ) { at( o[0] ).to.push( { t: 'C', i: i, lo: o[1], w: o[2] } ); } );
    } );
    return out;
  };

  P.inst = function ( i ) {
    var q = this.list[i];
    var name_ = q.path[q.path.length-1];
    return this.M.mod( this.list[q.up].mid ).insts.filter( function ( k ) { return k.n===name_; } )[0];
  };

  P.modOf = function ( i ) {
    return this.M.mod( this.list[i].mid );
  };

  function id( q, net ) {
    return q.key+'|'+net;
  }

  /** The signal of a net, null when it is none of the test. */
  P.of = function ( i, net ) {
    var s = this.sig[id( this.list[i], net )];
    while( s&&s.into ) {
      s = s.into;
    }
    return s||null;
  };

  /** The signal of some bits of a net, null unless all of them have one */
  P.ofBits = function ( i, net, lo, w ) {
    var all = this.of( i, net );
    var parts = all ? [] : this.part[id( this.list[i], net )]||[];
    var end = lo;
    var one = null;
    if( !parts.length ) {
      return all;
    }
    parts.slice().sort( function ( a, b ) { return a.lo-b.lo; } ).forEach( function ( q ) {
      if( q.lo<=end&&q.lo+q.w>end ) {
        end = q.lo+q.w;
        one = one||q.s;
      }
    } );
    while( one&&one.into ) {
      one = one.into;
    }
    return end>=lo+w ? one : null;
  };

  /** A new signal. why: reason, see reason() */
  P.make = function ( k, why, sure ) {
    var s = { k: k, sure: sure!==false, why: why ? [why] : [], names: [], bits: [], into: null };
    this.signals.push( s );
    return s;
  };

  /** w: 'def' definition file, 'hand' decision in the page, 'sdc', 'name', 'lib',
      'made' of other test signals, 'ends' at test circuits only, 'out' of a test
      circuit, 'new' not there before the insertion. at: { set, f, a } a line of
      the SDC; box: the block whose names the text uses */
  function reason( w, text, at, box ) {
    return { w: w, t: text, at: at||null, box: box===undefined ? -1 : box };
  }

  function add( s, why ) {
    // one of these is enough
    var once = !!why&&( why.w==='new'||why.w==='ends' );
    var fresh = !!why&&s.why.length<REASONS&&!s.why.some( function ( q ) { return q.t===why.t||( once&&q.w===why.w ); } );
    if( fresh ) {
      s.why.push( why );
    }
  }

  /** The bits [lo, lo+w) of what is at one side of e, seen from its other side:
      [first bit, number], null for none */
  function meet( e, lo, w ) {
    var a = Math.max( lo, e.lo );
    var b = Math.min( lo+w, e.lo+e.w );
    if( a>=b ) {
      return null;
    }
    // sides of different width only correspond as a whole
    if( e.w!==e.fw ) {
      return a===e.lo&&b===e.lo+e.w ? [e.far, e.fw] : null;
    }
    return [e.far+a-e.lo, b-a];
  }

  /** The same wire under other names, [[number of a block, net, first bit,
      number of bits], ...]: from the place where it is driven to all its loads.
      The name of a load says nothing about the wire, so the way back ends at an
      input of the block. */
  P.along = function ( i, net, lo, w ) {
    var self = this;
    var q = this.list[i];
    var at = this.wires( q.mid )[net];
    var out = [];
    function go( to, name_, bits ) {
      if( bits ) {
        out.push( [to, name_, bits[0], bits[1]] );
      }
    }
    if( !at ) {
      return out;
    }
    at.to.forEach( function ( e ) {
      var inner = !q.shut&&has( q.kids, e.i );
      if( e.t==='P'&&i>0 ) {
        ( self.inst( i ).c[net]&&self.inst( i ).c[net].p||[] ).forEach( function ( s ) {
          go( q.up, s[2], meet( { lo: s[0], w: s[1], far: s[3], fw: s.length>4 ? s[4] : s[1] }, lo, w ) );
        } );
      } else if( e.t==='A'&&!q.shut ) {
        go( i, e.n, meet( e, lo, w ) );
      } else if( e.t==='I'&&inner ) {
        go( q.kids[e.i], e.p, meet( e, lo, w ) );
      }
    } );
    ( q.shut ? [] : at.from ).forEach( function ( e ) {
      if( e.t==='I'&&has( q.kids, e.i ) ) {
        go( q.kids[e.i], e.p, meet( e, lo, w ) );
      }
    } );
    return out;
  };

  /** Width of a net */
  P.wide = function ( i, net ) {
    var at = this.wires( this.list[i].mid )[net];
    return at ? at.w : widthOf( this.modOf( i ), net );
  };

  /** Bits of a wire belong to the test, with all their names. Without bits it is
      the whole wire. */
  P.give = function ( i, net, s, lo, w ) {
    var todo = [[i, net, lo||0, w===undefined ? this.wide( i, net ) : w]];
    var cur;
    while( todo.length ) {
      cur = todo.pop();
      if( this.take( cur[0], cur[1], cur[2], cur[3], s ) ) {
        this.ask( 'net', cur[0], cur[1] );
        todo = todo.concat( this.along( cur[0], cur[1], cur[2], cur[3] ) );
      }
    }
  };

  /** Note it for one name. false when nothing is new. */
  P.take = function ( i, net, lo, w, s ) {
    var k = id( this.list[i], net );
    var all = this.wide( i, net );
    var old = this.of( i, net );
    var parts;
    var end = 0;
    if( this.no[k]||old===s ) {
      return false;
    }
    if( lo<=0&&lo+w>=all ) {
      if( old ) {
        // seen before from the inside of a block
        old.into = s;
        old.why.forEach( function ( q ) { add( s, q ); } );
        s.names = s.names.concat( old.names );
        s.sure = s.sure||old.sure;
        return false;
      }
      this.sig[k] = s;
      s.names.push( [i, net] );
      return true;
    }
    if( old||this.ofBits( i, net, lo, w ) ) {
      return false;
    }
    parts = this.part[k] = this.part[k]||[];
    parts.push( { lo: lo, w: w, s: s } );
    s.bits.push( [i, net, lo, w] );
    // together they can make up the whole
    parts.slice().sort( function ( a, b ) { return a.lo-b.lo; } ).forEach( function ( q ) {
      end = q.lo<=end ? Math.max( end, q.lo+q.w ) : end;
    } );
    if( end>=all ) {
      this.whole( i, net, parts );
    }
    return true;
  };

  /** All bits of a net are of the test, one part after the other. */
  P.whole = function ( i, net, parts ) {
    var list = parts.map( function ( q ) { return q.s; } ).filter( uniq );
    this.give( i, net, list.length===1 ? list[0] : this.make( this.kindOf( net, list ), reason( 'made', 'すべてのビットがテスト用の信号' ), true ) );
  };

  /** Look at a net later: around it, or where it ends. */
  P.ask = function ( what, i, net ) {
    var k = what+'|'+i+'|'+net;
    if( !this.wait[k] ) {
      this.wait[k] = 1;
      this.todo.push( [what, i, net] );
    }
  };

  /** A reason why a net belongs to the test. One that is not enough is kept. */
  P.say = function ( i, net, k, why, sure ) {
    var s = this.of( i, net );
    var key = id( this.list[i], net );
    if( this.no[key] ) {
      return;
    }
    if( s ) {
      add( s, why );
      s.sure = s.sure||sure;
    } else if( sure ) {
      this.give( i, net, this.make( k, why, true ) );
    } else {
      this.hints[key] = this.hints[key]||{ i: i, net: net, k: k, why: [] };
      add( this.hints[key], why );
    }
  };

  // ---- what has been decided ----
  /** Test for a name that may contain * and ?. A bus index is no set of letters. */
  function like( text ) {
    return RT.glob( text.replace( /\[(\d+)\]/g, '\\[$1\\]' ) );
  }

  /** Name of a block below the top, '' for the top */
  P.rel = function ( i ) {
    return RC.clean( this.list[i].path.slice( this.top.length ).join( '/' ) );
  };

  /** Name of a block as seen from another one that it lies in, else its full name */
  P.below = function ( i, from ) {
    var a = this.list[i].path;
    var b = this.list[from].path;
    var in_ = b.every( function ( n, k ) { return a[k]===n; } );
    return in_ ? RC.clean( a.slice( b.length ).join( '/' ) ) : this.rel( i )||a[a.length-1];
  };

  /** Does a name of the definition file mean this block or this signal? With a /
      it is a path below the top, without one a module, or a signal anywhere. */
  P.meant = function ( text, i, net ) {
    var rel = this.rel( i );
    var path = text.indexOf( '/' )>=0;
    var own = net===undefined ? '' : RC.clean( net );
    var full = net===undefined ? rel : ( rel ? rel+'/' : '' )+own;
    if( path ) {
      return like( text.replace( /^\//, '' ) ).test( full );
    }
    return like( text ).test( net===undefined ? this.modOf( i ).name : own );
  };

  /** 'scan_in[3:2]' -> { n: 'scan_in', lo: 2, w: 2 }, all bits without a range */
  function someBits( text ) {
    var q = /^(.*[^\]])\[(\d+|\*)(?::(\d+))?\]$/.exec( text );
    var a = q&&q[2]!=='*' ? Number( q[2] ) : 0;
    var b = q&&q[3] ? Number( q[3] ) : a;
    return { n: q ? q[1] : text, lo: Math.min( a, b ), w: q&&q[2]!=='*' ? Math.abs( a-b )+1 : 0 };
  }

  /** Nets of a module that have a name of their own */
  P.netsOf = function ( i ) {
    var mod = this.modOf( i );
    return Object.keys( mod.sig ).concat( mod.ports.map( function ( p ) { return p.n; } ) ).filter( uniq );
  };

  P.decided = function () {
    var self = this;
    var hand = this.info.hand||{ add: [], no: [] };
    var rules = [];
    function each( fn ) {
      self.list.forEach( function ( q, i ) { fn( i ); } );
    }
    /** Test for blocks and signals. It counts what it finds. */
    function fits( r, text ) {
      return function ( i, net ) {
        var here = !r.m||r.m.some( function ( t ) { return like( t ).test( self.modOf( i ).name ); } );
        // with a module it is about signals in it, not about blocks
        var hit = here&&!( r.m&&net===undefined )&&self.meant( text, i, net );
        r.hits += hit ? 1 : 0;
        return hit;
      };
    }
    function where( r ) {
      return reason( 'def', r.by ? 'DFT の設定 '+r.at+': '+r.by : '定義ファイル '+r.at+( r.note ? ': '+r.note : '' ) );
    }
    /** Signals of a rule. Some bits of a bus are only asked for when there is
        no signal with the whole name. */
    function signal( r ) {
      var q = someBits( r.n );
      /** Calls fn( block, net ) for the signals with this name. */
      function found( text, fn ) {
        var hit = fits( r, text );
        each( function ( i ) {
          self.netsOf( i ).filter( function ( net ) { return hit( i, net ); } ).forEach( function ( net ) {
            fn( i, net, r.k||( name( net )||{ k: 'etc' } ).k );
          } );
        } );
      }
      found( r.n, function ( i, net, k ) { self.say( i, net, k, where( r ), !r.q ); } );
      if( r.hits||q.n===r.n ) {
        return;
      }
      found( q.n, function ( i, net, k ) {
        var all = !q.w||q.w>=self.wide( i, net )||!!r.q;
        if( all ) {
          self.say( i, net, k, where( r ), !r.q );
        } else if( !self.no[id( self.list[i], net )] ) {
          self.give( i, net, self.make( k, where( r ), true ), q.lo, q.w );
        }
      } );
    }
    // one name at a time
    ( this.info.rules||[] ).forEach( function ( r ) {
      r.n.forEach( function ( text ) { rules.push( Object.assign( {}, r, { n: text, hits: 0 } ) ); } );
    } );
    // first what is no test, because everything else asks for it
    hand.no.forEach( function ( h ) {
      each( function ( i ) {
        var here = h.m ? self.modOf( i ).name===h.m : self.list[i].key===h.p;
        if( here ) {
          self.no[h.n ? id( self.list[i], h.n ) : self.list[i].key] = 1;
        }
      } );
    } );
    rules.filter( function ( r ) { return r.w==='no'; } ).forEach( function ( r ) {
      var hit = fits( r, r.n );
      each( function ( i ) {
        if( hit( i ) ) {
          self.no[self.list[i].key] = 1;
        }
        self.netsOf( i ).forEach( function ( n ) {
          if( hit( i, n ) ) {
            self.no[id( self.list[i], n )] = 1;
          }
        } );
      } );
    } );
    this.spread();
    rules.filter( function ( r ) { return r.w==='box'; } ).forEach( function ( r ) {
      var hit = fits( r, r.n );
      each( function ( i ) {
        if( hit( i ) ) {
          self.setBlock( i, r.k||( blockName( self.modOf( i ).name )||{ k: 'etc' } ).k, where( r ), true );
        }
      } );
    } );
    hand.add.filter( function ( h ) { return !h.n; } ).forEach( function ( h ) {
      each( function ( i ) {
        if( h.m ? self.modOf( i ).name===h.m : self.list[i].key===h.p ) {
          self.setBlock( i, h.k||'etc', reason( 'hand', '画面で指定' ), true );
        }
      } );
    } );
    rules.filter( function ( r ) { return r.w==='sig'; } ).forEach( signal );
    hand.add.filter( function ( h ) { return !!h.n; } ).forEach( function ( h ) {
      each( function ( i ) {
        if( h.m ? self.modOf( i ).name===h.m : self.list[i].key===h.p ) {
          self.say( i, h.n, h.k||( name( h.n )||{ k: 'etc' } ).k, reason( 'hand', '画面で指定' ), true );
        }
      } );
    } );
    this.lost = rules.filter( function ( r ) { return !r.hits; } ).map( function ( r ) { return { n: r.n, m: r.m||[], at: r.at }; } );
  };

  /** A wire that is no test is none under its other names. */
  P.spread = function () {
    var self = this;
    var todo = [];
    this.list.forEach( function ( q, i ) {
      self.netsOf( i ).forEach( function ( n ) {
        if( self.no[id( q, n )] ) {
          todo.push( [i, n] );
        }
      } );
    } );
    if( !Object.keys( this.no ).length ) {
      return;
    }
    while( todo.length ) {
      this.names( todo.pop(), function ( i, n ) {
        if( !self.no[id( self.list[i], n )] ) {
          self.no[id( self.list[i], n )] = 1;
          todo.push( [i, n] );
        }
      } );
    }
  };

  /** Calls fn( block, net ) for the other names of a whole wire. */
  P.names = function ( q, fn ) {
    var self = this;
    this.along( q[0], q[1], 0, this.wide( q[0], q[1] ) ).forEach( function ( r ) {
      if( r[2]===0&&r[3]>=self.wide( r[0], r[1] ) ) {
        fn( r[0], r[1] );
      }
    } );
  };

  // ---- circuits ----
  /** Inputs, outputs, clocks and resets of a module, by their names */
  P.portsOf = function ( mid ) {
    var mod = this.M.mod( mid );
    var out = { 'in': [], out: [], ck: [], all: 0, test: 0 };
    mod.ports.forEach( function ( p ) {
      var beat = mod.clk.indexOf( p.n )>=0||mod.rst.indexOf( p.n )>=0;
      if( p['if']||p.k ) {
        return;
      }
      if( beat ) {
        out.ck.push( p );
        return;
      }
      out[p.d==='o' ? 'out' : 'in'].push( p );
    } );
    return out;
  };

  /** Do data of the normal operation pass a module on their way to an output?
      wide: only to an output of several bits. The controller of a BIST looks at
      the data of a memory, too, but only tells whether they are right. */
  P.passes = function ( mid, wide ) {
    var mod = this.M.mod( mid );
    var ports = this.portsOf( mid );
    var next = {};
    var seen_ = {};
    var todo;
    function free( p ) {
      return !name( p.n );
    }
    function at( ep ) {
      return ep.t+'|'+( ep.t==='P' ? ep.p : ep.i );
    }
    var ins = ports['in'].filter( free );
    var outs = ports.out.filter( function ( p ) { return free( p )&&( p.w>1||!wide ); } );
    if( ins.length<( wide ? 2 : 1 )||!outs.length ) {
      return false;
    }
    if( mod.unk ) {
      return true;
    }
    this.M.conn( mid ).E.forEach( function ( e ) {
      if( !e.d.ck&&!e.d.rs ) {
        ( next[at( e.s )] = next[at( e.s )]||[] ).push( at( e.d ) );
      }
    } );
    todo = ins.map( function ( p ) { return 'P|'+p.n; } );
    while( todo.length ) {
      ( next[todo.pop()]||[] ).forEach( function ( k ) {
        if( !seen_[k] ) {
          seen_[k] = 1;
          todo.push( k );
        }
      } );
    }
    return outs.some( function ( p ) { return has( seen_, 'P|'+p.n ); } );
  };

  /** A block is a circuit of the test. thru: signals of the normal operation
      pass through it, although its kind does not tell */
  P.setBlock = function ( i, k, why, sure, thru ) {
    var self = this;
    var q = this.list[i];
    var b = this.box[q.key];
    var mod = this.modOf( i );
    if( this.no[q.key]||i===0 ) {
      return;
    }
    if( b ) {
      add( b, why );
      return;
    }
    b = { i: i, k: k, sure: sure!==false, why: [why], g: BLOCK[k].g, thru: !!thru||!!BLOCK[k].thru };
    this.box[q.key] = b;
    if( b.thru ) {
      return;
    }
    this.shut( i );
    mod.ports.forEach( function ( p ) {
      var c = self.inst( i ).c[p.n];
      var wired = !!c&&!!c.p&&!p['if']&&!p.k;
      var said = name( p.n );
      if( !wired ) {
        return;
      }
      if( p.d!=='i'&&!self.of( i, p.n ) ) {
        self.give( i, p.n, self.make( said ? said.k : first( BEAT, plain( p.n ) )||GIVES[k]||'etc', reason( 'out', 'テスト回路 '+self.rel( i )+' の出力' ), true ) );
      }
      if( p.d!=='o' ) {
        c.p.forEach( function ( s ) { self.ask( 'ends', q.up, s[2] ); } );
      }
    } );
  };

  /** Nobody needs to look into a circuit that is there for the test only. */
  P.shut = function ( i ) {
    var self = this;
    var q = this.list[i];
    q.shut = true;
    Object.keys( q.kids ).forEach( function ( k ) { self.shut( q.kids[k] ); } );
  };

  P.blocks = function () {
    var self = this;
    var memo = {};
    this.list.forEach( function ( q, i ) {
      var mod = self.modOf( i );
      var own = q.path[q.path.length-1];
      var a;
      var b;
      var k;
      if( q.shut||i===0 ) {
        return;
      }
      if( !has( memo, mod.name ) ) {
        memo[mod.name] = blockName( mod.name );
      }
      a = memo[mod.name];
      b = blockName( own );
      a = a&&( a.sure||!b||!b.sure ) ? Object.assign( { t: mod.name }, a ) : ( b ? Object.assign( { t: own }, b ) : null );
      if( !a ) {
        return;
      }
      if( !a.sure ) {
        q.hint = a;
        return;
      }
      k = a.k==='bist'&&!a.core&&self.passes( q.mid, true ) ? 'coll' : a.k;
      self.setBlock( i, k, reason( 'name', ( a.t===own&&a.t!==mod.name ? 'インスタンス名 ' : 'モジュール名 ' )+a.t ), true, k==='etc'&&self.passes( q.mid, false ) );
    } );
  };

  // ---- constraints ----
  P.constraints = function () {
    var self = this;
    var all = this.info.modes||[];
    var normal = all.filter( function ( m ) { return !m.test; } );
    var test = all.filter( function ( m ) { return m.test; } );
    var facts = {};
    function fact( o ) {
      // the pin of a cell that only the netlist has is no wire of the figure
      var wire = !!o.p&&!!o.n&&o.t!=='clock'&&!o.as;
      var k = wire ? pkey( o.p )+'|'+o.n+( o.b ? '|'+o.b.lo+','+o.b.w : '' ) : '';
      if( !wire||self.at[pkey( o.p )]===undefined ) {
        return null;
      }
      facts[k] = facts[k]||{ o: o, i: self.at[pkey( o.p )], fix: [], clk: [], io: [] };
      return facts[k];
    }
    function line( m, id_ ) {
      var st = m.C.stmts[id_];
      return { set: m.set, f: st.f, a: st.a, st: st.id };
    }
    all.forEach( function ( m ) {
      Object.keys( m.C.fix ).forEach( function ( k ) {
        var q = fact( m.C.fix[k].o );
        if( q ) {
          q.fix.push( { m: m, v: m.C.fix[k].v, at: line( m, m.C.fix[k].st ) } );
        }
      } );
      Object.keys( m.C.clocks ).forEach( function ( n ) {
        m.C.clocks[n].src.forEach( function ( o ) {
          var q = fact( o );
          if( q ) {
            q.clk.push( { m: m, n: n, at: line( m, m.C.clocks[n].st ) } );
          }
        } );
      } );
      Object.keys( m.C.io ).forEach( function ( k ) {
        var p = k.split( '|' );
        m.C.io[k].slice( 0, 1 ).forEach( function ( r ) {
          var q = p[0]==='port' ? fact( { t: 'port', p: p[1].split( '/' ), n: p[2], b: r.b } ) : null;
          if( q ) {
            q.io.push( { m: m, at: line( m, r.st ) } );
          }
        } );
      } );
    } );
    function inTest( e ) {
      return e.m.test;
    }
    function inNormal( e ) {
      return !e.m.test;
    }
    /** Names of modes, set apart from the Japanese after them by a space if they
        end with a Latin letter */
    function called( list ) {
      var text = list.map( function ( m ) { return m.n; } ).join( '、' ).split( '、' ).filter( uniq ).join( '、' );
      return text+( /[!-~]$/.test( text ) ? ' ' : '' );
    }
    /** The same within a sentence */
    function apart( text ) {
      return ( /^[!-~]/.test( text ) ? ' ' : '' )+text;
    }
    /** 'スキャンシフトでは 1、通常動作では 0' */
    function held( list ) {
      return list.map( function ( e ) { return e.v; } ).filter( uniq ).map( function ( v ) {
        return called( list.filter( function ( e ) { return e.v===v; } ).map( function ( e ) { return e.m; } ) )+'では '+v;
      } ).join( '、' );
    }
    Object.keys( facts ).forEach( function ( k ) {
      var q = facts[k];
      var port = q.i===0;
      var fixed = q.fix.filter( inNormal );
      var values = fixed.map( function ( e ) { return e.v; } ).filter( uniq );
      var alike = q.fix.every( function ( e ) { return e.v===q.fix[0].v; } );
      var used = q.clk.concat( q.io ).some( inNormal );
      var both = normal.length>0&&test.length>0;
      // what only the normal operation, or only the test says about it
      var still = both&&values.length===1&&!used;
      var fixes = both&&q.fix.length>0&&!fixed.length;
      var beats = both&&q.clk.length>0&&q.clk.every( inTest )&&!q.io.some( inNormal );
      var waits = both&&q.io.length>0&&q.io.every( inTest );
      var moved;
      var other;
      if( still ) {
        moved = test.filter( function ( m ) { return !q.fix.some( function ( e ) { return e.m===m&&e.v===values[0]; } ); } );
        other = q.fix.filter( function ( e ) { return inTest( e )&&e.v!==values[0]; } );
        if( moved.length ) {
          self.tell( q, 'mode', reason( 'sdc', 'SDC: '+held( fixed )+' に固定、'+( other.length ? held( other )+' に固定' : called( moved )+'では固定しない' ), fixed[0].at ), port );
          return;
        }
      }
      if( q.fix.length&&!alike ) {
        self.tell( q, 'mode', reason( 'sdc', 'SDC: '+held( q.fix )+' に固定'+( fixes ? ' (通常動作では固定しない)' : '' ), q.fix[0].at ), false );
      } else if( fixes ) {
        self.tell( q, 'mode', reason( 'sdc', 'SDC: '+called( q.fix.map( function ( e ) { return e.m; } ) )+'でだけ '+q.fix[0].v+' に固定', q.fix[0].at ), false );
      } else if( q.fix.length ) {
        self.tell( q, 'mode', reason( 'sdc', 'SDC: '+q.fix[0].v+' に固定 (set_case_analysis)', q.fix[0].at ), false );
      }
      if( beats ) {
        self.tell( q, 'clk', reason( 'sdc', 'SDC: クロック '+q.clk[0].n+' は'+apart( called( q.clk.map( function ( e ) { return e.m; } ) ) )+'にだけある', q.clk[0].at ), port );
      } else if( waits ) {
        self.tell( q, 'data', reason( 'sdc', 'SDC: 入出力の遅延が'+apart( called( q.io.map( function ( e ) { return e.m; } ) ) )+'にだけある', q.io[0].at ), false );
      }
    } );
  };

  /** What the constraints say about a port or a pin, or about some of its bits.
      The name of the signal tells more about its kind. */
  P.tell = function ( q, k, why, sure ) {
    var n = q.o.n;
    var said = name( n );
    var bits = q.o.b&&q.o.b.w<this.wide( q.i, n ) ? q.o.b : null;
    if( !bits ) {
      this.say( q.i, n, said ? said.k : k, why, sure||( !!said&&said.sure ) );
      return;
    }
    if( !sure ) {
      return;
    }
    // some bits of a bus
    this.give( q.i, n, this.make( said ? said.k : k, why, true ), bits.lo, bits.w );
  };

  // ---- pins of cells ----
  /** Test pins of a library cell or a cell without source: { what: 'FF', 'gate'
      or '', pins: { pin: 'si' | 'se' | 'so' | 'ck' } }, from its library, else
      from pins that belong together */
  function testPins( mod, lib ) {
    var out = {};
    var names = {};
    var what;
    var cell;
    var flop;
    var gate;
    mod.ports.forEach( function ( p ) {
      if( p.tp ) {
        out[p.n] = p.tp;
      }
      Object.keys( PIN ).forEach( function ( k ) {
        if( PIN[k].test( p.n ) ) {
          names[k] = names[k]||p.n;
        }
      } );
    } );
    // the model of a cell is a module with little in it
    cell = !!mod.unk||lib||( !mod.insts.length&&mod.ports.length<=9&&mod.regs.length+mod.comb.length<=4 );
    what = names.si ? 'FF' : ( names.en ? 'gate' : '' );
    if( Object.keys( out ).length||!cell ) {
      return { what: what, pins: out };
    }
    // a scan flip-flop has both pins of the scan, and a clock
    flop = !!names.se&&!!names.si&&!!names.ck;
    gate = !!names.se&&!!names.ck&&!!names.en;
    if( flop ) {
      out[names.se] = 'se';
      out[names.si] = 'si';
      if( names.so ) {
        out[names.so] = 'so';
      }
    } else if( gate ) {
      out[names.se] = 'se';
    }
    return { what: what, pins: out };
  }

  P.cells = function () {
    var self = this;
    var F = this.D.flow;
    var memo = {};
    this.pins = {};   // module -> its test pins
    this.list.forEach( function ( q, i ) {
      var mod = self.modOf( i );
      var pins;
      if( q.shut||i===0 ) {
        return;
      }
      if( !has( memo, q.mid ) ) {
        memo[q.mid] = testPins( mod, !!F&&!!F.lib&&has( F.lib, mod.name ) );
      }
      pins = memo[q.mid].pins;
      Object.keys( pins ).forEach( function ( p ) {
        self.pins[mod.name] = pins;
        self.say( i, p, PINS[pins[p]], reason( 'lib', CELL[memo[q.mid].what]+' '+mod.name+' の'+PIN_NAME[pins[p]]+'ピン '+p ), true );
      } );
      if( Object.keys( pins ).some( function ( p ) { return pins[p]==='si'; } ) ) {
        self.setBlock( i, 'sff', reason( 'lib', 'スキャン用のピンを持つ FF '+mod.name ), true );
      }
    } );
  };

  // ---- names of nets ----
  P.nets = function () {
    var self = this;
    var memo = {};
    /** Names of a module that say something: [[net, kind, sure, input]] */
    function telling( i ) {
      var mod = self.modOf( i );
      var all = self.netsOf( i );
      var said = {};
      var kinds = {};
      var out = [];
      all.forEach( function ( n ) {
        said[n] = name( n );
        if( said[n]&&said[n].sure ) {
          kinds[said[n].k] = 1;
        }
      } );
      FAMILY.forEach( function ( f ) {
        var hits = all.filter( function ( n ) { return f.re.test( plain( n ) ); } );
        var kinds_ = hits.map( function ( n ) { return f.re.exec( plain( n ) )[0]; } ).filter( uniq ).length;
        var enough = kinds_>=f.n||( kinds_>0&&( f.with_||[] ).some( function ( k ) { return kinds[k]; } ) );
        hits.forEach( function ( n ) {
          said[n] = said[n]&&said[n].sure ? said[n] : { k: f.k, sure: enough };
        } );
      } );
      all.forEach( function ( n ) {
        var p;
        if( said[n] ) {
          p = mod.ports.filter( function ( q ) { return q.n===n; } )[0];
          out.push( [n, said[n].k, said[n].sure, !!p&&p.d!=='o'] );
        }
      } );
      return out;
    }
    this.list.forEach( function ( q, i ) {
      if( q.shut ) {
        return;
      }
      if( !has( memo, q.mid ) ) {
        memo[q.mid] = telling( i );
      }
      memo[q.mid].forEach( function ( t ) {
        // a doubtful name at an input says less than the wire in front of it
        var skip = !t[2]&&t[3]&&i>0;
        if( !skip ) {
          self.say( i, t[0], t[1], reason( 'name', '信号名 '+t[0] ), t[2] );
        }
      } );
    } );
  };

  // ---- the RTL before the insertion ----
  /** Ports and blocks that were not there before belong to the test. A signal
      can also be an old one that has got another name on its way to a new
      block: that is no proof. */
  P.added = function () {
    var self = this;
    var base = this.info.base;
    var before = 'DFT 挿入前の RTL には無い';
    if( !base ) {
      return;
    }
    this.list.forEach( function ( q, i ) {
      var rec = q.shut ? null : base.mods[q.mid];
      if( !rec ) {
        return;
      }
      ( rec.p||[] ).forEach( function ( n ) {
        self.say( i, n, ( name( n )||{ k: 'etc' } ).k, reason( 'new', before ), true );
      } );
      ( rec.s||[] ).forEach( function ( n ) {
        self.say( i, n, ( name( n )||{ k: 'etc' } ).k, reason( 'new', before ), false );
      } );
      self.modOf( i ).insts.forEach( function ( inst, k ) {
        var c = q.kids[k];
        var fresh = c!==undefined&&( rec.i||[] ).indexOf( inst.n )>=0;
        var said;
        if( fresh ) {
          said = blockName( self.modOf( c ).name )||blockName( inst.n )||{ k: 'etc' };
          self.setBlock( c, said.k, reason( 'new', before ), true, self.passes( self.list[c].mid, false ) );
        }
      } );
    } );
  };

  // ------------------------------------------------------------------------
  // what follows from it
  // ------------------------------------------------------------------------
  P.run = function () {
    var q;
    while( this.todo.length ) {
      q = this.todo.pop();
      this.wait[q[0]+'|'+q[1]+'|'+q[2]] = 0;
      this.steps += 1;
      if( this.steps>STEPS ) {
        this.cut = true;
        this.todo = [];
        return;
      }
      if( q[0]==='net' ) {
        this.around( q[1], q[2] );
      } else {
        this.ends( q[1], q[2] );
      }
    }
  };

  /** A net has become one of the test: look at both of its ends. */
  P.around = function ( i, net ) {
    var self = this;
    var q = this.list[i];
    var at = this.wires( q.mid )[net];
    var kids = {};
    if( !at ) {
      return;
    }
    if( i>0&&!q.shut ) {
      this.asBlock( i );
    }
    ( q.shut ? [] : at.to ).forEach( function ( e ) {
      var kid = e.t==='I'&&has( q.kids, e.i )&&!kids[e.i];
      if( e.t==='C' ) {
        self.logic( i, e.i );
      } else if( e.t==='R' ) {
        self.reg( i, e.i );
      } else if( kid ) {
        kids[e.i] = 1;
        self.asBlock( q.kids[e.i] );
      }
    } );
    at.from.forEach( function ( e ) {
      if( e.t==='P' ) {
        if( i>0 ) {
          ( self.inst( i ).c[net]&&self.inst( i ).c[net].p||[] ).forEach( function ( s ) { self.ask( 'ends', q.up, s[2] ); } );
        }
      } else if( !q.shut ) {
        if( e.t==='C' ) {
          self.logicBack( i, e.i );
        } else if( e.t==='R' ) {
          self.regBack( i, e.i );
        } else if( e.t==='A' ) {
          self.ask( 'ends', i, e.n );
        } else if( has( q.kids, e.i ) ) {
          self.ask( 'ends', q.kids[e.i], e.p );
        }
      }
    } );
  };

  function first3( names ) {
    var all = names.map( RC.clean ).filter( uniq );
    return all.slice( 0, 3 ).join( ', ' )+( all.length>3 ? ' ほか '+( all.length-3 ) : '' );
  }

  /** The kind that most of these signals have */
  function mostly( list ) {
    var n = {};
    list.forEach( function ( s ) { n[s.k] = ( n[s.k]||0 )+1; } );
    return Object.keys( n ).sort( function ( a, b ) { return n[b]-n[a]; } )[0]||'etc';
  }

  P.kindOf = function ( net, list ) {
    var said = name( net );
    var beat = said&&said.sure ? '' : first( BEAT, plain( net ) );
    return beat||( said ? said.k : mostly( list.filter( Boolean ) ) );
  };

  /** Inputs of logic, without what it makes itself: [[net, signal], ...] */
  P.inputs = function ( i, list, own ) {
    var self = this;
    return list.filter( function ( o ) { return own.indexOf( o[0] )<0; } ).map( function ( o ) { return [o[0], self.ofBits( i, o[0], o[1], o[2] )]; } );
  };

  function namesOf( list ) {
    return list.map( function ( o ) { return o[0]; } ).filter( uniq );
  }

  /** Logic in front of which there is a test signal */
  P.logic = function ( i, k ) {
    var key = this.list[i].key+'#C'+k;
    var c = this.modOf( i ).comb[k];
    var outs = namesOf( c.out );
    var ins = this.inputs( i, c['in'], outs );
    var hits = ins.filter( function ( q ) { return !!q[1]; } );
    if( this.el[key]||!hits.length ) {
      return;
    }
    if( hits.length<ins.length ) {
      this.choice( i, k, hits );
      return;
    }
    this.el[key] = hits[0][1];
    this.product( i, c.out, hits.map( function ( q ) { return q[1]; } ), 'テスト用の信号だけから作られる ('+first3( namesOf( hits ) )+')' );
  };

  /** What logic or a register of the test makes: outs [[net, first bit, bits]] */
  P.product = function ( i, outs, from, text ) {
    var self = this;
    var made = {};
    outs.forEach( function ( o ) {
      if( !self.ofBits( i, o[0], o[1], o[2] ) ) {
        made[o[0]] = made[o[0]]||self.make( self.kindOf( o[0], from ), reason( 'made', text, null, i ), true );
        self.give( i, o[0], made[o[0]], o[1], o[2] );
      }
    } );
  };

  /** 'a = cond ? x : y' -> [cond, x, y], null for anything else */
  function chooser( text ) {
    var t = text.replace( /^[^=]*=(?!=)\s*/, '' );
    var deep = 0;
    var ask = -1;
    var here;
    var i;
    for( i=0; i<t.length; i++ ) {
      // inside of brackets it is another choice
      here = deep===0 ? t[i] : '';
      if( /[([{]/.test( t[i] ) ) {
        deep += 1;
      } else if( /[)\]}]/.test( t[i] ) ) {
        deep -= 1;
      } else if( here==='?'&&ask<0 ) {
        ask = i;
      } else if( here===':'&&ask>=0 ) {
        return [t.slice( 0, ask ), t.slice( ask+1, i ), t.slice( i+1 )];
      }
    }
    return null;
  }

  function spoken( text, names ) {
    var all = text.match( /[A-Za-z_][\w$.]*(?:\[[^\]]*\])?/g )||[];
    return names.filter( function ( n ) {
      return all.some( function ( w ) { return w===n||w.replace( /\[[^\]]*\]$/, '' )===n||n.slice( -w.length-1 )==='.'+w; } );
    } );
  }

  /** A test signal that chooses between two others: the side that it takes in
      the test is there for the test, too. */
  P.choice = function ( i, k, hits ) {
    var self = this;
    var q = this.list[i];
    var c = this.modOf( i ).comb[k];
    var parts = c.k==='assign' ? chooser( c.tx ) : null;
    var names = namesOf( c['in'] );
    var asked = parts ? spoken( parts[0], names ) : [];
    var test = {};
    var off;
    var side;
    var by;
    hits.forEach( function ( h ) { test[h[0]] = h[1]; } );
    if( !asked.length||!asked.every( function ( n ) { return !!test[n]; } ) ) {
      return;
    }
    by = test[asked[0]];
    // which side the test takes: 'mode ? x : y' the first, '!mode' the second
    off = /^\s*\(?\s*[!~]/.test( parts[0] )!==/_n$/.test( plain( asked[0] ) );
    side = parts[off ? 2 : 1];
    this.side[q.key+'#C'+k] = { by: by, only: {} };
    if( asked.length===1&&!/[=<>&|^]/.test( parts[0] ) ) {
      spoken( side, names ).forEach( function ( n ) {
        var both = spoken( parts[off ? 1 : 2], names ).indexOf( n )>=0;
        if( !both ) {
          self.side[q.key+'#C'+k].only[n] = 1;
          self.ask( 'ends', i, n );
        }
      } );
    }
    this.onlyMux( i );
  };

  /** A module that holds nothing but such a choice */
  P.onlyMux = function ( i ) {
    var self = this;
    var q = this.list[i];
    var mod = this.modOf( i );
    var by = null;
    var all = i>0&&!mod.regs.length&&!mod.insts.length&&mod.comb.length>0&&mod.comb.every( function ( c, k ) {
      var side = self.side[q.key+'#C'+k];
      by = side ? side.by : by;
      return !!side||!!self.el[q.key+'#C'+k];
    } );
    if( all&&by ) {
      this.setBlock( i, 'mux', reason( 'made', 'テスト用の信号 '+this.shown( by )+' で切り替える' ), true );
      this.tint( i, by );
    }
  };

  /** The circuit takes the colour of the signal that it obeys. */
  P.tint = function ( i, s ) {
    var b = this.box[this.list[i].key];
    if( b ) {
      b.g = SIGNAL[s.k].g;
    }
  };

  /** Outputs of logic are of the test: then the logic is, too. */
  P.logicBack = function ( i, k ) {
    var self = this;
    var key = this.list[i].key+'#C'+k;
    var c = this.modOf( i ).comb[k];
    var outs = c.out.map( function ( o ) { return self.ofBits( i, o[0], o[1], o[2] ); } );
    var whole = outs.length>0&&outs.every( Boolean );
    if( this.el[key]||!whole ) {
      return;
    }
    this.el[key] = outs[0];
    namesOf( c['in'] ).forEach( function ( n ) { self.ask( 'ends', i, n ); } );
  };

  P.reg = function ( i, k ) {
    var key = this.list[i].key+'#R'+k;
    var r = this.modOf( i ).regs[k];
    var outs = namesOf( r.out );
    var ins = this.inputs( i, r['in'], outs );
    var ck = this.ofBits( i, r.ck[0], r.ck[1], r.ck[2] );
    var made = ins.length>0&&ins.every( function ( q ) { return !!q[1]; } );
    var told = made||( !!ck&&ck.sure );
    var why;
    if( this.el[key]||!told ) {
      return;
    }
    why = made ? 'テスト用の信号だけから作られる ('+first3( namesOf( ins ) )+')' : 'テスト用クロック '+this.shown( ck )+' で動く FF '+r.n+' の出力';
    this.el[key] = made ? ins[0][1] : ck;
    this.product( i, r.out, made ? ins.map( function ( q ) { return q[1]; } ) : [{ k: ck.k==='clk' ? 'etc' : ck.k }], why );
    this.sources( i, k );
  };

  P.regBack = function ( i, k ) {
    var self = this;
    var key = this.list[i].key+'#R'+k;
    var r = this.modOf( i ).regs[k];
    var outs = r.out.map( function ( o ) { return self.ofBits( i, o[0], o[1], o[2] ); } );
    var whole = outs.length>0&&outs.every( Boolean );
    if( this.el[key]||!whole ) {
      return;
    }
    this.el[key] = outs[0];
    this.sources( i, k );
  };

  /** What goes into a register of the test may be there for the test alone. */
  P.sources = function ( i, k ) {
    var self = this;
    var r = this.modOf( i ).regs[k];
    namesOf( r['in'].concat( [r.ck], r.rs ? [r.rs] : [] ) ).forEach( function ( n ) { self.ask( 'ends', i, n ); } );
  };

  // ---- where a net goes ----
  /** Does this end of a net serve the test? null: it does not count */
  P.serves = function ( i, net, e ) {
    var q = this.list[i];
    var key = q.key+'#'+e.t+e.i;
    var c;
    var up;
    var used;
    if( e.t==='P' ) {
      up = i>0 ? this.inst( i ).c[net] : null;
      used = !!up&&!!up.p&&up.p.length>0;
      if( !used ) {
        // an output of the design, or one that nobody uses
        return i===0 ? false : null;
      }
      return up.p.every( function ( s ) { return !!this.ofBits( q.up, s[2], s[3], s[1] ); }, this );
    }
    if( e.t==='A' ) {
      return !!this.ofBits( i, e.n, e.far, e.fw );
    }
    if( e.t==='I' ) {
      c = q.kids[e.i];
      if( c===undefined ) {
        return null;
      }
      return this.list[c].shut||!!this.ofBits( c, e.p, e.far, e.fw );
    }
    if( e.how==='own' ) {
      return null;
    }
    return !!this.el[key]||( e.t==='C'&&!!this.side[key]&&has( this.side[key].only, net ) );
  };

  /** A net that only goes to circuits and pins of the test */
  P.ends = function ( i, net ) {
    var self = this;
    var q = this.list[i];
    var at = this.wires( q.mid )[net];
    var skip = !at||q.shut||!!this.of( i, net )||!!this.no[id( q, net )];
    var n = 0;
    var kinds = [];
    var names = [];
    var all;
    if( skip ) {
      return;
    }
    all = at.to.every( function ( e ) {
      var v = self.serves( i, net, e );
      var c;
      if( v ) {
        n += 1;
        c = e.t==='I' ? q.kids[e.i] : -1;
        if( c>=0 ) {
          names.push( self.M.mod( self.list[q.kids[e.i]].mid ).name+'.'+e.p );
          kinds.push( self.ofBits( c, e.p, e.far, e.fw )||{ k: GIVES[( self.box[self.list[c].key]||{} ).k]||'etc' } );
        } else if( e.t==='A' ) {
          names.push( e.n );
          kinds.push( self.ofBits( i, e.n, e.far, e.fw ) );
        } else if( e.t!=='P' ) {
          c = self.el[q.key+'#'+e.t+e.i]||self.side[q.key+'#'+e.t+e.i].by;
          // the data of a flip-flop are no clock, although its clock is of the test
          kinds.push( c.k==='clk'&&e.how!=='ck' ? { k: 'etc' } : c );
        }
      }
      return v!==false;
    } );
    if( all&&n>0 ) {
      this.give( i, net, this.make( this.beats( i, net )||this.kindOf( net, kinds ), reason( 'ends', 'つながる先が、テスト用の回路とピンだけ'+( names.length ? ' ('+first3( names )+')' : '' ), null, i ), true ) );
    }
  };

  /** clk or rst for such a net, else '' */
  P.beats = function ( i, net ) {
    var mod = this.modOf( i );
    if( name( net ) ) {
      return '';
    }
    return mod.clk.indexOf( net )>=0 ? 'clk' : ( mod.rst.indexOf( net )>=0 ? 'rst' : '' );
  };

  // ---- blocks that only have to do with the test ----
  /** What such a block is, by its signals. Inside of a circuit that is known by
      its name, it is a part of that. */
  P.piece = function ( i, list, why ) {
    var up = this.list[i].up;
    var over;
    while( up>0&&!this.box[this.list[up].key] ) {
      up = this.list[up].up;
    }
    over = up>0 ? this.box[this.list[up].key] : null;
    this.setBlock( i, over ? 'etc' : MADE[mostly( list )]||'etc', why, true );
    if( over&&this.box[this.list[i].key] ) {
      this.box[this.list[i].key].g = over.g;
    }
  };

  P.asBlock = function ( i ) {
    var self = this;
    var q = this.list[i];
    var mod = this.modOf( i );
    var ports;
    var ins;
    var cks;
    var outs;
    var cell;
    var made;
    var from;
    var feeds;
    var sel;
    var known = !!this.box[q.key]&&this.box[q.key].k!=='mux';
    var skip = q.shut||!!this.no[q.key]||known;
    if( skip ) {
      return;
    }
    ports = this.portsOf( q.mid );
    function used( p ) {
      var c = self.inst( i ).c[p.n];
      return !!c&&!!c.p&&c.p.length>0;
    }
    function here( p ) {
      return self.of( i, p.n );
    }
    ins = ports['in'].filter( used );
    cks = ports.ck.filter( function ( p ) { return p.d!=='o'&&used( p ); } );
    outs = ports.out.concat( ports.ck.filter( function ( p ) { return p.d==='o'; } ) ).filter( used );
    // the clock pin of a cell does not count, but a clock that passes through it
    cell = !!mod.unk;
    made = ins.length>0 ? ins.every( here )&&cks.every( function ( p ) { return here( p )||( cell&&PIN.ck.test( p.n ) ); } ) : cks.length>0&&cks.every( here );
    if( made&&outs.length ) {
      from = ins.concat( cks ).filter( here );
      this.piece( i, from.map( here ), reason( 'made', '入力がすべてテスト用の信号 ('+first3( from.map( function ( p ) { return p.n; } ) )+')' ) );
      return;
    }
    feeds = !mod.unk&&outs.length>0&&outs.every( here )&&outs.some( function ( p ) { return here( p ).k!=='data'; } );
    if( feeds ) {
      this.piece( i, outs.map( here ), reason( 'ends', '出力がすべてテスト用の信号 ('+first3( outs.map( function ( p ) { return p.n; } ) )+')' ) );
      return;
    }
    sel = cell ? ins.filter( function ( p ) { return PIN.sel.test( p.n )&&!!here( p ); } )[0] : null;
    if( sel&&!this.box[q.key] ) {
      this.setBlock( i, 'mux', reason( 'made', 'テスト用の信号 '+this.shown( here( sel ) )+' で切り替える' ), true );
      this.tint( i, here( sel ) );
    }
  };

  // ------------------------------------------------------------------------
  // the result
  // ------------------------------------------------------------------------
  /** Two weak reasons of different sorts make a good one. Blocks count by what
      is connected to them. */
  P.weigh = function () {
    var self = this;
    Object.keys( this.hints ).forEach( function ( k ) {
      var h = self.hints[k];
      var sorts = h.why.map( function ( w ) { return w.w; } ).filter( uniq );
      if( sorts.length>1&&!self.of( h.i, h.net ) ) {
        self.give( h.i, h.net, self.make( h.k, h.why[0], true ) );
        h.why.forEach( function ( w ) { add( self.of( h.i, h.net ), w ); } );
      }
    } );
    this.list.forEach( function ( q, i ) {
      var ports;
      var data;
      var hits;
      var enough;
      var skip = q.shut||i===0||!!self.box[q.key]||!!self.no[q.key];
      if( skip ) {
        return;
      }
      ports = self.portsOf( q.mid );
      // clocks and resets that it makes count like other outputs
      data = ports['in'].concat( ports.out, ports.ck.filter( function ( p ) { return p.d==='o'; } ) );
      hits = data.map( function ( p ) { return self.of( i, p.n ); } ).filter( Boolean );
      enough = 2*hits.length>data.length&&hits.length>=( q.hint ? 1 : 3 );
      if( enough&&!self.modOf( i ).unk ) {
        self.setBlock( i, q.hint&&q.hint.k!=='etc' ? q.hint.k : MADE[mostly( hits )]||'etc', reason( 'made', '端子の半分以上がテスト用 ('+hits.length+' / '+data.length+')' ), true, true );
        if( q.hint ) {
          add( self.box[q.key], reason( 'name', '名前 '+q.hint.t ) );
        }
      }
    } );
  };

  /** Name of a signal in the page: as high up as it is known */
  P.shown = function ( s ) {
    var best;
    while( s.into ) {
      s = s.into;
    }
    best = this.high( s );
    return best ? ( this.rel( best[0] ) ? this.rel( best[0] )+'/' : '' )+RC.clean( best[1] )+( best.length>2 ? RC.bits( [best[2], best[2]+best[3]] ) : '' ) : '';
  };

  /** The name on the highest level: [block, net], with bits for a part of it */
  P.high = function ( s ) {
    var self = this;
    var all = s.names.concat( s.bits );
    return all.reduce( function ( a, b ) { return a&&self.list[a[0]].path.length<=self.list[b[0]].path.length ? a : b; }, null );
  };

  P.finish = function () {
    var self = this;
    var maybe = [];
    this.signals = this.signals.filter( function ( s ) {
      return !s.into&&s.names.length+s.bits.length>0;
    } );
    this.signals.forEach( function ( s, i ) {
      var best;
      s.n = i;
      s.name = self.shown( s );
      best = self.high( s );
      s.i = best[0];
      s.net = best[1];
      s.g = SIGNAL[s.k].g;
      s.w = best.length>2 ? best[3] : self.wide( s.i, s.net );
      s.mod = self.modOf( s.i ).name;
      s.why = s.why.map( function ( q ) {
        return q.box<0||q.box===s.i ? q : Object.assign( {}, q, { t: self.below( q.box, s.i )+' の中で、'+q.t } );
      } );
      // all names lie inside of blocks that are there for the test anyway
      s.deep = s.names.concat( s.bits ).every( function ( q ) { return self.list[q[0]].shut; } );
    } );
    this.circuits = Object.keys( this.box ).map( function ( k ) {
      var b = self.box[k];
      b.name = self.rel( b.i );
      b.mod = self.modOf( b.i ).name;
      return b;
    } );
    Object.keys( this.hints ).forEach( function ( k ) {
      var h = self.hints[k];
      var known = !!self.of( h.i, h.net )||self.list[h.i].shut||!!self.no[k];
      var other = h.why.every( function ( w ) { return w.w==='new'; } )&&self.renamed( h.i, h.net );
      if( !known&&!other ) {
        maybe.push( { t: 'sig', i: h.i, net: h.net, k: h.k, g: SIGNAL[h.k].g, why: h.why, mod: self.modOf( h.i ).name, name: ( self.rel( h.i ) ? self.rel( h.i )+'/' : '' )+RC.clean( h.net ) } );
      }
    } );
    this.list.forEach( function ( q, i ) {
      var known = q.shut||!!self.box[q.key]||!!self.no[q.key];
      if( q.hint&&!known ) {
        maybe.push( { t: 'box', i: i, net: '', k: q.hint.k, g: BLOCK[q.hint.k].g, why: [reason( 'name', '名前 '+q.hint.t )], mod: self.modOf( i ).name, name: self.rel( i ) } );
      }
    } );
    this.maybe = maybe;
    this.weak = {};
    maybe.forEach( function ( m ) { self.weak[m.t==='box' ? self.list[m.i].key : id( self.list[m.i], m.net )] = m; } );
  };

  /** A signal of the normal operation that has got another name, because a test
      circuit now lies in its way */
  P.renamed = function ( i, net ) {
    var self = this;
    var q = this.list[i];
    var at = this.wires( q.mid )[net];
    return !!at&&at.from.concat( at.to ).some( function ( e ) {
      var b = e.t==='I'&&has( q.kids, e.i ) ? self.box[self.list[q.kids[e.i]].key] : null;
      return e.t==='C' ? !!self.side[q.key+'#C'+e.i] : !!b&&b.thru;
    } );
  };

  /** The circuit that a block is or lies in, null for none */
  P.inside = function ( key ) {
    var i = this.at[key];
    var own = this.box[key];
    if( own||i===undefined ) {
      return own||null;
    }
    while( i>0&&this.list[i].shut ) {
      i = this.list[i].up;
      if( this.box[this.list[i].key] ) {
        return this.box[this.list[i].key];
      }
    }
    return null;
  };

  // ------------------------------------------------------------------------
  // the figure
  // ------------------------------------------------------------------------
  /** Colour of a group in a view */
  function colourOf( S, g ) {
    return S.colK['test-'+g]||GROUP[g].col;
  }

  /** Put the conclusions into a view: n.test, p.test and e.test are { g: group,
      col, tag, weak: a candidate, own: the block itself, not one around it }.
      S.dfs: '' colours only, 'dim' the others step back, 'only' they are left
      out */
  function mark( T, S, V ) {
    /** What is shown of a signal, a circuit or a candidate */
    function look( x, more ) {
      return x&&S.dfk[x.g] ? Object.assign( { g: x.g, col: colourOf( S, x.g ), tag: '', weak: false, own: true }, more ) : null;
    }
    function weak( key ) {
      return S.dfc&&has( T.weak, key ) ? look( T.weak[key], { weak: true } ) : null;
    }
    /** The test signal that logic or a register belongs to, or that switches it */
    function rules( key ) {
      var s = T.el[key]||( T.side[key] ? T.side[key].by : null );
      while( s&&s.into ) {
        s = s.into;
      }
      return s;
    }
    /** The one that at least half of these have */
    function most( list ) {
      var hits = list.filter( Boolean );
      return hits.length>0&&2*hits.length>=list.length ? hits[0] : null;
    }
    function block( n ) {
      var b = T.inside( n.id );
      var own = !!b&&T.list[b.i].key===n.id;
      var maybe;
      if( b ) {
        n.test = look( b, { tag: own ? BLOCK[b.k].tag : '', own: own } );
      } else {
        maybe = T.weak[n.id];
        n.test = weak( n.id );
        if( n.test ) {
          n.test.tag = BLOCK[maybe.k].tag+'?';
        }
      }
    }
    function port( n, i, p ) {
      var names = p.members||( p.src ? [p.src] : [] );
      p.test = i===undefined||p.upf ? null : most( names.map( function ( m ) {
        var s = T.of( i, m.n );
        return s ? look( s, {} ) : weak( n.id+'|'+m.n );
      } ) );
    }
    function wire( e ) {
      var i = T.at[e.box];
      var b = i===undefined ? null : T.inside( e.box );
      var ends = V.ports[e.a].test||V.ports[e.b].test||null;
      var beat = e.cls==='clk'||e.cls==='rst';
      var inside = !!b&&!b.thru&&!beat;
      var own;
      if( i===undefined||e.upf ) {
        e.test = null;
        return;
      }
      if( inside ) {
        // everything inside of a circuit of the test
        e.test = look( b, { own: false } );
        return;
      }
      own = e.cls==='bus' ? null : most( Object.keys( e.nets ).map( function ( n ) {
        var r = e.nets[n];
        var s = T.ofBits( i, n, r[0], r[1]-r[0] );
        return s ? look( s, {} ) : weak( e.box+'|'+n );
      } ) );
      e.test = own||ends;
    }
    V.order.forEach( function ( id_ ) {
      var n = V.nodes[id_];
      var i = T.at[id_];
      var up;
      var s;
      n.test = null;
      if( n.kind==='inst' ) {
        if( i!==undefined&&i>0 ) {
          block( n );
        }
        n.ports.forEach( function ( p ) { port( n, i, V.ports[p] ); } );
        return;
      }
      up = n.parent ? T.inside( n.parent ) : null;
      if( up&&!up.thru ) {
        n.test = look( up, { own: false } );
      } else if( n.kind==='reg'||n.kind==='comb' ) {
        s = rules( id_ );
        n.test = s ? look( { g: SIGNAL[s.k].g }, {} ) : null;
      } else if( n.kind==='cloud' ) {
        s = n.regs.map( function ( k ) { return rules( n.parent+'#R'+k ); } ).concat( n.combs.map( function ( k ) { return rules( n.parent+'#C'+k ); } ) );
        n.test = s.length>0&&s.every( Boolean ) ? look( { g: SIGNAL[s[0].k].g }, {} ) : null;
      }
    } );
    V.edges.forEach( wire );
    V.dim = S.dfs==='dim';
    if( S.dfs==='only' ) {
      only( T, V );
    }
  }

  /** Blocks with a circuit or a signal of the test somewhere inside */
  function holders( T ) {
    var out = {};
    function up( i ) {
      while( i>=0&&!out[T.list[i].key] ) {
        out[T.list[i].key] = 1;
        i = T.list[i].up;
      }
    }
    if( !T.holds ) {
      // the way to the design, when a testbench is around it
      T.top.forEach( function ( n, k ) { out[pkey( T.top.slice( 0, k ) )] = 1; } );
      T.circuits.forEach( function ( b ) { up( b.i ); } );
      T.signals.forEach( function ( s ) {
        // an input that nothing inside uses says nothing about the block
        s.names.concat( s.bits ).forEach( function ( q ) { up( q[0] ); } );
      } );
      T.holds = out;
    }
    return T.holds;
  }

  /** Leave out wires, ports, logic and blocks that have nothing to do with the
      test. V.left: number of blocks that are missing now */
  function only( T, V ) {
    var used = {};
    var holds = holders( T );
    V.left = 0;
    V.edges = V.edges.filter( function ( e ) { return !!e.test; } );
    V.edges.forEach( function ( e ) {
      used[e.a] = 1;
      used[e.b] = 1;
    } );
    V.order.forEach( function ( id_ ) {
      var n = V.nodes[id_];
      n.ports = n.ports.filter( function ( p ) {
        var stay = has( used, p )||!!V.ports[p].test;
        if( !stay ) {
          delete V.ports[p];
        }
        return stay;
      } );
    } );
    V.order = V.order.filter( function ( id_ ) {
      var n = V.nodes[id_];
      var stay = id_===V.root||n.ports.length>0||!!n.test||( n.kind==='inst'&&has( holds, id_ ) );
      if( !stay ) {
        V.left += n.kind==='inst' ? 1 : 0;
        if( V.nodes[n.parent] ) {
          V.nodes[n.parent].kids = V.nodes[n.parent].kids.filter( function ( k ) { return k!==id_; } );
        }
        delete V.nodes[id_];
      }
      return stay;
    } );
  }

  /** Is a clock or a reset of the test drawn as a wire although the others are
      only named? */
  function asWire( T, S, box, net ) {
    var i = T.at[box];
    var s = i===undefined||!S.dfl ? null : T.of( i, net );
    return !!s&&!!S.dfk[SIGNAL[s.k].g];
  }

  // ------------------------------------------------------------------------
  // texts of the page
  // ------------------------------------------------------------------------
  // reasons that stand by themselves; all others follow from them
  var FIRST = ['hand', 'def', 'sdc', 'lib', 'name', 'new'];

  /** An element with its attributes. Those that are false are left out. */
  function el( name_, attrs, html ) {
    var at = Object.keys( attrs||{} ).filter( function ( k ) { return attrs[k]!==false; } ).map( function ( k ) {
      return ' '+k+( attrs[k]===true ? '' : '="'+esc( attrs[k] )+'"' );
    } );
    return '<'+name_+at.join( '' )+'>'+html+'</'+name_+'>';
  }

  function note( text ) {
    return el( 'p', { 'class': 'note' }, esc( text ) );
  }

  function check( op, v, on, text ) {
    return '<label class="ck"><input type="checkbox" data-op="'+op+'"'+( v ? ' data-v="'+v+'"' : '' )+( on ? ' checked' : '' )+'>'+esc( text )+'</label>';
  }

  /** Options below the tool bar */
  function bar( S ) {
    if( !S.dft ) {
      return '';
    }
    return '<div class="og"><b>DFT</b><span class="seg">'+[['', '色を付ける'], ['dim', 'ほかを薄く'], ['only', 'テストだけ']].map( function ( q ) {
      return el( 'button', { 'data-op': 'dfs', 'data-v': q[0], 'aria-pressed': String( S.dfs===q[0] ) }, q[1] );
    } ).join( '' )+'</span>'+GROUPS.map( function ( g ) { return check( 'dfk', g, S.dfk[g], GROUP[g].n ); } ).join( '' )
      +check( 'dfl', '', S.dfl, 'クロックとリセットも線にする' )+check( 'dfc', '', S.dfc, '候補も示す' )+'</div>';
  }

  /** The strongest reasons come first. */
  function sorted( why ) {
    var order = FIRST.concat( ['out', 'made', 'ends'] );
    return why.slice().sort( function ( a, b ) { return order.indexOf( a.w )-order.indexOf( b.w ); } );
  }

  /** Why something belongs to the test. A reason in the SDC opens its line. */
  function reasons( T, why, most ) {
    var all = sorted( why );
    return all.slice( 0, most ).map( function ( w ) {
      var at = w.at;
      var F = T.D.flow;
      var open = at ? ( at.set<0 ? { 'data-ln': 'sdc:'+at.f+':'+at.a } : { 'data-fx': 'sdc:'+F.sets[at.set][at.f][0]+':'+at.a } ) : null;
      return open ? el( 'button', Object.assign( { 'class': 'lk', title: 'この記述を開く' }, open ), esc( w.t ) ) : esc( w.t );
    } ).join( '<br>' )+( all.length>most ? '<br>ほか '+( all.length-most )+' 件の理由' : '' );
  }

  /** Is there a reason besides what follows from other signals? */
  function direct( s ) {
    return s.why.some( function ( w ) { return FIRST.indexOf( w.w )>=0; } );
  }

  /** The same thing in all instances of a module is one entry: [[x, ...], ...] */
  function grouped( list, sign ) {
    var at = {};
    var out = [];
    list.forEach( function ( x ) {
      var k = sign( x );
      if( !has( at, k ) ) {
        at[k] = [];
        out.push( at[k] );
      }
      at[k].push( x );
    } );
    return out;
  }

  /** Entries of the tab: signals, circuits and candidates with their number in
      the lists of T, as the buttons name them: 's:3,4' */
  function lists( T ) {
    var kinds = Object.keys( SIGNAL );
    var forms = Object.keys( BLOCK );
    function byName( a, b ) {
      return a.i-b.i||( a.name<b.name ? -1 : 1 );
    }
    if( T.shown_ ) {
      return T.shown_;
    }
    T.circuits.forEach( function ( b, i ) { b.n = i; } );
    T.maybe.forEach( function ( m, i ) { m.n = i; } );
    T.shown_ = {
      sig: grouped( T.signals.filter( function ( s ) { return !s.deep; } ).sort( function ( a, b ) {
        return kinds.indexOf( a.k )-kinds.indexOf( b.k )||byName( a, b );
      } ), function ( s ) { return s.i===0 ? 's'+s.n : s.mod+'|'+s.net+'|'+s.k+'|'+direct( s ); } )
     ,box: grouped( T.circuits.slice().sort( function ( a, b ) {
        return forms.indexOf( a.k )-forms.indexOf( b.k )||byName( a, b );
      } ), function ( b ) { return b.mod+'|'+b.k; } )
     ,maybe: grouped( T.maybe.slice().sort( function ( a, b ) { return ( a.t<b.t ? -1 : ( a.t>b.t ? 1 : 0 ) )||byName( a, b ); } ), function ( m ) { return m.t+'|'+m.mod+'|'+( m.t==='box' ? '' : m.net ); } )
    };
    return T.shown_;
  }

  function ids( way, list ) {
    return way+':'+list.map( function ( x ) { return x.n; } ).join( ',' );
  }

  /** One entry: name, how many, reasons, buttons */
  function entry( T, S, way, list, buttons ) {
    var x = list[0];
    var wide = way==='s'&&x.w>1&&!/\]$/.test( x.name ) ? '['+( x.w-1 )+':0]' : '';
    var module_ = way==='s'||( way==='m'&&x.t==='sig' ) ? '' : ( x.mod!==x.name ? ' '+esc( x.mod ) : '' );
    return el( 'div', { 'class': 'li' },
      '<i class="'+( way==='s'||x.t==='sig' ? 'if' : 'dot' )+'" style="'+( way==='s'||x.t==='sig' ? 'border-color' : 'background' )+':'+colourOf( S, x.g )+'"></i>'
      +el( 'span', {}, el( 'button', { 'class': 'lk', 'data-tj': ids( way, list ), title: '図で示す' }, '<b>'+esc( x.name+wide )+'</b>' )+module_+( list.length>1 ? ' ×'+list.length : '' )
        +el( 'small', {}, reasons( T, x.why, 3 ) ) )
      +buttons
    );
  }

  function cut( list, fn ) {
    return list.slice( 0, MOST ).map( fn ).join( '' )+( list.length>MOST ? note( 'ほか '+( list.length-MOST )+' 件' ) : '' );
  }

  function button( key, value, text, title ) {
    var at = { title: title||false };
    at['data-'+key] = value;
    return el( 'button', at, text );
  }

  /** What the search could look at */
  function clues( T ) {
    var all = T.info.modes||[];
    var test = all.filter( function ( m ) { return m.test; } );
    function called( list ) {
      return list.map( function ( m ) { return m.n; } ).filter( Boolean ).join( '、' ).split( '、' ).filter( uniq ).join( '、' );
    }
    var more = 'RTL の名前、セルのピン、つながり'+( T.info.base ? '、DFT 挿入前の RTL との違い' : '' )
      +( ( T.info.rules||[] ).some( function ( r ) { return !!r.by; } ) ? '、DFT ツールの設定' : '' )+'。';
    if( !all.length ) {
      return '手がかり: '+more+'SDC を渡すと (--sdc、--flow)、モードごとの違いからも見つけます。';
    }
    if( !test.length||test.length===all.length ) {
      return '手がかり: SDC の固定値、'+more+'通常動作とテストの両方の SDC を渡すと (--flow)、その違いからも見つけます。';
    }
    return '手がかり: SDC の違い (テスト: '+called( test )+' / 通常: '+called( all.filter( function ( m ) { return !m.test; } ) )+')、'+more;
  }

  /** Names that the definition file, or a script that it reads, has wrong */
  function strange( T ) {
    return T.lost.map( function ( q ) { return RC.clean( q.n )+( q.m.length ? ' ('+q.m.join( ' ' )+' の中)' : '' )+' ('+q.at+')'; } );
  }

  /** What has been found, in one or a few sentences */
  function summary( T ) {
    var n = T.signals.filter( function ( s ) { return !s.deep; } ).length;
    var some = n+T.circuits.length>0;
    var maybe = lists( T ).maybe.length;
    return [some ? 'テスト用の信号 '+n+' 本、テスト回路 '+T.circuits.length+' 個に色を付けました' : 'テスト用の信号とテスト回路は見つかりませんでした。右クリックで指定できます'
     ,maybe ? ( some ? 'ほかに' : '' )+'候補が '+maybe+' 種あります' : ''
     ,T.lost.length ? '定義ファイルに、設計に無い名前が '+T.lost.length+' 個あります' : ''].filter( Boolean ).join( '。' );
  }

  /** Decisions of the user as lines of a definition file */
  function lines( T, S ) {
    function place( h ) {
      var rel = h.m ? '' : RC.clean( h.p.split( '/' ).slice( T.top.length ).join( '/' ) );
      var net = RC.clean( h.n||'' );
      if( h.m ) {
        return h.n ? '{'+net+'} -module '+h.m : h.m;
      }
      // a / makes it a path below the top
      return '{'+( rel.indexOf( '/' )<0&&!( rel&&h.n ) ? '/' : '' )+[rel, net].filter( Boolean ).join( '/' )+'}';
    }
    function kind( h ) {
      return h.k ? ' -kind '+WORD[h.n ? 'sig' : 'box'][h.k] : '';
    }
    return S.dfh.add.map( function ( h ) { return ( h.n ? 'dft_signal ' : 'dft_block ' )+place( h )+kind( h ); } )
      .concat( S.dfh.no.map( function ( h ) { return 'dft_ignore '+place( h ); } ) );
  }

  // the kinds in the words of the definition file
  var WORD = {
    sig: { mode: 'mode', se: 'scan_enable', data: 'scan_data', clk: 'clock', rst: 'reset', etc: 'other', jtag: 'jtag', bist: 'bist' }
   ,box: { comp: 'compression', occ: 'occ', wrap: 'wrapper', mux: 'mux', sff: 'scan_ff', lock: 'lockup', etc: 'other', tap: 'jtag', bscan: 'bscan', bist: 'bist', coll: 'bist_interface' }
  };

  /** The tab. open: folded parts that are open */
  function pane( T, S, open ) {
    var L = lists( T );
    var own = L.sig.filter( function ( q ) { return direct( q[0] ); } );
    var rest = L.sig.filter( function ( q ) { return !direct( q[0] ); } );
    var text = lines( T, S );
    var h = '';
    function total( list ) {
      return list.reduce( function ( n, q ) { return n+q.length; }, 0 );
    }
    function byKind( list, way, kinds ) {
      return Object.keys( kinds ).map( function ( k ) {
        var some = list.filter( function ( q ) { return q[0].k===k; } );
        return some.length ? el( 'h4', {}, kinds[k].n+' '+el( 'small', {}, String( total( some ) ) ) )+cut( some, function ( q ) {
          return entry( T, S, way, q, button( 'tn', ids( way, q ), '外す', 'テスト用として扱わない' ) );
        } ) : '';
      } ).join( '' );
    }
    h += el( 'div', { 'class': 'btns' }, button( 'tr', '1', S.dft ? '図への反映をやめる' : '図に反映する' )+button( 'ts', '1', '一覧を保存', 'Markdown の表にして保存する' ) );
    h += note( clues( T ) );
    h += GROUPS.map( function ( g ) {
      var a = T.signals.filter( function ( s ) { return s.g===g&&!s.deep; } ).length;
      var b = T.circuits.filter( function ( c ) { return c.g===g; } ).length;
      return '<div class="mine"><i class="if" style="border-color:'+colourOf( S, g )+'"></i><span>'+GROUP[g].n+'<small>信号 '+a+' / 回路 '+b+'</small></span>'
        +'<span class="sw"><label class="sc any" title="色を変える"><input type="color" data-ck="test-'+g+'" value="'+colourOf( S, g )+'" aria-label="'+GROUP[g].n+'の色"></label>'
        +( has( S.colK, 'test-'+g ) ? '<button class="std" data-ck="test-'+g+'" data-c="" title="標準の色に戻す" aria-label="標準の色に戻す">×</button>' : '' )+'</span></div>';
    } ).join( '' );
    if( T.cut ) {
      h += note( '設計が大きいため、途中までの結果です。' );
    }
    if( T.lost.length ) {
      h += note( '定義ファイルにあり、設計に無い名前: '+strange( T ).slice( 0, 5 ).join( '、' )+( T.lost.length>5 ? '、ほか '+( T.lost.length-5 )+' 個' : '' )+'。つづりと、名前の前の / を確かめてください。' );
    }
    h += el( 'h3', {}, 'テスト用の信号 ('+total( own )+')' )+( byKind( own, 's', SIGNAL )||note( '見つかりませんでした。図の線やポートの右クリックで、テスト用の信号として指定できます。' ) );
    if( rest.length ) {
      h += el( 'h3', {}, 'つながりから分かった信号 ('+total( rest )+')' )+( open.rest ? byKind( rest, 's', SIGNAL ) : '' )
        +el( 'div', { 'class': 'btns' }, button( 'to', 'rest', open.rest ? 'たたむ' : '一覧を開く' ) );
    }
    h += el( 'h3', {}, 'テスト回路 ('+total( L.box )+')' )+( byKind( L.box, 'b', BLOCK )||note( '見つかりませんでした。ブロックの右クリックで、テスト回路として指定できます。' ) );
    if( L.maybe.length ) {
      h += el( 'h3', {}, '候補 ('+total( L.maybe )+')' )+note( 'これだけでは、テスト用かどうかを決められないものです。通常動作と共用のピンもここに出ます。' )
        +cut( open.maybe||L.maybe.length<=8 ? L.maybe : L.maybe.slice( 0, 5 ), function ( q ) {
          return entry( T, S, 'm', q, el( 'span', { 'class': 'two' }, button( 'ty', ids( 'm', q ), 'テスト用', 'テスト用として扱う' )+button( 'tn', ids( 'm', q ), '違う', '候補から外す' ) ) );
        } )
        +( L.maybe.length>8 ? el( 'div', { 'class': 'btns' }, button( 'to', 'maybe', open.maybe ? 'たたむ' : 'すべて見る' ) ) : '' );
    }
    if( text.length ) {
      h += el( 'h3', {}, '画面で決めたこと ('+text.length+')' )+S.dfh.add.map( function ( d, i ) { return decided( T, d, 'add:'+i, 'テスト用' ); } ).join( '' )
        +S.dfh.no.map( function ( d, i ) { return decided( T, d, 'no:'+i, '違う' ); } ).join( '' )
        +note( '次の行を定義ファイル (--flow) に書くと、いつもこの扱いになります。' )+el( 'pre', { 'class': 'tcl' }, esc( text.join( '\n' ) ) );
    }
    return h;
  }

  function decided( T, d, key, text ) {
    var where = RC.clean( d.m ? d.m+( d.n ? ' の '+d.n : '' ) : d.p.split( '/' ).slice( T.top.length ).concat( d.n ? [d.n] : [] ).join( '/' ) );
    return el( 'div', { 'class': 'li' }, el( 'span', {}, el( 'span', { 'class': 'fit' }, text )+' '+esc( where ) )+button( 'tu', key, '取り消す' ) );
  }

  /** The things behind an entry: 's:3,4' -> [{ t: 'net' or 'inst', p, n }] */
  function things( T, text ) {
    var q = text.split( ':' );
    var from = { s: T.signals, b: T.circuits, m: T.maybe }[q[0]];
    return q[1].split( ',' ).map( function ( i ) {
      var x = from[Number( i )];
      var path = T.list[x.i].path;
      return q[0]==='b'||x.t==='box' ? { t: 'inst', p: path, n: '', x: x } : { t: 'net', p: path, n: x.net, x: x };
    } );
  }

  /** Decision about an entry: [{ p: path or m: module, n: net, k: kind }] */
  function verdict( T, text ) {
    var list = things( T, text );
    var one = list[0];
    var mod = T.modOf( one.x.i ).name;
    var all = list.length>1;
    // every instance of the module, or this place
    return Object.assign( all ? { m: mod } : { p: pkey( one.p ) }, { n: one.n, k: one.x.k } );
  }

  /** What is chosen in the figure: { t: 'sig', s, i, net }, { t: 'box', b, i }, or
      null when it can be no part of the test */
  function at( T, V, hit, edge ) {
    var n = hit.t==='n' ? V.nodes[hit.id] : null;
    var p = hit.t==='p' ? V.ports[hit.id] : null;
    var wire = !!edge&&!edge.upf&&edge.cls!=='bus';
    var i;
    var name_;
    if( n ) {
      i = n.kind==='inst' ? T.at[n.id] : undefined;
      return i>0 ? { t: 'box', i: i, b: T.box[n.id]||null, up: T.inside( n.id ), m: T.weak[n.id]||null } : null;
    }
    if( p ) {
      i = T.at[p.node];
      name_ = p.upf||p.kind==='pin' ? '' : ( p.src ? p.src.n : '' );
    } else if( wire ) {
      i = T.at[edge.box];
      name_ = Object.keys( edge.nets ).length===1 ? Object.keys( edge.nets )[0] : '';
    }
    return i===undefined||!name_ ? null : { t: 'sig', i: i, net: name_, s: T.of( i, name_ ), m: T.weak[T.list[i].key+'|'+name_]||null };
  }

  /** The part of the details about the test */
  function brief( T, S, q ) {
    var h = '';
    var x;
    if( !q ) {
      return '';
    }
    if( q.t==='box' ) {
      x = q.b;
      if( x ) {
        h = el( 'p', {}, el( 'span', { 'class': 'fit' }, BLOCK[x.k].tag )+' '+BLOCK[x.k].n )+el( 'p', { 'class': 'note' }, reasons( T, x.why, 6 ) );
      } else if( q.up&&!q.up.thru ) {
        h = note( 'テスト回路 '+q.up.name+' の中にあります。' );
      }
    } else if( q.s ) {
      x = q.s;
      h = el( 'p', {}, el( 'span', { 'class': 'fit' }, GROUP[SIGNAL[x.k].g].n )+' '+SIGNAL[x.k].n+( T.shown( x )===q.net ? '' : ' (<code>'+esc( T.shown( x ) )+'</code>)' ) )+el( 'p', { 'class': 'note' }, reasons( T, x.why, 6 ) );
    }
    if( q.m ) {
      h = note( '候補: '+q.m.why.map( function ( w ) { return w.t; } ).join( '、' )+'。これだけでは決められません。' );
    }
    return '<h3>テスト (DFT)</h3>'+( h||note( q.t==='box' ? 'テスト回路とは判断していません。' : 'テスト用の信号とは判断していません。' ) )
      +el( 'div', { 'class': 'btns' }, ( x ? '' : button( 'th', 'add', q.t==='box' ? 'テスト回路にする' : 'テスト用の信号にする' ) )+( x||q.m ? button( 'th', 'no', q.t==='box' ? 'テスト回路から外す' : 'テスト用から外す' ) : '' ) );
  }

  /** The lists as a Markdown file */
  function report( T, title ) {
    var L = lists( T );
    function row( cells ) {
      return '| '+cells.map( function ( c ) { return String( c ).replace( /\|/g, '\\|' ); } ).join( ' | ' )+' |';
    }
    function table( head, rows ) {
      return rows.length ? [row( head ), row( head.map( function () { return '---'; } ) )].concat( rows ).join( '\n' ) : 'ありません。';
    }
    function why( x ) {
      return sorted( x.why ).map( function ( w ) { return w.t; } ).join( '<br>' );
    }
    function times( q ) {
      return '`'+q[0].name+'`'+( q.length>1 ? ' ×'+q.length : '' );
    }
    return '# '+title+' のテスト用の信号とテスト回路\n\n'+clues( T )+'\n\n## テスト用の信号\n\n'
      +table( ['種類', '信号', 'ビット幅', 'モジュール', '判断の理由'], L.sig.map( function ( q ) { return row( [SIGNAL[q[0].k].n, times( q ), q[0].w, q[0].mod, why( q[0] )] ); } ) )
      +'\n\n## テスト回路\n\n'
      +table( ['種類', 'インスタンス', 'モジュール', '判断の理由'], L.box.map( function ( q ) { return row( [BLOCK[q[0].k].n, times( q ), q[0].mod, why( q[0] )] ); } ) )
      +'\n\n## 候補\n\n'
      +table( ['種類', '名前', 'モジュール', '理由'], L.maybe.map( function ( q ) { return row( [( q[0].t==='box' ? BLOCK : SIGNAL )[q[0].k].n, times( q ), q[0].mod, why( q[0] )] ); } ) )
      +( T.lost.length ? '\n\n## 定義ファイルにあり、設計に無い名前\n\n'+strange( T ).map( function ( n ) { return '- '+n; } ).join( '\n' ) : '' )+'\n';
  }

  return {
    GROUP: GROUP, GROUPS: GROUPS, SIGNAL: SIGNAL, BLOCK: BLOCK
   ,name: name, blockName: blockName, plain: plain, modes: modes, Tests: Tests
   ,mark: mark, colourOf: colourOf, asWire: asWire
   ,bar: bar, pane: pane, brief: brief, at: at, things: things, verdict: verdict, lines: lines, report: report, lists: lists, summary: summary
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RJ;
}
