# Tokenizer — NOT TESTED / NOT IMPLEMENTED

No native GGUF GLM tokenizer was added in this increment. Existing `src/runtime/model/bpe_tokenizer` reads tokenizer.json and has not been shown to implement GGUF `glm4` pretokenization, control-token treatment or the stored template. Vocabulary extraction, special-token behavior, Chinese/Unicode round trips and chat-template parity remain outstanding. Prior metadata-only checks do not establish tokenizer correctness.
