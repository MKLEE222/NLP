//! Candidate for a six-byte miss after the existing vocabulary and memo paths.
//! Build once per immutable rank map. Pass every ordinary token, including
//! noncanonical entries. Only valid UTF-8 pieces may use this path.
pub struct Split {
    short_left: Box<[u64]>,  // last continuation -> right lead
    long_left: Box<[u64]>,   // last two continuations -> right lead
    right: Box<[u64]>,       // right lead + continuation -> left last
    ids: Box<[[u32; 3]]>,
}

fn cont(x: u8) -> bool { x & 192 == 128 }
fn lead(x: u8) -> bool { x & 240 == 224 }
fn key(a: u8,b: u8,c: u8) -> usize {
    ((a as usize & 15)<<12) | ((b as usize & 63)<<6) | (c as usize & 63)
}

impl Split {
    pub fn build<'a>(vocab: impl IntoIterator<Item=&'a [u8]>,
                     mut encode_piece: impl FnMut(&str)->Vec<u32>) -> Self {
        let mut s = Self {
            short_left: vec![0;64].into_boxed_slice(),
            long_left: vec![0;4096].into_boxed_slice(),
            right: vec![0;1024].into_boxed_slice(),
            ids: vec![[u32::MAX;3];65536].into_boxed_slice(),
        };
        for t in vocab {
            for k in 1..t.len() {
                let (x,y)=(t[k-1],t[k]);
                if !cont(x) || !lead(y) { continue; }
                let (i,j)=((x&63) as usize,(y&15) as usize);
                if k>=2 {
                    if cont(t[k-2]) {
                        s.long_left[((t[k-2]&63) as usize)*64+i] |= 1<<j;
                    }
                } else if t.len()==2 {
                    s.short_left[i] |= 1<<j;
                } else if cont(t[k+1]) {
                    s.right[j*64+(t[k+1]&63) as usize] |= 1<<i;
                }
            }
        }
        for n in 0x800..=0xffffu32 {
            if let Some(ch)=char::from_u32(n) {
                let mut buf=[0;4];
                let v=encode_piece(ch.encode_utf8(&mut buf));
                assert!((1..=3).contains(&v.len()) && !v.contains(&u32::MAX));
                s.ids[n as usize][..v.len()].copy_from_slice(&v);
            }
        }
        s
    }

    #[inline(always)]
    pub fn certified(&self, piece:&str) -> Option<(usize,usize)> {
        let b=piece.as_bytes();
        if b.len()!=6 || !lead(b[0]) || !lead(b[3]) { return None; }
        let l=key(b[0],b[1],b[2]);
        let r=key(b[3],b[4],b[5]);
        let bad=((self.short_left[l&63] | self.long_left[l&4095]) >> (r>>12))
               | (self.right[r>>6] >> (l&63));
        if bad&1==0 { Some((l,r)) } else { None }
    }

    #[inline(always)]
    pub fn try_emit(&self, piece:&str, out:&mut Vec<u32>) -> bool {
        let Some((l,r))=self.certified(piece) else {return false};
        let a=self.ids[l];
        let b=self.ids[r];
        for row in [a,b] {
            out.push(row[0]);
            if row[1]!=u32::MAX {out.push(row[1]);}
            if row[2]!=u32::MAX {out.push(row[2]);}
        }
        true
    }
}

