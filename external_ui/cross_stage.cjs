// Fixed viewer contract. Reference implementation is extracted from upstream.
const fs = require("node:fs");
const assert = require("node:assert/strict");
const { resolve } = require("node:path");
const { transformSync } = require("esbuild");
const { get_encoding } = require("tiktoken");
const Graphemer = require("graphemer").default;
const { performance } = require("node:perf_hooks");

const source=fs.readFileSync("viewer/src/utils/segments.ts","utf8").split("export function getHuggingfaceSegments(")[0];
function change(src,a,b){assert.equal(src.split(a).length,2);return src.replace(a,b);}
function compile(src,name){
  const f=resolve("external_ui",name);
  fs.writeFileSync(f,transformSync(src,{loader:"ts",format:"cjs"}).code);
  return require(f).getTiktokenSegments;
}
const upstream=compile(source,"cross_stage_upstream.cjs");
let cursorSource=change(change(source,"  inputText: string\n","  inputText: string, tokens: number[]\n"),
  '  const tokens = encoder.encode(inputText, "all");','');
cursorSource=change(cursorSource,"let inputGraphemes = graphemer.splitGraphemes(inputText);",
  "let cursor = 0; const inputGraphemes = graphemer.splitGraphemes(inputText);");
cursorSource=change(cursorSource,"inputGraphemes[idx] === item","inputGraphemes[cursor + idx] === item");
cursorSource=change(cursorSource,"inputGraphemes = inputGraphemes.slice(graphemes.length);","cursor += graphemes.length;");
const cursor=compile(cursorSource,"cross_stage_cursor.cjs");
const graphemer=new Graphemer();
const LIMIT=32768;
class BoundaryError extends Error {}
function safe(text){return text.isWellFormed()&&!text.includes("\uFEFF")&&!text.includes("\uFFFD");}
function guard(text,c){
  if(c<=0||c>=text.length)return false;
  const a=text.charCodeAt(c-1),b=text.charCodeAt(c);
  return a>=32&&a<=126&&b>=32&&b<=126;
}
class ByteCache{
  constructor(enc){this.enc=enc;this.map=new Map();this.hits=0;this.misses=0;}
  decode_single_token_bytes(id){
    let x=this.map.get(id);
    if(x!==undefined){this.hits++;return x;}
    this.misses++;
    x=this.enc.decode_single_token_bytes(id).slice();
    if(this.map.size>=LIMIT)this.map.clear();
    this.map.set(id,x);return x;
  }
}
// Run descriptors are [first token, past-last token, UTF16 start, UTF16 end].
// Both streams are measured in UTF8 byte coordinates, never token text length.
function joinRuns(text,ids,lo,hi,base,cache,counts){
  counts.joinCalls++;
  counts.joinUnits+=text.length;
  const gs=graphemer.splitGraphemes(text);
  let g=0,gb=0,tb=0,ch=0,first=lo,start=0;
  const runs=[];
  for(let k=lo;k<hi;k++){
    const len=cache.decode_single_token_bytes(ids[k]).length;
    if(!len)throw new BoundaryError("empty token");
    tb+=len;
    while(gb<tb&&g<gs.length){
      const part=gs[g++];
      gb+=Buffer.byteLength(part,"utf8");ch+=part.length;
    }
    if(tb===gb){runs.push([first,k+1,base+start,base+ch]);first=k+1;start=ch;}
  }
  if(tb!==gb||g!==gs.length||first!==hi||ch!==text.length)
    throw new BoundaryError("incomplete common partition");
  return runs;
}
function deliver(text,ids,runs){
  return runs.map(([lo,hi,a,b])=>{
    const tokens=[];
    for(let i=lo;i<hi;i++)tokens.push({id:ids[i],idx:i});
    return {text:text.slice(a,b),tokens};
  });
}
function lowerBound(a,yes){
  let l=0,r=a.length;
  while(l<r){const m=(l+r)>>>1;if(yes(a[m]))r=m;else l=m+1;}return l;
}
function matchingEdges(a,b){
  let p=0,s=0,n=Math.min(a.length,b.length);
  while(p<n&&a[p]===b[p])p++;
  while(s<n-p&&a[a.length-1-s]===b[b.length-1-s])s++;
  return [p,s];
}
class Request{
  constructor(enc,mode,contract){
    this.enc=enc;this.mode=mode;this.contract=contract;
    this.cache=new ByteCache(enc);this.prev=null;
    this.counts={requests:0,fallbacks:0,unsafe:0,coverageFallbacks:0,joinCalls:0,joinUnits:0,
      totalUnits:0,reusedRuns:0,reusedTokens:0,identical:0,local:0};
  }
  local(text,ids){
    const prev=this.prev, c=this.counts;
    const [p,s]=matchingEdges(prev.ids,ids);
    if(p===prev.ids.length&&p===ids.length&&text===prev.text){
      c.identical++;c.reusedRuns+=prev.runs.length;c.reusedTokens+=ids.length;
      return prev.runs;
    }
    const rs=prev.runs;
    // Strictly inside matched flanks: both witness characters survive.
    let l=lowerBound(rs,r=>r[1]>=p);
    while(l>0&&!guard(prev.text,rs[l-1][3]))l--;
    let r=lowerBound(rs,r=>r[0]>prev.ids.length-s);
    while(r<rs.length&&!guard(prev.text,rs[r][2]))r++;
    if(l>r)throw new BoundaryError("overlapping retained flanks");
    const dt=ids.length-prev.ids.length,dc=text.length-prev.text.length;
    const lo=l?rs[l-1][1]:0;
    const a=l?rs[l-1][3]:0;
    const hi=r<rs.length?rs[r][0]+dt:ids.length;
    const b=r<rs.length?rs[r][2]+dc:text.length;
    if(lo>hi||a>b||a<0||b>text.length||lo<0||hi>ids.length)
      throw new BoundaryError("bad splice coordinates");
    // The witness is checked again in new coordinates; byte identity gives
    // content equality inside the flanks, not a claim about edit provenance.
    if((l&&!guard(text,a))||(r<rs.length&&!guard(text,b)))
      throw new BoundaryError("lost reset");
    const mid=joinRuns(text.slice(a,b),ids,lo,hi,a,this.cache,c);
    const tail=rs.slice(r).map(([i,j,x,y])=>[i+dt,j+dt,x+dc,y+dc]);
    c.reusedRuns+=l+tail.length;
    c.reusedTokens+=lo+ids.length-hi;
    c.local+=l>0||tail.length>0?1:0;
    return rs.slice(0,l).concat(mid,tail);
  }
  request(input){
    const text=input.text;
    const ids=this.contract==="given"?input.ids.slice():Array.from(this.enc.encode(text,"all"));
    const c=this.counts;c.requests++;c.totalUnits+=text.length;
    let segments;
    if(this.mode==="cursor"||this.mode==="cursor_cached"){
      segments=cursor(this.mode==="cursor"?this.enc:this.cache,text,ids);
    }else if(!safe(text)){
      c.unsafe++;c.fallbacks++;this.prev=null;
      segments=cursor(this.cache,text,ids);
    }else{
      try{
        const rs=this.mode==="delta"&&this.prev?this.local(text,ids):
          joinRuns(text,ids,0,ids.length,0,this.cache,c);
        segments=deliver(text,ids,rs);
        if(this.mode==="delta")this.prev={text,ids:ids.slice(),runs:rs};
      }catch(e){
        if(!(e instanceof BoundaryError))throw e;
        c.coverageFallbacks++;c.fallbacks++;this.prev=null;
        segments=cursor(this.cache,text,ids);
      }
    }
    return {name:this.enc.name,count:ids.length,tokens:ids,segments};
  }
  stats(){return {...this.counts,cacheHits:this.cache.hits,cacheMisses:this.cache.misses};}
}
const modes=["cursor","cursor_cached","join","delta"];
const contracts=["full","given"];
const traces=JSON.parse(fs.readFileSync("external_ui/cross_stage_inputs.json","utf8"));
const median=x=>{const a=x.slice().sort((a,b)=>a-b);return a.length%2?a[a.length>>1]:(a[a.length/2-1]+a[a.length/2])/2;};
const pctl=(x,p)=>x.slice().sort((a,b)=>a-b)[Math.ceil(x.length*p)-1];
function rng(seed){return ()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};}
function shuffled(a,rand){const x=a.slice();for(let i=x.length-1;i>0;i--){const j=Math.floor(rand()*(i+1));[x[i],x[j]]=[x[j],x[i]];}return x;}
function input(enc,text){return {text,ids:Array.from(enc.encode(text,"all"))};}
function oracle(enc,i){return {name:enc.name,count:i.ids.length,tokens:i.ids.slice(),segments:upstream(enc,i.text)};}
function add(a,b){for(const [k,v] of Object.entries(b))a[k]=(a[k]||0)+v;}
function check(enc,sessions,contract,mutate=false){
  const stats={};let n=0;
  for(const mode of modes){
    let all={};
    for(const session of sessions){
      const req=new Request(enc,mode,contract);let last=null,copy=null;
      for(const i of session){
        const got=req.request(i);
        assert.deepEqual(got,i.ref,[enc.name,mode,contract,"output mismatch"]);
        if(last)assert.deepEqual(last,copy,"prior output mutated");
        if(mutate){
          got.tokens.push(-1);
          if(got.segments.length){got.segments[0].text="mutated";got.segments[0].tokens.push({id:-1,idx:-1});}
          last=got;copy=structuredClone(got);
        }
        n++;
      }
      add(all,req.stats());
    }
    stats[mode]=all;
  }
  return {checks:n,stats};
}
function stress(enc){
  const atoms=["a","Z"," ","\r","\n","\u0000","中","日","ไทย","क","e","\u0301",
    "\u0600","🙂","👩‍💻","🇦","🇧","🇨","🇩","🏳️‍🌈","\u200d","\uFE0F",
    "\uFEFF","\uFFFD","<|endoftext|>"];
  const rand=rng(817301);
  const strings=[
    ["","a","ab","a b","a\u0301 b","\u0301 b","🇦🇧🇨🇩","🇪🇦🇧🇨🇩","👩‍💻 x","👩 x"],
    ["\uFEFFabc","abc\uFEFFx","\uFFFDabc","🙂\uFFFD","x\uD800y","x\uDC00y","abc"],
    ["a b c 🇦🇧🇨🇩 xyz","a b c 🇪🇦🇧🇨🇩 xyz","a b c 🇦🇧🇨🇩 xyz",
      "a b c 👩‍💻 xyz","a b c e\u0301 xyz","a b c e xyz"],
    ["<|endoftext|> a","<|endoftext|> ab","a <|endoftext|> ab","abc"],
    ["a".repeat(300)+" 👩‍💻 "+"b".repeat(300),"a".repeat(300)+" 👩🏽‍💻 "+"b".repeat(300)]
  ];
  for(let k=0;k<100;k++){
    let x=Array.from({length:16},()=>atoms[Math.floor(rand()*atoms.length)]).join("");
    const s=[x];
    for(let j=0;j<8;j++){
      const chars=Array.from(x),p=Math.floor(rand()*(chars.length+1)),n=Math.min(chars.length-p,Math.floor(rand()*3));
      chars.splice(p,n,atoms[Math.floor(rand()*atoms.length)]);
      x=chars.join("");s.push(x);
    }
    strings.push(s);
  }
  let rejected=0,unsafe=0,safeCount=0;
  const sessions=[];
  for(const texts of strings){
    let session=[];
    for(const text of texts){
      let i;
      try{i=input(enc,text);i.ref=oracle(enc,i);}
      catch(e){
        // Only malformed UTF16 inputs may fail upstream. All other failures abort.
        if(text.isWellFormed())throw e;
        rejected++;if(session.length)sessions.push(session);session=[];continue;
      }
      if(safe(text))safeCount++;else unsafe++;
      session.push(i);
    }
    if(session.length)sessions.push(session);
  }
  // Independently constructed small tests: RI pairing changes after a new RI,
  // combining marks can remove a grapheme boundary despite an unchanged prefix.
  const riA=graphemer.splitGraphemes("🇦🇧🇨🇩"),riB=graphemer.splitGraphemes("🇪🇦🇧🇨🇩");
  assert.notDeepEqual(riA,riB.slice(1));
  const out={safeCount,unsafe,rejected,full:check(enc,sessions,"full",true),given:check(enc,sessions,"given",true)};
  // Measure how often an unguarded boundary intersection differs in excluded
  // inputs. This cannot change acceptance and is not used by any candidate.
  let naiveMismatch=0,naiveErrors=0;
  for(const session of sessions)for(const i of session)if(!safe(i.text)){
    try{
      const cache=new ByteCache(enc),c={joinCalls:0,joinUnits:0};
      const got=deliver(i.text,i.ids,joinRuns(i.text,i.ids,0,i.ids.length,0,cache,c));
      if(JSON.stringify(got)!==JSON.stringify(i.ref.segments))naiveMismatch++;
    }catch(e){if(!(e instanceof BoundaryError))throw e;naiveErrors++;}
  }
  out.unguardedExcluded={naiveMismatch,naiveErrors};
  return out;
}
function bench(enc,sessions,contract,replica){
  const times=Object.fromEntries(modes.map(x=>[x,[]]));
  const first=Object.fromEntries(modes.map(x=>[x,[]]));
  const lat=Object.fromEntries(modes.map(x=>[x,[]]));
  const rand=rng(9001+replica);
  for(let round=0;round<5;round++){
    for(const mode of shuffled(modes,rand)){
      if(global.gc)global.gc();
      let total=0,initial=0;
      for(const session of sessions){
        const t=performance.now();const req=new Request(enc,mode,contract);
        let got=req.request(session[0]);
        let init=performance.now()-t;initial+=init;lat[mode].push(init);
        for(const i of session.slice(1)){
          const q=performance.now();got=req.request(i);lat[mode].push(performance.now()-q);
        }
        total+=performance.now()-t;
        assert.equal(got.count,session.at(-1).ids.length);
      }
      times[mode].push(total);first[mode].push(initial);
    }
  }
  const med=Object.fromEntries(modes.map(x=>[x,median(times[x])]));
  const fastestCursor=Math.min(med.cursor,med.cursor_cached);
  const fastestStatic=Math.min(fastestCursor,med.join);
  return {median_ms:med,initial_ms:Object.fromEntries(modes.map(x=>[x,median(first[x])])),
    p50_ms:Object.fromEntries(modes.map(x=>[x,pctl(lat[x],.5)])),p95_ms:Object.fromEntries(modes.map(x=>[x,pctl(lat[x],.95)])),
    rounds_ms:times,first_rounds_ms:first,join_vs_cursor:fastestCursor/med.join,
    delta_vs_static:fastestStatic/med.delta};
}
function main(){
  const replica=Number(process.env.REPLICA||1);
  const out={protocol:"cross-stage-boundary-propagation-v1",replica,node:process.version,
    reference:"dqbd/tiktokenizer@d71e128430579078c9342b9268073356cc751787",
    traceCommit:"762fa6c51605c88a05ebe5c4b9d4540caca30b97",rows:[],stress:{}};
  const save=()=>fs.writeFileSync("cross_stage_results.json",JSON.stringify(out,null,2)+"\n");
  save();
  for(const name of ["cl100k_base","o200k_base"]){
    const enc=get_encoding(name);
    out.stress[name]=stress(enc);save();
    const st=out.stress[name];
    console.log("CROSS_STRESS",JSON.stringify({vocab:name,safe:st.safeCount,unsafe:st.unsafe,rejected:st.rejected,
      checks:st.full.checks+st.given.checks,unguarded:st.unguardedExcluded,
      delta:st.given.stats.delta}));
    for(const [trace,runs] of Object.entries(traces)){
      const sessions=runs.map(r=>r.map(text=>{const i=input(enc,text);i.ref=oracle(enc,i);return i;}));
      const coverage={snapshots:sessions.flat().length,nonAscii:sessions.flat().filter(i=>/[^\x00-\x7f]/.test(i.text)).length,
        unsafe:sessions.flat().filter(i=>!safe(i.text)).length,initialUnits:sessions.map(r=>r[0].text.length)};
      for(const contract of contracts){
        const checked=check(enc,sessions,contract,false);
        const result=bench(enc,sessions,contract,replica);
        const row={vocab:name,trace,contract,coverage,checked,...result};
        out.rows.push(row);save();
        console.log("CROSS_ROW",JSON.stringify({vocab:name,trace,contract,coverage,
          ms:result.median_ms,join:result.join_vs_cursor,delta:result.delta_vs_static,
          deltaStats:checked.stats.delta,joinStats:checked.stats.join}));
      }
    }
    enc.free();
  }
  out.gates=Object.fromEntries(contracts.map(k=>[k,{
    join:out.rows.filter(r=>r.contract===k).every(r=>r.join_vs_cursor>=1.10),
    delta:out.rows.filter(r=>r.contract===k).every(r=>r.delta_vs_static>=1.10)}]));
  save();console.log("CROSS_GATE",JSON.stringify(out.gates));
}
main();
