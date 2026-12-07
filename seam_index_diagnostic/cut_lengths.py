"""Write tokenizer ID byte lengths for the two ordinary BPE vocabularies."""
import struct
import sys
import tiktoken

with open(sys.argv[1], "wb") as out:
    for name in ("cl100k_base", "o200k_base"):
        enc = tiktoken.get_encoding(name)
        byte_lengths = [0] * enc.n_vocab
        for val in enc.token_byte_values():
            byte_lengths[enc.encode_single_token(val)] = len(val)
        out.write(struct.pack("<I", len(byte_lengths)))
        out.write(bytes(byte_lengths))
