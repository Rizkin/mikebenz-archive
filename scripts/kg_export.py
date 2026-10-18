"""Export the merged knowledge graph for viewing.

  kg_export.py [--out DIR]     (default archive/exports/kg)

Writes entities.csv, relationships.csv (open in Excel / import to Neo4j) and graph.html - a single
self-contained page (data embedded; only the vis-network library is loaded from cdnjs) with entity
search, type/video filters, an ego-network view and source quotes with video links + timestamps.
Contains subscriber-only content: keep it local.
"""
from __future__ import annotations

import argparse
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from src.archive import db  # noqa: E402

DB = ROOT / "archive" / "manifest.sqlite3"
QUOTE_MAX = 180


def hms(sec) -> str:
    sec = int(sec or 0)
    return f"{sec // 3600}:{sec % 3600 // 60:02d}:{sec % 60:02d}"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "archive" / "exports" / "kg"))
    a = ap.parse_args()
    out = Path(a.out)
    out.mkdir(parents=True, exist_ok=True)
    c = db.connect(DB)
    ents = c.execute("SELECT id,name,type,description,aliases_json,n_mentions,n_videos FROM kg_entities ORDER BY n_videos DESC, n_mentions DESC").fetchall()
    media = {}
    for mid, plat, pid, url, sub, title in c.execute(
            "SELECT m.id,m.platform,m.platform_media_id,m.canonical_page_url,COALESCE(p.is_subscriber,0),COALESCE(p.text,'') "
            "FROM media m LEFT JOIN posts p ON p.id=m.post_id WHERE m.id IN (SELECT DISTINCT media_id FROM kg_chunks)"):
        media[mid] = [plat, pid, url or "", sub, (title or "").replace("\n", " ")[:90]]
    names = {e[0]: e[1] for e in ents}
    edges = c.execute("SELECT src_id,tgt_id,type,n_mentions,n_videos,confidence,evidence_json FROM kg_edges").fetchall()

    with open(out / "entities.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["entity_id", "name", "type", "description", "aliases", "mentions", "videos"])
        for i, n, t, d, al, m, v in ents:
            w.writerow([i, n, t, d, "; ".join(json.loads(al or "[]")), m, v])
    with open(out / "relationships.csv", "w", newline="", encoding="utf-8") as f:
        w = csv.writer(f)
        w.writerow(["source_id", "source", "relationship", "target_id", "target", "mentions", "videos", "confidence", "example_quote", "example_video_url", "example_segment_start"])
        for s, t, ty, nm, nv, conf, ev in edges:
            e0 = (json.loads(ev or "[]") or [{}])[0]
            m0 = media.get(e0.get("media_id"), ["", "", "", 0, ""])
            w.writerow([s, names[s], ty, t, names[t], nm, nv, conf, e0.get("quote", ""), m0[2], hms(e0.get("t")) if e0 else ""])

    E = [[i, n, t, (d or "")[:140], json.loads(al or "[]")[:5], m, v] for i, n, t, d, al, m, v in ents]
    ED = []
    for s, t, ty, nm, nv, conf, ev in edges:
        e0 = (json.loads(ev or "[]") or [{}])[0]
        ED.append([s, t, ty, nm, nv, conf[:1] if conf else "m", (e0.get("quote") or "")[:QUOTE_MAX], e0.get("media_id", 0), int(e0.get("t") or 0)])
    data = json.dumps({"entities": E, "edges": ED, "media": {str(k): v for k, v in media.items()}}, ensure_ascii=False, separators=(",", ":"))
    (out / "graph.html").write_text(HTML.replace("__DATA__", data.replace("</", "<\\/")), encoding="utf-8")
    print(f"wrote {len(ents)} entities, {len(edges)} edges -> {out} (graph.html {(out / 'graph.html').stat().st_size / 1e6:.1f} MB)")


HTML = r"""<!doctype html><html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>Mike Benz Knowledge Graph</title>
<style>
:root{--bg:#f6f7f9;--panel:#fff;--ink:#1c2230;--mut:#667085;--line:#e3e6ec;--acc:#2f5bd8}
@media (prefers-color-scheme:dark){:root{--bg:#12151c;--panel:#1b2029;--ink:#e6e9f0;--mut:#98a2b3;--line:#2b3340;--acc:#7b9cff}}
*{box-sizing:border-box}body{margin:0;font:14px/1.4 system-ui,sans-serif;background:var(--bg);color:var(--ink);display:grid;grid-template-columns:320px 1fr 420px;height:100vh}
@media(max-width:1000px){body{grid-template-columns:1fr;height:auto}}
.col{background:var(--panel);border-right:1px solid var(--line);overflow:auto;padding:12px}.col:last-child{border:0}
input,select{width:100%;padding:8px;border:1px solid var(--line);border-radius:6px;background:var(--bg);color:var(--ink);margin-bottom:8px}
.row{display:flex;gap:6px;align-items:center;margin-bottom:6px;color:var(--mut)}.row input{width:auto;margin:0}
.item{padding:6px 8px;border-radius:6px;cursor:pointer;display:flex;justify-content:space-between;gap:8px}.item:hover{background:var(--bg)}
.item small{color:var(--mut);white-space:nowrap}.t{font-size:11px;color:var(--mut)}
#net{height:100vh;min-height:420px}h2{margin:.2em 0}h3{margin:12px 0 4px;font-size:13px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em}
.edge{border-top:1px solid var(--line);padding:8px 0}.edge b{cursor:pointer;color:var(--acc)}.q{color:var(--mut);font-style:italic;margin-top:2px}
a{color:var(--acc)}.pill{display:inline-block;padding:1px 7px;border-radius:10px;background:var(--bg);border:1px solid var(--line);font-size:11px;margin-right:4px}
.sub{color:#b4552b}
</style></head><body>
<div class="col"><h2>Knowledge graph</h2>
<input id="q" placeholder="Search entity or alias…" autocomplete="off">
<select id="ty"><option value="">All types</option></select>
<div class="row">min videos <input id="mv" type="number" min="1" value="3" style="width:64px"></div>
<div id="list"></div></div>
<div id="net"></div>
<div class="col" id="side"><p style="color:var(--mut)">Pick an entity on the left, or click a node. Edges show the relationship and a supporting quote with a link to the source video and timestamp. Subscriber-only sources are marked <span class="sub">★</span>.</p></div>
<script src="https://cdnjs.cloudflare.com/ajax/libs/vis-network/9.1.9/standalone/umd/vis-network.min.js"></script>
<script>
const D=__DATA__;const ents=D.entities,edges=D.edges,media=D.media;
const byId=new Map(ents.map(e=>[e[0],e]));const adj=new Map();
for(const e of edges){for(const [a,b] of [[e[0],e[1]],[e[1],e[0]]]){if(!adj.has(a))adj.set(a,[]);adj.get(a).push(e)}}
const COL={Person:"#e76f51",Organization:"#2a9d8f",Location:"#e9c46a",Event:"#9b5de5",Concept:"#4361ee",Product:"#f4a261",Metric:"#8d99ae"};
const col=t=>COL[t]||"#8d99ae";
const $=id=>document.getElementById(id);let net=null,cur=null;
[...new Set(ents.map(e=>e[2]))].sort().forEach(t=>{const o=document.createElement("option");o.value=o.textContent=t;$("ty").appendChild(o)});
const hms=s=>{s=+s||0;return Math.floor(s/3600)+":"+String(Math.floor(s%3600/60)).padStart(2,"0")+":"+String(s%60).padStart(2,"0")};
function renderList(){const q=$("q").value.trim().toLowerCase(),ty=$("ty").value,mv=+$("mv").value||1;let out=[];
 for(const e of ents){if(e[6]<mv||(ty&&e[2]!==ty))continue;if(q&&!(e[1].toLowerCase().includes(q)||e[4].some(a=>a.toLowerCase().includes(q))))continue;out.push(e);if(out.length>=120)break}
 $("list").innerHTML=out.map(e=>`<div class="item" data-id="${e[0]}"><span>${esc(e[1])} <span class="t">${e[2]}</span></span><small>${e[6]} vids</small></div>`).join("")||"<p class='t'>No matches</p>"}
function esc(s){return String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]))}
$("list").onclick=ev=>{const it=ev.target.closest(".item");if(it)show(+it.dataset.id)};
["q","ty","mv"].forEach(i=>$(i).oninput=renderList);
function show(id){cur=id;const e=byId.get(id);if(!e)return;const es=(adj.get(id)||[]).slice().sort((a,b)=>b[4]-a[4]||b[3]-a[3]);
 const top=es.slice(0,40);const nodes=new Map([[id,e]]);top.forEach(x=>{const o=x[0]===id?x[1]:x[0];nodes.set(o,byId.get(o))});
 const vn=[...nodes.values()].map(n=>({id:n[0],label:n[1],value:n[6],color:col(n[2]),font:{color:getComputedStyle(document.body).color},borderWidth:n[0]===id?3:1}));
 const ve=top.map((x,i)=>({id:i,from:x[0],to:x[1],label:x[2].replace(/_/g," "),arrows:"to",width:1+Math.min(4,x[4]),font:{size:10,color:"#888",strokeWidth:0},color:{color:"#9aa4b2"}}));
 const el=$("net");if(net)net.destroy();net=new vis.Network(el,{nodes:new vis.DataSet(vn),edges:new vis.DataSet(ve)},{physics:{solver:"forceAtlas2Based",stabilization:{iterations:150}},nodes:{shape:"dot",scaling:{min:8,max:34}},interaction:{hover:true}});
 net.on("click",p=>{if(p.nodes.length)show(p.nodes[0])});
 const al=e[4].length?`<div class="t">also: ${e[4].map(esc).join(", ")}</div>`:"";
 let h=`<h2>${esc(e[1])}</h2><span class="pill">${e[2]}</span><span class="pill">${e[6]} videos</span><span class="pill">${e[5]} mentions</span>${al}<p>${esc(e[3])}</p><h3>Relationships (${es.length})</h3>`;
 h+=es.slice(0,60).map(x=>{const out=x[0]===id,o=byId.get(out?x[1]:x[0]),m=media[x[7]]||["","","",0,""];const link=m[2]?`<a href="${esc(m[2])}" target="_blank" rel="noopener">source</a>`:"";
  return `<div class="edge">${out?"→":"←"} <i>${esc(x[2].replace(/_/g," "))}</i> <b data-id="${o[0]}">${esc(o[1])}</b> <span class="t">${x[4]} vid${x[4]>1?"s":""}, ${x[3]}×</span>
  ${x[6]?`<div class="q">“${esc(x[6])}”</div><div class="t">${m[3]?'<span class="sub">★</span> ':""}${esc(m[4]||m[0]+" "+m[1])} · segment from ${hms(x[8])} (~10 min) ${link}</div>`:""}</div>`}).join("");
 if(es.length>60)h+=`<p class="t">…and ${es.length-60} more (see relationships.csv)</p>`;$("side").innerHTML=h}
$("side").onclick=ev=>{const b=ev.target.closest("b[data-id]");if(b)show(+b.dataset.id)};
renderList();show(ents[0][0]);
</script></body></html>
"""

if __name__ == "__main__":
    main()
