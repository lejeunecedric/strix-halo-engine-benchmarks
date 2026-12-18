#!/usr/bin/env python3
"""Create an exact 131072-token synthetic Rust coding context with unique numbered notes."""
from pathlib import Path
from tokenizers import Tokenizer
import argparse
import hashlib
import json

ROOT = Path(__file__).resolve().parent
parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('--tokenizer', default='/home/c/qwen4-loom/model-512k/tokenizer.json')
parser.add_argument('--output-dir', type=Path, default=ROOT / 'campaign')
args = parser.parse_args()
WORK = args.output_dir.resolve()
WORK.mkdir(parents=True, exist_ok=True)
TOK = Path(args.tokenizer).expanduser().resolve()
TARGET = 131072

intro = '''You are a senior Rust engineer. Produce production-quality code for the task below.
Do not repeat the supplied examples. Return complete source files, dependency versions, and concise explanations.

=== Reference API (illustrative only) ===
use rsa::{RsaPrivateKey, RsaPublicKey};
use rsa::traits::PublicKeyParts;
use rand::rngs::OsRng;
use std::time::Instant;

fn generate(bits: usize) -> RsaPrivateKey {
    RsaPrivateKey::new(&mut OsRng, bits).expect("key generation failed")
}

// The implementation below is the requested deliverable, not a repeatable template.
'''

task = '''
=== TASK ===
Write a complete Rust 2021 Cargo project that generates RSA key pairs for 1024, 2048,
and 4096 bits. Use the `rsa` crate v0.9 and cryptographically secure OS randomness.
For each key size, run exactly seven independent key-generation rounds. Measure elapsed
wall-clock time with std::time::Instant and print a CSV summary containing key size,
round, elapsed milliseconds, median, arithmetic mean, minimum, and maximum over the
seven samples. Validate that each public modulus has the requested bit length and that
the private key validates. Include complete Cargo.toml, src/main.rs, error handling,
and a short explanation of the Miller-Rabin prime-generation stages used by the crate.
Do not copy the illustrative API above into the final answer.
'''

enc = Tokenizer.from_file(str(TOK))
intro_ids = enc.encode(intro).ids
tail_ids = enc.encode(task).ids
# One long unique block, tokenized once. Trim IDs to the exact available budget.
notes = '\n'.join(
    f'// Engineering review note {i:04d}: validate RSA randomness, modulus size, private key, '
    f'dependency lockfile, seven independent timing samples, and error handling for requirement {i}.'
    for i in range(1, 4001)
)
note_ids = enc.encode(notes).ids
budget = TARGET - len(intro_ids) - len(tail_ids)
assert budget > 0
if len(note_ids) < budget:
    raise RuntimeError(f'Not enough context: {len(note_ids)} < {budget}')
all_ids = intro_ids + note_ids[:budget] + tail_ids
assert len(all_ids) == TARGET
# Decode IDs to text, then verify by an independent text tokenization pass.
prompt = enc.decode(all_ids)
prompt_path = WORK / 'prompt_rsa_128k.txt'
prompt_path.write_text(prompt)
verified_ids = enc.encode(prompt).ids
ids_path = WORK / 'prompt_rsa_128k.ids'
ids_path.write_text(' '.join(map(str, all_ids)))
meta = {
    'target_tokens': TARGET,
    'constructed_tokens': len(all_ids),
    'text_retokenized_tokens': len(verified_ids),
    'characters': len(prompt),
    'sha256': hashlib.sha256(prompt.encode()).hexdigest(),
    'tokenizer': str(TOK),
    'review_notes_in_source': 4000,
    'note': 'Exact-ID synthetic long-context prompt with unique review notes and a final RSA task.',
}
(WORK / 'prompt_metadata.json').write_text(json.dumps(meta, indent=2) + '\n')
print(json.dumps(meta, indent=2))
