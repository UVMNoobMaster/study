/* rtlsch signals : list of all signals in the opened modules. Each of them can
   be taken out of the figure and put back. No DOM access here, so the same file
   runs in the browser and in node tests. */
var RI = ( function () {
  'use strict';

  var has = RC.has;
  var esc = RC.esc;
  var MOST = 400;   // rows that are shown at a time

  /** Name of the block at an end of a wire, '' for the box around it. */
  function block( F, e, pid ) {
    var n = F.nodes[F.ports[pid].node];
    return n.id===e.box ? '' : RC.clean( n.name||n.kind );
  }

  /** Name of a signal with its width. mid: module in which it is */
  function full( M, mid, net ) {
    var w = ( M.mod( mid ).sig[net]||[1] )[0];
    return RC.clean( net )+( w>1 ? RC.bits( [0, w] ) : '' );
  }

  /** The signals that can be wires in the opened modules of a view:
      [{ mod, name, ends: blocks that a bundle joins, nets, cls, p: its ports,
      on: is it a wire now, said: is its name written at its ports instead }] */
  function list( M, S, V ) {
    // the same view with all wires in it
    var F = RC.build( M, Object.assign( {}, S, { hEdge: {}, wire: {}, clk: 'line', rst: 'line', fan: 0, upf: false, sdc: false, dft: false } ) );
    var wires = {};
    var words = {};
    var at = {};
    var mods = [];
    V.edges.forEach( function ( e ) { wires[e.a+'>'+e.b] = 1; } );
    Object.keys( V.ports ).forEach( function ( k ) {
      if( V.ports[k].word ) {
        words[V.ports[k].word.k] = 1;
      }
    } );
    F.edges.filter( function ( e ) { return !RC.isBench( e ); } ).forEach( function ( e ) {
      var nets = Object.keys( e.nets ).sort();
      var k = e.mod+':'+nets.join( ',' );
      var bus = e.cls==='bus';
      var p = F.ports[F.ports[e.a].kind==='bus' ? e.a : e.b];
      if( !has( at, k ) ) {
        at[k] = {
          mod: e.mod, nets: nets, cls: e.cls, p: {}
         ,name: bus ? p.name+p.range : nets.map( function ( n ) { return full( M, F.nodes[e.box].mid, n ); } ).join( ', ' )
         ,ends: bus ? [block( F, e, e.a ), block( F, e, e.b )].filter( Boolean ).join( ' - ' ) : ''
         ,on: false, said: nets.some( function ( n ) { return has( words, e.mod+':'+n ); } )
        };
      }
      at[k].on = at[k].on||has( wires, e.a+'>'+e.b );
      at[k].p[e.a] = 1;
      at[k].p[e.b] = 1;
      if( mods.indexOf( e.mod )<0 ) {
        mods.push( e.mod );
      }
    } );
    return Object.keys( at ).map( function ( k ) { return at[k]; } ).sort( function ( a, b ) {
      return mods.indexOf( a.mod )-mods.indexOf( b.mod )||a.name.localeCompare( b.name, 'en', { numeric: true } );
    } );
  }

  /** Clocks and resets have a name at their ports when they are no wires. */
  function named( q ) {
    return q.cls==='clk'||q.cls==='rst';
  }

  /** Change a state so that signals are wires, or are none. */
  function change( S, rows, on ) {
    rows.forEach( function ( q ) {
      var base = named( q ) ? S[q.cls] : 'line';
      q.nets.forEach( function ( n ) {
        var k = q.mod+':'+n;
        delete S.wire[k];
        if( on ) {
          delete S.hEdge[k];
          if( base!=='line'||S.fan>0 ) {
            S.wire[k] = 'line';
          }
        } else if( !named( q ) ) {
          S.hEdge[k] = 1;
        } else if( base==='line'||S.dft ) {
          // those of the test are wires by themselves
          S.wire[k] = 'label';
        }
      } );
    } );
  }

  /** Rows for a text to look for. fits: function( text, looked for ) */
  function find( rows, text, fits ) {
    return rows.filter( function ( q ) {
      return fits( q.mod+'.'+q.name, text )||q.nets.some( function ( n ) { return fits( n, text ); } );
    } );
  }

  /** What stands at the right of a row */
  function remark( q ) {
    var kind = { clk: 'クロック', rst: 'リセット' }[q.cls]||( q.cls==='bus' ? q.nets.length+' 本' : '' );
    return ( q.on||!q.said ? kind : ( kind ? kind+'、' : '' )+'名前だけ' );
  }

  /** The list as HTML. list_: rows that fit the text, all: number of signals */
  function pane( list_, all, text ) {
    var last = '';
    var on = list_.filter( function ( q ) { return q.on; } ).length;
    var part = text ? '一致した' : 'すべての';
    var h = '<div class="btns"><button data-sg="1"'+( on===list_.length ? ' disabled' : '' )+'>'+part+'信号を表示</button><button data-sg="0"'+( on ? '' : ' disabled' )+'>'+part+'信号を隠す</button></div>'
      +'<p class="note">'+( text ? all+' 本のうち '+list_.length+' 本が一致し、' : list_.length+' 本のうち ' )+on+' 本を線で表示中</p>';
    h += list_.slice( 0, MOST ).map( function ( q, i ) {
      var title = q.mod===last ? '' : '<h3>'+esc( q.mod )+'</h3>';
      last = q.mod;
      return title+'<label><input type="checkbox" data-sw="'+i+'"'+( q.on ? ' checked' : '' )+'><span>'+esc( q.name )+( q.ends ? '<small>'+esc( q.ends )+'</small>' : '' )+'</span><i>'+remark( q )+'</i></label>';
    } ).join( '' );
    return '<div class="sig">'+h+'</div>'+( list_.length>MOST ? '<p class="note">ほか '+( list_.length-MOST )+' 本。名前で絞り込むと表示されます。</p>' : '' );
  }

  return { list: list, change: change, find: find, pane: pane };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RI;
}
