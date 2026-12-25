# P0.6 Tokenizer and Chat Template Validation

## Result: PASS for the tested native contract

## Tokenizer

Commands:

```bash
python3 tests/glm47/test_tokenizer.py MODEL /tmp/neurx_glm47_publisher_tokenizer.json
python3 tests/glm47/tokenizer_metadata_reference.py MODEL /tmp/neurx_glm47_publisher_tokenizer.json
python3 tests/glm47/check_generated_decode.py /tmp/neurx_p06_acceptance_optimized.out /tmp/neurx_glm47_publisher_tokenizer.json
```

- PASS: 17 encode/decode fixtures against the independent publisher `tokenizers`
  implementation, including empty input, Chinese, mixed language, controls,
  combining Unicode, tabs/newlines, long input and special tokens.
- PASS: 154,820 publisher vocabulary IDs, 36 added-token strings and 321,649
  ordered merges.
- PASS: seven publisher-added tokens are classified as normal, not controls.
- PASS: 24 unused rows cannot be decoded.
- PASS: all 64 generated IDs decode to the recorded output with special tokens
  skipped.
- PASS: `ignore_merges=true` and byte-level behavior exercised by the publisher
  parity fixtures.

## Chat template

Command:

```bash
python3 tests/glm47/test_chat_template.py /tmp/neurx_glm47_template.jinja
```

- PASS: 14 text-only role/system/user/assistant fixtures.
- PASS: the acceptance prompt serializes to the checkpoint template.
- PASS: 21 acceptance prompt IDs match the independent publisher tokenizer.
- PASS: native output uses the checkpoint template fingerprint
  `d63ad536c3c81880043e22ec7fd08db42b4d8fb7c89c7138bc562bfa25281375`.

## Correctness and invalid-input checks

- PASS: empty tokenizer input.
- PASS: malformed/unused token ID is rejected.
- PASS: invalid model token and invalid context are rejected without advancing the
  session.
- PASS: zero/insufficient KV budget is rejected.
- PASS: generation acceptance checker rejects incomplete or mismatched fields.
- NOT TESTED: arbitrary invalid UTF-8 byte sequences and universal Unicode input.
- NOT TESTED: structured tool declarations, multimodal template paths.

## Status

| Area | Status |
| --- | --- |
| Tokenizer parity | PASS |
| Added-token classification | PASS |
| Unicode/mixed language | PASS |
| Chat-template rendering | PASS |
| Special tokens | PASS |
| Acceptance prompt IDs | PASS |
| Empty input | PASS |
| Malformed model/token ID | PASS |
| Universal malformed UTF-8 | NOT TESTED |
| Tools/multimodal template | NOT TESTED |

