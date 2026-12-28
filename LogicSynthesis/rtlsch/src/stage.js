/* rtlsch stage : stages and modes of a design flow, and what the synthesis
   makes of the modules.
   apply()  puts UPF, SDC and RTL of the chosen stage into the design
   role()   what becomes of a block
   bar()    stages and modes below the tool bar
   pane()   tab: files of all stages, differences between them, modules
   bar() and pane() return HTML. No DOM access. */
var RH = ( function () {
  'use strict';

  var esc = RC.esc;
  var NONE = '-';      // S.stage: the RTL alone, without any stage
  var MOST = 200;      // rows of one list
  var WALK = 50000;    // instances that are looked at
  var LARGE = 2048;    // bits of an array that asks for an SRAM
  var FEW = 4;         // cells of different kinds that a wrapper may hold

  var KIND = {
    cell: { tag: 'CELL', n: '標準セル', t: '標準セルに置き換えるラッパー' }
   ,macro: { tag: 'MACRO', n: 'ハードマクロ', t: '合成しないで、できあがったものを置く (SRAM など)' }
   ,out: { tag: '対象外', n: '合成の対象外', t: '論理合成には入れない' }
   ,box: { tag: 'BBOX', n: '別に合成するブロック', t: '中身を読まずに、箱として扱う' }
   ,keep: { tag: 'KEEP', n: '構造を残す', t: '最適化で変えない' }
  };
  var ORDER = ['cell', 'macro', 'out', 'box', 'keep'];
  var BOX = /black_?box|box_type/i;  // attributes of the RTL; the others keep the structure

  function has( o, k ) {
    return Object.prototype.hasOwnProperty.call( o, k );
  }

  function uniq( v, i, a ) {
    return a.indexOf( v )===i;
  }

  // ------------------------------------------------------------------------
  // the chosen stage
  // ------------------------------------------------------------------------
  /** The stage that a view shows, null for the RTL alone. */
  function stageOf( D, S ) {
    var F = D.flow;
    if( !F||S.stage===NONE ) {
      return null;
    }
    return F.stages.filter( function ( t ) { return t.id===S.stage; } )[0]||F.stages[0]||null;
  }

  function modeOf( D, S ) {
    var t = stageOf( D, S );
    return t ? t.modes.filter( function ( m ) { return m.id===S.mode; } )[0]||t.modes[0] : null;
  }

  /** Files of a set, as the readers of UPF and SDC want them. */
  function filesOf( F, n ) {
    F.made = F.made||{};
    if( n<0 ) {
      return null;
    }
    F.made[n] = F.made[n]||F.sets[n].map( function ( q ) { return Object.assign( {}, F.texts[q[0]], q[1] ? { by: 1 } : {} ); } );
    return F.made[n];
  }

  /** Name of the place that a view shows. UPF holds for all modes of a stage. */
  function spotOf( D, S, k ) {
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    return k+'|'+( t ? t.id : NONE )+'|'+( m&&k==='sdc' ? m.id : '' );
  }

  /** Put what the chosen stage reads into the design. Returns a text that
      changes when something else is to be read. */
  function apply( D, S ) {
    var F = D.flow;
    var t;
    var m;
    var upf;
    var sdc;
    if( !F ) {
      return '';
    }
    t = stageOf( D, S );
    m = modeOf( D, S );
    upf = ( F.late||{} )[spotOf( D, S, 'upf' )];
    sdc = ( F.late||{} )[spotOf( D, S, 'sdc' )];
    F.base = F.base||{ upf: D.upf, sdc: D.sdc, top: D.tops[0][1] };
    D.upf = upf ? upf.files : ( t ? filesOf( F, t.upf ) : F.base.upf );
    D.sdc = sdc ? sdc.files : ( m ? filesOf( F, m.sdc ) : F.base.sdc );
    if( !D.uvm ) {
      D.tops[0][1] = S['var']&&t&&t.rtl ? t.rtl.top : F.base.top;
    }
    return [
      upf ? spotOf( D, S, 'upf' )+'#'+upf.n : ( t ? t.upf : NONE )
     ,sdc ? spotOf( D, S, 'sdc' )+'#'+sdc.n : ( m ? m.sdc : NONE )
     ,D.uvm ? '' : D.tops[0][1]
     ,t&&t.rtl ? t.rtl.top : ''
    ].join( ' ' );
  }

  /** Model of the RTL that the stage reads, for names that the RTL in the
      figure does not have. null when both are the same. */
  function twin( D, S, M ) {
    var t = stageOf( D, S );
    var same = !t||!t.rtl||!!D.uvm||t.rtl.top===D.tops[0][1];
    return same ? null : Object.assign( Object.create( M ), { D: Object.assign( {}, D, { tops: [[D.tops[0][0], t.rtl.top]] } ) } );
  }

  /** The parts of a design that this module has changed, as they were before,
      for a page that is saved. Files that were opened in the page stay. */
  function plain( D ) {
    var F = D.flow;
    var flow = {};
    if( !F||!F.base ) {
      return {};
    }
    ['from', 'stages', 'texts', 'sets', 'rules', 'lib', 'miss', 'late'].forEach( function ( k ) { flow[k] = F[k]; } );
    return {
      flow: flow, upf: F.base.upf, sdc: F.base.sdc
     ,tops: D.uvm ? D.tops : [[D.tops[0][0], F.base.top]].concat( D.tops.slice( 1 ) )
    };
  }

  /** Files that were opened in the page belong to the stage on display, SDC to
      its mode. n: how often they were opened */
  function drop( D, S, k, files ) {
    var F = D.flow;
    var key = spotOf( D, S, k );
    F.late = F.late||{};
    F.late[key] = { n: ( F.late[key] ? F.late[key].n : 0 )+1, files: files };
  }

  // ------------------------------------------------------------------------
  // what becomes of the modules
  // ------------------------------------------------------------------------
  /** Is there nothing to say about the modules? So it is without a definition
      file, and when the RTL alone is shown instead of a stage. */
  function mute( D, S ) {
    var F = D.flow;
    return !F||( F.stages.length>0&&!stageOf( D, S ) );
  }

  /** Blocks in front of the design: a testbench is no part of it. */
  function front( D ) {
    return D.uvm ? [D.tops[0][0]].concat( D.uvm.dut ) : [D.tops[0][0]];
  }

  /** Module at the end of a path below a top, null when it is not there. */
  function walkTo( D, top, names ) {
    return names.reduce( function ( mid, name ) {
      var hit = mid===null ? null : D.mods[mid].insts.filter( function ( i ) { return i.n===name; } )[0];
      return hit ? hit.m : null;
    }, top );
  }

  function globs( F, name ) {
    F.like = F.like||{};
    F.like[name] = F.like[name]||RT.glob( name );
    return F.like[name];
  }

  /** Does a name of the definition mean this block? A name with a / is a path
      below the top: u_a/u_b, and /u_a for a block right below it. */
  function meant( F, name, mod, rel ) {
    var path = name.indexOf( '/' )>=0;
    return globs( F, path ? name.replace( /^\//, '' ) : name ).test( path ? rel : mod );
  }

  /** The rules that hold in a stage */
  function rulesOf( D, t ) {
    return ( D.flow.rules||[] ).filter( function ( r ) { return !r.st||( !!t&&r.st.indexOf( t.id )>=0 ); } );
  }

  /** cell or macro, for a module that is one itself: the library has it, or it
      has no source and the definition names it. '' for all others. */
  function leaf( D, t, mod ) {
    var F = D.flow;
    var rule = mod.unk ? rulesOf( D, t ).filter( function ( r ) {
      return r.k!=='keep'&&r.n.some( function ( n ) { return n.indexOf( '/' )<0&&meant( F, n, mod.name, '' ); } );
    } ).pop() : null;
    if( rule ) {
      return rule.k==='cell'||rule.k==='macro' ? rule.k : '';
    }
    return F.lib&&has( F.lib, mod.name ) ? F.lib[mod.name] : '';
  }

  /** What a module holds that is only a wrapper of cells: { k: cell or macro,
      to: names and numbers of the cells }. null when it has logic of its own,
      or many cells of different kinds, as a netlist has. */
  function wrapped( D, t, mid ) {
    var mod = D.mods[mid];
    var count = {};
    var bare = mod.insts.length>0&&!mod.regs.length&&!mod.comb.length;
    var kinds = bare ? mod.insts.map( function ( i ) { return leaf( D, t, D.mods[i.m] ); } ) : [''];
    var names;
    if( kinds.indexOf( '' )>=0 ) {
      return null;
    }
    mod.insts.forEach( function ( i ) { count[D.mods[i.m].name] = ( count[D.mods[i.m].name]||0 )+1; } );
    names = Object.keys( count );
    return mod.insts.length<=FEW||names.length===1 ? {
      k: kinds.indexOf( 'macro' )>=0 ? 'macro' : 'cell'
     ,to: names.map( function ( n ) { return n+( count[n]>1 ? ' ×'+count[n] : '' ); } ).join( ', ' )
    } : null;
  }

  /** What becomes of a block: { k: kind, to: library cell, note, at, why } or
      null. why: 'lib' the library knows it, 'gone' the RTL of the stage lacks
      it, 'up' it lies in a block that is left out, 'attr' attributes tell it */
  function role( D, S, path, mid ) {
    var F = D.flow;
    var skip = front( D );
    var t = stageOf( D, S );
    var key;
    if( mute( D, S ) ) {
      return null;
    }
    if( path.length<=skip.length||skip.some( function ( n, i ) { return path[i]!==n; } ) ) {
      return null;
    }
    F.memo = F.memo||{};
    key = ( t ? t.id : '' )+'|'+path.join( '/' )+'|'+mid;
    if( !has( F.memo, key ) ) {
      F.memo[key] = find( D, S, t, path, path.slice( skip.length ), mid );
    }
    return F.memo[key];
  }

  function find( D, S, t, path, rel, mid ) {
    var F = D.flow;
    var mod = D.mods[mid];
    var name = rel.join( '/' );
    var above = rel.length>1 ? walkTo( D, D.tops[0][1], path.slice( 1, -1 ) ) : walkTo( D, D.tops[0][1], front( D ).slice( 1 ) );
    var inst = above===null ? null : D.mods[above].insts.filter( function ( i ) { return i.n===rel[rel.length-1]; } )[0];
    var marks = ( mod.attr||[] ).concat( inst&&inst.attr||[] );
    var changed = !!t&&!!t.rtl&&!D.uvm;
    var up;
    var mine;
    var twin;
    var cells;
    var hard;
    var hits = rulesOf( D, t ).filter( function ( r ) {
      return r.n.some( function ( n ) { return meant( F, n, mod.name, name ); } );
    } );
    // a kind counts more than the wish to keep the structure, a later line more than an earlier one
    mine = hits.filter( function ( r ) { return r.k!=='keep'; } ).pop()||hits.pop();
    if( mine ) {
      return { k: mine.k, to: mine.to||'', note: mine.note||'', at: mine.at, why: '' };
    }
    if( F.lib&&has( F.lib, mod.name ) ) {
      return { k: F.lib[mod.name], to: '', note: '', at: '', why: 'lib' };
    }
    if( rel.length>1&&above!==null ) {
      up = role( D, S, path.slice( 0, -1 ), above );
      if( up&&up.k!=='keep' ) {
        return up.k==='out' ? { k: 'out', to: '', note: '', at: '', why: 'up' } : null;
      }
    }
    twin = changed ? walkTo( D, t.rtl.top, rel ) : mid;
    if( twin===null ) {
      return { k: 'out', to: '', note: '', at: '', why: 'gone' };
    }
    cells = wrapped( D, t, twin );
    if( cells ) {
      return { k: cells.k, to: cells.to, note: '', at: '', why: 'lib' };
    }
    if( marks.length ) {
      hard = marks.some( function ( n ) { return BOX.test( n ); } );
      return { k: hard ? 'box' : 'keep', to: '', note: '(* '+marks.join( ', ' )+' *)', at: '', why: 'attr' };
    }
    return null;
  }

  /** The question that the model of the figure asks for every block */
  function roles( D ) {
    return D.flow ? function ( S, path, mid ) {
      var r = role( D, S, path, mid );
      return r ? Object.assign( { tag: KIND[r.k].tag }, r ) : null;
    } : null;
  }

  function why( D, S, r ) {
    var t = stageOf( D, S );
    if( r.why==='lib' ) {
      return r.to ? '中身がセルだけなので、そのラッパーと判断' : 'ライブラリのセルから判断';
    }
    if( r.why==='gone' ) {
      return ( t&&t.defs ? t.defs.join( ' ' )+' の定義か translate_off で' : 'この段階では' )+'、RTL から無くなる';
    }
    if( r.why==='attr' ) {
      return 'RTL の属性から判断';
    }
    return r.why==='up' ? '上のブロックが対象外' : ( r.at ? '定義 '+r.at : '' );
  }

  /** All blocks of the design with what becomes of them: { list: { kind: [{
      mod, r, paths }] }, ff: bits of flip-flops, { own, in macro, .. }, large:
      arrays that nobody makes a macro of, bare: modules without source } */
  function survey( D, S ) {
    var t = stageOf( D, S );
    var F = D.flow;
    var key = ( t ? t.id : '' )+'|'+D.tops[0][1];
    var out;
    var skip = front( D );
    var start = walkTo( D, D.tops[0][1], skip.slice( 1 ) );
    var count = 0;
    var groups = {};
    F.seen = F.seen||{};
    if( has( F.seen, key ) ) {
      return F.seen[key];
    }
    out = { list: {}, ff: { own: 0, macro: 0, out: 0 }, large: [], bare: [], cut: false };
    ( function walk( path, mid, within ) {
      var mod = D.mods[mid];
      var r = path.length>skip.length ? role( D, S, path, mid ) : null;
      var k = r&&r.k!=='keep' ? r.k : within;
      var bare = mod.unk&&!k&&!r;
      var id;
      var one;
      count += 1;
      if( count>WALK ) {
        out.cut = true;
        return;
      }
      if( r&&!within ) {
        id = r.k+'|'+mod.name+'|'+r.to+'|'+r.why+'|'+r.at;
        if( !has( groups, id ) ) {
          groups[id] = { mod: mod.name, r: r, paths: [] };
          ( out.list[r.k] = out.list[r.k]||[] ).push( groups[id] );
        }
        groups[id].paths.push( path );
      }
      mod.regs.forEach( function ( q ) {
        out.ff[k==='out' ? 'out' : ( k&&k!=='keep' ? 'macro' : 'own' )] += q.w;
        if( !k&&q.w>=LARGE ) {
          one = out.large.filter( function ( v ) { return v.mod===mod.name&&v.n===q.n; } )[0];
          if( one ) {
            one.paths.push( path );
          } else {
            out.large.push( { mod: mod.name, n: q.n, w: q.w, paths: [path] } );
          }
        }
      } );
      if( bare ) {
        out.bare.push( { mod: mod.name, path: path } );
      }
      mod.insts.forEach( function ( i ) { walk( path.concat( [i.n] ), i.m, k ); } );
    }( skip, start===null ? D.tops[0][1] : start, '' ) );
    F.seen[key] = out;
    return out;
  }

  /** What a stage usually reads, by its kind, and does not find in its files.
      read( kind, set ): what the reader makes of a set of files */
  function needs( D, S, read ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var T = read( 'sdc', m.sdc );
    var P = read( 'upf', t.upf );
    var out = [];
    var early = ['syn', 'dft', 'pre'].indexOf( t.kind )>=0;
    var laid = ['pre', 'post', 'pnr', 'sta'].indexOf( t.kind )>=0;
    var open;
    var ideal;
    var bare;
    function has_( X, re ) {
      return !!X&&X.stmts.some( function ( st ) { return re.test( st.n ); } );
    }
    function some( fn ) {
      return F.stages.some( function ( q ) { return q!==t&&fn( q ); } );
    }
    if( t.kind==='sim' ) {
      return out;
    }
    open = t.modes.length>1&&!!T&&!has_( T, /^set_case_analysis$/ );
    ideal = t.kind==='sta'&&!!T&&!has_( T, /^set_propagated_clock$/ );
    bare = laid&&has_( P, /^create_power_domain$/ )&&!has_( P, /^(create_supply_net|create_supply_port|connect_supply_net|connect_supply_set)$/ );
    if( !T&&some( function ( q ) { return q.modes.some( function ( n ) { return n.sdc>=0; } ); } ) ) {
      out.push( ['SDC がありません', 'ほかの段階では SDC を読みます', []] );
    }
    if( !P&&some( function ( q ) { return q.upf>=0; } ) ) {
      out.push( ['UPF がありません', 'ほかの段階では UPF を読みます', []] );
    }
    if( T&&!has_( T, /^create_clock$/ ) ) {
      out.push( ['クロックの定義がありません (create_clock)', 'このモードで読む SDC の、どれにも書かれていません', []] );
    }
    if( open ) {
      out.push( ['モードを決める固定値がありません (set_case_analysis)', 'ほかのモードの経路も、このモードで確認してしまいます', []] );
    }
    if( early&&has_( T, /^set_propagated_clock$/ ) ) {
      out.push( ['クロックツリーができる前に set_propagated_clock があります', 'CTS の前は理想クロックとし、遅延とスキューは見込みの値で与えます', []] );
    }
    if( ideal ) {
      out.push( ['set_propagated_clock がありません', 'ツールの操作で切り替えないかぎり、理想クロックのまま確認します', []] );
    }
    if( bare ) {
      out.push( ['UPF に電源の端子とネットがありません', 'P&R からは、電源ドメインにどの電源をつなぐかまで書いた UPF を読みます', []] );
    }
    return out;
  }

  /** Things to look at: [headline, explanation, paths of blocks]. Those of
      needs() come with read only, behind the others. */
  function checks( D, S, read ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var key = '?'+spotOf( D, S, 'sdc' )+'|'+D.tops[0][1];
    if( mute( D, S ) ) {
      return [];
    }
    F.seen = F.seen||{};
    F.seen[key] = F.seen[key]||mistakes( D, S );
    return t&&read ? F.seen[key].concat( needs( D, S, read ) ) : F.seen[key];
  }

  /** Files, names and modules that do not fit together */
  function mistakes( D, S ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var out = [];
    var all = survey( D, S );
    var wrong = !!t&&!!t.rtl&&t.rtl.err>0;
    var skip = front( D ).length;
    function isModule( n ) {
      return Object.keys( D.mods ).some( function ( k ) { return meant( F, n, D.mods[k].name, '' ); } );
    }
    /** Has this rule found an instance at the path n? */
    function isPath( n, r ) {
      return ORDER.some( function ( k ) {
        return ( all.list[k]||[] ).some( function ( g ) {
          return g.r.at===r.at&&g.paths.some( function ( p ) {
            return meant( F, n, g.mod, p.slice( skip ).join( '/' ) );
          } );
        } );
      } );
    }
    ( F.miss||[] ).forEach( function ( q ) {
      var inStage = !t||!q[0]||q[0]===t.id;
      var inMode = !m||!q[1]||q[1]===m.id;
      if( inStage&&inMode ) {
        out.push( ['ファイルが見つかりません: '+q[2], '定義ファイルに書かれていますが、読めませんでした', []] );
      }
    } );
    rulesOf( D, t ).forEach( function ( r ) {
      r.n.forEach( function ( n ) {
        if( !( n.indexOf( '/' )<0 ? isModule( n ) : isPath( n, r ) ) ) {
          out.push( ['設計に無い名前: '+n, KIND[r.k].n+'の指定'+( r.at ? ' ('+r.at+')' : '' )+'に当てはまるモジュールがありません', []] );
        }
      } );
    } );
    if( wrong ) {
      out.push( [( t.defs||[] ).join( ' ' )+' を定義した RTL に解析エラー '+t.rtl.err+' 件', '定義しないときの RTL とは別に数えています', []] );
    }
    if( t&&t.kind==='sim' ) {
      // arrays and models are as they should be there
      return out;
    }
    all.large.slice( 0, 20 ).forEach( function ( q ) {
      out.push( [
        '大きな配列が FF になります: '+q.mod+' の '+q.n+' ('+q.w.toLocaleString()+' bit)'
       ,'SRAM にするなら、macro に加えてください', q.paths
      ] );
    } );
    all.bare.map( function ( q ) { return q.mod; } ).filter( uniq ).slice( 0, 20 ).forEach( function ( n ) {
      var where = all.bare.filter( function ( q ) { return q.mod===n; } ).map( function ( q ) { return q.path; } );
      out.push( ['ソースの無いモジュール: '+n, 'macro、stdcell、blackbox のどれにも入っていません', where] );
    } );
    return out;
  }

  // ------------------------------------------------------------------------
  // differences between two stages
  // ------------------------------------------------------------------------
  function raw( T, st ) {
    var f = T.files[st.f];
    return f ? f.t.split( '\n' ).slice( st.a-1, st.b ).join( ' ' ).replace( /\\\s/g, ' ' ).replace( /\s+/g, ' ' ).replace( /\s*;?\s*#.*$/, '' ).trim() : st.n;
  }

  /** Statements of B that A lacks, those that are gone, and those with another
      value: [{ t: 'add' | 'mod' | 'del', st: of B, was: of A }] */
  function compare( A, B ) {
    var old = list( A );
    var news = list( B );
    var out = [];
    function list( T ) {
      return T ? T.stmts.filter( function ( st ) { return !/^(source|read_sdc|load_upf|load_upf_protected|read_upf|upf_version|set_units)$/.test( st.n ); } ) : [];
    }
    function says( T, st ) {
      return st.idle||!st.say ? raw( T, st ) : st.say;
    }
    function refs( st ) {
      return st.refs.slice().sort().join( ',' );
    }
    /** Take away the statements that agree in the text of sign. */
    function match( sign, found ) {
      var at = {};
      old.forEach( function ( st ) {
        var k = st.n+'|'+sign( A, st );
        ( at[k] = at[k]||[] ).push( st );
      } );
      news = news.filter( function ( st ) {
        var same = at[st.n+'|'+sign( B, st )];
        var was = same ? same.shift() : null;
        if( was ) {
          old.splice( old.indexOf( was ), 1 );
          found( st, was );
        }
        return !was;
      } );
    }
    match( function ( T, st ) { return says( T, st )+'|'+refs( st ); }, function () {} );
    // the same text can name more objects in another stage
    match( function ( T, st ) { return says( T, st )+'|'+raw( T, st ); }, function () {} );
    // another number, the rest is the same
    match( function ( T, st ) {
      return says( T, st ).replace( /-?\d[\d.]*/g, '#' ).replace( /\([^()]*\)/g, '' )+'|'+refs( st );
    }, function ( st, was ) {
      out.push( { t: 'mod', st: st, was: was } );
    } );
    news.forEach( function ( st ) { out.push( { t: 'add', st: st, was: null } ); } );
    out.sort( function ( a, b ) { return a.st.id-b.st.id; } );
    return out.concat( old.map( function ( st ) { return { t: 'del', st: null, was: st }; } ) );
  }

  /** The stage and mode to compare with: [stage, mode], null for none */
  function other( D, S ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var want = String( S.vs||'' ).split( '|' );
    var base = F.stages.filter( function ( q ) { return q.id===want[0]; } )[0];
    var i;
    if( !t||S.vs===NONE ) {
      return null;
    }
    if( base ) {
      return [base, base.modes.filter( function ( q ) { return q.id===want[1]; } )[0]||base.modes[0]];
    }
    i = F.stages.indexOf( t );
    if( i<1 ) {
      return null;
    }
    base = F.stages[i-1];
    return [base, base.modes.filter( function ( q ) { return q.id===m.id; } )[0]||base.modes[0]];
  }

  // ------------------------------------------------------------------------
  // texts of the page
  // ------------------------------------------------------------------------
  function full( t, m ) {
    return t.n+( m&&m.n ? ' / '+m.n : '' );
  }

  /** An element with its attributes. Those that are false are left out. */
  function el( name, attrs, html ) {
    var at = Object.keys( attrs||{} ).filter( function ( k ) {
      return attrs[k]!==false;
    } ).map( function ( k ) {
      return ' '+k+( attrs[k]===true ? '' : '="'+esc( attrs[k] )+'"' );
    } );
    return '<'+name+at.join( '' )+'>'+html+'</'+name+'>';
  }

  /** A line of explanation; parts that are empty are left out */
  function note( parts ) {
    return el( 'p', { 'class': 'note' }, parts.filter( Boolean ).map( esc ).join( '<br>' ) );
  }

  function row( cells ) {
    return '<tr>'+cells.join( '' )+'</tr>';
  }

  function table( name, rows ) {
    return el( 'div', { 'class': 'tw' }, el( 'table', { 'class': name||false }, rows.join( '' ) ) );
  }

  function option( value, text, on ) {
    return el( 'option', { value: value, selected: on }, esc( text ) );
  }

  function number( n ) {
    return n.toLocaleString()+' bit';
  }

  /** An entry of a list. attrs: what a click on it does, null for nothing */
  function entry( attrs, name, html ) {
    return el( attrs ? 'button' : 'div', Object.assign( { 'class': name }, attrs ), el( 'span', {}, html ) );
  }

  function small( parts ) {
    return el( 'small', {}, parts.filter( Boolean ).join( '<br>' ) );
  }

  function cut( list, fn ) {
    var more = list.length>MOST ? note( ['ほか '+( list.length-MOST )+' 件'] ) : '';
    return list.slice( 0, MOST ).map( fn ).join( '' )+more;
  }

  /** The bar below the tool bar */
  function bar( D, S ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var defs = t&&t.defs ? t.defs.join( ' ' ) : '';
    var h = '';
    function group( html ) {
      return el( 'div', { 'class': 'og' }, html );
    }
    function box( op, text, tip ) {
      var on = S[op] ? ' checked' : '';
      return el( 'label', { 'class': 'ck', title: tip }, '<input type="checkbox" data-op="'+op+'"'+on+'>'+esc( text ) );
    }
    function button( q ) {
      var tip = q.n+( q.tool ? ' ('+q.tool+')' : '' );
      return el( 'button', {
        'data-sg': q.id
       ,'aria-pressed': String( q.id===( t ? t.id : NONE ) )
       ,title: q.id===NONE ? '段階を選ばず、RTL だけを見る' : tip
      }, esc( q.n ) );
    }
    if( !F ) {
      return '';
    }
    if( F.stages.length ) {
      h += group( '<b>段階</b>'+el( 'span', { 'class': 'seg' }, [{ id: NONE, n: 'RTL' }].concat( F.stages ).map( button ).join( '' ) ) );
    }
    if( t&&t.modes.length>1 ) {
      h += group( '<label for="omode">モード</label>'+el( 'select', { id: 'omode', 'data-op': 'mode' }, t.modes.map( function ( q ) {
        return option( q.id, q.n, q===m );
      } ).join( '' ) ) );
    }
    if( t||!F.stages.length ) {
      h += group(
        box( 'syn', 'モジュールの扱い', '標準セル、マクロ、合成の対象外を図に示す' )
        +( t&&t.rtl ? box( 'var', defs+' の RTL', 'この段階で読む RTL に切り替える (定義: '+defs+')' ) : '' )
      );
    }
    return h;
  }

  /** What the details of a block say about the synthesis */
  function brief( D, S, n ) {
    var r = n.path ? role( D, S, n.path, n.mid ) : null;
    var what;
    if( !r ) {
      return '';
    }
    what = el( 'span', { 'class': 'fit' }, KIND[r.k].tag )+' '+esc( KIND[r.k].n );
    return '<h3>論理合成での扱い</h3>'
      +el( 'p', {}, what+( r.to ? ' → '+el( 'code', {}, esc( r.to ) ) : '' ) )
      +note( [r.note, KIND[r.k].t, why( D, S, r )] );
  }

  /** Which stage reads which file: one row per file */
  function matrix( D, S ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var names = RT.tails( F.texts.map( function ( q ) { return q.n; } ) );
    var rows = [];
    /** Do these sets have a file? all of them, some, or none */
    function mark( sets, i ) {
      function has_( n, own ) {
        return n>=0&&F.sets[n].some( function ( q ) { return q[0]===i&&!( own&&q[1] ); } );
      }
      var hits = sets.filter( function ( n ) { return has_( n, false ); } );
      if( !hits.length ) {
        return '';
      }
      if( hits.length<sets.length ) {
        return hits.length+'/'+sets.length;
      }
      return hits.some( function ( n ) { return has_( n, true ); } ) ? '●' : '○';
    }
    ['sdc', 'upf'].forEach( function ( k ) {
      F.texts.forEach( function ( q, i ) {
        var marks = F.stages.map( function ( s ) {
          return mark( k==='upf' ? [s.upf] : s.modes.map( function ( m ) { return m.sdc; } ), i );
        } );
        var name = el( 'button', { 'class': 'lk', 'data-fx': k+':'+i, title: q.n }, esc( names[i] ) );
        if( marks.some( Boolean ) ) {
          rows.push( row( [el( 'td', {}, name )].concat( marks.map( function ( c, j ) {
            return el( 'td', { 'class': 'v'+( F.stages[j]===t ? ' cur' : '' ) }, c );
          } ) ) ) );
        }
      } );
    } );
    rows.unshift( row( ['<th>ファイル</th>'].concat( F.stages.map( function ( s ) {
      return el( 'th', { 'class': s===t ? 'cur' : false }, esc( s.n ) );
    } ) ) ) );
    return table( 'mx', rows )+note( ['● 読む、○ ほかのファイルから読まれる、1/3 は 3 つのうち 1 つのモードだけで読む。名前を押すと記述を開きます。'] );
  }

  /** Differences from another stage. read( kind, number of a set ) */
  function changes( D, S, read ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var from = other( D, S )||[null, null];
    var list = [option( NONE, '比べない', false )];
    var h;
    F.stages.forEach( function ( q ) {
      q.modes.forEach( function ( n ) {
        if( q!==t||n!==m ) {
          list.push( option( q.id+'|'+n.id, full( q, n ), from[0]===q&&from[1]===n ) );
        }
      } );
    } );
    h = el( 'div', { 'class': 'f' }, el( 'select', { 'data-op': 'vs', 'aria-label': '比べる相手' }, list.join( '' ) ) );
    if( !from[0] ) {
      return h+note( ['相手を選ぶと、増えた記述、値が変わった記述、無くなった記述を示します。'] );
    }
    return h+changed( 'sdc', from[1].sdc, m.sdc, read )+changed( 'upf', from[0].upf, t.upf, read );
  }

  /** Differences between two sets of files. k: 'upf' or 'sdc' */
  function changed( k, a, b, read ) {
    var A = read( k, a );
    var B = read( k, b );
    var list = a===b ? [] : compare( A, B );
    var n = { add: 0, mod: 0, del: 0 };
    var sum;
    list.forEach( function ( q ) { n[q.t] += 1; } );
    sum = list.length ? '追加 '+n.add+' / 変更 '+n.mod+' / 無くなる '+n.del : '違いはありません';
    return el( 'h4', {}, k.toUpperCase()+' '+small( [sum] ) )+cut( list, function ( q ) {
      var T = q.st ? B : A;
      var st = q.st||q.was;
      var file = T.files[st.f];
      var word = { add: '追加', mod: '変更', del: '無し' }[q.t];
      var html = el( 'b', { 'class': 'df '+q.t }, word )+' '+el( 'code', {}, esc( raw( T, st ) ) )+small( [
        q.t==='mod' ? '前は '+el( 'code', {}, esc( raw( A, q.was ) ) ) : ''
       ,esc( st.say||'' )
       ,file ? esc( file.s+':'+st.a ) : ''
      ] );
      return entry( q.st ? { 'data-st': k+':'+st.id } : null, 'li', html );
    } );
  }

  /** Modules by what becomes of them */
  function modules( D, S ) {
    var all = survey( D, S );
    var ff = all.ff;
    var h = '';
    ORDER.forEach( function ( k ) {
      var list = all.list[k]||[];
      var kinds = list.map( function ( g ) { return g.mod; } ).filter( uniq ).length;
      var blocks = list.reduce( function ( n, g ) { return n+g.paths.length; }, 0 );
      if( !list.length ) {
        return;
      }
      h += el( 'h4', {}, el( 'i', { 'class': 'dot', style: 'background:'+RD.GROUND[k][0] }, '' )+KIND[k].n+' '+small( [kinds+' 種 '+blocks+' 個'] ) );
      h += cut( list, function ( g ) {
        return entry( { 'data-rp': k+':'+list.indexOf( g ) }, 'li',
          el( 'b', {}, esc( g.mod ) )+' ×'+g.paths.length
          +( g.r.to ? ' → '+el( 'code', {}, esc( g.r.to ) ) : '' )
          +small( [esc( g.r.note ), esc( why( D, S, g.r ) )] )
        );
      } );
    } );
    h = h||note( ['標準セル、マクロ、合成の対象外に当たるものはありません。'] );
    return h+note( ['合成する FF '+number( ff.own )
      +( ff.out ? '、対象外 '+number( ff.out ) : '' )
      +( ff.macro ? '、マクロやセルの中 '+number( ff.macro ) : '' )
      +( all.cut ? ' (大きいため途中まで)' : '' )] );
  }

  /** The tab. read( kind, set ): what the reader makes of a set of files */
  function pane( D, S, read ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var bad = checks( D, S, read );
    var all = F.stages.reduce( function ( n, q ) { return n+q.modes.length; }, 0 );
    var h = '';
    if( t ) {
      h += el( 'h3', {}, esc( full( t, m ) ) )+note( [t.tool, t.note, t.at ? '定義 '+t.at : ''] );
      if( m.views ) {
        h += table( '', [row( ['<th>ビュー</th>', '<th>コーナー</th>', '<th>確認</th>'] )].concat( m.views.map( function ( v ) {
          return row( [v[0], v[1]||'-', v[2]||'使わない'].map( function ( q ) { return el( 'td', {}, esc( q ) ); } ) );
        } ) ) );
      }
    } else if( F.stages.length ) {
      h += '<h3>RTL</h3>'+note( ['段階を選ぶと、その段階で読む UPF と SDC、モジュールの扱いを図に示します。'] );
    }
    if( bad.length ) {
      h += '<h3>確認事項 ('+bad.length+')</h3>'+cut( bad, function ( q ) {
        return entry( q[2].length ? { 'data-rp': 'check:'+bad.indexOf( q ) } : null, 'li warn', esc( q[0] )+small( [esc( q[1] )] ) );
      } );
    }
    if( F.texts.length ) {
      h += '<h3>段階ごとに読むファイル</h3>'+matrix( D, S );
    }
    if( t||!F.stages.length ) {
      h += '<h3>モジュールの扱い</h3>'+modules( D, S );
    }
    if( t&&all>1 ) {
      h += '<h3>ほかの段階との違い</h3>'+changes( D, S, read );
    }
    return h+( F.from.length ? note( ['定義ファイル '+F.from.join( ', ' )] ) : '' );
  }

  /** Paths of the blocks behind an entry of the tab: 'cell:0', 'check:2' */
  function paths( D, S, text ) {
    var q = text.split( ':' );
    var i = Number( q[1] );
    return q[0]==='check' ? checks( D, S )[i][2] : survey( D, S ).list[q[0]][i].paths;
  }

  /** The stage and mode that read a text: the present ones if they do, else
      the same stage, else the same mode. [stage, mode, number of the file in
      its set] */
  function readerOf( D, S, k, text ) {
    var F = D.flow;
    var t = stageOf( D, S );
    var m = modeOf( D, S );
    var all = [];
    F.stages.forEach( function ( s ) {
      s.modes.forEach( function ( q ) { all.push( [s, q] ); } );
    } );
    function near( q ) {
      return ( q[0]===t ? 2 : 0 )+( m&&q[1].id===m.id ? 1 : 0 );
    }
    all.sort( function ( a, b ) { return near( b )-near( a ); } );
    return all.map( function ( q ) {
      var n = k==='upf' ? q[0].upf : q[1].sdc;
      return [q[0].id, q[1].id, n<0 ? -1 : F.sets[n].map( function ( v ) { return v[0]; } ).indexOf( text )];
    } ).filter( function ( q ) { return q[2]>=0; } )[0]||null;
  }

  return {
    NONE: NONE, KIND: KIND, ORDER: ORDER
   ,stageOf: stageOf, modeOf: modeOf, filesOf: filesOf, readerOf: readerOf, twin: twin
   ,apply: apply, drop: drop, plain: plain
   ,role: role, roles: roles, survey: survey, checks: checks, needs: needs
   ,compare: compare, other: other, bar: bar, brief: brief, pane: pane, paths: paths
  };
}() );
if( typeof module!=='undefined' ) {
  module.exports = RH;
}
