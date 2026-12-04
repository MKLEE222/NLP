//! Node binding for pinned native tiktoken 0.12.0. Scan1 port in UTF-8 bytes.
use super::{CoreBPE, HashMap, Rank, byte_pair_encode};
use base64::Engine;
use napi_derive::napi;
use napi::bindgen_prelude::Uint32Array;

fn guard(bytes: &[u8], end: usize) -> bool {
    if end == 0 || end >= bytes.len() { return false; }
    let a = bytes[end - 1];
    let b = bytes[end];
    (a.is_ascii_alphanumeric() && matches!(b, b' ' | b'\t' | b'\r' | b'\n')) ||
        (a.is_ascii_alphabetic() && b.is_ascii_digit()) ||
        (a.is_ascii_digit() && b.is_ascii_alphabetic())
}

struct Index {
    cuts: Vec<(usize,usize)>,
    long_pieces: HashMap<Vec<u8>, Vec<Rank>>,
    cache: bool,
}
impl Index {
    fn new()->Self { Self { cuts:vec![], long_pieces:HashMap::default(), cache:true } }
    fn piece(&mut self, enc: &CoreBPE, piece: &[u8], ids: &mut Vec<Rank>) {
        if let Some(id) = enc.encoder.get(piece) {
            ids.push(*id);
        } else if self.cache && (64..=16384).contains(&piece.len()) {
            // Both arms get the same bounded cache for long unbroken strings.
            if let Some(found) = self.long_pieces.get(piece) {
                ids.extend_from_slice(found);
            } else {
                let encoded = byte_pair_encode(piece, &enc.encoder);
                ids.extend_from_slice(&encoded);
                if self.long_pieces.len() >= 128 { self.long_pieces.clear(); }
                self.long_pieces.insert(piece.to_vec(), encoded);
            }
        } else {
            ids.extend(byte_pair_encode(piece, &enc.encoder));
        }
    }


    fn scan(&mut self,enc:&CoreBPE,text:&str)->(Vec<Rank>,Vec<(usize,usize)>) {
        let mut ids=Vec::new();
        let mut points=vec![(0,0)];
        for m in enc._get_tl_regex().find_iter(text) {
            let m=m.unwrap();
            self.piece(enc,m.as_str().as_bytes(),&mut ids);
            if guard(text.as_bytes(),m.end()) { points.push((m.end(),ids.len())); }
        }
        points.push((text.len(),ids.len()));
        (ids,points)
    }
    fn commit(&mut self,i:usize,j:usize,local:Vec<(usize,usize)>) {
        let (a,t)=self.cuts[i];
        let (b,u)=self.cuts[j];
        let (nc,nt)=*local.last().unwrap();
        for (x,y) in &mut self.cuts[j+1..] {
            *x=(*x-b)+a+nc; *y=(*y-u)+t+nt;
        }
        self.cuts.splice(i..=j,local.into_iter().map(|(x,y)|(a+x,t+y)));
    }
}
// Matching byte flanks, clipped to scalar boundaries. Never cut UTF-8 inside a scalar.
fn text_edges(a:&str,b:&str)->(usize,usize) {
    let aa=a.as_bytes(); let bb=b.as_bytes();
    let n=aa.len().min(bb.len());
    let mut p=0;
    while p<n && aa[p]==bb[p] {p+=1;}
    while !a.is_char_boundary(p)||!b.is_char_boundary(p) {p-=1;}
    let mut s=0;
    while s<n-p && aa[aa.len()-s-1]==bb[bb.len()-s-1] {s+=1;}
    while !a.is_char_boundary(aa.len()-s)||!b.is_char_boundary(bb.len()-s) {s-=1;}
    (p,s)
}
fn id_edges(a:&[Rank],b:&[Rank])->(usize,usize) {
    let n=a.len().min(b.len());let mut p=0;let mut s=0;
    while p<n && a[p]==b[p] {p+=1;}
    while s<n-p && a[a.len()-s-1]==b[b.len()-s-1] {s+=1;}
    (p,s)
}
#[napi(object)]
pub struct Snapshot {
    pub ids: Vec<u32>,
    pub known: bool,
    pub p: u32,
    pub s: u32,
    pub encoded: u32,
    pub replaced: u32,
    pub old_middle: u32,
    pub new_middle: u32,
}
#[napi(object)]
pub struct TimedSnapshot {
    pub ids: Vec<u32>,
    pub known: bool,
    pub p: u32,
    pub s: u32,
    pub encoded: u32,
    pub replaced: u32,
    pub old_middle: u32,
    pub new_middle: u32,
    pub body_ns: f64,
    pub clone_ns: f64,
}

#[napi(object)]
pub struct TypedSnapshot {
    pub ids: Uint32Array,
    pub known: bool,
    pub p: u32,
    pub s: u32,
    pub encoded: u32,
    pub replaced: u32,
    pub old_middle: u32,
    pub new_middle: u32,
}

#[napi(object)]
pub struct TypedTimedSnapshot {
    pub ids: Uint32Array,
    pub known: bool,
    pub p: u32,
    pub s: u32,
    pub encoded: u32,
    pub replaced: u32,
    pub old_middle: u32,
    pub new_middle: u32,
    pub body_ns: f64,
    pub clone_ns: f64,
}

#[napi]
pub struct NativeEncoder {
    core: CoreBPE,
    index: Index,
    text: Option<String>,
    ids: Vec<Rank>,
}
#[napi]
impl NativeEncoder {
    #[napi(constructor)]
    pub fn new(path:String,pattern:String)->napi::Result<Self>{
        let err=|e:String|napi::Error::from_reason(e);
        let raw=std::fs::read_to_string(path).map_err(|e|err(e.to_string()))?;
        let mut ranks=HashMap::default();
        for line in raw.lines() {
            let mut it=line.split_whitespace();
            let b=base64::engine::general_purpose::STANDARD.decode(it.next().ok_or_else(||err("missing bytes".into()))?).map_err(|e|err(e.to_string()))?;
            let rank:Rank=it.next().ok_or_else(||err("missing rank".into()))?.parse::<Rank>().map_err(|e|err(e.to_string()))?;
            if ranks.insert(b,rank).is_some(){return Err(err("duplicate bytes".into()));}
        }
        let core=CoreBPE::new_internal(ranks,HashMap::default(),&pattern).map_err(|e|err(e.to_string()))?;
        Ok(Self{core,index:Index::new(),text:None,ids:vec![]})
    }
    #[napi]
    pub fn reset(&mut self) {
        self.index=Index::new();self.text=None;self.ids=vec![];
    }
    #[napi]
    pub fn full(&self,text:String)->Vec<u32>{
        self.core.encode_ordinary(&text)
    }
    #[napi]
    pub fn indexed(&mut self,text:String,want_hint:bool)->Snapshot{
        let mut p=0;let mut s=0;let mut encoded=text.len();let mut replaced=0;let mut old_middle=0;let mut new_middle=0;let mut known=false;
        if let Some(old)=self.text.as_ref(){
            let (a,b)=text_edges(old,&text);
            if a==old.len()&&a==text.len(){
                encoded=0;p=self.ids.len();known=want_hint;
            }else{
                let end=old.len()-b;
                let new_end=text.len()-b;
                let i=self.index.cuts.partition_point(|&(x,_)|x<a).saturating_sub(1);
                let j=self.index.cuts.partition_point(|&(x,_)|x<=end).min(self.index.cuts.len()-1);
                let (l,t)=self.index.cuts[i];let (r,u)=self.index.cuts[j];
                let stop=r-end+new_end;
                let mid=&text[l..stop];
                let (fresh,points)=self.index.scan(&self.core,mid);
                encoded=mid.len();replaced=r-l;old_middle=u-t;new_middle=fresh.len();
                if want_hint{
                    let (lp,rs)=id_edges(&self.ids[t..u],&fresh);
                    p=t+lp;s=self.ids.len()-u+rs;
                    // If the entire replaced window matches, the outer suffix is
                    // also part of the maximal prefix (disjoint flank convention).
                    if lp==u-t && lp==fresh.len(){p+=self.ids.len()-u;s=0;}
                    known=true;
                }
                self.ids.splice(t..u,fresh);
                self.index.commit(i,j,points);
            }
        }else{
            let (ids,points)=self.index.scan(&self.core,&text);
            new_middle=ids.len();self.ids=ids;self.index.cuts=points;
        }
        self.text=Some(text);
        Snapshot{ids:self.ids.clone(),known,p:p as u32,s:s as u32,encoded:encoded as u32,
            replaced:replaced as u32,old_middle:old_middle as u32,new_middle:new_middle as u32}
    }
    #[napi(js_name = "indexed_update")]
    pub fn indexed_update(&mut self,text:String,want_hint:bool)->Snapshot{
        let mut p=0;let mut s=0;let mut encoded=text.len();let mut replaced=0;let mut old_middle=0;let mut new_middle=0;let mut known=false;
        if let Some(old)=self.text.as_ref(){
            let (a,b)=text_edges(old,&text);
            if a==old.len()&&a==text.len(){
                encoded=0;p=self.ids.len();known=want_hint;
            }else{
                let end=old.len()-b;
                let new_end=text.len()-b;
                let i=self.index.cuts.partition_point(|&(x,_)|x<a).saturating_sub(1);
                let j=self.index.cuts.partition_point(|&(x,_)|x<=end).min(self.index.cuts.len()-1);
                let (l,t)=self.index.cuts[i];let (r,u)=self.index.cuts[j];
                let stop=r-end+new_end;
                let mid=&text[l..stop];
                let (fresh,points)=self.index.scan(&self.core,mid);
                encoded=mid.len();replaced=r-l;old_middle=u-t;new_middle=fresh.len();
                if want_hint{
                    let (lp,rs)=id_edges(&self.ids[t..u],&fresh);
                    p=t+lp;s=self.ids.len()-u+rs;
                    // If the entire replaced window matches, the outer suffix is
                    // also part of the maximal prefix (disjoint flank convention).
                    if lp==u-t && lp==fresh.len(){p+=self.ids.len()-u;s=0;}
                    known=true;
                }
                self.ids.splice(t..u,fresh);
                self.index.commit(i,j,points);
            }
        }else{
            let (ids,points)=self.index.scan(&self.core,&text);
            new_middle=ids.len();self.ids=ids;self.index.cuts=points;
        }
        self.text=Some(text);
        Snapshot{ids:vec![],known,p:p as u32,s:s as u32,encoded:encoded as u32,
            replaced:replaced as u32,old_middle:old_middle as u32,new_middle:new_middle as u32}
    }
    #[napi(js_name = "indexed_profile")]
    pub fn indexed_profile(&mut self,text:String,want_hint:bool)->TimedSnapshot{
        let start=std::time::Instant::now();
        let mut p=0;let mut s=0;let mut encoded=text.len();let mut replaced=0;let mut old_middle=0;let mut new_middle=0;let mut known=false;
        if let Some(old)=self.text.as_ref(){
            let (a,b)=text_edges(old,&text);
            if a==old.len()&&a==text.len(){
                encoded=0;p=self.ids.len();known=want_hint;
            }else{
                let end=old.len()-b;
                let new_end=text.len()-b;
                let i=self.index.cuts.partition_point(|&(x,_)|x<a).saturating_sub(1);
                let j=self.index.cuts.partition_point(|&(x,_)|x<=end).min(self.index.cuts.len()-1);
                let (l,t)=self.index.cuts[i];let (r,u)=self.index.cuts[j];
                let stop=r-end+new_end;
                let mid=&text[l..stop];
                let (fresh,points)=self.index.scan(&self.core,mid);
                encoded=mid.len();replaced=r-l;old_middle=u-t;new_middle=fresh.len();
                if want_hint{
                    let (lp,rs)=id_edges(&self.ids[t..u],&fresh);
                    p=t+lp;s=self.ids.len()-u+rs;
                    // If the entire replaced window matches, the outer suffix is
                    // also part of the maximal prefix (disjoint flank convention).
                    if lp==u-t && lp==fresh.len(){p+=self.ids.len()-u;s=0;}
                    known=true;
                }
                self.ids.splice(t..u,fresh);
                self.index.commit(i,j,points);
            }
        }else{
            let (ids,points)=self.index.scan(&self.core,&text);
            new_middle=ids.len();self.ids=ids;self.index.cuts=points;
        }
        self.text=Some(text);
        let body_ns=start.elapsed().as_nanos() as f64;
        let copy_start=std::time::Instant::now();
        let ids=self.ids.clone();
        let clone_ns=copy_start.elapsed().as_nanos() as f64;
        TimedSnapshot{ids,known,p:p as u32,s:s as u32,encoded:encoded as u32,
            replaced:replaced as u32,old_middle:old_middle as u32,new_middle:new_middle as u32,body_ns,clone_ns}
    }
    #[napi(js_name = "export_ids")]
    pub fn export_ids(&self)->Vec<u32>{self.ids.clone()}


    // The same state update and same owned Vec clone as indexed().
    // Move only that independent clone into the typed-array wrapper.
    // Never expose a view of self.ids, and do not reuse caller-owned buffers.
    #[napi(js_name = "indexed_typed")]
    pub fn indexed_typed(&mut self,text:String,want_hint:bool)->TypedSnapshot{
        let Snapshot{ids,known,p,s,encoded,replaced,old_middle,new_middle}=self.indexed(text,want_hint);
        TypedSnapshot{ids:Uint32Array::new(ids),known,p,s,encoded,replaced,old_middle,new_middle}
    }
    #[napi(js_name = "indexed_typed_profile")]
    pub fn indexed_typed_profile(&mut self,text:String,want_hint:bool)->TypedTimedSnapshot{
        let TimedSnapshot{ids,known,p,s,encoded,replaced,old_middle,new_middle,body_ns,clone_ns}=self.indexed_profile(text,want_hint);
        TypedTimedSnapshot{ids:Uint32Array::new(ids),known,p,s,encoded,replaced,old_middle,new_middle,body_ns,clone_ns}
    }

}
