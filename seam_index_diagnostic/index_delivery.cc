// Oracle-specified splice: same full ID and byte-cut arrays for index arms.
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <limits>
#include <numeric>
#include <random>
#include <string>
#include <vector>
using U=uint32_t;
using Vec=std::vector<U>;
using Clock=std::chrono::steady_clock;
struct Query {
    U vocab,p,s;
    Vec old_ids,new_ids,old_cuts,new_cuts,mid_ids,mid_cuts;
    int64_t delta=0;
};
struct Output { Vec ids,cuts; };
template<class T> static void read(std::ifstream& f,T* out,size_t n=1) {
    if (n && !f.read(reinterpret_cast<char*>(out),n*sizeof(T))) std::abort();
}
static auto load(const char* path,const char* path_lengths) {
    std::ifstream f(path,std::ios::binary), lens(path_lengths,std::ios::binary);
    std::array<std::vector<uint8_t>,2> lengths;
    for(auto& a:lengths) {
        U n; read(lens,&n); a.resize(n); read(lens,a.data(),a.size());
    }
    const auto cuts=[&](const Vec& ids,U v) {
        Vec c;
        c.reserve(ids.size());
        U byte=0;
        for(U id:ids) {
            const auto step=lengths.at(v).at(id);
            assert(step>0&&byte<=std::numeric_limits<U>::max()-step);
            byte+=step; c.push_back(byte);
        }
        return c;
    };
    U n; read(f,&n); assert(n==1024); std::vector<Query> queries;
    for(U i=0;i<n;i++) {
        std::array<U,6> a; read(f,a.data(),a.size());
        auto [v,trace,u,z,p,s]=a;
        Query q{v,p,s,Vec(u),Vec(z),{},{},{},{}};
        read(f,q.old_ids.data(),u); read(f,q.new_ids.data(),z);
        assert(p+s<=std::min(u,z));
        q.old_cuts=cuts(q.old_ids,v); q.new_cuts=cuts(q.new_ids,v);
        q.delta=int64_t(q.new_cuts.empty()?0:q.new_cuts.back())-
                         int64_t(q.old_cuts.empty()?0:q.old_cuts.back());
        q.mid_ids.assign(q.new_ids.begin()+p,q.new_ids.end()-s);
        q.mid_cuts.assign(q.new_cuts.begin()+p,q.new_cuts.end()-s);
        queries.push_back(std::move(q));
    }
    assert(f.peek()==EOF&&lens.peek()==EOF); return queries;
}
static void insert(Vec& out,Vec::const_iterator a,Vec::const_iterator b) {
    out.insert(out.end(),a,b);
}
__attribute__((noinline)) static Output emit(const Query& q,int mode) {
    Output o;
    o.ids.reserve(q.new_ids.size());
    insert(o.ids,q.old_ids.begin(),q.old_ids.begin()+q.p);
    insert(o.ids,q.mid_ids.begin(),q.mid_ids.end());
    insert(o.ids,q.old_ids.end()-q.s,q.old_ids.end());
    if(mode==0) return o; // diagnostic only: no index output
    auto& c=o.cuts;
    c.reserve(q.new_cuts.size());
    insert(c,q.old_cuts.begin(),q.old_cuts.begin()+q.p);
    insert(c,q.mid_cuts.begin(),q.mid_cuts.end());
    // Unsigned shift wraps for deletion; each true coordinate was checked
    // slot by slot against the oracle and is in [0, UINT32_MAX].
    const U d=static_cast<U>(q.delta);
    auto begin=q.old_cuts.end()-q.s;
    if(mode==1) {
        for(auto i=begin;i!=q.old_cuts.end();++i) c.push_back(*i+d);
    } else {
        auto pivot=c.size();
        insert(c,begin,q.old_cuts.end());
        std::transform(c.begin()+pivot,c.end(),c.begin()+pivot,[d](U v){return v+d;});
    }
    return o;
}
int main(int argc,char** argv) {
    assert(argc==4); auto qs=load(argv[1],argv[2]);
    std::mt19937 rng(std::stoul(argv[3]));
    for(const auto& q:qs) for(int m=0;m<3;m++) {
        auto out=emit(q,m);
        assert(out.ids==q.new_ids);
        if(m) assert(out.cuts==q.new_cuts);
    }
    for(int r=0;r<9;r++) {
        std::array<int,3> arms{0,1,2}; std::shuffle(arms.begin(),arms.end(),rng);
        for(U v=0;v<2;v++) {
            std::vector<const Query*> items;
            for(const auto& q:qs) if(q.vocab==v) items.push_back(&q);
            std::shuffle(items.begin(),items.end(),rng);
            for(int m:arms) {
                std::array<Output,16> last; uint64_t ck_ids=0,ck_cuts=0;
                auto a=Clock::now();
                for(size_t k=0;k<20;k++) for(size_t j=0;j<items.size();j++) {
                    auto& o=last[j%last.size()]; o=emit(*items[j],m);
                    if(o.ids.empty()) continue;
                    auto ix=(j+k)%o.ids.size();
                    ck_ids+=o.ids[ix]; if(m) ck_cuts+=o.cuts[ix];
                }
                auto b=Clock::now();
                double ns=std::chrono::duration<double,std::nano>(b-a).count()/(20*items.size());
                std::cout<<v<<","<<r<<","<<m<<","<<ns<<","<<ck_ids<<","<<ck_cuts<<"\n";
            }
        }
    }
}
