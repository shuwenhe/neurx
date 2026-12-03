"""Compare incremental native conversation framing with the checkpoint template."""
import os
from pathlib import Path
import subprocess
import unittest

from transformers import AutoTokenizer


class ConversationTemplateTest(unittest.TestCase):
    def test_incremental_tokens_match_preserved_thinking_template(self):
        model = Path(os.environ.get("QWEN36_MODEL", "/app/shuwen/model/Qwen3.6-35B-A3B"))
        probe = os.environ["QWEN36_CONVERSATION_TOKEN_PROBE"]
        native = [int(x) for x in subprocess.check_output([probe, str(model)], text=True).splitlines()]
        tokenizer = AutoTokenizer.from_pretrained(str(model), local_files_only=True, trust_remote_code=False)
        messages = [
            {"role": "user", "content": "My name is Alice."},
            {"role": "assistant", "content": "Hello Alice."},
            {"role": "user", "content": "What is my name?"},
        ]
        reference = tokenizer.apply_chat_template(messages, tokenize=True, add_generation_prompt=True,
                                                  enable_thinking=False, preserve_thinking=True)["input_ids"]
        self.assertEqual(native, reference)


if __name__ == "__main__":
    unittest.main()
