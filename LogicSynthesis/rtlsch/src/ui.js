/* rtlsch user interface */
( function () {
  'use strict';

  var $ = function ( id ) { return document.getElementById( id ); };
  var esc = RC.esc;
  var has = RC.has;
  var D = null;
  var M = null;
  var S = null;
  var V = null;
  var G = null;
  var undo = [];
  var redo = [];
  var cam = { x: 0, y: 0, k: 1 };
  var sel = null;
  var also = [];                        // more blocks and signals chosen with it
  var many = false;                     // every tap adds to the choice
  var allOf = false;                    // sizes go to all blocks of the module
  var out = null;                       // options of the last output
  var claude = null;                    // inside Claude: promise of its functions for files
  var tab = 'info';
  var openT = {};
  var ticket = 0;
  var drawn = 0;                        // ticket of the figure on the screen
  var timer = 0;
  var ffText = '';
  var umText = '';                      // to look for in the lists of a testbench
  var folds = {};                       // folded lists about the test that are open
  var testKey = '';                     // what the conclusions about the test were made of
  var round = 0;                        // how often UPF and SDC have been read
  var tails = null;                     // short names of the source files
  var insts = [];
  var others = null;                    // further arrangements for the frame
  var avoid = '';                       // arrangement the user wants to leave
  var aim = null;                       // screen area the next figure goes to
  var drawing = { on: false, a: null }; // the user draws a frame
  var bond = noBond();                  // signals that are being bundled
  var armed = true;                     // the menu may be used
  var kept = {};                        // arrangements of earlier views
  var bases = {};                       // number -> { T: places in which a figure stays, q: packed,
                                        //   kin: number of the arrangement from which they come }
  var made = 0;                         // numbers given so far
  var most = 60;                        // how many are kept before old ones go
  var shown = '';                       // kin of the figure on display, '' when it is not fixed
  var moved = '';                       // what a fixed figure had to give up, a key of SAID
  var sigText = '';                     // to look for in the list of signals
  var listed = [];                      // that list, as it is on display
  var DOCS = ['rtl', 'upf', 'sdc'];
  var docs = {};                        // text tabs that have something to show
  var seen = { rtl: false, upf: false, sdc: false };
  var front = '';                       // text tab in front
  var pile = false;                     // text tabs one above the other
  var spot = null;                      // block of the last selection
  var keep = null;                      // views in the storage of the browser
  var later = 0;                        // timer until the view is saved
  var saved = { name: '', sure: '' };   // window for saved views
  var shell = null;                     // the page as it was loaded
  var size = { panel: 340, code: 0, part: 0.58 };
  var readAs = '';                      // what of UPF, SDC and RTL is read now
  var shelf = {};                       // readings of the stages of a flow

  // ---------------------------------------------------------------- layout
  /** The view of the present state. A testbench begins with the chosen test. */
  function viewOf() {
    var was = D.tops[0][1];
    RM.apply( D, S );
    reread();
    if( D.tops[0][1]!==was ) {
      insts = listInsts();
    }
    if( !M.at( S.root ) ) {
      S.root = [D.tops[0][0]];
    }
    if( S.dft ) {
      tests();
    }
    return RC.build( M, S );
  }

  /** What is known about the test of the design. It is only worked out when it
      is asked for, and again when something has changed that it depends on. */
  function tests() {
    var t = RH.stageOf( D, S );
    var key = [D.tops[0][1], round, t ? t.id : '', JSON.stringify( S.dfh )].join( '|' );
    if( key!==testKey||!M.T ) {
      M.T = new RJ.Tests( M, {
        modes: RJ.modes( D, M.C, function ( n ) { return readSet( 'sdc', n ); } )
       ,base: D.dft&&D.dft.base||null
       ,rules: ( D.dft&&D.dft.rules||[] ).filter( function ( r ) { return !r.st||( !!t&&r.st.indexOf( t.id )>=0 ); } )
       ,hand: S.dfh
      } );
      testKey = key;
    }
    return M.T;
  }

  function redraw( keep, fit ) {
    var my = ++ticket;
    var view = viewOf();
    var before = null;
    var busy = setTimeout( function () { $( 'busy' ).classList.remove( 'off' ); }, 150 );
    var old = G;
    var was = { x: cam.x, y: cam.y, k: cam.k };
    var into = aim;
    var job = arrange( view, my ).catch( function ( err ) {
      if( err.message==='stale' ) {
        throw err;
      }
      // never leave the user without a figure
      S.fit = null;
      S.flow = null;
      delete S.hold[RC.pkey( S.root )];
      toast( '並べ替えに失敗したため、並びを選ばずに描きました: '+err.message );
      return RL.draw( view, S, 0, null );
    } );
    var known = !!( keep&&old&&old.n[keep] );

    aim = null;
    moved = '';
    if( known ) {
      before = { x: old.n[keep].x*cam.k+cam.x, y: old.n[keep].y*cam.k+cam.y };
      // a framed figure that is seen as a whole stays where it is
      into = into||( S.fit&&V&&S.fit.sig ? whole() : null );
    }
    return job.then( function ( g ) {
      var base;
      var same;
      var calm;
      var slide;
      clearTimeout( busy );
      if( my!==ticket ) {
        return;
      }
      $( 'busy' ).classList.add( 'off' );
      // the figure stays as it is, and so does the window
      base = baseOf( S );
      same = !!base&&base.kin===shown;
      calm = !!old&&fit!==true&&V.root===view.root&&( same||( fit==='same'&&still( V, old, view, g ) ) );
      slide = !!old&&( !calm||!!moved );
      shown = base ? base.kin : '';
      V = view;
      G = g;
      drawn = my;
      keepBond();
      also = also.filter( there );
      if( sel&&!there( sel ) ) {
        sel = also.shift()||null;
      }
      paint();
      if( calm ) {
        note();
      } else if( into ) {
        place( into );
      } else if( before&&G.n[keep] ) {
        cam.x = before.x-G.n[keep].x*cam.k;
        cam.y = before.y-G.n[keep].y*cam.k;
        move();
      } else if( fit!==false ) {
        fitAll();
      }
      if( slide ) {
        glide( old, was );
      }
      chrome();
      if( moved ) {
        toast( SAID[moved], 6000 );
      }
    } ).catch( function ( err ) {
      clearTimeout( busy );
      if( err.message==='stale' ) {
        return;
      }
      $( 'busy' ).classList.add( 'off' );
      toast( '配置できませんでした: '+err.message );
    } );
  }

  /** Is everything that two figures of the same level show at the same place? */
  function still( view, g, view2, g2 ) {
    return view.root===view2.root&&view.order.every( function ( id ) {
      var a = g.n[id];
      var b = g2.n[id];
      return !b||( a.x===b.x&&a.y===b.y&&a.w===b.w );
    } );
  }

  function small() {
    return innerWidth<=820;
  }

  function hidden( id ) {
    return $( id ).classList.contains( 'off' );
  }

  /** Size of the canvas that no sheet covers (a phone shows the panel below). */
  function room() {
    var r = $( 'cv' ).getBoundingClientRect();
    var sheet = null;
    if( small() ) {
      sheet = !hidden( 'code' ) ? $( 'code' ) : ( $( 'side' ).classList.contains( 'sheet' )&&!hidden( 'side' ) ? $( 'side' ) : null );
    }
    return { w: r.width, h: sheet ? Math.max( 80, sheet.getBoundingClientRect().top-r.top ) : r.height };
  }

  /** Screen area of the figure, if all of it is visible. */
  function whole() {
    var r = $( 'cv' ).getBoundingClientRect();
    var a = { x: cam.x, y: cam.y, w: G.w*cam.k, h: G.h*cam.k };
    var inX = a.x>=-4&&a.x+a.w<=r.width+4;
    var inY = a.y>=-4&&a.y+a.h<=r.height+4;
    return inX&&inY ? a : null;
  }

  /** Change the panels. A figure that was seen as a whole stays so. */
  function panel( fn ) {
    var all = G&&whole();
    var was = room();
    var now;
    var changed;
    fn();
    now = room();
    changed = all&&( was.w!==now.w||was.h!==now.h );
    if( changed ) {
      fitAll();
    }
  }

  /** Put the whole figure into an area of the screen. */
  function place( a ) {
    cam.k = Math.min( a.w/G.w, a.h/G.h );
    cam.x = a.x+( a.w-G.w*cam.k )/2;
    cam.y = a.y+( a.h-G.h*cam.k )/2;
    move();
  }

  function paint() {
    var s = RD.svgBody( V, G );
    $( 'vp' ).innerHTML = '<g class="rs" id="rs" font-family="'+RD.FONT+'">'+s.a+s.b+s.c+'</g>';
    mark();
  }

  function move() {
    $( 'vp' ).setAttribute( 'transform', 'translate('+cam.x+','+cam.y+') scale('+cam.k+')' );
    note();
  }

  function fitAll() {
    var r = room();
    cam.k = Math.min( ( r.w-24 )/G.w, ( r.h-24 )/G.h, 1.6 );
    cam.x = ( r.w-G.w*cam.k )/2;
    cam.y = ( r.h-G.h*cam.k )/2;
    move();
  }

  function centre( id ) {
    var r = $( 'cv' ).getBoundingClientRect();
    var g = G.n[id];
    if( !g ) {
      return;
    }
    cam.k = Math.min( 1.2, Math.max( 0.5, ( r.width-60 )/g.w ) );
    cam.x = r.width/2-( g.x+g.w/2 )*cam.k;
    cam.y = r.height/2-( g.y+g.h/2 )*cam.k;
    move();
  }

  function zoom( f, px, py ) {
    var k = Math.max( 0.02, Math.min( 6, cam.k*f ) );
    cam.x = px-( px-cam.x )*k/cam.k;
    cam.y = py-( py-cam.y )*k/cam.k;
    cam.k = k;
    move();
  }

  // ------------------------------------------------------------ state edits
  function remember() {
    undo.push( JSON.stringify( S ) );
    if( undo.length>200 ) {
      undo.shift();
    }
    redo = [];
  }

  function commit( fn, keep, fit ) {
    remember();
    fn( S );
    return redraw( keep, fit );
  }

  /** A state without its colours: what decides about the positions. */
  function shape( text ) {
    var s = JSON.parse( text );
    s.colK = 0;
    s.paint = 0;
    s.pw = 0;
    Object.keys( s.grp ).forEach( function ( id ) { s.grp[id].col = ''; } );
    return JSON.stringify( s );
  }

  function step( from, to ) {
    var root = S.root.join( '/' );
    var before = JSON.stringify( S );
    if( !from.length ) {
      return;
    }
    to.push( before );
    S = JSON.parse( from.pop() );
    if( drawn===ticket&&shape( before )===shape( JSON.stringify( S ) ) ) {
      repaint( true );
      return;
    }
    redraw( null, root===S.root.join( '/' ) ? 'same' : true );
    if( root!==S.root.join( '/' ) ) {
      only( null );
    }
  }

  function setLevels( id, n ) {
    commit( function ( s ) {
      if( id===RC.pkey( s.root ) ) {
        s.depth = Math.max( 1, n );
        delete s.ex[id];
        return;
      }
      s.ex[id] = n;
    }, id );
  }

  function clearBelow( id ) {
    commit( function ( s ) {
      Object.keys( s.ex ).forEach( function ( k ) {
        if( k===id||k.indexOf( id+'/' )===0 ) {
          delete s.ex[k];
        }
      } );
    }, id );
  }

  function setRoot( path ) {
    only( null );
    commit( function ( s ) { s.root = path; }, null, true );
  }

  // a register setting equal to the general one is no individual setting
  function setReg( s, key, on ) {
    if( on===( s.reg==='all' ) ) {
      delete s.regSel[key];
    } else {
      s.regSel[key] = on ? 1 : 0;
    }
  }

  function toggle( table, key ) {
    return function ( s ) {
      if( s[table][key] ) {
        delete s[table][key];
      } else {
        s[table][key] = 1;
      }
    };
  }

  // ------------------------------------------------- rearranging for a frame
  var FRAMES = [
    { id: 'win', t: '画面', w: 0, h: 0 }
   ,{ id: '16:9', t: '16:9', w: 16, h: 9 }
   ,{ id: '4:3', t: '4:3', w: 4, h: 3 }
   ,{ id: '1:1', t: '1:1', w: 1, h: 1 }
   ,{ id: 'a-land', t: 'A判 横', w: 297, h: 210 }
   ,{ id: 'a-port', t: 'A判 縦', w: 210, h: 297 }
  ];

  /** Run a paused calculation in short slices, so that the page stays usable. */
  function pump( gen, my ) {
    return new Promise( function ( done, fail ) {
      function slice() {
        var end = performance.now()+24;
        var r = { done: false };
        if( my!==ticket ) {
          fail( new Error( 'stale' ) );
          return;
        }
        try {
          while( !r.done&&performance.now()<end ) {
            r = gen.next();
          }
        } catch( err ) {
          fail( err );
          return;
        }
        if( r.done ) {
          done( r.value );
        } else {
          setTimeout( slice, 0 );
        }
      }
      slice();
    } );
  }

  /** What is in the view, whatever its position: blocks and opened levels. */
  function outline( view ) {
    return view.order.map( function ( id ) { return view.nodes[id].kids.length+( view.nodes[id].open ? '+' : '' ); } ).join( '' )+'|'+view.order.length+'|'+view.edges.length+'|'+view.root;
  }

  /** The arrangement in use: that of the frame, or the one without a frame. */
  function seat( s ) {
    if( s.fit ) {
      return s.fit;
    }
    s.flow = s.flow||{ seed: 1, alt: 0, map: null, sig: '' };
    return s.flow;
  }

  /** Width : height of the frame, 0 without one. */
  function ratioOf( s ) {
    return s.fit ? s.fit.w/s.fit.h : 0;
  }

  /** Number for the contents of a view: the same blocks and the same wires. */
  function print( view ) {
    var a = 5381;
    var b = 52711;
    function eat( t ) {
      var i;
      for( i=0; i<t.length; i++ ) {
        a = ( a*33^t.charCodeAt( i ) )>>>0;
        b = ( b*31+t.charCodeAt( i ) )>>>0;
      }
    }
    view.order.forEach( eat );
    view.edges.forEach( function ( e ) { eat( e.a+'>'+e.b ); } );
    return a.toString( 36 )+b.toString( 36 );
  }

  // ------------------------------------------ figures that stay as they are
  var AGAIN = '、図を並べ直しました。「元に戻す」で前の並びに戻せます';
  // what is said when there was no room for something new in such a figure
  var SAID = {
    open: 'ブロックの中に新しく表示するものの場所が無いため'+AGAIN, room: '新しく表示するものを置く場所が無いため'+AGAIN, way: '新しく表示する線の通り道が無いため'+AGAIN
   ,wider: '新しく表示するものの場所を空けるため、図の一部を少しずらしました。並びはそのままです'
  };

  /** Keep places under a number, and drop those that no state asks for. kin:
      that of the places from which they were made */
  function enter( T, kin ) {
    var id = 'places#'+( ++made );
    var text;
    if( Object.keys( bases ).length>=most ) {
      text = undo.join( '' )+redo.join( '' )+JSON.stringify( S ? S.hold : {} );
      Object.keys( bases ).forEach( function ( k ) {
        if( text.indexOf( '"'+k+'"' )<0 ) {
          delete bases[k];
        }
      } );
      most = Math.max( 60, 2*Object.keys( bases ).length );
    }
    bases[id] = { T: T, q: null, kin: kin||id };
    return id;
  }

  /** From now on everything in this figure stays where it is. */
  function fix( view, g ) {
    var levels = Object.keys( S.hold );
    delete S.hold[view.root];
    if( levels.length>20 ) {
      delete S.hold[levels[0]];
    }
    S.hold[view.root] = enter( RA.places( view, g ) );
  }

  /** The places for the level on display, null when it is to be arranged. */
  function baseOf( s ) {
    var id = s.auto ? '' : s.hold[RC.pkey( s.root )];
    return id&&has( bases, id ) ? bases[id] : null;
  }

  /** The state for a file: with the places themselves instead of their numbers */
  function stored() {
    var hold = {};
    Object.keys( S.hold ).forEach( function ( k ) {
      var b = bases[S.hold[k]];
      if( b ) {
        b.q = b.q||RA.pack( b.T );
        hold[k] = b.q;
      }
    } );
    return Object.assign( {}, S, { hold: hold } );
  }

  /** Arrange the figure again after every change, or leave everything where it
      is while signals come and go. */
  function setAuto( on ) {
    var ready = drawn===ticket;
    if( on===S.auto ) {
      return;
    }
    commit( function ( s ) {
      s.auto = on;
      s.hold = {};
      if( !on&&ready ) {
        fix( V, G );
      }
    }, whole() ? null : V.root, on ? 'same' : ( ready ? false : undefined ) ).then( function () {
      toast( on ? '自動再配置を ON にしました。表示を変えるたびに、見えているものに合わせて並べ直します' : '今の並びを固定しました。信号の表示を切り替えても、並びは変わりません', 5000 );
    } );
  }

  /** The arrangement for a view. In a fixed figure only what is new gets a
      place. Room for it is made with the figure as it is, if this can be done,
      else the figure is arranged after all. */
  function arrange( view, my ) {
    var base = baseOf( S );
    if( !base ) {
      return anew( view, my ).then( function ( g ) {
        if( !S.auto ) {
          fix( view, g );
        }
        return g;
      } );
    }
    return pump( RA.hold( view, S, base.T, function () { return RL.draw( view, S, ratioOf( S ), null ); } ), my ).then( function ( r ) {
      if( r.wider ) {
        // undo leads back to the figure as it was before
        S.hold[view.root] = enter( r.T, base.kin );
        moved = 'wider';
      } else if( r.G ) {
        base.q = r.T===base.T ? base.q : null;
        base.T = r.T;
      }
      if( r.G ) {
        return r.G;
      }
      return anew( view, my ).then( function ( g ) {
        fix( view, g );
        moved = r.why;
        return g;
      } );
    } );
  }

  /** What an arrangement has been made for */
  function sigOf( view ) {
    return outline( view )+'|'+S.lay.gap+S.strict;
  }

  /** The arrangement for everything in a view. */
  function anew( view, my ) {
    var f = seat( S );
    var ratio = ratioOf( S );
    var sig = sigOf( view );
    var key = print( view )+'|'+ratio+'|'+S.lay.gap+S.strict;
    if( f.map&&f.sig===sig ) {
      return Promise.resolve( RL.draw( view, S, ratio, f.map ) );
    }
    // back to a view that was there before, such as the one without UPF
    if( f.sig&&has( kept, key ) ) {
      f.map = kept[key];
      f.sig = sig;
      f.alt = 0;
      return Promise.resolve( RL.draw( view, S, ratio, f.map ) );
    }
    // opening or closing a block should not shuffle the rest of the figure
    return pump( RL.search( view, S, ratio, { seed: f.seed, effort: f.sig ? 0.5 : 1, old: f.map, stay: f.sig ? 0.25 : 0 } ), my ).then( function ( list ) {
      var g;
      var old;
      var k = 0;
      others = { sig: sig, ratio: ratio, list: list };
      if( avoid&&list.length>1 ) {
        k = JSON.stringify( list[0] )===avoid ? 1 : 0;
      }
      avoid = '';
      g = RL.draw( view, S, ratio, list[k] );
      if( f.map&&!f.sig ) {
        // asked again for the same view: never return something worse
        old = RL.draw( view, S, ratio, f.map );
        if( RL.quality( view, old, ratio )<=RL.quality( view, g, ratio ) ) {
          g = old;
          list.unshift( f.map );
        }
      }
      f.map = list[k];
      f.sig = sig;
      f.alt = k;
      if( Object.keys( kept ).length>40 ) {
        kept = {};
      }
      kept[key] = f.map;
      return g;
    } );
  }

  /** Rearrange the figure for a frame w : h. Nothing is hidden. */
  function reframe( id, title, w, h, spot ) {
    var was = { w: G.w, h: G.h, score: RC.score( V, G ), sig: outline( V ) };
    var same = S.fit&&S.fit.id===id&&Math.abs( S.fit.w/S.fit.h-w/h )<1e-6;
    var seed = same ? S.fit.seed+1 : 1;
    var map = seat( S ).map;
    aim = spot||null;
    return commit( function ( s ) {
      s.fit = { id: id, t: title, w: w, h: h, seed: seed, alt: 0, map: map, sig: '' };
      loose( s );
    }, null, !spot ).then( function () {
      var now;
      var big;
      var text;
      var done = S.fit&&S.fit.id===id&&S.fit.map;
      if( !done ) {
        return;
      }
      now = RC.score( V, G );
      text = 'まっすぐな線 '+now.straight+' / '+V.edges.length+' 本、交差 '+now.cross;
      // a comparison only makes sense with a figure of the same contents
      if( was.sig===outline( V ) ) {
        // size of the texts when both figures are put into the new frame
        big = Math.max( was.w/w, was.h/h )/Math.max( G.w/w, G.h/h );
        text = ( big>1.04 ? '文字 '+big.toFixed( 1 )+' 倍、' : '' )+text;
      }
      toast( title+( /[0-9]$/.test( title ) ? ' ' : '' )+'に収めました ('+text+')' );
    } );
  }

  function preset( id ) {
    var f = FRAMES.filter( function ( q ) { return q.id===id; } )[0];
    var r = $( 'cv' ).getBoundingClientRect();
    if( id==='win' ) {
      return reframe( id, f.t, Math.round( r.width-24 ), Math.round( r.height-24 ) );
    }
    return reframe( id, f.t, f.w, f.h );
  }

  /** The figure on display is to be arranged again, although it is fixed. */
  function loose( s ) {
    delete s.hold[RC.pkey( s.root )];
  }

  /** Are there further arrangements for the present view and frame? */
  function choices() {
    var fits = !!others&&others.sig===seat( S ).sig&&Math.abs( others.ratio-ratioOf( S ) )<1e-6;
    // a fixed figure can show less than it was arranged for
    return fits&&others.sig===sigOf( V )&&others.list.length>1;
  }

  /** Another good arrangement for the same view and frame. */
  function another() {
    var f = seat( S );
    var k;
    if( !choices() ) {
      avoid = JSON.stringify( f.map );
      commit( function ( s ) {
        var q = seat( s );
        q.seed += 1;
        q.map = null;
        q.sig = '';
        loose( s );
      }, null, true );
      return;
    }
    k = ( f.alt+1 )%others.list.length;
    commit( function ( s ) {
      var q = seat( s );
      q.alt = k;
      q.map = others.list[k];
      loose( s );
    }, null, true );
  }

  // the little window below the button
  function frameBox() {
    var box = $( 'pop' );
    var r = $( 'bTidy' ).getBoundingClientRect();
    var f = S.fit;
    var q = RC.score( V, G );
    var free = f&&f.id==='free';
    var n = V.order.filter( function ( id ) { return id!==V.root; } ).length;

    function chip( c ) {
      var w = c.w||$( 'cv' ).clientWidth;
      var h = c.h||$( 'cv' ).clientHeight;
      var k = 20/Math.max( w, h );
      return '<button data-fr="'+c.id+'" class="'+( f&&f.id===c.id ? 'cur' : '' )+'"><i style="width:'+Math.round( w*k )+'px;height:'+Math.round( h*k )+'px"></i>'+c.t+'</button>';
    }
    box.innerHTML = '<h3>枠に合わせて再配置</h3>'
     +'<p>線がなるべくまっすぐになるように並べ直し、図全体を枠に収めます。ブロック、ポート、線、文字は 1 つも隠しません。'+( S.auto ? '' : '自動再配置は OFF のままで、並べ直した図を固定します。' )+'</p>'
     +'<div class="chips">'+FRAMES.map( chip ).join( '' )+'</div>'
     +'<div class="own"><label>幅 <input id="fw" type="number" min="1" step="any" value="'+( free ? f.w : 21 )+'"></label><span>:</span><label>高さ <input id="fh" type="number" min="1" step="any" value="'+( free ? f.h : 9 )+'"></label><button data-fr="free" class="'+( free ? 'cur' : '' )+'">再配置</button></div>'
     +'<div class="own"><button data-fr="draw">画面上で範囲を描いて指定</button></div>'
     +'<p class="now">いまの図: 縦横比 '+( G.w/G.h ).toFixed( 2 )+( f ? ' (指定 '+esc( f.t )+')' : '' )+'、まっすぐな線 '+q.straight+' / '+V.edges.length+' 本、線の交差 '+q.cross+'<br>ブロック '+n+' 個、線 '+V.edges.length+' 本をすべて表示中</p>'
     +'<div class="own"><button data-fr="next">別の並びにする'+( choices() ? ' ('+( seat( S ).alt+1 )+'/'+others.list.length+')' : '' )+'</button>'+( f ? '<button data-fr="off">枠を外す</button>' : '' )+'</div>';
    box.classList.remove( 'off' );
    box.style.left = Math.max( 6, Math.min( r.left, innerWidth-box.offsetWidth-6 ) )+'px';
    box.style.top = r.bottom+6+'px';
    $( 'bTidy' ).setAttribute( 'aria-expanded', 'true' );
  }

  function closeFrameBox() {
    $( 'pop' ).classList.add( 'off' );
    $( 'bTidy' ).setAttribute( 'aria-expanded', 'false' );
  }

  // ----------------------------------------------------- files with the figure
  /** The window below the button that makes files of the figure. */
  function outBox() {
    var el = $( 'out' );
    var r = $( 'bOut' ).getBoundingClientRect();
    out = out||RE.defaults( S.fit, inClaude() );
    el.innerHTML = RE.box( RD.scene( V, G ), out, V.nodes[V.root].mod );
    el.classList.remove( 'off' );
    // where the button is scrolled away, the window stays in sight
    el.style.left = Math.max( 6, Math.min( r.left, innerWidth-el.offsetWidth-6 ) )+'px';
    el.style.top = Math.max( 6, Math.min( r.bottom+6, innerHeight-el.offsetHeight-6 ) )+'px';
    $( 'bOut' ).setAttribute( 'aria-expanded', 'true' );
  }

  function closeOut() {
    $( 'out' ).classList.add( 'off' );
    $( 'bOut' ).setAttribute( 'aria-expanded', 'false' );
  }

  function outClick( b ) {
    var d = b.dataset;
    if( d.ox ) {
      out.fmt = d.ox;
      outBox();
    } else if( d.oo ) {
      out = RE.pick( out, d.oo, Number( d.i ) );
      outBox();
    } else if( d.or ) {
      b.disabled = true;
      preset( d.or ).then( outBox );
    } else if( d.os ) {
      b.disabled = true;
      b.textContent = '作成中';
      produce();
    }
  }

  /** Make the file and hand it over. */
  function produce() {
    var name = V.nodes[V.root].mod;
    // the button shall show that something happens before the work begins
    return new Promise( function ( done ) { setTimeout( done, 30 ); } ).then( function () {
      return RE.make( { V: V, G: G, s: RD.scene( V, G ), name: name, tool: D.meta.tool, fit: S.fit }, out );
    } ).then( function ( f ) {
      return save( f.name, f.data, f.type, f.note );
    } ).catch( function ( err ) {
      toast( '出力できませんでした: '+err.message );
    } ).then( closeOut );
  }

  function frameClick( what ) {
    var w = Number( $( 'fw' ).value );
    var h = Number( $( 'fh' ).value );
    var ok = w>0&&h>0&&w/h<=20&&h/w<=20;
    if( what==='free'&&!ok ) {
      toast( '幅と高さは 1:20 から 20:1 の範囲で指定してください' );
      return;
    }
    closeFrameBox();
    if( what==='free' ) {
      reframe( 'free', w+':'+h, w, h );
    } else if( what==='draw' ) {
      drawing = { on: true, a: null };
      $( 'cv' ).classList.add( 'pen' );
      toast( '図を収めたい範囲を、画面上で斜めにドラッグしてください' );
    } else if( what==='next' ) {
      another();
    } else if( what==='off' ) {
      commit( function ( s ) {
        s.flow = { seed: 1, alt: 0, map: s.fit.map, sig: '' };
        s.fit = null;
        loose( s );
      }, null, true );
    } else {
      preset( what );
    }
  }

  /** The rectangle the user is drawing, in canvas coordinates. */
  function area( p ) {
    return { x: Math.min( drawing.a.x, p.x ), y: Math.min( drawing.a.y, p.y ), w: Math.abs( drawing.a.x-p.x ), h: Math.abs( drawing.a.y-p.y ) };
  }

  function showArea( p ) {
    var r = area( p );
    var b = $( 'area' );
    b.classList.remove( 'off' );
    b.style.left = r.x+'px';
    b.style.top = r.y+'px';
    b.style.width = r.w+'px';
    b.style.height = r.h+'px';
    b.textContent = Math.round( r.w )+' × '+Math.round( r.h );
  }

  function endArea( p ) {
    var r = p&&drawing.a ? area( p ) : null;
    var ok = r&&Math.min( r.w, r.h )>=40&&Math.max( r.w/r.h, r.h/r.w )<=20;
    drawing = { on: false, a: null };
    $( 'cv' ).classList.remove( 'pen' );
    $( 'area' ).classList.add( 'off' );
    if( ok ) {
      reframe( 'draw', '描いた範囲', Math.round( r.w ), Math.round( r.h ), r );
    } else if( p ) {
      toast( '範囲が小さすぎます。もう少し大きく描いてください' );
    }
  }

  /** Blocks move from their old to their new place, so that the eye follows. */
  function glide( old, was ) {
    var calm = matchMedia( '(prefers-reduced-motion: reduce)' ).matches;
    var s = was.k/cam.k;
    if( calm||V.order.length>400 ) {
      return;
    }
    $( 'rs' ).querySelectorAll( '.nd,.pt' ).forEach( function ( el ) {
      var id = el.dataset.n||V.ports[el.dataset.p].node;
      var a = old.n[id];
      var b = G.n[id];
      var x;
      var y;
      if( a ) {
        x = ( a.x*was.k+was.x-cam.x )/cam.k-b.x*s;
        y = ( a.y*was.k+was.y-cam.y )/cam.k-b.y*s;
        el.animate( [{ transform: 'translate('+x+'px,'+y+'px) scale('+s+')' }, { transform: 'none' }], { duration: 420, easing: 'cubic-bezier(.3,0,.2,1)' } );
      }
    } );
    $( 'rs' ).querySelectorAll( '.ed' ).forEach( function ( el ) {
      el.animate( [{ opacity: 0.15 }, { opacity: 1 }], { duration: 420, easing: 'ease-in' } );
    } );
  }

  // ------------------------------------------------ bundling signals by hand
  function blockName( id ) {
    var n = V.nodes[id];
    return n&&n.kind==='inst' ? n.name : 'logic';
  }

  /** Is a block open to its contents? One that only shows cells is not. */
  function isOpen( n ) {
    return !!n.open&&!n.semi;
  }

  function noBond() {
    return { L: null, on: {}, name: '', proto: 'AXI', own: '', col: '', from: 'a', far: true, edit: '', find: '', mine: {} };
  }

  /** The view state without the bundle that is being edited, and without
      those that become part of the new one. */
  function bondBase( gone ) {
    var s = Object.assign( {}, S, { grp: Object.assign( {}, S.grp ) } );
    [bond.edit].concat( gone||[] ).forEach( function ( id ) { delete s.grp[id]; } );
    return s;
  }

  /** Bundles made by hand that are among the chosen signals. */
  function absorbed() {
    var ids = {};
    picks().forEach( function ( q ) {
      [q.a, q.b].forEach( function ( p ) {
        if( bond.L.V.ports[p].man ) {
          ids[bond.L.V.ports[p].man] = 1;
        }
      } );
    } );
    return Object.keys( ids );
  }

  function picks() {
    return bond.L ? bond.L.list.filter( function ( q ) { return bond.on[q.id]; } ) : [];
  }

  function wiresOf( list ) {
    return list.reduce( function ( n, q ) { return n+q.nets.length; }, 0 );
  }

  /** Suggest kind, start and name until the user has set them. */
  function propose() {
    var list = picks();
    var g = RC.guess( bond.L, list );
    var nets = list.reduce( function ( all, q ) { return all.concat( q.nets ); }, [] );
    var old = absorbed().map( function ( id ) { return S.grp[id]; } )[0];
    if( old&&!bond.col ) {
      bond.col = old.col;
    }
    if( !bond.mine.proto ) {
      bond.proto = RC.HANDS.indexOf( g.proto )>=0||!g.proto ? g.proto : '*';
      bond.own = bond.proto==='*' ? g.proto : '';
    }
    if( !bond.mine.from ) {
      bond.from = g.from;
    }
    if( !bond.mine.name ) {
      bond.name = old ? old.name : RC.prefix( nets )||( g.proto||'bus' ).toLowerCase().replace( /[^a-z0-9]+/g, '_' );
    }
  }

  /** Signals that belong together with a net by the first part of their names. */
  function family( list, net ) {
    var head = RC.head( net );
    var hits = list.filter( function ( q ) { return head&&q.nets.every( function ( n ) { return n.indexOf( head )===0; } ); } );
    return hits.length>=3 ? hits : list.filter( function ( q ) { return !q.bus; } );
  }

  /** Choose the two blocks. nets: signals to begin with, alone: only those. */
  function setPair( q, nets, alone ) {
    var list;
    var first;
    bond.L = RC.links( M, bondBase(), q.box, q.a, q.b );
    M.use( S );
    bond.on = {};
    bond.find = '';
    list = bond.L.list;
    first = list.filter( function ( x ) { return nets.length&&x.nets.some( function ( n ) { return nets.indexOf( n )>=0; } ); } );
    if( !alone ) {
      first = first.concat( family( list, nets[0]||'' ) );
    }
    first.forEach( function ( x ) { bond.on[x.id] = 1; } );
    propose();
    showPair();
  }

  /** The two ends of a wire as a pair of blocks. */
  function endsOf( e ) {
    return RC.ends( V, e );
  }

  function samePair( q ) {
    var L = bond.L;
    var fits = L&&q&&( ( q.a===L.a&&q.b===L.b )||( q.a===L.b&&q.b===L.a ) );
    return !!fits&&q.box===L.box;
  }

  /** Wires at a point of the figure that can be bundled. */
  function wiresAt( hit ) {
    return V.edges.filter( function ( e ) {
      var at = hit.t==='e' ? e.id===hit.id : e.a===hit.id||e.b===hit.id;
      return at&&e.cls!=='clk'&&e.cls!=='rst'&&!e.upf&&!RC.isBench( e )&&!!endsOf( e );
    } );
  }

  function openBond( hit, alone ) {
    var e = hit ? wiresAt( hit )[0] : null;
    if( hit&&!e ) {
      toast( 'まとめられる線がつながっていません' );
      return;
    }
    showTab( 'grp' );
    if( e ) {
      setPair( endsOf( e ), Object.keys( e.nets ), alone );
      side();
      mark();
    }
  }

  /** A click on the figure while signals are being chosen. */
  function tapBond( hit ) {
    var all = hit&&( hit.t==='e'||hit.t==='p' ) ? wiresAt( hit ) : [];
    var fit = all.filter( function ( e ) { return samePair( endsOf( e ) ); } );
    var nets = {};
    var rows;
    var off;
    if( !all.length ) {
      return;
    }
    if( !bond.L ) {
      setPair( endsOf( all[0] ), Object.keys( all[0].nets ), false );
    } else if( !fit.length ) {
      toast( '接続元と接続先が同じ信号だけを選べます ('+blockName( bond.L.a )+' と '+blockName( bond.L.b )+' の間)' );
      return;
    } else {
      fit.forEach( function ( e ) { Object.assign( nets, e.nets ); } );
      rows = bond.L.list.filter( function ( q ) { return q.nets.some( function ( n ) { return has( nets, n ); } ); } );
      off = rows.some( function ( q ) { return !bond.on[q.id]; } );
      rows.forEach( function ( q ) { pickRow( q.id, off ); } );
      propose();
    }
    side();
    mark();
  }

  function pickRow( id, on ) {
    if( on ) {
      bond.on[id] = 1;
    } else {
      delete bond.on[id];
    }
  }

  /** After the view has changed: the same choice in the new view. */
  function keepBond() {
    var L = bond.L;
    var there = L&&V.nodes[L.a]&&V.nodes[L.b]&&V.nodes[L.box]&&V.nodes[L.box].open;
    if( !L ) {
      return;
    }
    if( !there ) {
      bond = noBond();
      return;
    }
    bond.L = RC.links( M, bondBase(), L.box, L.a, L.b );
    M.use( S );
    if( !bond.L.list.length ) {
      bond = noBond();
    }
  }

  function kindName() {
    return bond.proto==='*' ? bond.own.trim() : bond.proto;
  }

  function makeBond() {
    var made = RC.bind( M, bondBase( absorbed() ), bond.L, picks(), { name: bond.name.trim()||'bus', proto: kindName(), col: bond.col, from: bond.from, far: bond.far } );
    M.use( S );
    return made;
  }

  function endBond() {
    var made = makeBond();
    var n = wiresOf( picks() );
    var id = bond.edit;
    var gone = absorbed();
    var k = 1;
    var keep = whole() ? null : bond.L.a;
    if( !made.at.length ) {
      toast( '選んだ信号は、すでに 1 本にまとまっています' );
      return;
    }
    while( !id ) {
      id = has( S.grp, 'g'+k ) ? '' : 'g'+k;
      k += 1;
    }
    bond = noBond();
    if( innerWidth<=820 ) {
      hidePanel();
    }
    tab = 'info';
    only( null );
    commit( function ( s ) {
      var live;
      gone.concat( [id] ).forEach( function ( q ) { delete s.grp[q]; } );
      s.grp[id] = made;
      live = RC.alive( M, s );
      Object.keys( s.grp ).forEach( function ( q ) {
        if( !live[q] ) {
          delete s.grp[q];
        }
      } );
    }, keep ).then( function () {
      // show what has been made, in its own colour
      var p = Object.keys( V.ports ).filter( function ( k ) { return V.ports[k].man===id; } )[0];
      only( p ? { t: 'p', id: p, calm: true } : null );
      side();
      toast( n+' 本を '+made.name+( made.proto ? ' <'+made.proto+'>' : '' )+' にまとめました' );
    } );
  }

  /** Change a bundle: needs a place in the figure where it is a wire. */
  function editBond( id ) {
    var g = S.grp[id];
    var e = V.edges.filter( function ( q ) { return V.ports[q.a].man===id||V.ports[q.b].man===id; } ).sort( function ( p, q ) {
      return Object.keys( q.nets ).length-Object.keys( p.nets ).length;
    } )[0];
    if( !e ) {
      toast( 'この信号は、いまの図に線として出ていません。表示してから編集してください' );
      return;
    }
    showTab( 'grp' );
    bond.edit = id;
    bond.name = g.name;
    bond.proto = g.proto===''||RC.HANDS.indexOf( g.proto )>=0 ? g.proto : '*';
    bond.own = bond.proto==='*' ? g.proto : '';
    bond.col = g.col;
    bond.far = g.far;
    bond.mine = { name: true, proto: true };
    setPair( endsOf( e ), Object.keys( e.nets ), true );
    bond.from = startOf( g )||bond.from;
    bond.mine.from = true;
    side();
    mark();
  }

  /** Side of the chosen pair from which a stored bundle starts. */
  function startOf( g ) {
    var hit = '';
    ['a', 'b'].forEach( function ( k ) {
      var n = bond.L.V.nodes[bond.L[k]];
      var names = picks().map( function ( q ) { return bond.L.V.ports[q[k]]; } ).filter( function ( p ) { return p.src; } ).map( function ( p ) { return p.src.n; } );
      var at = g.at.filter( function ( q ) { return q.m===n.mod&&names.length&&q.p.indexOf( names[0] )>=0; } )[0];
      if( at&&!hit ) {
        hit = ( at.d==='o' )===( bond.L[k]!==bond.L.box ) ? k : ( k==='a' ? 'b' : 'a' );
      }
    } );
    return hit;
  }

  function dropBond( id ) {
    if( bond.edit===id ) {
      bond = noBond();
    }
    commit( function ( s ) { delete s.grp[id]; }, whole() ? null : V.root );
  }

  /** Bring the two blocks into view when the panel or the zoom hides them. */
  function showPair() {
    var L = bond.L;
    var r = room();
    var a = G.n[L.a];
    var b = G.n[L.b];
    var box = { x: Math.min( a.x, b.x ), y: Math.min( a.y, b.y ) };
    var seen;
    box.w = Math.max( a.x+a.w, b.x+b.w )-box.x;
    box.h = Math.max( a.y+a.h, b.y+b.h )-box.y;
    seen = cam.x+box.x*cam.k>=0&&cam.x+( box.x+box.w )*cam.k<=r.w;
    seen = seen&&cam.y+box.y*cam.k>=0&&cam.y+( box.y+box.h )*cam.k<=r.h;
    // far too small to hit a wire counts as hidden
    seen = seen&&( cam.k>0.45||innerWidth>820 );
    if( !seen ) {
      cam.k = Math.min( ( r.w-40 )/box.w, ( r.h-40 )/box.h, 1.4 );
      cam.x = ( r.w-box.w*cam.k )/2-box.x*cam.k;
      cam.y = ( r.h-box.h*cam.k )/2-box.y*cam.k;
      move();
    }
  }

  function bondPane() {
    var L = bond.L;
    var h;
    var made;
    var n;
    var from;
    var to;
    var mods;
    if( !L ) {
      return bondStart();
    }
    n = wiresOf( picks() );
    from = L[bond.from];
    to = L[bond.from==='a' ? 'b' : 'a'];
    made = n>1 ? makeBond() : { at: [] };
    mods = made.at.map( function ( a ) { return a.m; } ).filter( uniq );
    h = '<div class="ends"><b>'+esc( blockName( from ) )+' → '+esc( blockName( to ) )+'</b><button data-bd="swap" title="接続元と接続先を入れ替える">向きを入替</button></div>';
    h += '<div class="set"><label for="bproto">種類</label><select id="bproto">'+RC.HANDS.map( function ( k ) { return '<option'+( bond.proto===k ? ' selected' : '' )+'>'+k+'</option>'; } ).join( '' )
      +'<option value=""'+( bond.proto==='' ? ' selected' : '' )+'>指定なし</option><option value="*"'+( bond.proto==='*' ? ' selected' : '' )+'>その他 (入力)</option></select>'
      +( bond.proto==='*' ? '<label for="bown">種類の名前</label><input type="text" id="bown" value="'+esc( bond.own )+'" placeholder="例: MyBus">' : '' )
      +'<label for="bname">名前</label><input type="text" id="bname" value="'+esc( bond.name )+'"><span class="cl">色</span>'+swatches( bond.col, 'data-bc', S.colK[kindName()]||RD.COL.bus )+'</div>';
    h += '<label class="f"><input type="checkbox" id="bfar"'+( bond.far ? ' checked' : '' )+'><span>つながる階層もまとめる</span></label>';
    h += '<p class="note">'+( mods.length||n<2 ? 'まとまるモジュール: '+( esc( mods.join( ', ' ) )||'-' ) : '選んだ信号は、すでに 1 本にまとまっています。' )+'</p>';
    h += '<h3>信号 ('+n+' / '+wiresOf( L.list )+' 本を選択)</h3><p class="note">図の線を選んでも切り替わります。</p>';
    h += '<div class="f"><input type="text" id="bfind" placeholder="絞り込み (例: dma_*)" value="'+esc( bond.find )+'" style="flex:1;min-width:0"><button data-bd="all">全選択</button><button data-bd="none">全解除</button></div>';
    h += '<div class="sig">'+rowsShown().map( function ( q ) {
      return '<label><input type="checkbox" data-bs="'+esc( q.id )+'"'+( bond.on[q.id] ? ' checked' : '' )+'><span>'+esc( q.name )+'</span><i>'+( q.nets.length>1 ? q.nets.length+' 本' : ( q.out===( bond.from==='a' ) ? '→ ' : '← ' )+q.w )+'</i></label>';
    } ).join( '' )+'</div>';
    h += '<div class="act"><button class="go" data-bd="ok"'+( n<2||!made.at.length ? ' disabled' : '' )+'>'+n+' 本をまとめる</button><button data-bd="cancel">やめる</button></div>';
    return h;
  }

  function rowsShown() {
    return bond.L.list.filter( function ( q ) { return match( q.name, bond.find )||q.nets.some( function ( n ) { return match( n, bond.find ); } ); } );
  }

  function bondStart() {
    var list = RC.pairs( V ).slice( 0, 30 );
    var h = '<h3>信号をまとめる</h3><p class="note">接続元と接続先が同じ信号を、1 本の線にまとめます。図の線かポートを選ぶか、下の候補から始めてください。</p>';
    h += '<h3>候補 (いま表示中)</h3>'+( list.map( function ( q, i ) {
      return '<button class="pair" data-bp="'+i+'"><span>'+esc( blockName( q.a ) )+' と '+esc( blockName( q.b ) )+'<small>'+esc( q.head ? q.head+'*' : ( list.some( function ( x ) { return x.head&&x.a===q.a&&x.b===q.b; } ) ? 'すべて' : q.nets.slice( 0, 3 ).join( ', ' )+' など' ) )+'</small></span>'+q.nets.length+' 本</button>';
    } ).join( '' )||'<p class="note">まとめられる線の組はありません。</p>' );
    h += '<h3>手動でまとめた信号</h3>'+( Object.keys( S.grp ).map( function ( id ) {
      var g = S.grp[id];
      return '<div class="mine"><i class="if" style="border-color:'+( g.col||S.colK[g.proto]||RD.COL.bus )+'"></i><span>'+esc( g.name+( g.proto ? ' <'+g.proto+'>' : '' ) )+'<small>'+esc( g.at.map( function ( a ) { return a.m; } ).filter( uniq ).join( ', ' ) )+'</small></span><button data-be="'+id+'">編集</button><button data-bx="'+id+'">解除</button></div>';
    } ).join( '' )||'<p class="note">まだありません。</p>' );
    return h;
  }

  // ----------------------------------------------------------------- colours
  var PAL = [['#1f5fd0', '青'], ['#0891b2', '水色'], ['#12893b', '緑'], ['#a16207', '黄土'], ['#d0312d', '赤'], ['#c026a3', '桃'], ['#7c3aed', '紫'], ['#6b7280', '灰'], ['#1b1d21', '黒']];
  var KINDS = { clk: 'クロック', rst: 'リセット', dat: 'データ', sig: '1bit 信号', bus: '種類なしの IF', ctl: 'UPF の制御信号', pwr: '電源', gnd: 'グランド', tlm: 'TLM 接続', vif: 'virtual interface', han: 'シーケンサの参照' };

  /** A row of colour buttons. attr: attribute that tells what is coloured. */
  function swatches( cur, attr, shown ) {
    var own = cur&&!PAL.some( function ( p ) { return p[0]===cur; } );
    return '<div class="sw">'+PAL.map( function ( p ) {
      return '<button class="sc'+( cur===p[0] ? ' cur' : '' )+'" style="background:'+p[0]+'" '+attr+' data-c="'+p[0]+'" title="'+p[1]+'" aria-label="'+p[1]+'"></button>';
    } ).join( '' )+'<label class="sc any'+( own ? ' cur' : '' )+'" title="ほかの色"><input type="color" '+attr+' value="'+( cur||shown||PAL[0][0] )+'" aria-label="ほかの色"></label>'
      +( cur ? '<button class="std" '+attr+' data-c="" title="標準の色に戻す" aria-label="標準の色に戻す">×</button>' : '' )+'</div>';
  }

  function thick( kind ) {
    return !has( RD.COL, kind )||kind==='bus'||kind==='vif';
  }

  function kindColour( kind ) {
    return S.colK[kind]||RD.COL[kind]||RD.COL.bus;
  }

  /** Colours change no position: paint the figure that is there again. */
  function recolour( fn ) {
    if( drawn!==ticket ) {
      // a new figure is on its way, let it bring the colours along
      commit( fn, V.root );
      return;
    }
    remember();
    fn( S );
    repaint( true );
  }

  /** The same figure with the colours of the state. calm: a coloured signal
      is shown in its colour, not as a selection */
  function repaint( calm ) {
    var base = baseOf( S );
    V = viewOf();
    RC.texts( V, S );
    if( base ) {
      RA.fit( V, G, base.T );
    }
    if( sel&&calm ) {
      sel.calm = true;
    }
    paint();
    chrome();
  }

  /** Choose a power state. It changes colours, but no position. */
  function setPower( pw ) {
    if( JSON.stringify( S.pw )===JSON.stringify( pw ) ) {
      return;
    }
    // the whole figure shows the state, so nothing stays highlighted
    only( null );
    if( drawn!==ticket||!S.upf ) {
      commit( function ( s ) {
        s.pw = pw;
        s.upf = true;
      }, whole() ? null : V.root );
      return;
    }
    remember();
    S.pw = pw;
    repaint( false );
    trail( 'first' );
  }

  /** Colour signals, on all levels they pass. An empty colour removes it. */
  function dye( hits, col ) {
    var list = hits.map( function ( hit ) {
      var sig = hit.t==='n' ? null : RY.signalOf( M, V, hit );
      return sig&&sig.s&&sig.s.length ? { man: manOf( hit ), name: sig.name, s: sig.s } : null;
    } ).filter( Boolean );
    if( !list.length ) {
      return;
    }
    recolour( function ( s ) {
      list.forEach( function ( q ) {
        var all = M.trace( RC.spread( q.s ) );
        var k = 1;
        // the new colour replaces older ones of the same signal
        Object.keys( s.paint ).forEach( function ( id ) {
          if( RC.spread( s.paint[id].s ).some( function ( v ) { return has( all, RC.pkey( v[0] )+'|'+v[1] ); } ) ) {
            delete s.paint[id];
          }
        } );
        if( q.man ) {
          s.grp[q.man].col = col;
        } else if( col ) {
          while( has( s.paint, 'c'+k ) ) {
            k += 1;
          }
          s.paint['c'+k] = { col: col, name: q.name, s: q.s };
        }
      } );
    } );
  }

  // ------------------------------------------------- borders and text sizes
  /** Change a size of all that is chosen. The figure is laid out again in the
      same arrangement. */
  function resize( what, how ) {
    var hits = chosen();
    if( !hits.length ) {
      return Promise.resolve();
    }
    sel.calm = true;
    return commit( function ( s ) { RY.change( M, V, s, hits, what, how, allOf ); }, hits[0].t==='n' ? hits[0].id : V.root );
  }

  /** Buttons for sizes, in the panel and in the context menu. */
  function lookClick( b ) {
    var d = b.dataset;
    if( has( d, 'lk' ) ) {
      resize( d.lk, Number( d.d ) ? { d: Number( d.d ) } : {} );
    } else if( has( d, 'la' ) ) {
      allOf = d.la==='1';
      side();
    } else if( has( d, 'lx' ) ) {
      commit( function ( s ) { delete s.look[d.lx][d.key]; }, V.root );
    } else if( has( d, 'lr' ) ) {
      commit( function ( s ) { s.look = { n: {}, m: {}, s: {} }; }, V.root );
    } else if( has( d, 'lg' ) ) {
      goTo( d.lg );
    } else if( has( d, 'lm' ) ) {
      many = !many;
      side();
    } else if( has( d, 'ln0' ) ) {
      only( null );
      mark();
      side();
    } else {
      return false;
    }
    return true;
  }

  /** Show a block of the list, and open the levels above it if need be. */
  function goTo( id ) {
    if( V.nodes[id] ) {
      only( { t: 'n', id: id } );
      mark();
      centre( id );
      side();
    } else {
      reveal( { p: id.split( '#' )[0].split( '/' ) } );
    }
  }

  /** What is chosen, with all that can be changed about it. */
  function chosenBox() {
    var hits = chosen();
    var signals = hits.filter( function ( h ) { return h.t!=='n'; } );
    var cols = signals.map( ownColour );
    var names = hits.map( function ( h ) {
      var n = h.t==='n' ? V.nodes[h.id] : null;
      return n ? n.name||'logic' : ( RY.signalOf( M, V, h )||{ name: '' } ).name;
    } );
    var h = '';
    if( !hits.length ) {
      return '<p class="note">図のブロック、ポート、線を選ぶと、枠線の太さ、文字の大きさ、色をここで変えられます。Shift か Ctrl を押しながら選ぶか、「続けて選ぶ」を押すと、いくつかをまとめて変えられます。</p>';
    }
    h = hits.length>1 ? '<p><b>'+hits.length+' 個を選択中</b><br><span class="note">'+esc( names.slice( 0, 8 ).join( ', ' ) )+( names.length>8 ? ' ほか '+( names.length-8 )+' 個' : '' )+'</span></p>' : '<p><b>'+esc( names[0] )+'</b> を選択中</p>';
    h += RY.box( M, S, V, hits, allOf, false );
    if( signals.some( function ( q ) { return !thingOf( q ).upf; } ) ) {
      h += '<div class="sz"><span>信号の色</span>'+swatches( cols.every( function ( c ) { return c===cols[0]; } ) ? cols[0] : '', 'data-sc', '' )+'</div>';
    }
    return h;
  }

  /** A size was typed in: px for a border, percent for a text. */
  function typed( el ) {
    var v = Number( el.value );
    if( v>0 ) {
      return resize( el.dataset.lv, { v: el.dataset.lv==='b' ? v : v/100 } );
    }
    side();
    return Promise.resolve();
  }

  function thingOf( hit ) {
    return hit.t==='e' ? edgeOf( hit ) : V.ports[hit.id];
  }

  /** The bundle made by hand that a wire or a port shows. */
  function manOf( hit ) {
    var e = hit.t==='e' ? edgeOf( hit ) : null;
    if( e ) {
      return e.cls==='bus' ? V.ports[e.a].man||V.ports[e.b].man||'' : '';
    }
    return V.ports[hit.id] ? V.ports[hit.id].man||'' : '';
  }

  /** Own colour of a wire or a port, without the colour of its kind. */
  function ownColour( hit ) {
    var p = hit.t==='e' ? edgeOf( hit ) : V.ports[hit.id];
    var man = manOf( hit );
    return man ? S.grp[man].col : ( p ? p.tint : '' );
  }

  /** AMBA first, then other interfaces, then single signals. */
  function kindList( kinds ) {
    var last = ['bus', 'clk', 'rst', 'dat', 'sig', 'tlm', 'vif', 'han', 'ctl', 'pwr', 'gnd'];
    function place( k ) {
      var hand = RC.HANDS.indexOf( k );
      return last.indexOf( k )>=0 ? 200+last.indexOf( k ) : ( hand>=0 ? hand : 100 );
    }
    return Object.keys( kinds ).sort( function ( a, b ) { return place( a )-place( b )||( a<b ? -1 : 1 ); } );
  }

  function colourPane() {
    var kinds = RC.kinds( V );
    var ids = kindList( kinds );
    var mans = Object.keys( S.grp ).filter( function ( id ) { return S.grp[id].col; } );
    var sized = RY.count( S );
    var h = '<h3>選んだものの見た目</h3>'+chosenBox()+'<div class="btns"><button data-lm="1" aria-pressed="'+many+'" title="押している間は、選ぶたびに対象が増えます">続けて選ぶ</button>'+( chosen().length ? '<button data-ln0="1">選択を外す</button>' : '' )+'</div>';
    if( sized ) {
      h += '<h3>枠線と文字の個別指定 ('+sized+')</h3>'+RY.list( S, V )+'<div class="btns"><button data-lr="1">枠線と文字をすべて標準に戻す</button></div>';
    }
    h += '<h3>種類ごとの色 (いま表示中の信号)</h3><p class="note">選んだ色は、その種類の線とポートすべてに付きます。</p>';
    h += ids.map( function ( k ) {
      return '<div class="kd"><p><i class="'+( thick( k ) ? 'if' : '' )+'" style="border-color:'+kindColour( k )+'"></i><b>'+esc( KINDS[k]||k )+'</b><span>'+( kinds[k] ? '線 '+kinds[k]+' 本' : '線の表示なし' )+'</span></p>'+swatches( S.colK[k]||'', 'data-ck="'+esc( k )+'"', kindColour( k ) )+'</div>';
    } ).join( '' );
    h += '<h3>信号ごとの色</h3><p class="note">線かポートを選んで色を付けます。右クリック (スマートフォンは長押し) でも選べます。つながる階層にも同じ色が付きます。</p>';
    h += mans.map( function ( id ) { return mine( S.grp[id].col, S.grp[id].name, 'まとめた信号', 'data-cg="'+id+'"' ); } ).join( '' );
    h += Object.keys( S.paint ).map( function ( id ) { return mine( S.paint[id].col, S.paint[id].name, '', 'data-cp="'+id+'"' ); } ).join( '' );
    if( Object.keys( S.colK ).length+mans.length+Object.keys( S.paint ).length ) {
      h += '<div class="btns"><button data-cr="1">すべて標準の色に戻す</button></div>';
    }
    return h;
  }

  function mine( col, name, note, attr ) {
    return '<div class="mine"><i class="if" style="border-color:'+col+'"></i><span>'+esc( name )+( note ? '<small>'+note+'</small>' : '' )+'</span><button '+attr+' aria-label="標準の色に戻す">×</button></div>';
  }

  function setKind( k, col ) {
    recolour( function ( s ) {
      if( col ) {
        s.colK[k] = col;
      } else {
        delete s.colK[k];
      }
    } );
  }

  function legend() {
    var kinds = RC.kinds( V );
    var out = [];
    var seen = {};
    var from = {};
    function add( col, name, wide ) {
      out.push( '<b'+( wide ? ' class="if"' : '' )+' style="border-color:'+col+'"></b>'+esc( name ) );
    }
    if( S.sup!=='only'||!S.upf ) {
      add( kindColour( 'clk' ), 'クロック' );
      add( kindColour( 'dat' ), 'データ' );
      if( kindColour( 'rst' )===kindColour( 'sig' ) ) {
        add( kindColour( 'rst' ), 'リセット / 1bit' );
      } else {
        add( kindColour( 'rst' ), 'リセット' );
        add( kindColour( 'sig' ), '1bit' );
      }
      add( RD.COL.bus, 'IF', true );
    }
    kindList( kinds ).forEach( function ( k ) {
      var listed = ( thick( k )&&S.colK[k] )||/^(pwr|ctl|tlm|vif|han)$/.test( k );
      if( listed ) {
        add( kindColour( k ), KINDS[k]||k, k!=='ctl'&&k!=='tlm'&&k!=='han' );
      }
    } );
    // where the components of a testbench come from
    V.order.forEach( function ( id ) {
      var u = V.nodes[id].u;
      if( u&&u.k!=='root' ) {
        from[u.k==='iface' ? 'iface' : u.o] = 1;
      }
    } );
    ['own', 'uvm', 'vip', 'iface'].forEach( function ( k ) {
      if( from[k] ) {
        out.push( '<b class="dead" style="background:'+RD.GROUND[k][0]+'"></b>'+( k==='iface' ? 'interface' : RM.ORIGIN[k] ) );
      }
    } );
    // what the synthesis makes of the modules
    RH.ORDER.forEach( function ( k ) {
      if( V.order.some( function ( id ) { return !!V.nodes[id].role&&V.nodes[id].role.k===k; } ) ) {
        out.push( '<b class="dead" style="background:'+RD.GROUND[k][0]+'"></b>'+RH.KIND[k].n );
      }
    } );
    // single signals and bundles, as far as they are in the figure
    Object.keys( V.ports ).forEach( function ( k ) { seen[V.ports[k].tint] = 1; } );
    [S.grp, S.paint].forEach( function ( list ) {
      Object.keys( list ).forEach( function ( id ) {
        if( list[id].col&&has( seen, list[id].col ) ) {
          add( list[id].col, list[id].name, true );
        }
      } );
    } );
    // what the test uses
    RJ.GROUPS.forEach( function ( g ) {
      var ports = Object.keys( V.ports ).map( function ( p ) { return V.ports[p]; } );
      var nodes = V.order.map( function ( id ) { return V.nodes[id]; } );
      var used = S.dft&&V.edges.concat( nodes, ports ).some( function ( x ) { return !!x.test&&x.test.g===g; } );
      if( used ) {
        add( RJ.colourOf( S, g ), 'テスト: '+RJ.GROUP[g].n, true );
      }
    } );
    if( V.left ) {
      out.push( '<span>テストに関係しないブロック '+V.left+' 個は省略</span>' );
    }
    if( V.edges.some( function ( e ) { return e.cut; } ) ) {
      out.push( '<b class="cut"></b>タイミングを確認しない線' );
    }
    if( V.pw ) {
      out.push( '<b class="dead"></b>電源 OFF' );
    }
    $( 'leg' ).innerHTML = ( S.auto ? '' : '<span class="fx">並びを固定中</span>' )+out.join( '' )+'<span>ポートの矢印は信号の向き</span>';
  }

  // ------------------------------------------- wires or names, clock and reset
  /** Draw a signal as a wire or only write its name. */
  function setWord( word, mode ) {
    commit( function ( s ) {
      var base = word.cls==='clk' ? s.clk : ( word.cls==='rst' ? s.rst : 'line' );
      if( base===mode ) {
        delete s.wire[word.k];
      } else {
        s.wire[word.k] = mode;
      }
    }, whole() ? null : V.root );
  }

  function flip( k ) {
    commit( function ( s ) { s[k] = s[k]==='line' ? 'label' : 'line'; }, whole() ? null : V.root );
  }

  /** Put signals into the figure, or take them out of it. */
  function showSignals( list, on ) {
    var gone = !on&&!!sel&&sel.t==='e';
    if( gone ) {
      only( null );
    }
    commit( function ( s ) { RI.change( s, list, on ); }, whole() ? null : V.root );
  }

  /** Signals at a port whose wires are not in the figure */
  function hiddenAt( pid ) {
    return RI.list( M, S, V ).filter( function ( q ) { return !q.on&&!q.said&&has( q.p, pid ); } );
  }

  // -------------------------------------------------------------- selection
  /** Is the selected thing still part of the figure? */
  function there( hit ) {
    // what was chosen in a tab or in a text
    if( 'swj'.indexOf( hit.t )>=0 ) {
      return true;
    }
    return hit.t==='n' ? !!V.nodes[hit.id] : ( hit.t==='p' ? !!V.ports[hit.id] : !!edgeOf( hit ) );
  }

  function edgeOf( hit ) {
    return V.edges.filter( function ( x ) { return hit.k ? x.a+'>'+x.b===hit.k : x.id===hit.id; } )[0];
  }

  /** Chosen signals are highlighted, other signals of the two blocks dashed. */
  function markBond( rs ) {
    var on = {};
    var can = {};
    var state = {};
    bond.L.list.forEach( function ( q ) {
      q.nets.forEach( function ( n ) {
        can[n] = 1;
        if( bond.on[q.id] ) {
          on[n] = 1;
        }
      } );
    } );
    V.edges.forEach( function ( e ) {
      var nets = Object.keys( e.nets );
      if( samePair( endsOf( e ) )&&nets.some( function ( n ) { return has( can, n ); } ) ) {
        state[e.id] = nets.some( function ( n ) { return has( on, n ); } ) ? 'on' : 'can';
      }
    } );
    rs.querySelectorAll( '.ed' ).forEach( function ( n ) {
      if( state[n.dataset.e] ) {
        n.classList.add( state[n.dataset.e] );
      }
    } );
    rs.classList.add( 'dim' );
  }

  /** The selection as a list of blocks, ports and wires. */
  function chosen() {
    return sel&&/^[npe]$/.test( sel.t ) ? [sel].concat( also ) : [];
  }

  /** Frames around chosen blocks, while the figure shows them as they are. */
  function frames() {
    var list = chosen().filter( function ( h ) { return h.t==='n'; } );
    var g;
    if( !list.length ) {
      return;
    }
    g = document.createElementNS( 'http://www.w3.org/2000/svg', 'g' );
    g.setAttribute( 'class', 'chosen' );
    g.innerHTML = list.map( function ( h ) {
      var q = G.n[h.id];
      return '<rect x="'+( q.x-6 )+'" y="'+( q.y-6 )+'" width="'+( q.w+12 )+'" height="'+( q.h+12 )+'" rx="4"/>';
    } ).join( '' );
    $( 'rs' ).appendChild( g );
  }

  function mark() {
    var rs = $( 'rs' );
    var on = {};
    var blocks = {};
    var links = {};
    var bright = true;
    var e;
    if( !rs ) {
      return;
    }
    rs.querySelectorAll( '.on,.can' ).forEach( function ( n ) { n.classList.remove( 'on', 'can' ); } );
    rs.querySelectorAll( '.chosen' ).forEach( function ( n ) { n.remove(); } );
    rs.classList.remove( 'dim' );
    if( bond.L ) {
      markBond( rs );
      return;
    }
    // what has just got a colour or a size is shown as it is
    if( !sel||sel.calm ) {
      frames();
      return;
    }
    if( 'swj'.indexOf( sel.t )>=0 ) {
      e = targets();
      if( RK.count( e ) ) {
        put( e.e, e.p, e.n );
      }
      return;
    }
    V.edges.forEach( function ( x ) {
      ( links[x.a] = links[x.a]||[] ).push( x );
      ( links[x.b] = links[x.b]||[] ).push( x );
    } );
    chosen().forEach( function ( hit ) {
      if( hit.t==='n' ) {
        block( hit.id );
      } else {
        net( hit );
      }
    } );
    put( on, on, blocks, bright );
    function block( id ) {
      var cell = /^(iso|psw|ret)$/.test( V.nodes[id].kind );
      blocks[id] = 1;
      if( cell ) {
        // a cell is shown with its wires: the signal, the control, the supply
        bright = false;
        V.edges.forEach( function ( x ) {
          if( V.ports[x.a].node===id||V.ports[x.b].node===id ) {
            on[x.id] = 1;
            on[x.a] = 1;
            on[x.b] = 1;
          }
        } );
      }
    }
    /** Wires that share a port are one net; expanded boundaries pass it on. */
    function net( hit ) {
      var wire = hit.t==='e' ? edgeOf( hit ) : null;
      var queue = [wire ? wire.a : hit.id];
      var p;
      bright = false;
      while( queue.length ) {
        p = queue.pop();
        if( !has( on, p ) ) {
          on[p] = 1;
          follow( links[p]||[], queue );
          through( p ).forEach( function ( q ) { queue.push( q ); } );
        }
      }
    }
    /** A net goes on behind a cell, and a supply behind its switch. */
    function through( pid ) {
      var p = V.ports[pid];
      var n = V.nodes[p.node];
      var cell = n.kind==='iso'&&( p.key==='n'||p.key==='f' );
      if( cell ) {
        blocks[n.id] = 1;
        return [n.id+'|'+( p.key==='n' ? 'f' : 'n' )];
      }
      if( n.kind==='psw'&&/^in:/.test( p.key ) ) {
        blocks[n.id] = 1;
        return n.ports.filter( function ( q ) { return /^out:/.test( V.ports[q].key ); } );
      }
      return [];
    }
    function follow( list, q ) {
      list.forEach( function ( x ) {
        on[x.id] = 1;
        q.push( x.a );
        [x.b].forEach( function ( p ) {
          var goes = V.nodes[V.ports[p].node].open||V.ports[p].kind==='bus'||/^(iso|psw)$/.test( V.nodes[V.ports[p].node].kind );
          if( goes ) {
            q.push( p );
          } else {
            on[p] = 1;
          }
        } );
      } );
    }
    /** Highlight wires, ports and blocks. bright: leave the others as they are */
    function put( edges, ports, nodes, bright ) {
      [['.ed', 'e', edges], ['.pt', 'p', ports], ['.nd', 'n', nodes]].forEach( function ( q ) {
        rs.querySelectorAll( q[0] ).forEach( function ( n ) {
          if( has( q[2], n.dataset[q[1]] ) ) {
            n.classList.add( 'on' );
          }
        } );
      } );
      rs.classList.toggle( 'dim', !bright );
    }
  }

  function keyOf( id ) {
    var e = edgeOf( { id: id } );
    return e.a+'>'+e.b;
  }

  function pick( target ) {
    var n = target.closest ? target.closest( '[data-tg],[data-p],[data-e],[data-n]' ) : null;
    if( !n ) {
      return null;
    }
    if( n.dataset.tg ) {
      return { t: 'g', id: n.dataset.tg };
    }
    if( n.dataset.p ) {
      return { t: 'p', id: n.dataset.p };
    }
    if( n.dataset.e ) {
      return { t: 'e', id: n.dataset.e, k: keyOf( n.dataset.e ) };
    }
    return { t: 'n', id: n.dataset.n };
  }

  /** Clicks on the figure choose signals while the panel for it is open. */
  function choosing() {
    return tab==='grp'&&!$( 'side' ).classList.contains( 'off' );
  }

  function tap( hit, more ) {
    var n;
    var signal = hit&&( hit.t==='e'||hit.t==='p' );
    var longer = many||( hit&&more&&( !signal||tab==='col' ) );
    if( hit&&hit.t==='g' ) {
      n = V.nodes[hit.id];
      setLevels( hit.id, isOpen( n ) ? 0 : 1 );
      return;
    }
    if( choosing() ) {
      tapBond( hit );
      return;
    }
    if( longer ) {
      // a tap beside everything does not end a longer choice
      if( hit ) {
        addTo( hit );
      }
      return;
    }
    if( more&&signal ) {
      openBond( hit, true );
      return;
    }
    select( hit );
  }

  function sameHit( a, b ) {
    return a.t===b.t&&( a.k ? a.k===b.k : a.id===b.id );
  }

  /** Make this the whole selection. */
  function only( hit ) {
    sel = hit;
    also = [];
  }

  /** Take one more thing into the selection, or take it out again. */
  function addTo( hit ) {
    var list = chosen();
    var rest = list.filter( function ( h ) { return !sameHit( h, hit ); } );
    if( rest.length===list.length ) {
      rest.push( hit );
    }
    sel = rest.shift()||null;
    also = rest;
    if( sel ) {
      sel.calm = false;
    }
    spot = sel ? pathOf( sel ) : null;
    mark();
    side();
    trail( 'stay' );
  }

  /** Select something in the figure, and find it in the texts. */
  function select( hit ) {
    // the tab for the look goes on with what has just been chosen
    var details = hit&&!small()&&tab!=='col';
    only( hit );
    if( details ) {
      tab = 'info';
    }
    spot = hit ? pathOf( hit ) : null;
    mark();
    side();
    trail( 'first' );
  }

  /** The block to which a part of the figure belongs. */
  function pathOf( hit ) {
    var n;
    if( hit.t==='e' ) {
      n = V.nodes[edgeOf( hit ).box];
    } else {
      n = V.nodes[hit.t==='p' ? V.ports[hit.id].node : hit.id];
    }
    while( n&&n.kind!=='inst' ) {
      n = V.nodes[n.parent];
    }
    return n ? n.path : null;
  }

  // ------------------------------------------------ texts of RTL, UPF and SDC
  var NAME = { rtl: 'RTL', upf: 'UPF', sdc: 'SDC' };
  var GONE = {
    rtl: 'RTL の記述は入っていません (--no-source で作成した図です)'
   ,upf: 'UPF がありません。作成時に --upf で指定するか、.upf ファイルをこの画面にドロップしてください'
   ,sdc: 'SDC がありません。作成時に --sdc で指定するか、.sdc ファイルをこの画面にドロップしてください'
  };

  function model( k ) {
    return k==='upf' ? M.U : M.C;
  }

  function gone( k ) {
    var t = k==='rtl' ? null : RH.stageOf( D, S );
    return t ? 'この段階 ('+t.n+') では '+NAME[k]+' を読みません' : GONE[k];
  }

  /** What the reader makes of a set of files of the flow. */
  function readSet( k, n ) {
    var key = k+'|'+n+'|'+D.tops[0][1]+'|'+( M.twin ? M.twin.D.tops[0][1] : '' );
    if( n<0 ) {
      return null;
    }
    if( !has( shelf, key ) ) {
      shelf[key] = RU.open( k==='upf' ? RU.Power : RS.Times, M, RH.filesOf( D.flow, n ) );
    }
    return shelf[key];
  }

  /** Read UPF and SDC again when the stage or the mode has changed. */
  function reread() {
    var now = RH.apply( D, S );
    if( now!==readAs ) {
      readAs = now;
      attach();
    }
  }

  /** Read UPF and SDC of the design and make the text tabs. */
  function attach() {
    function read( k, Kind ) {
      var set;
      if( !D[k]||!D[k].length ) {
        return null;
      }
      try {
        set = D.flow ? D.flow.sets.map( function ( q, i ) { return i; } ).filter( function ( i ) { return RH.filesOf( D.flow, i )===D[k]; } )[0] : undefined;
        return set===undefined ? RU.open( Kind, M, D[k] ) : readSet( k, set );
      } catch( err ) {
        toast( NAME[k]+' を解釈できませんでした: '+err.message );
        return null;
      }
    }
    round += 1;
    M.role = RH.roles( D );
    M.twin = RH.twin( D, S, M );
    M.U = read( 'upf', RU.Power );
    M.C = read( 'sdc', RS.Times );
    docs = {};
    if( D.src ) {
      docs.rtl = new RX.Viewer( { name: NAME.rtl, sv: true, files: D.files.map( function ( n, i ) { return { n: n, t: D.src[i] }; } ), pick: pickCode, tell: function () { return sel&&sel.t==='w' ? '<p>'+esc( targets().say||'' )+'</p>'+farText() : ''; } } );
    }
    ['upf', 'sdc'].forEach( function ( k ) {
      var T = model( k );
      if( T ) {
        docs[k] = new RX.Viewer( {
          name: NAME[k], words: T.words, files: T.files
         ,pick: function ( f, l ) { pickText( k, f, l ); }
         ,move: function ( d ) { return walk( k, d ); }
         ,tell: function ( h ) { return tell( k, h ); }
        } );
      }
    } );
    DOCS.forEach( function ( k ) { seen[k] = seen[k]&&!!docs[k]; } );
    $( 'cbox' ).innerHTML = '';
    codeBox();
  }

  /** Tabs of the texts and the ones that are visible. */
  function codeBox() {
    var list = DOCS.filter( function ( k ) { return seen[k]; } );
    var box = $( 'cbox' );
    if( list.indexOf( front )<0 ) {
      front = list[0]||'';
    }
    $( 'code' ).classList.toggle( 'off', !list.length );
    $( 'ctabs' ).innerHTML = list.map( function ( k ) {
      var n = docs[k].found ? 0 : docs[k].hits.length;
      return '<button role="tab" data-d="'+k+'" class="'+( k===front||pile ? 'sel' : '' )+'" aria-selected="'+( k===front||pile )+'">'+NAME[k]+( sel ? '<span class="bd'+( n ? '' : ' z' )+'" title="選択中の対象についての記述の数">'+n+'</span>' : '' )+'</button>';
    } ).join( '' )+( list.length>1 ? '<button class="ct" data-pile="1" aria-pressed="'+pile+'" title="開いている記述を上下に並べる">並べる</button>' : '' )+'<button class="ct" data-shut="1" title="記述を閉じる" aria-label="記述を閉じる">×</button>';
    DOCS.forEach( function ( k ) {
      var on = seen[k]&&( pile||k===front );
      var el = docs[k] ? docs[k].el : null;
      if( !el ) {
        return;
      }
      if( on&&el.parentNode!==box ) {
        // the order of the tabs is also that of the texts
        box.insertBefore( el, DOCS.slice( DOCS.indexOf( k )+1 ).map( function ( q ) { return docs[q]&&docs[q].el.parentNode===box ? docs[q].el : null; } ).filter( Boolean )[0]||null );
      } else if( !on&&el.parentNode===box ) {
        box.removeChild( el );
      }
    } );
    DOCS.forEach( function ( k ) {
      var b = $( 'bar' ).querySelector( '[data-doc='+k+']' );
      b.setAttribute( 'aria-pressed', String( seen[k] ) );
      b.classList.toggle( 'none', !docs[k] );
      b.title = docs[k] ? NAME[k]+' の記述を右側に表示する' : gone( k );
    } );
    columns();
    list.forEach( function ( k ) { docs[k].wake(); } );
  }

  /** Width of the right column and share of the texts in it. */
  function columns() {
    var code = !hidden( 'code' );
    var side = !hidden( 'side' );
    var w = code ? size.code||Math.round( Math.max( 420, Math.min( 640, innerWidth*0.36 ) ) ) : size.panel;
    $( 'right' ).classList.toggle( 'off', !code&&!side );
    $( 'gripy' ).classList.toggle( 'off', !( code&&side ) );
    $( 'code' ).classList.toggle( 'solo', !side );
    $( 'right' ).style.width = Math.max( 240, Math.min( w, innerWidth-300 ) )+'px';
    $( 'code' ).style.flexBasis = side ? 100*size.part+'%' : 'auto';
    $( 'bSide' ).setAttribute( 'aria-pressed', String( side ) );
    note();
  }

  function showDoc( k, on ) {
    if( !docs[k] ) {
      toast( gone( k ) );
      return;
    }
    panel( function () {
      var narrow;
      seen[k] = on;
      if( on ) {
        front = k;
        if( small() ) {
          // a phone has room for one of the two
          $( 'side' ).classList.add( 'off' );
        }
      }
      codeBox();
      narrow = on&&!small()&&$( 'cv' ).clientWidth<640;
      if( narrow ) {
        $( 'tree' ).classList.add( 'off' );
      }
    } );
    trail( 'first' );
  }

  /** What a statement or a place in the RTL is about, in the present figure. */
  function targets() {
    if( sel.view!==V ) {
      sel.view = V;
      sel.on = sel.t==='s' ? RK.onto( V, M, S, sel.src, sel.ids ) : ( sel.t==='j' ? placed( sel.list ) : RM.word( V, M, S, sel.f, sel.l, sel.w, sel.near )||RK.word( V, M, sel.f, sel.l, sel.w, sel.near, insts ) );
    }
    return sel.on;
  }

  /** Blocks and signals in the figure, by their paths */
  function placed( list ) {
    var out = RK.none();
    list.forEach( function ( o ) { RK.locate( V, M, o, out ); } );
    return out;
  }

  /** Statements for the selection: { strong: [ids], weak: [ids] } */
  function facts( k ) {
    var T = model( k );
    var out = { strong: [], weak: [] };
    if( !sel||!T ) {
      return out;
    }
    if( sel.fv!==V ) {
      sel.fv = V;
      sel.fact = {};
    }
    if( !sel.fact[k] ) {
      if( sel.t==='s' ) {
        out = sel.src===k ? { strong: sel.ids, weak: [] } : { strong: [], weak: RK.about( V, M, S, k, targets() ) };
      } else {
        out = sel.t==='w'||sel.t==='j' ? { strong: RK.about( V, M, S, k, targets() ), weak: [] } : RK.from( V, M, S, k, sel );
      }
      sel.fact[k] = out;
    }
    return sel.fact[k];
  }

  function linesFor( k ) {
    var r;
    if( k==='rtl' ) {
      if( sel.t==='w' ) {
        return [{ f: sel.f, a: sel.l, b: sel.l, s: true }];
      }
      if( sel.t==='j' ) {
        return sel.list.slice( 0, 50 ).map( lineOf ).filter( Boolean );
      }
      return sel.t==='s' ? RK.codeOf( M, sel.src, sel.ids ) : RK.code( V, M, sel ).concat( D.uvm ? RM.code( D, S, V, sel ) : [] );
    }
    r = facts( k );
    function at( strong ) {
      return function ( i ) {
        var st = model( k ).stmts[i];
        return { f: st.f, a: st.a, b: st.b, s: strong };
      };
    }
    return r.strong.map( at( true ) ).concat( r.weak.map( at( false ) ) );
  }

  /** Where the RTL declares a signal or puts a block */
  function lineOf( o ) {
    var at = M.at( o.p );
    var mod = at ? M.mod( at.mid ) : null;
    var here = null;
    var inst = !!mod&&o.t==='inst'&&!!at.inst;
    var net = !!mod&&!!mod.loc&&has( mod.sig, o.n );
    if( inst ) {
      here = [at.inst.loc[0], at.inst.loc[1]];
    } else if( net ) {
      here = [mod.loc[0], mod.sig[o.n][2]];
    }
    return here ? { f: here[0], a: here[1], b: here[1], s: true } : null;
  }

  /** Mark the lines that belong to the selection in the open texts.
      go: 'first' to scroll there, 'stay' to leave the texts where they are */
  function trail( go ) {
    DOCS.forEach( function ( k ) {
      if( seen[k] ) {
        docs[k].mark( sel&&sel.t!=='g' ? linesFor( k ) : stateLine( k ), go );
      }
    } );
    codeBox();
  }

  /** Without a selection: the statement of the chosen power state. */
  function stateLine( k ) {
    var tab = k==='upf'&&S.upf&&S.pw&&S.pw.t==='row' ? M.U.tabs[S.pw.tab] : null;
    var st = tab&&tab.rows[S.pw.row] ? M.U.stmts[tab.rows[S.pw.row].st] : null;
    return st ? [{ f: st.f, a: st.a, b: st.b, s: true }] : [];
  }

  /** Explanation of the marked statement, below its text. */
  function tell( k, h ) {
    var T = model( k );
    var own = sel&&sel.t==='s'&&sel.src===k;
    var said = {};
    var list;
    var out;
    if( docs[k].found ) {
      return '';
    }
    if( !h ) {
      return '<p class="note">'+( sel ? '選んだ対象についての記述はありません。' : '行を選ぶと、図の該当箇所を強調します。図を選ぶと、ここの該当行を強調します。' )+'</p>';
    }
    list = T.stmts.filter( function ( st ) {
      var fits = st.f===h.f&&st.a===h.a&&st.b===h.b&&st.say&&!said[st.say];
      said[st.say] = 1;
      return fits;
    } );
    out = list.slice( 0, 3 ).map( function ( st ) {
      return '<p>'+esc( st.say )+'</p>'+( st.more ? '<p class="note">'+esc( st.more )+'</p>' : '' )+st.bad.map( function ( b ) { return '<p class="bad">'+esc( b )+'</p>'; } ).join( '' );
    } ).join( '' )+( list.length>3 ? '<p class="note">この行から、ほか '+( list.length-3 )+' 件</p>' : '' );
    if( own&&!S[k] ) {
      out += '<p><button data-on="'+k+'">'+NAME[k]+' を図に反映する</button></p>';
    }
    return out+( own ? farText() : '' );
  }

  /** Things the selection is about that the figure does not show. */
  function farText() {
    var t = targets();
    var names = t.far.map( function ( q ) { return q.p.slice( q.p.length>1 ? 1 : 0 ).concat( q.o.n ? [q.o.n] : [] ).join( '/' ); } ).filter( uniq );
    if( !names.length ) {
      return RK.count( t ) ? '' : '<p class="note">いまの図に、該当する箇所はありません。</p>';
    }
    return '<p>図に出ていない対象: <code>'+esc( names.slice( 0, 6 ).join( ', ' ) )+'</code>'+( names.length>6 ? ' ほか '+( names.length-6 )+' 個' : '' )+' <button data-far="1">開いて表示</button></p>';
  }

  /** Open the levels in which these things lie. */
  function unfold() {
    var far = targets().far;
    var need = {};
    var list;
    far.forEach( function ( q ) {
      var p = q.open ? q.p : q.p.slice( 0, -1 );
      need[p.join( '/' )] = p;
    } );
    list = Object.keys( need ).map( function ( k ) { return need[k]; } );
    if( list.length>12 ) {
      toast( '対象が多いため、'+list.length+' ブロックのうち 12 を開きます' );
      list = list.slice( 0, 12 );
    }
    commit( function ( s ) {
      var inside = list.every( function ( p ) { return s.root.every( function ( n, j ) { return p[j]===n; } ); } );
      if( !inside ) {
        s.root = [D.tops[0][0]];
      }
      list.forEach( function ( p ) { openTo( s, p, true ); } );
      far.forEach( function ( q ) {
        if( q.o.t==='reg'&&M.at( q.p ) ) {
          setReg( s, M.mod( M.at( q.p ).mid ).name+':'+q.o.n, true );
        }
      } );
    }, null, true ).then( function () {
      var lost = sel&&targets().far.length&&list.length<12;
      if( lost ) {
        toast( 'blackbox の内側など、開けない対象が残っています' );
      }
      seek();
    } );
  }

  /** A line of UPF or SDC was chosen. */
  function pickText( k, f, l ) {
    var T = model( k );
    var ids;
    function at( q ) {
      return q.f===f&&q.a<=l&&l<=q.b;
    }
    ids = T.stmts.filter( at );
    if( !ids.length ) {
      // the head of a loop or a procedure stands for all that it does
      ids = T.stmts.filter( function ( st ) { return st.at.some( at ); } );
    }
    if( !ids.length ) {
      toast( 'この行に、図と対応する記述はありません' );
      return;
    }
    choose( k, ids.map( function ( st ) { return st.id; } ) );
  }

  /** Highlight what statements are about. */
  function choose( k, ids ) {
    bond = noBond();
    only( { t: 's', src: k, ids: ids } );
    mark();
    side();
    trail( 'first' );
    seek();
  }

  /** A word in the RTL was chosen. */
  function pickCode( f, l, w ) {
    bond = noBond();
    only( { t: 'w', f: f, l: l, w: w, near: spot } );
    if( !targets().say ) {
      toast( 'この行に、図と対応する記述はありません' );
      only( null );
    }
    mark();
    side();
    trail( 'first' );
    if( sel ) {
      seek();
    }
  }

  /** The next or the previous statement of a file, with the arrow keys. */
  function walk( k, d ) {
    var v = docs[k];
    var cur = v.hits[v.at];
    var had = {};
    var rows;
    var i;
    if( !cur ) {
      return false;
    }
    rows = model( k ).stmts.filter( function ( st ) {
      var fresh = st.f===cur.f&&!had[st.a];
      had[st.a] = 1;
      return fresh;
    } ).sort( function ( a, b ) { return a.a-b.a; } );
    i = rows.map( function ( st ) { return st.a; } ).indexOf( cur.a )+d;
    if( rows[i] ) {
      pickText( k, rows[i].f, rows[i].a );
    }
    return true;
  }

  /** Move the figure when nothing of the selection is on the screen. */
  function seek() {
    var t = targets();
    var r = room();
    var all = [];
    var box;
    var seenAny;
    Object.keys( t.n ).forEach( function ( id ) { all.push( G.n[id] ); } );
    Object.keys( t.p ).forEach( function ( id ) { all.push( G.p[id] ); } );
    Object.keys( t.e ).forEach( function ( id ) {
      ( G.e[id] ? G.e[id].pts : [] ).forEach( function ( pts ) {
        pts.forEach( function ( q ) { all.push( { x: q[0], y: q[1], w: 1, h: 1 } ); } );
      } );
    } );
    all = all.filter( Boolean );
    if( !all.length ) {
      return;
    }
    beacon( all );
    seenAny = all.some( function ( g ) {
      var x = cam.x+( g.x+g.w/2 )*cam.k;
      var y = cam.y+( g.y+g.h/2 )*cam.k;
      return x>10&&x<r.w-10&&y>10&&y<r.h-10;
    } );
    if( seenAny ) {
      return;
    }
    box = all.reduce( function ( b, g ) {
      return { x: Math.min( b.x, g.x ), y: Math.min( b.y, g.y ), x1: Math.max( b.x1, g.x+g.w ), y1: Math.max( b.y1, g.y+g.h ) };
    }, { x: 1e9, y: 1e9, x1: -1e9, y1: -1e9 } );
    cam.k = Math.min( cam.k, ( r.w-60 )/( box.x1-box.x ), ( r.h-60 )/( box.y1-box.y ) );
    cam.x = r.w/2-( box.x+box.x1 )/2*cam.k;
    cam.y = r.h/2-( box.y+box.y1 )/2*cam.k;
    move();
  }

  /** Rings that lead the eye to a few small things. */
  function beacon( all ) {
    var few = all.filter( function ( g ) { return g.w>1&&Math.max( g.w, g.h )*cam.k<40; } );
    var old = $( 'vp' ).querySelector( '.beacon' );
    var g;
    if( old ) {
      old.remove();
    }
    if( !few.length||few.length>8 ) {
      return;
    }
    g = document.createElementNS( 'http://www.w3.org/2000/svg', 'g' );
    g.setAttribute( 'class', 'beacon' );
    g.innerHTML = few.map( function ( q ) {
      return '<circle cx="'+( q.x+q.w/2 )+'" cy="'+( q.y+q.h/2 )+'" r="'+( 10/cam.k+Math.max( q.w, q.h )/2 )+'" stroke-width="'+2.5/cam.k+'"/>';
    } ).join( '' );
    $( 'vp' ).appendChild( g );
    setTimeout( function () { g.remove(); }, 1500 );
  }

  /** Show UPF or SDC in the figure, or leave it out. */
  function reflect( k, on ) {
    var follow;
    if( on&&!model( k ) ) {
      toast( gone( k ) );
      return;
    }
    follow = on&&!small()&&!hidden( 'side' )&&tab!=='info';
    if( follow ) {
      tab = k;
    }
    commit( function ( s ) { s[k] = on; }, whole() ? null : V.root );
  }

  /** Show the circuits and signals of the test in the figure, or stop it. */
  function showTests( on ) {
    var turn = on&&!small()&&!hidden( 'side' )&&tab!=='info';
    var gone = !on&&!!sel&&sel.t==='j';
    if( turn ) {
      tab = 'dft';
    }
    if( gone ) {
      only( null );
    }
    commit( function ( s ) { s.dft = on; }, whole() ? null : V.root ).then( function () {
      if( on ) {
        toast( RJ.summary( M.T ) );
      }
    } );
  }

  /** Highlight things of the test, and open the levels in which they lie when
      nothing of them is in the figure. */
  function showThings( text ) {
    var list = RJ.things( tests(), text );
    var t;
    bond = noBond();
    only( { t: 'j', list: list, key: text } );
    t = targets();
    if( t.far.length&&t.far.length===list.length ) {
      unfold();
      return;
    }
    mark();
    side();
    trail( 'first' );
    seek();
  }

  /** Decide that something belongs to the test, or that it does not. */
  function judge( way, d ) {
    only( null );
    commit( function ( s ) {
      function other( q ) {
        return !( q.n===d.n&&q.p===d.p&&q.m===d.m );
      }
      s.dfh = { add: s.dfh.add.filter( other ), no: s.dfh.no.filter( other ) };
      s.dfh[way].push( way==='no' ? { p: d.p, m: d.m, n: d.n } : d );
    }, whole() ? null : V.root ).then( function () {
      toast( ( d.n||( d.m||d.p.split( '/' ).pop() ) )+( way==='no' ? ' は、テスト用として扱いません' : ' を、テスト用として扱います' ) );
    } );
  }

  /** Buttons about the test, in the tab and in the details */
  function testClick( b ) {
    var d = b.dataset;
    var q;
    if( has( d, 'tj' ) ) {
      showThings( d.tj );
    } else if( has( d, 'tn' ) ) {
      judge( 'no', RJ.verdict( tests(), d.tn ) );
    } else if( has( d, 'ty' ) ) {
      judge( 'add', RJ.verdict( tests(), d.ty ) );
    } else if( has( d, 'th' ) ) {
      q = RJ.at( tests(), V, sel, sel.t==='e' ? edgeOf( sel ) : null );
      judge( d.th, { p: M.T.list[q.i].key, n: q.net||'' } );
    } else if( has( d, 'tu' ) ) {
      q = d.tu.split( ':' );
      commit( function ( s ) { s.dfh[q[0]].splice( Number( q[1] ), 1 ); }, whole() ? null : V.root );
    } else if( has( d, 'to' ) ) {
      folds[d.to] = !folds[d.to];
      side();
    } else if( has( d, 'tr' ) ) {
      showTests( !S.dft );
    } else if( has( d, 'ts' ) ) {
      save( V.nodes[V.root].mod+'_test.md', RJ.report( tests(), D.tops[0][0] ), 'text/markdown', '' );
    } else {
      return false;
    }
    return true;
  }

  /** An option of the bar for UPF, SDC and the test. */
  function setOption( d, el ) {
    var v;
    if( d.op==='test' ) {
      takeTest( el.value );
    } else if( d.op==='mode' ) {
      takeStage( S.stage, el.value );
    } else if( d.op==='vs' ) {
      S.vs = el.value;
      side();
    } else if( d.op==='pw' ) {
      v = el.value.split( ':' );
      setPower( v[0]==='row' ? { t: 'row', tab: Number( v[1] ), row: Number( v[2] ) } : ( v[0]==='fsm' ? { t: 'fsm', at: {} } : null ) );
    } else if( d.op==='at' ) {
      stateOf( d.m, Number( el.value ) );
    } else {
      commit( function ( s ) {
        if( d.op==='sup' ) {
          s.sup = d.v;
        } else if( d.op==='upc' ) {
          s.upc = el.checked ? 'line' : 'label';
        } else if( ['gnd', 'tlm', 'vif', 'han', 'bound', 'syn', 'var'].indexOf( d.op )>=0 ) {
          s[d.op] = el.checked;
        } else if( d.op==='sdk'||d.op==='dfk' ) {
          s[d.op] = Object.assign( {}, s[d.op] );
          s[d.op][d.v] = el.checked;
        } else if( d.op==='dfs' ) {
          s.dfs = d.v;
        } else if( d.op==='dfl'||d.op==='dfc' ) {
          s[d.op] = el.checked;
        }
      }, whole() ? null : V.root );
    }
  }

  /** Show another test of the testbench. What is open stays open, as far as
      the test has it. */
  function takeTest( name ) {
    only( null );
    commit( function ( s ) { s.test = name; }, null, true ).then( function () { trail( 'stay' ); } );
  }

  /** Show another stage of the flow, or another mode of it. A power state
      stays when the UPF of the stage has it, too. */
  function takeStage( id, mode ) {
    var pw = S.pw&&S.pw.t==='row'&&M.U ? S.pw : null;
    var tab = pw ? M.U.tabs[pw.tab] : null;
    var row = tab ? tab.rows[pw.row] : null;
    only( null );
    commit( function ( s ) {
      s.stage = id;
      s.mode = mode;
      reread();
      if( row ) {
        s.pw = null;
        ( M.U ? M.U.tabs : [] ).forEach( function ( t, i ) {
          t.rows.forEach( function ( r, j ) { s.pw = t.n===tab.n&&r.n===row.n ? { t: 'row', tab: i, row: j } : s.pw; } );
        } );
      } else if( s.pw&&!M.U ) {
        s.pw = null;
      }
    }, whole() ? null : V.root ).then( function () { trail( 'stay' ); } );
  }

  /** Open a file of the flow, in the present stage if that one reads it. */
  function openFile( text ) {
    var line = text.split( ':' )[2]||1;
    var k = text.split( ':' )[0];
    var at = RH.readerOf( D, S, k, Number( text.split( ':' )[1] ) );
    var t = RH.stageOf( D, S );
    var m = RH.modeOf( D, S );
    var here = !!t&&!!at&&at[0]===t.id&&at[1]===m.id;
    function open() {
      linkClick( { dataset: { ln: k+':'+at[2]+':'+line } } );
    }
    if( at&&here ) {
      open();
    } else if( at ) {
      only( null );
      commit( function ( s ) {
        s.stage = at[0];
        s.mode = at[1];
        s.pw = null;
      }, whole() ? null : V.root ).then( open );
    }
  }

  /** Select parts of a testbench by their names: uvm_test_top.env.agent */
  function showParts( names ) {
    showList( names.map( function ( n ) { return RM.find( D, n ); } ).filter( Boolean ), names[0] );
  }

  /** Select blocks, [{ p: path, o: port }], and open the levels in which they lie. */
  function showList( list, name ) {
    if( !list.length ) {
      toast( 'この図にはありません: '+name );
      return;
    }
    if( list.length===1 ) {
      reveal( { p: list[0].p, o: list[0].o } );
      return;
    }
    commit( function ( s ) {
      if( !list.every( function ( q ) { return s.root.every( function ( n, i ) { return q.p[i]===n; } ); } ) ) {
        s.root = [D.tops[0][0]];
      }
      list.forEach( function ( q ) { openTo( s, q.p, false ); } );
    }, null, false ).then( function () {
      var hits = list.map( function ( q ) { return { t: 'n', id: q.p.join( '/' ) }; } ).filter( function ( h ) { return !!V.nodes[h.id]; } );
      if( hits.length ) {
        only( hits[0] );
        also = hits.slice( 1 );
        sel.calm = false;
      }
      fitAll();
      mark();
      side();
      trail( 'first' );
    } );
  }

  /** Levels that a state shows inside of a block, 0 for a closed one. */
  function levelsOf( s, path ) {
    return path.slice( s.root.length ).reduce( function ( n, name, i ) {
      var p = path.slice( 0, s.root.length+i+1 );
      return n<1 ? 0 : RC.levels( M, s, p, M.at( p ).mid, n );
    }, Math.max( 1, has( s.ex, s.root.join( '/' ) ) ? s.ex[s.root.join( '/' )] : s.depth ) );
  }

  /** Open the levels above a block, so that it is seen, and with self also the
      block. Levels that are open already stay as they are. */
  function openTo( s, path, self ) {
    var i;
    for( i=s.root.length; i<path.length-( self ? 0 : 1 ); i++ ) {
      if( levelsOf( s, path.slice( 0, i+1 ) )<1 ) {
        s.ex[path.slice( 0, i+1 ).join( '/' )] = 1;
      }
    }
  }

  /** Put a state machine of the RTL into a state. */
  function stateOf( id, i ) {
    var at = Object.assign( {}, S.pw&&S.pw.t==='fsm' ? S.pw.at : {} );
    at[id] = i;
    setPower( { t: 'fsm', at: at } );
  }

  /** A row of a state table was chosen; the present one is taken back. */
  function rowClick( text ) {
    var v = text.split( ':' );
    var i = text.lastIndexOf( ':' );
    var pw = null;
    if( v[0]==='row' ) {
      pw = { t: 'row', tab: Number( v[1] ), row: Number( v[2] ) };
      setPower( JSON.stringify( S.pw )===JSON.stringify( pw )&&S.upf ? null : pw );
    } else if( v[0]==='at' ) {
      stateOf( text.slice( 3, i ), Number( text.slice( i+1 ) ) );
    } else {
      setPower( null );
    }
  }

  /** The bar below the tool bar. A list that is in use keeps the focus. */
  function options() {
    var box = $( 'opts' );
    var html = RM.bar( D, S )+RH.bar( D, S )+RP.bar( M, S )+RJ.bar( S );
    var a = document.activeElement;
    var at = a&&box.contains( a ) ? '[data-op="'+a.dataset.op+'"]'+( a.dataset.m ? '[data-m="'+a.dataset.m+'"]' : '' )+( a.dataset.v ? '[data-v="'+a.dataset.v+'"]' : '' ) : '';
    var el;
    $( 'bUpf' ).setAttribute( 'aria-pressed', String( !!( S.upf&&M.U ) ) );
    $( 'bSdc' ).setAttribute( 'aria-pressed', String( !!( S.sdc&&M.C ) ) );
    $( 'bUpf' ).classList.toggle( 'none', !M.U );
    $( 'bSdc' ).classList.toggle( 'none', !M.C );
    $( 'bDft' ).setAttribute( 'aria-pressed', String( !!S.dft ) );
    $( 'bUpf' ).title = M.U ? '電源ドメイン、アイソレーション、リテンション、電源の供給を図に示す' : gone( 'upf' );
    $( 'bSdc' ).title = M.C ? 'クロック、入出力遅延、タイミング例外を図に示す' : gone( 'sdc' );
    if( box.innerHTML_!==html ) {
      box.innerHTML_ = html;
      box.innerHTML = html;
      box.classList.toggle( 'off', !html );
      el = at ? box.querySelector( at ) : null;
      if( el ) {
        el.focus();
      }
    }
  }

  /** Buttons that the panel and the texts have in common. */
  function linkClick( b ) {
    var d = b.dataset;
    var v;
    if( has( d, 'st' ) ) {
      v = d.st.split( ':' );
      choose( v[0], v[1].split( ',' ).map( Number ) );
    } else if( has( d, 'pw' ) ) {
      rowClick( d.pw );
    } else if( d.on ) {
      reflect( d.on, true );
    } else if( d.um ) {
      showParts( d.um.split( '|' ) );
    } else if( d.fx ) {
      openFile( d.fx );
    } else if( d.rp ) {
      showList( RH.paths( D, S, d.rp ).map( function ( p ) { return { p: p, o: '' }; } ), '' );
    } else if( d.far ) {
      unfold();
    } else if( d.ln ) {
      v = d.ln.split( ':' );
      if( !seen[v[0]] ) {
        showDoc( v[0], true );
      }
      front = v[0];
      if( docs[v[0]] ) {
        docs[v[0]].mark( [{ f: Number( v[1] ), a: Number( v[2] ), b: Number( v[2] ), s: true }], 'first' );
      }
      codeBox();
    } else {
      return false;
    }
    return true;
  }

  // ------------------------------------------------------------ context menu
  function menu( hit, x, y ) {
    var m = $( 'menu' );
    var items = [];
    var n;
    var p;
    var e;
    var k;
    var nets;
    var isRoot;
    var box;
    var man;
    var word;

    function add( label, fn ) {
      items.push( { l: label, f: fn } );
    }
    function line() {
      items.push( null );
    }
    // what every signal offers, whether it is clicked at a port or at its wire
    function sizes() {
      var el = document.createElement( 'div' );
      function fill() {
        el.innerHTML = RY.box( M, S, V, chosen(), false, true );
      }
      el.className = 'lvs';
      el.addEventListener( 'click', function ( ev ) {
        var b = ev.target.closest( 'button' );
        if( b ) {
          allOf = false;
          resize( b.dataset.lk, Number( b.dataset.d ) ? { d: Number( b.dataset.d ) } : {} ).then( fill );
        }
      } );
      el.addEventListener( 'change', function ( ev ) {
        allOf = false;
        typed( ev.target ).then( fill );
      } );
      fill();
      m.appendChild( el );
    }
    function colours() {
      var row = document.createElement( 'div' );
      row.innerHTML = swatches( ownColour( hit ), 'data-sc', '' );
      row = row.firstChild;
      row.insertAdjacentHTML( 'afterbegin', '<span>この信号の色</span>' );
      row.addEventListener( 'click', function ( ev ) {
        var b = ev.target.closest( 'button' );
        if( b ) {
          closeMenu();
          dye( chosen(), b.dataset.c );
        }
      } );
      row.addEventListener( 'change', function ( ev ) {
        closeMenu();
        dye( chosen(), ev.target.value );
      } );
      m.appendChild( row );
    }
    function signalItems( id, sign, mode ) {
      var clock = sign&&( sign.cls==='clk'||sign.cls==='rst' );
      if( !clock&&wiresAt( hit ).length ) {
        add( id ? 'まとめを編集' : '同じ接続の信号をまとめる', function () {
          if( id ) {
            editBond( id );
          } else {
            openBond( hit );
          }
        } );
      }
      if( id ) {
        add( 'まとめを解除', function () { dropBond( id ); } );
      }
      if( sign ) {
        add( mode==='line' ? 'この信号を線で表示' : '線をやめて名前だけ表示', function () { setWord( sign, mode ); } );
      }
      line();
    }
    // while the figure shows the test: what belongs to it
    function testItems() {
      var q = RJ.at( tests(), V, hit, hit.t==='e' ? edgeOf( hit ) : null );
      // what lies in a circuit of the test is decided with it
      var within = !!q&&!!q.up&&!q.up.thru&&!q.b;
      var known = !!q&&( !!q.b||!!q.s||!!q.m );
      function go( way ) {
        return function () { judge( way, { p: M.T.list[q.i].key, n: q.net||'' } ); };
      }
      if( !q||within ) {
        return;
      }
      if( !q.b&&!q.s ) {
        add( q.t==='box' ? 'テスト回路にする' : 'テスト用の信号にする', go( 'add' ) );
      }
      if( known ) {
        add( q.t==='box' ? 'テスト回路から外す' : 'テスト用から外す', go( 'no' ) );
      }
      line();
    }
    closeMenu();
    if( !hit ) {
      return;
    }
    m = document.createElement( 'div' );
    m.id = 'menu';
    m.setAttribute( 'role', 'menu' );
    // lifting the finger after a long press is no choice in the menu below it
    m.addEventListener( 'click', function ( ev ) {
      if( !armed ) {
        ev.stopPropagation();
        ev.preventDefault();
      }
    }, true );
    if( hit.t==='g' ) {
      hit = { t: 'n', id: hit.id };
    }
    // a click on one of several chosen things is meant for all of them
    if( !chosen().some( function ( h ) { return sameHit( h, hit ); } ) ) {
      only( hit );
    }
    if( bond.L ) {
      bond = noBond();
    }
    mark();
    spot = pathOf( hit );
    trail( 'first' );
    if( hit.t==='n' ) {
      n = V.nodes[hit.id];
      m.innerHTML = '<h4>'+esc( n.kind==='inst' ? n.name+' ('+n.mod+')' : n.name||'logic' )+'</h4>';
      if( n.kind==='inst' ) {
        isRoot = n.id===V.root;
        if( n.can ) {
          box = document.createElement( 'div' );
          box.className = 'lv';
          box.innerHTML = '<span>表示階層数</span>'+[1, 2, 3].map( function ( v ) { return '<button data-lv="'+v+'">'+v+'</button>'; } ).join( '' )+'<button data-lv="99">全部</button><input type="number" min="0" max="99" value="1" aria-label="表示階層数"><button data-lv="in">適用</button>';
          box.addEventListener( 'click', function ( ev ) {
            var v = ev.target.dataset.lv;
            if( !v ) {
              return;
            }
            v = v==='in' ? Number( box.querySelector( 'input' ).value ) : Number( v );
            closeMenu();
            setLevels( n.id, Math.max( 0, v||0 ) );
          } );
          m.appendChild( box );
          if( isOpen( n )&&!isRoot ) {
            add( '閉じる (箱だけにする)', function () { setLevels( n.id, 0 ); } );
          }
          add( 'この範囲の個別指定を解除', function () { clearBelow( n.id ); } );
        }
        if( !isRoot ) {
          add( 'ここを最上位にして表示', function () { setRoot( n.path ); } );
        } else if( n.path.length>1 ) {
          add( '1 つ上の階層へ', function () { setRoot( n.path.slice( 0, -1 ) ); } );
        }
        line();
        if( !isRoot&&!M.mod( n.mid ).bb ) {
          add( S.bbI[n.id] ? 'blackbox を解除 (このインスタンス)' : 'blackbox にする (このインスタンス)', function () { commit( toggle( 'bbI', n.id ), n.id ); } );
          add( S.bbM[n.mod] ? 'blackbox を解除 (全 '+n.mod+')' : 'blackbox にする (全 '+n.mod+')', function () { commit( toggle( 'bbM', n.mod ), n.id ); } );
          line();
        }
        add( S.hName[n.mod+':*'] ? 'ポート名を表示' : 'ポート名をすべて隠す', function () { commit( toggle( 'hName', n.mod+':*' ), n.id ); } );
        add( S.hWidth[n.mod+':*'] ? 'ビット幅を表示' : 'ビット幅をすべて隠す', function () { commit( toggle( 'hWidth', n.mod+':*' ), n.id ); } );
        if( isOpen( n )&&M.mod( n.mid ).regs.length ) {
          line();
          add( 'このモジュールの FF をすべて表示', function () { regAll( n.mid, true ); } );
          add( 'このモジュールの FF をすべて隠す', function () { regAll( n.mid, false ); } );
        }
      }
      if( n.kind==='reg' ) {
        add( 'この FF を隠す', function () { commit( function ( s ) { setReg( s, n.mod+':'+n.name, false ); }, n.parent ); } );
      }
      if( n.kind==='cloud' ) {
        add( '含まれる FF を表示', function () {
          commit( function ( s ) {
            n.regs.forEach( function ( i ) { setReg( s, n.mod+':'+M.mod( n.mid ).regs[i].n, true ); } );
          }, n.parent );
        } );
        add( '組合せ論理を表示', function () { commit( function ( s ) { s.comb = true; }, n.parent ); } );
      }
      sizes();
    }
    if( hit.t==='p'&&V.ports[hit.id].upf ) {
      p = V.ports[hit.id];
      m.innerHTML = '<h4>'+esc( ( p.upf==='pwr' ? '電源 ' : 'UPF の制御信号 ' )+p.name )+'</h4>';
      sizes();
    } else if( hit.t==='p' ) {
      p = V.ports[hit.id];
      n = V.nodes[p.node];
      k = n.mod+':'+p.key;
      m.innerHTML = '<h4>'+esc( n.mod+'.'+p.name+p.range )+'</h4>';
      colours();
      sizes();
      signalItems( p.man, p.word, 'line' );
      hiddenAt( hit.id ).slice( 0, 6 ).forEach( function ( q ) {
        add( '線 '+q.name+' を表示', function () { showSignals( [q], true ); } );
      } );
      add( S.hName[k] ? 'ポート名を表示' : 'ポート名を隠す', function () { commit( toggle( 'hName', k ), n.id ); } );
      add( S.hWidth[k] ? ( p.kind==='bus' ? '種別を表示' : 'ビット幅を表示' ) : ( p.kind==='bus' ? '種別を隠す' : 'ビット幅を隠す' ), function () { commit( toggle( 'hWidth', k ), n.id ); } );
      if( p.members&&!p.man ) {
        add( 'まとめ表示をやめて '+p.members.length+' 本に展開', function () { commit( toggle( 'unb', k ), n.id ); } );
      } else if( M.groups( n.mid ).map[p.key] ) {
        k = n.mod+':'+M.groups( n.mid ).map[p.key];
        if( S.unb[k] ) {
          add( 'インタフェースにまとめる', function () { commit( toggle( 'unb', k ), n.id ); } );
        }
      }
    }
    if( hit.t==='e'&&edgeOf( hit ).upf ) {
      e = edgeOf( hit );
      m.innerHTML = '<h4>'+esc( ( e.upf==='pwr' ? '電源 ' : 'UPF の制御信号 ' )+Object.keys( e.nets )[0] )+'</h4>';
      sizes();
    } else if( hit.t==='e' ) {
      e = edgeOf( hit );
      nets = Object.keys( e.nets );
      man = manOf( hit );
      word = nets.length===1&&e.cls!=='bus' ? { k: e.mod+':'+nets[0], cls: e.cls } : null;
      p = V.ports[V.ports[e.a].kind==='bus' ? e.a : e.b];
      m.innerHTML = '<h4>'+esc( e.cls==='bus' ? p.name+p.range+' ('+nets.length+' 本)' : ( nets.length===1 ? nets[0]+RC.bits( e.nets[nets[0]] ) : nets.length+' 本の信号' ) )+'</h4>';
      colours();
      sizes();
      signalItems( man, word, 'label' );
      if( nets.length===1&&e.cls!=='bus' ) {
        k = e.mod+':'+nets[0];
        add( S.hNet[k] ? '信号名を表示' : '信号名を隠す', function () { commit( toggle( 'hNet', k ), e.box ); } );
        add( S.hNetW[k] ? 'ビット幅を表示' : 'ビット幅を隠す', function () { commit( toggle( 'hNetW', k ), e.box ); } );
      }
      add( 'この線を隠す', function () {
        only( null );
        commit( function ( s ) { nets.forEach( function ( q ) { s.hEdge[e.mod+':'+q] = 1; } ); }, e.box );
      } );
    }
    if( items.length&&items[items.length-1] ) {
      line();
    }
    if( S.dft ) {
      testItems();
    }
    DOCS.forEach( function ( q ) {
      if( docs[q]&&linesFor( q ).length ) {
        add( NAME[q]+' の記述を表示', function () { showDoc( q, true ); } );
      }
    } );
    items.forEach( function ( it, i ) {
      var b;
      if( !it ) {
        if( i&&i<items.length-1 ) {
          m.appendChild( document.createElement( 'hr' ) );
        }
        return;
      }
      b = document.createElement( 'button' );
      b.textContent = it.l;
      b.setAttribute( 'role', 'menuitem' );
      b.onclick = function () {
        closeMenu();
        it.f();
      };
      m.appendChild( b );
    } );
    document.body.appendChild( m );
    m.style.left = Math.max( 4, Math.min( x, innerWidth-m.offsetWidth-6 ) )+'px';
    m.style.top = Math.max( 4, Math.min( y, innerHeight-m.offsetHeight-6 ) )+'px';
    side();
  }

  function closeMenu() {
    var m = $( 'menu' );
    if( m ) {
      m.remove();
    }
  }

  function regAll( mid, on ) {
    var mod = M.mod( mid );
    commit( function ( s ) {
      mod.regs.forEach( function ( r ) { setReg( s, mod.name+':'+r.n, on ); } );
    } );
  }

  // --------------------------------------------------------------- side panel
  function where( loc ) {
    return source( loc, D.files );
  }

  /** The same with the last part of the path, as far as it tells files apart. */
  function spotOf( loc ) {
    tails = tails||RT.tails( D.files );
    return source( loc, tails );
  }

  function source( loc, names ) {
    var text = esc( names[loc[0]]+':'+loc[1] );
    return docs.rtl ? '<button class="lk" data-ln="rtl:'+loc[0]+':'+loc[1]+'" title="'+esc( D.files[loc[0]] )+'">'+text+'</button>' : text;
  }

  function table( head, rows ) {
    return '<table><tr>'+head.map( function ( h ) { return '<th>'+h+'</th>'; } ).join( '' )+'</tr>'+rows.map( function ( r ) {
      return '<tr>'+r.map( function ( c ) { return '<td'+( String( c ).length<7 ? ' class="s"' : '' )+'>'+esc( c )+'</td>'; } ).join( '' )+'</tr>';
    } ).join( '' )+'</table>';
  }

  function dirName( d ) {
    return { i: 'in', o: 'out', io: 'inout', u: '不明' }[d];
  }

  function connText( c ) {
    if( !c||c.nc ) {
      return '(未接続)';
    }
    if( c.k ) {
      return c.k;
    }
    if( c.x ) {
      return c.x;
    }
    return c.p.slice().reverse().map( function ( s ) {
      return s[2]+( s[1]>1||s[3]>0 ? RC.bits( [s[3], s[3]+s[1]] ) : '' );
    } ).join( ', ' );
  }

  function infoPane() {
    var h = '';
    var n;
    var p;
    var e;
    var mod;
    var inst;
    var r;
    var cell;
    var real;
    if( also.length&&chosen().length ) {
      return '<h3>選んだものの見た目</h3>'+chosenBox();
    }
    if( !sel ) {
      return '<p class="note">ブロック、ポート、線を選ぶと詳細を表示します。右クリック (スマートフォンは長押し) すると、ブロックはその部分だけの表示階層数や blackbox、枠線の太さや文字の大きさを、線とポートは色や文字の大きさ、まとめを指定できます。</p><p class="note">ポートの矢印は信号の向きです。箱に向いていれば入力、外に向いていれば出力です。</p>'
        +( M.U||M.C ? '<p class="note">上の「図に反映」で UPF と SDC を図に重ね、「記述」で RTL / UPF / SDC の本文を右側に出します。図と本文は、どちらを選んでも相手側の該当箇所を強調します。</p>' : '' );
    }
    if( sel.t==='s' ) {
      return '<h3>'+NAME[sel.src]+' の記述</h3>'+RP.chosen( M, sel.src, sel.ids )+farText()+( seen[sel.src] ? '' : '<div class="btns"><button data-doc="'+sel.src+'">記述を表示</button></div>' );
    }
    if( sel.t==='j' ) {
      return thingsBox()+farText()+stated();
    }
    if( sel.t==='w' ) {
      return '<h3>RTL の記述</h3><p>'+where( [sel.f, sel.l] )+'</p><p>'+esc( targets().say||'' )+'</p>'+farText()+stated();
    }
    if( sel.t==='n' ) {
      n = V.nodes[sel.id];
      if( !n ) {
        return '';
      }
      cell = n.kind==='iso'||n.kind==='psw'||n.kind==='ret';
      if( cell ) {
        return RP.cell( M, V, n )+blockBox()+stated();
      }
      mod = M.mod( n.mid );
      if( n.kind==='inst'&&mod.u ) {
        inst = M.at( n.path ).inst;
        h = RM.component( D, S, n, mod, inst, spotOf )+blockBox()+stated();
        if( mod.par.length ) {
          h += '<h3>パラメータ</h3>'+table( ['名前', '値'], mod.par );
        }
      } else if( n.kind==='inst' ) {
        inst = M.at( n.path ).inst;
        h = '<h3>'+esc( n.name )+'</h3><p>module <code>'+esc( n.mod )+'</code>'+( n.unk ? ' (ソースなし。方向は接続からの推定)' : '' )+( inst&&inst.b ? ' (bind で追加)' : '' )+'<br><code>'+esc( n.path.join( '.' ) )+'</code></p>';
        h += '<p class="note">'+( n.unk ? '' : '定義 '+where( mod.loc )+'<br>' )+( inst ? 'インスタンス '+where( inst.loc )+'<br>' : '' )+'子モジュール '+mod.insts.length+' / FF '+mod.regs.length+' / 組合せ '+mod.comb.length+'</p>'+RH.brief( D, S, n )+RP.brief( M, V, n )+blockBox()+stated();
        if( mod.par.length ) {
          h += '<h3>パラメータ</h3>'+table( ['名前', '値'], mod.par );
        }
        // what a testbench reaches without a port of the RTL is no port
        real = mod.ports.filter( function ( q ) { return !q.k; } );
        h += '<h3>ポート ('+real.length+')</h3>'+table( ['名前', '方向', '幅', '接続'], real.map( function ( q ) {
          return [q.n, q['if'] ? 'interface' : dirName( q.d ), q['if'] ? q['if']+( q.mp ? '.'+q.mp : '' ) : q.w, inst ? connText( inst.c[q.n] ) : '-'];
        } ) );
      } else if( n.kind==='reg' ) {
        r = n.reg;
        h = '<h3>FF '+esc( r.n )+'</h3>'+table( ['項目', '値'], [
          ['幅', r.w], ['クロック', r.ck[0]+( r.ce==='p' ? ' (立上り)' : ' (立下り)' )]
         ,['リセット', r.rs ? r.rs[0]+( r.re==='n' ? ' (非同期, Low 有効)' : ' (非同期, High 有効)' ) : '非同期リセットなし']
         ,['入力信号', r['in'].map( function ( q ) { return q[0]; } ).filter( uniq ).join( ', ' )||'-']
        ] )+'<p class="note">'+where( r.loc )+'</p>'+( n.ret ? RP.cell( M, V, n ) : '' )+stated();
        h += blockBox();
      } else if( n.kind==='comb' ) {
        h = '<h3>組合せ論理</h3><p><code>'+esc( n.comb.tx )+'</code></p>'+table( ['入力', '出力'], [[n.comb['in'].map( function ( q ) { return q[0]; } ).filter( uniq ).join( ', ' ), n.comb.out.map( function ( q ) { return q[0]; } ).filter( uniq ).join( ', ' )]] )+'<p class="note">'+where( n.comb.loc )+'</p>'+blockBox();
      } else {
        h = ( n.ret ? RP.cell( M, V, n ) : '' )+'<h3>隠している論理</h3><p class="note">互いにつながる FF と組合せ論理を 1 つにまとめた記号です。</p>'+table( ['FF', '幅'], n.regs.map( function ( i ) { return [mod.regs[i].n, mod.regs[i].w]; } ) )+table( ['組合せ論理'], n.combs.map( function ( i ) { return [mod.comb[i].tx]; } ) )+blockBox();
      }
      return h;
    }
    if( sel.t==='p' ) {
      p = V.ports[sel.id];
      if( !p ) {
        return '';
      }
      if( p.upf ) {
        return ( p.upf==='pwr' ? RP.supply( M, V, p.rail ) : RP.control( M, V, p.sig ) )+blockBox()+stated();
      }
      n = V.nodes[p.node];
      inst = M.at( n.path ).inst;
      h = '<h3>'+esc( p.name )+'</h3><p><code>'+esc( n.path.join( '.' ) )+'</code></p>';
      if( p.src&&p.src.k ) {
        return h+RM.port( D, S, n, p )+signalBox()+stated();
      }
      if( p.members ) {
        return h+'<p>'+esc( p.proto||'種類の指定なし' )+' / '+( p.d==='o' ? 'initiator 側' : 'target 側' )+' / '+p.members.length+' 信号'+( p.man ? ' / 手動でまとめた信号' : '' )+'</p>'+table( ['信号', '方向', '幅', '接続'], p.members.map( function ( q ) { return [q.n, dirName( q.d ), q.w, inst ? connText( inst.c[q.n] ) : '-']; } ) )+signalBox()+stated();
      }
      h += table( ['項目', '値'], [['方向', p.src['if'] ? 'interface' : dirName( p.d )+( p.guess ? ' (推定)' : '' )], ['幅', p.w], ['型', p.src.t||p.src['if']||'logic'], ['接続', inst ? connText( inst.c[p.name] ) : '-']] );
      if( p.src.mem ) {
        h += '<h3>modport</h3>'+table( ['信号', '方向', '幅'], p.src.mem.map( function ( q ) { return [q[0], dirName( q[1] ), q[2]]; } ) );
      }
      return h+signalBox()+stated();
    }
    e = edgeOf( sel );
    if( !e ) {
      return '';
    }
    if( e.upf ) {
      return ( e.upf==='pwr' ? RP.supply( M, V, e.rail ) : RP.control( M, V, e.sig ) )+blockBox()+stated();
    }
    return '<h3>接続</h3>'+( RC.isBench( e ) ? RM.wire( e, V.ports[e.a], V.ports[e.b] ) : '' )+table( ['端点', 'ポート'], [e.a, e.b].map( function ( q ) {
      n = V.nodes[V.ports[q].node];
      return [n.kind==='inst' ? n.path.join( '.' ) : ( n.kind==='iso' ? RC.cellText( n )+' ('+n.name+')' : n.name||'logic' ), V.ports[q].name||( n.kind==='reg' ? 'D / Q' : '-' )];
    } ) )+'<h3>信号 ('+Object.keys( e.nets ).length+')</h3>'+table( ['名前', 'ビット'], Object.keys( e.nets ).map( function ( q ) { return [q, RC.bits( e.nets[q] )]; } ) )+signalBox()+stated();
  }

  /** Things of the test that were chosen in their list */
  function thingsBox() {
    var one = sel.list[0];
    var names = sel.list.map( function ( o ) { return o.p.slice( 1 ).concat( o.n ? [o.n] : [] ).join( '/' ); } );
    var q = { t: one.t==='inst' ? 'box' : 'sig', i: one.x.i, net: one.n, b: one.x, s: one.x.why&&one.x.names ? one.x : null, m: one.x.names||one.t==='inst'&&!one.x.t ? null : one.x };
    return '<h3>'+esc( names[0]||one.p[0] )+( names.length>1 ? ' ほか '+( names.length-1 )+' か所' : '' )+'</h3>'+( q.m&&!q.s ? '' : RJ.brief( tests(), S, q ).replace( /<div class="btns">.*$/, '' ) );
  }

  /** What UPF and SDC say about the selection, and what it does in the test */
  function stated() {
    var test = S.dft&&/^[npe]$/.test( sel.t ) ? RJ.brief( tests(), S, RJ.at( tests(), V, sel, sel.t==='e' ? edgeOf( sel ) : null ) ) : '';
    return test+['upf', 'sdc'].map( function ( k ) {
      var r = facts( k );
      var ids = r.strong.concat( r.weak );
      return ids.length ? '<h3>'+NAME[k]+' の記述 ('+ids.length+')</h3>'+RP.list( M, k, ids, 6 ) : '';
    } ).join( '' );
  }

  /** Border and text size of what is chosen. */
  function blockBox() {
    return '<h3>'+( sel.t==='n' ? '枠線と文字' : 'この信号の文字' )+'</h3>'+RY.box( M, S, V, chosen(), allOf, false );
  }

  /** Colour and bundling, reachable without the context menu. */
  function signalBox() {
    var man = manOf( sel );
    var more = man ? '<button data-be="'+man+'">まとめを編集</button><button data-bx="'+man+'">まとめを解除</button>' : ( wiresAt( sel ).length ? '<button data-bo="1">同じ接続の信号をまとめる</button>' : '' );
    return '<h3>この信号の見た目</h3><div class="sz"><span>色</span>'+swatches( ownColour( sel ), 'data-sc', '' )+'</div>'+RY.box( M, S, V, chosen(), false, false )+( more ? '<div class="btns">'+more+'</div>' : '' );
  }

  function uniq( v, i, a ) {
    return a.indexOf( v )===i;
  }

  function shownMods() {
    var seen = {};
    var out = [];
    V.order.forEach( function ( id ) {
      var n = V.nodes[id];
      var name = n.kind==='inst'&&isOpen( n ) ? n.mod : '';
      var fresh = name&&!has( seen, name )&&M.mod( n.mid ).regs.length;
      if( fresh ) {
        seen[name] = 1;
        out.push( M.mod( n.mid ) );
      }
    } );
    return out;
  }

  function match( text, t ) {
    var re = null;
    if( !t ) {
      return true;
    }
    re = new RegExp( t.replace( /[.+^${}()|[\]\\]/g, '\\$&' ).replace( /\*/g, '.*' ).replace( /\?/g, '.' ), 'i' );
    return re.test( text );
  }

  function ffPane() {
    var h = '<div class="f"><span>指定のない FF</span><select data-k="reg"><option value="none">隠す</option><option value="all">表示する</option></select></div>';
    h += '<div class="f"><input type="text" id="fft" placeholder="絞り込み (例: *state*, addr_?)" value="'+esc( ffText )+'" style="flex:1"></div><div class="btns"><button data-ff="1">一致した FF を表示</button><button data-ff="0">一致した FF を隠す</button><button data-ff="x">個別指定を解除</button></div>';
    h += '<p class="note">いま開いているモジュールの FF です。指定は同じモジュールの全インスタンスに効きます。</p>';
    shownMods().forEach( function ( mod ) {
      var list = mod.regs.filter( function ( r ) { return match( mod.name+'.'+r.n, ffText ); } );
      if( list.length ) {
        h += '<h3>'+esc( mod.name )+'</h3>'+list.map( function ( r ) {
          return '<label class="c"><input type="checkbox" data-r="'+esc( mod.name+':'+r.n )+'"'+( RC.regShown( S, mod, r ) ? ' checked' : '' )+'>'+esc( r.n+( r.w>1 ? '['+( r.w-1 )+':0]' : '' ) )+'</label>';
        } ).join( '' );
      }
    } );
    return h;
  }

  /** All signals with a check box each */
  function signalPane() {
    var all = RI.list( M, S, V );
    listed = RI.find( all, sigText, match );
    return chk( 'auto', '表示を変えるたびに自動で再配置' )
      +'<p class="note">'+( S.auto ? '外すと今の並びを固定し、信号を出し入れしても並びが変わらなくなります。' : '今の並びを固定しています。信号を出し入れしても、並びは変わりません。新しい線の通り道が無いときだけ、その場所の隙間を広げます。' )+'</p>'
      +'<h3>信号の線</h3>'+wayOf( 'clk', 'クロック' )+wayOf( 'rst', 'リセット' )
      +'<div class="f"><input type="text" id="sgt" placeholder="絞り込み (例: *valid*, rx_?)" value="'+esc( sigText )+'" aria-label="信号の絞り込み" style="flex:1;min-width:0"></div>'
      +RI.pane( listed, all.length, sigText )
      +'<p class="note">いま開いているモジュールの信号です。指定は同じモジュールの全インスタンスに効きます。</p>';
  }

  /** How clocks or resets are drawn */
  function wayOf( k, label ) {
    return opt( k, label, [['line', '線'], ['label', '名前だけ'], ['hide', '隠す']] );
  }

  function viewPane() {
    var h = '<h3>まとめ方</h3>'+chk( 'bundle', 'AMBA などを信号名から自動でまとめる' )+chk( 'comb', '組合せ論理を個別に表示' )+chk( 'cloud', '隠した FF / 論理を記号で残す' )+( RM.hasBound( D ) ? chk( 'bound', 'bind したモジュール (SVA など)' ) : '' );
    h += '<h3>文字</h3>'+chk( 'name', 'ポート名' )+chk( 'width', 'ビット幅 / IF 種別' )+chk( 'net', '信号名' )+chk( 'nc', '未接続ポート' );
    h += '<h3>配線</h3>'+wayOf( 'clk', 'クロック' )+wayOf( 'rst', 'リセット' )+opt( 'fan', '分岐の多い信号', [[0, 'すべて線'], [4, '4 以上は名前だけ'], [8, '8 以上は名前だけ'], [16, '16 以上は名前だけ']] )+opt( 'strict', 'ポートの左右', [['', '線がまっすぐになる側'], ['io', '入力は左、出力は右']] )+opt( 'gap', '間隔', [[0, '狭い'], [1, '標準'], [2, '広い']] );
    h += '<h3>個別指定</h3>';
    [['ex', '表示階層数'], ['bbI', 'blackbox (インスタンス)'], ['bbM', 'blackbox (モジュール)'], ['unb', 'まとめ解除'], ['hName', 'ポート名を隠す'], ['hWidth', 'ビット幅を隠す'], ['hNet', '信号名を隠す'], ['hNetW', '信号の幅を隠す'], ['hEdge', '線を隠す'], ['wire', '信号の表示']].forEach( function ( t ) {
      Object.keys( S[t[0]] ).forEach( function ( k ) {
        var more = t[0]==='ex' ? ' '+S.ex[k] : ( t[0]==='wire' ? ( S.wire[k]==='line' ? ': 線' : ': 名前だけ' ) : '' );
        h += '<div class="c"><button data-del="'+t[0]+'" data-key="'+esc( k )+'" aria-label="解除">×</button><span>'+t[1]+more+'<br>'+esc( plainKey( k ) )+'</span></div>';
      } );
    } );
    if( h.slice( -5 )==='</h3>' ) {
      h += '<p class="note">右クリックで付けた指定がここに並び、個別に解除できます。</p>';
    }
    h += '<h3>保存</h3><div class="btns"><button data-x="out">図を出力</button><button data-x="keep">表示の状態を保存 / 開く</button></div>';
    return h;
  }

  /** Bundles made by hand have a number inside, the user knows their name. */
  function plainKey( k ) {
    return k.replace( /\{#(g\d+)[\d.]*\}/, function ( t, id ) { return S.grp[id] ? S.grp[id].name : t; } );
  }

  function chk( k, label ) {
    return '<label class="f"><input type="checkbox" data-k="'+k+'"'+( S[k] ? ' checked' : '' )+'><span>'+label+'</span></label>';
  }

  function opt( k, label, list ) {
    return '<div class="f"><span>'+label+'</span><select data-k="'+k+'">'+list.map( function ( o ) {
      var cur = k==='gap' ? S.lay.gap : S[k];
      return '<option value="'+o[0]+'"'+( String( cur )===String( o[0] ) ? ' selected' : '' )+'>'+o[1]+'</option>';
    } ).join( '' )+'</select></div>';
  }

  function dataPane() {
    var m = D.meta;
    var log = m.log;
    var h = '<h3>読み込んだ設計</h3>'+table( ['項目', '値'], [['トップ', D.tops.map( function ( t ) { return t[0]; } ).join( ', ' )], ['モジュールインスタンス', m.instances], ['固有モジュール', Object.keys( D.mods ).length], ['ファイル', D.files.length], ['解析エラー', m.diag.err], ['階層参照 (未描画)', m.xmr], ['作成', m.tool+' / slang '+m.slang]] );
    h += '<h3>UPF / SDC</h3>'+table( ['項目', '値'], ['upf', 'sdc'].map( function ( k ) {
      var T = model( k );
      return [NAME[k], T ? T.files.map( function ( f ) { return f.n; } ).join( ', ' )+' ('+T.stmts.length+' 文'+( T.warns.length ? '、確認事項 '+T.warns.length+' 件' : '' )+')' : 'なし'];
    } ) )+'<div class="btns"><button data-x="load">UPF / SDC を読み込む</button></div>';
    if( m.unknown.length ) {
      h += '<h3>ソースなし (blackbox)</h3><p><code>'+esc( m.unknown.join( ', ' ) )+'</code></p>';
    }
    if( m.missing.length ) {
      h += '<h3>読めなかったファイル</h3><p><code>'+esc( m.missing.join( ', ' ) )+'</code></p>';
    }
    if( m.diag.msgs.length ) {
      h += '<h3>解析メッセージ</h3>'+table( ['内容'], m.diag.msgs.map( function ( x ) { return [x]; } ) );
    }
    if( log ) {
      h += '<h3>xrun ログ</h3>'+table( ['項目', '値'], [['ファイル', log.path], ['ツール', log.tool||'-'], ['トップ', log.tops.join( ', ' )], ['警告 / エラー', log.warn+' / '+log.err], ['Modules (ログ)', log.summary.Modules ? log.summary.Modules[0] : '-'], ['Modules (本ツール、ソースなしを除く)', m.resolved], ['照合', log.summary.Modules ? ( log.summary.Modules[0]===m.resolved ? '一致' : '不一致' ) : '-']] );
      if( log.msgs.length ) {
        h += '<h3>ログの警告</h3>'+table( ['内容'], log.msgs.map( function ( x ) { return [x]; } ) );
      }
    }
    return h;
  }

  /** How many things there are to look at in the testbench */
  function badge() {
    var n = RM.troubles( RM.testOf( D, S ) ).length;
    return n ? '<span class="bd">'+n+'</span>' : '';
  }

  /** The same for the stage */
  function mark2() {
    var n = RH.checks( D, S, readSet ).length;
    return n ? '<span class="bd">'+n+'</span>' : '';
  }

  function side() {
    var tabs = [['info', '詳細'], ['uvm', 'UVM'], ['flow', '段階'], ['upf', '電源'], ['sdc', '制約'], ['dft', 'DFT'], ['grp', 'まとめ'], ['col', '見た目'], ['sig', '信号'], ['ff', 'FF'], ['view', '表示'], ['data', '設計']].filter( function ( t ) {
      return ( t[0]!=='upf'||M.U )&&( t[0]!=='sdc'||M.C )&&( t[0]!=='uvm'||D.uvm )&&( t[0]!=='flow'||D.flow );
    } );
    var top = $( 'pane' ).scrollTop;
    var same = $( 'pane' ).dataset.t===tab;
    var at = $( 'pane' ).contains( document.activeElement ) ? document.activeElement.dataset : {};
    var box;
    if( !tabs.some( function ( t ) { return t[0]===tab; } ) ) {
      tab = 'info';
    }
    $( 'tabs' ).innerHTML = tabs.map( function ( t ) { return '<button role="tab" data-t="'+t[0]+'" class="'+( t[0]===tab ? 'sel' : '' )+'" aria-selected="'+( t[0]===tab )+'">'+t[1]+( t[0]==='uvm' ? badge() : ( t[0]==='flow' ? mark2() : '' ) )+'</button>'; } ).join( '' );
    $( 'tabs' ).classList.toggle( 'many', tabs.length>9 );
    // on a phone these two leave the upper half of the figure visible
    $( 'side' ).classList.toggle( 'sheet', tab==='grp'||tab==='col'||tab==='sig'||tab==='upf'||tab==='sdc'||tab==='dft'||tab==='uvm'||tab==='flow' );
    $( 'pane' ).innerHTML = { info: infoPane, uvm: function () { return RM.pane( D, S, umText, spotOf ); }, flow: function () { return RH.pane( D, S, readSet ); }, grp: bondPane, col: colourPane, sig: signalPane, ff: ffPane, view: viewPane, data: dataPane, upf: function () { return RP.power( M, S ); }, sdc: function () { return RP.timing( M, S ); }, dft: function () { return RJ.pane( tests(), S, folds ); } }[tab]();
    if( sel&&sel.t==='s' ) {
      $( 'pane' ).querySelectorAll( '[data-st]' ).forEach( function ( b ) { b.classList.toggle( 'cur', b.dataset.st===sel.src+':'+sel.ids.join( ',' ) ); } );
    }
    if( sel&&sel.t==='j' ) {
      $( 'pane' ).querySelectorAll( '[data-tj]' ).forEach( function ( b ) { b.closest( '.li' ).classList.toggle( 'cur', b.dataset.tj===sel.key ); } );
    }
    $( 'pane' ).dataset.t = tab;
    if( tab==='ff' ) {
      $( 'pane' ).querySelector( '[data-k=reg]' ).value = S.reg;
    }
    $( 'pane' ).scrollTop = same ? top : 0;
    // one check box after the other can be used from the keyboard
    box = same ? Array.prototype.filter.call( $( 'pane' ).querySelectorAll( 'input[type=checkbox]' ), function ( el ) { return at.sw ? el.dataset.sw===at.sw : !!at.r&&el.dataset.r===at.r; } )[0] : null;
    if( box ) {
      box.focus( { preventScroll: true } );
    }
    note();
  }

  // -------------------------------------------------------------------- tree
  function tree() {
    function row( path, mid, inst ) {
      var mod = M.mod( mid );
      var r = S.syn ? RH.role( D, S, path, mid ) : null;
      var dot = r ? r.k : ( mod.u&&mod.u.k!=='root' ? ( mod.u.k==='iface' ? 'iface' : mod.u.o ) : '' );
      var key = path.join( '/' );
      var test = S.dft&&M.T ? M.T.box[key] : null;
      var kids = mod.insts;
      var open = has( openT, key ) ? openT[key] : path.length<2;
      var cur = key===S.root.join( '/' ) ? ' cur' : '';
      return '<li><div class="row"><button class="tw" data-o="'+esc( key )+'" aria-label="開閉">'+( kids.length ? ( open ? '▾' : '▸' ) : '' )+'</button><button class="nm'+cur+'" data-g="'+esc( key )+'" title="最上位として表示">'+( dot ? '<b class="dot" style="background:'+RD.GROUND[dot][0]+'"></b>' : '' )+( test&&S.dfk[test.g] ? '<b class="dot" style="background:'+RJ.colourOf( S, test.g )+'"></b>' : '' )+esc( RC.clean( inst ) )+' <i>'+esc( mod.name===inst ? '' : mod.name )+'</i></button></div>'
       +( open&&kids.length ? '<ul>'+kids.map( function ( i ) { return row( path.concat( [i.n] ), i.m, i.n ); } ).join( '' )+'</ul>' : '' )+'</li>';
    }
    $( 'tree' ).innerHTML = '<ul>'+D.tops.map( function ( t ) { return row( [t[0]], t[1], t[0] ); } ).join( '' )+'</ul>';
    note();
  }

  function chrome() {
    $( 'depth' ).value = has( S.ex, S.root.join( '/' ) ) ? S.ex[S.root.join( '/' )] : S.depth;
    $( 'bUndo' ).disabled = !undo.length;
    $( 'bRedo' ).disabled = !redo.length;
    $( 'bClk' ).setAttribute( 'aria-pressed', String( S.clk==='line' ) );
    $( 'bRst' ).setAttribute( 'aria-pressed', String( S.rst==='line' ) );
    $( 'bAuto' ).setAttribute( 'aria-pressed', String( !!S.auto ) );
    $( 'bAuto' ).lastElementChild.textContent = S.auto ? 'ON' : 'OFF';
    $( 'bAuto' ).setAttribute( 'aria-label', '自動再配置 '+( S.auto ? 'ON' : 'OFF' ) );
    options();
    legend();
    $( 'crumb' ).innerHTML = S.root.map( function ( n, i ) { return '<button data-c="'+i+'">'+esc( n )+'</button>'; } ).join( ' / ' );
    tree();
    side();
    trail( 'stay' );
  }

  // ------------------------------------------------------------------ search
  function listInsts() {
    var out = [];
    ( function walk( path, mid ) {
      if( out.length>50000 ) {
        return;
      }
      out.push( { path: path, mid: mid } );
      M.mod( mid ).insts.forEach( function ( i ) { walk( path.concat( [i.n] ), i.m ); } );
    }( [D.tops[0][0]], D.tops[0][1] ) );
    return out;
  }

  function search( text ) {
    var box = $( 'hits' );
    var res = [];
    var r = $( 'q' ).getBoundingClientRect();
    if( box ) {
      box.remove();
    }
    if( text.length<2 ) {
      return;
    }
    insts.some( function ( it ) {
      var mod = M.mod( it.mid );
      var name = it.path[it.path.length-1];
      if( match( name, text )||match( mod.name, text ) ) {
        res.push( { p: it.path, l: it.path.join( '.' ), s: mod.name } );
      }
      mod.regs.forEach( function ( q ) {
        if( match( q.n, text ) ) {
          res.push( { p: it.path, r: q.n, l: it.path.join( '.' )+'.'+q.n, s: 'FF' } );
        }
      } );
      mod.ports.forEach( function ( q ) {
        if( match( q.n, text ) ) {
          res.push( { p: it.path, o: q.n, l: it.path.join( '.' )+'.'+q.n, s: 'port' } );
        }
      } );
      return res.length>150;
    } );
    box = document.createElement( 'div' );
    box.id = 'hits';
    box.innerHTML = res.length ? res.slice( 0, 150 ).map( function ( h, i ) { return '<button data-h="'+i+'">'+esc( h.l )+' <i>'+esc( h.s )+'</i></button>'; } ).join( '' ) : '<button disabled>見つかりません</button>';
    box.style.left = Math.max( 4, Math.min( r.left, innerWidth-320 ) )+'px';
    box.style.top = r.bottom+4+'px';
    box.style.position = 'fixed';
    box.onclick = function ( ev ) {
      var b = ev.target.closest( '[data-h]' );
      if( b ) {
        box.remove();
        reveal( res[Number( b.dataset.h )] );
      }
    };
    document.body.appendChild( box );
  }

  function reveal( h ) {
    var id = h.p.join( '/' );
    commit( function ( s ) {
      var inside = s.root.every( function ( n, j ) { return h.p[j]===n; } );
      if( !inside ) {
        s.root = [h.p[0]];
      }
      openTo( s, h.p, !!h.r );
      if( h.r ) {
        setReg( s, M.mod( M.at( h.p ).mid ).name+':'+h.r, true );
      }
    }, null, false ).then( function () {
      var hit = V.order.filter( function ( q ) { return h.r ? V.nodes[q].parent===id&&V.nodes[q].kind==='reg'&&V.nodes[q].name===h.r : q===id; } )[0];
      var port;
      if( !hit ) {
        toast( 'blackbox の内側にあるため表示できません' );
        return;
      }
      only( { t: 'n', id: hit } );
      if( h.o ) {
        port = V.nodes[hit].ports.filter( function ( q ) {
          var o = V.ports[q];
          return o.name===h.o||( o.src&&o.src.n===h.o )||( o.members||[] ).some( function ( x ) { return x.n===h.o; } );
        } )[0];
        if( port ) {
          only( { t: 'p', id: port } );
        }
      }
      tab = 'info';
      spot = pathOf( sel );
      mark();
      centre( hit );
      side();
      trail( 'first' );
    } );
  }

  // -------------------------------------------------------------------- misc
  function toast( t, ms ) {
    // over the path line, so that no part of the figure is covered
    $( 'msg' ).style.top = $( 'where' ).getBoundingClientRect().top+2+'px';
    $( 'msg' ).textContent = t;
    $( 'msg' ).classList.add( 'show' );
    clearTimeout( timer );
    timer = setTimeout( function () { $( 'msg' ).classList.remove( 'show' ); }, ms||3600 );
  }

  function inClaude() {
    return !!( window.claude&&window.claude.use );
  }

  /** Hand a file to the user: as a download, or, where the page is shown
      inside Claude, through the window that Claude opens for it. */
  function save( name, data, type, note ) {
    var blob = new Blob( [data], { type: type } );
    var said = name+' を保存しました'+( note ? ' ('+note+')' : '' );
    var a;
    if( claude ) {
      return claude.then( function ( d ) {
        if( !d ) {
          throw { code: 'unavailable' };
        }
        return d.save( { filename: name, data: blob } );
      } ).then( function () { toast( said ); }, function ( err ) {
        var code = err&&err.code||'不明';
        toast( { declined: '保存を取りやめました', rate_limited: '保存の確認が続いています。少し待ってから、もう一度押してください' }[code]||'この画面からはファイルを保存できません ('+code+')。配布した HTML をブラウザで開いてください' );
      } );
    }
    a = document.createElement( 'a' );
    a.href = URL.createObjectURL( blob );
    a.download = name;
    a.click();
    setTimeout( function () { URL.revokeObjectURL( a.href ); }, 20000 );
    toast( said );
    return Promise.resolve();
  }

  /** Kind of a dropped file: by its name, else by the commands in it. */
  function kindOfFile( f ) {
    if( /\.(upf|sdc)$/i.test( f.n ) ) {
      return /\.upf$/i.test( f.n ) ? 'upf' : 'sdc';
    }
    return /\b(create_power_domain|create_supply_net|create_supply_port|upf_version)\b/.test( f.t ) ? 'upf' : ( /\b(create_clock|create_generated_clock|set_false_path|set_input_delay|set_output_delay)\b/.test( f.t ) ? 'sdc' : '' );
  }

  /** Files of one kind, with those of no kind that they name: source names.tcl */
  function ofKind( files, k ) {
    var own = files.filter( function ( f ) { return kindOfFile( f )===k; } );
    var rest = files.filter( function ( f ) { return !kindOfFile( f ); } );
    var i;
    for( i=0; i<own.length; i++ ) {
      rest.filter( function ( f ) { return own[i].t.indexOf( f.n )>=0; } ).forEach( function ( f ) { own.push( f ); } );
      rest = rest.filter( function ( f ) { return own.indexOf( f )<0; } );
    }
    return own;
  }

  /** Files that were chosen or dropped: a design, a view, UPF or SDC. */
  function readFiles( list ) {
    Promise.all( Array.prototype.map.call( list, function ( f ) {
      return f.text().then( function ( t ) { return { n: f.name, t: t.replace( /\r/g, '' ) }; } );
    } ) ).then( function ( files ) {
      var json = files.filter( function ( f ) { return /^\s*\{\s*"/.test( f.t ); } )[0];
      if( json||!D ) {
        readJson( ( json||files[0] ).t );
        return;
      }
      ['upf', 'sdc'].forEach( function ( k ) {
        var own = ofKind( files, k );
        if( !own.length ) {
          return;
        }
        own.forEach( function ( f ) { f.env = RT.folders( f.t ); } );
        // a file that another one reads is no start of its own
        RT.inner( own, /^(load_upf|load_upf_protected|read_upf|read_sdc)$/ ).forEach( function ( i ) { own[i].by = 1; } );
        if( D.flow ) {
          RH.drop( D, S, k, own );
          return;
        }
        D[k] = own;
        D.late = D.late||{};
        D.late[k] = true;
      } );
      if( !files.some( kindOfFile ) ) {
        toast( 'UPF / SDC の記述が見つかりません: '+files.map( function ( f ) { return f.n; } ).join( ', ' ) );
        return;
      }
      only( null );
      readAs = RH.apply( D, S );
      attach();
      ['upf', 'sdc'].forEach( function ( k ) {
        var got = files.some( function ( f ) { return kindOfFile( f )===k; } )&&model( k );
        if( got ) {
          reflect( k, true );
          showDoc( k, true );
          toast( NAME[k]+' を読み込みました ('+got.stmts.length+' 文'+( got.warns.length ? '、確認事項 '+got.warns.length+' 件' : '' )+')' );
        }
      } );
    } ).catch( function ( err ) { toast( '読めませんでした: '+err.message ); } );
  }

  /** A design or a saved view. */
  function readJson( t ) {
    var o = JSON.parse( t );
    if( o.fmt==='rtlsch-1' ) {
      start( o );
    } else if( o.fmt===RV.FMT&&D ) {
      bring( o );
    } else {
      toast( 'rtlsch の JSON ではありません' );
    }
  }

  /** A saved view. Arrangements of older versions are only a start, because
      they were chosen before the wires were made straight. sig: mark of the
      design at that time */
  function revive( saved, sig ) {
    // a copy, because the state changes while the original may be asked again
    var s = Object.assign( RC.defaults( D ), JSON.parse( JSON.stringify( saved ) ) );
    if( s.fit&&!has( saved, 'flow' ) ) {
      s.fit.sig = '';
    }
    s.look = Object.assign( { n: {}, m: {}, s: {} }, s.look );
    s.auto = s.auto!==false;
    s.hold = {};
    Object.keys( s.auto ? {} : saved.hold||{} ).forEach( function ( k ) {
      // blocks that a changed design does not have any more leave their places
      var T = RA.unpack( saved.hold[k]||{}, function ( id ) { return ( !!sig&&sig===D.meta.sig )||/[#|~]/.test( id )||!!M.at( id.split( '/' ) ); } );
      if( T ) {
        s.hold[k] = enter( T );
      }
    } );
    return s;
  }

  /** Initial view: the standard one, or the one stored with the design. */
  function first() {
    var s = revive( D.view||{} );
    return M.at( s.root ) ? s : RC.defaults( D );
  }

  function start( design ) {
    var rec;
    D = design;
    keep = new RV.Keep( storage(), location.pathname, D.tops[0][0] );
    rec = keep.last();
    if( rec ) {
      RM.apply( D, rec.state );
    }
    rec = RV.fits( D, rec )&&new RC.Model( D ).at( rec.state.root ) ? rec : null;
    if( rec ) {
      takeLate( rec );
    }
    M = new RC.Model( D );
    testKey = '';
    folds = {};
    undo = [];
    redo = [];
    bases = {};
    shown = '';
    S = null;
    RM.apply( D, rec ? rec.state : D.view||{} );
    S = rec ? revive( rec.state, rec.sig ) : first();
    shelf = {};
    readAs = RH.apply( D, S );
    only( null );
    spot = null;
    G = null;
    V = null;
    others = null;
    kept = {};
    bond = noBond();
    insts = listInsts();
    tails = null;
    attach();
    $( 'drop' ).classList.add( 'off' );
    settle( rec ? rec.ui : D.desk );
    redraw( null, true ).then( function () {
      look( rec ? rec.ui : D.desk );
      if( rec ) {
        toast( '前回の続きから表示しています (保存 '+RV.when( rec.at, Date.now() )+')。最初の表示には「状態」から戻せます'+( rec.sig&&D.meta.sig&&rec.sig!==D.meta.sig ? '。設計が変わったため、名前が残っているものだけを引き継ぎました' : '' ), 6000 );
      }
    } );
  }

  // ------------------------------------------------------- remembering views
  /** The storage of the browser. Where it is blocked, asking for it fails. */
  function storage() {
    try {
      return window.localStorage;
    } catch( err ) {
      return null;
    }
  }

  /** What is open around the figure, and which part of it is seen. */
  function desk() {
    var r = room();
    var at = {};
    DOCS.forEach( function ( k ) {
      if( docs[k] ) {
        at[k] = docs[k].spot();
      }
    } );
    return {
      small: small(), side: !hidden( 'side' ), tree: !hidden( 'tree' ), tab: tab, seen: seen, front: front, pile: pile, size: size, open: openT, ff: ffText, sg: sigText, um: umText, docs: at
     ,cam: { x: cam.x, y: cam.y, k: cam.k, w: r.w, h: r.h, all: !!( G&&whole() ) }
     ,sel: sel&&( sel.t==='n'||sel.t==='p'||sel.t==='e' ) ? { t: sel.t, id: sel.id } : null
    };
  }

  /** Save the present view soon. */
  function note() {
    clearTimeout( later );
    later = setTimeout( keepNow, 500 );
  }

  function keepNow() {
    var was;
    clearTimeout( later );
    if( !keep||!V ) {
      return;
    }
    was = keep.bad;
    keep.put( RV.record( D, stored(), desk() ), Date.now() );
    if( keep.bad==='full'&&!was ) {
      toast( 'ブラウザの保存場所がいっぱいのため、状態を保存できません。「状態」からファイルに保存できます', 6000 );
    }
    if( !hidden( 'keep' )&&document.activeElement!==$( 'kname' ) ) {
      keepBox();
    }
  }

  /** Panels and texts as they were. The size of the window may be another. */
  function settle( ui ) {
    if( !ui ) {
      return;
    }
    openT = Object.assign( {}, ui.open );
    ffText = ui.ff||'';
    sigText = ui.sg||'';
    umText = ui.um||'';
    tab = ui.tab||'info';
    if( !!ui.small!==small() ) {
      return;
    }
    size = Object.assign( {}, size, ui.size );
    pile = !!ui.pile;
    front = ui.front||'';
    DOCS.forEach( function ( k ) { seen[k] = !!( ui.seen&&ui.seen[k]&&docs[k] ); } );
    $( 'side' ).classList.toggle( 'off', !ui.side );
    $( 'tree' ).classList.toggle( 'off', !ui.tree );
    codeBox();
    DOCS.forEach( function ( k ) {
      var was = ui.docs&&ui.docs[k];
      if( docs[k]&&was ) {
        docs[k].back( was );
      }
    } );
  }

  /** The part of the figure that was seen, and what was selected in it. */
  function look( ui ) {
    var c = ui&&ui.cam;
    var r = room();
    var hit = ui&&ui.sel;
    var same;
    if( !c ) {
      return;
    }
    same = Math.abs( r.w-c.w )<2&&Math.abs( r.h-c.h )<2;
    if( c.all&&!same ) {
      fitAll();
    } else {
      // the middle of the window stays the middle
      cam.k = c.k;
      cam.x = c.x+( r.w-c.w )/2;
      cam.y = c.y+( r.h-c.h )/2;
      move();
    }
    if( hit&&there( hit ) ) {
      only( hit.t==='e' ? { t: 'e', id: hit.id, k: keyOf( hit.id ) } : hit );
      spot = pathOf( sel );
      mark();
      side();
      trail( 'stay' );
    }
  }

  /** UPF and SDC that were opened in the page when the view was saved. */
  function takeLate( rec ) {
    if( D.flow ) {
      D.flow.late = rec.late&&rec.late.stages ? rec.late.stages : D.flow.late;
      return;
    }
    ['upf', 'sdc'].forEach( function ( k ) {
      if( rec.late&&rec.late[k] ) {
        D[k] = rec.late[k];
        D.late = D.late||{};
        D.late[k] = true;
      }
    } );
  }

  /** Show a saved view. */
  function bring( rec, name ) {
    var fits;
    RM.apply( D, rec.state );
    fits = !!M.at( rec.state.root );
    RM.apply( D, S );
    if( !fits ) {
      toast( 'この設計に無い階層の状態です: '+rec.state.root.join( '/' ) );
      return;
    }
    only( null );
    if( rec.late ) {
      takeLate( rec );
      attach();
      readAs = '?';
    }
    settle( rec.ui );
    commit( function () { S = revive( rec.state, rec.sig ); } ).then( function () {
      look( rec.ui );
      toast( ( name ? '「'+name+'」' : '保存した状態' )+'を開きました' );
    } );
  }

  /** The window below the button for saved views. */
  function keepBox() {
    var el = $( 'keep' );
    var r = $( 'bKeep' ).getBoundingClientRect();
    var name = $( 'kname' ) ? $( 'kname' ).value : saved.name;
    el.innerHTML = RV.box( keep, { now: Date.now(), name: name, sure: saved.sure, page: !inClaude()&&!!shell } );
    el.classList.remove( 'off' );
    el.style.left = Math.max( 6, Math.min( r.left, innerWidth-el.offsetWidth-6 ) )+'px';
    el.style.top = Math.max( 6, Math.min( r.bottom+6, innerHeight-el.offsetHeight-6 ) )+'px';
    $( 'bKeep' ).setAttribute( 'aria-expanded', 'true' );
  }

  function closeKeep() {
    saved.sure = '';
    $( 'keep' ).innerHTML = '';
    $( 'keep' ).classList.add( 'off' );
    $( 'bKeep' ).setAttribute( 'aria-expanded', 'false' );
  }

  function keepClick( d ) {
    var rec;
    var name;
    if( d.kp==='save' ) {
      name = $( 'kname' ).value.trim();
      if( !name ) {
        toast( '状態の名前を入れてください' );
        $( 'kname' ).focus();
        return;
      }
      saved.name = name;
      toast( keep.save( name, RV.record( D, stored(), desk() ), Date.now() ) ? '「'+name+'」を保存しました' : '保存できませんでした。ブラウザの保存場所がいっぱいです' );
      keepBox();
    } else if( d.kp==='open' ) {
      rec = keep.load( d.id );
      closeKeep();
      if( rec ) {
        saved.name = rec.name;
        bring( rec, rec.name );
      }
    } else if( d.kp==='del' ) {
      // the second press removes it
      if( saved.sure===d.id ) {
        keep.remove( d.id );
      }
      saved.sure = saved.sure===d.id ? '' : d.id;
      keepBox();
    } else if( d.kp==='file' ) {
      save( V.nodes[V.root].mod+'_view.json', JSON.stringify( RV.record( D, stored(), desk() ), null, 1 ), 'application/json', '' );
    } else if( d.kp==='load' ) {
      closeKeep();
      $( 'file' ).click();
    } else if( d.kp==='page' ) {
      savePage();
    } else if( d.kp==='reset' ) {
      closeKeep();
      only( null );
      settle( { small: small(), side: innerWidth>1100, tree: innerWidth>1100, size: { panel: 340, code: 0, part: 0.58 } } );
      commit( function () { S = first(); }, null, true ).then( function () { toast( '最初の表示に戻しました。「元に戻す」で取り消せます' ); } );
    }
  }

  /** The page as it was loaded, without the texts of its scripts. */
  function remembered() {
    return { head: document.head.innerHTML, body: Array.prototype.map.call( document.body.children, function ( el ) { return el.tagName==='SCRIPT' ? el : el.outerHTML; } ) };
  }

  /** The page itself as a file that begins with the present view. */
  function savePage() {
    var all = Object.assign( {}, D, RH.plain( D ), { view: stored(), desk: desk() } );
    var name = decodeURIComponent( location.pathname.split( '/' ).pop() ).replace( /(_view)?\.html?$/i, '' )||V.nodes[V.root].mod;
    delete all.late;
    save( name+'_view.html', '<!DOCTYPE html>\n<html lang="ja">\n<head>'+shell.head+'</head>\n<body>\n'+shell.body.map( function ( el ) {
      if( typeof el==='string' ) {
        return el;
      }
      return el.id==='design' ? '<script type="application/json" id="design">'+JSON.stringify( all ).replace( /</g, '\\u003c' )+'</'+'script>' : el.outerHTML;
    } ).join( '\n' )+'\n</body>\n</html>\n', 'text/html', '開くとこの状態から始まります' );
  }

  function showTab( name ) {
    // a highlighted signal would hide the choice of signals for a bundle
    var clear = name==='grp'||( name==='col'&&!chosen().length );
    panel( function () {
      tab = name;
      bond = noBond();
      many = false;
      if( clear ) {
        only( null );
      } else if( name==='col' ) {
        // nor should it hide the colours and sizes
        sel.calm = true;
      }
      $( 'side' ).classList.remove( 'off' );
      if( small() ) {
        DOCS.forEach( function ( k ) { seen[k] = false; } );
      }
      side();
      codeBox();
      mark();
    } );
    trail( 'stay' );
  }

  function hidePanel() {
    many = false;
    panel( function () {
      $( 'side' ).classList.add( 'off' );
      columns();
    } );
  }

  /** A colour was chosen in the panel. */
  function colourClick( el, col ) {
    var d = el.dataset;
    if( has( d, 'ck' ) ) {
      setKind( d.ck, col );
    } else if( has( d, 'sc' ) ) {
      dye( chosen(), col );
    } else if( has( d, 'bc' ) ) {
      bond.col = col;
      side();
    }
  }

  function bondClick( b ) {
    var d = b.dataset;
    var pair;
    if( d.bp ) {
      pair = RC.pairs( V )[Number( d.bp )];
      setPair( pair, pair.nets, true );
    } else if( d.be ) {
      editBond( d.be );
      return;
    } else if( d.bx ) {
      dropBond( d.bx );
      return;
    } else if( d.bo ) {
      openBond( sel );
      return;
    } else if( d.cg ) {
      recolour( function ( s ) { s.grp[d.cg].col = ''; } );
      return;
    } else if( d.cp ) {
      recolour( function ( s ) { delete s.paint[d.cp]; } );
      return;
    } else if( d.cr ) {
      recolour( function ( s ) {
        s.colK = {};
        s.paint = {};
        Object.keys( s.grp ).forEach( function ( id ) { s.grp[id].col = ''; } );
      } );
      return;
    } else if( d.bd==='ok' ) {
      endBond();
      return;
    } else if( d.bd==='cancel' ) {
      bond = noBond();
    } else if( d.bd==='swap' ) {
      bond.from = bond.from==='a' ? 'b' : 'a';
      bond.mine.from = true;
    } else if( d.bd ) {
      rowsShown().forEach( function ( q ) { pickRow( q.id, d.bd==='all' ); } );
      propose();
    } else {
      return;
    }
    side();
    mark();
  }

  function wire() {
    var cv = $( 'cv' );
    var pts = {};
    var base = null;
    var moved = false;
    var hold = 0;
    var held = false;

    function local( ev ) {
      var r = cv.getBoundingClientRect();
      return { x: ev.clientX-r.left, y: ev.clientY-r.top };
    }
    function snap() {
      var k = Object.keys( pts );
      var a = pts[k[0]];
      var b = pts[k[1]];
      base = { x: cam.x, y: cam.y, k: cam.k, a: a, d: b ? Math.hypot( a.x-b.x, a.y-b.y ) : 0, mx: b ? ( a.x+b.x )/2 : a.x, my: b ? ( a.y+b.y )/2 : a.y };
    }
    cv.addEventListener( 'pointerdown', function ( ev ) {
      var target = ev.target;
      closeMenu();
      if( ev.button!==0 ) {
        return;
      }
      if( drawing.on ) {
        if( !drawing.a ) {
          drawing.a = local( ev );
          drawing.id = ev.pointerId;
        }
        return;
      }
      pts[ev.pointerId] = local( ev );
      moved = Object.keys( pts ).length>1;
      held = false;
      snap();
      clearTimeout( hold );
      if( ev.pointerType!=='mouse' ) {
        hold = setTimeout( function () {
          if( !moved ) {
            held = true;
            armed = false;
            menu( pick( target ), ev.clientX, ev.clientY );
          }
        }, 480 );
      }
    } );
    addEventListener( 'pointermove', function ( ev ) {
      var k;
      var p;
      var q;
      var d;
      if( drawing.a&&drawing.id===ev.pointerId ) {
        showArea( local( ev ) );
        return;
      }
      if( !pts[ev.pointerId] ) {
        return;
      }
      p = local( ev );
      if( !moved&&Math.hypot( p.x-base.a.x, p.y-base.a.y )<5 ) {
        return;
      }
      moved = true;
      clearTimeout( hold );
      cv.classList.add( 'drag' );
      pts[ev.pointerId] = p;
      k = Object.keys( pts );
      if( k.length>1 ) {
        q = pts[k[1]];
        p = pts[k[0]];
        d = Math.hypot( p.x-q.x, p.y-q.y )/( base.d||1 );
        cam.k = Math.max( 0.02, Math.min( 6, base.k*d ) );
        cam.x = ( p.x+q.x )/2-( base.mx-base.x )*cam.k/base.k;
        cam.y = ( p.y+q.y )/2-( base.my-base.y )*cam.k/base.k;
      } else {
        cam.x = base.x+p.x-base.a.x;
        cam.y = base.y+p.y-base.a.y;
      }
      move();
    } );
    function up( ev ) {
      var had = pts[ev.pointerId];
      var click;
      if( drawing.a&&drawing.id===ev.pointerId ) {
        endArea( ev.type==='pointerup' ? local( ev ) : null );
        return;
      }
      delete pts[ev.pointerId];
      clearTimeout( hold );
      cv.classList.remove( 'drag' );
      if( Object.keys( pts ).length ) {
        snap();
        return;
      }
      click = had&&!moved&&!held&&ev.type==='pointerup';
      if( click ) {
        tap( pick( ev.target ), ev.shiftKey||ev.ctrlKey||ev.metaKey );
      }
    }
    addEventListener( 'pointerup', up );
    addEventListener( 'pointercancel', up );
    cv.addEventListener( 'contextmenu', function ( ev ) {
      ev.preventDefault();
      if( !held ) {
        menu( pick( ev.target ), ev.clientX, ev.clientY );
      }
    } );
    cv.addEventListener( 'wheel', function ( ev ) {
      var p = local( ev );
      ev.preventDefault();
      zoom( Math.exp( -ev.deltaY*( ev.ctrlKey ? 0.01 : 0.0016 ) ), p.x, p.y );
    }, { passive: false } );
    cv.addEventListener( 'dblclick', function ( ev ) {
      var h = pick( ev.target );
      var n = h&&h.t==='n' ? V.nodes[h.id] : null;
      var can = n&&n.can&&n.id!==V.root;
      if( can ) {
        setLevels( n.id, isOpen( n ) ? 0 : 1 );
      }
    } );
    addEventListener( 'pointerdown', function ( ev ) {
      armed = true;
      if( !ev.target.closest( '#menu' ) ) {
        closeMenu();
      }
      if( !ev.target.closest( '#hits,#q' )&&$( 'hits' ) ) {
        $( 'hits' ).remove();
      }
      if( !ev.target.closest( '#pop,#bTidy' ) ) {
        closeFrameBox();
      }
      if( !ev.target.closest( '#out,#bOut' ) ) {
        closeOut();
      }
      if( !ev.target.closest( '#keep,#bKeep' )&&!hidden( 'keep' ) ) {
        closeKeep();
      }
    }, true );
    addEventListener( 'keydown', function ( ev ) {
      var typing = /INPUT|SELECT|TEXTAREA/.test( ev.target.tagName );
      var ctl = ev.ctrlKey||ev.metaKey;
      if( ev.key==='Escape' ) {
        closeMenu();
        closeFrameBox();
        closeOut();
        closeKeep();
        endArea( null );
        only( null );
        if( D ) {
          bond = noBond();
          side();
          mark();
          trail( 'stay' );
        }
      }
      if( typing||!D ) {
        return;
      }
      if( ctl&&ev.key.toLowerCase()==='z' ) {
        ev.preventDefault();
        if( ev.shiftKey ) {
          step( redo, undo );
        } else {
          step( undo, redo );
        }
      } else if( ctl&&ev.key.toLowerCase()==='y' ) {
        ev.preventDefault();
        step( redo, undo );
      } else if( ev.key==='f' ) {
        fitAll();
      }
    } );
    function depth( v ) {
      commit( function ( s ) {
        // the overall level replaces levels given to single blocks
        s.depth = Math.max( 1, Math.min( 99, v||1 ) );
        s.ex = {};
      } );
    }
    $( 'bLess' ).onclick = function () { depth( Number( $( 'depth' ).value )-1 ); };
    $( 'bMore' ).onclick = function () { depth( Number( $( 'depth' ).value )+1 ); };
    $( 'depth' ).onchange = function () { depth( Number( $( 'depth' ).value ) ); };
    $( 'bUndo' ).onclick = function () { step( undo, redo ); };
    $( 'bRedo' ).onclick = function () { step( redo, undo ); };
    $( 'bInit' ).onclick = function () {
      only( null );
      // bundles, colours and sizes were given with care: they have buttons of
      // their own that take them back
      commit( function () { S = Object.assign( first(), { grp: S.grp, colK: S.colK, paint: S.paint, look: S.look, dfh: S.dfh, test: S.test, stage: S.stage, mode: S.mode, auto: S.auto } ); }, null, true );
      if( Object.keys( S.grp ).length+Object.keys( S.colK ).length+Object.keys( S.paint ).length+RY.count( S )+S.dfh.add.length+S.dfh.no.length ) {
        toast( '手動のまとめ、見た目、テスト用の指定は残しています' );
      }
    };
    $( 'bTidy' ).onclick = function () {
      if( $( 'pop' ).classList.contains( 'off' ) ) {
        frameBox();
      } else {
        closeFrameBox();
      }
    };
    $( 'pop' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( '[data-fr]' );
      if( b ) {
        frameClick( b.dataset.fr );
      }
    } );
    $( 'pop' ).addEventListener( 'keydown', function ( ev ) {
      if( ev.key==='Enter'&&ev.target.tagName==='INPUT' ) {
        frameClick( 'free' );
      }
    } );
    $( 'bOut' ).onclick = function () {
      if( hidden( 'out' ) ) {
        outBox();
      } else {
        closeOut();
      }
    };
    $( 'out' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( 'button' );
      if( b ) {
        outClick( b );
      }
    } );
    $( 'bKeep' ).onclick = function () {
      if( hidden( 'keep' ) ) {
        keepBox();
      } else {
        closeKeep();
      }
    };
    $( 'keep' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( 'button' );
      if( b ) {
        keepClick( b.dataset );
      }
    } );
    $( 'keep' ).addEventListener( 'change', function ( ev ) {
      if( ev.target.dataset.kp==='auto' ) {
        keep.turn( ev.target.checked );
        keepNow();
        keepBox();
      }
    } );
    $( 'keep' ).addEventListener( 'keydown', function ( ev ) {
      if( ev.key==='Enter'&&ev.target.id==='kname' ) {
        keepClick( { kp: 'save' } );
      }
    } );
    // the last moment before the page goes
    addEventListener( 'pagehide', keepNow );
    document.addEventListener( 'visibilitychange', function () {
      if( document.visibilityState==='hidden' ) {
        keepNow();
      }
    } );
    $( 'bFit' ).onclick = fitAll;
    $( 'bGrp' ).onclick = function () { openBond( null ); };
    $( 'bCol' ).onclick = function () { showTab( 'col' ); };
    $( 'bUpf' ).onclick = function () { reflect( 'upf', !( S.upf&&M.U ) ); };
    $( 'bSdc' ).onclick = function () { reflect( 'sdc', !( S.sdc&&M.C ) ); };
    $( 'bDft' ).onclick = function () { showTests( !S.dft ); };
    $( 'bar' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( '[data-doc]' );
      if( b ) {
        showDoc( b.dataset.doc, !seen[b.dataset.doc] );
      }
    } );
    $( 'opts' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( 'button' );
      if( b&&b.dataset.op ) {
        setOption( b.dataset, b );
      } else if( b&&b.dataset.sg ) {
        takeStage( b.dataset.sg, S.mode );
      }
    } );
    $( 'opts' ).addEventListener( 'change', function ( ev ) {
      if( ev.target.dataset.op ) {
        setOption( ev.target.dataset, ev.target );
      }
    } );
    $( 'ctabs' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( 'button' );
      if( !b ) {
        return;
      }
      if( b.dataset.d ) {
        front = b.dataset.d;
        codeBox();
      } else if( b.dataset.pile ) {
        pile = !pile;
        codeBox();
      } else {
        panel( function () {
          DOCS.forEach( function ( k ) { seen[k] = false; } );
          codeBox();
        } );
      }
    } );
    $( 'cbox' ).addEventListener( 'click', function ( ev ) {
      var b = ev.target.closest( '.txi button' );
      if( b ) {
        linkClick( b );
      }
    } );
    grip( 'gripx', function ( ev, from ) {
      var w = Math.max( 240, Math.min( innerWidth-300, from.w+from.x-ev.clientX ) );
      size[hidden( 'code' ) ? 'panel' : 'code'] = w;
    } );
    grip( 'gripy', function ( ev ) {
      var r = $( 'right' ).getBoundingClientRect();
      size.part = Math.max( 0.15, Math.min( 0.85, ( ev.clientY-r.top )/r.height ) );
    } );
    addEventListener( 'resize', function () {
      if( D ) {
        codeBox();
      }
    } );
    /** A border that is moved with the pointer. */
    function grip( id, fn ) {
      var el = $( id );
      var from = null;
      el.addEventListener( 'pointerdown', function ( ev ) {
        from = { x: ev.clientX, w: $( 'right' ).offsetWidth };
        el.setPointerCapture( ev.pointerId );
        ev.preventDefault();
      } );
      el.addEventListener( 'pointermove', function ( ev ) {
        if( from ) {
          panel( function () {
            fn( ev, from );
            columns();
          } );
          codeBox();
        }
      } );
      ['pointerup', 'pointercancel'].forEach( function ( t ) { el.addEventListener( t, function () { from = null; } ); } );
    }
    $( 'bClk' ).onclick = function () { flip( 'clk' ); };
    $( 'bRst' ).onclick = function () { flip( 'rst' ); };
    $( 'bAuto' ).onclick = function () { setAuto( !S.auto ); };
    $( 'bTree' ).onclick = function () {
      $( 'tree' ).classList.toggle( 'off' );
    };
    $( 'bSide' ).onclick = function () {
      if( $( 'side' ).classList.contains( 'off' ) ) {
        showTab( tab );
      } else {
        hidePanel();
        bond = noBond();
        side();
        mark();
      }
    };
    $( 'bOpen' ).onclick = function () { $( 'file' ).click(); };
    $( 'file' ).onchange = function () {
      if( this.files.length ) {
        readFiles( this.files );
      }
      this.value = '';
    };
    addEventListener( 'dragover', function ( ev ) { ev.preventDefault(); } );
    addEventListener( 'drop', function ( ev ) {
      ev.preventDefault();
      if( ev.dataTransfer.files.length ) {
        readFiles( ev.dataTransfer.files );
      }
    } );
    $( 'q' ).oninput = function () { search( this.value.trim() ); };
    $( 'crumb' ).onclick = function ( ev ) {
      var b = ev.target.closest( '[data-c]' );
      if( b ) {
        setRoot( S.root.slice( 0, Number( b.dataset.c )+1 ) );
      }
    };
    $( 'tree' ).onclick = function ( ev ) {
      var b = ev.target.closest( '[data-o],[data-g]' );
      var k;
      if( !b ) {
        return;
      }
      k = b.dataset.o;
      if( k ) {
        openT[k] = !( has( openT, k ) ? openT[k] : k.indexOf( '/' )<0 );
        tree();
        return;
      }
      if( innerWidth<=820 ) {
        $( 'tree' ).classList.add( 'off' );
      }
      setRoot( b.dataset.g.split( '/' ) );
    };
    $( 'tabs' ).onclick = function ( ev ) {
      if( ev.target.dataset.t ) {
        showTab( ev.target.dataset.t );
      }
    };
    $( 'pane' ).addEventListener( 'input', function ( ev ) {
      var pos;
      if( ev.target.id==='fft' ) {
        ffText = ev.target.value;
        pos = ev.target.selectionStart;
        side();
        $( 'fft' ).focus();
        $( 'fft' ).setSelectionRange( pos, pos );
      } else if( ev.target.id==='sgt' ) {
        sigText = ev.target.value;
        pos = ev.target.selectionStart;
        side();
        $( 'sgt' ).focus();
        $( 'sgt' ).setSelectionRange( pos, pos );
      } else if( ev.target.id==='umt' ) {
        umText = ev.target.value;
        pos = ev.target.selectionStart;
        side();
        $( 'umt' ).focus();
        $( 'umt' ).setSelectionRange( pos, pos );
      } else if( ev.target.id==='bfind' ) {
        bond.find = ev.target.value;
        pos = ev.target.selectionStart;
        side();
        $( 'bfind' ).focus();
        $( 'bfind' ).setSelectionRange( pos, pos );
      } else if( ev.target.id==='bname' ) {
        bond.name = ev.target.value;
        bond.mine.name = true;
      } else if( ev.target.id==='bown' ) {
        bond.own = ev.target.value;
      }
    } );
    $( 'pane' ).addEventListener( 'change', function ( ev ) {
      var t = ev.target;
      var k = t.dataset.k;
      if( t.type==='color' ) {
        colourClick( t, t.value );
      } else if( t.dataset.lv ) {
        typed( t );
      } else if( t.dataset.op ) {
        setOption( t.dataset, t );
      } else if( t.id==='bproto' ) {
        bond.proto = t.value;
        bond.mine.proto = true;
        side();
      } else if( t.id==='bfar' ) {
        bond.far = t.checked;
        side();
      } else if( t.dataset.bs ) {
        pickRow( t.dataset.bs, t.checked );
        propose();
        side();
        mark();
      } else if( t.dataset.r ) {
        commit( function ( s ) { setReg( s, t.dataset.r, t.checked ); }, V.root );
      } else if( t.dataset.sw ) {
        showSignals( [listed[Number( t.dataset.sw )]], t.checked );
      } else if( k==='auto' ) {
        setAuto( t.checked );
      } else if( k==='gap' ) {
        commit( function ( s ) {
          s.lay = { gap: Number( t.value ) };
          s.hold = {};
        } );
      } else if( k==='strict' ) {
        commit( function ( s ) {
          s.strict = t.value;
          s.hold = {};
        } );
      } else if( k ) {
        commit( function ( s ) { s[k] = t.type==='checkbox' ? t.checked : ( k==='fan' ? Number( t.value ) : t.value ); } );
      }
    } );
    $( 'pane' ).addEventListener( 'click', function ( ev ) {
      var t = ev.target;
      var b = t.closest( 'button' );
      var row = t.closest( 'tr[data-pw]' );
      if( row ) {
        rowClick( row.dataset.pw );
        return;
      }
      if( b&&b.dataset.doc ) {
        showDoc( b.dataset.doc, true );
        return;
      }
      if( b&&linkClick( b ) ) {
        return;
      }
      if( b&&testClick( b ) ) {
        return;
      }
      if( b&&lookClick( b ) ) {
        return;
      }
      if( b&&has( b.dataset, 'c' ) ) {
        colourClick( b, b.dataset.c );
      } else if( b ) {
        bondClick( b );
      }
      if( t.dataset.ff ) {
        commit( function ( s ) {
          if( t.dataset.ff==='x' ) {
            s.regSel = {};
            return;
          }
          shownMods().forEach( function ( mod ) {
            mod.regs.forEach( function ( r ) {
              if( match( mod.name+'.'+r.n, ffText ) ) {
                setReg( s, mod.name+':'+r.n, t.dataset.ff==='1' );
              }
            } );
          } );
        } );
      }
      if( t.dataset.sg ) {
        showSignals( listed, t.dataset.sg==='1' );
      }
      if( t.dataset.del ) {
        commit( function ( s ) { delete s[t.dataset.del][t.dataset.key]; } );
      }
      if( t.dataset.x==='out' ) {
        outBox();
      } else if( t.dataset.x==='keep' ) {
        keepBox();
      } else if( t.dataset.x==='load' ) {
        $( 'file' ).click();
      }
    } );
  }

  function init() {
    var data = JSON.parse( $( 'design' ).textContent );
    shell = data ? remembered() : null;
    if( innerWidth<=1100 ) {
      $( 'side' ).classList.add( 'off' );
      $( 'tree' ).classList.add( 'off' );
    }
    wire();
    if( inClaude() ) {
      claude = window.claude.use( 'downloads' ).catch( function () { return null; } );
    }
    // read-only access for automated tests
    window.rtlsch = { get: function () { return { S: S, V: V, G: G, D: D, M: M, cam: cam, sel: sel, docs: docs, idle: drawn===ticket }; } };
    if( data ) {
      start( data );
    } else {
      $( 'drop' ).classList.remove( 'off' );
    }
  }

  init();
}() );
