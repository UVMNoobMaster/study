/* rtlsch panes : what the page says about power intent and constraints.
   bar()     options below the tool bar
   power()   tab for domains, power states and strategies
   timing()  tab for clocks, delays and exceptions
   All functions return HTML. Elements with data-st="upf:3,4" choose
   statements, those with data-pw="row:0:2" a power state. No DOM access. */
var RP = ( function () {
  'use strict';

  var esc = RC.esc;
  var join = RU.join;
  var uniq = RU.uniq;
  var MOST = 200;   // entries of a list
  var WAY = { on: 'ON', off: 'OFF', '?': '?' };

  function last( path ) {
    return path[path.length-1];
  }

  function chip( v ) {
    return v ? '<em class="pw '+( { on: 'yes', off: 'no' }[v]||'un' )+'">'+WAY[v]+'</em>' : '';
  }

  /** Name of a domain, a supply or a strategy, unique in the design. */
  function nm( x ) {
    return esc( x.show||x.n );
  }

  function dot( col ) {
    return '<i class="dot" style="background:'+col+'"></i>';
  }

  /** An entry that chooses statements when it is clicked. */
  function item( src, ids, head, text, more ) {
    return '<button class="li" data-st="'+src+':'+ids.join( ',' )+'"><span><b>'+head+'</b>'+( text ? '<small>'+text+'</small>' : '' )+'</span>'+( more||'' )+'</button>';
  }

  function limit( list, fn ) {
    return list.slice( 0, MOST ).map( fn ).join( '' )+( list.length>MOST ? '<p class="note">ほか '+( list.length-MOST )+' 件</p>' : '' );
  }

  function part( title, body ) {
    return body ? '<h3>'+title+'</h3>'+body : '';
  }

  /** Where a statement stands: 'soc_top.upf:12' */
  function place( T, st ) {
    return T.files[st.f] ? T.files[st.f].s+':'+st.a : '';
  }

  function warnings( T, src ) {
    if( !T.warns.length ) {
      return '';
    }
    return '<h3>'+src.toUpperCase()+' の確認事項 ('+T.warns.length+')</h3>'+limit( T.warns, function ( w ) {
      return '<button class="li warn" data-ln="'+src+':'+w.f+':'+w.a+'"><span>'+esc( w.m )+'<small>'+esc( T.files[w.f] ? T.files[w.f].s+':'+w.a : '' )+'</small></span></button>';
    } );
  }

  /** Statements with their explanation. */
  function list( M, src, ids, most ) {
    var T = src==='upf' ? M.U : M.C;
    var seen = {};
    var all = ids.map( function ( i ) { return T.stmts[i]; } );
    var out;
    // the same text for several statements is said once
    all = all.filter( function ( st ) {
      var k = st.n+'|'+st.say;
      if( seen[k] ) {
        return false;
      }
      seen[k] = 1;
      return true;
    } );
    out = all.slice( 0, most ).map( function ( st ) {
      return '<button class="li" data-st="'+src+':'+st.id+'"><span><b>'+esc( st.n )+'</b> <code>'+esc( place( T, st ) )+'</code><small>'+esc( st.say||'' )+'</small></span></button>';
    } ).join( '' );
    return out+( all.length>most ? '<p class="note">ほか '+( all.length-most )+' 件は記述のタブで順に見られます。</p>' : '' );
  }

  /** The chosen statements in full. */
  function chosen( M, src, ids ) {
    var T = src==='upf' ? M.U : M.C;
    return ids.slice( 0, 20 ).map( function ( i ) {
      var st = T.stmts[i];
      return '<div class="stm"><p><b>'+esc( st.n )+'</b> <code>'+esc( place( T, st ) )+'</code></p>'+( st.say ? '<p>'+esc( st.say )+'</p>' : '' )+( st.more ? '<p class="note">'+esc( st.more )+'</p>' : '' )+st.bad.map( function ( b ) { return '<p class="bad">'+esc( b )+'</p>'; } ).join( '' )+'</div>';
    } ).join( '' )+( ids.length>20 ? '<p class="note">ほか '+( ids.length-20 )+' 文</p>' : '' );
  }

  // ------------------------------------------------------------------------
  // power states
  // ------------------------------------------------------------------------
  function picked( S ) {
    return S.pw ? ( S.pw.t==='row' ? 'row:'+S.pw.tab+':'+S.pw.row : 'fsm' ) : '';
  }

  /** Names of the state machines, as short as they can be told apart: by the
      block, by the generate block in it, or by the register. */
  function names( U ) {
    var ways = [
      function ( m ) { return last( m.p ); }
     ,function ( m ) { return m.f.r.replace( /\.[^.]*$/, '' ); }
     ,function ( m ) { return last( m.p )+'.'+m.f.r; }
     ,function ( m ) { return m.n; }
    ];
    var way = ways.filter( function ( w ) { return U.fsm.map( w ).filter( uniq ).length===U.fsm.length; } )[0];
    return U.fsm.map( way||ways[3] );
  }

  function stateOf( S, m ) {
    var at = S.pw&&S.pw.t==='fsm' ? S.pw.at : {};
    var i = Object.prototype.hasOwnProperty.call( at, m.id ) ? at[m.id] : RU.start( m );
    return i<m.f.st.length ? i : RU.start( m );
  }

  /** Rows of the state tables that a state of the RTL agrees with. */
  function fits( U, res ) {
    var n = U.tabs.reduce( function ( s, t ) { return s+t.rows.length; }, 0 );
    var hit = U.match( res );
    if( !n ) {
      return '';
    }
    return hit.length ? '<span class="fit">'+esc( hit.map( function ( h ) { return h.n; } ).filter( uniq ).join( ', ' ) )+'</span>' : '<span class="fit bad" title="UPF の状態表に、この電源の組合せはありません">表に無い組合せ</span>';
  }

  function menuOf( M, S ) {
    var U = M.U;
    var cur = picked( S );
    var name = names( U );
    var out = '<label for="osta">電源状態</label><select id="osta" data-op="pw"><option value="">指定しない</option>';
    U.tabs.forEach( function ( t, i ) {
      out += '<optgroup label="UPF の状態表 '+esc( t.n )+'">'+t.rows.map( function ( r, j ) {
        var v = 'row:'+i+':'+j;
        return '<option value="'+v+'"'+( v===cur ? ' selected' : '' )+'>'+esc( r.n )+'</option>';
      } ).join( '' )+'</optgroup>';
    } );
    if( U.fsm.length ) {
      out += '<optgroup label="RTL のステートマシン"><option value="fsm"'+( cur==='fsm' ? ' selected' : '' )+'>RTL の状態で指定</option></optgroup>';
    }
    out += '</select>';
    if( cur==='fsm' ) {
      out += U.fsm.slice( 0, 4 ).map( function ( m, k ) {
        var at = stateOf( S, m );
        return '<label title="'+esc( m.n )+'">'+esc( name[k] )+' <select data-op="at" data-m="'+esc( m.id )+'">'+m.f.st.map( function ( s, i ) { return '<option value="'+i+'"'+( i===at ? ' selected' : '' )+'>'+esc( s[0] )+'</option>'; } ).join( '' )+'</select></label>';
      } ).join( '' )+( U.fsm.length>4 ? '<span class="note">ほか '+( U.fsm.length-4 )+' 個は「電源」タブで選択</span>' : '' );
    }
    if( S.pw&&U.evaluate( S.pw ) ) {
      out += outcome( U, S );
    }
    return out;
  }

  /** What the chosen state means, in one line. */
  function outcome( U, S ) {
    var res = U.evaluate( S.pw );
    var off = Object.keys( res.dom ).filter( function ( k ) { return res.dom[k]==='off'; } ).map( function ( k ) { return U.doms[k].show; } );
    var open = Object.keys( res.dom ).filter( function ( k ) { return res.dom[k]==='?'; } ).map( function ( k ) { return U.doms[k].show; } );
    var text = off.length ? off.join( ', ' )+' が OFF' : ( open.length ? '' : 'すべて ON' );
    return '<span class="res">'+esc( text+( open.length ? ( text ? '、' : '' )+open.join( ', ' )+' は不明' : '' ) )+'</span>'+( S.pw.t==='fsm' ? ' '+fits( U, res ) : '' );
  }

  function seg( k, cur, opts ) {
    return '<span class="seg">'+opts.map( function ( o ) {
      return '<button data-op="'+k+'" data-v="'+o[0]+'" aria-pressed="'+( cur===o[0] )+'">'+o[1]+'</button>';
    } ).join( '' )+'</span>';
  }

  function check( k, v, on, text ) {
    return '<label class="ck"><input type="checkbox" data-op="'+k+'" data-v="'+v+'"'+( on ? ' checked' : '' )+'>'+text+'</label>';
  }

  /** Options for what is drawn of UPF and SDC. */
  function bar( M, S ) {
    var out = '';
    if( S.upf&&M.U ) {
      out += '<div class="og"><b>UPF</b>'+seg( 'sup', S.sup, [['', '信号'], ['add', '信号と電源'], ['only', '電源だけ']] )
        +( S.sup==='only' ? '' : check( 'upc', '', S.upc==='line', '制御信号の線' ) )+( S.sup ? check( 'gnd', '', S.gnd, 'GND' ) : '' )+menuOf( M, S )+'</div>';
    }
    if( S.sdc&&M.C ) {
      out += '<div class="og"><b>SDC</b>'+[['clock', 'クロック'], ['delay', '入出力遅延'], ['exception', '例外と固定値'], ['global', '負荷など']].map( function ( q ) {
        return check( 'sdk', q[0], S.sdk[q[0]], q[1] );
      } ).join( '' )+'</div>';
    }
    return out;
  }

  function stateTable( M, S, t, i ) {
    var U = M.U;
    var cur = picked( S );
    var rows = t.rows.map( function ( r, j ) { return U.evaluate( { t: 'row', tab: i, row: j } ); } );
    var doms = Object.keys( U.doms );
    return '<h3>電源状態 (UPF の状態表 '+esc( t.n )+')</h3><div class="tw"><table class="ps"><tr><th>状態</th>'+doms.map( function ( k ) { return '<th title="'+esc( U.short( k ) )+'">'+nm( U.doms[k] )+'</th>'; } ).join( '' )+'</tr>'+t.rows.map( function ( r, j ) {
      var v = 'row:'+i+':'+j;
      return '<tr data-pw="'+v+'"'+( v===cur ? ' class="cur"' : '' )+'><td><button class="lk">'+esc( r.n )+'</button></td>'+doms.map( function ( k ) { return '<td>'+chip( rows[j].dom[k] )+'</td>'; } ).join( '' )+'</tr>';
    } ).join( '' )+'</table></div>';
  }

  /** States of one machine with the control signals and domains they decide. */
  function machine( M, S, m, name ) {
    var U = M.U;
    var now = S.pw&&S.pw.t==='fsm' ? S.pw.at : {};
    var res = m.f.st.map( function ( s, i ) {
      var at = Object.assign( {}, now );
      at[m.id] = i;
      return U.evaluate( { t: 'fsm', at: at } );
    } );
    function varies( get ) {
      return res.some( function ( r ) { return get( r )!==get( res[0] ); } );
    }
    var sigs = Object.keys( res[0].sig ).filter( function ( k ) { return varies( function ( r ) { return r.sig[k]; } ); } );
    var doms = Object.keys( res[0].dom ).filter( function ( k ) { return varies( function ( r ) { return r.dom[k]; } ); } );
    var cur = S.pw&&S.pw.t==='fsm' ? stateOf( S, m ) : -1;
    var text = {};
    // the same signal can be known by several names
    function same( a, b ) {
      return name1( a )===name1( b )&&res.every( function ( r ) { return r.sig[a]===r.sig[b]; } );
    }
    // as the UPF writes it, an index in the RTL may count from 1
    function name1( k ) {
      return last( ( text[k]||k ).split( /[\/|]/ ) );
    }
    function bit( v ) {
      return '<td class="v'+( v===1 ? ' one' : '' )+'">'+( v===null ? '?' : v )+'</td>';
    }
    U.ctl.forEach( function ( c ) { text[U.id( c.s )] = text[U.id( c.s )]||c.s.t; } );
    sigs = sigs.filter( function ( k, i ) { return !sigs.slice( 0, i ).some( function ( q ) { return same( q, k ); } ); } );
    return '<h4>'+esc( name )+' <small>'+esc( m.n )+'</small></h4><div class="tw"><table class="ps"><tr><th>状態</th>'
      +doms.map( function ( k ) { return '<th>'+nm( U.doms[k] )+'</th>'; } ).join( '' )
      +sigs.map( function ( k ) {
        var twice = sigs.filter( function ( q ) { return name1( q )===name1( k ); } ).length>1;
        return '<th title="'+esc( U.short( k ) )+'">'+esc( twice ? U.short( k ).replace( '|', '/' ) : name1( k ) )+'</th>';
      } ).join( '' )+( U.tabs.length ? '<th>状態表</th>' : '' )+'</tr>'
      +m.f.st.map( function ( s, i ) {
        var next = m.f.nx[i].map( function ( q ) { return m.f.st[q][0]; } ).join( ', ' );
        return '<tr data-pw="at:'+esc( m.id )+':'+i+'"'+( i===cur ? ' class="cur"' : '' )+' title="次の状態: '+esc( next||'-' )+'"><td><button class="lk">'+esc( s[0] )+'</button></td>'
          +doms.map( function ( k ) { return '<td>'+chip( res[i].dom[k] )+'</td>'; } ).join( '' )
          +sigs.map( function ( k ) { return bit( res[i].sig[k] ); } ).join( '' )
          +( U.tabs.length ? '<td>'+fits( U, res[i] )+'</td>' : '' )+'</tr>';
      } ).join( '' )+'</table></div>'
      +( m.f.un ? '<p class="note">リセットから到達しない状態: '+esc( m.f.un.join( ', ' ) )+'</p>' : '' )
      +( m.f.cut ? '<p class="note">組合せが多いため、途中までの抽出です。</p>' : '' );
  }

  // ------------------------------------------------------------------------
  // tab for power intent
  // ------------------------------------------------------------------------
  /** Way of a supply from its terminal: 'VDD_CPU_SW ← SW_CPU ← VDD_CORE' */
  function chain( U, r, depth ) {
    var from = r.from[0];
    var text = esc( r.show+( r.v!==null&&!r.gnd ? ' '+r.v+' V' : '' ) );
    if( !from||depth>5 ) {
      return text;
    }
    return text+' ← '+nm( from )+( from.ins[0] ? ' ← '+chain( U, U.rail( from.ins[0].k ), depth+1 ) : '' );
  }

  /** Test inputs that were taken as inactive. */
  function assumed( U ) {
    var q = U.assumed();
    var list = Object.keys( q ).sort().map( function ( k ) { return '<code>'+esc( k )+' = '+q[k]+'</code>'; } );
    return list.length ? '<p class="note">テスト用の信号は、動作していないものとして扱っています: '+list.join( ', ' )+'</p>' : '';
  }

  /** Control signals that no state machine of the RTL explains. */
  function unknown( M ) {
    var U = M.U;
    var lost = ( M.D.meta||{} ).nofsm||[];
    var list = U.ctl.filter( function ( c ) { return !U.behind( c.s ).length; } ).map( function ( c ) { return c.s.t; } ).filter( uniq );
    if( !list.length ) {
      return '';
    }
    return '<p class="note">値を決めるステートマシンが RTL から見つからない制御信号: '+list.slice( 0, 8 ).map( function ( t ) { return '<code>'+esc( t )+'</code>'; } ).join( ', ' )+( list.length>8 ? ' ほか '+( list.length-8 )+' 本' : '' )+'。電源の ON/OFF は「不明」になります。'
      +( lost.length ? '抽出できなかったモジュール: '+esc( lost.join( ', ' ) )+'。' : '' )
      +( ( M.D.late||{} ).upf ? 'この UPF は画面で読み込んだものです。rtlsch.py に --upf を付けて作り直すと、見つかることがあります。' : '' )+'</p>';
  }

  function power( M, S ) {
    var U = M.U;
    var state = S.pw ? U.evaluate( S.pw ) : null;
    var name = names( U );
    var h = '';
    var doms = Object.keys( U.doms );

    function strategy( s, more ) {
      return item( 'upf', s.st, nm( s ), esc( ( U.stmts[last( s.st )]||{} ).say||'' ).replace( /^[^:]*: /, '' ), more||'' );
    }
    if( !S.upf ) {
      h += '<div class="btns"><button class="go" data-on="upf">UPF を図に反映する</button></div>';
    }
    if( U.at ) {
      h += '<p class="note">テストベンチ用の UPF として読みました。<code>'+esc( U.at.join( '/' ) )+'</code> が、この図の '+esc( last( U.F.root ) )+' です。</p>';
    }
    h += U.tabs.map( function ( t, i ) { return stateTable( M, S, t, i ); } ).join( '' );
    if( U.fsm.length ) {
      h += '<h3>RTL の状態</h3><p class="note">UPF の制御信号を作っているステートマシンを RTL から抽出しました。行を選ぶと、その状態の電源を図に示します。</p>'+assumed( U )+U.fsm.slice( 0, 4 ).map( function ( m, i ) { return machine( M, S, m, name[i] ); } ).join( '' );
      if( U.fsm.length>4 ) {
        h += '<details'+( U.fsm.slice( 4 ).some( function ( m ) { return S.pw&&S.pw.t==='fsm'&&stateOf( S, m )!==RU.start( m ); } ) ? ' open' : '' )+'><summary>ほか '+( U.fsm.length-4 )+' 個</summary>'+U.fsm.slice( 4 ).map( function ( m, i ) { return machine( M, S, m, name[i+4] ); } ).join( '' )+'</details>';
      }
    }
    if( U.ctl.length ) {
      h += ( U.fsm.length ? '' : '<h3>RTL の状態</h3>' )+unknown( M );
    }
    if( S.pw ) {
      h += '<div class="btns"><button data-pw="">状態の指定をやめる</button></div>';
    }
    h += part( '電源ドメイン', limit( doms, function ( k ) {
      var d = U.doms[k];
      return '<button class="li" data-st="upf:'+d.st.join( ',' )+'">'+dot( RW.domColour( d ) )+'<span><b>'+nm( d )+'</b><small>'+chain( U, d.rail, 0 )+'<br>'+esc( d.els.slice( 0, 6 ).map( function ( p ) { return p.length>U.F.root.length ? U.short( p.join( '/' ) ) : last( p ); } ).join( ', ' )+( d.els.length>6 ? ' ほか '+( d.els.length-6 )+' 個' : '' ) )+'</small></span>'+( state ? chip( state.dom[k] ) : '' )+'</button>';
    } ) );
    h += part( 'パワースイッチ', limit( U.sw, function ( s ) {
      var out = s.outs[0] ? U.rail( s.outs[0].k ) : null;
      return strategy( s, state&&out ? chip( state.rail[out.id] ) : '' );
    } ) );
    h += part( 'アイソレーション', limit( U.iso, function ( s ) {
      var v = state ? state.iso[s.full] : undefined;
      return strategy( s, v===1 ? '<em class="pw hot">固定中</em>' : '' );
    } ) );
    h += part( 'リテンション', limit( U.ret, function ( s ) { return strategy( s ); } ) );
    h += part( 'レベルシフタ', limit( U.ls, function ( s ) { return strategy( s ); } ) );
    h += warnings( U, 'upf' );
    return h;
  }

  // ------------------------------------------------------------------------
  // tab for timing constraints
  // ------------------------------------------------------------------------
  var REL = { async: '非同期', excl: '同時に動かない', fp: 'false path', mcp: 'multicycle', max: '最大遅延', min: '最小遅延' };

  function relations( C ) {
    var all = Object.keys( C.clocks );
    var out = [];
    all.forEach( function ( a, i ) {
      all.slice( i+1 ).forEach( function ( b ) {
        var x = C.relation( a, b );
        var y = C.relation( b, a );
        function say( q ) {
          return q.map( function ( r ) { return REL[r.k]+( r.k==='mcp' ? ' '+r.v : ( r.k==='max'||r.k==='min' ? ' '+RS.num( r.v )+' ns' : '' ) )+( r.hold&&!r.setup ? ' (hold)' : '' ); } ).filter( uniq ).join( ', ' );
        }
        var ids = x.concat( y ).map( function ( r ) { return r.st; } ).filter( uniq );
        if( say( x )===say( y ) ) {
          out.push( { t: a+' ↔ '+b, s: say( x ), ids: ids } );
          return;
        }
        out.push( { t: a+' → '+b, s: say( x ), ids: x.map( function ( r ) { return r.st; } ).filter( uniq ) } );
        out.push( { t: b+' → '+a, s: say( y ), ids: y.map( function ( r ) { return r.st; } ).filter( uniq ) } );
      } );
    } );
    return out;
  }

  /** Delays that are equal for several ports share an entry. */
  function delays( C ) {
    var by = {};
    Object.keys( C.io ).forEach( function ( k ) {
      var port = k.split( '|' )[2];
      var set = {};
      C.io[k].forEach( function ( q ) {
        var g = q.dir+'|'+q.clk;
        set[g] = set[g]||{ dir: q.dir, clk: q.clk, max: null, min: null, st: [] };
        set[g].max = q.max===null ? set[g].max : q.max;
        set[g].min = q.min===null ? set[g].min : q.min;
        set[g].st.push( q.st );
      } );
      Object.keys( set ).forEach( function ( g ) {
        var id = [g, set[g].max, set[g].min].join( '|' );
        by[id] = by[id]||{ q: set[g], ports: [], st: [] };
        by[id].ports.push( port );
        by[id].st = by[id].st.concat( set[g].st );
      } );
    } );
    return Object.keys( by ).map( function ( k ) { return by[k]; } );
  }

  function span( q ) {
    var hi = q.max===null ? '' : '最大 '+RS.num( q.max )+' ns';
    var lo = q.min===null ? '' : '最小 '+RS.num( q.min )+' ns';
    return [hi, lo].filter( Boolean ).join( ' / ' );
  }

  function timing( M, S ) {
    var C = M.C;
    var h = '';
    var clocks = Object.keys( C.clocks );
    var fix = Object.keys( C.fix );
    if( !S.sdc ) {
      h += '<div class="btns"><button class="go" data-on="sdc">SDC を図に反映する</button></div>';
    }
    h += part( 'クロック', limit( clocks, function ( n ) {
      var c = C.clocks[n];
      var more = [c.per ? '周期 '+RS.num( c.per )+' ns' : '周期が不明', c.gen ? ( c.gen.master||'?' )+' から作る' : '', c.src.length ? C.names( c.src ) : '仮想クロック', c.unc&&c.unc.setup!==undefined ? 'ばらつき '+RS.num( c.unc.setup )+' ns' : ''].filter( Boolean ).join( '、' );
      return '<button class="li" data-st="sdc:'+c.st+'">'+dot( RW.clockColour( C, n ) )+'<span><b>'+esc( n )+'</b><small>'+esc( more )+'</small></span><em class="fr">'+RS.freq( c.per )+'</em></button>';
    } ) );
    h += part( 'クロック間の経路', limit( clocks.length>1 ? relations( C ) : [], function ( r ) {
      return r.ids.length ? item( 'sdc', r.ids, esc( r.t ), esc( r.s ) ) : '<p class="li no"><span><b>'+esc( r.t )+'</b><small>指定なし (同期として確認される)</small></span></p>';
    } ) );
    h += part( '入出力遅延', limit( delays( C ), function ( g ) {
      return item( 'sdc', g.st.filter( uniq ), esc( ( g.q.dir==='in' ? '入力 ' : '出力 ' )+span( g.q ) ), esc( ( g.q.clk ? g.q.clk+': ' : '' )+g.ports.slice( 0, 4 ).join( ', ' )+( g.ports.length>4 ? ' ほか '+( g.ports.length-4 )+' 個' : '' ) ) );
    } ) );
    h += part( '例外', limit( C.exc, function ( x ) {
      var st = C.stmts[x.st];
      return item( 'sdc', [x.st], esc( st.n ), esc( st.say ) );
    } ) );
    h += part( '固定値', limit( fix, function ( k ) { return item( 'sdc', [C.fix[k].st], esc( C.stmts[C.fix[k].st].n ), esc( C.stmts[C.fix[k].st].say ) ); } ) );
    h += part( 'そのほか', limit( C.stmts.filter( function ( st ) { return st.cat==='global'; } ), function ( st ) { return item( 'sdc', [st.id], esc( st.n ), esc( st.say ) ); } ) );
    h += warnings( C, 'sdc' );
    return h;
  }

  // ------------------------------------------------------------------------
  // details of what the UPF puts into the figure
  // ------------------------------------------------------------------------
  function rows( list ) {
    return '<table>'+list.map( function ( r ) { return '<tr><th>'+r[0]+'</th><td class="wrap">'+r[1]+'</td></tr>'; } ).join( '' )+'</table>';
  }

  /** Value of a control signal in the chosen state. */
  function value( V, q ) {
    var v = V.pw&&V.pw.sig ? V.pw.sig[RU.idOf( q )] : undefined;
    return v===undefined||v===null ? '' : ' <em class="pw '+( v===q.on||( q.on===undefined&&v===1 ) ? 'hot' : 'un' )+'">'+v+'</em>';
  }

  /** Isolation and level shifter cells, retention, power switches. */
  function cell( M, V, n ) {
    var U = M.U;
    var h = '';
    var lev = { on: 'ON', off: 'OFF' };
    if( n.kind==='iso' ) {
      n.hits.forEach( function ( q ) {
        var s = q.s;
        var iso = q.k==='ISO';
        h += '<h3>'+( iso ? 'アイソレーションセル' : 'レベルシフタ' )+' '+nm( s )+'</h3>'+rows( [
          ['ドメイン', s.dom ? nm( s.dom ) : '-']
        ].concat( iso ? [
          ['固定する値', esc( RU.clampOf( s ) )]
         ,['制御信号', ( s.sig||[] ).map( function ( c ) { return '<code>'+esc( c.t )+'</code> が '+c.on+' のとき固定'+value( V, c ); } ).join( '<br>' )||'-']
         ,['セルの電源', s.rail ? chain( U, s.rail, 0 ) : '-']
        ] : [] ).concat( [
          ['置く場所', esc( s.loc||'self (既定)' )]
         ,['接続元のポート', '<code>'+esc( V.ports[n.at] ? join( V.nodes[V.ports[n.at].node].path )+' の '+V.ports[n.at].name : '' )+'</code>']
         ,['対象の信号 ('+q.list.length+( n.of>1 ? ' / '+n.of : '' )+')', '<code>'+esc( q.list.join( ', ' ) )+'</code>']
        ] ) );
      } );
      return h;
    }
    if( n.kind==='psw' ) {
      return '<h3>パワースイッチ '+esc( n.name )+'</h3>'+rows( [
        ['入力の電源', n.sw.ins.map( function ( q ) { return chain( U, U.rail( q.k ), 0 ); } ).join( '<br>' )]
       ,['出力の電源', n.sw.outs.map( function ( q ) { return nm( U.rail( q.k ) ); } ).join( '<br>' )]
       ,['制御信号', n.sw.ctl.map( function ( c ) { return c.sig ? '<code>'+esc( c.sig.t )+'</code>'+value( V, c.sig ) : esc( c.n ); } ).join( '<br>' )]
       ,['ON になる条件', n.sw.on.map( function ( q ) { return '<code>'+esc( q.x )+'</code>'; } ).join( '<br>' )||'-']
       ,['OFF になる条件', n.sw.off.map( function ( q ) { return '<code>'+esc( q.x )+'</code>'; } ).join( '<br>' )||'-']
       ,['つながるドメイン', n.sw.outs.map( function ( q ) { return U.rail( q.k ).doms.map( nm ).join( ', ' ); } ).join( '<br>' )]
      ].concat( lev[n.on] ? [['いまの状態', chip( n.on )]] : [] ) );
    }
    return n.ret.map( function ( q ) {
      var regs = [];
      U.F.each( V.nodes[n.parent].path, function ( path, mod ) {
        mod.regs.forEach( function ( r ) {
          if( U.kept( path, r )===q.s ) {
            regs.push( path.slice( V.nodes[n.parent].path.length ).concat( [r.n] ).join( '/' )+( r.w>1 ? '['+( r.w-1 )+':0]' : '' ) );
          }
        } );
      } );
      return '<h3>リテンション '+nm( q.s )+'</h3>'+rows( [
        ['ドメイン', q.s.dom ? nm( q.s.dom ) : '-']
       ,['保持する電源', q.s.rail ? chain( U, q.s.rail, 0 ) : '-']
      ].concat( ['save', 'restore', 'hold'].filter( function ( k ) { return q.s[k]; } ).map( function ( k ) {
        return [{ save: '保存', restore: '復帰', hold: '保持' }[k], '<code>'+esc( q.s[k].t )+'</code>'+value( V, q.s[k] )];
      } ) ).concat( [['値を保持する FF ('+regs.length+')', '<code>'+esc( regs.slice( 0, 60 ).join( ', ' )+( regs.length>60 ? ' ほか '+( regs.length-60 )+' 個' : '' ) )+'</code>']] ) );
    } ).join( '' );
  }

  /** Terminals of a supply: of the chip, or of the block that the power intent
      is written for. */
  function pads( U, r ) {
    var names = r.pads.map( function ( k ) { return U.short( k.slice( 2 ) ); } );
    return ( names[0].indexOf( '/' )<0 ? 'チップの端子 ' : '端子 ' )+esc( names.join( ', ' ) );
  }

  /** A supply: where it comes from and what it feeds. */
  function supply( M, V, id ) {
    var U = M.U;
    var r = U.rails[id];
    var on = V.pw ? V.pw.rail[id] : '';
    if( !r ) {
      return '';
    }
    return '<h3>'+( r.gnd ? 'グランド ' : '電源 ' )+nm( r )+'</h3>'+rows( [
      ['電圧', r.v===null ? '指定なし' : r.v+' V']
     ,['どこから', r.from.length ? r.from.map( function ( s ) { return 'スイッチ '+nm( s )+' (入力 '+s.ins.map( function ( q ) { return nm( U.rail( q.k ) ); } ).join( ', ' )+')'; } ).join( '<br>' ) : ( r.pads.length ? pads( U, r ) : 'UPF に供給元の記述なし' )]
     ,['ドメイン', r.doms.map( nm ).join( ', ' )||'-']
     ,['スイッチの先', r.to.map( function ( s ) { return nm( s )+' → '+s.outs.map( function ( q ) { return nm( U.rail( q.k ) ); } ).join( ', ' ); } ).join( '<br>' )||'-']
     ,['UPF での名前', '<code>'+esc( r.mem.map( function ( k ) { return U.short( k.slice( 2 ) ); } ).filter( uniq ).slice( 0, 12 ).join( ', ' ) )+'</code>']
    ].concat( on ? [['いまの状態', chip( on )]] : [] ) );
  }

  /** A control signal that the UPF adds to the figure. */
  function control( M, V, q ) {
    var U = M.U;
    var src = U.source( q );
    var by = U.behind( q );
    var from = U.seeds( q )[0];
    return '<h3>制御信号 '+esc( last( q.t.split( '/' ) ) )+'</h3>'+rows( [
      ['UPF での名前', '<code>'+esc( q.t )+'</code>'+value( V, q )]
     ,['RTL の信号', from ? '<code>'+esc( from[0].join( '/' )+'.'+from[1]+RF.index( U.netOf( from[0], from[1] )[3], U.widthOf( from[0], from[1] ), from[2] ) )+'</code>' : '見つかりません']
     ,['作っているもの', [
        by.length ? 'ステートマシン '+by.map( function ( m ) { return '<code>'+esc( m.n )+'</code>'; } ).join( ', ' ) : ''
       ,src&&src.x!==undefined ? '<code>'+esc( src.x )+'</code>' : ''
       ,src&&src.v!==undefined ? 'テスト用の入力 <code>'+esc( src.n )+'</code>' : ''
      ].filter( Boolean ).join( '<br>' )||'-']
    ] );
  }

  /** What UPF and SDC say about a block, in a few words. */
  function brief( M, V, n ) {
    var out = [];
    var U = M.U;
    var d = U ? U.domainOf( n.path ) : null;
    var keep = U ? U.keptIn( n.path ) : {};
    var clk = M.C ? M.C.inside( n.path ) : [];
    if( d ) {
      out.push( ['電源ドメイン', dot( RW.domColour( d ) )+nm( d )+' '+chip( V.pw ? V.pw.dom[d.full] : '' )], ['電源', chain( U, d.rail, 0 )] );
    }
    if( Object.keys( keep ).length ) {
      out.push( ['リテンション', Object.keys( keep ).map( function ( k ) { return nm( keep[k].s )+' (FF '+keep[k].n+' 個、'+keep[k].w+' bit)'; } ).join( '<br>' )] );
    }
    if( clk.length ) {
      out.push( ['クロック', clk.map( function ( c ) { return esc( c+' '+RS.freq( M.C.clocks[c].per ) ); } ).join( '<br>' )] );
    }
    return out.length ? '<h3>UPF / SDC</h3>'+rows( out ) : '';
  }

  return { bar: bar, power: power, timing: timing, list: list, chosen: chosen, place: place, cell: cell, supply: supply, control: control, brief: brief, picked: picked, stateOf: stateOf };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RP;
}
