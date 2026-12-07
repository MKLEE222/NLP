#define main disabled_probe_main
#include "packed.cc"
#undef main
struct Bridge {
    Dict dict;
    std::vector<U> result;
    Bridge(std::ifstream& f):dict(f){}
};
extern "C" void* cut_create(const char* path){
    std::ifstream f(path,std::ios::binary);
    if(!f)return nullptr;
    auto b=std::make_unique<Bridge>(f);
    if(b->dict.right.ns.size()>TERM)return nullptr;
    return b.release();
}
extern "C" void cut_destroy(void* ptr){delete static_cast<Bridge*>(ptr);}
extern "C" const U* cut_tokens(void* ptr,const uint8_t* bytes,size_t n,size_t* count){
    auto& b=*static_cast<Bridge*>(ptr);
    b.result.clear();
    Stats s;
    Solver<std::vector<PackedE>> impl(b.dict,Bytes(reinterpret_cast<const char*>(bytes),n),true,s);
    impl.encode(b.result);
    *count=b.result.size();
    return b.result.data();
}
