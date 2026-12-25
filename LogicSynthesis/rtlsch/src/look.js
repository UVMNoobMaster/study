/* rtlsch look : borders and text sizes of single blocks, modules and signals.
   S.look = { n: { id of a block: { b, t, p } }, m: { module: { b, t, p } }
             ,s: { id: { z, name, s: signals, u: supply or control of the UPF } } }
     b border in px, t size of the names in the block, p size of the texts at
     its ports, z size of all texts of a signal; sizes are factors, 1 = 100 %
   This file reads and changes these settings and writes their controls.
   No DOM access. */
var RY = ( function () {
  'use strict';

  var esc = RC.esc;
  var has = RC.has;
  // steps of the - and + buttons
  var LINES = [0.2, 0.5, 0.8, 1.2, 1.6, 2, 2.5, 3, 4, 5, 6, 8, 10, 12];
  var SIZES = [0.4, 0.5, 0.6, 0.7, 0.8, 0.9, 1, 1.1, 1.25, 1.5, 1.75, 2, 2.5, 3, 4];
  var NAME = { b: '枠線の太さ', t: '名前の文字', p: 'ポート名の文字', z: '文字の大きさ', a: '文字の大きさ' };

  function isBlock( hit ) {
    return hit.t==='n';
  }

  function steps( what ) {
    return what==='b' ? LINES : SIZES;
  }

  /** The next step in direction d (1 or -1), or the last one. */
  function next( what, v, d ) {
    var list = steps( what );
    var more = list.filter( function ( q ) { return d>0 ? q>v+1e-6 : q<v-1e-6; } );
    if( !more.length ) {
      return v;
    }
    return d>0 ? more[0] : more[more.length-1];
  }

  /** Settings that a kind of thing knows. a stands for t and p together. */
  function parts( what ) {
    return what==='a' ? ['t', 'p'] : [what];
  }

  // ------------------------------------------------------------------------
  // signals
  // ------------------------------------------------------------------------
  function thing( V, hit ) {
    return hit.t==='e' ? V.edges.filter( function ( e ) { return hit.k ? e.a+'>'+e.b===hit.k : e.id===hit.id; } )[0] : V.ports[hit.id];
  }

  /** What a wire or a port stands for, as an entry of S.look.s without size. */
  function signalOf( M, V, hit ) {
    var x = thing( V, hit );
    var p;
    if( !x ) {
      return null;
    }
    if( x.upf ) {
      return { u: RC.upfName( M, x ), name: x.name||x.label||Object.keys( x.nets||{} )[0]||'' };
    }
    p = hit.t==='e' ? ( V.ports[x.a].kind==='bus' ? V.ports[x.a] : V.ports[x.b] ) : x;
    if( hit.t==='e' ) {
      return { s: RC.signals( M, V, { t: 'e', id: x.id } ), name: x.cls==='bus' ? V.nodes[p.node].name+'.'+p.name : V.nodes[x.box].name+'.'+Object.keys( x.nets )[0] };
    }
    return p.kind==='pin' ? null : { s: RC.signals( M, V, hit ), name: V.nodes[p.node].name+'.'+p.name };
  }

  /** Entries of S.look.s that speak about the same signal. */
  function entries( M, S, sig ) {
    var all = sig.s ? M.trace( RC.spread( sig.s ) ) : null;
    return Object.keys( S.look.s ).filter( function ( id ) {
      var e = S.look.s[id];
      if( !all||!e.s ) {
        return !!sig.u&&e.u===sig.u;
      }
      return RC.spread( e.s ).some( function ( q ) { return has( all, RC.pkey( q[0] )+'|'+q[1] ); } );
    } );
  }

  // ------------------------------------------------------------------------
  // reading and changing
  // ------------------------------------------------------------------------
  /** Size in use. all: the one that is set for the whole module */
  function get( M, S, V, hit, what, all ) {
    var n;
    var x;
    var set;
    if( !isBlock( hit ) ) {
      // the figure may still show an older state than S
      x = signalOf( M, V, hit );
      set = x ? entries( M, S, x )[0] : '';
      x = thing( V, hit );
      return set ? S.look.s[set].z : ( x&&x.z||1 );
    }
    n = V.nodes[hit.id];
    if( all ) {
      set = S.look.m[n.mod]||{};
      return set[what]||( what==='b' ? RC.borderOf( n ) : 1 );
    }
    return RC.lookOf( S, n, what )||( what==='b' ? RC.borderOf( n ) : 1 );
  }

  /** Is there a setting that can be taken back? */
  function isSet( M, S, V, hit, what, all ) {
    var n;
    var own;
    var sig;
    if( !isBlock( hit ) ) {
      sig = signalOf( M, V, hit );
      return !!sig&&entries( M, S, sig ).length>0;
    }
    n = V.nodes[hit.id];
    own = ( all ? S.look.m[n.mod] : S.look.n[n.id] )||{};
    return parts( what ).some( function ( k ) { return has( own, k ); } );
  }

  function put( table, key, what, v ) {
    var o = table[key]||{};
    if( v===null ) {
      delete o[what];
    } else {
      o[what] = v;
    }
    if( Object.keys( o ).length ) {
      table[key] = o;
    } else {
      delete table[key];
    }
  }

  function setBlock( M, S, n, what, v, all ) {
    var L = S.look;
    var plain;
    if( all ) {
      // what was said last counts: settings of single blocks give way
      Object.keys( L.n ).forEach( function ( id ) {
        var at = id.indexOf( '#' )<0 ? M.at( id.split( '/' ) ) : null;
        if( at&&M.mod( at.mid ).name===n.mod ) {
          put( L.n, id, what, null );
        }
      } );
      put( L.m, n.mod, what, v );
      return;
    }
    // the standard needs no entry, unless the module has another size
    plain = v!==null&&Math.abs( v-( what==='b' ? RC.borderOf( n ) : 1 ) )<1e-6&&!( L.m[n.mod]&&has( L.m[n.mod], what ) );
    put( L.n, n.id, what, plain ? null : v );
  }

  function setSignal( M, S, sig, v ) {
    var L = S.look;
    var ports = Object.keys( L.n ).concat( Object.keys( L.m ) ).length>0;
    // the standard size only has to be said where a block has another one
    var plain = v===null||( v===1&&!ports );
    var k = 1;
    entries( M, S, sig ).forEach( function ( id ) { delete L.s[id]; } );
    if( plain ) {
      return;
    }
    while( has( L.s, 'l'+k ) ) {
      k += 1;
    }
    L.s['l'+k] = Object.assign( { z: v }, sig );
  }

  /** Change a setting of several things. how: { d: 1 or -1 } for a step,
      { v: value } for a size, {} to take the setting back */
  function change( M, V, S, hits, what, how, all ) {
    hits.forEach( function ( hit ) {
      parts( what ).forEach( function ( k ) {
        var v = null;
        var fits = isBlock( hit )===( k!=='z' );
        var sig;
        if( !fits ) {
          return;
        }
        if( how.d ) {
          v = next( k, get( M, S, V, hit, k, all ), how.d );
        } else if( how.v ) {
          v = k==='b' ? Math.max( RC.THIN, Math.min( RC.THICK, how.v ) ) : Math.max( RC.SMALL, Math.min( RC.LARGE, how.v ) );
        }
        if( isBlock( hit ) ) {
          setBlock( M, S, V.nodes[hit.id], k, v, all&&V.nodes[hit.id].kind==='inst' );
        } else {
          sig = signalOf( M, V, hit );
          if( sig ) {
            setSignal( M, S, sig, v );
          }
        }
      } );
    } );
  }

  // ------------------------------------------------------------------------
  // controls
  // ------------------------------------------------------------------------
  function shown( what, v ) {
    return what==='b' ? Math.round( v*100 )/100 : Math.round( v*100 );
  }

  /** One line: name, -, value, + and the button that takes it back. */
  function row( M, S, V, hits, what, all ) {
    var fit = hits.filter( function ( h ) { return isBlock( h )===( what!=='z' ); } );
    var vals = [];
    var line = what==='b';
    var set;
    var one;
    if( !fit.length ) {
      return '';
    }
    fit.forEach( function ( h ) {
      parts( what ).forEach( function ( k ) { vals.push( shown( k, get( M, S, V, h, k, all ) ) ); } );
    } );
    one = vals.every( function ( v ) { return v===vals[0]; } );
    set = fit.some( function ( h ) { return isSet( M, S, V, h, what, all ); } );
    return '<div class="sz"><span>'+NAME[what]+'</span><button data-lk="'+what+'" data-d="-1" aria-label="'+NAME[what]+'を'+( line ? '細く' : '小さく' )+'する">−</button>'
      +'<input type="number" data-lv="'+what+'" min="'+( line ? RC.THIN : 100*RC.SMALL )+'" max="'+( line ? RC.THICK : 100*RC.LARGE )+'" step="any" value="'+( one ? vals[0] : '' )+'" placeholder="混在" aria-label="'+NAME[what]+'"><i>'+( line ? 'px' : '%' )+'</i>'
      +'<button data-lk="'+what+'" data-d="1" aria-label="'+NAME[what]+'を'+( line ? '太く' : '大きく' )+'する">＋</button><button class="un" data-lk="'+what+'" data-d="0"'+( set ? '' : ' disabled' )+'>解除</button></div>';
  }

  /** Controls for the chosen things. short: the lines of the context menu */
  function box( M, S, V, hits, all, short ) {
    var insts = hits.filter( function ( h ) { return isBlock( h )&&V.nodes[h.id].kind==='inst'; } );
    var mods = insts.map( function ( h ) { return V.nodes[h.id].mod; } ).filter( function ( m, i, a ) { return a.indexOf( m )===i; } );
    var some = insts.length&&hits.every( isBlock );
    var out = '';
    if( short ) {
      return row( M, S, V, hits, 'b', false )+row( M, S, V, hits, 'a', false )+row( M, S, V, hits, 'z', false );
    }
    if( some ) {
      out += '<div class="seg who"><button data-la="0" aria-pressed="'+!all+'">選んだブロックだけ</button><button data-la="1" aria-pressed="'+!!all+'">同じモジュールすべて</button></div>';
      out += all ? '<p class="note">対象: '+esc( mods.slice( 0, 4 ).join( ', ' ) )+( mods.length>4 ? ' ほか '+( mods.length-4 )+' 種類' : '' )+' の全インスタンス</p>' : '';
    }
    all = some&&all;
    out += row( M, S, V, hits, 'b', all )+row( M, S, V, hits, 't', all );
    out += insts.length ? row( M, S, V, hits, 'p', all ) : '';
    return out+row( M, S, V, hits, 'z', false );
  }

  function sizes( o ) {
    return ['b', 't', 'p', 'z'].filter( function ( k ) { return has( o, k ); } ).map( function ( k ) {
      return { b: '枠線 ', t: '名前 ', p: 'ポート名 ', z: '文字 ' }[k]+shown( k, o[k] )+( k==='b' ? ' px' : ' %' );
    } ).join( '、' );
  }

  /** Name of a block for the list. Symbols of flip-flops and logic are only
      known by their name while they are in the figure. */
  function blockName( V, id ) {
    var p = id.split( '#' )[0].split( '/' );
    var n = V.nodes[id];
    var name = p.slice( p.length>1 ? 1 : 0 ).join( '/' );
    if( id.indexOf( '#' )<0 ) {
      return name;
    }
    return name+': '+( n&&n.name ? n.name : 'logic / FF' );
  }

  /** All settings, each with a button that takes it back. */
  function list( S, V ) {
    var L = S.look;
    var out = [];
    function add( table, key, name, note, o ) {
      out.push( '<div class="mine"><span>'+( table==='n' ? '<button class="lk" data-lg="'+esc( key )+'" title="図で示す">'+esc( name )+'</button>' : esc( name ) )+'<small>'+( note ? note+' ' : '' )+sizes( o )+'</small></span><button data-lx="'+table+'" data-key="'+esc( key )+'" aria-label="解除">×</button></div>' );
    }
    Object.keys( L.n ).forEach( function ( id ) { add( 'n', id, blockName( V, id ), '', L.n[id] ); } );
    Object.keys( L.m ).forEach( function ( m ) { add( 'm', m, m, '(モジュール全体)', L.m[m] ); } );
    Object.keys( L.s ).forEach( function ( id ) { add( 's', id, L.s[id].name, '(信号)', L.s[id] ); } );
    return out.join( '' );
  }

  function count( S ) {
    return ['n', 'm', 's'].reduce( function ( n, k ) { return n+Object.keys( S.look[k] ).length; }, 0 );
  }

  return { get: get, change: change, box: box, list: list, count: count, signalOf: signalOf, next: next, isSet: isSet };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RY;
}
