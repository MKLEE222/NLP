// Same-contract delivery controls. All BPE and oracle construction are untimed.
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <random>
#include <string>
#include <vector>
using ID=uint32_t;
using Vec=std::vector<ID>;
using Clock=std::chrono::steady_clock;
struct Query { ID vocab,p,s; Vec old,gold,middle; };
static void read(std::ifstream& f,void* out,size_t bytes) {
    if (bytes && !f.read(static_cast<char*>(out),bytes)) std::abort();
}
static auto load(const char* path) {
    std::ifstream f(path,std::ios::binary); ID n; read(f,&n,4);
    assert(n==1024); std::vector<Query> out;
    for(ID i=0;i<n;i++) {
        std::array<ID,6> a;read(f,a.data(),sizeof(a));
        auto [v,trace,u,z,p,s]=a;
        Query q{v,p,s,Vec(u),Vec(z),{}};
        read(f,q.old.data(),size_t(u)*4);read(f,q.gold.data(),size_t(z)*4);
        assert(p+s<=std::min(u,z));q.middle.assign(q.gold.begin()+p,q.gold.end()-s);
        out.push_back(std::move(q));
    }
    assert(f.peek()==EOF);return out;
}
__attribute__((noinline)) static Vec deliver(const Query& q,int mode) {
    if(mode==0) return Vec(q.gold.begin(),q.gold.end());
    size_t p=q.p,s=q.s;
    // This arm is answer-informed per edit too: it pays a full ID equality
    // scan, not regex discovery or Berglund--van der Merwe expansion.
    if(mode==3) {
        p=s=0;const auto n=std::min(q.old.size(),q.gold.size());
        while(p<n&&q.old[p]==q.gold[p])++p;
        while(s<n-p&&q.old[q.old.size()-1-s]==q.gold[q.gold.size()-1-s])++s;
    }
    auto a=(mode==3)?q.gold.begin()+p:q.middle.begin();
    auto b=(mode==3)?q.gold.end()-s:q.middle.end();
    if(mode==2) {
        Vec out(q.gold.size());auto pos=out.begin();
        pos=std::copy_n(q.old.begin(),p,pos);
        pos=std::copy(a,b,pos);
        std::copy(q.old.end()-s,q.old.end(),pos);return out;
    }
    Vec out;out.reserve(q.gold.size());
    out.insert(out.end(),q.old.begin(),q.old.begin()+p);
    out.insert(out.end(),a,b);
    out.insert(out.end(),q.old.end()-s,q.old.end());
    return out;
}
int main(int argc,char**argv) {
    assert(argc==3);auto qs=load(argv[1]);
    std::mt19937 rng(std::stoul(argv[2]));
    for(const auto& q:qs)for(int m=0;m<4;m++)assert(deliver(q,m)==q.gold);
    for(int round=0;round<9;round++) {
        std::vector<int> arms{0,1,2,3};std::shuffle(arms.begin(),arms.end(),rng);
        for(int v=0;v<2;v++) {
            std::vector<const Query*> inputs;
            for(const auto& q:qs)if(q.vocab==unsigned(v))inputs.push_back(&q);
            std::shuffle(inputs.begin(),inputs.end(),rng);
            for(int m:arms) {
                std::array<Vec,16> ring;uint64_t sum=0;
                auto a=Clock::now();
                for(size_t rep=0;rep<24;rep++)for(size_t i=0;i<inputs.size();i++) {
                    auto& d=ring[i%16];d=deliver(*inputs[i],m);
                    sum+=d.empty()?0:d[(i+rep)%d.size()];
                }
                auto b=Clock::now();
                std::cout<<v<<","<<round<<","<<m<<","
                         <<std::chrono::duration<double,std::nano>(b-a).count()/(24*inputs.size())
                         <<","<<sum<<"\n";
            }
        }
    }
}
