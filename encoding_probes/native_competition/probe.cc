// Native raw-byte cut solver. Timing excludes tokenization regex and setup.
#include <algorithm>
#include <array>
#include <cassert>
#include <chrono>
#include <cstdint>
#include <cstdlib>
#include <cstring>
#include <fstream>
#include <iostream>
#include <limits>
#include <random>
#include <string>
#include <string_view>
#include <unordered_map>
#include <utility>
#include <vector>
using U=uint32_t;
constexpr U NIL=std::numeric_limits<U>::max();
constexpr uint64_t INF=~uint64_t(0);
using Key=uint64_t;
Key key(U rank,U start) { return (uint64_t(rank)<<32)|start; }
using Bytes=std::string_view;
using Mask=std::array<uint64_t,4>;
struct MaskHash { size_t operator()(Mask m) const {
    uint64_t h=0; for(auto x:m) h=(h^(x+0x9e3779b97f4a7c15ull+(h<<6)+(h>>2)));
    return h;
}};
template<class T> void read(std::ifstream& f,T* out,size_t n=1) {
    if(n && !f.read(reinterpret_cast<char*>(out),n*sizeof(T))) std::abort();
}
U get(std::ifstream& f) { U n;read(f,&n);return n; }
std::string str(std::ifstream& f) {std::string s(get(f),'\0');read(f,s.data(),s.size());return s;}
struct Trie {
    struct Node {std::vector<std::pair<uint8_t,U>> edges;U term=NIL,lo=NIL;};
    std::vector<Node> ns{1};
    U addroot() { ns.emplace_back();return ns.size()-1; }
    U step(U j,uint8_t c) const {
        auto& e=ns[j].edges;
        auto it=std::lower_bound(e.begin(),e.end(),c,[](auto p,uint8_t x){return p.first<x;});
        return it!=e.end()&&it->first==c?it->second:NIL;
    }
    void add(U j,Bytes s,U r) {
        ns[j].lo=std::min(ns[j].lo,r);
        for(uint8_t c:s) {
            U next=NIL;
            for(auto [a,k]:ns[j].edges) if(a==c){next=k;break;}
            if(next==NIL) { next=addroot();ns[j].edges.emplace_back(c,next); }
            j=next;ns[j].lo=std::min(ns[j].lo,r);
        }
        assert(ns[j].term==NIL);ns[j].term=r;
    }
    void finish(){for(auto& n:ns)std::sort(n.edges.begin(),n.edges.end());}
};
struct Word {std::string text;U split=0, right=NIL;uint16_t mask=0;};
struct Dict {
    std::vector<Word> words;
    Trie out,left,right;
    std::unordered_map<Bytes,U> exact;
    std::unordered_map<U,std::vector<U>> posting;
    std::vector<Mask> masks;
    std::vector<U> suffix_offsets,suffix_pool,solo_offsets,solo_pool;
    size_t rules=0;
    Dict(std::ifstream& f) {
        U n=get(f);
        for(U j=0;j<n;++j) {
            U r=get(f),s=get(f);
            if(words.size()<=r)words.resize(r+1);
            auto& w=words[r];w.text=str(f);w.split=s;
            assert(!w.text.empty());
        }
        exact.reserve(n);
        for(U r=0;r<words.size();++r)
            if(!words[r].text.empty()){exact.emplace(words[r].text,r);out.add(0,words[r].text,r);}
        for(U r=0;r<words.size();++r) {
            Bytes w=words[r].text;U k=words[r].split;
            if(!k)continue;
            auto u=w.substr(0,k),v=w.substr(k);
            U lr=exact.at(u);
            if(words[lr].right==NIL){
                words[lr].right=right.addroot();
                std::string rev(u.rbegin(),u.rend());
                left.add(0,rev,lr);
            }
            right.add(words[lr].right,v,r);
            posting[(lr<<8)|uint8_t(v[0])].push_back(r);
            ++rules;
        }
        out.finish();left.finish();right.finish();
        std::unordered_map<Mask,uint16_t,MaskHash> classes;
        suffix_offsets.push_back(0);solo_offsets.push_back(0);
        for(U r=0;r<words.size();++r) {
            auto& w=words[r];Mask m{};
            std::array<U,256> single;single.fill(NIL);
            std::array<bool,256> multiple{};
            U node=0;
            for(auto it=w.text.rbegin();it!=w.text.rend();++it){
                node=left.step(node,uint8_t(*it));if(node==NIL)break;
                U l=left.ns[node].term;if(l==NIL)continue;
                suffix_pool.push_back(l);
                for(auto [c,ch]:right.ns[words[l].right].edges) {
                    if(right.ns[ch].lo>=r)continue;
                    m[c>>6]|=uint64_t(1)<<(c&63);
                    if(multiple[c])continue;
                    auto& row=posting.at((l<<8)|c);
                    if(single[c]!=NIL || (row.size()>1 && row[1]<r))multiple[c]=true;
                    else single[c]=row[0];
                }
            }
            suffix_offsets.push_back(suffix_pool.size());
            for(U c=0;c<256;++c) {
                if(single[c]!=NIL&&!multiple[c]){
                    assert(single[c]<(U(1)<<24));
                    solo_pool.push_back((c<<24)|single[c]);
                }
            }
            solo_offsets.push_back(solo_pool.size());
            assert(classes.size()<65536);
            auto [it,novel]=classes.try_emplace(m,classes.size());
            if(novel)masks.push_back(m);
            w.mask=it->second;
        }
    }
};
struct E {Key k;U val,at;bool terminal;};
struct Later{bool operator()(E a,E b) const {return a.k>b.k;}};
struct State { Key death=INF;std::vector<E> q;size_t cursor=0;bool opened=false; };
struct Stats {
    uint64_t opens=0,left=0,right=0,pops=0,tested=0,guard=0,clears=0,
             row=0,literal=0,budget=0,completed=0,positive=0,outer=0,
             lookup=0,saved_empty=0;
    void emit() const {
        std::cout<<','<<opens<<','<<left<<','<<right<<','<<pops<<','<<tested
          <<','<<guard<<','<<clears<<','<<row<<','<<literal<<','<<budget
          <<','<<completed<<','<<positive<<','<<outer<<','<<lookup<<','<<saved_empty;
    }
};
#ifdef COUNT
#define WORK(name) (++stats.name)
#else
#define WORK(name) ((void)0)
#endif
struct Solver {
    const Dict& d;Bytes x;std::vector<State> state;int arm;Stats& stats;
    Solver(const Dict& dict,Bytes word,int mode,Stats& s)
      :d(dict),x(word),state(word.size()+1),arm(mode),stats(s) {}
    void push(State& s,E e){
        s.q.push_back(e);std::push_heap(s.q.begin(),s.q.end(),Later{});
    }
    U step(const Trie& t,U j,uint8_t c,bool left){
        if(left){WORK(left);}else{WORK(right);}
        return t.step(j,c);
    }
    void open(U b) {
        State& s=state[b];s.opened=true;WORK(opens);
        U p=0;
        for(U start=b;start>0;){
            --start;p=step(d.left,p,uint8_t(x[start]),true);
            if(p==NIL)break;
            U lr=d.left.ns[p].term;if(lr==NIL)continue;
            U root=d.words[lr].right;
            if(arm!=3){push(s,{key(d.right.ns[root].lo,start),root,b,false});continue;}
            U r=root;
            for(U j=b;j<x.size();){
                r=step(d.right,r,uint8_t(x[j]),false);if(r==NIL)break;
                ++j;U rank=d.right.ns[r].term;
                if(rank!=NIL)s.q.push_back({key(rank,start),r,j,true});
            }
        }
        if(arm==3)std::sort(s.q.begin(),s.q.end(),[](E a,E b){return a.k<b.k;});
    }
    bool candidate(U b,Key limit,E& found){
        State& s=state[b];
        if(!s.opened)open(b);
        if(arm==3){
            if(s.cursor==s.q.size()||s.q[s.cursor].k>=limit)return false;
            found=s.q[s.cursor++];return true;
        }
        while(!s.q.empty()&&s.q[0].k<limit){
            std::pop_heap(s.q.begin(),s.q.end(),Later{});
            auto e=s.q.back();s.q.pop_back();WORK(pops);
            if(e.terminal){found=e;return true;}
            auto& n=d.right.ns[e.val];U start=U(e.k);
            if(n.term!=NIL)push(s,{key(n.term,start),e.val,e.at,true});
            if(e.at<x.size()){
                U next=step(d.right,e.val,uint8_t(x[e.at]),false);
                if(next!=NIL)push(s,{key(d.right.ns[next].lo,start),next,e.at+1,false});
            }
        }
        return false;
    }
    bool active(E e){
        WORK(tested);
        return !before(U(e.k),e.k)&&!before(e.at,e.k);
    }
    bool before(U b,Key limit){
        if(b==0||b==x.size())return false;
        auto& s=state[b];
        if(s.death!=INF)return s.death<limit;
        E e;
        while(candidate(b,limit,e)) if(active(e)){s.death=e.k;return true;}
        return false;
    }
    // -1 means budget exhausted: exact legacy query sees unmodified state.
    int local(U rank,U b) {
        std::array<E,8> matches;size_t n=0,seen=0;
        uint8_t c=x[b];
        for(U j=d.suffix_offsets[rank];j<d.suffix_offsets[rank+1];++j){
            U lr=d.suffix_pool[j];WORK(row);
            auto it=d.posting.find((lr<<8)|c);
            if(it==d.posting.end())continue;
            for(U r:it->second){
                if(r>=rank)break;
                if(seen++==matches.size()){WORK(budget);return -1;}
                WORK(literal);
                auto& w=d.words[r];U len=w.text.size()-w.split;
                // First byte already matched by the posting key.
                if(len>x.size()-b || (len>1 && std::memcmp(x.data()+b+1,w.text.data()+w.split+1,len-1)!=0))continue;
                matches[n++]={key(r,b-w.split),0,b+len,true};
            }
        }
        WORK(completed);if(n==0){WORK(saved_empty);return 0;}
        // Unique canonical rank means no equality among the matched events.
        for(size_t i=1;i<n;++i){
            E e=matches[i];size_t j=i;
            while(j&&matches[j-1].k>e.k){matches[j]=matches[j-1];--j;}
            matches[j]=e;
        }
        for(size_t i=0;i<n;++i){
            if(active(matches[i])){WORK(positive);state[b].death=matches[i].k;return 1;}
        }
        return 0;
    }
    int solo(U rank,U b){
        auto start=d.solo_pool.begin()+d.solo_offsets[rank];
        auto end=d.solo_pool.begin()+d.solo_offsets[rank+1];
        uint8_t c=x[b];
        WORK(row);
        auto it=std::lower_bound(start,end,U(c)<<24);
        if(it==end||(*it>>24)!=c)return -1;
        U r=*it&0xffffff;
        auto& w=d.words[r];U len=w.text.size()-w.split;
        WORK(completed);WORK(literal);
        if(len>x.size()-b || (len>1 && std::memcmp(x.data()+b+1,w.text.data()+w.split+1,len-1)!=0)){
            WORK(saved_empty);return 0;
        }
        E e{key(r,b-w.split),0,b+len,true};
        if(!active(e))return 0;
        WORK(positive);state[b].death=e.k;return 1;
    }
    bool early(U a,U b,U rank){
        WORK(outer);
        auto& s=state[b];
        if((arm==1||arm==2||arm==4) && !s.opened && s.death==INF){
            auto& m=d.masks[d.words[rank].mask];uint8_t c=x[b];WORK(guard);
            if(((m[c>>6]>>(c&63))&1)==0){WORK(clears);return false;}
            if(arm==2){int q=local(rank,b);if(q>=0)return q!=0;}
            if(arm==4){int q=solo(rank,b);if(q>=0)return q!=0;}
        }
        return before(b,key(rank,a));
    }
    void encode(std::vector<U>& ids){
        for(U a=0;a<x.size();){
            std::array<std::pair<U,U>,256> cand;
            size_t n=0;U p=0;
            for(U b=a;b<x.size();){
                p=d.out.step(p,uint8_t(x[b]));if(p==NIL)break;
                ++b;
                U r=d.out.ns[p].term;
                if(r!=NIL){assert(n<cand.size());cand[n++]={b,r};}
            }
            bool found=false;
            for(size_t j=n;j>0;){
                auto [b,r]=cand[--j];
                if(b==a+1||b==x.size()||!early(a,b,r)){
                    ids.push_back(r);a=b;found=true;break;
                }
            }
            if(!found)std::abort();
        }
    }
};
__attribute__((noinline)) static void encode(const Dict& d,Bytes x,int arm,std::vector<U>& ids,Stats& stats){
    ids.clear();
    auto it=d.exact.find(x);
    if(it!=d.exact.end()){WORK(lookup);ids.push_back(it->second);return;}
    Solver sub(d,x,arm,stats);sub.encode(ids);
}
struct Piece{std::string x;std::vector<U> ids;};
struct Group{std::string name;std::vector<Piece> ps;};
int main(int argc,char** argv){
    if(argc!=3)return 2;
    std::ifstream f(argv[1],std::ios::binary);Dict d(f);
    size_t postings=0;for(auto& [k,v]:d.posting)postings+=v.size();
    std::cerr<<"words="<<d.words.size()<<" distinct_masks="<<d.masks.size()<<" left_chain_ids="<<d.suffix_pool.size()
             <<" solo_entries="<<d.solo_pool.size()<<" posting_rows="<<d.posting.size()<<" posting_entries="<<postings<<'\n';
    std::vector<Group> gs;
    U group_n=get(f);
    for(U k=0;k<group_n;++k){
        Group g{str(f),{}};g.ps.resize(get(f));
        for(auto& p:g.ps){p.x=str(f);p.ids.resize(get(f));read(f,p.ids.data(),p.ids.size());}
        gs.push_back(std::move(g));
    }
    assert(f.peek()==EOF);
    std::vector<U> ids;auto seed=std::stoul(argv[2]);std::mt19937 rng(seed);
    for(const auto& g:gs){
        for(int arm=0;arm<5;++arm){
            Stats s;
            for(const auto& p:g.ps){encode(d,p.x,arm,ids,s);if(ids!=p.ids){std::cerr<<"ID mismatch "<<g.name<<' '<<arm<<" ["<<p.x<<"]\n";std::abort();}}
#ifdef COUNT
            std::cout<<g.name<<','<<arm<<','<<g.ps.size();s.emit();std::cout<<'\n';
#endif
        }
#ifndef COUNT
        unsigned reps=g.name=="all_regex_pieces"?5:g.name=="nonlookup_identifiers"?50:16;
        for(int j=0;j<7;++j){
            std::array<int,5> arms{0,1,2,3,4};
            std::shuffle(arms.begin(),arms.end(),rng);
            for(int arm:arms){
                uint64_t ck=0;Stats s;
                auto a=std::chrono::steady_clock::now();
                for(unsigned t=0;t<reps;++t)for(size_t i=0;i<g.ps.size();++i){
                    encode(d,g.ps[i].x,arm,ids,s);
                    if(!ids.empty())ck+=ids[(i+t)%ids.size()];
                }
                auto b=std::chrono::steady_clock::now();
                double ns=std::chrono::duration<double,std::nano>(b-a).count()/(size_t(reps)*g.ps.size());
                std::cout<<g.name<<','<<j<<','<<arm<<','<<ns<<','<<ck<<'\n';
            }
        }
#endif
    }
}
