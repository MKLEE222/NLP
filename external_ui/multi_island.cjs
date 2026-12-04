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
const candidates=["known_plan","known_matches","myers","anchors"];
const modes=["scan_delta","typed_loop",...candidates,"profile_typed_loop",...candidates.map(x=>"profile_"+x)];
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
      for(const item of session){
        const {text,ref}=item;
        const out=req.request(text,(ids,hint)=>{
          assert.deepEqual(Array.isArray(ids)?ids:Array.from(ids),ref.tokens,[enc.name,arm,"IDs"]);
          if(hint){
            const [p,s]=hint;
            assert.ok(prev&&p>=0&&s>=0&&p+s<=Math.min(prev.length,ids.length),"disjoint certificate bounds");
            assert.deepEqual(prev.slice(0,p),ids.slice(0,p),"prefix certificate");
            assert.deepEqual(prev.slice(prev.length-s),ids.slice(ids.length-s),"suffix certificate");
          }
          prev=Array.from(ids);
        },knownInput(arm,item));
        assert.ok(Array.isArray(out.tokens),"public IDs must be ordinary Array");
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
    ["abc😀 xyz","abc😁 xyz","abc🧑‍💻 xyz","abcé xyz","abce\u0301 xyz"],
    ["left "+("alpha beta gamma 123 ".repeat(120))+" right","LEFT "+("alpha beta gamma 123 ".repeat(120))+" RIGHT"],
    ["left "+Array.from({length:100},(_,i)=>"item "+i+" ").join("")+"right","LEFT "+Array.from({length:100},(_,i)=>"item "+i+" ").join("")+"RIGHT"],
    ["first 🇦🇧🇨🇩 "+("abc 123 ".repeat(50))+" 👩‍💻 last","FIRST 🇪🇦🇧🇨🇩 "+("abc 123 ".repeat(50))+" 👩🏽‍💻 LAST"],
    ["head "+("日本語の連続した文です。".repeat(200))+" tail","HEAD "+("日本語の連続した文です。".repeat(200))+" TAIL"]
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
  prepareKnown(enc,sessions);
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

// No state sharing or patch-only output. The typed transport is private;
// Array.from or a preallocated ordinary Array realizes the original contract.
function ordinaryIds(ids,loop){
  if(Array.isArray(ids))return ids;
  if(!loop)return Array.from(ids);
  const out=new Array(ids.length);
  for(let i=0;i<ids.length;i++)out[i]=ids[i];
  return out;
}
class TypedIntegrated extends Integrated {
  constructor(enc,native,mode,profile){
    super(enc,native,"scan_delta");
    this.mode=mode;
    this.phase=profile?new Clock():null;
    if(profile)this.view=new ProfileRequest(enc,this.phase);
    this.counts.typedCalls=0;
    this.counts.transferredIds=0;
    this.counts.materializedIds=0;
  }
  materialize(ids){
    if(Array.isArray(ids))return ids;
    this.counts.materializedIds+=ids.length;
    return this.phase?this.phase.measure("array_materialize",()=>ordinaryIds(ids,this.mode==="typed_loop")):
      ordinaryIds(ids,this.mode==="typed_loop");
  }
  request(text,audit=null){
    const c=this.counts,phase=this.phase;c.requests++;
    let ids;
    const guard=()=>!text.isWellFormed()||text.includes("<|");
    const fallback=phase?phase.measure("input_safety",guard):guard();
    if(fallback){
      c.nativeFallback++;
      const encode=()=>{this.native.reset();return Array.from(this.enc.encode(text,"all"));};
      ids=phase?phase.measure("fallback_encode",encode):encode();
      c.fullBytes+=Buffer.byteLength(text);
    }else{
      let x;
      if(phase){
        const t=performance.now();
        x=this.native.indexed_typed_profile(text,false);
        const elapsed=performance.now()-t;
        const body=(x.body_ns??x.bodyNs)/1e6,copy=(x.clone_ns??x.cloneNs)/1e6;
        assert.ok(Number.isFinite(body)&&Number.isFinite(copy),"missing native timing");
        phase.add("native_update",body);
        phase.add("rust_id_clone",copy);
        phase.add("boundary_residual",elapsed-body-copy);
      }else{x=this.native.indexed_typed(text,false);}
      ids=x.ids;
      if(!(ids instanceof Uint32Array))throw new Error("typed transport not Uint32Array");
      c.typedCalls++;c.transferredIds+=ids.length;
      c.localBytes+=x.encoded;c.oldWindowBytes+=x.replaced;
      c.oldMiddleIds+=x.old_middle??x.oldMiddle;c.newMiddleIds+=x.new_middle??x.newMiddle;
      if(this.mode==="typed_early")ids=this.materialize(ids);
    }
    if(audit)audit(ids,null);
    const out=this.view.request({text,ids,hint:null});
    // Request uses the same Delta code and retains its own ids.slice().
    // Typed-late changes only internal representation and conversion location.
    out.tokens=this.materialize(out.tokens);
    return out;
  }
}
// Directly exercise the binding's ownership, including empty arrays, no-ops,
// growth/shrink/reset and JS mutation of the transferred buffer itself.
// This is separate from the request-level public-output mutation checks.
function bindingOwnership(enc,native){
  const samples=["","abc def","abc XYZ def","abc XYZ def","a ".repeat(4096),"a","", "é 日本語🙂", "é 日本語🙂 z"];
  let checks=0;
  for(const prof of [false,true]){
    native.reset();
    let saved=[];
    for(const text of samples){
      const x=prof?native.indexed_typed_profile(text,false):native.indexed_typed(text,false);
      assert.ok(x.ids instanceof Uint32Array);
      assert.deepEqual(Array.from(x.ids),Array.from(enc.encode(text,"all")));
      // A later native request must not mutate earlier typed buffers.
      for(const [ids,copy] of saved)assert.deepEqual(Array.from(ids),copy);
      // Mutate the returned transfer buffer, then verify the identical snapshot.
      if(x.ids.length)x.ids[0]=0xffffffff;
      saved.push([x.ids,Array.from(x.ids)]);
      const y=native.indexed_typed(text,false);
      assert.deepEqual(Array.from(y.ids),Array.from(enc.encode(text,"all")));
      for(const [ids,copy] of saved)assert.deepEqual(Array.from(ids),copy);
      checks++;
    }
    native.reset();
    for(const [ids,copy] of saved)assert.deepEqual(Array.from(ids),copy);
    if(global.gc)global.gc();
    for(const [ids,copy] of saved)assert.deepEqual(Array.from(ids),copy);
  }
  return checks;
}



const {diffArrays}=require("diff");
const MIN_MATCH=8,MYERS_BUDGET=512;
// Match triples [old token start, new token start, number of IDs].
// They mean content equality, not text-edit provenance.
function myersMatches(a,b,p,s,c){
  const x=Array.from(a.slice(p,a.length-s)),y=Array.from(b.slice(p,b.length-s));
  if(!x.length||!y.length)return [];
  const d=diffArrays(x,y,{maxEditLength:MYERS_BUDGET});
  if(!d){c.diffAborts=(c.diffAborts||0)+1;return [];}
  let i=p,j=p;const matches=[];
  for(const z of d){
    if(z.added)j+=z.count;
    else if(z.removed)i+=z.count;
    else{if(z.count>=MIN_MATCH)matches.push([i,j,z.count]);i+=z.count;j+=z.count;}
  }
  assert.equal(i,a.length-s);assert.equal(j,b.length-s);
  return matches;
}
function hashBlock(a,i){
  let h=2166136261;
  for(let k=0;k<MIN_MATCH;k++)h=Math.imul(h^a[i+k],16777619);
  return h>>>0;
}
// Cheap bounded-width anchors: sample old disjoint blocks, scan all new
// windows; use only unique hash keys in both sets. Collisions cause lost
// opportunities, not false reuse, because every accepted ID is verified.
function anchorMatches(a,b,p,s,c){
  const ae=a.length-s,be=b.length-s,old=new Map(),fresh=new Map();
  for(let i=p;i+MIN_MATCH<=ae;i+=MIN_MATCH){
    const h=hashBlock(a,i);old.set(h,old.has(h)?-1:i);
  }
  for(let j=p;j+MIN_MATCH<=be;j++){
    const h=hashBlock(b,j);
    if((old.get(h)??-1)>=0)fresh.set(h,fresh.has(h)?-1:j);
  }
  const ordered=[];
  for(const [h,j] of fresh)if(j>=0)ordered.push([old.get(h),j]);
  // Map insertion order is the order of first new occurrence.
  let ai=p,bi=p;const matches=[];
  for(let [i,j] of ordered){
    if(i<ai||j<bi)continue;
    let k=0;while(k<MIN_MATCH&&a[i+k]===b[j+k])k++;
    if(k!==MIN_MATCH){c.hashRejects=(c.hashRejects||0)+1;continue;}
    while(i>ai&&j>bi&&a[i-1]===b[j-1]){i--;j--;k++;}
    while(i+k<ae&&j+k<be&&a[i+k]===b[j+k])k++;
    matches.push([i,j,k]);ai=i+k;bi=j+k;
  }
  return matches;
}
function makeEdges(prev,text,ids,p,s){
  const rs=prev.runs;
  let l=lowerBound(rs,r=>r[1]>=p);
  while(l>0&&!guard(prev.text,rs[l-1][3]))l--;
  let r=lowerBound(rs,r=>r[0]>prev.ids.length-s);
  while(r<rs.length&&!guard(prev.text,rs[r][2]))r++;
  if(l>r)throw new BoundaryError("edge overlap");
  const dt=ids.length-prev.ids.length,dc=text.length-prev.text.length;
  const edges=[];
  if(l)edges.push([0,l,0,0]);
  if(r<rs.length)edges.push([r,rs.length,dt,dc]);
  return {l,r,edges,units:(r<rs.length?rs[r][2]+dc:text.length)-(l?rs[l-1][3]:0)};
}
// Map selected new token boundaries to UTF16. Scan the exact token-byte
// lengths only up to the last requested point. ASCII is a direct mapping;
// Unicode uses one monotone scalar pass. No grapheme oracle is consulted.
function targetChars(text,ids,targets,cache,c){
  const wanted=[...new Set(targets)].sort((a,b)=>a-b),bytes=new Map();
  let i=0,n=0;
  for(const t of wanted){
    if(t<i||t>ids.length)throw new BoundaryError("bad target");
    while(i<t){
      const z=cache.decode_single_token_bytes(ids[i++]).length;
      if(!z)throw new BoundaryError("empty token");
      n+=z;
    }
    bytes.set(t,n);
  }
  c.coordinateIds=(c.coordinateIds||0)+i;
  const chars=new Map(),ascii=Buffer.byteLength(text,"utf8")===text.length;
  if(ascii){
    for(const [t,b] of bytes){if(b>text.length)throw new BoundaryError("coordinate overflow");chars.set(t,b);}
  }else{
    let p=0,b=0;
    for(const [t,w] of bytes){
      while(b<w&&p<text.length){
        const cp=text.codePointAt(p);
        b+=cp<0x80?1:cp<0x800?2:cp<0x10000?3:4;
        p+=cp>0xffff?2:1;
      }
      if(b===w)chars.set(t,p); // otherwise cuts through a UTF8 scalar
    }
    c.coordinateUnits=(c.coordinateUnits||0)+p;
  }
  return chars;
}
// Descriptor island [old run begin, old run end, token translation,
// UTF16 translation]. Both endpoints are common boundaries strictly
// inside an equal ID block, so both reset witnesses are retained.
function certify(prev,text,ids,p,s,matches,cache,c){
  const {l,r,edges,units}=makeEdges(prev,text,ids,p,s),rs=prev.runs;
  if(l===r||!matches.length)return null;
  const proposed=[],targets=[];
  let oi=p,ni=p;
  for(const [a,b,k] of matches){
    if(a<oi||b<ni||k<MIN_MATCH||a+k>prev.ids.length-s||b+k>ids.length-s)
      throw new BoundaryError("unordered matches");
    oi=a+k;ni=b+k;
    c.proposedMatches=(c.proposedMatches||0)+1;
    c.verifiedIds=(c.verifiedIds||0)+k;
    let equal=true;
    for(let t=0;t<k;t++)if(prev.ids[a+t]!==ids[b+t]){equal=false;break;}
    if(!equal){c.rejectedMatches=(c.rejectedMatches||0)+1;continue;}
    // Trim both sides to *strictly* interior, complete old display runs.
    let lo=Math.max(l,lowerBound(rs,q=>q[0]>a));
    let hi=Math.min(r,lowerBound(rs,q=>q[1]>=a+k));
    while(lo<hi&&!guard(prev.text,rs[lo][2]))lo++;
    while(lo<hi&&!guard(prev.text,rs[hi-1][3]))hi--;
    if(lo>=hi)continue;
    const dt=b-a,A=rs[lo][0]+dt,B=rs[hi-1][1]+dt;
    proposed.push([lo,hi,dt,A,B]);targets.push(A,B);
  }
  if(!proposed.length)return null;
  const chars=targetChars(text,ids,targets,cache,c);
  const interior=[];
  for(const [lo,hi,dt,A,B] of proposed){
    const a=chars.get(A),b=chars.get(B),x=rs[lo][2],y=rs[hi-1][3];
    if(a===undefined||b===undefined||a>b||!guard(text,a)||!guard(text,b)||
       b-a!==y-x||text.slice(a,b)!==prev.text.slice(x,y)){
      c.rejectedMatches=(c.rejectedMatches||0)+1;continue;
    }
    c.verifiedUnits=(c.verifiedUnits||0)+(b-a);
    interior.push([lo,hi,dt,a-x]);
  }
  if(!interior.length)return null;
  const blocks=edges.concat(interior).sort((a,b)=>a[0]-b[0]);
  // Explicitly check monotone coordinates and non-overlap. A gap must be
  // a legal interval in both coordinate systems before invoking Join.
  let old=0,t=0,x=0,reused=0;
  for(const [lo,hi,dt,dc] of blocks){
    const a=rs[lo],b=rs[hi-1];
    if(lo<old||hi<=lo||a[0]+dt<t||a[2]+dc<x||b[1]+dt>ids.length||b[3]+dc>text.length)
      throw new BoundaryError("nonmonotone reuse plan");
    old=hi;t=b[1]+dt;x=b[3]+dc;
    reused+=b[3]-a[2];
  }
  const saved=units-(text.length-reused);
  if(saved<=0)return null;
  return {blocks,baselineJoinUnits:units,plannedJoinUnits:text.length-reused,
          interiorIslands:interior.length,savedUnits:saved};
}
function applyPlan(prev,text,ids,plan,cache,c,phase){
  const rs=prev.runs,out=[];
  let t=0,x=0;
  const timed=(k,f)=>phase?phase.measure(k,f):f();
  function gap(T,X){
    if(T<t||X<x)throw new BoundaryError("bad plan gap");
    if(T===t&&X===x)return;
    const mid=timed("join",()=>joinRuns(text.slice(x,X),ids,t,T,x,cache,c));
    for(const z of mid)out.push(z);
    t=T;x=X;
  }
  for(const [lo,hi,dt,dc] of plan.blocks){
    const a=rs[lo],b=rs[hi-1];
    gap(a[0]+dt,a[2]+dc);
    timed("rebase",()=>{
      for(let i=lo;i<hi;i++){
        const z=rs[i];
        out.push(dt||dc?[z[0]+dt,z[1]+dt,z[2]+dc,z[3]+dc]:z);
      }
      c.reusedRuns+=hi-lo;c.reusedTokens+=b[1]-a[0];
    });
    t=b[1]+dt;x=b[3]+dc;
  }
  gap(ids.length,text.length);
  c.local++;c.islandEdits=(c.islandEdits||0)+1;
  c.interiorIslands=(c.interiorIslands||0)+plan.interiorIslands;
  c.savedUnits=(c.savedUnits||0)+plan.savedUnits;
  c.baselineUnitsOnIslandEdits=(c.baselineUnitsOnIslandEdits||0)+plan.baselineJoinUnits;
  c.plannedUnitsOnIslandEdits=(c.plannedUnitsOnIslandEdits||0)+plan.plannedJoinUnits;
  return out;
}
function knownInput(mode,item){
  if(mode==="known_plan"||mode==="profile_known_plan")return item.knownPlan??null;
  if(mode==="known_matches"||mode==="profile_known_matches")return item.knownMatches??null;
  return null;
}
// Diagnostic-only preprocessing. Use exact *old* static descriptors and
// reference IDs, not reference new segments, to prepare the same bounded
// Myers match set and the certified reuse plan. The online modes never
// receive these fields. Correctness against the actual viewer is audited
// independently. These plans are not optimality certificates.
function prepareKnown(enc,sessions){
  const summary={matches_ms:0,certify_ms:0,planned:0,aborts:0};
  for(const session of sessions){
    let prev=null;const cache=new ByteCache(enc),c={joinCalls:0,joinUnits:0};
    for(const item of session){
      item.knownMatches=null;item.knownPlan=null;
      const {text,ref}=item,ids=ref.tokens;
      if(!safe(text)){prev=null;continue;}
      if(prev){
        const t=performance.now(),[p,s]=matchingEdges(prev.ids,ids);
        const matches=myersMatches(prev.ids,ids,p,s,c);
        summary.matches_ms+=performance.now()-t;
        item.knownMatches={p,s,matches};
        const u=performance.now();
        try{item.knownPlan=certify(prev,text,ids,p,s,matches,cache,c);}
        catch(e){if(!(e instanceof BoundaryError))throw e;}
        summary.certify_ms+=performance.now()-u;
        if(item.knownPlan)summary.planned++;
      }
      try{prev={text,ids,runs:joinRuns(text,ids,0,ids.length,0,cache,c)};}
      catch(e){if(!(e instanceof BoundaryError))throw e;prev=null;}
    }
    summary.aborts+=c.diffAborts||0;
  }
  return summary;
}
function islandLocal(self,text,ids,base){
  const prev=self.prev,c=self.counts,phase=self.phase??null,mode=self.islandMode;
  const timed=(k,f)=>phase?phase.measure(k,f):f();
  let plan=null;
  if(mode==="known_plan")plan=self.known;
  else{
    let p,s,matches;
    if(mode==="known_matches"){
      if(!self.known)return base();
      ({p,s,matches}=self.known);
    }else{
      [p,s]=timed("id_match",()=>matchingEdges(prev.ids,ids));
      // Common prefix/suffix are intentionally excluded from discovery.
      // A one-gap insertion/deletion does not need an interior search.
      matches=timed("discover",()=>mode==="myers"?myersMatches(prev.ids,ids,p,s,c):anchorMatches(prev.ids,ids,p,s,c));
    }
    if(matches.length){
      try{plan=timed("certify",()=>certify(prev,text,ids,p,s,matches,self.cache,c));}
      catch(e){if(!(e instanceof BoundaryError))throw e;c.planRejects=(c.planRejects||0)+1;}
    }
  }
  if(!plan){c.singleFallbacks=(c.singleFallbacks||0)+1;return base();}
  try{return applyPlan(prev,text,ids,plan,self.cache,c,phase);}
  catch(e){
    if(!(e instanceof BoundaryError))throw e;
    c.planRejects=(c.planRejects||0)+1;return base();
  }
}
class IslandRequest extends Request{
  constructor(enc,mode){super(enc,"delta","given");this.islandMode=mode;this.known=null;}
  local(text,ids){return islandLocal(this,text,ids,()=>super.local(text,ids));}
}
class ProfileIslandRequest extends ProfileRequest{
  constructor(enc,mode,phase){super(enc,phase);this.islandMode=mode;this.known=null;}
  local(text,ids){return islandLocal(this,text,ids,()=>super.local(text,ids));}
}
class IslandIntegrated extends TypedIntegrated{
  constructor(enc,native,mode,profile){
    super(enc,native,"typed_loop",profile);
    this.view=profile?new ProfileIslandRequest(enc,mode,this.phase):new IslandRequest(enc,mode);
    this.islandMode=mode;
  }
  request(text,audit=null,known=null){
    this.view.known=known;
    return super.request(text,audit);
  }
}
function make(enc,native,mode){
  if(mode==="scan_delta")return new Integrated(enc,native,mode);
  const profile=mode.startsWith("profile_"),name=profile?mode.slice(8):mode;
  if(name==="typed_loop")return new TypedIntegrated(enc,native,"typed_loop",profile);
  if(!candidates.includes(name))throw Error("unknown mode "+name);
  return new IslandIntegrated(enc,native,name,profile);
}
function bench(enc,native,sessions,replica){
  const rounds=Object.fromEntries(modes.map(x=>[x,[]]));
  const random=rng(194117+replica);
  for(let round=0;round<5;round++){
    for(const mode of shuffle(modes,random)){
      if(global.gc)global.gc();
      const prof=mode.startsWith("profile_"),phase={},initialPhase={},first=[],edits=[];
      let total=0,initTotal=0;
      const mem0=process.memoryUsage();let maxRss=mem0.rss,maxHeap=mem0.heapUsed,maxExternal=mem0.external;
      for(const session of sessions){
        const t=performance.now(),req=make(enc,native,mode);
        if(prof)req.phase.add("session_init",performance.now()-t);
        let got=req.request(session[0].text,null,knownInput(mode,session[0]));
        let init=performance.now()-t;first.push(init);initTotal+=init;
        const startPhase=prof?{...req.phase.ms}:null;
        for(let j=1;j<session.length;j++){
          const q=performance.now();
          got=req.request(session[j].text,null,knownInput(mode,session[j]));
          edits.push(performance.now()-q);
        }
        const elapsed=performance.now()-t;total+=elapsed;
        assert.equal(got.count,session.at(-1).ref.count);
        if(prof){
          const p={...req.phase.ms};p.other=elapsed-Object.values(p).reduce((a,b)=>a+b,0);add(phase,p);
          startPhase.other=init-Object.values(startPhase).reduce((a,b)=>a+b,0);add(initialPhase,startPhase);
        }
        const m=process.memoryUsage();maxRss=Math.max(maxRss,m.rss);maxHeap=Math.max(maxHeap,m.heapUsed);maxExternal=Math.max(maxExternal,m.external);
      }
      rounds[mode].push({total_ms:total,initial_ms:initTotal,edit_ms:total-initTotal,first_ms:first,edit_samples_ms:edits,
        phase_ms:prof?phase:null,initial_phase_ms:prof?initialPhase:null,
        end_sampled_memory_bytes:{rss:maxRss,heap:maxHeap,external:maxExternal}});
    }
  }
  const collect=k=>Object.fromEntries(modes.map(m=>[m,median(rounds[m].map(x=>x[k]))]));
  const ms=collect("total_ms"),initial_ms=collect("initial_ms"),edit_ms=collect("edit_ms");
  const p95=Object.fromEntries(modes.map(m=>[m,pctl(rounds[m].flatMap(x=>x.edit_samples_ms),.95)]));
  const p50=Object.fromEntries(modes.map(m=>[m,pctl(rounds[m].flatMap(x=>x.edit_samples_ms),.5)]));
  const profiles={};
  for(const m of modes.filter(x=>x.startsWith("profile_"))){
    const row=rounds[m].slice().sort((a,b)=>a.total_ms-b.total_ms)[2];
    const edits=Object.fromEntries(Object.keys(row.phase_ms).map(k=>[k,row.phase_ms[k]-(row.initial_phase_ms[k]||0)]));
    profiles[m]={session_ms:row.total_ms,initial_ms:row.initial_ms,edit_ms:row.edit_ms,
      phase_ms:row.phase_ms,initial_phase_ms:row.initial_phase_ms,edit_phase_ms:edits,
      edit_shares:Object.fromEntries(Object.entries(edits).map(([k,v])=>[k,v/row.edit_ms])),
      instrumentation_ratio:ms[m]/ms[m.slice(8)]};
  }
  const ratios=Object.fromEntries(candidates.map(m=>[m,{
    session:ms.typed_loop/ms[m],edit:edit_ms.typed_loop/edit_ms[m],first:initial_ms.typed_loop/initial_ms[m],p95:p95.typed_loop/p95[m],
    vs_scan_session:ms.scan_delta/ms[m],vs_scan_edit:edit_ms.scan_delta/edit_ms[m]}]));
  return {median_ms:ms,initial_ms,edit_ms,edit_p50_ms:p50,edit_p95_ms:p95,rounds,profiles,ratios};
}
function main(){
  const replica=Number(process.env.REPLICA||1),out={protocol:"multi-island-join-development-v1",replica,rows:[],stress:{},setup:{}};
  const save=()=>fs.writeFileSync("multi_island_results.json",JSON.stringify(out,null,2)+"\n");save();
  for(const vocab of ["cl100k_base","o200k_base"]){
    let t=performance.now();const enc=get_encoding(vocab),wasm_ms=performance.now()-t;
    t=performance.now();const native=new NativeEncoder("integrated_ui/"+vocab+".tiktoken",patterns[vocab]);
    out.setup[vocab]={wasm_ms,native_ms:performance.now()-t};
    out.stress[vocab]=stress(enc,native);out.stress[vocab].bindingOwnership=bindingOwnership(enc,native);save();
    console.log("ISLAND_STRESS",JSON.stringify({vocab,...out.stress[vocab]}));
    for(const [trace,runs] of Object.entries(traces)){
      const sessions=runs.map(run=>run.map(text=>({text,ref:reference(enc,text)})));
      const oracle=prepareKnown(enc,sessions);
      const checks=checked(enc,native,sessions,true);
      // No change to native work or public ID transfers.
      for(const m of candidates){
        for(const k of ["nativeFallback","fullBytes","localBytes","oldWindowBytes","oldMiddleIds","newMiddleIds","transferredIds","materializedIds","typedCalls"])
          assert.equal(checks[m][k],checks.typed_loop[k],[m,k,"native or transfer drift"]);
      }
      // Offline plan, known matches and online bounded Myers use the same
      // geometry. If validation/fallback differs, do not claim matched costs.
      for(const k of ["joinUnits","joinCalls","reusedRuns","reusedTokens","savedUnits","interiorIslands","islandEdits"])
        for(const m of ["known_matches","myers"])
          assert.equal(checks[m][k]||0,checks.known_plan[k]||0,[m,k,"plan mismatch"]);
      const result=bench(enc,native,sessions,replica);
      const row={vocab,trace,snapshots:sessions.flat().length,oracle,checks,...result};
      out.rows.push(row);save();
      console.log("ISLAND_ROW",JSON.stringify({vocab,trace,oracle,checks,ms:row.median_ms,initial_ms:row.initial_ms,edit_ms:row.edit_ms,p95_ms:row.edit_p95_ms,ratios:row.ratios,profiles:row.profiles}));
    }
    enc.free();
  }
  // Known-plan/matches arms never qualify as online candidates.
  out.gates=Object.fromEntries(["myers","anchors"].map(m=>[m,Object.fromEntries(
    [["session",1.10],["edit",1.10],["first",.95],["p95",.95]].map(([k,v])=>[k,out.rows.every(r=>r.ratios[m][k]>=v)]))]));
  save();console.log("ISLAND_GATE",JSON.stringify(out.gates));
}
main();
