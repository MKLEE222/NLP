"""Install a correctness-only branch in the final generated harness, before cargo build."""
from pathlib import Path
import sys

work = Path(sys.argv[1])
docs = work / "rule_cases"
docs.mkdir()
cases = {"minimal": "a猫亚洲AVx"}
left, right = "a猫", "亚洲AVx"


def padded(before, after, cut, total):
    prefix = "0" * (cut - len(before.encode())) + before
    assert len(prefix.encode()) == cut
    text = prefix + after
    assert len(text.encode()) <= total
    return text + "0" * (total - len(text.encode()))


cases["scheduled"] = padded(left, right, 2048, 32768)
for size in (4095, 4096, 4097, 32768):
    for offset in (-3, -1, 0, 1, 3):
        cases[f"pad_{size}_{offset}"] = padded(left, right, 2048 + offset, size)

for i, (before, after) in enumerate([
    ("a猫", "亞洲AVx"), ("A猫", "亚洲AVx"), ("a猫", "亚洲AVX"),
    ("e\u0301猫", "亚洲AVx"), ("a猫", "\u0301亚洲AVx"),
    ("日本語猫", "アジアAVx"), ("العربية猫", "亚洲AVx"),
    ("👩\u200d💻a猫", "亚洲AVx"), ("a猫", "'s亚洲AVx"),
    ("a猫", "\r\n亚洲AVx"), ("a猫", "123亚洲AVx"),
    ("a猫", "\0亚洲AVx"), ("a猫", "\u200d亚洲AVx"),
    ("a猫", "亚洲AVx<|endoftext|>"),
]):
    cases[f"mixed_{i}"] = padded(before, after, 2048, 32768)
    cases[f"dense_{i}"] = ("漢字かな交替" * 12 + before + after + "。") * 24

assert len(cases) == len(set(cases.values())) + 1  # scheduled also in offset grid
del cases["pad_32768_0"]
assert len(cases) == len(set(cases.values())) == 49
for name, text in cases.items():
    (docs / name).write_bytes(text.encode())

path = work / "probe/src/operators.inc.rs"
source = path.read_text()
anchor = "let gold = c.encode_ordinary(&text);"
assert source.count(anchor) == 1
check = r'''
            if suite == "rule_b" {
                let target = arm_names.iter().position(|&a| a == "density_root3").unwrap();
                assert_eq!(target, 23);
                let got = run_arm(&clean, target, &c, &g, &inc, &ak, &fe, &vocab_data, &text);
                if got != gold {
                    let first = got.iter().zip(&gold).position(|(a,b)| a != b)
                        .unwrap_or(got.len().min(gold.len()));
                    panic!("{vocab} {name} id {first}: {:?} vs {:?}, lengths {} vs {}",
                           got.get(first), gold.get(first), got.len(), gold.len());
                }
                if vocab == "o200k_base" && (name == "minimal" || name == "scheduled") {
                    let cut = if name == "minimal" { 4 } else { 2048 };
                    let mut split = c.encode_ordinary(&text[..cut]);
                    split.extend(c.encode_ordinary(&text[cut..]));
                    assert!(split != gold, "negative control did not reproduce: {name}");
                    if name == "minimal" {
                        assert_eq!(gold, [64,48091,6199,5345,87]);
                        assert_eq!(split, [64,48091,193819,87]);
                    }
                    println!("RULE_NEGATIVE,{vocab},{name},{cut},{},{}", gold.len(), split.len());
                }
                println!("RULE_PASS,{vocab},{name},{},{},{}", text.len(), got.len(), dense_triples(&text));
                continue;
            }
'''
path.write_text(source.replace(anchor, anchor + check))
