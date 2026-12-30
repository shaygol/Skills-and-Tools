#!/usr/bin/env python3
"""Build a single self-contained jobs.html from the pre-filter output and the verdicts.

    python build_results_page.py --prefilter DIR/prefilter.json [--verdicts DIR/verdicts.json] [--postings DIR/postings] --out jobs.html [--title "..."]
                                 [--applications <jobs folder>/Applications/applications.json]
    python build_results_page.py --applications <jobs folder>/Applications/applications.json --out applications.html

With --applications (written by track.py) the page gets an Applications tab: every tracked application
with its status, when and how it was sent, to whom, the resume copy that was sent, and the next step
(highlighted when due, counted from the day the page is opened). Shortlist rows whose job ID is tracked show
the application status. Without --prefilter the page holds the Applications tab only.

verdicts.json (written by the model after ranking) maps job ID to
{"verdict": "High|Medium|Low", "reason": "one line"} plus "check_days": true on a High row whose office days are not confirmed, and, optionally, "strengths", "gaps",
"question" and "notes" (a string or a list of strings each). Rows without a verdict show the
pre-filter status. Clicking a row expands it: the assessment, the listing facts and the full
posting text (read from --postings, by default the "postings" folder next to prefilter.json).
The page is local, has no network calls, and renders posting text as plain text only.
"""
import argparse, html as html_mod, json, os, re, sys, urllib.parse

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import postings_io
from _common import check_match_levels, refuse_inside_skill

PAGE = r"""<!doctype html><html lang="en"><meta charset="utf-8"><title>__TITLE__</title>
<meta name="viewport" content="width=device-width,initial-scale=1">
<style>
:root{--bg:#fff;--fg:#1b1f24;--mut:#59636e;--line:#d8dee4;--soft:#e4eeff;--high:#156e2f;--medium:#7f5200;--low:#57606a;--other:#0860ca}
@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--bg:#0d1117;--fg:#e6edf3;--mut:#9aa4b8;--line:#30363d;--soft:#1f2d47;--high:#3fb950;--medium:#d29922;--low:#9198a1;--other:#58a6ff}}
:root[data-theme="dark"]{--bg:#0d1117;--fg:#e6edf3;--mut:#9aa4b8;--line:#30363d;--soft:#1f2d47;--high:#3fb950;--medium:#d29922;--low:#9198a1;--other:#58a6ff}
:root{--on:#fff}:root[data-theme="dark"]{--on:#0d1117}@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--on:#0d1117}}
:root{color-scheme:light dark}:root[data-theme="light"]{color-scheme:light}:root[data-theme="dark"]{color-scheme:dark}
body{font:14px/1.45 system-ui,sans-serif;margin:0;min-height:100vh;background-color:var(--bg);background-image:linear-gradient(135deg,var(--bg) 45%,var(--soft));background-attachment:fixed;color:var(--fg);scrollbar-color:var(--line) transparent;accent-color:var(--other)}
::selection{background:color-mix(in srgb,var(--other) 28%,transparent);color:var(--fg)}
@media(prefers-reduced-motion:reduce){*{transition:none!important}}
header{padding:16px 20px;border-bottom:1px solid var(--line);position:relative;background:transparent}
#theme{position:absolute;top:14px;right:20px}h1{font-size:18px;margin:0 0 4px}
.sub{color:var(--mut);font-size:13px}
.bar{display:flex;gap:8px;flex-wrap:wrap;padding:12px 20px;align-items:center;background:transparent;border-bottom:1px solid var(--line);margin-bottom:6px}
button,input,select{font:inherit;color:inherit;background:var(--bg);border:1px solid var(--line);border-radius:6px;padding:5px 10px;min-height:32px;box-sizing:border-box;transition:border-color .12s ease,color .12s ease,background .12s ease}
button,select{cursor:pointer}button:hover,select:hover{border-color:var(--other)}
button.on{border-color:var(--fg);font-weight:600}input{min-width:220px}
.bar button,.count,td.d,td[data-label="Years asked"]{font-variant-numeric:tabular-nums}
table{border-collapse:collapse;width:100%}th,td{text-align:left;padding:8px 10px;border-bottom:1px solid var(--line);vertical-align:top}
th{position:sticky;top:0;z-index:1;background-color:var(--bg);background-image:linear-gradient(135deg,var(--bg) 45%,var(--soft));background-attachment:fixed;box-shadow:inset 0 -1px var(--line);white-space:nowrap;font-size:12px;color:var(--mut)}
.tag{display:inline-block;padding:1px 8px;border-radius:10px;border:1px solid currentColor;font-size:12px;font-weight:600;white-space:nowrap}
.High{color:var(--high)}.High.days{border-style:dashed}.Medium{color:var(--medium)}.Low{color:var(--low)}.Other{color:var(--other)}
td.n{max-width:520px;color:var(--mut)}a{color:var(--other);text-underline-offset:3px;text-decoration-thickness:1px}.wrap{overflow-x:auto}
tr.row{cursor:pointer}tr.row:hover td{background:color-mix(in srgb,var(--line) 20%,transparent)}
td.tw{width:28px;padding:7px 0 0 8px}
button.xp{display:inline-flex;align-items:center;justify-content:center;gap:6px;width:28px;height:28px;padding:0;border:1px solid transparent;background:transparent;color:var(--mut);border-radius:6px;cursor:pointer}
button.xp:hover{border-color:var(--line);color:var(--fg)}button.xp svg{flex:none;transition:transform .15s ease-out}button.xp[aria-expanded="true"] svg{transform:rotate(90deg)}button.xp .xl{display:none}
@media(prefers-reduced-motion:reduce){button.xp svg{transition:none}}
.why2{color:var(--mut);font-size:13px;margin-top:3px;max-width:62ch;display:-webkit-box;-webkit-line-clamp:2;-webkit-box-orient:vertical;overflow:hidden;unicode-bidi:plaintext}
td.loc{max-width:240px}td.lnk{white-space:nowrap}.cm-inline{font-size:12px;color:var(--mut);margin-top:2px}
.grp{display:inline-flex;align-items:center;gap:6px;flex-wrap:wrap}.gl{font-size:12px;color:var(--mut);margin-right:2px}
.bar input[type=search]{width:320px}
.morebtn{padding:5px 10px;border:1px solid var(--line);border-radius:6px;font-size:13px;color:var(--fg);cursor:pointer;white-space:nowrap}
.morebtn::after{content:" ▾";color:var(--mut)}.morebtn[aria-expanded="true"]::after{content:" ▴"}
.morein{flex-basis:100%;display:flex;flex-wrap:wrap;align-items:center;gap:8px 18px;padding-top:4px}
.count{display:flex;flex-wrap:wrap;align-items:baseline;gap:2px 16px}
details.legend summary{cursor:pointer;color:var(--other)}details.legend[open]{flex-basis:100%}
details.legend dl{display:grid;grid-template-columns:max-content 1fr;gap:3px 14px;margin:8px 0 6px;max-width:820px;color:var(--fg)}details.legend dt{font-weight:600}details.legend dd{margin:0;color:var(--mut)}
.tag.conn{color:var(--mut);font-weight:500}
.sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0);clip-path:inset(50%);white-space:nowrap}
@media(min-width:1000px){.wrap{overflow:visible}}tr.det>td{padding:4px 20px 18px 34px;background:color-mix(in srgb,var(--line) 18%,transparent)}
.det h2{font-size:12px;text-transform:uppercase;letter-spacing:.04em;color:var(--mut);margin:14px 0 4px}
.det ul{margin:0;padding-left:18px}.det dl{display:grid;grid-template-columns:max-content 1fr;gap:2px 14px;margin:0}
.det dt{color:var(--mut)}.det dd{margin:0}.desc.post p{margin:0 0 10px}.desc.post h4{margin:14px 0 4px;font-size:13px}.desc.post ul{margin:0 0 10px;padding-left:20px}.desc.post li{margin:2px 0}.desc{white-space:pre-wrap;max-width:900px;max-height:560px;overflow:auto;border:1px solid var(--line);border-radius:6px;padding:10px 12px;margin-top:4px}
.q{border-left:3px solid var(--medium);padding-left:8px}
.acts{display:flex;gap:6px;flex-wrap:wrap;margin:10px 0 4px}
.acts button{font-size:12px;padding:4px 9px;cursor:pointer}
.acts button:hover{border-color:var(--other);color:var(--other)}
.det div,.det li,.det dd,td.n,td.u{unicode-bidi:plaintext}
:root{--due:#cf222e}:root[data-theme="dark"]{--due:#ff7b72}@media(prefers-color-scheme:dark){:root:not([data-theme="light"]){--due:#ff7b72}}
.tabs{display:flex;gap:4px;padding:10px 20px 0;border-bottom:1px solid var(--line)}
.tabs button{border:1px solid transparent;border-bottom:none;border-radius:6px 6px 0 0;margin-bottom:-1px;padding:6px 14px}
.tabs button.on{border-color:var(--line);background:var(--bg);font-weight:600}
.st{margin-left:6px;font-weight:500}td.d{white-space:nowrap}.due{color:var(--due);font-weight:600}.mut{color:var(--mut)}
.tl{list-style:none;padding-left:0!important}.tl li{padding:2px 0}.tl b{font-weight:600;display:inline-block;min-width:92px;color:var(--mut)}
.chips,.det-btn,.pk span,.sub .brief{display:none}.pk{display:inline-flex;align-items:center;gap:6px;min-height:22px;padding-top:1px;cursor:pointer}.count{padding:0 20px 6px;color:var(--mut);font-size:13px}
:focus-visible{outline:2px solid var(--other);outline-offset:2px}
[hidden]{display:none!important}td.vhide{display:none}
@media(hover:none){tr.row:hover td{background:none}}
#toast{position:fixed;left:12px;right:12px;bottom:12px;z-index:9;display:flex;align-items:center;gap:12px;background:var(--fg);color:var(--bg);border-radius:10px;padding:8px 8px 8px 14px}
#toast[hidden]{display:none}#toast button{margin-left:auto;background:transparent;color:inherit;border:1px solid currentColor;min-height:44px}
.acts button.rej{color:var(--due)}
button.pin{display:inline-flex;align-items:center;justify-content:center;min-width:32px;min-height:32px;padding:4px;border:none;background:transparent;color:var(--mut);cursor:pointer}
button.pin[aria-pressed="true"]{color:var(--medium)}
@media(min-width:721px){.comcol,td.comcell,.whycol,td.whycell{display:none}td.pincell{width:40px;padding:4px 4px 0}}
.acts button.pinact{display:inline-flex;align-items:center;gap:6px}
.acts button.pinact[aria-pressed="true"]{color:var(--medium)}
.stack-tags{display:flex;flex-wrap:wrap;gap:4px}.stack-tags span{font-size:12px;border:1px solid var(--line);border-radius:10px;padding:0 7px;color:var(--mut)}
details.full summary{cursor:pointer;color:var(--mut);margin-top:14px;font-weight:600}
th[aria-sort]{cursor:pointer}th[aria-sort]:hover{color:var(--fg)}
th[aria-sort="ascending"]::after,th[aria-sort="descending"]::after{content:"";display:inline-block;margin-left:6px;vertical-align:middle;border:4px solid transparent}
th[aria-sort="ascending"]::after{border-bottom:5px solid currentColor;border-top:0}th[aria-sort="descending"]::after{border-top:5px solid currentColor;border-bottom:0}
/* Print: light colors, no controls, opened rows kept whole. */
@media print{:root,:root[data-theme]{--bg:#fff!important;--fg:#000!important;--mut:#333!important;--line:#bbb!important;--other:#000!important}
 #theme,#toast,.tabs,.bar,.acts,#pickBtn,button.pin,.pincol,td.pincell,button.xp,details.legend{display:none!important}
 body{font-size:11px}tr.det{break-inside:avoid}.desc{max-height:none;overflow:visible}}
/* Phones: each row is a card. The verdict is a pill, the title leads, filters stay in view. */
@media(max-width:720px){
 *{box-sizing:border-box}
 header{display:flex;align-items:center;flex-wrap:wrap;gap:2px 10px;padding:10px 14px}
 h1{order:1;flex:1;font-size:17px;margin:0}
 #theme{position:static;order:2;min-height:44px}
 header .sub{order:3;flex:0 0 100%}
 .sub .full{display:none}.sub .brief{display:inline}
 .bar{flex-wrap:wrap;gap:8px;padding:10px 14px 4px}
 .bar input,.bar input[type=search]{order:-1;flex:1 1 100%;width:auto;min-width:0;min-height:44px;font-size:16px}
 .bar button{min-height:44px;border-radius:999px;padding:6px 14px}
 .bar button.zero:not(.on){display:none}
 .grp.v{flex:1 1 100%;flex-wrap:nowrap;overflow-x:auto;scrollbar-width:none;margin:0 -14px;padding:0 36px 2px 14px;-webkit-mask-image:linear-gradient(to right,black 88%,transparent);mask-image:linear-gradient(to right,black 88%,transparent)}
 .grp.v::-webkit-scrollbar{display:none}.grp.v .gl{display:none}.grp.v button{flex:none}
 details.more{flex:1 1 100%}
 details.more>summary{display:inline-flex;align-items:center;min-height:44px;padding:0 16px;border:1px solid var(--line);border-radius:999px}
 details.more[open]>summary{border-color:var(--fg);font-weight:600}
 .morein{flex-direction:column;align-items:flex-start;gap:10px;margin-top:10px}
 .bar select.sortsel{min-height:44px;font-size:16px}
 .count{padding:4px 14px 6px}
 details.legend dl{grid-template-columns:1fr}details.legend dd{margin-bottom:6px}
 .why2,.cm-inline{display:none}
 .tabs{padding:8px 14px 0;overflow-x:auto;scrollbar-width:none;border-bottom:none;box-shadow:inset 0 -1px 0 var(--line)}
 .tabs::-webkit-scrollbar{display:none}
 .tabs button{flex:none;white-space:nowrap;min-height:44px}
 .tabs button.on{margin-bottom:0;border-bottom:1px solid var(--bg);position:relative;z-index:1}
 .wrap{overflow:visible}
 thead{display:none}
 table,tbody,td{display:block;width:100%}
 tr{display:block}
 tr.row{display:flex;flex-wrap:wrap;align-items:center;gap:6px 0;border:1px solid var(--line);border-radius:12px;margin:12px;padding:12px 14px;background:var(--bg)}
 tr.row[data-v="High"]{border-color:var(--high)}
 tr.row[data-v="Medium"]{border-color:var(--medium)}
 tr.row:has(+tr.det){margin-bottom:0;border-radius:12px 12px 0 0;border-bottom-color:var(--line)}
 tr.row td{border:none;padding:0;max-width:none;width:auto}
 tr.row td.tw{display:none}
 #sl tr.row td[data-label]::before{content:none}
 #sl tr.row td[data-label="Match"]{order:1;display:block}
 #sl tr.row td[data-label="Commute"]{order:2;margin-left:8px;font-size:12.5px;color:var(--mut)}
 #sl tr.row td[data-label="Score"]{order:3;margin-left:8px;font-size:12.5px;font-variant-numeric:tabular-nums}
 #sl tr.row td[data-label="Score"]::after{content:"/10";font-weight:400;color:var(--mut)}
 #sl tr.row td[data-label="Pick"],#pickBtn{display:none!important}
 #sl tr.row td[data-label="Pin"]{order:4;margin-left:auto}
 .acts button.pinact{display:none}
 button.pin{min-width:44px;min-height:44px}
 #sl tr.row td[data-label="Role"]{order:5;width:100%;margin-top:4px;font-size:17px;font-weight:700;line-height:1.3}
 #sl tr.row td[data-label="Company"]{order:6;width:100%;color:var(--mut);font-size:14px}
 #sl tr.row td[data-label="Location / mode"]{order:7;width:100%;margin-top:6px;color:var(--mut)}
 #sl tr.row td[data-label="Years asked"]{order:8;width:100%;color:var(--mut)}
 #sl tr.row td[data-label="Years asked"]::before{content:"Years asked: ";display:inline}
 #sl tr.row.o td[data-label="Why"]{display:block;-webkit-line-clamp:unset}
 #sl tr.row td[data-label="Why"]{order:9;width:100%;margin-top:6px;color:var(--fg);display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}
 #sl tr.row td[data-label="Link"]{order:10;width:100%;margin-top:12px;display:flex;gap:8px}
 #sl tr.row td[data-label="Link"] a{flex:1;display:flex;align-items:center;justify-content:center;min-height:44px;background:var(--other);color:var(--on);border-radius:8px;padding:0 12px;font-weight:600;text-decoration:none}
 #sl tr.row td[data-label="Link"] a:empty{display:none}
 #ap tr.row{display:flex;flex-wrap:wrap;gap:4px 0}
 #ap tr.row td{width:100%;border:none;padding:0}
 #ap tr.row td.tw{display:block;order:6;width:100%;margin-top:10px;padding:0}
 #ap button.xp{width:auto;height:auto;min-height:44px;padding:0 16px;border-color:var(--line)}#ap button.xp .xl{display:inline}
 #ap tr.row td[data-label]::before{content:attr(data-label) ": ";color:var(--mut);font-weight:400}
 #ap tr.row td.tw::before{content:none}
 #ap tr.row td[data-label="Status"]{order:1;width:auto}
 #ap tr.row td[data-label="Status"]::before,#ap tr.row td[data-label="Role"]::before,#ap tr.row td[data-label="Company"]::before{content:none}
 #ap tr.row td[data-label="Role"]{order:2;margin-top:6px;font-size:17px;font-weight:700;line-height:1.3}
 #ap tr.row td[data-label="Company"]{order:3;color:var(--mut);font-size:14px}
 #ap tr.row td[data-label="Next step"]{order:4;margin-top:8px}
 #ap tr.row td.nil{display:none}
 #ap tr.row td[data-label="Applied"],#ap tr.row td[data-label="Sent via"],#ap tr.row td[data-label="To"],#ap tr.row td[data-label="Resume sent"],#ap tr.row td[data-label="Updated"]{order:5;color:var(--mut);font-size:13px}
 .det-btn{display:inline-block;flex:0 0 124px;min-height:44px}
 .chips{display:flex;flex-wrap:wrap;gap:5px;margin-top:6px}
 .chips span{font-size:12px;border:1px solid var(--line);border-radius:10px;padding:0 8px;color:var(--mut)}
 tr.det{margin:0 12px 12px;border:1px solid var(--line);border-top:none;border-radius:0 0 12px 12px;background:var(--bg)}
 tr.det[data-v="High"]{border-color:var(--high)}
 tr.det[data-v="Medium"]{border-color:var(--medium)}
 tr.det>td{display:flex;flex-direction:column;padding:6px 14px 14px;background:none}
 .acts{order:90}details.full{order:99}
 .acts button{flex:1 1 40%;min-height:44px}
 .acts button.rej{flex:1 1 100%;margin-top:10px}
 .det dl{grid-template-columns:1fr}.det dd{margin-bottom:4px}
 .desc{max-height:none}
 details.full summary{min-height:44px;line-height:44px}
 #sl tr.row td,#ap tr.row td{overflow-wrap:anywhere}
}
</style>
<header><button id="theme" type="button"></button><h1>__TITLE__</h1><div class="sub" id="sub"></div></header>
<div id="toast" hidden></div><div id="live" class="sr" role="status" aria-live="polite"></div>
<div class="tabs" id="tabs" role="tablist" aria-label="Views" hidden></div>
<main>
<section id="sl" role="tabpanel"><div class="bar" id="bar"></div>
<div class="count" id="count"><span id="countText"></span><details class="legend"><summary>What the labels mean</summary><dl id="legendList"></dl></details></div>
<div class="wrap"><table><thead><tr id="head"><th></th></tr></thead><tbody id="body"></tbody></table></div></section>
<section id="ap" role="tabpanel" hidden><div class="bar" id="apbar"></div>
<div class="wrap"><table><thead><tr id="aphead"><th></th></tr></thead><tbody id="apbody"></tbody></table></div></section>
</main>
<script>
const DATA=__DATA__;
if(location.search.includes("embed=1")){document.documentElement.classList.add("embed");const h=document.querySelector("header");if(h)h.hidden=true;const tb=document.getElementById("tabs");if(tb)tb.style.display="none"}
(()=>{const root=document.documentElement,btn=document.getElementById("theme");
 const sys=()=>matchMedia("(prefers-color-scheme: dark)").matches?"dark":"light";
 let t=null;try{t=localStorage.getItem("shortlist-theme")}catch(e){}
 const apply=()=>{const cur=t||sys();root.dataset.theme=cur;const lbl="Switch to "+(cur==="dark"?"light":"dark")+" mode";btn.innerHTML=cur==="dark"?'<span aria-hidden="true">\u2600</span> Light':'<span aria-hidden="true">\u263E</span> Dark';btn.title=lbl;btn.setAttribute("aria-label",lbl)};
 btn.onclick=()=>{t=(t||sys())==="dark"?"light":"dark";try{localStorage.setItem("shortlist-theme",t)}catch(e){}apply()};apply();
 // Inside the jobs hub the hub's theme wins; it is not saved as this page's own choice.
 addEventListener("message",e=>{const d=e.data;if(e.source===parent&&d&&d.type==="jobs-hub-theme"&&(d.theme==="dark"||d.theme==="light")){t=d.theme;apply()}});
 if(parent!==window)parent.postMessage({type:"jobs-hub-theme-request"},"*")})();
const LIVE=window.__JOBKIT_LIVE__||null;
const IS_LIVE=Boolean(LIVE&&typeof LIVE.post==="function");
if(IS_LIVE&&parent===window&&typeof LIVE.connect==="function"){try{LIVE.connect()}catch(e){}}
const cols=[["Pick",null],["Pin",null,"pincol"],["Match","v","vcol"],["Score","score"],["Role","title"],["Company","company"],["Location / mode","loc"],["Commute","commute","comcol"],["Years asked","years"],["Why","why","whycol"],["Link",null]];
const pins=new Set();try{JSON.parse(localStorage.getItem("shortlist-pins")||"[]").forEach(x=>pins.add(x))}catch(e){}
function savePins(){try{localStorage.setItem("shortlist-pins",JSON.stringify([...pins]))}catch(e){}}
const localDismissed=new Set();if(!IS_LIVE){try{JSON.parse(localStorage.getItem("shortlist-dismissed")||"[]").forEach(x=>localDismissed.add(x))}catch(e){}}
function saveLocalDismissed(){try{localStorage.setItem("shortlist-dismissed",JSON.stringify([...localDismissed]))}catch(e){}}
DATA.rows.forEach(r=>{if(!IS_LIVE&&localDismissed.has(r.id)&&r.v!=="Dismissed"){r.orig_v=r.v;r.v="Dismissed"}});
function starSvg(on){const NS="http://www.w3.org/2000/svg",v=document.createElementNS(NS,"svg");v.setAttribute("viewBox","0 0 24 24");v.setAttribute("width","20");v.setAttribute("height","20");v.setAttribute("aria-hidden","true");
 const p=document.createElementNS(NS,"path");p.setAttribute("d","M12 2.5l3.1 6.3 6.9 1-5 4.9 1.2 6.9L12 18.3l-6.2 3.3L7 14.7 2 9.8l6.9-1z");p.setAttribute("fill",on?"currentColor":"none");p.setAttribute("stroke","currentColor");p.setAttribute("stroke-width","2");p.setAttribute("stroke-linejoin","round");v.appendChild(p);return v}
function pinBtn(r){const on=pins.has(r.id),b=document.createElement("button");b.type="button";b.className="pin";b.dataset.fk="p:"+r.id;b.setAttribute("aria-pressed",on?"true":"false");b.setAttribute("aria-label",(on?"Unpin ":"Pin ")+r.title);b.title=on?"Unpin":"Pin";b.appendChild(starSvg(on));
 b.onclick=e=>{e.stopPropagation();on?pins.delete(r.id):pins.add(r.id);savePins();render()};return b}
const vlabel=r=>r.days?"High \u00b7 check days":r.v==="Seen (Low)"?"Low":r.v;
const vmatch=(r,f)=>f==="All"?r.v!=="Dismissed":f==="Low"?(r.v==="Low"||r.v==="Seen (Low)"):r.v===f;
const fmatch=r=>vmatch(r,filter)&&(cf==="All"||r.commute===cf)&&(!q||(r.title+" "+r.company+" "+r.why+" "+r.loc+" "+(r.desc||"")).toLowerCase().includes(q));
let filter="All",cf="All",q="",sortKey="rank",dir=1;const open=new Set(),picked=new Set();
const order={High:0,Medium:2,"To rank":3,Low:4,Unread:5,"In progress":6,"Seen (Low)":7,Dismissed:8},vorder=r=>r.v==="High"&&r.days?1:order[r.v]??9;
DATA.rows.forEach((r,i)=>{r.rank=vorder(r)*1000-(r.score??0)*10+i*0.001;r.m=r.required?r.matched/r.required:0;});
const cnt=f=>DATA.rows.filter(r=>vmatch(r,f)).length;
setSub(DATA.summary,DATA.brief||DATA.summary);
function setSub(f,b){const e=document.getElementById("sub");e.textContent="";e.appendChild(el("span",f,"full"));e.appendChild(el("span",b,"brief"))}
// One definition per label: the legend and the chip tooltips both read it.
const DEFS={"High":"Required skills match, the level fits, and the location and work mode are workable (rows marked 'check days' still need office-day confirmation).",
 "Medium":"One fixable gap, or a question for the recruiter would settle it.",
 "Low":"A dealbreaker, a gap in a core skill, a level far off, or outside the commute (includes prior runs).",
 "To rank":"Sorted by the pre-filter only; not ranked yet.",
 "Unread":"The full posting text could not be read.",
 "In progress":"Already tracked as an application.",
 "Dismissed":"Dismissed by you (hidden from All and skipped in future triage runs).",
 "Pinned":"Pinning a job floats it to the top of the list in any view.",
 "Score":"0 to 10: required skills matched (less for each gap), level, commute and work mode, and the match level, unless the ranking set its own score.",
 "Near, Train, Far":"Near: your city or a nearby one. Train: a city on your train list. Far: anything else. Unknown: not worked out.",
 "Company policy":"The work mode comes from the company's general policy, not the posting; \"unconfirmed\" means it was read on the web.",
 "Action buttons":"When opened via the local dashboard server (Live), buttons save directly to disk. On file:// they copy a line for the agent and mark it \"not saved\" until pasted."};
{const dl=document.getElementById("legendList");Object.entries(DEFS).forEach(([k,v])=>{dl.appendChild(el("dt",k));dl.appendChild(el("dd",v))})}
const bar=document.getElementById("bar");
const chip=(text,key,val,set,zero)=>{const b=el("button",text,zero?"zero":null);b.type="button";b.dataset[key]=val;if(DEFS[val])b.title=DEFS[val];b.onclick=()=>{set();render()};return b};
const group=(id,label,cls)=>{const g=el("div",null,"grp"+(cls?" "+cls:""));g.setAttribute("role","group");g.setAttribute("aria-labelledby",id);const l=el("span",label,"gl");l.id=id;g.appendChild(l);return g};
const s=document.createElement("input");s.type="search";s.setAttribute("aria-label","Search postings");s.placeholder="Search role, company, notes, posting text";s.oninput=e=>{q=e.target.value.toLowerCase();render()};s.onkeydown=e=>{if(e.key==="Escape"&&s.value){e.preventDefault();s.value="";q="";render()}};bar.appendChild(s);
const gv=group("g-verdict","Match","v");
["High","Medium","Low","To rank","All"].forEach(f=>{const n=cnt(f);if(f==="To rank"&&!n)return;gv.appendChild(chip(f+" ("+n+")","f",f,()=>{filter=f},f!=="All"&&!n))});
bar.appendChild(gv);
const ss=document.createElement("select");ss.className="sortsel";ss.setAttribute("aria-label","Sort");
[["Best match","rank",1],["Highest score","score",-1],["Company","company",1],["Role","title",1]].forEach(([n,k,d])=>{const o=document.createElement("option");o.textContent="Sort: "+n;o.value=k+"|"+d;ss.appendChild(o)});
const ssCustom=document.createElement("option");ssCustom.value="custom";ssCustom.hidden=true;ss.appendChild(ssCustom);
ss.onchange=()=>{if(ss.value==="custom")return;const [k,d]=ss.value.split("|");sortKey=k;dir=Number(d);render()};
bar.appendChild(ss);
// Secondary filters (Lists + Commute): toggle button stays in place, panel opens below.
const msum=el("button","More filters","morebtn");msum.type="button";msum.setAttribute("aria-expanded","false");msum.setAttribute("aria-controls","morePane");
const mi=el("div",null,"morein");mi.id="morePane";mi.hidden=true;
msum.onclick=()=>{const on=mi.hidden;mi.hidden=!on;msum.setAttribute("aria-expanded",on?"true":"false")};
const LISTS=["Unread","In progress","Dismissed"];
const gl=group("g-lists","Lists");
LISTS.forEach(f=>{if(f==="Dismissed"){gl.appendChild(chip("Dismissed ("+cnt(f)+")","f",f,()=>{filter=f},!cnt(f)));return}const n=cnt(f);gl.appendChild(chip(f+" ("+n+")","f",f,()=>{filter=f},!n))});
mi.appendChild(gl);
const CM={near:"Near",train:"Train",far:"Far"};DATA.rows.forEach(r=>r.commute=CM[r.commute]||"Unknown");
const gc=group("g-commute","Commute");
["All","Near","Train","Far","Unknown"].forEach(f=>{const n=DATA.rows.filter(r=>r.commute===f).length;if(f==="Unknown"&&!n)return;gc.appendChild(chip(f+(f==="All"?"":" ("+n+")"),"c",f,()=>{cf=f},f!=="All"&&!n))});
mi.appendChild(gc);
bar.appendChild(msum);bar.appendChild(mi);
const pickBtn=document.createElement("button");pickBtn.id="pickBtn";pickBtn.style.marginLeft="auto";pickBtn.hidden=true;
pickBtn.onclick=()=>{const items=DATA.rows.filter(r=>picked.has(r.id)).map(r=>r.title+" @ "+r.company+" ("+r.id+")");
 const txt="Build resumes for: "+items.join("; ");
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(()=>{pickBtn.textContent="Copied "+items.length+"!";announce("Copied. Paste it in the chat with the agent.");setTimeout(()=>updPick(),1500)}).catch(()=>prompt("Copy for Build:",txt))}
 else prompt("Copy for Build:",txt)};
bar.appendChild(pickBtn);
function updPick(){pickBtn.hidden=picked.size===0;pickBtn.textContent="Copy picked for Build ("+picked.size+")"}
const head=document.getElementById("head");
// A sortable heading takes focus, sorts with Enter or Space, and says its state (aria-sort).
function sortable(th,onSort){th.tabIndex=0;th.setAttribute("aria-sort","none");th.onclick=onSort;th.onkeydown=e=>{if(e.key==="Enter"||e.key===" "){e.preventDefault();onSort()}}}
function showSort(headRow,keys,key,d){[...headRow.children].forEach((th,i)=>{const k=keys[i-1];if(k)th.setAttribute("aria-sort",k===key?(d>0?"ascending":"descending"):"none")})}
// Numbers sort highest first on the first click; text sorts A to Z.
const firstDir=k=>k==="score"?-1:1;
cols.forEach(([n,k,cls])=>{const th=document.createElement("th");th.textContent=n;if(cls)th.className=cls;
 if(k==="score")th.title=DEFS.Score;
 if(k)sortable(th,()=>{dir=sortKey===k?-dir:firstDir(k);sortKey=k;render()});
 head.appendChild(th)});
// Keep keyboard focus on the same control when a re-render replaces it.
function keepFocus(fn){const a=document.activeElement,k=a&&a.dataset?a.dataset.fk:null;fn();if(k){const e=[...document.querySelectorAll("[data-fk]")].find(x=>x.dataset.fk===k);if(e)e.focus()}}
const CHEVRON='<svg viewBox="0 0 24 24" width="16" height="16" aria-hidden="true"><path d="M9 6l6 6-6 6" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"/></svg>';
function xpBtn(on,ctrl,fk,name,toggle){const b=document.createElement("button");b.type="button";b.className="xp";b.dataset.fk=fk;
 b.setAttribute("aria-expanded",on?"true":"false");b.setAttribute("aria-controls",ctrl);b.setAttribute("aria-label",(on?"Hide details: ":"Show details: ")+name);
 b.innerHTML=CHEVRON;b.appendChild(el("span",on?"Hide details":"Details","xl"));b.onclick=e=>{e.stopPropagation();toggle()};return b}
const live=document.getElementById("live");
function announce(m){live.textContent="";setTimeout(()=>{live.textContent=m},60)}
function cell(tr,text,cls){const td=document.createElement("td");td.textContent=text;if(cls)td.className=cls;tr.appendChild(td);return td}
function el(tag,text,cls){const e=document.createElement(tag);if(text!=null)e.textContent=text;if(cls)e.className=cls;return e}
const list=x=>x==null||x===""?[]:Array.isArray(x)?x:[x];
function section(box,title,items,cls){items=list(items);if(!items.length)return;box.appendChild(el("h2",title));
 if(items.length===1)box.appendChild(el("div",items[0],cls));else{const ul=el("ul",null,cls);items.forEach(i=>ul.appendChild(el("li",i)));box.appendChild(ul)}}
function copyAction(btn,txt,id,localTag){
 if(localTag){try{const m=JSON.parse(localStorage.getItem("shortlist-pending")||"{}");const prev=m[id];m[id]=localTag;localStorage.setItem("shortlist-pending",JSON.stringify(m));
  toast("Marked "+localTag.replace("*","")+" here. Paste the copied line in chat to save it.",()=>{try{const m2=JSON.parse(localStorage.getItem("shortlist-pending")||"{}");if(prev)m2[id]=prev;else delete m2[id];localStorage.setItem("shortlist-pending",JSON.stringify(m2))}catch(e){}render()})}catch(e){}}
 const done=()=>{const orig=btn.textContent;btn.textContent="Copied!";if(!localTag)announce("Copied. Paste it in the chat with the agent.");setTimeout(()=>{btn.textContent=orig;if(localTag)render()},900)};
 if(navigator.clipboard&&navigator.clipboard.writeText){navigator.clipboard.writeText(txt).then(done).catch(()=>prompt("Paste in chat:",txt))}
 else prompt("Paste in chat:",txt);
}
let toastTimer=null;
function toast(msg,undo){const t=document.getElementById("toast");t.textContent="";t.appendChild(el("span",msg));announce(msg);const u=el("button","Undo");u.type="button";u.onclick=()=>{undo();t.hidden=true};t.appendChild(u);t.hidden=false;clearTimeout(toastTimer);toastTimer=setTimeout(()=>{t.hidden=true},8000)}
function renderPosting(text,box){
 const lines=text.split(/\r?\n/).map(l=>l.trim());let ul=null,para=[];
 const flush=()=>{if(para.length){box.appendChild(el("p",para.join(" ")));para=[]}};
 const isHead=(l,i)=>l.length<=60&&/^[A-Z0-9]/.test(l)&&!/[.,;?!]$/.test(l)&&l.split(" ").length<=8&&!/^[-*\u2022]\s/.test(l)&&(i===0||!lines[i-1])&&lines.slice(i+1).some(Boolean);
 lines.forEach((l,i)=>{
  if(!l){flush();ul=null;return}
  let m;
  if((m=/^#{1,4}\s+(.*)$/.exec(l))){flush();ul=null;box.appendChild(el("h4",m[1]));return}
  if((m=/^[-*\u2022]\s+(.*)$/.exec(l))){flush();if(!ul){ul=el("ul");box.appendChild(ul)}ul.appendChild(el("li",m[1]));return}
  ul=null;
  if(isHead(l,i)){flush();box.appendChild(el("h4",l.replace(/:$/,"")));return}
  para.push(l)});
 flush()}
function shortDesc(desc){if(!desc)return "";const lines=desc.split(/\r?\n/).map(s=>s.trim()).filter(s=>s&&!/^(about the (role|job|team)|job description|overview|position summary):?$/i.test(s));const txt=lines.join(" ").replace(/\s+/g," ").trim();if(txt.length<=340)return txt;const cut=txt.slice(0,340).replace(/\s+\S*$/,"");return cut+"\u2026"}
function livePost(path,body){return LIVE.post(path,body)}
function setDismiss(r,restore){
 const prevV=r.v;
 if(restore){r.v=r.orig_v||"Medium";delete r.orig_v}else{r.orig_v=r.v;r.v="Dismissed";open.delete(r.id);picked.delete(r.id);updPick()}
 r.rank=vorder(r)*1000-(r.score??0)*10;
 if(IS_LIVE){
  render();
  livePost("/api/dismiss",{id:r.id,title:r.title,company:r.company,restore})
   .then(()=>{toast(restore?"Restored (saved).":"Dismissed (saved to Triage/dismissed.json).",()=>setDismiss(r,!restore))})
   .catch(()=>{r.v=prevV;render();toast("Local server offline — refresh or paste in chat.",()=>{})});
 }else{
  if(restore)localDismissed.delete(r.id);else localDismissed.add(r.id);
  saveLocalDismissed();render();
  const cmd=(restore?"Restore: ":"Dismiss: ")+r.title+" @ "+r.company+" ("+r.id+")";
  if(navigator.clipboard&&navigator.clipboard.writeText)navigator.clipboard.writeText(cmd).catch(()=>{});
  toast(restore?"Restored here.":"Dismissed here (paste copied line in chat to save for future runs).",()=>setDismiss(r,!restore));
 }
}
function trackAction(btn,r,status,fallbackCmd,fallbackTag){
 if(!IS_LIVE){copyAction(btn,fallbackCmd,r.id,fallbackTag);return}
 const orig=btn.textContent;btn.disabled=true;btn.textContent="Saving...";
 livePost("/api/track",{id:r.id,title:r.title,company:r.company,link:r.link,status})
  .then(()=>{
   r.app={status,applied:status==="applied"?TODAY:(r.app&&r.app.applied)||"",next:(r.app&&r.app.next)||null};
   try{const m=JSON.parse(localStorage.getItem("shortlist-pending")||"{}");if(m[r.id]){delete m[r.id];localStorage.setItem("shortlist-pending",JSON.stringify(m))}}catch(e){}
   btn.disabled=false;btn.textContent="Saved!";announce("Saved as "+status);
   setTimeout(()=>{btn.textContent=orig;render()},600);
  })
  .catch(()=>{btn.disabled=false;btn.textContent=orig;copyAction(btn,fallbackCmd,r.id,fallbackTag)});
}
function detail(r){const tr=el("tr",null,"det"),td=el("td");tr.id="d-"+r.id;tr.dataset.v=r.v;td.colSpan=cols.length+1;tr.appendChild(td);
 const ab=el("div",null,"acts");
 const ref=r.title+" @ "+r.company+" ("+r.id+")";
 {const b=el("button","Build resume");b.type="button";b.dataset.fk="a:Build resume:"+r.id;b.onclick=e=>{e.stopPropagation();copyAction(b,"Build a resume for: "+ref,r.id,null)};ab.appendChild(b)}
 [["Mark Applied","applied","Track: applied to "+ref,"applied*"],["Mark Screening","screening","Track: screening for "+ref,"screening*"],["Mark Interview","interview","Track: interview for "+ref,"interview*"],["Mark Rejected","rejected","Track: rejected for "+ref,"rejected*"]]
  .forEach(([lbl,st,cmd,tag])=>{const b=el("button",lbl);b.type="button";b.dataset.fk="a:"+lbl+":"+r.id;if(lbl==="Mark Rejected")b.className="rej";b.onclick=e=>{e.stopPropagation();trackAction(b,r,st,cmd,tag)};ab.appendChild(b)});
 {const isDis=r.v==="Dismissed",db=el("button",isDis?"Restore":"Dismiss");db.type="button";db.dataset.fk="a:dismiss:"+r.id;if(!isDis)db.className="rej";db.title=isDis?"Restore this posting to the shortlist":"Hide this posting and skip it in future runs";db.onclick=e=>{e.stopPropagation();setDismiss(r,isDis)};ab.appendChild(db)}
 {const on=pins.has(r.id),pb=el("button",null,"pinact");pb.type="button";pb.dataset.fk="pa:"+r.id;pb.setAttribute("aria-pressed",on?"true":"false");pb.appendChild(starSvg(on));pb.appendChild(document.createTextNode(on?"Unpin":"Pin"));pb.onclick=e=>{e.stopPropagation();on?pins.delete(r.id):pins.add(r.id);savePins();render()};ab.insertBefore(pb,ab.firstChild)}
 td.appendChild(ab);
 if(!(r.requirements&&r.requirements.length))section(td,"Role summary",shortDesc(r.desc));
 const ph=matchMedia("(max-width:720px)").matches;
 if(!ph)section(td,"Assessment",r.why);section(td,"Strengths",r.strengths);section(td,"Gaps",r.gaps);
 section(td,"Requirements",r.requirements);section(td,"Nice to have",r.nice_to_have);
 if(!ph&&r.stack&&r.stack.length){td.appendChild(el("h2","Stack"));const st=el("div",null,"stack-tags");r.stack.forEach(t=>st.appendChild(el("span",t)));td.appendChild(st)}
 section(td,"Question for the recruiter",r.question,"q");section(td,"Notes",r.notes);
 td.appendChild(el("h2","Listing"));const dl=el("dl");
 [["Source",r.source],["Posted",r.posted],["Level check",r.level==="ok"?"":r.level],
  ["Location check",r.loccheck==="ok"?"":r.loccheck],["Work mode",r.modenote],...(ph?[]:[["Commute",r.commute]]),["Required lines matched",r.required?r.matched+" of "+r.required:"n/a"],["Job ID",r.id]].forEach(([k,v])=>{if(v){dl.appendChild(el("dt",k));dl.appendChild(el("dd",v))}});
 td.appendChild(dl);
 if(r.office){const o=r.office;td.appendChild(el("h2","Office and train"));const d2=el("dl");
  [["Office",o.address||o.query],["Located by",o.source],["Nearest station",o.station],["Walk",o.walk_m!=null?o.walk_m+" m, about "+o.walk_min+" min ("+o.method+")":""],["Status",o.status==="ok"?"":o.status]]
   .forEach(([k,v])=>{if(v){d2.appendChild(el("dt",k));d2.appendChild(el("dd",v))}});td.appendChild(d2)}
 if(r.app){td.appendChild(el("h2","Application"));const d3=el("dl");
  [["Applied",r.app.applied],["Next step",r.app.next?r.app.next.date+" "+r.app.next.action:""]].forEach(([k,v])=>{if(v){d3.appendChild(el("dt",k));d3.appendChild(el("dd",v))}});td.appendChild(d3)}
 if(r.conns&&r.conns.list&&r.conns.list.length){td.appendChild(el("h2","1st-degree connections ("+r.conns.count+")"));const ul=el("ul");
  r.conns.list.forEach(c=>{const li=el("li");li.appendChild(document.createTextNode(c.name+(c.role?" — "+c.role:"")+" "));
   if(/^https:\/\/[^\s"'<>]+$/.test(c.url||"")){const a=el("a","LinkedIn");a.href=c.url;a.target="_blank";a.rel="noopener noreferrer";li.appendChild(a)}ul.appendChild(li)});td.appendChild(ul)}
 if(r.hints&&!(r.why||"").includes(r.hints))section(td,"Pre-filter hints",r.hints);
 const pt=el("details",null,"full");pt.appendChild(el("summary","Full posting text"));{const dv=el("div",null,"desc post");if(r.desc)renderPosting(r.desc,dv);else dv.textContent="Posting text not available.";pt.appendChild(dv)};td.appendChild(pt);return tr}
function render(){keepFocus(renderRows)}
function toggleRow(id){open.has(id)?open.delete(id):open.add(id);render()}
function renderRows(){
 const showV=filter==="All";
 ["High","Medium","Low","To rank","All","Unread","In progress","Dismissed"].forEach(f=>{const b=document.querySelector('#bar button[data-f="'+f+'"]');if(!b)return;const n=cnt(f);b.textContent=f+" ("+n+")";b.classList.toggle("zero",f!=="All"&&!n)});
 const disN=cnt("Dismissed");
 document.getElementById("countText").textContent="Showing "+DATA.rows.filter(fmatch).length+" of "+cnt("All")+(disN?" ("+disN+" dismissed hidden)":"");
 document.querySelectorAll("#head .vcol").forEach(th=>th.hidden=!showV);
 document.querySelectorAll("#bar button[data-f]").forEach(b=>{const on=b.dataset.f===filter;b.classList.toggle("on",on);b.setAttribute("aria-pressed",on?"true":"false")});
 document.querySelectorAll("#bar button[data-c]").forEach(b=>{const on=b.dataset.c===cf;b.classList.toggle("on",on);b.setAttribute("aria-pressed",on?"true":"false")});
 // head.children[0] is the empty expand column, so column i is cols[i-1].
 showSort(head,cols.map(c=>c[1]),sortKey,dir);
 {const v=sortKey+"|"+dir,hit=[...ss.options].some(o=>o.value===v);ssCustom.hidden=hit;
  if(hit)ss.value=v;else{const c=cols.find(c=>c[1]===sortKey);ssCustom.textContent="Sort: "+(c?c[0]:sortKey)+(dir>0?", ascending":", descending");ss.value="custom"}}
 {const n=(cf!=="All")+LISTS.includes(filter);msum.textContent="More filters"+(n?" ("+n+")":"")}
 const yrsNum=v=>{const m=/\d+/.exec(String(v||""));return m?Number(m[0]):null};
 const rows=DATA.rows.filter(fmatch);
 rows.sort((a,b)=>{
  const pa=pins.has(a.id)?1:0,pb=pins.has(b.id)?1:0;if(pa!==pb)return pb-pa;
  const x=sortKey==="years"?yrsNum(a.years):a[sortKey],y=sortKey==="years"?yrsNum(b.years):b[sortKey];
  const ex=x==null||x==="",ey=y==null||y==="";if(ex&&ey)return 0;if(ex)return 1;if(ey)return -1;
  if(typeof x==="number"&&typeof y==="number")return (x-y)*dir;
  return String(x).localeCompare(String(y),undefined,{sensitivity:"base",numeric:true})*dir;
 });
 const body=document.getElementById("body");body.textContent="";
 if(!rows.length){const tr=el("tr"),td=el("td","No postings match these filters. ","mut");td.colSpan=cols.length+1;td.style.padding="16px 14px";const cb=el("button","Clear filters");cb.type="button";cb.style.minHeight="44px";cb.onclick=()=>{filter="All";cf="All";q="";s.value="";render();s.focus()};td.appendChild(cb);tr.appendChild(td);body.appendChild(tr)}
 let pendMap={};try{pendMap=JSON.parse(localStorage.getItem("shortlist-pending")||"{}")}catch(e){}
 rows.forEach(r=>{const tr=document.createElement("tr");tr.className="row"+(open.has(r.id)?" o":"");
  cell(tr,"","tw").appendChild(xpBtn(open.has(r.id),"d-"+r.id,"x:"+r.id,r.title+", "+r.company,()=>toggleRow(r.id)));
  tr.onclick=e=>{if(e.target.closest("a,input,button,label"))return;toggleRow(r.id)};
  const pc=cell(tr,"");const cb=document.createElement("input");cb.type="checkbox";cb.style.minWidth="auto";cb.checked=picked.has(r.id);
  cb.setAttribute("aria-label","Pick "+r.title);cb.onchange=()=>{cb.checked?picked.add(r.id):picked.delete(r.id);updPick()};const lb=el("label",null,"pk");lb.appendChild(cb);lb.appendChild(el("span","Pick"));pc.appendChild(lb);const pn=cell(tr,"","pincell");pn.appendChild(pinBtn(r));
  {const t=cell(tr,"","vcol");if(!showV)t.classList.add("vhide");const tag=document.createElement("span");tag.className="tag "+(["High","Medium","Low"].includes(r.v)?r.v+(r.days?" days":""):r.v==="Seen (Low)"?"Low":"Other");tag.textContent=r.v==="Dismissed"?r.v:vlabel(r);t.appendChild(tag)}
  const sc=cell(tr,r.score!=null?r.score.toFixed(1):"-","d");sc.style.fontWeight="600";
  tr.dataset.v=r.v;const rc=cell(tr,r.title);
  if(!showV&&r.v==="High"&&r.days){const cd=el("span","Check days","tag st High days");cd.title="Strong match; office days not confirmed yet.";rc.appendChild(cd)}
  const pend=pendMap[r.id]||"";
  const stVal=(r.app&&r.app.status)||pend;if(stVal){const local=!r.app&&stVal.endsWith("*"),b=document.createElement("span");b.className="tag st "+stCls(stVal.replace("*",""));b.textContent=local?stVal.slice(0,-1)+", not saved":stVal;b.title=r.app?"Application tracked":"Marked in this browser only. Paste the copied line in the chat to save it.";rc.appendChild(b)}
  if(r.why)rc.appendChild(el("div",r.why,"why2"));
  const cc=cell(tr,r.company);if(r.conns&&r.conns.count){const n=r.conns.count,cb2=el("span",n+" connection"+(n===1?"":"s"),"tag st conn");cb2.title=r.conns.list.slice(0,3).map(c=>c.name+(c.role?" ("+c.role+")":"")).join(" | ");cc.appendChild(cb2)}
  if(r.stack&&r.stack.length){const ch=el("div",null,"chips");r.stack.slice(0,6).forEach(t=>ch.appendChild(el("span",t)));cc.appendChild(ch)}
  const locTd=cell(tr,r.loc,"loc");if(r.commute&&r.commute!=="Unknown"){locTd.appendChild(el("div","Commute: "+r.commute+(r.office&&r.office.walk_min!=null?" \u00b7 "+r.office.walk_min+" min walk":""),"cm-inline"))}cell(tr,r.commute+(r.office&&r.office.walk_min!=null?" \u00b7 "+r.office.walk_min+" min walk":""),"comcell");cell(tr,r.years||"n/a");cell(tr,r.why,"n whycell");
  const l=cell(tr,"","lnk");if(/^https:\/\/[^\s"'<>]+$/.test(r.link)){const a=document.createElement("a");a.href=r.link;a.target="_blank";a.rel="noopener noreferrer";a.textContent="Open job";l.appendChild(a)}
  const db=el("button",open.has(r.id)?"Hide details":"Details","det-btn ctl");db.type="button";db.dataset.fk="d:"+r.id;db.setAttribute("aria-expanded",open.has(r.id)?"true":"false");db.setAttribute("aria-controls","d-"+r.id);db.onclick=e=>{e.stopPropagation();toggleRow(r.id)};l.appendChild(db)
  labelCells(tr,["","Pick","Pin","Match","Score","Role","Company","Location / mode","Commute","Years asked","Why","Link"]);
  body.appendChild(tr);if(open.has(r.id))body.appendChild(detail(r))})}
// Phones show each row as a card: the column name goes on every cell (CSS prints it).
function labelCells(tr,names){[...tr.children].forEach((td,i)=>{td.dataset.label=names[i]||""})}
filter=cnt("High")?"High":cnt("Medium")?"Medium":"All";
render();
// ---- Applications tab (data from track.py) ----
function stCls(s){return ["offer","accepted"].includes(s)?"High":["ready","outreach"].includes(s)?"Medium":["rejected","withdrawn","no-response"].includes(s)?"Low":"Other"}
const APPS=DATA.apps||[],CLOSED=["accepted","rejected","withdrawn","no-response"];
const isIsoDate=d=>{if(typeof d!=="string"||!/^\d{4}-\d{2}-\d{2}$/.test(d))return false;const [y,m,day]=d.split("-").map(Number),dt=new Date(y,m-1,day);return dt.getFullYear()===y&&dt.getMonth()===m-1&&dt.getDate()===day};
const pad=n=>String(n).padStart(2,"0"),now=new Date(),TODAY=now.getFullYear()+"-"+pad(now.getMonth()+1)+"-"+pad(now.getDate());
const ageDays=d=>isIsoDate(d)?Math.round((new Date(TODAY+"T00:00:00")-new Date(d+"T00:00:00"))/864e5):null;
APPS.forEach(a=>{a.active=!CLOSED.includes(a.status);const rawNd=a.next&&a.next.date||"";a.nd=isIsoDate(rawNd)?rawNd:"";
 a.last=(a.events||[]).reduce((m,e)=>isIsoDate(e.date)&&(!m||e.date>m)?e.date:m,isIsoDate(a.created)?a.created:"");
 const lastAge=ageDays(a.last);a.stale=a.active&&a.status==="applied"&&lastAge!=null&&lastAge>=30;a.due=a.active&&((a.nd&&a.nd<=TODAY)||a.stale);
 a.resumeName=a.resume?(a.resume.sent_copy||a.resume.path||"").split("/").pop():""});
const acols=[["Status","status"],["Role","role"],["Company","company"],["Applied","applied"],["Sent via","channel"],["To","contact"],["Resume sent","resumeName"],["Next step","nd"],["Updated","last"]];
let af="Active",aq="",ak="last",ad=-1;const aopen=new Set();
const safeFile=h=>typeof h==="string"&&h&&!/^[a-z][a-z0-9+.-]*:/i.test(h)&&!h.startsWith("//");
function flink(parent,text,href){if(safeFile(href)){const a=el("a",text);a.href=href;a.target="_blank";a.rel="noopener";parent.appendChild(a)}else parent.appendChild(document.createTextNode(text))}
function adetail(a){const tr=el("tr",null,"det"),td=el("td");tr.id="ad-"+a.id;td.colSpan=acols.length+1;tr.appendChild(td);
 if(a.next){td.appendChild(el("h2","Next step"));td.appendChild(el("div",a.next.date+"  "+a.next.action+(a.nd&&a.nd<TODAY?" (overdue "+ageDays(a.nd)+" days)":a.nd===TODAY?" (today)":""),a.due?"due":""))}
 else if(a.stale){td.appendChild(el("h2","Next step"))}
 if(a.stale)td.appendChild(el("div","No news for "+ageDays(a.last)+" days since the last update: follow up once more, or mark it no-response.","due"));
 td.appendChild(el("h2","Application"));const dl=el("dl");
 [["Job ID",a.job_id]].forEach(([k,v])=>{if(v){dl.appendChild(el("dt",k));dl.appendChild(el("dd",v))}});
 if(/^https:\/\/[^\s"'<>]+$/.test(a.link||"")){dl.appendChild(el("dt","Posting"));const dd=el("dd");const l=el("a","Open posting");l.href=a.link;l.target="_blank";l.rel="noopener noreferrer";dd.appendChild(l);dl.appendChild(dd)}
 td.appendChild(dl);
 const files=[["Resume sent",a.resume],["Cover letter sent",a.cover_letter]].filter(([k,f])=>f);
 if(files.length){td.appendChild(el("h2","Files sent"));const d2=el("dl");
  files.forEach(([k,f])=>{d2.appendChild(el("dt",k));const dd=el("dd");flink(dd,f.sent_copy||f.path,f.href);
   dd.appendChild(el("span","  sent "+(f.date||"")+", from "+(f.path||"")+", sha256 "+(f.sha256||""),"mut"));d2.appendChild(dd)});td.appendChild(d2)}
 if(a.triage){td.appendChild(el("h2","From triage"));const d4=el("dl");
  if(a.triage.verdict){d4.appendChild(el("dt","Match"));d4.appendChild(el("dd",vlabel({v:a.triage.verdict,days:a.triage.check_days})))}
  if(a.triage.reason){d4.appendChild(el("dt","Reason"));d4.appendChild(el("dd",a.triage.reason))}
  d4.appendChild(el("dt","Shortlist"));const dd=el("dd");flink(dd,a.triage.folder||"shortlist",a.triage.href);d4.appendChild(dd);td.appendChild(d4)}
 const ev=(a.events||[]).slice().sort((x,y)=>{const dx=isIsoDate(x.date)?x.date:"",dy=isIsoDate(y.date)?y.date:"";if(!dx&&!dy)return 0;if(!dx)return 1;if(!dy)return -1;return dy.localeCompare(dx)});
 if(ev.length){td.appendChild(el("h2","Timeline"));const ul=el("ul",null,"tl");ev.forEach(e=>{const li=el("li");li.appendChild(el("b",e.date));li.appendChild(document.createTextNode(e.note||e.status||e.type));ul.appendChild(li)});td.appendChild(ul)}
 section(td,"Notes",a.notes);return tr}
function arender(){keepFocus(arenderRows)}
function toggleApp(id){aopen.has(id)?aopen.delete(id):aopen.add(id);arender()}
function arenderRows(){
 document.querySelectorAll("#apbar button[data-a]").forEach(b=>{const on=b.dataset.a===af;b.classList.toggle("on",on);b.setAttribute("aria-pressed",on?"true":"false")});
 showSort(document.getElementById("aphead"),acols.map(c=>c[1]),ak,ad);
 const asel=document.getElementById("apsort"),acust=document.getElementById("apcustom");
 if(asel&&acust){const v=ak+"|"+ad,hit=[...asel.options].some(o=>o.value===v);acust.hidden=hit;
  if(hit)asel.value=v;else{const c=acols.find(c=>c[1]===ak);acust.textContent="Sort: "+(c?c[0]:ak)+(ad>0?" ↑":" ↓");acust.value=v;asel.value=v}}
 const rows=APPS.filter(a=>(af==="All"||(af==="Active"&&a.active)||(af==="Due"&&a.due)||(af==="Closed"&&!a.active))&&
  (!aq||[a.company,a.role,a.contact,a.channel,a.status,a.notes,...(a.events||[]).map(e=>e.note)].join(" ").toLowerCase().includes(aq)));
 rows.sort((x,y)=>{const p=x[ak]||"",q=y[ak]||"";if(!p&&!q)return 0;if(!p)return 1;if(!q)return -1;return String(p).localeCompare(String(q),undefined,{sensitivity:"base",numeric:true})*ad});
 const body=document.getElementById("apbody");body.textContent="";
 if(!rows.length){const tr=el("tr"),td=el("td",APPS.length?"No applications in this view. ":"No applications tracked yet.","mut");td.colSpan=acols.length+1;td.style.padding="16px 14px";if(APPS.length&&(af!=="All"||aq)){const cb=el("button","Clear filters");cb.type="button";cb.style.minHeight="44px";cb.onclick=()=>{af="All";aq="";const s2=document.querySelector('#apbar input[type="search"]');if(s2)s2.value="";arender();if(s2)s2.focus()};td.appendChild(cb)}tr.appendChild(td);body.appendChild(tr)}
 rows.forEach(a=>{const tr=el("tr",null,"row");cell(tr,"","tw").appendChild(xpBtn(aopen.has(a.id),"ad-"+a.id,"ax:"+a.id,a.role+", "+a.company,()=>toggleApp(a.id)));
  tr.onclick=e=>{if(e.target.closest("a,button"))return;toggleApp(a.id)};
  const t=cell(tr,"");const tag=el("span",a.status,"tag "+stCls(a.status));t.appendChild(tag);
  cell(tr,a.role,"u");cell(tr,a.company,"u");cell(tr,a.applied||"-","d");cell(tr,a.channel||"-","u");cell(tr,a.contact||"-","u");
  const rc=cell(tr,"");if(a.resume)flink(rc,a.resumeName,a.resume.href);else rc.textContent="-";
  const nextTag=a.nd&&a.nd<TODAY?" (overdue)":a.nd===TODAY?" (today)":"";
  const nc=cell(tr,a.next?a.next.date+" "+a.next.action+nextTag:a.stale?"no news for "+ageDays(a.last)+" days (overdue)":"-","u");if(a.due)nc.className="u due";
  cell(tr,a.last||"-","d");labelCells(tr,["",...acols.map(c=>c[0])]);[...tr.children].forEach(c=>{if(c.textContent==="-")c.classList.add("nil")});body.appendChild(tr);if(aopen.has(a.id))body.appendChild(adetail(a))})}
const abrief=()=>{const c=f=>APPS.filter(f).length;return APPS.length+" application"+(APPS.length===1?"":"s")+", "+c(a=>a.active)+" active, "+c(a=>a.due)+" due"};
const asum=()=>{const c=f=>APPS.filter(f).length;return APPS.length+" applications. Active "+c(a=>a.active)+", follow-up due "+c(a=>a.due)+", interviews "+c(a=>a.status==="interview")+", offers "+c(a=>a.status==="offer")+", closed "+c(a=>!a.active)+"."};
if(DATA.apps){const ab=document.getElementById("apbar");
 [["Active","Active"],["Due","Follow-up due"],["Closed","Closed"],["All","All"]].forEach(([k,n])=>{const b=el("button");b.dataset.a=k;
  const c=k==="All"?APPS.length:APPS.filter(a=>k==="Active"?a.active:k==="Due"?a.due:!a.active).length;b.textContent=n+" ("+c+")";b.onclick=()=>{af=k;arender()};ab.appendChild(b)});
 const s2=el("input");s2.type="search";s2.placeholder="Search company, role, contact, notes";s2.setAttribute("aria-label","Search applications");s2.oninput=e=>{aq=e.target.value.toLowerCase();arender()};
 s2.onkeydown=e=>{if(e.key==="Escape"&&s2.value){e.preventDefault();s2.value="";aq="";arender()}};ab.appendChild(s2);
 const as=document.createElement("select");as.id="apsort";as.className="sortsel";as.setAttribute("aria-label","Sort applications");
 [["Last updated","last",-1],["Next step","nd",1],["Applied date","applied",-1],["Company","company",1],["Role","role",1],["Status","status",1]].forEach(([n,k,d])=>{
  const o=document.createElement("option");o.textContent="Sort: "+n;o.value=k+"|"+d;as.appendChild(o)});
 const ac=document.createElement("option");ac.id="apcustom";ac.value="custom";ac.hidden=true;as.appendChild(ac);
 as.onchange=()=>{if(as.value==="custom")return;const [k,d]=as.value.split("|");ak=k;ad=Number(d);arender()};ab.appendChild(as);
 const aFirstDir=k=>(k==="last"||k==="applied")?-1:1;
 const ah=document.getElementById("aphead");acols.forEach(([n,k])=>{const th=el("th",n);sortable(th,()=>{ad=ak===k?-ad:aFirstDir(k);ak=k;arender()});ah.appendChild(th)});
 arender()}
// tabs: shortlist and/or applications
(()=>{const hasS=DATA.rows.length>0,hasA=!!DATA.apps,sl=document.getElementById("sl"),ap=document.getElementById("ap"),sub=document.getElementById("sub");
 const show=w=>{sl.hidden=w!=="s";ap.hidden=w!=="a";w==="s"?setSub(DATA.summary,DATA.brief||DATA.summary):setSub(asum(),abrief());
  document.querySelectorAll("#tabs button").forEach(b=>{const on=b.dataset.t===w;b.classList.toggle("on",on);b.setAttribute("aria-selected",on?"true":"false");b.tabIndex=on?0:-1});try{localStorage.setItem("shortlist-tab",w)}catch(e){}};
 if(hasS&&hasA){const tabs=document.getElementById("tabs");tabs.hidden=false;
  sl.setAttribute("aria-labelledby","tab-s");ap.setAttribute("aria-labelledby","tab-a");
  [["s","Jobs ("+DATA.rows.length+")","sl"],["a","Applications ("+APPS.length+")","ap"]].forEach(([k,n,ctrl])=>{const b=el("button",n);b.type="button";b.id="tab-"+k;b.dataset.t=k;b.setAttribute("role","tab");b.setAttribute("aria-controls",ctrl);b.onclick=()=>show(k);tabs.appendChild(b)});
  tabs.addEventListener("keydown",e=>{const btns=[...tabs.querySelectorAll('[role="tab"]')];const i=btns.indexOf(document.activeElement);if(i<0)return;let n=-1;if(e.key==="ArrowRight")n=(i+1)%btns.length;else if(e.key==="ArrowLeft")n=(i-1+btns.length)%btns.length;else if(e.key==="Home")n=0;else if(e.key==="End")n=btns.length-1;if(n<0)return;e.preventDefault();show(btns[n].dataset.t);btns[n].focus()});
  let w=null;try{w=localStorage.getItem("shortlist-tab")}catch(e){}show(location.search.includes("embed=1")?"s":(w==="a"?"a":"s"))}
 else show(hasA&&!hasS?"a":"s")})();
</script></html>
"""


def load_apps(path, jobs, out):
    """Applications from track.py, with each stored file path turned into a link relative to the page."""
    if not os.path.isfile(path):
        return []
    apps = json.load(open(path, encoding="utf-8")).get("applications", [])
    jobs = os.path.abspath(jobs or os.path.dirname(os.path.dirname(os.path.abspath(path))))
    page_dir = os.path.dirname(os.path.abspath(out))

    def href(rel):
        if not rel:
            return ""
        p = rel if os.path.isabs(rel) else os.path.join(jobs, *rel.split("/"))
        if not os.path.exists(p) and os.path.basename(p) == "shortlist.html":
            alt = os.path.join(os.path.dirname(p), "jobs.html")
            if os.path.exists(alt):
                p = alt
        try:
            r = os.path.relpath(p, page_dir)
        except ValueError:  # another drive on Windows
            return ""
        return urllib.parse.quote(r.replace(os.sep, "/"))

    for x in apps:
        for k in ("resume", "cover_letter"):
            if isinstance(x.get(k), dict):
                x[k]["href"] = href(x[k].get("sent_copy") or x[k].get("path"))
        if isinstance(x.get("triage"), dict):
            tp = x["triage"].get("page")
            if tp:
                full_tp = tp if os.path.isabs(tp) else os.path.join(jobs, *tp.split("/"))
                alt_tp = os.path.join(os.path.dirname(full_tp), "jobs.html") if os.path.basename(full_tp) == "shortlist.html" else ""
                x["triage"]["href"] = href(tp) if (os.path.exists(full_tp) or (alt_tp and os.path.exists(alt_tp))) else ""
            else:
                x["triage"]["href"] = ""
    return apps


def weighted_score(r, v, verdict):
    """Compute a 0.0-10.0 composite score from skills, level, commute/mode, and verdict."""
    if isinstance(v.get("score"), (int, float)):
        return round(max(0.0, min(10.0, float(v["score"]))), 1)
    req, matched = r.get("required") or 0, r.get("matched") or 0
    skill_pts = (matched / req) * 4.0 if req else 2.0
    skill_pts = max(0.0, skill_pts - 1.5 * len(r.get("gaps") or []))

    lvl = r.get("level", "ok")
    lvl_pts = 2.5 if lvl == "ok" else 1.4 if lvl == "above" else 0.5

    lc = r.get("location_check", "")
    cm = r.get("commute", "far")
    if lc == "fail":
        loc_pts = 0.0
    elif lc in ("ok", "ok-train"):
        loc_pts = 2.0 if cm == "near" else 1.8
    elif cm in ("near", "train"):
        loc_pts = 1.2
    else:
        loc_pts = 0.5

    v_pts = {"High": 1.2 if v.get("check_days") else 1.5, "Medium": 0.8}.get(verdict, 0.0)
    total = skill_pts + lvl_pts + loc_pts + v_pts
    if verdict in ("Low", "Seen (Low)"):
        total = min(total, 4.9)
    return round(max(0.0, min(10.0, total)), 1)


def mode_label(mode):
    """Turn the pre-filter's work-mode string into (short text for the row, longer note for the details).

    The pre-filter writes notes for the pipeline, such as "Hybrid, 3 days (web/policy; verify if 2 days
    possible) (cached)": "(cached)" means the mode came from the company's policy file, not the posting,
    and "web/policy" means that policy was read on the web and is not confirmed. The row gets the plain
    mode and where it came from; the notes go to the details.
    """
    raw = (mode or "").strip()
    if raw.lower() in ("", "unknown"):
        return "Work mode not stated", ""
    notes = re.findall(r"\(([^)]*)\)", raw)
    base = re.sub(r"\s*\([^)]*\)", "", raw).strip(" ,;") or raw
    base = re.sub(r"^on[- ]?site\b", "Onsite", base, flags=re.I)  # one spelling, as crawl_postings.py writes it
    cached = any(n.strip().lower() == "cached" for n in notes)
    unconfirmed = any("web/policy" in n.lower() for n in notes)
    extra = [x.strip() for n in notes if n.strip().lower() != "cached" for x in n.split(";")
             if x.strip() and x.strip().lower() != "web/policy"]
    if not cached:
        return (base, f"{base}. Posting notes: {'; '.join(extra)}" if extra else "")
    source = "company policy, unconfirmed" if unconfirmed else "company policy"
    note = f"{base}, from the {source}, not the posting" + (f". Notes: {'; '.join(extra)}" if extra else "")
    return f"{base} ({source})", note


def _norm_company(name):
    s = re.sub(r"\b(inc|ltd|corp|corporation|technologies|technology|networks|labs|group|co)\b", "", name or "", flags=re.I)
    return re.sub(r"[^a-z0-9]+", "", s.lower())


def load_connections(path, jobs_folder):
    cpath = path or (os.path.join(os.path.abspath(jobs_folder), "connections.json") if jobs_folder else "")
    if not cpath or not os.path.isfile(cpath):
        return {}
    try:
        return json.load(open(cpath, encoding="utf-8")).get("by_company", {})
    except Exception:
        return {}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--prefilter", help="prefilter.json of a triage run (optional with --applications)")
    ap.add_argument("--applications", help="applications.json from track.py: adds the Applications tab")
    ap.add_argument("--connections", help="optional connections.json from import_linkedin.py (auto-discovered in jobs folder)")
    ap.add_argument("--jobs-folder", help="jobs folder the application file paths are relative to (default: two levels above applications.json)")
    ap.add_argument("--verdicts")
    ap.add_argument("--postings", help="folder of saved postings (default: postings/ next to prefilter.json; postings.jsonl or old .md files)")
    ap.add_argument("--out", required=True)
    ap.add_argument("--title", default="Job search shortlist")
    a = ap.parse_args()
    refuse_inside_skill(a.out)
    if not a.prefilter and not a.applications:
        ap.error("give --prefilter, --applications or both")
    pf = json.load(open(a.prefilter, encoding="utf-8")) if a.prefilter else {"rows": [], "read": 0}
    ver = check_match_levels(json.load(open(a.verdicts, encoding="utf-8")), a.verdicts) if a.verdicts and os.path.exists(a.verdicts) else {}
    pdir = a.postings or (os.path.join(os.path.dirname(os.path.abspath(a.prefilter)), "postings") if a.prefilter else "")
    inferred_jobs = a.jobs_folder or (os.path.dirname(os.path.dirname(os.path.abspath(a.applications))) if a.applications else (os.path.dirname(os.path.dirname(os.path.dirname(os.path.abspath(a.prefilter)))) if a.prefilter else ""))
    apps = load_apps(a.applications, a.jobs_folder, a.out) if a.applications else None
    conns_by_co = load_connections(a.connections, inferred_jobs)
    by_job = {x["job_id"]: x for x in (apps or []) if x.get("job_id")}
    dismissed = {}
    if inferred_jobs:
        dp = os.path.join(inferred_jobs, "Triage", "dismissed.json")
        if os.path.isfile(dp):
            try:
                raw_d = json.load(open(dp, encoding="utf-8"))
                if isinstance(raw_d, dict):
                    dismissed = raw_d
            except (OSError, ValueError):
                dismissed = {}

    texts = {}
    for r in postings_io.load(pdir):
        texts.setdefault(r["id"], r["body"])

    def desc(jid):
        return texts.get(jid, "")[:100000]

    label = {"review": "To rank", "low-hint": "To rank", "unread": "Unread", "in-progress": "In progress", "seen-low": "Seen (Low)"}
    rows = []
    for r in pf["rows"]:
        v = ver.get(r["id"], {})
        orig_verdict = v.get("verdict") or label.get(r["status"], "To rank")
        is_dismissed = r["id"] in dismissed
        verdict = "Dismissed" if is_dismissed else orig_verdict
        why = v.get("reason") or "; ".join(r["reasons"] + r["hints"])
        if is_dismissed and str((dismissed[r["id"]] or {}).get("reason", "")).startswith("Closed"):  # set by recheck_open.py
            why = f"{dismissed[r['id']]['reason']}. {why}"
        mode_short, mode_note = mode_label(r["mode"])
        row_obj = {"v": verdict, "score": weighted_score(r, v, orig_verdict), "title": r["title"], "company": r["company"],
                   "loc": f"{r['location']} / {mode_short}", "modenote": mode_note, "years": r["years"],
                   "level": r["level"], "matched": r["matched"], "required": r["required"],
                   "why": why, "link": r["link"], "id": r["id"], "posted": r.get("posted", ""),
                   "location": r["location"], "mode": r["mode"], "loccheck": r.get("location_check", ""), "commute": r.get("commute", ""), "source": r.get("source", ""),
                   "hints": r["reasons"] + r["hints"], "desc": desc(r["id"]),
                   "requirements": r.get("requirements") or [], "nice_to_have": r.get("nice_to_have") or [], "stack": r.get("stack") or [],
                   **{k: v[k] for k in ("strengths", "gaps", "question", "notes", "office") if v.get(k)}}
        if v.get("verdict") == "High" and v.get("check_days"):
            row_obj["days"] = True
        if is_dismissed:
            row_obj["orig_v"] = orig_verdict
        rows.append(row_obj)
        if r["id"] in by_job:
            x = by_job[r["id"]]
            rows[-1]["app"] = {"status": x.get("status", ""), "applied": x.get("applied", ""), "next": x.get("next")}
        if conns_by_co:
            ck = _norm_company(r.get("company", ""))
            clist = conns_by_co.get(ck) or []
            if clist:
                rows[-1]["conns"] = {"count": len(clist), "list": clist[:5]}
    n = lambda x: sum(1 for r in rows if r["v"] == x)
    summary = (f"{len(rows)} posting{'' if len(rows) == 1 else 's'}. "
               f"Read {pf['read']} file{'' if pf['read'] == 1 else 's'}, {pf.get('reposts_merged', 0)} reposts merged.")
    brief = f"{len(rows)} posting{'' if len(rows) == 1 else 's'}"
    payload = {"rows": rows, "summary": summary if a.prefilter else "", "brief": brief if a.prefilter else ""}
    if apps is not None:
        payload["apps"] = apps
    data = json.dumps(payload, ensure_ascii=False).replace("</", "<\\/")
    html = PAGE.replace("__DATA__", data).replace("__TITLE__", html_mod.escape(a.title, quote=True))
    with open(a.out, "w", encoding="utf-8", newline="\n") as f:
        f.write(html)
    print(f"wrote {a.out} ({len(rows)} rows" + (f", {len(apps)} applications)" if apps is not None else ")"))


if __name__ == "__main__":
    sys.exit(main())
