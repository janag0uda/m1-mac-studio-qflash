#pragma once
#include "engram.hpp"
#include "model_weights.hpp"
#include <cstdint>
#include <functional>
#include <string>
#include <vector>

namespace qflash {

struct SamplingParams {
    float temperature = 0.0f; // <= 0 -> zero-overhead greedy GPU argmax
    float top_p = 1.0f;
    int top_k = 0;            // <= 0 -> disabled
    uint64_t seed = 0;        // 0 -> non-deterministic random seed
};

struct MTPStats {
    int rounds = 0;
    int total_drafted = 0;
    int total_accepted = 0;
    int total_generated = 0;
    bool hit_eos = false;
    double draft_ms = 0.0;
    double verify_ms = 0.0;
    double rollback_ms = 0.0;
};

struct PrefillResult {
    int32_t first_token = -1;
    int cached_tokens = 0;
    int computed_tokens = 0;
};

class QFlashEngine {
public:
    struct Impl;

    QFlashEngine();
    ~QFlashEngine();

    bool init(const std::string& model_dir,
              const std::string& kernel_dir,
              int max_seq = 16384,
              bool warm_pages = false,
              bool disable_engram = false);

    void reset_state();

    // Forward 1 token at current pos_. If compute_logits=true, returns argmax next token ID.
    int32_t step(int32_t token_id, bool compute_logits = true, float* out_logits = nullptr);

    // Batched prompt prefill (chunks of up to 64 tokens), returning greedy next token
    int32_t prefill(const std::vector<int32_t>& tokens);

    // Batched prompt prefill with automatic exact prefix-state caching across turns.
    // checkpoint_hints: optional ascending token positions (e.g. system+tools end, last turn end)
    // where lightweight recurrent checkpoints (~112 MB) should be saved for future turns.
    PrefillResult prefill_cached(const std::vector<int32_t>& tokens,
                                 const std::vector<int>& checkpoint_hints = {},
                                 const SamplingParams& sampling = {});

    // Generate up to max_new_tokens using lossless MTP speculative decoding (mtp_k = 0 disables MTP)
    // Calls on_token(tok_id) for each newly generated token; returns false from callback to stop early.
    MTPStats generate_mtp(int32_t first_token,
                          int max_new_tokens,
                          int mtp_k,
                          int32_t eos_id,
                          int32_t im_end_id,
                          const std::function<bool(int32_t)>& on_token,
                          const SamplingParams& sampling = {});

    // Detailed GPU per-component timing breakdown for 1 decode step
    void profile_step(int32_t token_id);

    // Single MTP draft step (also exposed for diagnostics)
    int32_t mtp_step(int32_t next_tok_id, int mtp_pos);

    const ModelConfig& config() const;
    uint64_t mapped_weight_bytes() const;
    int current_pos() const;
    uint64_t engram_hits() const;
    uint64_t engram_misses() const;

private:
    Impl* impl_ = nullptr;
};

} // namespace qflash
