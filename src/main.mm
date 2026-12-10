#import "engine.hpp"
#import "http_server.hpp"
#import "tokenizer.hpp"
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <mach-o/dyld.h>
#include <string>
#include <vector>

using Clock = std::chrono::steady_clock;

static std::string executable_dir() {
    uint32_t sz = 0;
    _NSGetExecutablePath(nullptr, &sz);
    std::string buf(sz, '\0');
    if (_NSGetExecutablePath(buf.data(), &sz) == 0) {
        size_t pos = buf.find_last_of('/');
        if (pos != std::string::npos) return buf.substr(0, pos);
    }
    return ".";
}

int main(int argc, char** argv) {
    const char* home_env = std::getenv("HOME");
    std::string home = home_env ? std::string(home_env) : std::string(".");
    std::string exe_dir = executable_dir();

    std::string model_dir = home + "/.mlx-serve/models/yomie4343/Qwen3.8-Flash-Next-Uncensored-MLX-Serve-mixed-4-8bit";
    std::string kernel_dir = exe_dir + "/src";
    std::string showcase_path = exe_dir + "/showcase.html";
    std::string prompt = "Write a concise C++ function to compute the nth Fibonacci number iteratively.";
    std::string host = "127.0.0.1";
    int port = 8080;
    int max_tokens = 128;
    int max_seq = 16384;
    bool max_seq_set = false;
    int mtp_k = 3;
    int bench_runs = 1;
    bool serve = false;
    bool chat = false;
    bool warm = false;
    bool no_engram = false;
    bool do_profile = false;
    bool quiet = false;

    for (int i = 1; i < argc; ++i) {
        std::string a = argv[i];
        if (a == "--model" && i + 1 < argc) model_dir = argv[++i];
        else if (a == "--kernel-dir" && i + 1 < argc) kernel_dir = argv[++i];
        else if (a == "--showcase" && i + 1 < argc) showcase_path = argv[++i];
        else if (a == "--prompt" && i + 1 < argc) prompt = argv[++i];
        else if (a == "--host" && i + 1 < argc) host = argv[++i];
        else if (a == "--port" && i + 1 < argc) port = std::stoi(argv[++i]);
        else if (a == "--max-tokens" && i + 1 < argc) max_tokens = std::stoi(argv[++i]);
        else if (a == "--max-seq" && i + 1 < argc) { max_seq = std::stoi(argv[++i]); max_seq_set = true; }
        else if (a == "--mtp" && i + 1 < argc) mtp_k = std::stoi(argv[++i]);
        else if (a == "--runs" && i + 1 < argc) bench_runs = std::stoi(argv[++i]);
        else if (a == "--serve") serve = true;
        else if (a == "--chat") chat = true;
        else if (a == "--warm") warm = true;
        else if (a == "--no-engram") no_engram = true;
        else if (a == "--profile") do_profile = true;
        else if (a == "--quiet") quiet = true;
    }

    if (serve) {
        qflash::ServerConfig scfg;
        scfg.host = host;
        scfg.port = port;
        scfg.model_dir = model_dir;
        scfg.kernel_dir = kernel_dir;
        scfg.showcase_path = showcase_path;
        scfg.max_seq = max_seq_set ? max_seq : 131072;
        scfg.default_mtp_k = mtp_k;
        scfg.warm = true;
        scfg.no_engram = no_engram;
        qflash::HttpServer server(scfg);
        return server.run();
    }

    auto t0 = Clock::now();
    qflash::QwenTokenizer tok;
    if (!tok.load(model_dir)) {
        fprintf(stderr, "Failed to load tokenizer from %s\n", model_dir.c_str());
        return 1;
    }
    auto t_tok = Clock::now();

    qflash::QFlashEngine engine;
    if (!engine.init(model_dir, kernel_dir, max_seq, warm, no_engram)) {
        fprintf(stderr, "Engine init failed\n");
        return 1;
    }
    auto t_load = Clock::now();

    fprintf(stderr, "[qflash] Tokenizer: %.0f ms | Engine+mmap (%.2f GB zero-copy): %.0f ms | MTP-K=%d\n",
            std::chrono::duration<double, std::milli>(t_tok - t0).count(),
            (double)engine.mapped_weight_bytes() / 1e9,
            std::chrono::duration<double, std::milli>(t_load - t_tok).count(),
            mtp_k);

    std::string full_prompt = prompt;
    if (chat) {
        full_prompt = "<|im_start|>user\n" + prompt + "<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n";
    }
    auto ids = tok.encode(full_prompt);

    for (int run = 0; run < bench_runs; ++run) {
        if (run > 0) engine.reset_state();

        auto tp0 = Clock::now();
        int32_t first_tok = engine.prefill(ids);
        auto tp1 = Clock::now();
        double prefill_s = std::chrono::duration<double>(tp1 - tp0).count();

        if (!quiet && run == bench_runs - 1) {
            printf("%s", tok.decode_token(first_tok).c_str());
            fflush(stdout);
        }

        auto td0 = Clock::now();
        auto ms = engine.generate_mtp(
            first_tok, max_tokens - 1, mtp_k, tok.eos_id, tok.im_end_id,
            [&](int32_t t) -> bool {
                if (!quiet && run == bench_runs - 1) {
                    printf("%s", tok.decode_token(t).c_str());
                    fflush(stdout);
                }
                return true;
            });
        auto td1 = Clock::now();
        double decode_s = std::chrono::duration<double>(td1 - td0).count();

        double prefill_tps = (prefill_s > 0.0) ? (ids.size() / prefill_s) : 0.0;
        double decode_tps  = (ms.total_generated > 0 && decode_s > 0.0) ? (ms.total_generated / decode_s) : 0.0;

        fprintf(stderr, "\n[qflash run %d/%d] Prefill: %zu tok in %.3f s (%.1f tok/s) | Decode: %d tok in %.3f s (%.2f tok/s, %.2f ms/tok)\n",
                run + 1, bench_runs, ids.size(), prefill_s, prefill_tps,
                ms.total_generated, decode_s, decode_tps,
                ms.total_generated > 0 ? (decode_s * 1000.0 / ms.total_generated) : 0.0);
        if (mtp_k > 0 && ms.rounds > 0) {
            fprintf(stderr, "  [MTP K=%d] rounds=%d | accepted=%d/%d (%.1f%%) | avg_tok/round=%.2f | draft=%.1fms verify=%.1fms rollback=%.1fms\n",
                    mtp_k, ms.rounds, ms.total_accepted, ms.total_drafted,
                    ms.total_drafted > 0 ? (100.0 * ms.total_accepted / ms.total_drafted) : 0.0,
                    (double)ms.total_generated / ms.rounds,
                    ms.draft_ms / ms.rounds, ms.verify_ms / ms.rounds, ms.rollback_ms / ms.rounds);
        }
    }

    fprintf(stderr, "[qflash] Engram SSD cache: %llu hits / %llu misses (0 MB RAM table)\n",
            (unsigned long long)engine.engram_hits(), (unsigned long long)engine.engram_misses());
    if (do_profile) {
        engine.profile_step(ids.back());
    }
    return 0;
}
