/* rtlsch testbench : what the page tells about the tests of a UVM testbench.
   The figure itself is built like that of any design, because rtlsch.py gives
   components the form of modules. Here are the lists around it. No DOM access.

   D.uvm = { lib, from, dut, more, pool, tests: [ {
     n: name, top: module id of the root, comps: { path: index in pool }
     cfg:  uvm_config_db  [{ s: scope, f: field, t: type, v: value, use: [paths], by, at, db }]
     seq:  sequences      [{ c: class, on: sequencer, up: index of the one above, it: [[item, n]] }]
     over: factory        [{ from, to, path, use, at }]
     reg:  register maps  [{ block, map, on, adapter, at }]
     msg:  checks         [{ k: kind, sev, who, ... }]
     sim:  comparison with print_topology of a log { rows, more, less } } ] } */
var RM = ( function () {
  'use strict';

  var esc = RC.esc;
  var KIND = {
    test: 'テスト', env: '環境 (env)', agent: 'エージェント', driver: 'ドライバ', monitor: 'モニタ', sequencer: 'シーケンサ', vsequencer: '仮想シーケンサ'
   ,scoreboard: 'スコアボード', subscriber: 'サブスクライバ', predictor: 'レジスタのプレディクタ', fifo: 'TLM FIFO', comp: 'コンポーネント', iface: 'インタフェース', root: '最上位'
  };
  var ORIGIN = { own: '自作', uvm: 'UVM ライブラリ', vip: 'VIP' };
  var SEV = { error: 'エラー', warn: '注意', info: '参考' };
  var MOST = 200;  // rows of one list

  /** The test that a view shows. */
  function testOf( D, S ) {
    var list = D.uvm ? D.uvm.tests : [];
    return list.filter( function ( t ) { return t.n===S.test; } )[0]||list[0]||null;
  }

  /** Let the design begin with the root of this test. */
  function apply( D, S ) {
    var t = testOf( D, S );
    if( t ) {
      D.tops[0][1] = t.top;
      D.uvm.flags = flags( t );
    }
    return t;
  }

  /** The components with something to look at: { name: 'error' | 'warn' } */
  function flags( t ) {
    var out = {};
    ( t.msg||[] ).forEach( function ( m ) {
      var worse = !!m.who&&m.sev!=='info'&&out[m.who]!=='error';
      if( worse ) {
        out[m.who] = m.sev;
      }
    } );
    return out;
  }

  function troubles( t ) {
    return ( t.msg||[] ).filter( function ( m ) { return m.sev!=='info'; } );
  }

  /** uvm_test_top.env.agent of the path of a block, '' for other blocks */
  function nameOf( path ) {
    return path.slice( 1 ).join( '.' );
  }

  function infoOf( D, t, path ) {
    var k = t ? t.comps[nameOf( path )] : undefined;
    return k===undefined ? null : D.uvm.pool[k];
  }

  /** Block for uvm_test_top.env.agent, with the port when the name goes on:
      { p: path, o: name of the port }. Names of blocks may hold dots. */
  function find( D, name ) {
    var path = [D.tops[0][0]];
    var mid = D.tops[0][1];
    var rest = name;
    var hit;
    function fits( i ) {
      return rest===i.n||rest.indexOf( i.n+'.' )===0;
    }
    while( rest ) {
      hit = D.mods[mid].insts.filter( fits )[0];
      if( !hit ) {
        break;
      }
      path.push( hit.n );
      mid = hit.m;
      rest = rest.slice( hit.n.length+1 );
    }
    return path.length>1 ? { p: path, o: rest } : null;
  }

  /** Components that use an interface: [[name, entry of vif], ...]
      own: only this component and those inside of it. There the name of the
      interface may lack its beginning. */
  function users( D, t, name, own ) {
    var out = [];
    Object.keys( t ? t.comps : {} ).forEach( function ( k ) {
      var inside = !own||k===own||k.indexOf( own+'.' )===0;
      ( D.uvm.pool[t.comps[k]].vif||[] ).forEach( function ( v ) {
        var fits = v[1]===name||( own&&v[1].slice( -name.length-1 )==='.'+name );
        if( inside&&fits ) {
          out.push( [k, v] );
        }
      } );
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // small parts of lists
  // ------------------------------------------------------------------------
  /** Text that leads to blocks of the figure */
  function to( names, text ) {
    return names.length ? '<button class="lk" data-um="'+esc( names.slice( 0, 24 ).join( '|' ) )+'">'+esc( text )+'</button>' : esc( text );
  }

  /** The last parts of a long path */
  function brief( name ) {
    var p = name.replace( /^uvm_test_top\.?/, '' ).split( '.' );
    return p.length>3 ? '…'+p.slice( -3 ).join( '.' ) : p.join( '.' )||name;
  }

  function table( head, rows ) {
    return '<div class="tw"><table><tr>'+head.map( function ( h ) { return '<th>'+h+'</th>'; } ).join( '' )+'</tr>'+rows.map( function ( r ) {
      return '<tr>'+r.map( function ( c ) { return '<td class="wrap">'+c+'</td>'; } ).join( '' )+'</tr>';
    } ).join( '' )+'</table></div>';
  }

  function uncertain( q ) {
    return q.maybe ? ' <span class="fit">条件しだい</span>' : '';
  }

  function cut( list, render ) {
    return list.slice( 0, MOST ).map( render ).join( '' )+( list.length>MOST ? '<p class="note">ほか '+( list.length-MOST )+' 件。上の欄で絞り込めます</p>' : '' );
  }

  // ------------------------------------------------------------------------
  // checks
  // ------------------------------------------------------------------------
  /** [headline, explanation, names of blocks] of a check */
  function say( t, m ) {
    var e;
    if( m.k==='open' ) {
      return ['ポート '+m.port+' が未接続', '最小接続数 '+m.least+' を満たさないため、UVM は build 後に Connection Error を出します', [m.who]];
    }
    if( m.k==='free' ) {
      return ['ポート '+m.port+' はどこにもつながっていない', m.used ? 'このポートから取り出す記述がありますが、相手のシーケンサがありません' : '接続が必須ではないポートです', [m.who]];
    }
    if( m.k==='novif' ) {
      return ['virtual interface '+m.names.join( ', ' )+' が空のまま', 'connect_phase の後も null です', [m.who]];
    }
    if( m.k==='miss' ) {
      if( m.near.length ) {
        return ['uvm_config_db の get が不一致: '+m.f, '型 '+m.t+' で取り出していますが、設定されているのは '+m.near.map( function ( k ) { return t.cfg[k].t; } ).join( ', ' )+' です。型が違うと取り出せません', [m.who]];
      }
      return ['uvm_config_db に設定がない: '+m.f, '型 '+m.t+' で取り出そうとしています', [m.who]];
    }
    if( m.k==='unused' ) {
      e = t.cfg[m.e];
      return [( e.db ? 'uvm_resource_db' : 'uvm_config_db' )+' の設定が使われない: '+e.f, '範囲 '+e.s+' / 型 '+e.t+' を取り出すコンポーネントがありません', e.by ? [e.by] : []];
    }
    if( m.k==='idle' ) {
      e = t.over[m.o];
      return ['factory の override が効いていない: '+e.from+' → '+e.to, e.path ? '対象 '+e.path+' に当てはまる生成がありません' : 'この型を factory から生成する箇所がありません', []];
    }
    if( m.k==='log' ) {
      return [( m.lv==='fatal' ? 'uvm_fatal' : 'uvm_error' )+' ['+m.id+']', m.tx+( m.ph ? ' ('+m.ph+')' : '' ), m.who ? [m.who] : []];
    }
    return ['途中で打ち切り', '処理が多すぎるため、最後まで追えていません', []];
  }

  function checkRows( t, list, where ) {
    return cut( list, function ( m ) {
      var s = say( t, m );
      var at = m.at||( m.k==='unused' ? t.cfg[m.e].at : ( m.k==='idle' ? t.over[m.o].at : null ) );
      return '<div class="stm"><p><span class="fit'+( m.sev==='error' ? ' bad' : '' )+'">'+SEV[m.sev]+'</span> '+esc( s[0] )+'</p><p class="note">'+esc( s[1] )+'</p>'
        +( s[2].length||at ? '<p class="note">'+s[2].map( function ( n ) { return to( [n], brief( n ) ); } ).join( ' ' )+( at ? ' '+where( at ) : '' )+'</p>' : '' )+'</div>';
    } );
  }

  // ------------------------------------------------------------------------
  // the tab of the testbench
  // ------------------------------------------------------------------------
  function has( text, want ) {
    return !want||text.toLowerCase().indexOf( want.toLowerCase() )>=0;
  }

  function sequences( t, want, where ) {
    var kids = {};
    var out = [];
    ( t.seq||[] ).forEach( function ( q, i ) { ( kids[q.up] = kids[q.up]||[] ).push( i ); } );
    ( function walk( up, depth ) {
      ( kids[up]||[] ).forEach( function ( i ) {
        var q = t.seq[i];
        if( has( q.c+' '+q.on+' '+q.n, want ) ) {
          out.push( { q: q, depth: depth } );
        }
        walk( i, depth+1 );
      } );
    }( -1, 0 ) );
    if( !out.length ) {
      return '<p class="note">'+( want ? '一致するシーケンスはありません' : 'このテストから起動されるシーケンスは見つかりませんでした' )+'</p>';
    }
    return cut( out, function ( o ) {
      var q = o.q;
      var items = q.it.map( function ( v ) { return v[0]; } ).join( ', ' );
      return '<div class="stm sq" style="padding-left:'+( 14*Math.min( o.depth, 6 ) )+'px"><p><b>'+esc( q.c )+'</b>'+( q.x>1 ? ' ×'+q.x : '' )+uncertain( q )+'</p><p class="note">'+( q.on&&q.on!=='?' ? to( [q.on], brief( q.on ) )+' で実行' : ( q.on ? 'シーケンサ不明' : 'シーケンサなし' ) )
        +( items ? '、'+esc( items )+' を送る' : '' )+( q.how==='default_sequence' ? '、default_sequence ('+esc( q.ph )+')' : '' )+( q.at ? ' '+where( q.at ) : '' )+'</p></div>';
    } );
  }

  function settings( t, want, where ) {
    var list = ( t.cfg||[] ).filter( function ( e ) { return has( [e.f, e.t, e.s, e.v].join( ' ' ), want ); } );
    if( !list.length ) {
      return '<p class="note">'+( want ? '一致する設定はありません' : '設定はありません' )+'</p>';
    }
    return cut( list, function ( e ) {
      var use = e.use.map( function ( u ) { return u.replace( /\.\w+_phase$/, '' ); } );
      return '<div class="stm"><p><b>'+esc( e.f )+'</b> = '+esc( e.v||'(値は不明)' )+uncertain( e )+'</p><p class="note">型 '+esc( e.t )+( e.db ? ' / uvm_resource_db' : '' )+'<br>範囲 <code>'+esc( e.s )+'</code><br>'
        +( use.length ? to( use, use.length+' か所' )+' で使用' : ( e.to ? to( e.to, e.to.length+' か所' )+' に渡すと推定 (ソースなし)' : '使う相手なし' ) )+( e.at ? ' '+where( e.at ) : '' )+'</p></div>';
    } );
  }

  function overrides( t, where ) {
    return ( t.over||[] ).map( function ( o ) {
      return '<div class="stm"><p><b>'+esc( o.from )+'</b> → <b>'+esc( o.to )+'</b></p><p class="note">'+( o.path ? '対象 <code>'+esc( o.path )+'</code><br>' : 'この型すべて<br>' )+( o.use.length ? to( o.use, o.use.length+' か所' )+' に適用' : '適用なし' )+( o.at ? ' '+where( o.at ) : '' )+'</p></div>';
    } ).join( '' );
  }

  function count( t ) {
    return Object.keys( t.comps ).length;
  }

  /** Is there a module that bind puts into another one? */
  function hasBound( D ) {
    return Object.keys( D.mods ).some( function ( k ) { return D.mods[k].insts.some( function ( i ) { return !!i.b; } ); } );
  }

  /** The bar below the tool bar: the test and what is drawn of it */
  function bar( D, S ) {
    var cur = testOf( D, S );
    if( !cur ) {
      return '';
    }
    D.uvm.bound = D.uvm.bound===undefined ? hasBound( D ) : D.uvm.bound;
    return '<div class="og"><b>UVM</b><label for="otest">テスト</label><select id="otest" data-op="test">'+D.uvm.tests.map( function ( t ) { return '<option'+( t===cur ? ' selected' : '' )+'>'+esc( t.n )+'</option>'; } ).join( '' )+'</select>'
      +[['tlm', 'TLM 接続'], ['vif', 'virtual interface'], ['han', 'シーケンサの参照']].concat( D.uvm.bound ? [['bound', 'bind したモジュール']] : [] ).map( function ( q ) {
        return '<label class="ck"><input type="checkbox" data-op="'+q[0]+'"'+( S[q[0]] ? ' checked' : '' )+'>'+q[1]+'</label>';
      } ).join( '' )+'</div>';
  }

  /** The tab. want: text to look for, where: link to a line of the source */
  function pane( D, S, want, where ) {
    var U = D.uvm;
    var t = testOf( D, S );
    var h = '';
    var bad = troubles( t );
    var info = ( t.msg||[] ).filter( function ( m ) { return m.sev==='info'; } );
    var hits = bad.filter( function ( m ) { return has( say( t, m ).join( ' ' ), want ); } );
    h += '<h3>'+esc( t.n )+'</h3><p class="note">コンポーネント '+count( t )+' / シーケンス '+( t.seq||[] ).length+' / uvm_config_db '+( t.cfg||[] ).length+( U.more.length ? '<br>読んでいないテスト '+U.more.length+' 件: '+esc( U.more.slice( 0, 8 ).join( ', ' ) )+( U.more.length>8 ? ' など' : '' )+'。--test で指定できます' : '' )+'</p>';
    h += '<div class="f"><input type="text" id="umt" placeholder="一覧の絞り込み" value="'+esc( want )+'" style="flex:1"></div>';
    h += '<h3>確認事項 ('+bad.length+')</h3>'+( bad.length ? checkRows( t, hits, where )+( hits.length ? '' : '<p class="note">一致する項目はありません</p>' ) : '<p class="note">見つかりませんでした</p>' );
    if( t.sim ) {
      h += '<h3>ログの topology との照合</h3><p class="note">'+( t.sim.more.length||t.sim.less.length ? 'ログにだけある '+t.sim.more.length+' 件は図に加えました。'+( t.sim.less.length ? 'ログに無いものが '+t.sim.less.length+' 件あります: '+esc( t.sim.less.slice( 0, 6 ).map( brief ).join( ', ' ) ) : '' ) : 'print_topology の '+t.sim.rows+' 行と一致' )+'</p>';
    }
    h += '<h3>シーケンス ('+( t.seq||[] ).length+')</h3>'+sequences( t, want, where );
    h += '<h3>uvm_config_db ('+( t.cfg||[] ).length+')</h3>'+settings( t, want, where );
    if( ( t.over||[] ).length ) {
      h += '<h3>factory の override ('+t.over.length+')</h3>'+overrides( t, where );
    }
    if( ( t.reg||[] ).length ) {
      h += '<h3>レジスタモデル</h3>'+t.reg.map( function ( r ) {
        return '<div class="stm"><p><b>'+esc( r.block||'?' )+'</b> '+esc( r.map )+'</p><p class="note">'+to( [r.on], brief( r.on ) )+' から'+( r.adapter ? ' '+esc( r.adapter )+' で' : '' )+'アクセス'+( r.at ? ' '+where( r.at ) : '' )+'</p></div>';
      } ).join( '' );
    }
    if( info.length ) {
      h += '<h3>参考 ('+info.length+')</h3>'+checkRows( t, info.filter( function ( m ) { return has( say( t, m ).join( ' ' ), want ); } ), where );
    }
    return h+'<p class="note">UVM ライブラリ '+esc( U.lib||'不明' )+( U.from==='bundled' ? ' (同梱のものを使用)' : '' )+'</p>';
  }

  // ------------------------------------------------------------------------
  // details of a block and of a port
  // ------------------------------------------------------------------------
  /** Lines at the top of the details of a component */
  function component( D, S, n, mod, inst, where ) {
    var t = testOf( D, S );
    var q = infoOf( D, t, n.path );
    var name = nameOf( n.path );
    var h = '<h3>'+esc( n.name )+'</h3><p>'+( mod.u.k==='iface' ? 'interface' : 'class' )+' <code>'+esc( n.mod )+'</code><br>'+KIND[mod.u.k]+' / '+ORIGIN[mod.u.o]+( mod.u.gone ? ' (ソースなし)' : '' )+'<br><code>'+esc( name )+'</code></p>';
    var got;
    var seqs;
    var vals;
    if( mod.u.k==='root' ) {
      return '<h3>'+esc( n.name )+'</h3><p>設計と UVM テストベンチを合わせた最上位です。</p>'+( t ? '<p class="note">テスト <code>'+esc( t.n )+'</code> の build / connect の後の構成です。上の「テスト」で切り替えられます。</p>' : '' );
    }
    h += '<p class="note">'+( mod.u.gone ? '' : '定義 '+where( mod.loc )+'<br>' )+( inst ? ( mod.u.k==='iface' ? 'インスタンス ' : '生成 ' )+where( inst.loc ) : '' )+'</p>';
    if( mod.u.k==='iface' ) {
      return h+usedBy( users( D, t, name ) );
    }
    if( !q ) {
      return h;
    }
    got = troubles( t ).filter( function ( m ) { return m.who===name; } );
    if( got.length ) {
      h += '<h3>確認事項 ('+got.length+')</h3>'+checkRows( t, got, where );
    }
    if( q.maybe ) {
      h += '<p class="note">生成されるかどうかは、シミュレーションでしか決まらない条件によります</p>';
    }
    if( q.over ) {
      h += '<p class="note">factory の override で <code>'+esc( q.over[0] )+'</code> の代わりに生成'+( q.over[2] ? ' '+where( q.over[2] ) : '' )+'</p>';
    }
    if( q.ext&&q.ext.length>1 ) {
      h += '<h3>継承</h3><p>'+q.ext.map( function ( e, i ) { return ( i ? ' → ' : '' )+( e[2] ? '<code>'+esc( e[0] )+'</code>' : '<code class="gl">'+esc( e[0] )+'</code>' ); } ).join( '' )+( q.hole ? ' → <code>'+esc( q.hole )+'</code> (ソースなし)' : '' )+'</p>';
    }
    if( q.vif ) {
      h += '<h3>virtual interface</h3>'+q.vif.map( function ( v ) { return bus( v ); } ).join( '' );
    }
    if( q.novif ) {
      h += '<p class="bad">'+esc( q.novif.join( ', ' ) )+' は空 (null) のままです</p>';
    }
    if( q.tlm ) {
      h += '<h3>TLM ポート ('+q.tlm.length+')</h3>'+q.tlm.map( function ( v ) {
        var far = v[3].concat( v[4] );
        return '<div class="stm"><p><b>'+esc( v[0] )+'</b> '+( far.length ? '↔ '+far.map( function ( f ) { return to( [f], brief( f ) ); } ).join( '<br>↔ ' ) : '(未接続)' )+'</p><p class="note">'+v[1]+( v[2] ? ' / '+esc( v[2] ) : '' )+'</p></div>';
      } ).join( '' );
    }
    got = ( t.cfg||[] ).filter( function ( e ) { return e.use.some( function ( u ) { return u===name||u.replace( /\.\w+_phase$/, '' )===name; } ); } );
    if( got.length ) {
      h += '<h3>受け取る設定 (uvm_config_db)</h3>'+table( ['名前', '値', '設定元'], got.map( function ( e ) { return [esc( e.f ), esc( e.v||'?' ), e.at ? where( e.at ) : '-']; } ) );
    }
    seqs = ( t.seq||[] ).filter( function ( s ) { return s.on===name; } );
    if( seqs.length ) {
      h += '<h3>実行するシーケンス</h3>'+table( ['シーケンス', '送るもの'], seqs.map( function ( s ) { return [esc( s.c )+( s.x>1 ? ' ×'+s.x : '' ), esc( s.it.map( function ( v ) { return v[0]; } ).join( ', ' )||'-' )]; } ) );
    }
    if( q.ph&&q.ph.length ) {
      h += '<h3>記述しているフェーズ</h3>'+table( ['フェーズ', '場所'], q.ph.map( function ( p ) { return [esc( p[0] ), where( [p[1], p[2]] )]; } ) );
    }
    vals = ( q.val||[] ).filter( function ( v ) { return !( q.vif||[] ).some( function ( x ) { return x[0]===v[0]; } ); } );
    if( vals.length ) {
      h += '<h3>変数の値 (build / connect の後)</h3>'+table( ['名前', '値'], vals.map( function ( v ) { return [esc( v[0] ), esc( v[1] )]; } ) );
    }
    return h;
  }

  /** One virtual interface: [variable, other end, type, written, read, called]
      from: the other end is the component that has the variable */
  function bus( v, from ) {
    return '<div class="stm"><p>'+( from ? to( [v[1]], brief( v[1] ) )+' の <b>'+esc( v[0] )+'</b>' : '<b>'+esc( v[0] )+'</b> → '+to( [v[1]], brief( v[1] ) ) )+'</p><p class="note">'+( v[3].length ? '駆動 '+esc( v[3].join( ', ' ) )+'<br>' : '' )+( v[4].length ? '読み取り '+esc( v[4].join( ', ' ) )+'<br>' : '' )+( v[5].length ? '呼び出し '+esc( v[5].join( ', ' ) ) : '' )
      +( v[6] ? 'ソースがないため、uvm_config_db の設定の範囲から推定した接続です' : ( v[3].length||v[4].length||v[5].length ? '' : '信号の使用箇所は見つかりませんでした' ) )+'</p></div>';
  }

  /** Users of the interface behind a port: at the interface, at a module
      around it, or at a component */
  function reach( D, t, n, p ) {
    var own = nameOf( n.path );
    var kind = ( D.mods[n.mid].u||{} ).k;
    if( kind==='iface' ) {
      return users( D, t, own );
    }
    return kind ? users( D, t, p.src.g ? p.name : ownVif( D, t, own, p.name ), own ) : users( D, t, own+'.'+p.name );
  }

  /** The interface that a variable of a component holds */
  function ownVif( D, t, own, name ) {
    var q = D.uvm.pool[t.comps[own]]||{};
    var hit = ( q.vif||[] ).filter( function ( v ) { return v[0]===name.split( ':' )[0]; } )[0];
    return hit ? hit[1] : name;
  }

  function usedBy( list ) {
    return '<h3>virtual interface として使うコンポーネント ('+list.length+')</h3>'+( list.length ? list.map( function ( g ) { return bus( [g[1][0], g[0]].concat( g[1].slice( 2 ) ), true ); } ).join( '' ) : '<p class="note">このテストにはありません</p>' );
  }

  /** Details of a port of a component */
  function port( D, S, n, p ) {
    var t = testOf( D, S );
    var q = infoOf( D, t, n.path );
    var src = p.src;
    var hit;
    if( src.k==='tlm' ) {
      hit = q&&q.tlm ? q.tlm.filter( function ( v ) { return v[0]===p.name; } )[0] : null;
      if( hit ) {
        return '<p>TLM '+hit[1]+( src.tt ? ' <code>'+esc( src.tt )+'</code>' : '' )+'</p>'+table( ['相手'], hit[3].concat( hit[4] ).map( function ( f ) { return [to( [f], f )]; } ) );
      }
      return '<p>内側の TLM ポートへの接続</p>'+( src.t ? '<p class="note">転送するもの <code>'+esc( src.t )+'</code></p>' : '' );
    }
    if( src.k==='han' ) {
      return '<p>'+( src.d==='o' ? 'シーケンサへの参照' : '仮想シーケンサから参照されるシーケンサ' )+'</p>'+( src.t ? '<p class="note"><code>'+esc( src.t )+'</code></p>' : '' );
    }
    hit = reach( D, t, n, p );
    return '<p>virtual interface <code>'+esc( src['if'] )+'</code></p>'+usedBy( hit );
  }

  var WIRE = { tlm: 'TLM の接続', han: 'シーケンサの参照 (ハンドル)', vif: 'virtual interface' };

  /** Headline for a wire of a testbench */
  function wire( e, a, b ) {
    var src = [a, b].map( function ( p ) { return p.src; } ).filter( Boolean );
    var t = src.map( function ( q ) { return q.t||q['if']||''; } ).filter( Boolean )[0];
    return '<p>'+WIRE[e.vif ? 'vif' : e.cls]+( t ? ' <code>'+esc( t )+'</code>' : '' )+'</p>';
  }

  // ------------------------------------------------------------------------
  // between the figure and the source
  // ------------------------------------------------------------------------
  /** The setting of uvm_config_db that hands over an interface */
  function given( t, name ) {
    return ( t.cfg||[] ).filter( function ( e ) { return e.at&&( e.v===name||( e.v||'' ).indexOf( name+'.' )===0 ); } );
  }

  /** Lines for a virtual interface in the figure, in addition to its variable:
      where it is put into uvm_config_db */
  function code( D, S, V, hit ) {
    var t = testOf( D, S );
    var ends = hit.t==='p' ? [hit.id] : [];
    var names = {};
    var out = [];
    if( hit.t==='e' ) {
      V.edges.forEach( function ( e ) {
        if( ( hit.k ? e.a+'>'+e.b===hit.k : e.id===hit.id )&&e.vif ) {
          ends.push( e.a, e.b );
        }
      } );
    }
    ends.forEach( function ( id ) {
      var p = V.ports[id];
      var vif = !!p&&!!p.src&&p.src.k==='vif';
      if( vif ) {
        reach( D, t, V.nodes[p.node], p ).forEach( function ( u ) { names[u[1][1]] = 1; } );
      }
    } );
    Object.keys( names ).forEach( function ( n ) {
      given( t, n ).forEach( function ( e ) {
        if( !out.some( function ( q ) { return q.f===e.at[0]&&q.a===e.at[1]; } ) ) {
          out.push( { f: e.at[0], a: e.at[1], b: e.at[2]||e.at[1], s: true } );
        }
      } );
    } );
    return out;
  }

  /** What a line of a testbench is about, as elements of the figure with the
      text say. null for a line that belongs to the design.
      f, l: file and line, w: word, near: path that was selected before */
  function word( V, M, S, f, l, w, near ) {
    var D = M.D;
    var t = D.uvm ? testOf( D, S ) : null;
    var out = RK.none();
    var hits;
    var comps;

    function at( loc ) {
      return !!loc&&loc[0]===f&&loc[1]<=l&&l<=( loc[2]||loc[1] );
    }
    function plain( name ) {
      return name.replace( /\.\w+_phase$/, '' );
    }
    function show( names, say ) {
      names.forEach( function ( n ) {
        var q = find( D, plain( n ) );
        if( q ) {
          RK.locate( V, M, q.o ? { t: 'port', p: q.p, n: q.o } : { t: 'inst', p: q.p, n: '' }, out );
        }
      } );
      out.say = say;
      return out;
    }
    if( !t ) {
      return null;
    }
    hits = ( t.cfg||[] ).filter( function ( e ) { return at( e.at ); } );
    if( hits.length ) {
      return show( hits.reduce( function ( all, e ) { return all.concat( e.v ? [e.v] : [], e.use ); }, [] ), ( hits[0].db ? 'uvm_resource_db' : 'uvm_config_db' )+' の設定 '+hits[0].f+': '+hits.reduce( function ( n, e ) { return n+e.use.length; }, 0 )+' か所で使用' );
    }
    hits = ( t.over||[] ).filter( function ( o ) { return at( o.at ); } );
    if( hits.length ) {
      return show( hits.reduce( function ( all, o ) { return all.concat( o.use ); }, [] ), 'factory の override: '+hits[0].from+' → '+hits[0].to );
    }
    hits = ( t.seq||[] ).filter( function ( q ) { return at( q.at ); } );
    if( hits.length ) {
      return show( hits.map( function ( q ) { return q.on; } ).filter( Boolean ), 'シーケンス '+hits[0].c+' の起動' );
    }
    hits = ( t.reg||[] ).filter( function ( r ) { return at( r.at ); } );
    if( hits.length ) {
      return show( hits.map( function ( r ) { return r.on; } ), 'レジスタモデルのアクセス先' );
    }
    // statements that connect ports or hand over a sequencer. The wire passes
    // several levels, that of the statement is the outermost one
    hits = {};
    Object.keys( t.comps ).forEach( function ( k ) {
      var q = find( D, k );
      var mod = q&&!q.o ? M.mod( M.at( q.p ).mid ) : null;
      var nets = mod ? Object.keys( mod.sig ).filter( function ( x ) { return ( mod.sig[x][5]||[] ).some( at ); } ) : [];
      if( nets.length ) {
        hits[k] = { p: q.p, nets: nets, kind: mod.sig[nets[0]][4] };
      }
    } );
    Object.keys( hits ).forEach( function ( k ) {
      var q = hits[k];
      var n = V.nodes[q.p.join( '/' )];
      if( n&&n.open ) {
        RK.wires( V, n.id, q.nets, out );
      } else if( !hits[k.slice( 0, k.lastIndexOf( '.' ) )] ) {
        RK.deeper( V, q.p, out, true, { t: 'net', p: q.p, n: q.nets[0] } );
      }
      out.say = q.kind==='tlm' ? 'TLM の接続' : 'シーケンサの参照';
    } );
    if( out.say ) {
      return out;
    }
    // components and ports made or declared in this line
    comps = Object.keys( t.comps ).filter( function ( k ) { return at( D.uvm.pool[t.comps[k]].at ); } );
    if( comps.length ) {
      return show( comps, 'コンポーネント '+comps[0].split( '.' ).pop()+( comps.length>1 ? ' など '+comps.length+' 個' : '' )+' の生成' );
    }
    // the class around the line, its components and those of derived classes
    comps = Object.keys( t.comps ).filter( function ( k ) { return ( D.uvm.pool[t.comps[k]].ext||[] ).some( function ( q ) { return at( q[2] ); } ); } );
    if( near&&comps.some( function ( k ) { return close( k, near ); } ) ) {
      comps = comps.filter( function ( k ) { return close( k, near ); } );
    }
    if( comps.length ) {
      hits = w ? comps.reduce( function ( all, k ) {
        var q = find( D, k );
        var mod = q&&!q.o ? M.mod( M.at( q.p ).mid ) : null;
        return !mod ? all : all.concat( mod.ports.filter( function ( p ) { return p.k&&!p.g&&p.n.split( /[[.:]/ )[0]===w; } ).map( function ( p ) { return k+'.'+p.n; } ), mod.insts.filter( function ( i ) { return i.n.split( '[' )[0]===w; } ).map( function ( i ) { return k+'.'+i.n; } ) );
      }, [] ) : [];
      if( hits.length ) {
        return show( hits, w );
      }
      return show( comps, 'class '+D.uvm.pool[t.comps[comps[0]]].ext.filter( function ( q ) { return at( q[2] ); } )[0][0]+': '+comps.length+' 個のコンポーネント' );
    }
    hits = ( t.seq||[] ).filter( function ( q ) { return at( q.loc ); } );
    if( hits.length ) {
      return show( hits.map( function ( q ) { return q.on; } ).filter( Boolean ), 'シーケンス '+hits[0].c );
    }
    // an interface and its signals
    hits = V.order.filter( function ( id ) { return ( V.nodes[id].u||{} ).k==='iface'&&at( M.mod( V.nodes[id].mid ).loc ); } );
    hits.forEach( function ( id ) {
      if( w&&M.mod( V.nodes[id].mid ).ports.some( function ( p ) { return p.n===w; } ) ) {
        RK.locate( V, M, { t: 'port', p: V.nodes[id].path, n: w }, out );
        out.say = 'interface の信号 '+w;
      }
    } );
    if( hits.length&&!out.say ) {
      hits.forEach( function ( id ) { out.n[id] = 1; } );
      out.say = 'interface '+V.nodes[hits[0]].mod;
    }
    return out.say ? out : null;
  }

  /** Is a component the one that was selected, inside of it, or around it? */
  function close( name, near ) {
    var k = nameOf( near );
    return k===name||k.indexOf( name+'.' )===0||name.indexOf( k+'.' )===0;
  }

  return {
    code: code, word: word, hasBound: hasBound, testOf: testOf, apply: apply, troubles: troubles, nameOf: nameOf, find: find, infoOf: infoOf, users: users, bar: bar, pane: pane, component: component, port: port, wire: wire, say: say, KIND: KIND, ORIGIN: ORIGIN, brief: brief
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RM;
}
