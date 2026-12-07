fn main(){
    let p=std::env::var("CARGO_MANIFEST_DIR").unwrap();
    println!("cargo:rustc-link-search=native={p}/cpp");
    println!("cargo:rustc-link-lib=static=cut");
    println!("cargo:rustc-link-lib=dylib=stdc++");
    println!("cargo:rerun-if-changed=cpp/libcut.a");
}
