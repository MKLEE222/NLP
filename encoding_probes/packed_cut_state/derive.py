"""Derive a paired 2x2 bench from the frozen heap-occupancy bench."""
from pathlib import Path
import subprocess
import sys

here=Path(__file__).resolve().parent
out=Path(sys.argv[1])
raw=out.with_suffix(".base.cc")
subprocess.run([sys.executable, str(here.parent/"heap_occupancy"/"derive.py"), str(raw)],check=True)
s=raw.read_text()

def change(a,b):
    global s
    assert s.count(a)==1,a
    s=s.replace(a,b)

change("struct E {Key k;U val,at;bool terminal;};\nstruct Later{bool operator()(E a,E b) const {return a.k>b.k;}};",
"""struct E {
    Key k;U val,at;bool terminal;
    bool is_terminal() const{return terminal;}
    U node() const{return val;}
};
constexpr U TERM=U(1)<<31;
struct PackedE {
    Key k;U val_and_term,at;
    PackedE()=default;
    PackedE(Key k,U val,U at,bool terminal)
      :k(k),val_and_term(val|(terminal?TERM:0)),at(at){}
    bool is_terminal() const{return (val_and_term&TERM)!=0;}
    U node() const{return val_and_term&~TERM;}
};
struct Later{
    template<class T> bool operator()(const T& a,const T& b) const {return a.k>b.k;}
};
struct Empty {};
struct OpenedEmpty {};""")

# Start the union lifetime as in the baseline. The opened flag for the
# compact inline variant sits inside its queue's existing 8-byte control area.
a=s.index("template<unsigned K> class InlineQueue")
b=s.index("\nstruct Stats {",a)
q=s[a:s.index("struct Empty {};",a)]
q=q.replace("template<unsigned K> class InlineQueue","template<class Entry,unsigned K> class InlineQueue")
lo=q.index("    struct Slots")
q=q[:lo]+q[lo:].replace(" E "," Entry ").replace("E*","Entry*").replace("E&","Entry&").replace("<E>","<Entry>").replace("push_back(E e)","push_back(Entry e)")
q=q.replace("    int n=0; // -1: vector active","""    int n=0; // -1: vector active
public:
    using value_type=Entry;
    [[no_unique_address]] std::conditional_t<std::is_same_v<Entry,PackedE>,bool,Empty> opened_inside{};
private:
    // Keep the opened byte in the natural alignment padding after n.
    """)
s=s[:a]+q+"""template<class Q> struct State {
    using Entry=typename Q::value_type;
    static constexpr bool vector=std::is_same_v<Q,std::vector<Entry>>;
    static constexpr bool flag_inside=std::is_same_v<Q,InlineQueue<PackedE,2>>;
    Key death=INF;
    Q q;
    [[no_unique_address]] std::conditional_t<vector,size_t,Empty> unused{};
    [[no_unique_address]] std::conditional_t<flag_inside,OpenedEmpty,bool> opened_flag{};
    bool is_opened()const {
        if constexpr(flag_inside)return q.opened_inside;
        else return opened_flag;
    }
    void mark_open() {
        if constexpr(flag_inside)q.opened_inside=true;
        else opened_flag=true;
    }
#ifdef COUNT
    unsigned peak=0;
#endif
};

"""+s[b:]
s=s.replace("template<class Q> struct Solver {","template<class Q> struct Solver {\n    using Entry=typename Q::value_type;")
s=s.replace("s.opened=true","s.mark_open()").replace("s.opened","s.is_opened()")
s=s.replace("std::is_same_v<Q,std::vector<E>>", "std::is_same_v<Q,std::vector<Entry>>")
s=s.replace("void push(State<Q>& s,E e)", "void push(State<Q>& s,Entry e)")
s=s.replace("s.q.capacity()*sizeof(E)", "s.q.capacity()*sizeof(Entry)")
s=s.replace("bool candidate(U b,Key limit,E& found)","bool candidate(U b,Key limit,Entry& found)")
s=s.replace("if(e.terminal)","if(e.is_terminal())").replace("e.val,e.at","e.node(),e.at").replace("ns[e.val]","ns[e.node()]").replace("d.right,e.val,","d.right,e.node(),")
s=s.replace("bool active(E e)", "bool active(Entry e)").replace("        E e;\n        while(candidate","        Entry e;\n        while(candidate")
a=s.index("    switch(arm){")
b=s.index("\nstruct Piece",a)
s=s[:a]+"""    switch(arm){
       case 0:{Solver<std::vector<E>> sub(d,x,true,stats);sub.encode(ids);break;}
       case 1:{Solver<InlineQueue<E,2>> sub(d,x,true,stats);sub.encode(ids);break;}
       case 2:{Solver<std::vector<PackedE>> sub(d,x,true,stats);sub.encode(ids);break;}
       case 3:{Solver<InlineQueue<PackedE,2>> sub(d,x,true,stats);sub.encode(ids);break;}
       default:std::abort();
    }
}"""+s[b:]
a=s.index("    std::cerr<<\"bytes_per_entry=")
b=s.index("    std::vector<Group> gs;",a)
s=s[:a]+"""#ifndef COUNT
    static_assert(sizeof(E)==24 && sizeof(PackedE)==16);
    static_assert(sizeof(State<std::vector<E>>)==48 && sizeof(State<InlineQueue<E,2>>)==72);
    static_assert(sizeof(State<std::vector<PackedE>>)==48 && sizeof(State<InlineQueue<PackedE,2>>)==48);
#endif
    // Reject an over-wide trie before constructing any packed event.
    if(d.right.ns.size()>TERM){std::cerr<<"right trie exceeds 31-bit node IDs\\n";return 2;}
    std::cerr<<"max_node_id="<<d.right.ns.size()-1
             <<" wide_entry="<<sizeof(E)<<" packed_entry="<<sizeof(PackedE)
             <<" wide_vector_state="<<sizeof(State<std::vector<E>>)
             <<" wide_inline_state="<<sizeof(State<InlineQueue<E,2>>)
             <<" packed_vector_state="<<sizeof(State<std::vector<PackedE>>)
             <<" packed_inline_state="<<sizeof(State<InlineQueue<PackedE,2>>)<<"\\n";
"""+s[b:]
# Emit nine randomized rounds per process, with matched checksums on identical inputs.
out.write_text(s)
