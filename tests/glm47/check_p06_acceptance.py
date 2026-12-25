import pathlib
import sys


MODEL = "/app/shuwen/model/GLM-4.7-Flash-GGUF/GLM-4.7-Flash-Q4_K_M.gguf"
PROMPT = "请用中文解释什么是大语言模型，以及 Transformer 的基本工作原理。"
PROMPT_IDS = [
    154822, 154824, 154827, 98964, 98340, 102169, 100774, 104689, 98324,
    100132, 100484, 3837, 99073, 61939, 100694, 99277, 98538, 102142, 1773,
    154828, 154842,
]


def parse(path):
    text = pathlib.Path(path).read_text()
    lines = text.splitlines()
    fields = {}
    output_start = None
    tokenizer_line = None
    for i, line in enumerate(lines):
        if line.startswith(("model=", "prompt=", "system=", "serialized_prompt=",
                            "prompt_ids=", "generated_ids=", "stop=",
                            "tokenizer_ms=", "kv_bytes=")):
            fields[line.split("=", 1)[0]] = line.split("=", 1)[1]
        if line.startswith("output="):
            output_start = i
        if line.startswith("tokenizer_ms="):
            tokenizer_line = i
    if output_start is None or tokenizer_line is None:
        raise AssertionError(f"{path}: incomplete transcript")
    fields["output"] = "\n".join(
        [lines[output_start][len("output="):], *lines[output_start + 1:tokenizer_line]]
    )
    fields["prompt_ids_list"] = list(map(int, fields["prompt_ids"].split(",")))
    fields["generated_ids_list"] = list(map(int, fields["generated_ids"].split(",")))
    return fields


if len(sys.argv) != 5:
    raise SystemExit("usage: check_p06_acceptance.py BASELINE1 BASELINE2 PRIOR_24 OPTIMIZED")

baseline_one, baseline_two, prior, optimized = map(parse, sys.argv[1:])
for run in (baseline_one, baseline_two, optimized):
    assert run["model"] == MODEL
    assert run["prompt"] == PROMPT
    assert run["system"] == ""
    assert run["prompt_ids_list"] == PROMPT_IDS
    assert len(run["generated_ids_list"]) >= 64
    assert run["stop"] == "max_tokens"
    assert run["output"]

for field in ("generated_ids_list", "output", "stop"):
    assert baseline_one[field] == baseline_two[field], field
    assert baseline_one[field] == optimized[field], field

assert baseline_one["generated_ids_list"][:24] == prior["generated_ids_list"][:24]
assert len(prior["generated_ids_list"]) == 24
print("PASS P0.6 complete 64-token transcripts, stopping reasons, repeat determinism and prior 24-token prefix")
