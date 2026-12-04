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
    const hint=this.hint;
    const [p,s]=hint||matchingEdges(prev.ids,ids);
    if(hint)this.counts.hintUsed=(this.counts.hintUsed||0)+1;
    else this.counts.fullEdgeScans=(this.counts.fullEdgeScans||0)+1;
    if(p<0||s<0||p+s>Math.min(prev.ids.length,ids.length))throw new Error("invalid token certificate");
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
    const ids=input.ids; this.hint=input.hint||null;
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

const {NativeEncoder}=require("../integrated_ui/native.node");
const patterns=JSON.parse(fs.readFileSync("integrated_ui/patterns.json","utf8"));
const traces=JSON.parse(fs.readFileSync("integrated_ui/inputs.json","utf8"));
const arms={
  wasm_cursor:["wasm","cursor_cached"],wasm_join:["wasm","join"],wasm_delta:["wasm","delta"],
  native_join:["native","join"],native_delta:["native","delta"],
  scan_join:["scan","join"],scan_delta:["scan","delta"],scan_hint:["hint","delta"]
};
const modes=["scan_delta","scan_hint","scan_split","profile_delta","profile_hint","profile_split"];
const median=x=>{const a=x.slice().sort((a,b)=>a-b);return a.length%2?a[a.length>>1]:(a[a.length/2-1]+a[a.length/2])/2;};
const pctl=(x,p)=>x.slice().sort((a,b)=>a-b)[Math.ceil(x.length*p)-1];
function rng(seed){return ()=>{seed=(Math.imul(seed,1664525)+1013904223)>>>0;return seed/4294967296;};}
function shuffle(a,r){const x=a.slice();for(let i=x.length-1;i>0;i--){const j=Math.floor(r()*(i+1));[x[i],x[j]]=[x[j],x[i]];}return x;}
function add(a,b){for(const [k,v] of Object.entries(b))a[k]=(a[k]||0)+v;}
class Integrated {
  constructor(enc,native,arm){
    this.enc=enc;this.native=native;this.arm=arm;
    [this.kernel,this.alignment]=arms[arm];
    native.reset();
    this.view=new Request(enc,this.alignment,"given");
    this.counts={nativeFallback:0,fullBytes:0,localBytes:0,hints:0,oldMiddleIds:0,newMiddleIds:0,oldWindowBytes:0,requests:0};
  }
  request(text,audit=null){
    const c=this.counts;c.requests++;
    let ids,hint=null;
    // Every special string in the pinned cl100k/o200k models begins "<|".
    // All special-bearing or malformed UTF16 inputs use the real WASM all-mode.
    // Reset Rust on this transition; no stale certificate may cross it.
    if(this.kernel==="wasm"||!text.isWellFormed()||text.includes("<|")){
      if(this.kernel!=="wasm"){c.nativeFallback++;this.native.reset();}
      ids=Array.from(this.enc.encode(text,"all"));
      c.fullBytes+=Buffer.byteLength(text);
    }else if(this.kernel==="native"){
      ids=this.native.full(text);c.fullBytes+=Buffer.byteLength(text);
    }else{
      const x=this.native.indexed(text,this.kernel==="hint");
      ids=x.ids;c.localBytes+=x.encoded;c.oldWindowBytes+=x.replaced;
      c.oldMiddleIds+=x.old_middle??x.oldMiddle;c.newMiddleIds+=x.new_middle??x.newMiddle;
      if(x.known){hint=[x.p,x.s];c.hints++;}
    }
    if(audit)audit(ids,hint);
    // No oracle, no second encoding, and no extra copy before alignment.
    return this.view.request({text,ids,hint});
  }
  stats(){return {...this.counts,...this.view.stats()};}
}
function reference(enc,text){
  const ids=Array.from(enc.encode(text,"all"));
  return {name:enc.name,count:ids.length,tokens:ids,segments:upstream(enc,text)};
}
function checked(enc,native,sessions,ownership=false){
  const stats={};
  for(const arm of modes){
    let counts={};
    for(const session of sessions){
      const req=make(enc,native,arm);
      let prev=null,last=null,lastCopy=null;
      for(const {text,ref} of session){
        const out=req.request(text,(ids,hint)=>{
          assert.deepEqual(ids,ref.tokens,[enc.name,arm,"IDs"]);
          if(hint){
            const [p,s]=hint;
            assert.ok(prev&&p>=0&&s>=0&&p+s<=Math.min(prev.length,ids.length),"disjoint certificate bounds");
            assert.deepEqual(prev.slice(0,p),ids.slice(0,p),"prefix certificate");
            assert.deepEqual(prev.slice(prev.length-s),ids.slice(ids.length-s),"suffix certificate");
          }
          prev=ids.slice();
        });
        assert.deepEqual(out,ref,[enc.name,arm,"complete result"]);
        if(last)assert.deepEqual(last,lastCopy,"caller-owned prior result");
        if(ownership){
          out.tokens.push(-1);
          if(out.segments.length){out.segments[0].text="changed";out.segments[0].tokens.push({id:-1,idx:-1});}
          last=out;lastCopy=structuredClone(out);
        }
      }
      add(counts,req.stats());
    }
    stats[arm]=counts;
  }
  return stats;
}
function stress(enc,native){
  const atoms=["a","Z","1"," ","\t","\r","\n","中","日","ไทย","क","e","\u0301","\u0600","🙂","👩‍💻","🇦","🇧","🇨","🇩","🏳️‍🌈","\u200d","\uFE0F","\uFEFF","\uFFFD","<|endoftext|>","<|fim_prefix|>"];
  const r=rng(631021);
  const samples=[
    ["","a","ab","a1 b","a\u0301 b","🇦🇧🇨🇩","🇪🇦🇧🇨🇩","👩‍💻 x","👩 x",""],
    ["left abc right","left <|endoftext|> right","left abc right","left \uFEFF right","left \uFFFD right","x\uD800y","x\uDC00y","left abc right"],
    ["a".repeat(4096),"a".repeat(2048)+"b"+"a".repeat(2048),"a".repeat(4097),"a".repeat(4097),""],
    ["a b ".repeat(300),"a b ".repeat(150)+"a c "+"a b ".repeat(150),"a b ".repeat(299)],
    ["abc😀 xyz","abc😁 xyz","abc🧑‍💻 xyz","abcé xyz","abce\u0301 xyz"]
  ];
  for(let k=0;k<160;k++){
    let x=Array.from({length:20},()=>atoms[Math.floor(r()*atoms.length)]).join("");
    const run=[x];
    for(let j=0;j<9;j++){
      const a=Array.from(x),p=Math.floor(r()*(a.length+1)),n=Math.min(a.length-p,Math.floor(r()*4));
      a.splice(p,n,atoms[Math.floor(r()*atoms.length)]);x=a.join("");run.push(x);
    }
    samples.push(run);
  }
  let rejected=0;const sessions=[];
  for(const run of samples){
    let s=[];
    for(const text of run){
      try{s.push({text,ref:reference(enc,text)});}
      catch(e){if(text.isWellFormed())throw e;rejected++;if(s.length)sessions.push(s);s=[];}
    }
    if(s.length)sessions.push(s);
  }
  return {snapshots:sessions.flat().length,rejected,stats:checked(enc,native,sessions,true)};
}

class SplitIntegrated {
  constructor(enc,native,arm){
    this.enc=enc;this.native=native;this.arm=arm;
    [this.kernel,this.alignment]=arms[arm];
    native.reset();
    this.view=new Request(enc,this.alignment,"given");
    this.counts={nativeFallback:0,fullBytes:0,localBytes:0,hints:0,oldMiddleIds:0,newMiddleIds:0,oldWindowBytes:0,requests:0};
  }
  request(text,audit=null){
    const c=this.counts;c.requests++;
    let ids,hint=null;
    // Every special string in the pinned cl100k/o200k models begins "<|".
    // All special-bearing or malformed UTF16 inputs use the real WASM all-mode.
    // Reset Rust on this transition; no stale certificate may cross it.
    if(this.kernel==="wasm"||!text.isWellFormed()||text.includes("<|")){
      if(this.kernel!=="wasm"){c.nativeFallback++;this.native.reset();}
      ids=Array.from(this.enc.encode(text,"all"));
      c.fullBytes+=Buffer.byteLength(text);
    }else if(this.kernel==="native"){
      ids=this.native.full(text);c.fullBytes+=Buffer.byteLength(text);
    }else{
      const x=this.native.indexed_update(text,false); x.ids=this.native.export_ids();
      ids=x.ids;c.localBytes+=x.encoded;c.oldWindowBytes+=x.replaced;
      c.oldMiddleIds+=x.old_middle??x.oldMiddle;c.newMiddleIds+=x.new_middle??x.newMiddle;
      if(x.known){hint=[x.p,x.s];c.hints++;}
    }
    if(audit)audit(ids,hint);
    // No oracle, no second encoding, and no extra copy before alignment.
    return this.view.request({text,ids,hint});
  }
  stats(){return {...this.counts,...this.view.stats()};}
}


// Exclusive stage timers. Instrumented rounds are diagnostic and never used
// to rank algorithms. The two-call split is a real, same-output control.
class Clock {
  constructor(){this.ms={};}
  add(k,v){this.ms[k]=(this.ms[k]||0)+v;}
  measure(k,fn){const t=performance.now();try{return fn();}finally{this.add(k,performance.now()-t);}}
}
class ProfileRequest extends Request {
  constructor(enc,phase){super(enc,"delta","given");this.phase=phase;}
  local(text,ids){
    const prev=this.prev,c=this.counts,phase=this.phase;
    const hint=this.hint;
    const [p,s]=phase.measure("id_match",()=>hint||matchingEdges(prev.ids,ids));
    const begin=performance.now();
    if(hint)c.hintUsed=(c.hintUsed||0)+1;
    else c.fullEdgeScans=(c.fullEdgeScans||0)+1;
    if(p<0||s<0||p+s>Math.min(prev.ids.length,ids.length))throw new Error("invalid token certificate");
    if(p===prev.ids.length&&p===ids.length&&text===prev.text){
      c.identical++;c.reusedRuns+=prev.runs.length;c.reusedTokens+=ids.length;
      phase.add("anchor",performance.now()-begin);
      return prev.runs;
    }
    const rs=prev.runs;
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
    if((l&&!guard(text,a))||(r<rs.length&&!guard(text,b)))
      throw new BoundaryError("lost reset");
    phase.add("anchor",performance.now()-begin);
    const mid=phase.measure("join",()=>joinRuns(text.slice(a,b),ids,lo,hi,a,this.cache,c));
    return phase.measure("rebase",()=>{
      const tail=rs.slice(r).map(([i,j,x,y])=>[i+dt,j+dt,x+dc,y+dc]);
      c.reusedRuns+=l+tail.length;
      c.reusedTokens+=lo+ids.length-hi;
      c.local+=l>0||tail.length>0?1:0;
      return rs.slice(0,l).concat(mid,tail);
    });
  }
  request(input){
    const text=input.text,ids=input.ids;this.hint=input.hint||null;
    const c=this.counts,phase=this.phase;
    c.requests++;c.totalUnits+=text.length;
    let segments;
    if(!phase.measure("alignment_safety",()=>safe(text))){
      c.unsafe++;c.fallbacks++;this.prev=null;
      segments=phase.measure("alignment_fallback",()=>cursor(this.cache,text,ids));
    }else{
      try{
        const rs=this.prev?this.local(text,ids):
          phase.measure("join",()=>joinRuns(text,ids,0,ids.length,0,this.cache,c));
        segments=phase.measure("deliver",()=>deliver(text,ids,rs));
        phase.measure("state_copy",()=>{this.prev={text,ids:ids.slice(),runs:rs};});
      }catch(e){
        if(!(e instanceof BoundaryError))throw e;
        c.coverageFallbacks++;c.fallbacks++;this.prev=null;
        segments=phase.measure("alignment_fallback",()=>cursor(this.cache,text,ids));
      }
    }
    return {name:this.enc.name,count:ids.length,tokens:ids,segments};
  }
}
class ProfileIntegrated extends Integrated {
  constructor(enc,native,arm,split){
    super(enc,native,arm);this.phase=new Clock();this.split=split;
    this.view=new ProfileRequest(enc,this.phase);
  }
  request(text,audit=null){
    const c=this.counts,phase=this.phase;c.requests++;
    let ids,hint=null;
    const fallback=phase.measure("input_safety",()=>!text.isWellFormed()||text.includes("<|"));
    if(fallback){
      c.nativeFallback++;
      phase.measure("fallback_encode",()=>{this.native.reset();ids=Array.from(this.enc.encode(text,"all"));});
      c.fullBytes+=Buffer.byteLength(text);
    }else{
      let x;
      if(this.split){
        x=phase.measure("native_update_envelope",()=>this.native.indexed_update(text,false));
        ids=phase.measure("id_export_envelope",()=>this.native.export_ids());
      }else{
        const t=performance.now();
        x=this.native.indexed_profile(text,this.kernel==="hint");
        const elapsed=performance.now()-t;
        const body=(x.body_ns??x.bodyNs)/1e6,copy=(x.clone_ns??x.cloneNs)/1e6;
        assert.ok(Number.isFinite(body)&&Number.isFinite(copy),"missing native timing fields");
        phase.add("native_update",body);
        phase.add("rust_id_clone",copy);
        // Signed residual includes argument conversion, result boxing, callback
        // overhead, and any synchronous GC; not pure output conversion.
        phase.add("boundary_residual",elapsed-body-copy);
        ids=x.ids;
      }
      c.localBytes+=x.encoded;c.oldWindowBytes+=x.replaced;
      c.oldMiddleIds+=x.old_middle??x.oldMiddle;c.newMiddleIds+=x.new_middle??x.newMiddle;
      if(x.known){hint=[x.p,x.s];c.hints++;}
    }
    if(audit)audit(ids,hint);
    return this.view.request({text,ids,hint});
  }
}
function make(enc,native,mode){
  if(mode==="scan_split")return new SplitIntegrated(enc,native,"scan_delta");
  if(mode==="profile_delta")return new ProfileIntegrated(enc,native,"scan_delta",false);
  if(mode==="profile_hint")return new ProfileIntegrated(enc,native,"scan_hint",false);
  if(mode==="profile_split")return new ProfileIntegrated(enc,native,"scan_delta",true);
  return new Integrated(enc,native,mode);
}
const phaseKeys=["input_safety","fallback_encode","native_update","rust_id_clone","boundary_residual",
  "native_update_envelope","id_export_envelope","alignment_safety","id_match","anchor","join","rebase","deliver","state_copy","alignment_fallback","session_init","other"];
function bench(enc,native,sessions,replica){
  const rounds=Object.fromEntries(modes.map(x=>[x,[]]));
  const r=rng(92417+replica);
  for(let round=0;round<5;round++){
    for(const mode of shuffle(modes,r)){
      if(global.gc)global.gc();
      const prof=mode.startsWith("profile_");
      const first=[],edits=[],phaseRows=[],initialPhaseRows=[];
      const mem0=process.memoryUsage();
      let maxHeap=mem0.heapUsed,maxRss=mem0.rss,maxExternal=mem0.external;
      let total=0,initTotal=0;
      for(const session of sessions){
        const t=performance.now();
        const req=make(enc,native,mode);
        if(prof)req.phase.add("session_init",performance.now()-t);
        let got=req.request(session[0].text);
        let init=performance.now()-t;first.push(init);initTotal+=init;
        let prevPhase=prof?{...req.phase.ms}:null;
        let before=performance.now();
        for(let j=1;j<session.length;j++){
          const q=performance.now();
          got=req.request(session[j].text);
          edits.push(performance.now()-q);
        }
        let elapsed=performance.now()-t;total+=elapsed;
        assert.equal(got.count,session.at(-1).ref.count);
        if(prof){
          const row={...req.phase.ms};
          row.other=elapsed-Object.values(row).reduce((a,b)=>a+b,0);
          const initial={...prevPhase};
          initial.other=init-Object.values(initial).reduce((a,b)=>a+b,0);
          phaseRows.push(row);initialPhaseRows.push(initial);
        }
        const mem=process.memoryUsage();
        maxHeap=Math.max(maxHeap,mem.heapUsed);maxRss=Math.max(maxRss,mem.rss);maxExternal=Math.max(maxExternal,mem.external);
      }
      const phase={},initialPhase={};
      for(const x of phaseRows)add(phase,x);
      for(const x of initialPhaseRows)add(initialPhase,x);
      rounds[mode].push({total_ms:total,initial_ms:initTotal,first_ms:first,edit_ms:edits,
        phase_ms:prof?phase:null,initial_phase_ms:prof?initialPhase:null,
        end_sampled_memory_bytes:{heap:maxHeap,rss:maxRss,external:maxExternal},memory_baseline_bytes:mem0});
    }
  }
  const median_ms=Object.fromEntries(modes.map(m=>[m,median(rounds[m].map(x=>x.total_ms))]));
  const profiles={};
  for(const mode of modes.filter(m=>m.startsWith("profile_"))){
    // Choose actual median-total round to keep all phase shares additive.
    const row=rounds[mode].slice().sort((a,b)=>a.total_ms-b.total_ms)[2];
    const f=Object.fromEntries(phaseKeys.map(k=>[k,(row.phase_ms[k]||0)/row.total_ms]));
    const groups={
      native_computation:f.native_update+f.native_update_envelope,
      full_id_transfer:f.rust_id_clone+f.boundary_residual+f.id_export_envelope,
      alignment_discovery:f.id_match+f.anchor+f.join,
      alignment_state:f.rebase+f.state_copy,
      delivery:f.deliver,
      other:f.input_safety+f.fallback_encode+f.alignment_safety+f.alignment_fallback+f.session_init+f.other
    };
    // Amdahl counterfactuals, not mathematical lower bounds or forecasts.
    const optimistic=Object.fromEntries(Object.entries(groups).map(([k,v])=>[k,v>=0&&v<1?1/(1-v):null]));
    const editPhase={};for(const k of phaseKeys)editPhase[k]=(row.phase_ms[k]||0)-(row.initial_phase_ms[k]||0);
    const control=mode.replace("profile_","scan_");
    profiles[mode]={selected_round_total_ms:row.total_ms,selected_round_initial_ms:row.initial_ms,
      phase_ms:row.phase_ms,initial_phase_ms:row.initial_phase_ms,edit_phase_ms:editPhase,
      shares:f,group_shares:groups,optimistic_zero_phase_speedups:optimistic,
      instrumentation_ratio:median_ms[mode]/median_ms[control]};
  }
  return {median_ms,rounds,profiles,
    initial_ms:Object.fromEntries(modes.map(m=>[m,median(rounds[m].map(x=>x.initial_ms))])),
    edit_p50_ms:Object.fromEntries(modes.map(m=>[m,pctl(rounds[m].flatMap(x=>x.edit_ms),.5)])),
    edit_p95_ms:Object.fromEntries(modes.map(m=>[m,pctl(rounds[m].flatMap(x=>x.edit_ms),.95)])),
    split_vs_direct:median_ms.scan_delta/median_ms.scan_split,
    hint_vs_direct:median_ms.scan_delta/median_ms.scan_hint};
}
function main(){
  const replica=Number(process.env.REPLICA||1);
  const out={protocol:"pipeline-cost-attribution-v1",replica,rows:[],stress:{},setup:{}};
  const save=()=>fs.writeFileSync("pipeline_cost_results.json",JSON.stringify(out,null,2)+"\n");
  save();
  for(const name of ["cl100k_base","o200k_base"]){
    let t=performance.now();const enc=get_encoding(name);const wasm_ms=performance.now()-t;
    t=performance.now();const native=new NativeEncoder("integrated_ui/"+name+".tiktoken",patterns[name]);
    out.setup[name]={wasm_ms,native_ms:performance.now()-t};save();
    out.stress[name]=stress(enc,native);save();
    console.log("COST_STRESS",JSON.stringify({vocab:name,snapshots:out.stress[name].snapshots,rejected:out.stress[name].rejected,stats:out.stress[name].stats.profile_split}));
    for(const [trace,runs] of Object.entries(traces)){
      const sessions=runs.map(run=>run.map(text=>({text,ref:reference(enc,text)})));
      const checks=checked(enc,native,sessions,false);
      const result=bench(enc,native,sessions,replica);
      const row={vocab:name,trace,snapshots:sessions.flat().length,checks,...result};
      out.rows.push(row);save();
      console.log("COST_ROW",JSON.stringify({vocab:name,trace,ms:row.median_ms,profiles:row.profiles,split:row.split_vs_direct,hint:row.hint_vs_direct}));
    }
    enc.free();
  }
  out.diagnostic=true;
  out.split_gate=out.rows.every(r=>r.split_vs_direct>=1.10);
  save();console.log("COST_GATE",JSON.stringify({split:out.split_gate,diagnostic:true}));
}
main();
