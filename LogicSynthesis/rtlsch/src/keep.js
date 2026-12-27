/* rtlsch keep : remembers views in the storage of the browser: the last one of
   every page by itself, and others under names that the user gives.
   A record is what is also saved as a file:
     { fmt, top: name of the top module, name, at: time in ms, base: view that
       the page was made with, sig: of the design, state, ui: panels, texts and
       position, late: UPF and SDC that were opened in the page } */
var RV = ( function () {
  'use strict';

  var FMT = 'rtlsch-view-1';
  var LAST = 'rtlsch:last:';   // + key of the page
  var NAMED = 'rtlsch:view:';  // + name of the top module + ':' + number
  var OFF = 'rtlsch:off:';     // + key of the page: nothing is saved by itself
  var PAGES = 60;              // pages whose last view is kept
  var TEXTS = 1500000;         // characters of UPF and SDC that go into a record

  /** Short number for a text (cyrb53): tells whether it is the same one. */
  function hash( text ) {
    var a = 0xdeadbeef;
    var b = 0x41c6ce57;
    var i;
    var c;
    for( i=0; i<text.length; i++ ) {
      c = text.charCodeAt( i );
      a = Math.imul( a^c, 2654435761 );
      b = Math.imul( b^c, 1597334677 );
    }
    a = Math.imul( a^( a>>>16 ), 2246822507 )^Math.imul( b^( b>>>13 ), 3266489909 );
    b = Math.imul( b^( b>>>16 ), 2246822507 )^Math.imul( a^( a>>>13 ), 3266489909 );
    return ( 4294967296*( 2097151&b )+( a>>>0 ) ).toString( 36 );
  }

  /** area: localStorage, or something like it. page: address of the page,
      top: name of the top module */
  function Keep( area, page, top ) {
    this.area = area;
    this.top = top;
    this.page = hash( page+'|'+top );
    this.text = '';   // the last record, without its time
    this.when = 0;
    this.bad = '';    // why nothing can be saved: 'none', 'full'
    try {
      area.setItem( 'rtlsch:test', '1' );
      area.removeItem( 'rtlsch:test' );
    } catch( err ) {
      this.bad = 'none';
    }
  }

  var P = Keep.prototype;

  P.read = function ( key ) {
    var rec = null;
    if( this.bad==='none' ) {
      return null;
    }
    try {
      rec = JSON.parse( this.area.getItem( key )||'null' );
    } catch( err ) {
      return null;
    }
    return rec&&rec.fmt===FMT&&rec.state ? rec : null;
  };

  /** Names of all entries that begin with a text. */
  P.keys = function ( start ) {
    var out = [];
    var i;
    var k;
    if( this.bad==='none' ) {
      return out;
    }
    for( i=0; i<this.area.length; i++ ) {
      k = this.area.key( i );
      if( k&&k.slice( 0, start.length )===start ) {
        out.push( k );
      }
    }
    return out;
  };

  /** Write an entry. When there is no room, last views of other pages go, the
      oldest first. Views with a name are never removed. */
  P.write = function ( key, text ) {
    var self = this;
    var old;
    if( this.bad==='none' ) {
      return false;
    }
    function go() {
      try {
        self.area.setItem( key, text );
        return true;
      } catch( err ) {
        return false;
      }
    }
    if( go() ) {
      this.bad = '';
      return true;
    }
    old = this.others();
    while( old.length ) {
      this.area.removeItem( old.shift() );
      if( go() ) {
        this.bad = '';
        return true;
      }
    }
    this.bad = 'full';
    return false;
  };

  /** Last views of other pages, the oldest first. */
  P.others = function () {
    var self = this;
    return this.keys( LAST ).filter( function ( k ) { return k!==LAST+self.page; } ).map( function ( k ) {
      var rec = self.read( k );
      return { k: k, at: rec ? rec.at||0 : 0 };
    } ).sort( function ( a, b ) { return a.at-b.at; } ).map( function ( q ) { return q.k; } );
  };

  // ---- the last view ----
  P.last = function () {
    return this.read( LAST+this.page );
  };

  P.isOff = function () {
    var on = true;
    try {
      on = this.area.getItem( OFF+this.page )===null;
    } catch( err ) {
      on = false;
    }
    return !on;
  };

  /** Switch the saving of the last view on or off. */
  P.turn = function ( on ) {
    if( this.bad==='none' ) {
      return;
    }
    if( on ) {
      this.area.removeItem( OFF+this.page );
    } else {
      this.write( OFF+this.page, '1' );
      this.area.removeItem( LAST+this.page );
    }
    this.text = '';
  };

  /** Remember the present view. A record that says nothing new is not written. */
  P.put = function ( rec, now ) {
    var text = JSON.stringify( rec );
    var first = !this.text;
    var old;
    if( this.isOff()||text===this.text ) {
      return !this.bad;
    }
    if( !this.write( LAST+this.page, JSON.stringify( Object.assign( {}, rec, { at: now } ) ) ) ) {
      return false;
    }
    this.text = text;
    this.when = now;
    if( first ) {
      old = this.others();
      old.slice( 0, Math.max( 0, old.length-PAGES ) ).forEach( function ( k ) { this.area.removeItem( k ); }, this );
    }
    return true;
  };

  // ---- views with a name ----
  P.list = function () {
    var self = this;
    return this.keys( NAMED+this.top+':' ).map( function ( k ) {
      var rec = self.read( k );
      return rec ? { id: k, name: rec.name||'', at: rec.at||0 } : null;
    } ).filter( Boolean ).sort( function ( a, b ) { return b.at-a.at; } );
  };

  /** Save a view under a name. One with the same name is replaced. */
  P.save = function ( name, rec, now ) {
    var same = this.list().filter( function ( q ) { return q.name===name; } )[0];
    var start = NAMED+this.top+':';
    var n = this.keys( start ).reduce( function ( most, k ) { return Math.max( most, Number( k.slice( start.length ) )||0 ); }, 0 );
    return this.write( same ? same.id : start+( n+1 ), JSON.stringify( Object.assign( {}, rec, { name: name, at: now } ) ) );
  };

  P.load = function ( id ) {
    return this.read( id );
  };

  P.remove = function ( id ) {
    if( this.bad!=='none' ) {
      this.area.removeItem( id );
    }
  };

  // ---- records ----
  /** UPF and SDC that were opened in the page, unless they are very long. */
  function late( D ) {
    var out = D.flow&&D.flow.late ? { stages: D.flow.late } : {};
    ['upf', 'sdc'].forEach( function ( k ) {
      if( D.late&&D.late[k] ) {
        out[k] = D[k];
      }
    } );
    return Object.keys( out ).length&&JSON.stringify( out ).length<=TEXTS ? out : null;
  }

  function record( D, state, ui ) {
    var rec = { fmt: FMT, top: D.tops[0][0], base: hash( JSON.stringify( D.view||null ) ), sig: D.meta&&D.meta.sig||'', state: state, ui: ui };
    var more = late( D );
    if( more ) {
      rec.late = more;
    }
    return rec;
  }

  /** May the last view of a page replace the one it was made with? Not when
      the page has been made again with another one. */
  function fits( D, rec ) {
    return !!rec&&rec.base===hash( JSON.stringify( D.view||null ) );
  }

  /** '12/25 18:32', with the year when it is another one */
  function when( ms, now ) {
    var d = new Date( ms );
    function two( n ) {
      return ( n<10 ? '0' : '' )+n;
    }
    return ( d.getFullYear()===new Date( now ).getFullYear() ? '' : d.getFullYear()+'/' )+two( d.getMonth()+1 )+'/'+two( d.getDate() )+' '+two( d.getHours() )+':'+two( d.getMinutes() );
  }

  // ---- the window below the button ----
  /** o: { now, name: last used one, sure: view that is about to be removed,
      page: may the page itself be saved? } */
  function box( keep, o ) {
    var esc = RC.esc;
    var list = keep.list();
    var off = keep.isOff();
    var said = off ? '自動では保存していません。' : ( keep.when ? '最後の保存 '+when( keep.when, o.now )+' (このブラウザの中)' : 'まだ保存していません。' );
    var bad = {
      none: 'このブラウザの設定では、ページの中に保存できません。下の「ファイルに保存」を使ってください。'
     ,full: 'ブラウザの保存場所がいっぱいです。使わない状態を削除するか、「ファイルに保存」を使ってください。'
    }[keep.bad];
    return '<h3>表示の状態</h3>'
     +'<p>開いた階層、表示 / 非表示、まとめ、色、並び、制御パネル、位置と倍率を保存します。</p>'
     +( bad ? '<p class="bad">'+bad+'</p>' : '' )
     +( keep.bad==='none' ? '' : '<label class="ck"><input type="checkbox" data-kp="auto"'+( off ? '' : ' checked' )+'><span>自動で保存し、次に開いたときに続きから始める<small>'+said+'</small></span></label>'
       +'<h3>名前を付けて保存</h3>'
       +'<div class="own"><input id="kname" type="text" maxlength="60" placeholder="例: 電源の確認" aria-label="状態の名前" value="'+esc( o.name||'' )+'"><button data-kp="save">保存</button></div>'
       +( list.length ? '<div class="vws">'+list.map( function ( q ) {
         return '<div class="vw"><button data-kp="open" data-id="'+esc( q.id )+'" title="この状態を開く">'+esc( q.name )+'<small>'+when( q.at, o.now )+'</small></button><button data-kp="del" data-id="'+esc( q.id )+'"'+( o.sure===q.id ? ' class="sure">削除する' : ' aria-label="'+esc( q.name )+' を削除">×' )+'</button></div>';
       } ).join( '' )+'</div>' : '<p class="note">保存した状態がここに並びます。同じ名前で保存すると上書きします。</p>' ) )
     +'<h3>ファイル</h3>'
     +'<div class="own"><button data-kp="file">ファイルに保存</button><button data-kp="load">ファイルを開く</button>'+( o.page ? '<button data-kp="page" title="開くといつもこの状態から始まる HTML を作る">この状態の HTML を保存</button>' : '' )+'</div>'
     +'<div class="own now"><button data-kp="reset">最初の表示に戻す</button></div>';
  }

  return { Keep: Keep, FMT: FMT, hash: hash, record: record, fits: fits, late: late, when: when, box: box };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RV;
}
