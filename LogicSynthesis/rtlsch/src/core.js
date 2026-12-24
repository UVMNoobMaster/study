/* rtlsch core : connectivity, interface grouping, graph building, export.
   No DOM access here, so the same file runs in the browser and in node tests. */
var RC = ( function () {
  'use strict';

  var CH = 6.05;

  // ------------------------------------------------------------------------
  // interface definitions: sig = member names, need = members that must exist
  // ("a|b" = either), mst = members whose output side is the initiator
  // ------------------------------------------------------------------------
  var AXI = 'awid awaddr awlen awsize awburst awlock awcache awprot awqos awregion awuser awvalid awready awatop awtrace awloop awmmusecsid awmmusid awmmussidv awmmussid awakeup awsnoop awdomain awbar awstashnid awstashniden awstashlpid awstashlpiden awnsaid awcmo awidunq awmpam awtagop wid wdata wstrb wlast wuser wvalid wready wpoison wtrace wtag wtagupdate bid bresp buser bvalid bready btrace bidunq bcomp bpersist arid araddr arlen arsize arburst arlock arcache arprot arqos arregion aruser arvalid arready artrace arloop armmusecsid armmusid armmussidv armmussid arsnoop ardomain arbar arnsaid aridunq archunken armpam artagop rid rdata rresp rlast ruser rvalid rready rpoison rtrace ridunq rchunkv rchunknum rchunkstrb rtag wack rack acvalid acready acaddr acsnoop acprot crvalid crready crresp cdvalid cdready cddata cdlast'.split( ' ' );
  var PROTO = [
    { id: 'AXI', sig: AXI, need: ['awvalid|arvalid', 'awready|arready', 'awaddr|araddr'], mst: ['awvalid', 'arvalid'] }
   ,{ id: 'AXI-Stream', sig: 'tvalid tready tdata tstrb tkeep tlast tid tdest tuser twakeup'.split( ' ' ), need: ['tvalid', 'tdata|tready'], mst: ['tvalid'] }
   ,{ id: 'APB', sig: 'psel pselx penable pwrite paddr pwdata pstrb pprot prdata pready pslverr pwakeup pauser pwuser pruser pbuser pnse'.split( ' ' ), need: ['psel|pselx', 'penable'], mst: ['psel', 'pselx', 'penable'] }
   ,{ id: 'AHB', sig: 'haddr hburst hmastlock hprot hsize hnonsec hexcl hmaster htrans hwdata hwstrb hwrite hrdata hreadyout hready hreadyin hresp hexokay hsel hauser hwuser hruser hbuser'.split( ' ' ), need: ['htrans', 'haddr'], mst: ['htrans', 'haddr'] }
   ,{ id: 'ATB', sig: 'atvalid atready atdata atbytes atid afvalid afready syncreq atwakeup'.split( ' ' ), need: ['atvalid', 'atready'], mst: ['atvalid'] }
   ,{ id: 'CHI', sig: 'txreqflitpend txreqflitv txreqflit txreqlcrdv txrspflitpend txrspflitv txrspflit txrsplcrdv txdatflitpend txdatflitv txdatflit txdatlcrdv txsnpflitpend txsnpflitv txsnpflit txsnplcrdv rxreqflitpend rxreqflitv rxreqflit rxreqlcrdv rxrspflitpend rxrspflitv rxrspflit rxrsplcrdv rxdatflitpend rxdatflitv rxdatflit rxdatlcrdv rxsnpflitpend rxsnpflitv rxsnpflit rxsnplcrdv txsactive rxsactive txlinkactivereq txlinkactiveack rxlinkactivereq rxlinkactiveack syscoreq syscoack'.split( ' ' ), need: ['txdatflitv|rxdatflitv'], mst: ['txreqflitv'] }
   ,{ id: 'Q-Channel', sig: 'qreqn qacceptn qdeny qactive'.split( ' ' ), need: ['qreqn', 'qacceptn'], mst: ['qreqn'] }
   ,{ id: 'P-Channel', sig: 'preq pstate paccept pdeny pactive'.split( ' ' ), need: ['preq', 'paccept'], mst: ['preq'] }
   ,{ id: 'JTAG', sig: 'tck tms tdi tdo trst trstn trst_n ntrst tdo_en tdo_oe tdoen ntdoen'.split( ' ' ), need: ['tck', 'tms'], mst: ['tck', 'tms'] }
   ,{ id: 'SWD', sig: 'swclk swclktck swdio swdi swdo swdoen swditms'.split( ' ' ), need: ['swclk|swclktck'], mst: ['swclk', 'swclktck'] }
   ,{ id: 'I2C', sig: 'scl sda scl_i scl_o scl_oe scl_oen scl_t sda_i sda_o sda_oe sda_oen sda_t'.split( ' ' ), need: ['scl|scl_i|scl_o', 'sda|sda_i|sda_o'], mst: ['scl', 'scl_o', 'scl_oe', 'scl_oen'] }
   ,{ id: 'SPI', sig: 'sclk sck cs csn cs_n ss ss_n mosi miso sio sio_i sio_o sio_oe io_i io_o io_oe'.split( ' ' ), need: ['sclk|sck', 'mosi|miso|sio|sio_o'], mst: ['sclk', 'sck'] }
   ,{ id: 'UART', sig: 'txd rxd tx rx rtsn ctsn rts_n cts_n rts cts'.split( ' ' ), need: ['txd|tx', 'rxd|rx'], mst: ['txd', 'tx'], pre: /uart/ }
   ,{ id: 'GPIO', sig: 'o i oe oen t out in ie'.split( ' ' ), need: ['o|out', 'i|in'], mst: ['o', 'out'], pre: /gpio/, raw: true }
   ,{ id: 'MDIO', sig: 'mdc mdio mdio_i mdio_o mdio_oe mdio_t'.split( ' ' ), need: ['mdc'], mst: ['mdc'] }
   ,{ id: 'Serial lanes', sig: 'txp txn rxp rxn'.split( ' ' ), need: ['txp', 'rxp'], mst: ['txp'] }
   ,{ id: 'D-PHY', sig: 'ckp ckn clkp clkn clk_p clk_n dp dn d_p d_n data_p data_n'.split( ' ' ), need: ['ckp|clkp|clk_p', 'dp|d_p|data_p'], mst: ['ckp', 'clkp', 'clk_p'] }
   ,{ id: 'valid/ready', sig: 'valid ready data last sop eop keep strb user empty error'.split( ' ' ), need: ['valid', 'ready'], mst: ['valid'], named: true }
  ];
  // whole prefix families: every port that starts with the token is one bundle
  var FAMILY = [
    { id: 'DFI', re: /^(.*?dfi\d*_)/ }
   ,{ id: 'XGMII', re: /^(.*?(?:xg|xlg|cg|25g|xs)mii\d*_)/ }
   ,{ id: 'RGMII', re: /^(.*?rgmii\d*_)/ }
   ,{ id: 'SGMII', re: /^(.*?sgmii\d*_)/ }
   ,{ id: 'GMII', re: /^(.*?gmii\d*_)/ }
   ,{ id: 'PIPE', re: /^(.*?pipe\d*_)/ }
   ,{ id: 'DDR', re: /^(.*?(?:ddr|lpddr)\d*x?_)/ }
  ];

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function lower( s ) {
    return s.toLowerCase();
  }

  function sigTable( defs ) {
    var out = [];
    defs.forEach( function ( p ) {
      var list = p.sig.slice().sort( function ( a, b ) { return b.length-a.length; } );
      out.push( { p: p, re: new RegExp( '^(|.*?_|.*?)('+list.map( function ( s ) {
        var m = /^(aw|ar|ac|cr|cd)(addr|len|size|burst|lock|cache|prot|qos|region|user|valid|ready|data|last|resp|id)$/.exec( s );
        return m ? m[1]+'_?'+m[2] : s;
      } ).join( '|' )+')((?:_?(?:i|o|in|out|ni|no))?)(|_.*|\\d+.*)$' ) } );
    } );
    return out;
  }

  /** Group the ports of one module. Returns { map: port -> group id, grp: {} }
      hand: bundles made by the user, they come before everything found by name. */
  function group( ports, table, families, hand ) {
    var map = {};
    var grp = {};
    ( hand||[] ).forEach( function ( h ) {
      var list = ports.filter( function ( p ) { return h.p.indexOf( p.n )>=0&&!has( map, p.n ); } );
      if( list.length<2 ) {
        return;
      }
      grp[h.gid] = { id: h.gid, label: h.n, proto: h.proto, list: list, d: h.d, man: h.id };
      list.forEach( function ( p ) { map[p.n] = h.gid; } );
    } );
    table.forEach( function ( t ) {
      var cand = {};
      ports.forEach( function ( p ) {
        var low = p.n.toLowerCase();
        var m;
        var pre;
        var suf;
        var key;
        var skip = has( map, p.n )||!!p['if'];
        if( skip ) {
          return;
        }
        m = t.re.exec( low );
        if( !m ) {
          return;
        }
        pre = m[1];
        suf = m[4];
        // the member must start at a name boundary
        if( pre!==''&&!/[_\d]$/.test( pre ) ) {
          return;
        }
        if( t.p.pre&&!t.p.pre.test( pre+suf ) ) {
          return;
        }
        if( t.p.named&&pre==='' ) {
          return;
        }
        key = pre+'*'+suf;
        cand[key] = cand[key]||{ list: [], sig: {}, pre: pre, suf: suf };
        cand[key].list.push( p );
        cand[key].sig[m[2].replace( /^(aw|ar|ac|cr|cd)_/, '$1' )] = p;
      } );
      Object.keys( cand ).forEach( function ( key ) {
        var c = cand[key];
        var ok = t.p.need.every( function ( n ) {
          return n.split( '|' ).some( function ( s ) { return has( c.sig, s ); } );
        } );
        var gid;
        var label;
        var id = t.p.id;
        if( !ok||c.list.length<2 ) {
          return;
        }
        if( id==='AXI'&&!t.p.own ) {
          if( has( c.sig, 'acvalid' ) ) {
            id = 'ACE';
          } else if( !has( c.sig, 'awlen' )&&!has( c.sig, 'arlen' ) ) {
            id = 'AXI-Lite';
          }
        }
        label = ( ports.filter( function ( p ) { return p===c.list[0]; } )[0].n.substr( 0, c.pre.length ).replace( /_+$/, '' )+c.suf );
        gid = '{'+( label||id )+'}';
        while( has( grp, gid ) ) {
          gid += "'";
        }
        grp[gid] = mkGroup( gid, label||id.toLowerCase(), id, c.list, t.p.mst.map( function ( s ) { return c.sig[s]; } ).filter( Boolean ) );
        c.list.forEach( function ( p ) { map[p.n] = gid; } );
      } );
    } );
    families.forEach( function ( f ) {
      var cand = {};
      ports.forEach( function ( p ) {
        var m;
        if( has( map, p.n )||p['if'] ) {
          return;
        }
        m = f.re.exec( p.n.toLowerCase() );
        if( m ) {
          cand[m[1]] = cand[m[1]]||[];
          cand[m[1]].push( p );
        }
      } );
      Object.keys( cand ).forEach( function ( pre ) {
        var gid = '{'+pre.replace( /_+$/, '' )+'}';
        if( cand[pre].length<3||has( grp, gid ) ) {
          return;
        }
        grp[gid] = mkGroup( gid, pre.replace( /_+$/, '' ), f.id, cand[pre], cand[pre] );
        cand[pre].forEach( function ( p ) { map[p.n] = gid; } );
      } );
    } );
    return { map: map, grp: grp };
  }

  function mkGroup( gid, label, id, list, keys ) {
    var score = 0;
    keys.forEach( function ( p ) {
      score += p.d==='o' ? 1 : ( p.d==='i' ? -1 : 0 );
    } );
    return { id: gid, label: label, proto: id, list: list, d: score>=0 ? 'o' : 'i' };
  }

  // ------------------------------------------------------------------------
  // design model
  // ------------------------------------------------------------------------
  function Model( D ) {
    var extra = D.ifdefs||{};
    var user = ( extra.protocols||[] ).map( function ( p ) {
      return { id: p.id, sig: p.sig.map( lower ), need: p.need.map( lower ), mst: ( p.initiator||p.need ).map( lower ), pre: p.prefix ? new RegExp( p.prefix ) : null, own: true };
    } );
    this.D = D;
    this.cc = {};
    this.gc = {};
    this.pc = {};
    this.wc = {};
    this.tc = {};
    this.up = null;
    this.hand = {};
    this.used = '{}';
    this.table = sigTable( user.concat( PROTO ) );
    this.fam = ( extra.families||[] ).map( function ( f ) { return { id: f.id, re: new RegExp( f.re ) }; } ).concat( FAMILY );
  }

  Model.prototype.mod = function ( mid ) {
    return this.D.mods[mid];
  };

  Model.prototype.groups = function ( mid ) {
    if( !has( this.gc, mid ) ) {
      this.gc[mid] = group( this.mod( mid ).ports, this.table, this.fam, this.hand[this.mod( mid ).name] );
    }
    return this.gc[mid];
  };

  /** Take over the bundles made by the user from a view state. */
  Model.prototype.use = function ( S ) {
    var self = this;
    var all = S.grp||{};
    var text = JSON.stringify( all );
    if( text===this.used ) {
      return;
    }
    this.used = text;
    this.gc = {};
    this.hand = {};
    // the newest bundle comes first and takes the ports it needs
    Object.keys( all ).reverse().forEach( function ( id ) {
      all[id].at.forEach( function ( a, k ) {
        ( self.hand[a.m] = self.hand[a.m]||[] ).push( { id: id, gid: '{#'+id+( k ? '.'+k : '' )+'}', n: a.n, p: a.p, d: a.d, proto: all[id].proto } );
      } );
    } );
  };

  /** Element level connectivity of one module (independent of the view). */
  Model.prototype.conn = function ( mid ) {
    var self = this;
    var M = this.mod( mid );
    var drv = {};
    var lod = [];
    var ali = {};
    var star = {};
    var E = [];
    var clk = {};
    var rst = {};
    var pd = {};
    if( has( this.cc, mid ) ) {
      return this.cc[mid];
    }
    M.clk.forEach( function ( n ) { clk[n] = 1; } );
    M.rst.forEach( function ( n ) { rst[n] = 1; } );

    function isIf( net ) {
      var s = M.sig[net];
      var b = net.split( '[' )[0];
      return !!( s&&s[1] )||( pd[b]&&!!pd[b]['if'] );
    }
    function addD( net, lo, w, ep ) {
      if( isIf( net ) ) {
        ( star[net] = star[net]||[] ).push( { ep: ep, d: 'o' } );
        return;
      }
      ( drv[net] = drv[net]||[] ).push( { lo: lo, w: w, ep: ep } );
    }
    function addL( net, lo, w, ep ) {
      if( isIf( net ) ) {
        ( star[net] = star[net]||[] ).push( { ep: ep, d: 'i' } );
        return;
      }
      lod.push( { net: net, lo: lo, w: w, ep: ep } );
    }

    M.ports.forEach( function ( p ) { pd[p.n] = p; } );
    M.alias.forEach( function ( a ) {
      ( ali[a[0]] = ali[a[0]]||[] ).push( a );
    } );
    M.ports.forEach( function ( p ) {
      var ep = { t: 'P', p: p.n };
      if( p['if'] ) {
        return;
      }
      if( p.d!=='o' ) {
        addD( p.n, 0, p.w, ep );
      }
      if( p.d!=='i' ) {
        addL( p.n, 0, p.w, ep );
      }
    } );
    M.insts.forEach( function ( inst, i ) {
      var sub = self.mod( inst.m );
      sub.ports.forEach( function ( p ) {
        var c = inst.c[p.n];
        var ep = { t: 'I', i: i, p: p.n };
        if( !c||!c.p ) {
          return;
        }
        c.p.forEach( function ( s ) {
          var w = s.length>4 ? s[4] : s[1];
          if( isIf( s[2] ) ) {
            ( star[s[2]] = star[s[2]]||[] ).push( { ep: ep, d: p.d==='i' ? 'i' : 'o', port: true } );
            return;
          }
          if( p.d!=='i' ) {
            addD( s[2], s[3], w, ep );
          }
          if( p.d!=='o' ) {
            addL( s[2], s[3], w, ep );
          }
        } );
      } );
    } );
    M.regs.forEach( function ( r, i ) {
      r.out.forEach( function ( o ) { addD( o[0], o[1], o[2], { t: 'R', i: i } ); } );
      r['in'].forEach( function ( o ) { addL( o[0], o[1], o[2], { t: 'R', i: i } ); } );
      addL( r.ck[0], r.ck[1], r.ck[2], { t: 'R', i: i, ck: 1 } );
      if( r.rs ) {
        addL( r.rs[0], r.rs[1], r.rs[2], { t: 'R', i: i, rs: 1 } );
      }
    } );
    M.comb.forEach( function ( c, i ) {
      c.out.forEach( function ( o ) { addD( o[0], o[1], o[2], { t: 'C', i: i } ); } );
      c['in'].forEach( function ( o ) { addL( o[0], o[1], o[2], { t: 'C', i: i } ); } );
    } );

    function find( net, lo, w, depth, seen, out ) {
      var key = net+'|'+lo+'|'+w;
      if( depth>64||has( seen, key ) ) {
        return;
      }
      seen[key] = 1;
      ( drv[net]||[] ).forEach( function ( d ) {
        var a = Math.max( lo, d.lo );
        var b = Math.min( lo+w, d.lo+d.w );
        if( a<b ) {
          out.push( { ep: d.ep, net: net, lo: a, w: b-a } );
        }
      } );
      ( ali[net]||[] ).forEach( function ( s ) {
        var a = Math.max( lo, s[1] );
        var b = Math.min( lo+w, s[1]+s[2] );
        if( a<b ) {
          find( s[3], s[4]+a-s[1], b-a, depth+1, seen, out );
        }
      } );
    }
    function cls( e ) {
      if( e.d.ck||clk[e.net] ) {
        return 'clk';
      }
      if( e.d.rs||rst[e.net] ) {
        return 'rst';
      }
      return e.w>1||( M.sig[e.net]&&M.sig[e.net][0]>1 ) ? 'dat' : 'sig';
    }
    lod.forEach( function ( l ) {
      var out = [];
      find( l.net, l.lo, l.w, 0, {}, out );
      l.hit = out.length;
      out.forEach( function ( d ) {
        var e = { s: d.ep, d: l.ep, net: d.net, lnet: l.net, lo: d.lo, w: d.w };
        if( d.ep===l.ep ) {
          return;
        }
        e.cls = cls( e );
        E.push( e );
      } );
    } );
    // SystemVerilog interfaces: one hub, every other user is connected to it
    Object.keys( star ).concat( M.ports.filter( function ( p ) { return !!p['if']; } ).map( function ( p ) { return p.n; } ) ).forEach( function ( net, k, all ) {
      var base = net.split( '[' )[0];
      var own = pd[base]&&pd[base]['if'] ? pd[base] : null;
      var users = star[net]||[];
      var hub;
      if( all.indexOf( net )!==k ) {
        return;
      }
      if( own ) {
        hub = { ep: { t: 'P', p: own.n }, d: own.d==='o' ? 'i' : 'o' };
      } else {
        hub = users.filter( function ( u ) { return u.port&&u.d==='o'; } )[0]||users.filter( function ( u ) { return u.port; } )[0]||users[0];
      }
      users.forEach( function ( u ) {
        var e;
        if( u===hub||u.ep===hub.ep ) {
          return;
        }
        e = { s: hub.ep, d: u.ep, net: net, lnet: net, lo: 0, w: 1, cls: 'bus' };
        if( hub.d==='i' ) {
          e.s = u.ep;
          e.d = hub.ep;
        }
        E.push( e );
      } );
    } );
    // plain wires to or from interface members are not logic: join both ends
    M.comb.forEach( function ( c, i ) {
      var ins = [];
      var outs = [];
      if( c.k!=='wire' ) {
        return;
      }
      E = E.filter( function ( e ) {
        var atS = e.s.t==='C'&&e.s.i===i;
        var atD = e.d.t==='C'&&e.d.i===i;
        var other = atS ? e.d : e.s;
        var isIn;
        if( !atS&&!atD ) {
          return true;
        }
        isIn = e.lnet===c['in'][0][0]||( e.net===c['in'][0][0]&&( !atS||isIf( e.net ) ) );
        if( isIn ) {
          ins.push( { ep: other, e: e } );
        } else {
          outs.push( { ep: other, e: e } );
        }
        return false;
      } );
      ins.forEach( function ( a ) {
        outs.forEach( function ( b ) {
          var big = isIf( a.e.net ) ? b.e : a.e;
          E.push( { s: a.ep, d: b.ep, net: big.net, lnet: b.e.lnet, lo: big.lo, w: big.w, cls: big.cls==='bus' ? 'sig' : big.cls } );
        } );
      } );
    } );
    this.cc[mid] = { E: E, undriven: lod.filter( function ( l ) { return !l.hit; } ) };
    return this.cc[mid];
  };

  /** path array -> { mid, inst, parent } */
  Model.prototype.at = function ( path ) {
    var self = this;
    var top = this.D.tops.filter( function ( t ) { return t[0]===path[0]; } )[0];
    var cur;
    if( !top ) {
      return null;
    }
    cur = { mid: top[1], inst: null, parent: null };
    path.slice( 1 ).every( function ( name ) {
      var hit = self.mod( cur.mid ).insts.filter( function ( i ) { return i.n===name; } )[0];
      cur = hit ? { mid: hit.m, inst: hit, parent: cur.mid } : null;
      return !!cur;
    } );
    return cur;
  };

  // ------------------------------------------------------------------------
  // view state
  // ------------------------------------------------------------------------
  function defaults( D ) {
    return {
      root: [D.tops[0][0]], depth: 1, ex: {}, bbM: {}, bbI: {}
     ,reg: 'none', regSel: {}, comb: false, cloud: true, clk: 'label', rst: 'label'
     ,bundle: true, unb: {}, name: true, width: true, net: true, nc: true
     ,hName: {}, hWidth: {}, hNet: {}, hNetW: {}, hEdge: {}, fan: 0
     ,grp: {}, colK: {}, paint: {}, wire: {}
     ,lay: { gap: 1 }, strict: '', fit: null, flow: null
      // power intent: cells, control signals (line, label), supplies ('', add,
      // only), ground, chosen power state. Constraints: groups on display
     ,upf: false, upc: 'line', sup: '', gnd: false, pw: null
     ,sdc: false, sdk: { clock: true, delay: true, exception: true, global: false }
    };
  }

  function pkey( path ) {
    return path.join( '/' );
  }

  function isBB( M, S, path, mid ) {
    return !!( M.mod( mid ).bb||S.bbM[M.mod( mid ).name]||S.bbI[pkey( path )] );
  }

  function regShown( S, mod, reg ) {
    var k = mod.name+':'+reg.n;
    return has( S.regSel, k ) ? !!S.regSel[k] : S.reg==='all';
  }

  function range( p ) {
    if( p.r ) {
      return p.r;
    }
    return p.w>1 ? '['+( p.w-1 )+':0]' : '';
  }

  function bits( r ) {
    return r[1]-r[0]>1 ? '['+( r[1]-1 )+':'+r[0]+']' : '['+r[0]+']';
  }

  /** Text beside a port according to the display switches. */
  function portText( S, mname, p ) {
    var k = mname+':'+p.key;
    var name = S.name&&!S.hName[k] ? p.name : '';
    var w = S.width&&!S.hWidth[k] ? p.range : '';
    var all = S.hName[mname+':*'];
    var wall = S.hWidth[mname+':*'];
    var t = ( all ? '' : name )+( wall ? '' : w );
    if( p.upf ) {
      return p.name;
    }
    if( p.net&&p.net!==p.name ) {
      t += ( t ? ' ' : '' )+'= '+p.net;
    }
    return t+( p.note ? ( t ? ' ' : '' )+p.note : '' );
  }

  // ------------------------------------------------------------------------
  // view graph
  // ------------------------------------------------------------------------
  function build( M, S ) {
    var nodes = {};
    var ports = {};
    var edges = [];
    var order = [];
    var root;
    var V;

    M.use( S );

    function mkPort( node, key, o ) {
      var id = node.id+'|'+key;
      if( !has( ports, id ) ) {
        o.id = id;
        o.key = key;
        o.node = node.id;
        ports[id] = o;
        node.ports.push( id );
      }
      return ports[id];
    }

    function mkNode( o ) {
      o.ports = o.ports||[];
      o.kids = [];
      nodes[o.id] = o;
      order.push( o.id );
      return o;
    }

    function pid( mid, name ) {
      var mod = M.mod( mid );
      var g = M.groups( mid ).map[name];
      var own = !!g&&!!M.groups( mid ).grp[g].man;
      var found = S.bundle&&g&&!S.unb[mod.name+':'+g];
      return own||found ? g : name;
    }

    function instNode( path, at, parent, pnode ) {
      var mod = M.mod( at.mid );
      var G = M.groups( at.mid );
      var node = mkNode( { id: pkey( path ), kind: 'inst', path: path, mid: at.mid, name: at.inst ? at.inst.n : path[0], mod: mod.name, bb: isBB( M, S, path, at.mid ), unk: !!mod.unk, parent: pnode, pmid: parent, kidsN: mod.insts.length } );
      node.can = !node.bb&&expandable( mod );
      var clk = {};
      var rst = {};
      mod.clk.forEach( function ( n ) { clk[n] = 1; } );
      mod.rst.forEach( function ( n ) { rst[n] = 1; } );
      mod.ports.forEach( function ( p ) {
        var key = pid( at.mid, p.n );
        var c = at.inst ? at.inst.c[p.n] : null;
        var nc = !!( at.inst&&( !c||c.nc ) );
        var tie = c&&c.k ? c.k : '';
        var g = G.grp[key];
        var o;
        if( g&&key!==p.n ) {
          o = mkPort( node, key, { kind: 'bus', name: g.label, range: g.proto ? ' <'+g.proto+'>' : '', d: g.d, cls: 'bus', w: g.list.length, members: g.list, proto: g.proto, man: g.man||'', nc: true } );
          o.nc = o.nc&&nc;
          return;
        }
        if( nc&&!S.nc ) {
          return;
        }
        o = { kind: p['if'] ? 'bus' : 'port', name: p.n, range: p['if'] ? ' <'+p['if']+( p.mp ? '.'+p.mp : '' )+'>' : range( p ), d: p.d, w: p.w, nc: nc, tie: tie, guess: !!p.g, src: p };
        o.cls = p['if'] ? 'bus' : ( clk[p.n] ? 'clk' : ( rst[p.n] ? 'rst' : ( p.w>1 ? 'dat' : 'sig' ) ) );
        if( tie ) {
          o.net = tie;
        }
        mkPort( node, key, o );
      } );
      return node;
    }

    function fill( node, rem ) {
      var mod = M.mod( node.mid );
      var conn = M.conn( node.mid );
      var sub = {};
      var uf = {};
      var cloud = {};
      var agg = {};
      var fan = {};
      var labelled = {};
      node.open = true;
      mod.insts.forEach( function ( inst, i ) {
        var path = node.path.concat( [inst.n] );
        var k = instNode( path, { mid: inst.m, inst: inst }, node.mid, node.id );
        var id = k.id;
        var n = has( S.ex, id ) ? S.ex[id] : rem-1;
        node.kids.push( id );
        sub[i] = k;
        if( n>0&&!k.bb ) {
          if( expandable( M.mod( inst.m ) ) ) {
            fill( k, n );
          }
        }
      } );

      function vis( ep ) {
        if( ep.t==='R' ) {
          return regShown( S, mod, mod.regs[ep.i] );
        }
        return S.comb;
      }
      function eid( ep ) {
        return ep.t+ep.i;
      }
      function top( k ) {
        while( uf[k]!==k ) {
          uf[k] = uf[uf[k]];
          k = uf[k];
        }
        return k;
      }
      mod.regs.forEach( function ( r, i ) {
        if( vis( { t: 'R', i: i } ) ) {
          node.kids.push( mkNode( { id: node.id+'#R'+i, kind: 'reg', name: r.n, w: r.w, reg: r, parent: node.id, mid: node.mid, mod: mod.name } ).id );
        } else {
          uf['R'+i] = 'R'+i;
        }
      } );
      mod.comb.forEach( function ( c, i ) {
        if( S.comb&&c.k!=='wire' ) {
          node.kids.push( mkNode( { id: node.id+'#C'+i, kind: 'comb', name: c.k, comb: c, parent: node.id, mid: node.mid, mod: mod.name } ).id );
        } else if( c['in'].length&&c.k!=='wire' ) {
          uf['C'+i] = 'C'+i;
        }
      } );
      conn.E.forEach( function ( e ) {
        var a = eid( e.s );
        var b = eid( e.d );
        var join = e.cls!=='clk'&&e.cls!=='rst'&&has( uf, a )&&has( uf, b );
        if( join ) {
          uf[top( a )] = top( b );
        }
      } );

      function place( ep, e, asSrc ) {
        var n;
        var key;
        var o;
        if( ep.t==='P' ) {
          return ports[node.id+'|'+pid( node.mid, ep.p )]||null;
        }
        if( ep.t==='I' ) {
          return ports[sub[ep.i].id+'|'+pid( mod.insts[ep.i].m, ep.p )]||null;
        }
        if( vis( ep ) ) {
          n = nodes[node.id+'#'+eid( ep )];
          key = asSrc ? 'q:'+( ep.t==='R' ? '' : e.net ) : ( ep.ck ? 'ck' : ( ep.rs ? 'rs' : 'd:'+e.lnet ) );
          o = { kind: 'pin', name: '', range: '', d: asSrc ? 'o' : 'i', cls: e.cls, w: e.w, pin: ep.ck ? 'ck' : ( ep.rs ? 'rs' : '' ) };
          return mkPort( n, key, o );
        }
        if( !S.cloud||!has( uf, eid( ep ) ) ) {
          return null;
        }
        // clock and reset of hidden logic would only add noise
        if( ep.ck||ep.rs ) {
          return null;
        }
        key = top( eid( ep ) );
        if( !has( cloud, key ) ) {
          cloud[key] = mkNode( { id: node.id+'#G'+key, kind: 'cloud', name: '', parent: node.id, mid: node.mid, mod: mod.name, regs: [], combs: [] } );
          node.kids.push( cloud[key].id );
        }
        return { cloud: cloud[key], src: asSrc, net: e.net, cls: e.cls };
      }

      function whole( g, n ) {
        // hidden logic behind a bundle is still the end of the whole bundle
        var pin = g.a.kind==='pin'||g.b.kind==='pin';
        return pin ? n>1 : g.a.kind===g.b.kind;
      }

      function fromSide( p ) {
        // true when wires leave the drawn port towards the right hand side
        return p.node===node.id ? p.d!=='o' : p.d==='o'||p.d==='io';
      }

      conn.E.forEach( function ( e, i ) {
        var a;
        var b;
        var t;
        var k;
        var lab;
        var own;
        var bus;
        if( S.hEdge[mod.name+':'+e.net] ) {
          return;
        }
        a = place( e.s, e, true );
        b = place( e.d, e, false );
        if( !a||!b ) {
          return;
        }
        if( a.cloud&&b.cloud ) {
          return;
        }
        bus = a.kind==='bus'||b.kind==='bus';
        // bundles are one undirected wire: orient them by the drawn side
        if( bus ) {
          t = a.kind==='bus' ? fromSide( a ) : !fromSide( b );
          if( !t ) {
            t = a;
            a = b;
            b = t;
          }
        }
        if( a.cloud ) {
          a = mkPort( a.cloud, 'q:'+b.id, { kind: 'pin', name: '', range: '', d: 'o', cls: e.cls, w: e.w } );
        }
        if( b.cloud ) {
          b = mkPort( b.cloud, 'd:'+a.id, { kind: 'pin', name: '', range: '', d: 'i', cls: e.cls, w: e.w } );
        }
        if( a.id===b.id ) {
          return;
        }
        lab = e.cls==='clk' ? S.clk : ( e.cls==='rst' ? S.rst : 'line' );
        own = S.wire[mod.name+':'+e.net]||'';
        lab = own||lab;
        if( bus ) {
          lab = 'line';
        }
        k = a.id+'>'+b.id;
        if( !has( agg, k ) ) {
          agg[k] = { a: a, b: b, nets: {}, cls: e.cls, mode: lab, own: own, wmax: 0, bus: bus, lnet: {}, ix: [] };
          fan[a.id] = ( fan[a.id]||0 )+1;
        }
        t = agg[k];
        if( e.cls==='dat'&&!bus ) {
          t.cls = t.cls==='sig' ? 'dat' : t.cls;
        }
        if( has( t.nets, e.net ) ) {
          t.nets[e.net] = [Math.min( t.nets[e.net][0], e.lo ), Math.max( t.nets[e.net][1], e.lo+e.w )];
        } else {
          t.nets[e.net] = [e.lo, e.lo+e.w];
        }
        t.lnet[e.lnet] = 1;
        t.wmax = Math.max( t.wmax, e.w );
        t.ix.push( i );
      } );

      Object.keys( agg ).forEach( function ( k ) {
        var g = agg[k];
        var names = Object.keys( g.nets );
        var mode = g.mode;
        var net = names[0];
        var hub = g.a.node===node.id||g.a.node.indexOf( '#' )<0;
        var txt = '';
        var hk = mod.name+':'+net;
        var wide;
        var many = S.fan>0&&fan[g.a.id]>=S.fan&&!g.bus;
        if( many&&!g.own ) {
          mode = 'label';
        }
        if( g.bus ) {
          g.cls = whole( g, names.length ) ? 'bus' : 'dat';
        }
        if( mode==='hide' ) {
          return;
        }
        if( mode==='label' ) {
          g.b.net = net;
          if( g.a.node!==node.id ) {
            g.a.net = net;
          }
          [g.a, g.b].forEach( function ( p ) { p.word = { k: hk, cls: g.cls }; } );
          return;
        }
        if( S.net&&!labelled[g.a.id] ) {
          if( g.bus ) {
            txt = '';
          } else if( names.length===1&&!S.hNet[hk] ) {
            wide = S.width&&!S.hNetW[hk]&&( M.mod( node.mid ).sig[net]||[1] )[0]>1;
            txt = net+( wide ? bits( g.nets[net] ) : '' );
          } else if( names.length>1 ) {
            txt = names.length+' nets';
          }
          if( hub&&g.a.name===net ) {
            txt = '';
          }
          labelled[g.a.id] = 1;
        }
        edges.push( { id: 'e'+edges.length, a: g.a.id, b: g.b.id, cls: g.cls, nets: g.nets, box: node.id, mod: mod.name, label: txt, ix: g.ix } );
      } );
      Object.keys( uf ).forEach( function ( k ) {
        var c = cloud[top( k )];
        if( c ) {
          c[k.charAt( 0 )==='R' ? 'regs' : 'combs'].push( Number( k.slice( 1 ) ) );
        }
      } );
    }

    root = instNode( S.root, M.at( S.root ), null, null );
    fill( root, Math.max( 1, has( S.ex, root.id ) ? S.ex[root.id] : S.depth ) );
    // a register or logic node may have only one connected side
    V = { nodes: nodes, ports: ports, edges: edges, order: order, root: root.id };
    if( S.sdc&&M.C ) {
      RW.timing( M, S, V );
    }
    if( S.upf&&M.U ) {
      RW.power( M, S, V );
    }
    colour( M, S, V );
    return V;
  }

  function expandable( mod ) {
    return mod.insts.length>0||mod.regs.length>0||( mod.comb.length>0||mod.alias.length>0 );
  }

  // ------------------------------------------------------------------------
  // bundles made by the user
  // ------------------------------------------------------------------------
  var HANDS = ['AXI', 'AXI-Lite', 'ACE', 'AXI-Stream', 'APB', 'AHB', 'ATB', 'CHI', 'Q-Channel', 'P-Channel'];

  /** Ports that are wired directly to each other in a module: 'P|name' for its
      own ports, 'index|name' for ports of the blocks inside. */
  Model.prototype.peers = function ( mid ) {
    var out = {};
    if( has( this.pc, mid ) ) {
      return this.pc[mid];
    }
    function key( ep ) {
      return ep.t==='P' ? 'P|'+ep.p : ( ep.t==='I' ? ep.i+'|'+ep.p : '' );
    }
    this.conn( mid ).E.forEach( function ( e ) {
      var a = key( e.s );
      var b = key( e.d );
      if( a&&b ) {
        ( out[a] = out[a]||[] ).push( b );
        ( out[b] = out[b]||[] ).push( a );
      }
    } );
    this.pc[mid] = out;
    return out;
  };

  /** Where a module is used: [[outer module, index of the block], ...] */
  Model.prototype.users = function ( mid ) {
    var self = this;
    if( !this.up ) {
      this.up = {};
      Object.keys( this.D.mods ).forEach( function ( x ) {
        self.mod( x ).insts.forEach( function ( inst, i ) {
          ( self.up[inst.m] = self.up[inst.m]||[] ).push( [x, i] );
        } );
      } );
    }
    return this.up[mid]||[];
  };

  /** Modules with the same name (one module with different parameters). */
  Model.prototype.same = function ( mid ) {
    var self = this;
    var name = this.mod( mid ).name;
    return Object.keys( this.D.mods ).filter( function ( x ) { return self.mod( x ).name===name; } );
  };

  /** The blocks that take over a set of ports: directly wired, port by port.
      Returns [{ mid, p: names, d: side of the bundle there }] */
  Model.prototype.across = function ( mid, list, d ) {
    var self = this;
    var out = [];

    // x: module that holds the wires, own: key of the block with the ports
    function look( x, own ) {
      var peers = self.peers( x );
      var hit = {};
      list.forEach( function ( n ) {
        ( peers[own+'|'+n]||[] ).forEach( function ( k ) {
          var cut = k.indexOf( '|' );
          var who = k.slice( 0, cut );
          if( who!==own ) {
            hit[who] = hit[who]||{};
            hit[who][k.slice( cut+1 )] = 1;
          }
        } );
      } );
      Object.keys( hit ).forEach( function ( who ) {
        var got = Object.keys( hit[who] );
        // the bundle turns between two blocks, not at the edge of a block
        var turn = own!=='P'&&who!=='P';
        // nearly all signals must arrive, or it is a different interface
        if( got.length>=Math.max( 2, Math.ceil( 0.75*list.length ) )&&got.length<=list.length ) {
          out.push( { mid: who==='P' ? x : self.mod( x ).insts[who].m, p: got, d: turn ? ( d==='o' ? 'i' : 'o' ) : d } );
        }
      } );
    }
    look( mid, 'P' );
    this.users( mid ).forEach( function ( u ) { look( u[0], String( u[1] ) ); } );
    return out;
  };

  /** Common beginning of some names, cut back to a name boundary. */
  function prefix( list ) {
    var s = list[0]||'';
    list.forEach( function ( n ) {
      while( n.indexOf( s )!==0 ) {
        s = s.slice( 0, -1 );
      }
    } );
    if( !list.every( function ( n ) { return /[_\d.\]]$/.test( s )||n===s; } ) ) {
      s = s.replace( /[^_\d.\]]+$/, '' );
    }
    return s.replace( /[_.]+$/, '' );
  }

  /** First part of a name, up to a separator: signals of one interface share it. */
  function head( net ) {
    return ( /^[^_\d.[]+[_\d.]/.exec( net )||[''] )[0];
  }

  /** The blocks that a wire joins, seen through cells of the UPF in its way.
      Null for a wire that ends at such a cell. */
  function ends( V, e ) {
    var near = [e.a, e.b].filter( function ( p ) { return V.nodes[V.ports[p].node].kind==='iso'&&V.ports[p].key==='n'; } )[0];
    var far;
    var next;
    function through( pid ) {
      var n = V.nodes[V.ports[pid].node];
      return n.kind==='iso' ? V.ports[n.at].node : n.id;
    }
    if( near ) {
      far = V.ports[near].node+'|f';
      next = V.edges.filter( function ( x ) { return x.a===far||x.b===far; } )[0];
      return next ? ends( V, next ) : null;
    }
    return { box: e.box, a: through( e.a ), b: through( e.b ) };
  }

  /** Blocks of a view that are joined by several single wires: at least three,
      or a request and its answer (structures). Several interfaces between the
      same blocks are listed one by one as well. */
  function pairs( V ) {
    var at = {};
    var out = [];
    function pin( pid ) {
      var n = V.nodes[V.ports[pid].node];
      return V.ports[n.kind==='iso' ? n.at : pid];
    }
    V.edges.forEach( function ( e ) {
      var a = pin( e.a );
      var b = pin( e.b );
      var blocks = V.nodes[a.node].kind==='inst'&&V.nodes[b.node].kind==='inst'&&a.node!==b.node;
      var done = ( a.kind==='bus'&&b.kind==='bus' )||e.cls==='clk'||e.cls==='rst'||!!e.upf;
      var both = [a.node, b.node].sort();
      var k = both.join( '>' );
      if( !blocks||done ) {
        return;
      }
      at[k] = at[k]||{ box: e.box, a: both[0], b: both[1], nets: [], way: {} };
      at[k].nets = at[k].nets.concat( Object.keys( e.nets ) );
      at[k].way[a.node] = 1;
    } );
    Object.keys( at ).map( function ( k ) { return at[k]; } ).sort( function ( p, q ) { return q.nets.length-p.nets.length; } ).forEach( function ( q ) {
      var part = {};
      if( q.nets.length+Object.keys( q.way ).length<4 ) {
        return;
      }
      q.nets.forEach( function ( n ) { ( part[head( n )] = part[head( n )]||[] ).push( n ); } );
      Object.keys( part ).sort( function ( x, y ) { return part[y].length-part[x].length; } ).forEach( function ( h ) {
        var some = h!==''&&part[h].length>=3&&part[h].length<q.nets.length;
        if( some ) {
          out.push( { box: q.box, a: q.a, b: q.b, nets: part[h], head: h } );
        }
      } );
      out.push( { box: q.box, a: q.a, b: q.b, nets: q.nets, head: '' } );
    } );
    return out;
  }

  /** All signals between two blocks of one level, with the ports at both ends. */
  function links( M, S, box, a, b ) {
    var V = build( M, Object.assign( {}, S, { fan: 0, hEdge: {}, wire: {}, clk: 'hide', rst: 'hide', upf: false, sdc: false } ) );
    var list = V.edges.filter( function ( e ) {
      var p = V.ports[e.a].node;
      var q = V.ports[e.b].node;
      var fits = ( p===a&&q===b )||( p===b&&q===a );
      return e.box===box&&fits;
    } ).map( function ( e ) {
      var fwd = V.ports[e.a].node===a;
      var p = V.ports[fwd ? e.a : e.b];
      var q = V.ports[fwd ? e.b : e.a];
      var nets = Object.keys( e.nets );
      var bus = p.kind==='bus'&&q.kind==='bus';
      var w = nets.reduce( function ( s, n ) { return s+e.nets[n][1]-e.nets[n][0]; }, 0 );
      return { id: e.a+'>'+e.b, nets: nets, out: fwd, w: w, bus: bus, a: p.id, b: q.id, name: bus ? p.name+p.range : ( nets.length>1 ? nets.length+' nets' : nets[0] ) };
    } );
    // in the order of the source code: known bundles, then the ports of a block
    var home = [a, b].filter( function ( id ) { return V.nodes[id]&&V.nodes[id].kind==='inst'; } )[0];
    var rank = {};
    if( home ) {
      M.mod( V.nodes[home].mid ).ports.forEach( function ( p, i ) { rank[p.n] = i; } );
    }
    list.forEach( function ( q ) {
      var p = V.ports[home===a ? q.a : q.b];
      q.at = q.bus||!p||!p.src ? -1 : rank[p.src.n];
    } );
    list.sort( function ( p, q ) { return p.at-q.at; } );
    return { V: V, box: box, a: a, b: b, list: list };
  }

  // words in the names of signals, ports and types that tell the kind
  var WORDS = [['AXI-Stream', /axis|axi_?st/], ['AXI-Lite', /axi_?l(ite)?(_|\b)|lite/], ['AXI', /axi/], ['APB', /apb/], ['AHB', /ahb/]];

  /** First guess for the kind of a bundle and the block it starts from. */
  function guess( L, picks ) {
    var names = [];
    var kind = '';
    var from = '';
    var hand;
    var adr;
    var like;
    var out = { adr: 0, req: 0, dat: 0, all: 0 };
    var sides = {};
    var ends = {};
    var said = {};

    function some( re ) {
      return names.some( function ( n ) { return re.test( n ); } );
    }
    picks.forEach( function ( q ) {
      var words = q.nets.slice();
      var hit;
      ['a', 'b'].forEach( function ( k ) {
        var p = L.V.ports[q[k]];
        if( p.members&&p.proto ) {
          ends[p.id] = { k: k, p: p, n: ( ends[p.id] ? ends[p.id].n : 0 )+1 };
        }
        words.push( p.name, p.src&&p.src.t ? p.src.t.replace( /^.*(\.|::)/, '' ) : '' );
      } );
      hit = WORDS.filter( function ( w ) { return w[1].test( words.join( ' ' ).toLowerCase() ); } )[0];
      if( hit ) {
        said[hit[0]] = ( said[hit[0]]||0 )+1;
      }
      q.nets.forEach( function ( n ) {
        var low = n.toLowerCase();
        var dir = q.out ? 1 : -1;
        names.push( low );
        out.all += dir*q.w;
        out.adr += /adr|addr/.test( low ) ? dir : 0;
        out.req += /req/.test( low ) ? dir : 0;
        out.dat += /dat/.test( low ) ? dir*q.w : 0;
        if( /dat/.test( low ) ) {
          sides[dir] = 1;
        }
      } );
    } );
    // most signals end at one known interface: the other end is the same kind
    Object.keys( ends ).forEach( function ( id ) {
      var e = ends[id];
      if( !kind&&2*e.n>picks.length ) {
        kind = e.p.proto;
        // at the edge of the outer block the bundle is seen from inside
        from = ( e.p.d==='o' )===( L[e.k]!==L.box ) ? e.k : ( e.k==='a' ? 'b' : 'a' );
      }
    } );
    hand = some( /vld|valid|req/ )&&some( /rdy|ready|ack|gnt/ );
    adr = names.filter( function ( n ) { return /adr|addr/.test( n ); } ).length;
    like = {
      'AHB': some( /htrans/ )
     ,'APB': adr===1&&some( /sel(x|\d+)?$/ )&&some( /en(able)?$/ )
     ,'AXI': adr>0&&hand&&some( /re?sp/ )&&some( /le?n|la?st|burst/ )
     ,'AXI-Lite': adr===2&&hand&&some( /re?sp/ )
     ,'AXI-Stream': adr===0&&hand&&Object.keys( sides ).length===1
    };
    WORDS.forEach( function ( w ) {
      if( !kind&&2*( said[w[0]]||0 )>picks.length ) {
        kind = w[0];
      }
    } );
    kind = kind||Object.keys( like ).filter( function ( k ) { return like[k]; } )[0]||'';
    if( !from ) {
      from = ( out.adr||out.req||out.dat||out.all )>=0 ? 'a' : 'b';
    }
    return { proto: kind, from: from };
  }

  /** Make a bundle. L: result of links(), picks: the chosen part of L.list,
      o: { name, proto, col, from: 'a'|'b', far: follow it to other blocks } */
  function bind( M, S, L, picks, o ) {
    var at = [];
    var seen = {};
    var queue = [];
    var taken = {};

    function add( mid, list, d ) {
      var name = M.mod( mid ).name;
      var k = name+':'+list.slice().sort().join();
      if( has( seen, k ) ) {
        return;
      }
      seen[k] = 1;
      at.push( { m: name, p: list, d: d } );
      M.same( mid ).forEach( function ( x ) { queue.push( { mid: x, p: list, d: d } ); } );
    }
    function label( a ) {
      var use = [o.name, prefix( a.p )].filter( Boolean );
      var n = 2;
      taken[a.m] = taken[a.m]||{};
      M.same( Object.keys( M.D.mods ).filter( function ( x ) { return M.mod( x ).name===a.m; } )[0] ).forEach( function ( x ) {
        var g = M.groups( x ).grp;
        Object.keys( g ).forEach( function ( k ) {
          // a known interface that gives up its ports frees its name
          if( g[k].list.some( function ( p ) { return a.p.indexOf( p.n )<0; } ) ) {
            taken[a.m][g[k].label] = 1;
          }
        } );
      } );
      use = use.filter( function ( t ) { return !has( taken[a.m], t ); } );
      while( !use.length ) {
        if( !has( taken[a.m], o.name+'_'+n ) ) {
          use.push( o.name+'_'+n );
        }
        n += 1;
      }
      taken[a.m][use[0]] = 1;
      return use[0];
    }

    M.use( S );
    ['a', 'b'].forEach( function ( k ) {
      var n = L.V.nodes[L[k]];
      var list = [];
      var whole = {};
      picks.forEach( function ( q ) {
        var p = L.V.ports[q[k]];
        ( p.members||( p.src ? [p.src] : [] ) ).forEach( function ( m ) {
          if( list.indexOf( m.n )<0 ) {
            list.push( m.n );
          }
        } );
        whole[p.members ? p.key : ''] = 1;
      } );
      // a side that already is one known interface keeps its own name
      var known = Object.keys( whole ).length===1&&!has( whole, '' );
      var open = n.kind==='inst'&&list.length>1&&!known;
      if( !open ) {
        return;
      }
      // the outer block is seen from inside, so there the direction turns
      add( n.mid, list, ( k===o.from )===( L[k]!==L.box ) ? 'o' : 'i' );
    } );
    while( o.far&&queue.length ) {
      ( function ( q ) {
        M.across( q.mid, q.p, q.d ).forEach( function ( r ) {
          var map = M.groups( r.mid ).map;
          if( !r.p.some( function ( n ) { return has( map, n ); } ) ) {
            add( r.mid, r.p, r.d );
          }
        } );
      }( queue.shift() ) );
    }
    at.forEach( function ( a ) { a.n = label( a ); } );
    return { name: o.name, proto: o.proto, col: o.col||'', far: !!o.far, at: at };
  }

  /** Bundles of a view state that still have ports of their own. */
  function alive( M, S ) {
    var out = {};
    M.use( S );
    Object.keys( M.D.mods ).forEach( function ( x ) {
      var g;
      if( has( M.hand, M.mod( x ).name ) ) {
        g = M.groups( x ).grp;
        Object.keys( g ).forEach( function ( k ) {
          if( g[k].man ) {
            out[g[k].man] = 1;
          }
        } );
      }
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // colours
  // ------------------------------------------------------------------------
  /** Where a net of a module goes: { net: { n: other names, i: [[block, port]] } }
      Only connections that lie completely on the net are followed, and an
      assignment only as a new name: one source for several names is a fork. */
  Model.prototype.wires = function ( mid ) {
    var mod = this.mod( mid );
    var out = {};
    var forks = {};

    function width( net ) {
      return ( mod.sig[net]||[1] )[0];
    }
    function at( net ) {
      out[net] = out[net]||{ n: [], i: [] };
      return out[net];
    }
    if( has( this.wc, mid ) ) {
      return this.wc[mid];
    }
    mod.alias.forEach( function ( a ) {
      forks[a[3]] = ( forks[a[3]]||[] ).concat( forks[a[3]]&&forks[a[3]].indexOf( a[0] )>=0 ? [] : [a[0]] );
    } );
    mod.alias.forEach( function ( a ) {
      if( forks[a[3]].length>1 ) {
        return;
      }
      if( a[2]===width( a[0] ) ) {
        at( a[3] ).n.push( a[0] );
      }
      if( a[2]===width( a[3] ) ) {
        at( a[0] ).n.push( a[3] );
      }
    } );
    mod.insts.forEach( function ( inst, i ) {
      Object.keys( inst.c ).forEach( function ( p ) {
        var c = inst.c[p];
        var one = only( c );
        if( one&&one.w===c.w ) {
          at( one.net ).i.push( [i, p] );
        }
      } );
    } );
    this.wc[mid] = out;
    return out;
  };

  /** The net a port is connected to, if it is a single one: { net, w } */
  function only( c ) {
    var net;
    var plain = c&&c.p&&c.p.length&&!c.x;
    if( !plain ) {
      return null;
    }
    net = c.p[0][2];
    if( c.p.some( function ( s ) { return s[2]!==net; } ) ) {
      return null;
    }
    return { net: net, w: c.p.reduce( function ( s, q ) { return s+q[1]; }, 0 ) };
  }

  /** All names of a signal in the whole design: { 'path|net': 1 }
      seeds: [[path array, net], ...] */
  Model.prototype.trace = function ( seeds ) {
    var self = this;
    var id = JSON.stringify( seeds );
    var out = {};
    var stack = seeds.slice();
    var places = {};
    var cur;

    function where( path ) {
      var k = pkey( path );
      if( !has( places, k ) ) {
        places[k] = self.at( path );
      }
      return places[k];
    }
    function visit( path, net ) {
      var here = where( path );
      var k = pkey( path )+'|'+net;
      var go;
      var up;
      var mod;
      if( !here||has( out, k ) ) {
        return;
      }
      out[k] = 1;
      go = self.wires( here.mid )[net];
      if( go ) {
        go.n.forEach( function ( n ) { stack.push( [path, n] ); } );
        go.i.forEach( function ( q ) { stack.push( [path.concat( [self.mod( here.mid ).insts[q[0]].n] ), q[1]] ); } );
      }
      up = here.inst ? only( here.inst.c[net] ) : null;
      if( up ) {
        mod = self.mod( here.parent );
        if( ( mod.sig[up.net]||[1] )[0]===up.w ) {
          stack.push( [path.slice( 0, -1 ), up.net] );
        }
      }
    }
    if( has( this.tc, id ) ) {
      return this.tc[id];
    }
    while( stack.length ) {
      cur = stack.pop();
      visit( cur[0], cur[1] );
    }
    this.tc[id] = out;
    return out;
  };

  /** Kind of a port or a wire, as offered in the colour list. */
  function kindOf( p ) {
    if( p.kind!=='bus' ) {
      return p.cls;
    }
    return p.src ? p.src['if'] : p.proto||'bus';
  }

  /** Give ports and wires the colours of the view state. */
  function colour( M, S, V ) {
    var tint = {};
    var any = false;
    var hand = {};

    function dye( seeds, col ) {
      var hit = M.trace( seeds );
      any = true;
      Object.keys( hit ).forEach( function ( k ) { tint[k] = col; } );
    }
    // half of the members decide for a bundle
    function most( keys ) {
      var n = 0;
      var col = '';
      keys.forEach( function ( k ) {
        if( has( tint, k ) ) {
          n += 1;
          col = tint[k];
        }
      } );
      return n>0&&2*n>=keys.length ? col : '';
    }
    V.order.forEach( function ( id ) {
      V.nodes[id].ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        var col = p.man ? S.grp[p.man].col : '';
        if( col ) {
          hand[p.man] = ( hand[p.man]||[] ).concat( p.members.map( function ( m ) { return [V.nodes[id].path, m.n]; } ) );
        }
      } );
    } );
    Object.keys( hand ).forEach( function ( g ) { dye( hand[g], S.grp[g].col ); } );
    Object.keys( S.paint ).forEach( function ( k ) { dye( spread( S.paint[k].s ), S.paint[k].col ); } );
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      n.ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        var names = p.members||( p.src ? [p.src] : [] );
        p.tint = any&&n.kind==='inst' ? most( names.map( function ( m ) { return id+'|'+m.n; } ) ) : '';
        p.type = kindOf( p );
        p.col = p.tint||S.colK[p.type]||p.ckc||'';
      } );
    } );
    V.edges.forEach( function ( e ) {
      var a = V.ports[e.a];
      var b = V.ports[e.b];
      var ends = a.tint||b.tint||'';
      var bus = a.kind==='bus' ? a : b;
      var col = ends;
      e.type = e.cls;
      // the port decides for a bundle, the net itself for a single signal
      if( any&&e.cls!=='bus' ) {
        col = most( Object.keys( e.nets ).map( function ( n ) { return e.box+'|'+n; } ) )||ends;
      }
      if( e.cls==='bus' ) {
        // the end with an own colour decides when the two ends differ
        e.type = b.kind==='bus'&&S.colK[b.type]&&!S.colK[bus.type] ? b.type : bus.type;
      }
      e.tint = col;
      e.col = col||S.colK[e.type]||( e.cls==='clk' ? a.ckc||b.ckc||'' : '' );
    } );
  }

  /** [[path, [nets]], ...] as a list of single nets. */
  function spread( list ) {
    return list.reduce( function ( all, q ) { return all.concat( q[1].map( function ( n ) { return [q[0], n]; } ) ); }, [] );
  }

  /** The signals behind a wire or a port, in the form of S.paint[..].s */
  function signals( M, V, hit ) {
    var e;
    var p;
    var n;
    var names;
    var inst;
    var outer = {};
    var foreign;
    if( hit.t==='e' ) {
      e = V.edges.filter( function ( q ) { return q.id===hit.id; } )[0];
      return e&&!e.upf ? [[V.nodes[e.box].path, Object.keys( e.nets )]] : [];
    }
    p = V.ports[hit.id];
    n = p ? V.nodes[p.node] : null;
    // what the UPF adds is no signal of the RTL
    foreign = !n||n.kind!=='inst'||p.upf;
    if( foreign ) {
      return [];
    }
    names = ( p.members||[p.src] ).map( function ( q ) { return q.n; } );
    inst = M.at( n.path ).inst;
    if( inst ) {
      // a port can join several nets of the level above
      names.forEach( function ( q ) {
        ( inst.c[q]&&inst.c[q].p||[] ).forEach( function ( s ) { outer[s[2]] = 1; } );
      } );
    }
    return [[n.path, names]].concat( Object.keys( outer ).length ? [[n.path.slice( 0, -1 ), Object.keys( outer )]] : [] );
  }

  /** What is on display: { kind: number of wires and ports } */
  function kinds( V ) {
    var out = {};
    V.edges.forEach( function ( e ) { out[e.type] = ( out[e.type]||0 )+1; } );
    Object.keys( V.ports ).forEach( function ( k ) {
      var p = V.ports[k];
      if( p.kind!=='pin' ) {
        out[p.type] = out[p.type]||0;
      }
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // texts and quality of a figure
  // ------------------------------------------------------------------------
  /** Number of columns a text takes: Japanese characters are wider. */
  function cols( s ) {
    var n = s.length;
    var i;
    for( i=0; i<s.length; i++ ) {
      n += s.charCodeAt( i )>0x2e7f ? 0.66 : 0;
    }
    return n;
  }

  /** Room for the text of a port. A supply changes its text with the state. */
  function room( p ) {
    return Math.max( cols( p.text ), p.room ? cols( p.text )-cols( p.name )+p.room : 0 );
  }

  /** Lines in a block. most: with the longest text that a state can bring */
  function title( n, most ) {
    var line;
    if( n.kind==='inst' ) {
      line = n.name===n.mod ? '' : n.mod;
      if( n.pd ) {
        line += ( line ? ' ' : '' )+( most ? domText( Object.assign( {}, n, { pw: 'off' } ) ) : domText( n ) );
      }
      return line ? [n.name, line] : [n.name];
    }
    if( n.kind==='iso' ) {
      return [cellText( n ), n.name+( n.hits.length>1 ? ' +'+( n.hits.length-1 ) : '' )].concat( n.ctl||[] );
    }
    if( n.kind==='psw' ) {
      return [n.name, most ? 'power switch' : { on: 'ON', off: 'OFF', '?': '?' }[n.on]||'power switch'].concat( n.ctl||[] );
    }
    if( n.kind==='ret' ) {
      return [n.name, 'FF '+n.ret[0].n+' / '+n.ret[0].w+' bit'].concat( n.ctl||[] );
    }
    if( n.kind==='reg' ) {
      return [n.name+( n.w>1 ? '['+( n.w-1 )+':0]' : '' )];
    }
    if( n.kind==='comb' ) {
      return [n.name==='assign' ? shortExpr( n.comb.tx ) : n.name];
    }
    return ['logic', 'FF '+n.regs.length+' / comb '+n.combs.length].concat( n.ret ? ['RET '+n.ret.reduce( function ( s, q ) { return s+q.n; }, 0 )] : [] ).concat( n.ctl||[] );
  }

  /** Power domain of a block, with ON or OFF when a state is chosen. */
  function domText( n ) {
    return n.pd.n+( n.pdn ? ' +'+n.pdn : '' )+( { on: ' ON', off: ' OFF', '?': ' ?' }[n.pw]||'' );
  }

  /** What a cell at the border of a domain does: 'ISO 0 5/21', 'LS' */
  function cellText( n ) {
    var kinds = [];
    var clamp = [];
    var most = 0;
    n.hits.forEach( function ( h ) {
      var c = h.k==='ISO' ? RU.clampOf( h.s ) : '';
      if( kinds.indexOf( h.k )<0 ) {
        kinds.push( h.k );
      }
      if( c&&clamp.indexOf( c )<0 ) {
        clamp.push( c );
      }
    } );
    kinds.forEach( function ( k ) {
      most = Math.max( most, n.hits.filter( function ( h ) { return h.k===k; } ).reduce( function ( s, h ) { return s+h.list.length; }, 0 ) );
    } );
    return kinds.join( '+' )+( clamp.length ? ' '+clamp.join( ',' ) : '' )+( n.of>1 ? ' '+most+'/'+n.of : '' );
  }

  function shortExpr( t ) {
    var e = t.replace( /^[^=]*=\s*/, '' );
    return e.length>22 ? e.slice( 0, 21 )+'\u2026' : e;
  }

  /** Text beside every port of the view. */
  function texts( V, S ) {
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      n.ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        p.text = n.kind==='inst' ? portText( S, n.mod, p ) : '';
      } );
    } );
  }

  /** Crossings (every point once), straight wires, bends and wire length. */
  function score( V, G ) {
    var H = [];
    var W = [];
    var bends = 0;
    var flat = 0;
    var len = 0;
    var seen = {};
    V.edges.forEach( function ( e ) {
      ( G.e[e.id] ? G.e[e.id].pts : [] ).forEach( function ( pts ) {
        var i;
        bends += pts.length-2;
        flat += pts.length===2 ? 1 : 0;
        for( i=1; i<pts.length; i++ ) {
          len += Math.abs( pts[i][0]-pts[i-1][0] )+Math.abs( pts[i][1]-pts[i-1][1] );
          if( Math.abs( pts[i][1]-pts[i-1][1] )<0.5 ) {
            H.push( [Math.min( pts[i][0], pts[i-1][0] ), Math.max( pts[i][0], pts[i-1][0] ), pts[i][1], e.a] );
          } else {
            W.push( [Math.min( pts[i][1], pts[i-1][1] ), Math.max( pts[i][1], pts[i-1][1] ), pts[i][0], e.a] );
          }
        }
      } );
    } );
    W.sort( function ( a, b ) { return a[2]-b[2]; } );
    H.forEach( function ( h ) {
      var lo = 0;
      var hi = W.length;
      var mid;
      var inside;
      while( lo<hi ) {
        mid = ( lo+hi )>>1;
        if( W[mid][2]<=h[0]+0.5 ) {
          lo = mid+1;
        } else {
          hi = mid;
        }
      }
      while( lo<W.length&&W[lo][2]<h[1]-0.5 ) {
        inside = W[lo][0]<h[2]-0.5&&W[lo][1]>h[2]+0.5;
        if( inside&&W[lo][3]!==h[3] ) {
          seen[num( W[lo][2] )+','+num( h[2] )] = 1;
        }
        lo += 1;
      }
    } );
    return { cross: Object.keys( seen ).length, straight: flat, bends: bends, len: Math.round( len ) };
  }

  // ------------------------------------------------------------------------
  // SVG and draw.io
  // ------------------------------------------------------------------------
  var COL = { clk: '#12893b', dat: '#1f5fd0', bus: '#1f5fd0', rst: '#1b1d21', sig: '#1b1d21', ctl: '#a21caf', pwr: '#d0312d', gnd: '#57606a' };
  var DARK = '#8b929e'; // supply that is switched off
  var CSS = '.rs text{font-family:"JetBrains Mono",Menlo,Consolas,"DejaVu Sans Mono",monospace;font-size:10px;fill:#1b1d21}'
   +'.rs .t1{font-size:11px;font-weight:700}.rs .t2{fill:#5a606b}'
   +'.rs .box{fill:#fff;stroke:#1b1d21;stroke-width:1.2}.rs .lv1{fill:#f6f7f9}.rs .lv0{fill:#fff}'
   +'.rs .bb{fill:#dfe2e8}.rs .unk{stroke-dasharray:5 3}.rs .cloud{fill:#fbfbfc;stroke:#7a808c;stroke-dasharray:3 2}'
   +'.rs .w{fill:none;stroke-width:1.2}.rs .bus{stroke-width:3}.rs .hit{fill:none;stroke:transparent;stroke-width:10}'
   +'.rs .nl{font-size:9px}.rs .nc{opacity:.45}'
   +'.rs .cell{fill:#fdf6ff;stroke:#a21caf;stroke-width:1.2}.rs .act{fill:#f3c6fb;stroke-width:2.4}.rs .psw{fill:#fff5f5;stroke:#d0312d;stroke-width:1.4}.rs .dead{fill:url(#hatch);stroke:#8b929e}.rs .dark text{fill:#5a606b}'
   +'.rs .pwr{stroke-width:2.6}.rs .cut{stroke-dasharray:7 4}.rs .none{stroke-dasharray:3 4}.rs .hot{stroke-width:2.4}.rs .pd{stroke:none}';

  function esc( s ) {
    return String( s ).replace( /&/g, '&amp;' ).replace( /</g, '&lt;' ).replace( />/g, '&gt;' ).replace( /"/g, '&quot;' );
  }

  function num( v ) {
    return Math.round( v*10 )/10;
  }

  function pointsLeft( p, g ) {
    return ( p.d==='i' )!==( g.side==='W' );
  }

  /** Inputs of logic symbols have no mark and no name, but a small arrow. */
  function arrows( V, G ) {
    var seen = {};
    var out = [];
    V.edges.forEach( function ( e ) {
      var p = V.ports[e.b];
      var g = G.p[e.b];
      var k = p.kind==='pin' ? V.nodes[p.node].kind : '';
      var logic = k!==''&&k!=='reg';
      var big = e.cls==='bus'||e.upf==='pwr';
      var arrow = logic&&g&&!seen[e.b];
      if( arrow ) {
        seen[e.b] = 1;
        out.push( { x: g.x+( g.side==='W' ? g.w : 0 ), y: g.y+g.h/2, w: ( g.side==='W' ? -1 : 1 )*( big ? 9 : 6 ), h: big ? 10 : 6, col: e.pw==='off' ? DARK : e.col||COL[e.cls] } );
      }
    } );
    return out;
  }

  function depthOf( V, n ) {
    var d = 0;
    while( n.parent ) {
      d += 1;
      n = V.nodes[n.parent];
    }
    return d;
  }

  /** A mark points into the block for an input, out of it for an output. */
  function portShape( p, g ) {
    var x = g.x;
    var y = g.y;
    var w = g.w;
    var h = g.h;
    if( p.d!=='io'&&pointsLeft( p, g ) ) {
      return 'M'+num( x+w )+','+num( y )+'h'+-w/2+'l'+-w/2+','+h/2+'l'+w/2+','+h/2+'h'+w/2+'z';
    }
    if( p.d==='io' ) {
      return 'M'+num( x )+','+num( y+h/2 )+'l'+w/2+','+-h/2+'l'+w/2+','+h/2+'l'+-w/2+','+h/2+'z';
    }
    return 'M'+num( x )+','+num( y )+'h'+w/2+'l'+w/2+','+h/2+'l'+-w/2+','+h/2+'h'+-w/2+'z';
  }

  /** Classes of a wire: thick for interfaces and supplies, dashed when its
      timing is not checked or when it carries no power. */
  function wireClass( e ) {
    return ( e.cls==='bus' ? ' bus' : '' )+( e.upf==='pwr' ? ' pwr' : '' )+( e.pw==='off' ? ' none' : '' )+( e.cut ? ' cut' : '' )+( e.on===1 ? ' hot' : '' );
  }

  /** Names of supplies at their source. They depend on the power state, while
      the place of the text does not. */
  function supplies( V ) {
    var out = {};
    V.edges.forEach( function ( e ) {
      if( e.label&&e.room ) {
        out[e.a] = e.label;
      }
    } );
    return out;
  }

  function svgBody( V, G ) {
    var a = [];
    var b = [];
    var c = [];
    var said = supplies( V );
    if( V.pw ) {
      // blocks without power are hatched
      a.push( '<defs><pattern id="hatch" width="7" height="7" patternUnits="userSpaceOnUse" patternTransform="rotate(45)"><rect width="7" height="7" fill="#eceef1"/><path d="M0,0V7" stroke="#c3c8d0" stroke-width="3"/></pattern></defs>' );
    }
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var g = G.n[id];
      var t = title( n );
      var cl = 'box';
      var rx = 0;
      var ck;
      var x;
      var out = [];
      if( n.open&&!n.semi ) {
        cl += ' lv'+depthOf( V, n )%2;
      } else if( n.bb ) {
        cl += ' bb';
      }
      if( n.unk ) {
        cl += ' unk';
      }
      if( n.kind==='comb' ) {
        rx = 9;
      }
      if( n.kind==='cloud' ) {
        rx = 13;
        cl = 'cloud';
      }
      if( n.kind==='iso'||n.kind==='ret' ) {
        rx = 4;
        cl = 'box cell'+( n.on===1 ? ' act' : '' );
      }
      if( n.kind==='psw' ) {
        rx = 4;
        cl = 'box psw'+( n.on==='off' ? ' dead' : '' );
      }
      if( n.pw==='off' ) {
        cl += ' dead';
      }
      out.push( '<g class="nd'+( n.pw==='off' ? ' dark' : '' )+'" data-n="'+esc( id )+'"><rect class="'+cl+'" x="'+num( g.x )+'" y="'+num( g.y )+'" width="'+num( g.w )+'" height="'+num( g.h )+'" rx="'+rx+'"/>' );
      if( n.kind==='inst' ) {
        if( n.pd ) {
          // the domain is a coloured edge and a label behind the module name
          x = g.x+7+( t[1].length-domText( n ).length )*CH;
          out.push( '<rect class="pd" x="'+num( g.x+0.6 )+'" y="'+num( g.y+0.6 )+'" width="'+num( g.w-1.2 )+'" height="3.6" fill="'+n.pdc+'"/><rect class="pd" x="'+num( x-2.5 )+'" y="'+num( g.y+16 )+'" width="'+num( domText( n ).length*CH+5 )+'" height="12" rx="2" fill="'+( n.pw==='off' ? '#d5d9df' : n.pdc )+'"/>' );
        }
        out.push( '<text class="t1" x="'+num( g.x+7 )+'" y="'+num( g.y+13+( n.pd ? 1 : 0 ) )+'">'+esc( t[0] )+'</text>' );
        if( t[1] ) {
          out.push( '<text class="t2" x="'+num( g.x+7 )+'" y="'+num( g.y+25 )+'">'+( n.pd ? esc( t[1].slice( 0, -domText( n ).length ) )+'<tspan style="fill:#1b1d21" x="'+num( x )+'">'+esc( domText( n ) )+'</tspan>' : esc( t[1] ) )+'</text>' );
        }
        if( n.bb ) {
          out.push( '<text class="t2" text-anchor="end" x="'+num( g.x+g.w-6 )+'" y="'+num( g.y+13 )+'">BB</text>' );
        } else if( id!==V.root&&n.can ) {
          out.push( '<g class="tg" data-tg="'+esc( id )+'"><rect x="'+num( g.x+g.w-20 )+'" y="'+num( g.y+5 )+'" width="14" height="14" fill="#fff" stroke="#5a606b"/><path d="M'+num( g.x+g.w-17 )+','+num( g.y+12 )+'h8'+( n.open&&!n.semi ? '' : 'm-4,-4v8' )+'" stroke="#1b1d21" fill="none"/></g>' );
        }
      } else if( n.kind==='reg' ) {
        out.push( '<text class="t1" x="'+num( g.x+10 )+'" y="'+num( g.y+13 )+'">'+esc( t[0] )+'</text>' );
        // the clock mark sits on the clock pin
        ck = G.p[id+'|ck'];
        if( ck ) {
          out.push( '<path d="M'+num( g.x )+','+num( ck.y+ck.h/2-4 )+'l7,4l-7,4" fill="none" stroke="'+COL.clk+'"/>' );
        }
        if( n.ret ) {
          // retained while the power is off
          out.push( '<rect x="'+num( g.x+g.w-13 )+'" y="'+num( g.y-5 )+'" width="17" height="11" rx="2" fill="'+COL.ctl+'"/><text x="'+num( g.x+g.w-4.5 )+'" y="'+num( g.y+3.5 )+'" text-anchor="middle" style="fill:#fff;font-size:8px">RET</text>' );
        }
      } else {
        t.forEach( function ( s, i ) {
          out.push( '<text class="'+( i||n.kind==='comb'||n.kind==='cloud' ? 't2' : 't1' )+'" text-anchor="middle" x="'+num( g.x+g.w/2 )+'" y="'+num( g.y+g.h/2+4+( i-( t.length-1 )/2 )*11 )+'">'+esc( s )+'</text>' );
        } );
      }
      out.push( '</g>' );
      a.push( out.join( '' ) );
      n.ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        var q = G.p[pid];
        var west = q.side==='W';
        var col = p.pw==='off' ? DARK : p.col||COL[p.cls];
        var tx;
        var up;
        if( p.kind==='pin' ) {
          return;
        }
        tx = west ? q.x+q.w+3 : q.x-3;
        up = n.open ? -3 : 3.5;
        c.push( '<g class="pt'+( p.nc ? ' nc' : '' )+'" data-p="'+esc( pid )+'"><path d="'+portShape( p, q )+'" fill="'+( p.nc ? '#fff' : col )+'" stroke="'+col+'"/>'
         +( p.text ? '<text x="'+num( tx )+'" y="'+num( q.y+q.h/2+up )+'"'+( west ? '' : ' text-anchor="end"' )+( p.cls==='clk' ? ' style="fill:'+col+'"' : '' )+'>'+esc( p.text )+'</text>' : '' )
         +'<rect x="'+num( west ? q.x-6 : q.x-6-p.text.length*CH )+'" y="'+num( q.y-4 )+'" width="'+num( p.text.length*CH+20 )+'" height="16" fill="transparent"/></g>' );
      } );
    } );
    V.edges.forEach( function ( e ) {
      var g = G.e[e.id];
      var col = e.col||COL[e.cls];
      var d;
      if( !g ) {
        return;
      }
      d = g.pts.map( function ( pts ) {
        return 'M'+pts.map( function ( q ) { return num( q[0] )+','+num( q[1] ); } ).join( 'L' );
      } ).join( '' );
      if( e.pw==='off' ) {
        col = DARK;
      }
      b.push( '<g class="ed" data-e="'+e.id+'"><path class="hit" d="'+d+'"/><path class="w'+wireClass( e )+'" d="'+d+'" stroke="'+col+'"/>'
       +g.dots.map( function ( q ) { return '<circle cx="'+num( q[0] )+'" cy="'+num( q[1] )+'" r="'+( e.cls==='bus' ? 4 : ( e.upf==='pwr' ? 3.6 : 2.6 ) )+'" fill="'+col+'"/>'; } ).join( '' )
       +g.lab.map( function ( l ) { return '<text class="nl" x="'+num( l.x+3 )+'" y="'+num( l.y+9 )+'" style="fill:'+col+'">'+esc( said[e.a]||l.t )+'</text>'; } ).join( '' )+'</g>' );
    } );
    arrows( V, G ).forEach( function ( q ) {
      b.push( '<path class="ar" d="M'+num( q.x )+','+num( q.y )+'l'+q.w+','+-q.h/2+'v'+q.h+'z" fill="'+q.col+'"/>' );
    } );
    return { a: a.join( '' ), b: b.join( '' ), c: c.join( '' ) };
  }

  /** page: { mm: [width, height] } gives the picture that paper size. */
  function svgFile( V, G, page ) {
    var s = svgBody( V, G );
    var w = page&&page.mm ? page.mm[0]+'mm' : Math.ceil( G.w );
    var h = page&&page.mm ? page.mm[1]+'mm' : Math.ceil( G.h );
    return '<svg xmlns="http://www.w3.org/2000/svg" width="'+w+'" height="'+h+'" viewBox="0 0 '+Math.ceil( G.w )+' '+Math.ceil( G.h )+'"><style>'+CSS+'</style><rect width="100%" height="100%" fill="#fff"/><g class="rs">'+s.a+s.b+s.c+'</g></svg>';
  }

  /** page: draw one page that has exactly the size of the figure. */
  function drawio( V, G, name, page ) {
    var out = [];
    var n = 2;
    var said = supplies( V );

    function cell( value, style, x, y, w, h ) {
      out.push( '<mxCell id="'+n+'" value="'+esc( value )+'" style="'+style+'" vertex="1" parent="1"><mxGeometry x="'+num( x )+'" y="'+num( y )+'" width="'+num( w )+'" height="'+num( h )+'" as="geometry"/></mxCell>' );
      n += 1;
    }
    V.order.forEach( function ( id ) {
      var nd = V.nodes[id];
      var g = G.n[id];
      var extra = nd.kind==='iso'||nd.kind==='ret'||nd.kind==='psw';
      var fill = nd.bb ? '#dfe2e8' : ( extra ? ( nd.on===1 ? '#f3c6fb' : ( nd.kind==='psw' ? '#fff5f5' : '#fdf6ff' ) ) : '#ffffff' );
      var round = nd.kind==='comb'||nd.kind==='cloud'||extra ? '1' : '0';
      var dead = nd.pw==='off'||nd.on==='off';
      var dash = nd.unk||nd.kind==='cloud'||dead ? 'dashed=1;' : '';
      var line = nd.kind==='psw' ? COL.pwr : ( extra ? COL.ctl : '#000000' );
      if( extra ) {
        // several short lines in the middle of the symbol
        cell( title( nd ).join( '\n' ), 'rounded=1;arcSize=10;whiteSpace=nowrap;html=0;align=center;verticalAlign=middle;fontSize=9;strokeColor='+( dead ? DARK : line )+';fillColor='+( dead ? '#e5e7eb' : fill )+';'+dash, g.x, g.y, g.w, g.h );
        return;
      }
      cell( title( nd ).join( ' : ' ), 'rounded='+round+';whiteSpace=nowrap;html=0;align=left;verticalAlign=top;spacingLeft=4;fontSize=11;fontStyle=1;strokeColor='+line+';fillColor='+( dead ? '#e5e7eb' : fill )+';'+dash, g.x, g.y, g.w, g.h );
      if( nd.pd ) {
        cell( '', 'rounded=0;html=0;strokeColor=none;fillColor='+nd.pdc+';', g.x+1, g.y+1, g.w-2, 4 );
      }
    } );
    V.edges.forEach( function ( e ) {
      var col = e.pw==='off' ? DARK : e.col||COL[e.cls];
      var dash = e.cut||e.pw==='off' ? 'dashed=1;' : '';
      ( G.e[e.id] ? G.e[e.id].pts : [] ).forEach( function ( pts ) {
        var p0 = pts[0];
        var p1 = pts[pts.length-1];
        out.push( '<mxCell id="'+n+'" value="" style="endArrow=none;html=0;rounded=0;strokeColor='+col+';strokeWidth='+( e.cls==='bus' ? 3 : ( e.upf==='pwr' ? 2.5 : 1 ) )+';'+dash+'" edge="1" parent="1"><mxGeometry relative="1" as="geometry"><mxPoint x="'+num( p0[0] )+'" y="'+num( p0[1] )+'" as="sourcePoint"/><mxPoint x="'+num( p1[0] )+'" y="'+num( p1[1] )+'" as="targetPoint"/><Array as="points">'
         +pts.slice( 1, -1 ).map( function ( q ) { return '<mxPoint x="'+num( q[0] )+'" y="'+num( q[1] )+'"/>'; } ).join( '' )+'</Array></mxGeometry></mxCell>' );
        n += 1;
      } );
      ( G.e[e.id] ? G.e[e.id].dots : [] ).forEach( function ( q ) {
        cell( '', 'ellipse;html=0;strokeColor=none;fillColor='+col+';', q[0]-3, q[1]-3, 6, 6 );
      } );
      ( G.e[e.id] ? G.e[e.id].lab : [] ).forEach( function ( l ) {
        cell( said[e.a]||l.t, 'text;html=0;align=left;verticalAlign=middle;fontSize=9;fontColor='+col+';', l.x, l.y, l.w, l.h );
      } );
    } );
    arrows( V, G ).forEach( function ( q ) {
      cell( '', 'triangle;'+( q.w>0 ? 'direction=west;' : '' )+'html=0;strokeColor=none;fillColor='+q.col+';', Math.min( q.x, q.x+q.w ), q.y-q.h/2, Math.abs( q.w ), q.h );
    } );
    V.order.forEach( function ( id ) {
      V.nodes[id].ports.forEach( function ( pid ) {
        var p = V.ports[pid];
        var g = G.p[pid];
        var west = g.side==='W';
        var tw = p.text ? p.text.length*CH+8 : 0;
        var col = p.pw==='off' ? DARK : p.col||COL[p.cls];
        if( p.kind==='pin' ) {
          return;
        }
        cell( '', ( p.d==='io' ? 'rhombus' : 'triangle'+( pointsLeft( p, g ) ? ';direction=west' : '' ) )+';html=0;strokeColor='+col+';fillColor='+( p.nc ? '#ffffff' : col )+';', g.x, g.y, g.w, g.h );
        if( p.text ) {
          cell( p.text, 'text;html=0;fontSize=10;fontFamily=Courier New;verticalAlign=middle;align='+( west ? 'left' : 'right' )+';', west ? g.x+g.w : g.x-tw, g.y-4-( V.nodes[id].open ? 6 : 0 ), tw, 16 );
        }
      } );
    } );
    return '<mxfile host="rtlsch"><diagram name="'+esc( name )+'"><mxGraphModel dx="800" dy="600" grid="0" '+( page ? 'page="1" pageScale="1" pageWidth="'+Math.ceil( G.w )+'" pageHeight="'+Math.ceil( G.h )+'"' : 'page="0"' )+'><root><mxCell id="0"/><mxCell id="1" parent="0"/>'+out.join( '' )+'</root></mxGraphModel></diagram></mxfile>';
  }

  return {
    Model: Model, domText: domText, cellText: cellText, cols: cols, room: room, defaults: defaults, build: build, texts: texts, title: title, score: score, svgBody: svgBody, svgFile: svgFile
   ,drawio: drawio, CSS: CSS, COL: COL, pkey: pkey, isBB: isBB, regShown: regShown, expandable: expandable, ends: ends, pairs: pairs, head: head, links: links, guess: guess, bind: bind, alive: alive, prefix: prefix, kinds: kinds, signals: signals, spread: spread, HANDS: HANDS, bits: bits, esc: esc, has: has, group: group, sigTable: sigTable, PROTO: PROTO, FAMILY: FAMILY
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RC;
}
