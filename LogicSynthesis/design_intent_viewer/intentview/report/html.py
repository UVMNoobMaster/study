"""Self-contained interactive HTML report (no external resources)."""

import datetime
import json
import re
from html import escape

from .. import __version__
from ..render.style import ISO_FILL, STATE_FILL, STATE_TEXT, TIMELINE_COLORS
from ..render.svg import render_schematic_svg, render_timeline_svg

_CSS = """
body{font-family:'Segoe UI',Meiryo,'Noto Sans CJK JP',sans-serif;margin:0;color:#1d2733;background:#f5f7fa}
header{background:#1f3b5b;color:#fff;padding:14px 22px}
header h1{margin:0;font-size:20px}
header pre{margin:6px 0 0;font-size:12px;color:#d6e2f0;white-space:pre-wrap}
main{padding:14px 22px}
section{background:#fff;border:1px solid #dde3ea;border-radius:8px;margin:0 0 16px;padding:12px 16px}
h2{font-size:16px;margin:4px 0 10px;color:#1f3b5b}
.bar{position:sticky;top:0;z-index:5;background:#fff8ec;border:1px solid #f0d9b5;border-radius:8px;padding:8px 12px;
     margin-bottom:14px;display:flex;gap:10px;align-items:center;flex-wrap:wrap}
.bar input[type=range]{flex:1;min-width:240px}
.bar button{padding:4px 10px;border:1px solid #b45f06;background:#fff;border-radius:5px;cursor:pointer}
.tlabel{font:bold 14px monospace;color:#b45f06;min-width:120px}
.scroll{overflow:auto;max-height:780px;border:1px solid #eef1f5}
table{border-collapse:collapse;font-size:12px;width:100%}
th,td{border:1px solid #e1e6ec;padding:3px 6px;text-align:left;vertical-align:top}
th{background:#f0f4f8}
tr.err td{background:#fdecea} tr.warn td{background:#fff6e5} tr.info td{background:#eef5fc}
tr.act td{color:#3b4a5a} tr.cmd td{background:#f3f7fb;font-weight:bold}
.pseudo{background:#7a4eab;color:#fff;border-radius:6px;padding:6px 12px;margin:8px 0 0;font-size:13px}
td.miss{color:#c00;font-weight:bold} td.hit{color:#1e8e3e}
details pre{background:#f7f9fb;border:1px solid #e1e6ec;padding:8px;font-size:12px;max-height:420px;overflow:auto}
td.t{cursor:pointer;color:#1f5fbf;text-decoration:underline;white-space:nowrap}
.tabs button{margin-right:4px;padding:4px 10px;border:1px solid #9fb3c8;background:#f0f4f8;border-radius:5px 5px 0 0;cursor:pointer}
.tabs button.on{background:#fff;border-bottom-color:#fff;font-weight:bold}
.view{display:none}.view.on{display:block}
.dv{display:none}.dv.on{display:block}
.chip{display:inline-block;padding:1px 8px;border-radius:9px;font-size:11px;margin:1px;border:1px solid #ccc}
.legend span{margin-right:12px;font-size:12px}
.schbar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:8px 0 6px;font-size:12px}
.schbar button{padding:2px 9px;border:1px solid #9fb3c8;background:#fff;border-radius:4px;cursor:pointer;font-size:12px}
.schbar button:hover{background:#eef3f8}
.schbar .zp{font:bold 12px monospace;min-width:46px;text-align:center}
.schbar label{display:flex;align-items:center;gap:3px;cursor:pointer}
svg g.nav{cursor:pointer}
.schbar .hint{color:#6b7785}
.schbar .dep{display:flex;align-items:center;gap:4px;margin-left:6px;padding-left:8px;border-left:1px solid #c9d3de}
.schbar .dl{font:bold 12px monospace;min-width:44px;text-align:center}
.schbar button:disabled{color:#b0b8c0;cursor:default;background:#fff}
.schvp{overflow:auto;border:1px solid #dde3ea;resize:vertical;min-height:80px;box-sizing:border-box;cursor:grab;
       background:#fff}
.schvp.drag{cursor:grabbing;user-select:none}
.schvp>svg{display:block;margin:0 auto}
code{background:#f0f2f5;padding:0 3px;border-radius:3px}
.upfbar{display:flex;gap:6px;align-items:center;flex-wrap:wrap;margin:0 0 8px;font-size:12px}
.upfbar button{padding:2px 8px;border:1px solid #c9d3de;background:#fff;border-radius:10px;cursor:pointer;font-size:12px}
.upfbar button.nav{border-radius:4px}
.upfbar .sum{color:#3b4a5a;margin-right:6px}
.upfwrap{display:flex;gap:10px;align-items:stretch}
.upfcode{flex:3;min-width:0;height:520px;overflow:auto;border:1px solid #dde3ea;resize:vertical;
         font:12px/1.5 Consolas,'DejaVu Sans Mono','Noto Sans Mono',monospace;background:#fff}
.upfdet{flex:2;min-width:250px;height:520px;overflow:auto;border:1px solid #dde3ea;padding:8px 10px;font-size:12px;
        background:#fbfcfd;box-sizing:border-box}
.upfdet ul{margin:4px 0 6px;padding-left:18px}
#jtip{position:fixed;display:none;z-index:60;max-width:580px;background:#FFFFF4;border:1px solid #8a8a8a;border-radius:4px;
  box-shadow:0 3px 10px rgba(0,0,0,.25);padding:8px 11px;font:12px/1.5 system-ui,-apple-system,"Segoe UI","Hiragino Sans",
  "Noto Sans CJK JP",Meiryo,sans-serif;color:#222;pointer-events:none}
#jtip code{font-family:ui-monospace,Menlo,Consolas,monospace;font-size:11.5px;white-space:nowrap}
#jtip table{border-collapse:collapse;margin:2px 0 4px}#jtip td{vertical-align:top;padding:1px 10px 1px 0}
#jtip .jtf{color:#888;margin-top:5px}
.upfdet a{color:#1f5fbf;cursor:pointer;text-decoration:underline}
.upff{display:none}.upff.on{display:block}
.ul{display:flex;white-space:pre;border-left:3px solid transparent;min-width:max-content}
.ul[data-s]{cursor:pointer}
.ul .un{width:40px;text-align:right;color:#9aa5b1;padding-right:5px;flex:none;user-select:none}
.ul .um{width:16px;flex:none;font-weight:bold;text-align:center;user-select:none}
.ul .lv{margin-left:16px;background:#fff4d6;color:#7a4a00;border-radius:4px;padding:0 6px;font-size:11px}
.ul .lv:empty{display:none}
.ul.act .un{background:#ffe2a8;color:#7a4a00}
.ul .cl.on{background:#ffd54f;border-radius:2px}
.ul.sel{background:#dceafb !important}
.s-applied{border-left-color:#1E8E3E}.s-applied .um{color:#1E8E3E}
.s-partial{border-left-color:#D68910;background:#fff3d6}.s-partial .um{color:#D68910}
.s-overridden{border-left-color:#A0522D;background:#f8e6da}.s-overridden .um{color:#A0522D}
.s-no_effect{border-left-color:#7F8C8D;background:#eceff2}.s-no_effect .um{color:#7F8C8D}
.s-not_executed{border-left-color:#8C96A0}.s-not_executed .um{color:#8C96A0}
.s-not_executed .ut{color:#9aa3ad;font-style:italic}
.s-error{border-left-color:#C0392B;background:#fce1de}.s-error .um{color:#C0392B}
.s-unmodeled{border-left-color:#5D6D7E;background:#e9eff7}.s-unmodeled .um{color:#5D6D7E}
.ptab td.win{font-weight:bold}.ptab td.lost{color:#A0522D}.ptab td.na{color:#7b8794}
"""

_JS = r"""
const D = JSON.parse(document.getElementById('upfdata').textContent);
function valAt(key, t){const tr=D.tracks[key]; if(!tr) return null; let lo=0,hi=tr.t.length-1,idx=-1;
  while(lo<=hi){const m=(lo+hi)>>1; if(tr.t[m]<=t){idx=m;lo=m+1;}else hi=m-1;} return idx<0?null:tr.v[idx];}
function fmt(t){const fs=t*D.fs; const u=[['s',1e15],['ms',1e12],['us',1e9],['ns',1e6],['ps',1e3]];
  for(const [n,s] of u){ if(Math.abs(fs)>=s) return (fs/s).toFixed(3).replace(/\.?0+$/,'')+' '+n;} return fs+' fs';}
function setTime(t){
  t=Math.max(0,Math.min(D.end,Math.round(t))); document.getElementById('tslider').value=t; window.curT=t;
  document.getElementById('tlabel').textContent='t = '+fmt(t);
  document.querySelectorAll('[data-domain]').forEach(e=>{ if(e.tagName!=='rect') return; const st=valAt('domain:'+e.dataset.domain,t);
    e.setAttribute('fill', D.stateFill[st]||'#FFFFFF');});
  document.querySelectorAll('[data-hatch-domain]').forEach(e=>{const st=valAt('domain:'+e.dataset.hatchDomain,t);
    e.setAttribute('visibility',(st==='OFF'||st==='UNKNOWN')?'visible':'hidden');});
  document.querySelectorAll('[data-state-domain]').forEach(e=>{const st=valAt('domain:'+e.dataset.stateDomain,t);
    e.textContent=D.stateText[st]||'';});
  document.querySelectorAll('[data-iso]').forEach(e=>{const st=valAt('iso:'+e.dataset.iso,t); e.setAttribute('fill',D.isoFill[st]||'#FFFFFF');});
  document.querySelectorAll('[data-switch]').forEach(e=>{const st=valAt('switch:'+e.dataset.switch,t);
    e.setAttribute('fill', st==='ON'?'#D9EAD3':(st==='OFF'?'#D0D3D6':'#FFFFFF'));});
  document.querySelectorAll('[data-psw]').forEach(e=>{const st=valAt('switch:'+e.dataset.psw,t);
    e.setAttribute('fill', st==='ON'?'#B6D7A8':(st==='OFF'?'#CCCCCC':'#FFF2CC'));});
  document.querySelectorAll('[data-ret]').forEach(e=>{const k=e.dataset.ret; const s=valAt('save:'+k,t), r=valAt('restore:'+k,t);
    e.setAttribute('fill', s==='ACTIVE'?'#9FC5E8':(r==='ACTIVE'?'#B6D7A8':'#FFF2CC'));
    const txt=e.parentNode.querySelector('[data-badge-text]'); if(txt) txt.textContent = s==='ACTIVE'?'SAVE':(r==='ACTIVE'?'RSTR':'RET');});
  document.querySelectorAll('[data-supply]').forEach(e=>{const st=valAt('supply:'+e.dataset.supply,t);
    e.setAttribute('stroke', st==='OFF'?'#AAAAAA':'#C0392B');});
  document.querySelectorAll('svg.timeline').forEach(svg=>{const t0=+svg.dataset.t0,t1=+svg.dataset.t1,x0=+svg.dataset.x0,pw=+svg.dataset.pw;
    const c=svg.querySelector('.cursor'); const x=x0+(t-t0)*pw/Math.max(1,t1-t0); c.setAttribute('x1',x); c.setAttribute('x2',x);
    c.setAttribute('visibility','visible');});
  const rows=[]; for(const k of D.stateKeys){ const v=valAt(k,t); rows.push('<tr><td>'+k.split(':')[0]+'</td><td>'+k.substring(k.indexOf(':')+1)+
    '</td><td><span class="chip" style="background:'+(D.tlColors[v]||'#fff')+'">'+(v===null?'-':v)+'</span></td></tr>');}
  document.getElementById('statebody').innerHTML=rows.join('');
  if(window.upfTime) upfTime(t);
}
function step(dir){const t=+document.getElementById('tslider').value; let n=null;
  if(dir>0){for(const e of D.events){if(e>t){n=e;break;}}} else {for(let i=D.events.length-1;i>=0;i--){if(D.events[i]<t){n=D.events[i];break;}}}
  if(n!==null) setTime(n);}
document.getElementById('tslider').addEventListener('input',e=>setTime(+e.target.value));
document.querySelectorAll('svg.timeline').forEach(svg=>svg.addEventListener('click',ev=>{
  const r=svg.getBoundingClientRect(); const vb=svg.viewBox.baseVal; const x=(ev.clientX-r.left)*vb.width/r.width;
  const t0=+svg.dataset.t0,t1=+svg.dataset.t1,x0=+svg.dataset.x0,pw=+svg.dataset.pw; if(x<x0) return; setTime(t0+(x-x0)*(t1-t0)/pw);}));
document.querySelectorAll('td.t').forEach(td=>td.addEventListener('click',()=>{setTime(+td.dataset.t); window.scrollTo({top:0,behavior:'smooth'});}));
// double-click an isolation cell / level shifter / PSW / RET badge: open its UPF statement
document.querySelectorAll('svg [data-nav]').forEach(e=>e.addEventListener('dblclick',ev=>{
  if(typeof U==='undefined') return; const sid=U.nav[e.dataset.nav]; if(sid===undefined) return;
  upfShow(sid,true); const sec=document.getElementById('upfsec'); if(sec) sec.scrollIntoView({behavior:'smooth'});
  ev.stopPropagation();}));
setTime(D.start);
"""

# Schematic zoom: only the block diagram is scaled; with "Auto height" its box follows the zoomed diagram,
# so zooming out moves the timeline up.  Always included (also without a waveform).
_SCH_JS = r"""
const SCH={min:0.05,max:8,step:1.25};
let schDrag=null;
const schSbw=(()=>{const d=document.createElement('div');
  d.style.cssText='width:100px;height:100px;overflow:scroll;position:absolute;top:-9999px';
  document.body.appendChild(d); const w=d.offsetWidth-d.clientWidth; d.remove(); return w;})();
function schVp(){return document.querySelector('.view.on .dv.on .schvp');}
function schAuto(){const c=document.getElementById('schauto'); return !c||c.checked;}
function schInnerW(vp){return vp.offsetWidth-2;}
function schLabel(vp){const zp=document.getElementById('schzp'); if(zp&&vp) zp.textContent=Math.round(vp._z*100)+'%';}
function schHeight(vp){
  const W=(+vp.dataset.w)*vp._z, H=(+vp.dataset.h)*vp._z; let h=vp._maxH;
  if(schAuto()){const hs=W>schInnerW(vp)+0.5?schSbw:0; h=Math.max(80,Math.min(vp._maxH,Math.ceil(H)+hs+2));}
  vp._expect=h; vp.style.height=h+'px';}
function schApply(vp,z,ax,ay){
  if(!vp) return; const svg=vp.querySelector('svg'); if(!svg) return;
  z=Math.max(SCH.min,Math.min(SCH.max,z)); const old=vp._z||1, W=+vp.dataset.w;
  if(ax===undefined){ax=vp.clientWidth/2; ay=vp.clientHeight/2;}
  const off0=Math.max(0,(vp.clientWidth-W*old)/2);
  const cx=(vp.scrollLeft+ax-off0)/old, cy=(vp.scrollTop+ay)/old;
  vp._z=z; svg.style.width=(W*z)+'px'; svg.style.height=((+vp.dataset.h)*z)+'px';
  schHeight(vp); const off1=Math.max(0,(vp.clientWidth-W*z)/2);
  vp.scrollLeft=cx*z+off1-ax; vp.scrollTop=cy*z-ay; schLabel(vp);}
function schZoom(f,vp){vp=vp||schVp(); if(vp) schApply(vp,vp._z*f);}
function schSet(z,vp){vp=vp||schVp(); if(vp) schApply(vp,z);}
function schFit(vp){vp=vp||schVp(); if(!vp) return; const W=+vp.dataset.w, H=+vp.dataset.h;
  schApply(vp,Math.min((schInnerW(vp)-4)/W,(vp._maxH-4)/H),0,0); vp.scrollLeft=0; vp.scrollTop=0;}
function schFitWidth(vp){vp=vp||schVp(); if(!vp) return; const W=+vp.dataset.w, H=+vp.dataset.h;
  let z=(schInnerW(vp)-2)/W; if(H*z>vp._maxH-2) z=(schInnerW(vp)-2-schSbw)/W;
  schApply(vp,z,0,0); vp.scrollLeft=0; vp.scrollTop=0;}
function schAutoChanged(){const vp=schVp(); if(vp) schHeight(vp);}
function schInit(vp){if(vp._init) return; vp._init=true; vp._z=1;
  vp._maxH=Math.max(220,Math.round(window.innerHeight*0.45)); schFit(vp);}
document.querySelectorAll('.schvp').forEach(vp=>{
  vp.addEventListener('wheel',ev=>{if(!(ev.ctrlKey||ev.metaKey)) return; ev.preventDefault();
    const r=vp.getBoundingClientRect();
    schApply(vp,vp._z*(ev.deltaY<0?1.15:1/1.15),ev.clientX-r.left-vp.clientLeft,ev.clientY-r.top-vp.clientTop);},{passive:false});
  vp.addEventListener('mousedown',ev=>{if(ev.button!==0) return; const r=vp.getBoundingClientRect();
    const x=ev.clientX-r.left-vp.clientLeft, y=ev.clientY-r.top-vp.clientTop;
    if(x>vp.clientWidth||y>vp.clientHeight||(x>vp.clientWidth-18&&y>vp.clientHeight-18)) return;
    schDrag={vp:vp,x:ev.clientX,y:ev.clientY,sl:vp.scrollLeft,st:vp.scrollTop}; vp.classList.add('drag'); ev.preventDefault();});});
window.addEventListener('mousemove',ev=>{if(!schDrag) return; const d=schDrag;
  d.vp.scrollLeft=d.sl-(ev.clientX-d.x); d.vp.scrollTop=d.st-(ev.clientY-d.y);});
window.addEventListener('mouseup',()=>{if(schDrag){schDrag.vp.classList.remove('drag'); schDrag=null;}});
if(window.ResizeObserver){const ro=new ResizeObserver(es=>{for(const e of es){const vp=e.target;
    if(!vp._init||vp.offsetParent===null) continue; const h=vp.offsetHeight;
    if(vp._expect!==undefined&&Math.abs(h-vp._expect)<=2) continue; vp._maxH=Math.max(80,h); vp._expect=h;}});
  document.querySelectorAll('.schvp').forEach(vp=>ro.observe(vp));}
document.addEventListener('keydown',ev=>{const tg=(ev.target&&ev.target.tagName)||'';
  if(tg==='INPUT'||tg==='TEXTAREA'||tg==='SELECT'||ev.ctrlKey||ev.metaKey||ev.altKey) return;
  if(ev.key==='+'||ev.key==='='){schZoom(SCH.step); ev.preventDefault();}
  else if(ev.key==='-'){schZoom(1/SCH.step); ev.preventDefault();}
  else if(ev.key==='0'){schFit(); ev.preventDefault();}
  else if(ev.key===']'){schDepth(1); ev.preventDefault();}
  else if(ev.key==='['){schDepth(-1); ev.preventDefault();}});
// hierarchy depth: every view has one pre-drawn diagram per depth (.dv), DEPTH.cur is clamped per view
const DEPTH={cur:(()=>{const b=document.getElementById('schdepth'); return b?(+b.dataset.depth||1):1;})()};
function schDepthShow(){const v=document.querySelector('.view.on'); if(!v) return;
  const dv=Array.from(v.querySelectorAll('.dv')); const d=Math.max(1,Math.min(DEPTH.cur,dv.length));
  dv.forEach((e,k)=>e.classList.toggle('on',k===d-1));
  const lab=document.getElementById('schdl'); if(lab) lab.textContent=d+' / '+dv.length;
  const lo=document.getElementById('schdlo'), hi=document.getElementById('schdhi');
  if(lo) lo.disabled=d<=1; if(hi) hi.disabled=d>=dv.length;
  const vp=schVp(); if(vp){schInit(vp); schLabel(vp);}}
function schDepth(delta){const v=document.querySelector('.view.on'); if(!v) return;
  const n=v.querySelectorAll('.dv').length; const d=Math.max(1,Math.min(DEPTH.cur,n));
  DEPTH.cur=Math.max(1,Math.min(n,d+delta)); schDepthShow();}
function showView(i){document.querySelectorAll('.view').forEach((v,k)=>v.classList.toggle('on',k===i));
  document.querySelectorAll('.tabs button').forEach((b,k)=>b.classList.toggle('on',k===i));
  schDepthShow();}
showView(0);
"""


def depth_count( depth ):
  """--depth value (int or 'max') -> the number of hierarchy levels to draw (1 = as before)."""
  if( depth in (None, '') ):
    return 1
  if( str(depth).lower() in ('max', 'all') ):
    return 99
  return max(1, int(depth))


def scope_views( session, depth, label ):
  """[(name, [geometry at depth 1, 2, ...])] for every scope; deeper diagrams stop at the scope's own depth
  and at the size limit of the GUI (schematic.build.MAX_BOXES)."""
  from ..schematic.build import Expansion, depth_guard
  views = []
  if( session.design is None ):
    return views
  for path in session.scope_paths():
    geos = [session.scope_geometry(path)]
    for d in range(2, min(depth_count(depth), session.max_depth(path)) + 1):
      exp = Expansion(d)
      if( depth_guard(session, path, exp) ):
        break
      geos.append(session.scope_geometry(path, exp))
    views.append((label(path), geos))
  return views


def depth_bar_html( views, depth ):
  """Depth switch of the schematic bar ('' when every view has a single diagram)."""
  most = max([len(g) for _, g in views] + [1])
  if( most<=1 ):
    return ''
  return ('<span class="dep" id="schdepth" data-depth="%d" title="hierarchy levels drawn inside the module boxes '
          '(keys [ and ])"><b>Depth</b><button id="schdlo" onclick="schDepth(-1)">&minus;</button>'
          '<span class="dl" id="schdl">1 / 1</span><button id="schdhi" onclick="schDepth(1)">+</button></span>'
          % min(depth_count(depth), most))


def view_divs_html( views, colors, interactive ):
  """One .view per tab, one .dv (diagram) per depth."""
  out = []
  for name, geos in views:
    dvs = []
    for k, geo in enumerate(geos):
      svg = render_schematic_svg(geo, colors, None, None, interactive, hints='html')
      vb = re.search(r"viewBox='0 0 ([0-9.]+) ([0-9.]+)'", svg)
      dvs.append('<div class="dv" data-d="%d"><div class="schvp" data-w="%s" data-h="%s">%s</div></div>'
                 % (k + 1, vb.group(1), vb.group(2), svg))
    out.append('<div class="view">%s</div>' % ''.join(dvs))
  return out


# UPF statements: status of every statement, clauses active at the cursor time, live state tags.
_UPF_JS = r"""
const U = JSON.parse(document.getElementById('upfeff').textContent);
let upfSel = null;
function upfEsc(x){return String(x).replace(/[&<>"]/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;'}[c]));}
function upfFmt(t){return (typeof fmt==='function')?fmt(t):String(t);}
function upfFile(i){document.querySelectorAll('.upff').forEach(e=>e.classList.toggle('on',e.dataset.f===String(i)));
  document.querySelectorAll('.upftabs button').forEach(b=>b.classList.toggle('on',b.dataset.f===String(i)));}
function upfActive(t){const a=new Set(); if(t===null||t===undefined) return a;
  for(const [cid,c] of Object.entries(U.c)){for(const iv of c.iv){if(iv[0]<=t&&t<iv[1]){a.add(+cid);break;} if(iv[0]>t) break;}} return a;}
function upfLive(sid,t){const ch=U.lv[sid]; if(!ch||t===null||t===undefined) return ''; let v='';
  for(const [tt,txt] of ch){if(tt<=t) v=txt; else break;} return v;}
function upfDetails(sid){const s=U.s[sid]; if(!s) return; const st=U.st[s.st]; const t=window.curT;
  const act=upfActive(t); let h='<div><b style="color:'+st[2]+';font-size:14px">'+st[0]+' '+upfEsc(st[1])+'</b> &nbsp;<code>'+
    upfEsc(s.n)+'</code></div><div style="color:#666">'+upfEsc(U.files[s.f])+' line '+s.l+(s.e!==s.l?'-'+s.e:'')+
    ' &middot; evaluated '+s.r+' time(s)</div>';
  if(s.why.length) h+='<ul>'+s.why.map(x=>'<li>'+upfEsc(x)+'</li>').join('')+'</ul>';
  if(s.rel.length) h+='<div>'+s.rel.map(r=>upfEsc(r[0])+' <a onclick="upfShow('+r[1]+',true)">'+upfEsc(r[2])+'</a>').join(' &middot; ')+'</div>';
  if(s.cl.length){h+='<table style="margin-top:6px"><tr><th>clause</th><th>active</th></tr>';
    for(const cid of s.cl){const c=U.c[cid]; let iv=c.iv.slice(0,6).map(x=>'<a onclick="setTime('+x[0]+')">'+upfEsc(upfFmt(x[0]))+'</a>&ndash;'+
      upfEsc(upfFmt(x[1]))).join(', '); if(c.iv.length>6) iv+=' ... ('+c.iv.length+')';
      if(!U.wave) iv='(no waveform)'; else if(!c.iv.length) iv='<b style="color:#C0392B">never active</b>';
      h+='<tr><td>'+(act.has(cid)?'<b style="background:#ffd54f">&nbsp;now&nbsp;</b> ':'')+upfEsc(c.lb)+'</td><td>'+iv+'</td></tr>';}
    h+='</table>';}
  const lv=upfLive(sid,t); if(lv) h+='<div style="margin-top:6px">at '+upfEsc(upfFmt(t))+': <b>'+upfEsc(lv)+'</b></div>';
  document.getElementById('upfdet').innerHTML=h;}
function upfShow(sid,scroll){const s=U.s[sid]; if(!s) return; upfFile(s.f);
  document.querySelectorAll('.ul.sel').forEach(e=>e.classList.remove('sel'));
  document.querySelectorAll('.ul[data-s="'+sid+'"]').forEach(e=>e.classList.add('sel')); upfSel=sid;
  if(scroll){const el=document.querySelector('.ul[data-s="'+sid+'"]'); const box=document.getElementById('upfcode');
    if(el&&box) box.scrollTop=Math.max(0,el.offsetTop-box.offsetTop-box.clientHeight/3);}
  upfDetails(sid);}
function upfStep(dir,pred){pred=pred||(st=>U.problem.includes(st)); const all=U.order; const pos=all.indexOf(upfSel);
  const cand=all.filter(x=>pred(U.s[x].st)); if(!cand.length) return; let n;
  if(dir>0){n=cand.find(x=>all.indexOf(x)>pos); if(n===undefined) n=cand[0];}
  else{const prv=cand.filter(x=>all.indexOf(x)<pos); n=prv.length?prv[prv.length-1]:cand[cand.length-1];}
  upfShow(n,true);}
function upfNext(st){upfStep(1,x=>x===st);}
function upfTime(t){const act=upfActive(t); const lines=new Set();
  document.querySelectorAll('.ul .cl').forEach(e=>e.classList.toggle('on',act.has(+e.dataset.c)));
  for(const cid of act){for(const ln of U.c[cid].ln) lines.add(ln);}
  document.querySelectorAll('.ul.act').forEach(e=>{if(!lines.has(e.id)) e.classList.remove('act');});
  let first=null; for(const id of lines){const e=document.getElementById(id); if(e){e.classList.add('act');
    if(e.closest('.upff.on')&&(first===null||e.offsetTop<first.offsetTop)) first=e;}}
  document.querySelectorAll('.ul .lv').forEach(e=>{e.textContent=upfLive(+e.dataset.lv,t);});
  const fo=document.getElementById('upffollow'); const box=document.getElementById('upfcode');
  if(fo&&fo.checked&&first&&box) box.scrollTop=Math.max(0,first.offsetTop-box.offsetTop-box.clientHeight/3);
  if(upfSel!==null) upfDetails(upfSel);}
document.querySelectorAll('.ul[data-s]').forEach(e=>e.addEventListener('click',()=>upfShow(+e.dataset.s,false)));
(function(){const T=U.tj||{}; let tip=document.getElementById('jtip');
  if(!tip){tip=document.createElement('div'); tip.id='jtip'; document.body.appendChild(tip);}
  let timer=null, cur=null;
  function place(ev){const w=tip.offsetWidth,h=tip.offsetHeight; let x=ev.clientX+16,y=ev.clientY+16;
    if(x+w>innerWidth-8) x=Math.max(8,ev.clientX-w-16); if(y+h>innerHeight-8) y=Math.max(8,innerHeight-h-8);
    tip.style.left=x+'px'; tip.style.top=y+'px';}
  function hide(){clearTimeout(timer); cur=null; tip.style.display='none';}
  document.querySelectorAll('.ul[data-s]').forEach(e=>{
    e.addEventListener('mouseenter',ev=>{const h=T[e.dataset.s]; if(!h) return; clearTimeout(timer); cur=e;
      timer=setTimeout(()=>{if(cur!==e) return; tip.innerHTML=h+'<div class="jtf">クリック: 右の欄に詳細</div>';
        tip.style.display='block'; place(ev);},300);});
    e.addEventListener('mousemove',ev=>{if(tip.style.display==='block') place(ev);});
    e.addEventListener('mouseleave',hide);});
  document.addEventListener('scroll',hide,true);})();
upfFile(0);
if(!U.wave) upfTime(null);
"""


_UPF_HINT = ('<b>マウスを合わせると</b>、その記述の意味と状態の理由を日本語で表示します。<br>'
             '<b>Click a statement</b> to see why it is (not) in effect.'
             '<br><br>Yellow = active at the cursor time (switch state, isolation enable, save / restore pulse, PST and '
             'power states, supply port state). The tag at the end of a line is the state at the cursor. '
             'Strategies on the same port follow the IEEE 1801 precedence: part of a port &gt; port &gt; instance '
             '&gt; domain, then -no_isolation / -no_shift, -source and -sink, -source or -sink.')


def _upf_section( session, rep=None, title='UPF statements: which descriptions are in effect', ports=True, hint=None,
                  timed=True, sec_id='upfsec' ):
  """Statements section (HTML) and its data (dict) for _UPF_JS (also used for SDC with ports=False, timed=False)."""
  from ..power.effect import PROBLEM_STATUSES, STATUS_INFO
  from .upf_effect import port_cells, used_variables
  rep = rep if rep is not None else session.effect()
  from ..ja.statements import statement_tip
  data = {'s': {}, 'c': {}, 'lv': {}, 'order': [], 'files': [], 'problem': list(PROBLEM_STATUSES),
          'st': {k: list(v) for k, v in STATUS_INFO.items()}, 'wave': timed and session.analysis is not None,
          'nav': {}, 'tj': {}}
  for e in rep.effects:
    if( e.nav ):
      data['nav'].setdefault('%s|%s' % (e.nav[0], e.nav[1]), e.sid)
  files = rep.files()
  file_index = {sf.path: i for i, sf in enumerate(files)}
  spans = {}
  for c in rep.clauses:
    st = rep.stmt(c.sid)
    fi = file_index[st.file]
    data['c'][c.cid] = {'s': c.sid, 'lb': c.label, 'iv': c.intervals,
                        'ln': sorted(set('u%d-%d' % (fi, ln) for ln, _, _ in c.spans))}
    for ln, c0, c1 in c.spans:
      spans.setdefault((st.file, ln), []).append((c0, c1, c.cid))
  for sf in files:
    data['files'].append(_disp(sf.path))
    for sid in sf.sids:
      st = rep.stmt(sid)
      e = rep.effects[sid]
      if( st.kind=='upf' ):
        data['order'].append(sid)
      if( st.kind not in ('upf', 'control', 'call') and e.status not in ('not_executed', 'error') ):
        continue
      data['s'][sid] = {'f': file_index[sf.path], 'l': st.line, 'e': st.end_line, 'n': st.name, 'st': e.status,
                        'r': e.runs, 'why': list(e.reasons), 'cl': list(e.clauses),
                        'rel': [[rel, s2, rep.where(s2, sid)] for rel, s2 in e.related]}
      if( e.live and session.analysis is not None ):
        data['lv'][sid] = rep.live_changes(sid)
      try:
        extra = ''
        if( getattr(rep, 'tool', 'upf')=='sdc' ):
          from ..ja.sdc_guide import tooltip_lines
          extra = tooltip_lines(st.name, html=True)
        data['tj'][sid] = statement_tip(rep, sid, footer=False, extra=extra)
      except Exception:          # the explanation is optional; the report must still be written
        pass
  cnt = rep.counts()
  out = ['<section id="%s"><h2>%s</h2>' % (sec_id, escape(title)),
         '<div class="upfbar"><span class="sum">%s</span>' % escape(rep.summary())]
  for status, info in STATUS_INFO.items():
    if( cnt.get(status) and status!='tcl' ):
      out.append('<button style="color:%s" title="jump to the next one" onclick="upfNext(\'%s\')">%s %d %s</button>'
                 % (info[2], status, info[0], cnt[status], escape(info[1])))
  out.append('<button class="nav" onclick="upfStep(-1)">&#9664; not in effect</button>'
             '<button class="nav" onclick="upfStep(1)">not in effect &#9654;</button>')
  if( timed and session.analysis is not None ):
    out.append('<label title="scroll to the statements that are active at the cursor time">'
               '<input type="checkbox" id="upffollow"> follow the time cursor</label>')
  out.append('</div>')
  vars_ = used_variables(rep)
  if( vars_ ):
    out.append('<div style="font-size:12px;margin:-2px 0 6px">Tcl variables used in conditions: %s</div>'
               % ', '.join('<code>%s</code>' % escape(v) for v in vars_))
  out.append('<div class="tabs upftabs">')
  for i, sf in enumerate(files):
    n = sum(1 for sid in sf.sids if rep.stmt(sid).kind=='upf' and rep.effects[sid].status in PROBLEM_STATUSES)
    out.append('<button data-f="%d" onclick="upfFile(%d)" title="%s">%s%s</button>'
               % (i, i, escape(_disp(sf.path)), escape('/'.join(sf.path.split('/')[-3:])), ' (%d)' % n if n else ''))
  prow = [r for r in rep.port_rows() if r['considered'] or r['winner']] if ports else []
  if( ports ):
    out.append('<button data-f="ports" onclick="upfFile(\'ports\')">Ports (%d)</button>' % len(prow))
  out.append('</div>')
  out.append('<div class="upfwrap"><div class="upfcode" id="upfcode">')
  for i, sf in enumerate(files):
    out.append('<div class="upff" data-f="%d">' % i)
    out.append(_upf_lines(rep, sf, i, spans))
    out.append('</div>')
  if( ports ):
    out.append('<div class="upff" data-f="ports" style="padding:6px">')
    out.append(_ports_table(rep, prow, port_cells))
    out.append('</div>')
  out.append('</div><div class="upfdet" id="upfdet">%s</div></div>' % (hint if hint is not None else _UPF_HINT))
  out.append('<div class="legend" style="margin-top:6px">%s</div></section>' % ''.join(
    '<span style="color:%s"><b>%s</b> %s</span>' % (v[2], v[0], escape(v[1])) for v in STATUS_INFO.values()))
  return '\n'.join(out), data


def _upf_lines( rep, sf, fi, spans ):
  info = {}
  for sid in sf.sids:
    st = rep.stmt(sid)
    e = rep.effects[sid]
    if( st.kind not in ('upf', 'control', 'call') and e.status not in ('not_executed', 'error') ):
      continue
    l1 = st.line if st.kind=='control' else st.end_line
    for ln in range(st.line, l1 + 1):
      if( ln not in info or st.kind!='control' ):
        info[ln] = (sid, e.status, ln==st.line)
  out = []
  for ln, text in enumerate(sf.lines, 1):
    segs = sorted(spans.get((sf.path, ln), []))
    pos = 0
    parts = []
    for c0, c1, cid in segs:
      if( c0<pos ):
        continue
      parts.append(escape(text[pos:c0]))
      parts.append('<span class="cl" data-c="%d">%s</span>' % (cid, escape(text[c0:c1])))
      pos = c1
    parts.append(escape(text[pos:]))
    body = ''.join(parts)
    it = info.get(ln)
    if( it is None ):
      out.append('<div class="ul" id="u%d-%d"><span class="un">%d</span><span class="um"></span><span class="ut">%s</span></div>'
                 % (fi, ln, ln, body))
      continue
    sid, status, first = it
    mark = rep_mark(status) if first and status!='tcl' else ''
    cls = 's-' + status if status!='tcl' else ''
    lv = '<span class="lv" data-lv="%d"></span>' % sid if (first and rep.effects[sid].live) else ''
    out.append('<div class="ul %s" id="u%d-%d" data-s="%d"><span class="un">%d</span><span class="um">%s</span>'
               '<span class="ut">%s</span>%s</div>' % (cls, fi, ln, sid, ln, mark, body, lv))
  return ''.join(out)


def rep_mark( status ):
  from ..power.effect import STATUS_INFO
  return STATUS_INFO[status][0]


def _ports_table( rep, rows, port_cells ):
  if( not rep.plan.design_loaded ):
    return '<p>RTL not loaded: the ports are not known.</p>'
  out = ['<table class="ptab"><tr><th>port</th><th>kind</th><th>domain</th><th>in effect</th><th>precedence</th>'
         '<th>cell</th><th>overridden</th><th>not applicable</th></tr>']
  for r in rows:
    c = port_cells(rep, r)
    win = escape(c[3])
    if( r['winner_sid'] is not None ):
      win = '<a onclick="upfShow(%d,true)">%s</a>' % (r['winner_sid'], win)
    out.append('<tr><td>%s</td><td>%s</td><td>%s</td><td class="win">%s</td><td>%s</td><td>%s</td>'
               '<td class="lost">%s</td><td class="na">%s</td></tr>'
               % (escape(c[0]), c[1], escape(c[2]), win, escape(c[4]), escape(c[7]),
                  '<br>'.join(escape(x) for x in c[5]) or '-', '<br>'.join(escape(x) for x in c[6]) or '-'))
  out.append('</table>')
  return ''.join(out)


def _polarity( name, kind=None ):
  low = name.lower()
  if( re.search(r'(clk|clock)', low) ):
    return 'rise'
  if( re.search(r'(_n|_b|_l|n)$', low) and re.search(r'(_n|_b|_l)$', low) ):
    return 'low'
  return 'high'


def _table( headers, rows, row_class=None ):
  out = ['<table><tr>%s</tr>' % ''.join('<th>%s</th>' % escape(h) for h in headers)]
  for i, r in enumerate(rows):
    cls = row_class(i) if row_class else ''
    out.append('<tr class="%s">%s</tr>' % (cls, ''.join('<td>%s</td>' % c for c in r)))
  out.append('</table>')
  return '\n'.join(out)


def build_report( session, title=None, depth=1 ):
  """depth: hierarchy levels of the block diagrams (int or 'max'); the report can switch between 1 and depth."""
  pi = session.pi
  an = session.analysis
  colors = session.colors
  fmt = session.fmt_time
  title = title or 'UPF Power Viewer report - %s' % (pi.top_file.split('/')[-1])

  def label( path ):
    name = session.design.find(path).module if path else session.design.top.module
    return '%s%s' % (name, ' [%s]' % path if path else '')

  views = scope_views(session, depth, label)
  views.append(('Power network', [session.power_network_geometry()]))
  start = 0
  if( an is not None ):
    viol = [v for v in an.violations if v.code!='SIGNAL_NOT_FOUND']
    start = viol[0].start if viol else 0
  data = {'fs': session.fs_per_tick, 'end': session.end_time(), 'start': start, 'tracks': {}, 'events': [],
          'stateFill': {k: v for k, v in STATE_FILL.items() if k is not None},
          'stateText': {k: v for k, v in STATE_TEXT.items()},
          'isoFill': {k: v for k, v in ISO_FILL.items() if k is not None},
          'tlColors': TIMELINE_COLORS, 'stateKeys': []}
  if( an is not None ):
    for key, tk in an.tracks.items():
      if( tk.kind=='signal' ):
        continue
      data['tracks'][key] = {'t': tk.times, 'v': tk.values}
      if( tk.kind in ('domain', 'iso', 'pst', 'pstate', 'switch') ):
        data['stateKeys'].append(key)
    data['events'] = an.event_times()
  parts = ['<!DOCTYPE html><html lang="ja"><head><meta charset="utf-8"><title>%s</title><style>%s</style></head><body>'
           % (escape(title), _CSS)]
  banner = ''
  if( getattr(session, 'pseudo', None) is not None ):
    banner = ('<div class="pseudo">PSEUDO WAVEFORM: generated from the UPF%s without simulation '
              '(scenario: %s). The control sequence is derived from the UPF; see "Pseudo scenario" below.</div>'
              % (' + RTL' if session.design is not None else '', escape(_disp(session.pseudo.scenario_name) or 'auto')))
  parts.append('<header><h1>%s</h1>%s<pre>%s</pre><pre>generated %s by UPF Power Viewer (upfview, intentview %s)</pre></header><main>'
               % (escape(title), banner, escape(session.summary()), datetime.datetime.now().strftime('%Y-%m-%d %H:%M'),
                  __version__))
  if( an is not None ):
    parts.append('<div class="bar"><span class="tlabel" id="tlabel">t = 0</span>'
                 '<button onclick="step(-1)">&#9664; prev event</button><input type="range" id="tslider" min="0" max="%d" value="0">'
                 '<button onclick="step(1)">next event &#9654;</button></div>' % max(session.end_time(), 1))
  else:
    parts.append('<input type="range" id="tslider" min="0" max="1" value="0" style="display:none"><span id="tlabel"></span>')
  parts.append('<section><h2>Schematic (UPF cells inferred on domain boundaries)</h2><div class="legend">'
               '<span><b style="color:#1E8E3E">&#9472;</b> clock</span><span><b style="color:#1F5FBF">&#9473;</b> data / bus</span>'
               '<span><b>&#9472;</b> reset / control</span><span>ISO 0 = AND clamp-0, ISO 1 = OR clamp-1 (orange = clamping)</span>'
               '<span>LS = level shifter</span><span>PSW / RET badges = power switch / retention</span>'
               '<span>purple tags = nets used by UPF cells</span></div><div class="tabs">')
  for i, (name, _) in enumerate(views):
    parts.append('<button onclick="showView(%d)">%s</button>' % (i, escape(name)))
  parts.append('</div>')
  parts.append('<div class="schbar"><b>Zoom</b>'
               '<button onclick="schZoom(1/SCH.step)" title="zoom the diagram out (-)">&minus;</button>'
               '<span class="zp" id="schzp">100%</span>'
               '<button onclick="schZoom(SCH.step)" title="zoom the diagram in (+)">+</button>'
               '<button onclick="schFit()" title="whole diagram in the box (0)">Fit</button>'
               '<button onclick="schFitWidth()" title="diagram width = box width">Fit width</button>'
               '<button onclick="schSet(1)" title="actual size">100%</button>'
               '<label title="the box shrinks / grows with the zoomed diagram, so zooming out moves the timeline up">'
               '<input type="checkbox" id="schauto" checked onchange="schAutoChanged()">Auto height</label>'
               + depth_bar_html(views, depth) +
               '<span class="hint">only the diagram is scaled &middot; Ctrl+wheel: zoom &middot; drag: pan &middot; '
               'drag the bottom-right corner of the box: maximum height &middot; keys + / - / 0'
               + (' &middot; [ / ]: depth' if depth_bar_html(views, depth) else '') + '</span></div>')
  parts.extend(view_divs_html(views, colors, True))
  parts.append('</section>')
  if( an is not None ):
    parts.append('<section><h2>Power timeline (click to move the cursor)</h2><div class="scroll">%s</div></section>'
                 % render_timeline_svg(an, lambda t, d=3: fmt(t, d), width=1400))
    parts.append('<section><h2>State at cursor</h2><table><tr><th>kind</th><th>object</th><th>state</th></tr>'
                 '<tbody id="statebody"></tbody></table></section>')
  upf_html, upf_data = _upf_section(session)
  parts.append(upf_html)
  issues = session.all_issues()
  rows = []
  for r in issues:
    t = r['time']
    tcell = '<td class="t" data-t="%d">%s</td>' % (t, fmt(t)) if t is not None else '<td>-</td>'
    cls = {'error': 'err', 'warning': 'warn'}.get(r['severity'], 'info')
    rows.append('<tr class="%s">%s<td>%s</td><td>%s</td><td>%s</td><td>%s</td></tr>'
                % (cls, tcell, escape(r['severity']), escape(r['source']), escape(r['code']), escape(r['message'])))
  parts.append('<section><h2>Findings (%d)</h2><table><tr><th>time</th><th>severity</th><th>source</th><th>code</th>'
               '<th>message</th></tr>%s</table></section>' % (len(issues), ''.join(rows) or '<tr><td colspan=5>none</td></tr>'))
  parts.extend(_pseudo_sections(session, fmt))
  parts.extend(_coverage_sections(session, fmt))
  drows = []
  for dom in pi.domains.values():
    power, ground = session.network.domain_nets(dom)
    v = session.network.domain_voltage(dom)
    isos, rets, lss = pi.strategies_of(dom.name)
    drows.append([escape(dom.name), escape(dom.scope or '<top>'), escape(', '.join(r or '<top>' for r in dom.roots())),
                  escape(dom.supply.get('primary', '')), escape('%s / %s' % (power, ground)),
                  '%.2f V' % v if v is not None else '-', 'yes' if session.network.domain_switchable(dom) else 'no',
                  escape(session.network.domain_switch(dom)),
                  escape(', '.join(i.name for i in isos)), escape(', '.join(r.name for r in rets)),
                  escape(', '.join(s.name for s in lss)), escape(dom.loc.short())])
  parts.append('<section><h2>Power domains</h2>%s</section>' % _table(
    ['domain', 'scope', 'elements', 'primary supply', 'power / ground net', 'voltage', 'switchable', 'switch',
     'isolation', 'retention', 'level shifter', 'source'], drows))
  if( session.plan.crossings ):
    prow = []
    for c in session.plan.crossings:
      cells = '<br>'.join('%s %s (%s%s)' % (x.kind, escape(x.name), x.placement,
                                            ', clamp %s' % x.clamp if x.kind=='ISO' else '') for x in c['cells'])
      prow.append([escape('%s/%s' % (c['inst'], c['port'])), escape(c['dir']), escape(c['comment'] or ''),
                   str(c['width']) if c['width'] is not None else '?', _polarity(c['port']), escape(c['domain']),
                   escape(', '.join(c['peers'])), escape(c['net']), cells])
    parts.append('<section><h2>Domain boundary ports (UPF-aware pin table)</h2>%s</section>' % _table(
      ['signal', 'direction', 'description (RTL comment)', 'width', 'polarity', 'domain', 'connected domains', 'net',
       'inferred cells'], prow))
  if( an is not None ):
    srows = []
    for path, usage in an.logic_refs.items():
      res = an.resolved.get(path)
      srows.append([escape(path), escape('; '.join(usage)), escape(res[0] if res else 'NOT FOUND'),
                    'ok' if res else '<b style="color:#c00">missing</b>'])
    parts.append('<section><h2>UPF signal mapping (wave scope: <code>%s</code>)</h2>%s</section>'
                 % (escape(an.resolver.top or '<root>'), _table(['UPF reference', 'usage', 'waveform variable', 'status'], srows)))
  parts.append('<section><h2>UPF files</h2><ul>%s</ul></section>' % ''.join('<li><code>%s</code></li>' % escape(_disp(f)) for f in pi.files))
  parts.append('</main><script type="application/json" id="upfdata">%s</script>'
               '<script type="application/json" id="upfeff">%s</script><script>%s%s%s</script></body></html>'
               % (json.dumps(data).replace('</', '<\\/'), json.dumps(upf_data).replace('</', '<\\/'), _SCH_JS, _UPF_JS,
                  _JS if an is not None else ''))
  return '\n'.join(parts)


def _disp( path ):
  from ..session import display_path
  return display_path(path)


def _tcell( t, fmt ):
  if( t is None ):
    return '<td>-</td>'
  return '<td class="t" data-t="%d">%s</td>' % (t, escape(fmt(t)))


def _pseudo_sections( session, fmt ):
  ps = getattr(session, 'pseudo', None)
  if( ps is None ):
    return []
  rows = []
  for t, cmd, act, sv, line in ps.step_rows():
    cls = 'cmd' if cmd else 'act'
    rows.append('<tr class="%s">%s<td>%s</td><td>%s</td><td><code>%s</code></td><td>%s</td></tr>'
                % (cls, _tcell(t, fmt), escape(cmd), escape(act), escape(sv), line or ''))
  out = ['<section><h2>Pseudo scenario (疑似シナリオ: %s)</h2>'
         '<p>Each scenario command is expanded from the UPF into the power-down sequence '
         '(isolation on &rarr; retention save &rarr; switch off &rarr; ack) or the power-up sequence '
         '(switch on &rarr; ack &rarr; restore &rarr; isolation off). Multi-domain changes go through legal PST states '
         'only. Click a time to move the cursor.</p>'
         '<table><tr><th>time</th><th>scenario command</th><th>generated action</th><th>signal = value</th>'
         '<th>line</th></tr>%s</table>' % (escape(_disp(ps.scenario_name) or 'auto'), ''.join(rows))]
  out.append('<details><summary>scenario text</summary><pre>%s</pre></details>' % escape(ps.scenario_text))
  out.append('<details><summary>expanded scenario (one line per signal change, editable)</summary><pre>%s</pre></details>'
             % escape(ps.expanded_text()))
  out.append('</section>')
  return out


def _coverage_sections( session, fmt ):
  states, trans = getattr(session, 'coverage', ([], []))
  if( not states and not trans ):
    return []
  srows = []
  for st in states:
    hit = '<td class="hit">%d</td>' % st.hits if st.hits else '<td class="miss">0</td>'
    srows.append('<tr><td>%s</td><td>%s</td><td>%s%s</td>%s%s<td>%s</td></tr>'
                 % (escape(st.kind), escape(st.obj), escape(st.state), '' if st.defined else ' (not declared)', hit,
                    _tcell(st.first, fmt), escape(fmt(st.dwell)) if st.hits else '-'))
  trows = []
  for tr in trans:
    if( tr.legal is None ):
      decl = '-'
    elif( tr.legal ):
      decl = 'legal (%s)' % ', '.join(tr.rules)
    else:
      decl = '<b style="color:#c00">illegal (%s)</b>' % ', '.join(tr.rules)
    trows.append('<tr><td>%s</td><td>%s &rarr; %s</td><td>%d</td>%s<td>%s</td></tr>'
                 % (escape(tr.obj), escape(tr.frm), escape(tr.to), tr.count, _tcell(tr.first, fmt), decl))
  hit = sum(1 for x in states if x.defined and x.hits)
  tot = sum(1 for x in states if x.defined)
  return ['<section><h2>Power state coverage (%d / %d declared states entered)</h2>'
          '<table><tr><th>kind</th><th>object</th><th>state</th><th>entered</th><th>first</th><th>time in state</th></tr>'
          '%s</table><h2 style="margin-top:14px">State transitions</h2><table><tr><th>object</th><th>transition</th>'
          '<th>count</th><th>first</th><th>declared (describe_state_transition)</th></tr>%s</table></section>'
          % (hit, tot, ''.join(srows), ''.join(trows) or '<tr><td colspan=5>none</td></tr>')]


def write_report( session, path, title=None, depth=1 ):
  with open(path, 'w', encoding='utf-8') as fh:
    fh.write(build_report(session, title, depth))
  return path
