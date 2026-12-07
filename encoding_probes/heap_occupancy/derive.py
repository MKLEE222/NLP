"""Build a focused experiment from the frozen native competition source.

Modes 0/1 keep the ordinary heap without/with the cold mask; 2/3 keep the
same mask and heap order, but permit one/two entries before a vector spill.
"""
from pathlib import Path
import sys

base=Path(__file__).resolve().parent.parent/"native_competition"/"probe.cc"
s=base.read_text()
def change(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)
change("#include <limits>","#include <limits>\n#include <new>\n#include <type_traits>\n#include <ctime>")
change("struct State { Key death=INF;std::vector<E> q;size_t cursor=0;bool opened=false; };",r"""// Keep the same storage order before/after migration. Keep vector storage
// after the first spill, even when the frontier subsequently empties.
template<unsigned K> class InlineQueue {
    static_assert(K==1 || K==2);
    struct Slots { E entries[K]; };
    union Storage {
        Slots local;
        std::vector<E> vec;
        Storage() { ::new (static_cast<void*>(&local)) Slots; }
        ~Storage() {}
    } data;
    int n=0; // -1: vector active
public:
    InlineQueue()=default;
    InlineQueue(const InlineQueue&)=delete;
    InlineQueue& operator=(const InlineQueue&)=delete;
    ~InlineQueue() {if(n<0)data.vec.~vector();}
    size_t size() const {return n<0?data.vec.size():size_t(n);}
    size_t capacity() const {return n<0?data.vec.capacity():K;}
    bool empty() const {return size()==0;}
    E* begin() {return n<0?data.vec.data():data.local.entries;}
    E* end() {return begin()+size();}
    E& operator[](size_t j) {return begin()[j];}
    E& back() {return begin()[size()-1];}
    void pop_back() {if(n<0)data.vec.pop_back();else --n;}
    bool dynamic() const {return n<0;}
    void push_back(E e) {
        if(n<0){data.vec.push_back(e);return;}
        if(n<int(K)){data.local.entries[n++]=e;return;}
        std::vector<E> next;
        next.reserve(2*K);
        next.insert(next.end(),data.local.entries,data.local.entries+K);
        next.push_back(e);
        ::new (static_cast<void*>(&data.vec)) std::vector<E>(std::move(next));
        n=-1;
    }
};
template<class Q> struct State {
    Key death=INF;
    Q q;
    // The ordinary control retains the layout of the original State.
    [[no_unique_address]] std::conditional_t<std::is_same_v<Q,std::vector<E>>,size_t,struct Empty> unused;
    bool opened=false;
#ifdef COUNT
    unsigned peak=0;
#endif
};
""".replace("template<class Q> struct State {","struct Empty {};\ntemplate<class Q> struct State {").replace("size_t,struct Empty>","size_t,Empty>"))
change("lookup=0,saved_empty=0;","""lookup=0,saved_empty=0;
    uint64_t visits=0,allocations=0,alloc_bytes=0,states=0,spent_open=0,spilled=0;
    uint64_t peak_entries=0,event_digest=0;
    std::array<uint64_t,10> peak{};""")
change("<<','<<completed<<','<<positive<<','<<outer<<','<<lookup<<','<<saved_empty;","""<<','<<completed<<','<<positive<<','<<outer<<','<<lookup<<','<<saved_empty
          <<','<<visits<<','<<allocations<<','<<alloc_bytes<<','<<states<<','<<spent_open<<','<<spilled
          <<','<<peak_entries<<','<<event_digest;
        for(auto n:peak)std::cout<<','<<n;""")
# Drop the previously rejected posting/single-competitor dictionaries from all
# arms. Keep the cold mask derived from trie minimum ranks unchanged.
start=s.index("    std::unordered_map<U,std::vector<U>> posting;")
end=s.index("    size_t rules=0;",start)
s=s[:start]+"    std::vector<Mask> masks;\n"+s[end:]
s=s.replace("            posting[(lr<<8)|uint8_t(v[0])].push_back(r);\n","")
s=s.replace("        suffix_offsets.push_back(0);solo_offsets.push_back(0);\n","")
start=s.index("            std::array<U,256> single;")
end=s.index("            assert(classes.size()",start)
s=s[:start]+"""            U node=0;
            for(auto it=w.text.rbegin();it!=w.text.rend();++it){
                node=left.step(node,uint8_t(*it));if(node==NIL)break;
                U l=left.ns[node].term;if(l==NIL)continue;
                for(auto [c,ch]:right.ns[words[l].right].edges)
                    if(right.ns[ch].lo<r)m[c>>6]|=uint64_t(1)<<(c&63);
            }
"""+s[end:]
change("""struct Solver {
    const Dict& d;Bytes x;std::vector<State> state;int arm;Stats& stats;
    Solver(const Dict& dict,Bytes word,int mode,Stats& s)
      :d(dict),x(word),state(word.size()+1),arm(mode),stats(s) {}
    void push(State& s,E e){
        s.q.push_back(e);std::push_heap(s.q.begin(),s.q.end(),Later{});
    }""","""template<class Q> struct Solver {
    const Dict& d;Bytes x;std::vector<State<Q>> state;bool mask;Stats& stats;
    Solver(const Dict& dict,Bytes word,bool use_mask,Stats& s)
      :d(dict),x(word),state(word.size()+1),mask(use_mask),stats(s) {}
    ~Solver() {
#ifdef COUNT
        stats.states+=state.size();
        for(const auto& s:state)if(s.opened){
            ++stats.peak[std::min(s.peak,9u)];
            stats.peak_entries+=s.peak;
            if(s.death==INF)++stats.spent_open;
            if constexpr (!std::is_same_v<Q,std::vector<E>>)
                if(s.q.dynamic())++stats.spilled;
        }
#endif
    }
    void push(State<Q>& s,E e){
#ifdef COUNT
        auto cap=s.q.capacity();
#endif
        s.q.push_back(e);
#ifdef COUNT
        if(s.q.capacity()!=cap){
            ++stats.allocations;
            stats.alloc_bytes+=s.q.capacity()*sizeof(E);
        }
        s.peak=std::max(s.peak,unsigned(s.q.size()));
#endif
        std::push_heap(s.q.begin(),s.q.end(),Later{});
    }""")
s=s.replace("        State& s=state[b];","        auto& s=state[b];")
start=s.index("            if(arm!=3)")
end=s.index("        while(!s.q.empty()",start)
s=s[:start]+"""            push(s,{key(d.right.ns[root].lo,start),root,b,false});
        }
    }
    bool candidate(U b,Key limit,E& found){
        auto& s=state[b];
        if(!s.opened)open(b);
"""+s[end:]
change("        WORK(tested);", """        WORK(tested);
#ifdef COUNT
        stats.event_digest=(stats.event_digest^e.k^uint64_t(e.at))*1099511628211ull;
#endif""")
s=s.replace("        if(b==0||b==x.size())return false;","        WORK(visits);\n        if(b==0||b==x.size())return false;")
start=s.index("    // -1 means budget exhausted")
end=s.index("    bool early",start)
s=s[:start]+s[end:]
s=s.replace("(arm==1||arm==2||arm==4)","mask")
s=s.replace("            if(arm==2){int q=local(rank,b);if(q>=0)return q!=0;}\n","")
s=s.replace("            if(arm==4){int q=solo(rank,b);if(q>=0)return q!=0;}\n","")
change("    Solver sub(d,x,arm,stats);sub.encode(ids);","""    switch(arm){
       case 0:case 1:{Solver<std::vector<E>> sub(d,x,arm==1,stats);sub.encode(ids);break;}
       case 2:{Solver<InlineQueue<1>> sub(d,x,true,stats);sub.encode(ids);break;}
       case 3:{Solver<InlineQueue<2>> sub(d,x,true,stats);sub.encode(ids);break;}
       default:std::abort();
    }""")
start=s.index("    size_t postings=0;")
end=s.index("    std::vector<Group> gs;",start)
s=s[:start]+"""    std::cerr<<"bytes_per_entry="<<sizeof(E)<<" state_bytes_vector="<<sizeof(State<std::vector<E>>)
             <<" state_bytes_inline1="<<sizeof(State<InlineQueue<1>>)
             <<" state_bytes_inline2="<<sizeof(State<InlineQueue<2>>)<<"\\n";
"""+s[end:]
s=s.replace("arm<5","arm<4").replace("std::array<int,5> arms{0,1,2,3,4};","std::array<int,4> arms{0,1,2,3};")
s=s.replace("j<7","j<9")
change("                auto a=std::chrono::steady_clock::now();", """                timespec cpu0{},cpu1{};
                if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&cpu0))std::abort();
                auto a=std::chrono::steady_clock::now();""")
change("                auto b=std::chrono::steady_clock::now();", """                auto b=std::chrono::steady_clock::now();
                if(clock_gettime(CLOCK_THREAD_CPUTIME_ID,&cpu1))std::abort();
                double cpu_ns=((cpu1.tv_sec-cpu0.tv_sec)*1e9+cpu1.tv_nsec-cpu0.tv_nsec)
                    /(size_t(reps)*g.ps.size());""")
change("<<ns<<','<<ck<<", "<<ns<<','<<ck<<','<<cpu_ns<<")
Path(sys.argv[1]).write_text(s)
