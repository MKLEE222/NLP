use mtc_inc_bpe::{EagerBpeTokenization,TokenId};
fn push(s:&mut EagerBpeTokenization<&IncBpeTokenizer>,p:&IncBpeTokenizer,b:Option<u8>,out:&mut Vec<u32>) {
    s.feed(b.map(|x|p.find_by_byte_unchecked(x)).unwrap_or(TokenId::MAX));
    out.extend(s.map(|n|n.token_id.inner()));
}
fn timed(p:&IncBpeTokenizer,b:&[u8], lim:usize, tail:Option<&[u32]>)->Vec<u32>{
    let mut s=p.eager();let mut out=Vec::new();
    for &x in &b[..lim]{push(&mut s,p,Some(x),&mut out);}
    if let Some(t)=tail{out.extend_from_slice(t);}else{push(&mut s,p,None,&mut out);}
    out
}
fn hex(s:&str)->Vec<u8>{s.as_bytes().chunks_exact(2).map(|a|u8::from_str_radix(std::str::from_utf8(a).unwrap(),16).unwrap()).collect()}
fn ids(s:&str)->Vec<u32>{s.split(',').map(|x|x.parse().unwrap()).collect()}

fn replay(p:&IncBpeTokenizer, path:&Path){
    for line in std::fs::read_to_string(path).unwrap().lines(){
        let f=line.split('\t').collect::<Vec<_>>();assert_eq!(f.len(),10);
        let (a,b,k)=(hex(f[4]),hex(f[5]),f[6].parse::<usize>().unwrap());
        let (ap,bp)=(a.len()-k,b.len()-k);
        assert_eq!(&a[ap..],&b[bp..]);
        let (mut s,mut t)=(p.eager(),p.eager());let(mut x,mut y)=(Vec::new(),Vec::new());
        for &v in &a[..ap]{push(&mut s,p,Some(v),&mut x);}
        for &v in &b[..bp]{push(&mut t,p,Some(v),&mut y);}
        let mut first=None; let mut actual=0; let mut xc=vec![x.len()]; let mut yc=vec![y.len()];
        for i in 0..=k{
            if first.is_none()&&s.research_same_drained_state(&t){first=Some(i);}
            if i==k {push(&mut s,p,None,&mut x);push(&mut t,p,None,&mut y);}
            else {push(&mut s,p,Some(a[ap+i]),&mut x);push(&mut t,p,Some(b[bp+i]),&mut y);}
            if x[xc[i]..]!=y[yc[i]..] {actual=i+1;}
            xc.push(x.len());yc.push(y.len());
        }
        assert_eq!(x,ids(f[8]));assert_eq!(y,ids(f[9]));
        let mut raw=vec![false;b.len()];let mut calls=0;let mut raw_bytes=0;
        if f[7]!="-" {for r in f[7].split(';'){let (l,r)=r.split_once(':').unwrap();
          let (l,r)=(l.parse::<usize>().unwrap(),r.parse::<usize>().unwrap());
          raw[l..r].fill(true);calls+=1;raw_bytes+=r-l;
        }}
        let cutoff=first.map(|i|bp+i);
        let overlap=cutoff.map(|j|raw[j..].iter().filter(|&&x|x).count()).unwrap_or(0);
        let (mut tailids,mut full_ns,mut copy_ns)=(0,0,0);
        if let Some(j)=first{
            assert!(actual<=j);
            for i in j..=k { assert_eq!(x[xc[i]..xc[i+1]],y[yc[i]..yc[i+1]]); }
            let tail=&x[xc[j]..];tailids=tail.len();
            assert_eq!(timed(p,&b,bp+j,Some(tail)),y);
            if j<k && std::env::var_os("EAGER_TIME").is_some(){
                let reps=(20_000/b.len()).clamp(10,150);
                let mut times=[[0u128;7];2];
                for r in 0..7 {for m in [r%2,1-r%2] {
                    let now=Instant::now();
                    for _ in 0..reps {black_box(if m==0 {timed(p,black_box(&b),b.len(),None)}
                      else {timed(p,black_box(&b),bp+j,Some(black_box(tail)))});}
                    times[m][r]=now.elapsed().as_nanos()/reps as u128;
                }}
                times[0].sort();times[1].sort();full_ns=times[0][3];copy_ns=times[1][3];
            }
        }
        println!("{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{},{}",
          f[0],f[1],f[2],f[3],a.len(),b.len(),k,first.map_or(-1,|x|x as isize),actual,
          xc[0],yc[0],first.map_or(0,|i|xc[i]),first.map_or(0,|i|yc[i]),
          tailids,overlap,calls,raw_bytes,full_ns,copy_ns);
    }
}
