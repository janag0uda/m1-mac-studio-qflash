#pragma once
#include "engine.hpp"
#include "json.hpp"
#include "tokenizer.hpp"
#include <arpa/inet.h>
#include <atomic>
#include <chrono>
#include <csignal>
#include <cstdio>
#include <cstring>
#include <fstream>
#include <mutex>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sstream>
#include <string>
#include <sys/socket.h>
#include <thread>
#include <unistd.h>
#include <vector>

namespace qflash {

static inline std::string json_escape(const std::string& s) {
    std::string out;
    out.reserve(s.size() + 16);
    for (unsigned char c : s) {
        switch (c) {
            case '"':  out += "\\\""; break;
            case '\\': out += "\\\\"; break;
            case '\b': out += "\\b"; break;
            case '\f': out += "\\f"; break;
            case '\n': out += "\\n"; break;
            case '\r': out += "\\r"; break;
            case '\t': out += "\\t"; break;
            default:
                if (c < 0x20) {
                    char buf[8];
                    snprintf(buf, sizeof(buf), "\\u%04x", c);
                    out += buf;
                } else {
                    out.push_back((char)c);
                }
        }
    }
    return out;
}

static inline std::string json_dump(const JsonValue& v) {
    switch (v.type) {
        case JsonValue::Null: return "null";
        case JsonValue::Bool: return v.b ? "true" : "false";
        case JsonValue::Int:  return std::to_string(v.i);
        case JsonValue::Double: {
            char buf[64];
            snprintf(buf, sizeof(buf), "%.15g", v.d);
            return buf;
        }
        case JsonValue::String: return "\"" + json_escape(v.s) + "\"";
        case JsonValue::Array: {
            std::string out = "[";
            for (size_t i = 0; i < v.arr.size(); ++i) {
                if (i > 0) out += ",";
                out += json_dump(v.arr[i]);
            }
            out += "]";
            return out;
        }
        case JsonValue::Object: {
            std::string out = "{";
            bool first = true;
            for (const auto& kv : v.obj) {
                if (!first) out += ",";
                first = false;
                out += "\"" + json_escape(kv.first) + "\":" + json_dump(kv.second);
            }
            out += "}";
            return out;
        }
    }
    return "null";
}

static inline std::string trim_ws(const std::string& s) {
    size_t a = 0, b = s.size();
    while (a < b && (s[a] == ' ' || s[a] == '\t' || s[a] == '\n' || s[a] == '\r')) ++a;
    while (b > a && (s[b - 1] == ' ' || s[b - 1] == '\t' || s[b - 1] == '\n' || s[b - 1] == '\r')) --b;
    return s.substr(a, b - a);
}

static inline std::string trim_newlines(const std::string& s) {
    size_t a = 0, b = s.size();
    if (a < b && s[a] == '\n') ++a;
    if (b > a && s[b - 1] == '\n') --b;
    return s.substr(a, b - a);
}

// Flush only complete valid UTF-8 sequences, keeping trailing incomplete bytes in `pending`
static inline std::string pop_valid_utf8(std::string& pending) {
    size_t n = pending.size();
    if (n == 0) return "";
    size_t valid_end = 0;
    size_t i = 0;
    while (i < n) {
        unsigned char c = (unsigned char)pending[i];
        size_t need = 1;
        if ((c & 0x80) == 0x00) need = 1;
        else if ((c & 0xE0) == 0xC0) need = 2;
        else if ((c & 0xF0) == 0xE0) need = 3;
        else if ((c & 0xF8) == 0xF0) need = 4;
        else { i++; valid_end = i; continue; }
        if (i + need > n) break;
        i += need;
        valid_end = i;
    }
    std::string out = pending.substr(0, valid_end);
    pending.erase(0, valid_end);
    return out;
}

// Compute longest suffix of `s` that is a prefix of `tag` (so streaming never splits a tag!)
static inline size_t partial_tag_suffix(const std::string& s, const std::string& tag) {
    size_t max_len = std::min(s.size(), tag.size() - 1);
    for (size_t len = max_len; len > 0; --len) {
        if (s.compare(s.size() - len, len, tag, 0, len) == 0) return len;
    }
    return 0;
}

struct ParsedToolCall {
    std::string id;
    std::string name;
    std::string arguments_json;
};

// Parse Qwen3.8 XML <tool_call><function=NAME><parameter=K>\nV\n</parameter></function></tool_call>
static inline bool parse_qwen_tool_call(const std::string& block, int call_idx, ParsedToolCall& out) {
    size_t fn_pos = block.find("<function=");
    if (fn_pos == std::string::npos) {
        // Fallback: try raw JSON {"name":..., "arguments":...}
        try {
            JsonValue j = JsonParser::parse(trim_ws(block));
            if (j.is_obj() && j.contains("name") && j["name"].is_str()) {
                out.id = "call_qf_" + std::to_string(call_idx);
                out.name = j["name"].as_str();
                if (j.contains("arguments")) {
                    out.arguments_json = j["arguments"].is_str() ? j["arguments"].as_str() : json_dump(j["arguments"]);
                } else {
                    out.arguments_json = "{}";
                }
                return true;
            }
        } catch (...) {}
        return false;
    }
    size_t fn_gt = block.find('>', fn_pos + 10);
    if (fn_gt == std::string::npos) return false;
    out.name = trim_ws(block.substr(fn_pos + 10, fn_gt - (fn_pos + 10)));
    out.id = "call_qf_" + std::to_string(call_idx);

    std::string args = "{";
    bool first = true;
    size_t cur = fn_gt + 1;
    while (true) {
        size_t p_pos = block.find("<parameter=", cur);
        if (p_pos == std::string::npos) break;
        size_t p_gt = block.find('>', p_pos + 11);
        if (p_gt == std::string::npos) break;
        std::string pname = trim_ws(block.substr(p_pos + 11, p_gt - (p_pos + 11)));
        size_t p_end = block.find("</parameter>", p_gt + 1);
        if (p_end == std::string::npos) p_end = block.find("</function>", p_gt + 1);
        if (p_end == std::string::npos) p_end = block.size();

        std::string raw_val = trim_newlines(block.substr(p_gt + 1, p_end - (p_gt + 1)));
        std::string trimmed = trim_ws(raw_val);

        // Emit valid JSON primitive/object/array directly, otherwise JSON-escaped string
        std::string json_val;
        bool parsed_as_json = false;
        if (!trimmed.empty() &&
            (trimmed == "true" || trimmed == "false" || trimmed == "null" ||
             trimmed[0] == '{' || trimmed[0] == '[' ||
             (trimmed[0] >= '0' && trimmed[0] <= '9') || trimmed[0] == '-')) {
            try {
                JsonValue jv = JsonParser::parse(trimmed);
                // Re-serialize only if the entire trimmed string parsed cleanly
                if (jv.type != JsonValue::String) {
                    json_val = json_dump(jv);
                    parsed_as_json = true;
                }
            } catch (...) {}
        }
        if (!parsed_as_json) {
            json_val = "\"" + json_escape(raw_val) + "\"";
        }

        if (!first) args += ",";
        first = false;
        args += "\"" + json_escape(pname) + "\":" + json_val;
        cur = (p_end < block.size()) ? p_end + 12 : block.size();
    }
    args += "}";
    out.arguments_json = args;
    return !out.name.empty();
}

static inline bool send_all(int fd, const char* data, size_t len) {
    size_t sent = 0;
    while (sent < len) {
        ssize_t r = send(fd, data + sent, len - sent, 0);
        if (r <= 0) return false;
        sent += (size_t)r;
    }
    return true;
}

static inline bool send_str(int fd, const std::string& s) {
    return send_all(fd, s.data(), s.size());
}

struct ServerConfig {
    std::string host = "127.0.0.1";
    int port = 8080;
    std::string model_dir;
    std::string kernel_dir;
    std::string showcase_path = "showcase.html";
    int max_seq = 131072;
    int default_mtp_k = 3;
    bool warm = true;
    bool no_engram = false;
};

class HttpServer {
    ServerConfig cfg_;
    QwenTokenizer tok_;
    QFlashEngine engine_;
    std::mutex infer_mu_;

    std::atomic<int> state_{0}; // 0=loading, 1=warming, 2=ready, -1=error
    std::atomic<bool> busy_{false};
    std::atomic<bool> running_{true};
    std::mutex status_mu_;
    std::string stage_msg_ = "Initializing tokenizer & mapping weights...";
    std::string model_name_ = "Qwen3.8-Flash-Next";
    double load_ms_ = 0.0;
    double warm_ms_ = 0.0;

    double last_prefill_tps_ = 0.0;
    double last_decode_tps_ = 0.0;
    double last_mtp_acc_ = 0.0;
    double last_tok_round_ = 0.0;

    static std::string basename_of(const std::string& p) {
        size_t pos = p.find_last_of('/');
        if (pos == std::string::npos) return p;
        if (pos + 1 == p.size()) {
            size_t pos2 = p.find_last_of('/', pos - 1);
            return (pos2 == std::string::npos) ? p.substr(0, pos) : p.substr(pos2 + 1, pos - pos2 - 1);
        }
        return p.substr(pos + 1);
    }

    static std::string cors_headers() {
        return "Access-Control-Allow-Origin: *\r\n"
               "Access-Control-Allow-Methods: GET, POST, OPTIONS\r\n"
               "Access-Control-Allow-Headers: Content-Type, Authorization\r\n";
    }

    void send_json(int fd, int code, const char* status_text, const std::string& body) {
        std::ostringstream oss;
        oss << "HTTP/1.1 " << code << " " << status_text << "\r\n"
            << cors_headers()
            << "Content-Type: application/json; charset=utf-8\r\n"
            << "Content-Length: " << body.size() << "\r\n"
            << "Connection: close\r\n\r\n"
            << body;
        send_str(fd, oss.str());
    }

    void send_html_file(int fd, const std::string& path) {
        std::ifstream f(path, std::ios::binary);
        if (!f) {
            send_json(fd, 404, "Not Found", "{\"error\":\"showcase.html not found\"}");
            return;
        }
        std::string body((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
        std::ostringstream oss;
        oss << "HTTP/1.1 200 OK\r\n"
            << cors_headers()
            << "Content-Type: text/html; charset=utf-8\r\n"
            << "Content-Length: " << body.size() << "\r\n"
            << "Connection: close\r\n\r\n"
            << body;
        send_str(fd, oss.str());
    }

    void handle_health(int fd) {
        int st = state_.load();
        const char* st_str = (st == 2) ? "ready" : (st == 1 ? "warming" : (st == 0 ? "loading" : "error"));
        std::string stage;
        double p_tps, d_tps, m_acc, t_rd, lms, wms;
        {
            std::lock_guard<std::mutex> lk(status_mu_);
            stage = stage_msg_;
            p_tps = last_prefill_tps_;
            d_tps = last_decode_tps_;
            m_acc = last_mtp_acc_;
            t_rd  = last_tok_round_;
            lms   = load_ms_;
            wms   = warm_ms_;
        }
        double mapped_gb = (st >= 1) ? ((double)engine_.mapped_weight_bytes() / 1e9) : 0.0;
        uint64_t eh = (st >= 1) ? engine_.engram_hits() : 0;
        uint64_t em = (st >= 1) ? engine_.engram_misses() : 0;

        char buf[2048];
        snprintf(buf, sizeof(buf),
                 "{\"status\":\"%s\",\"stage\":\"%s\",\"busy\":%s,\"model\":\"%s\","
                 "\"model_path\":\"%s\",\"mapped_gb\":%.2f,\"max_seq\":%d,\"default_mtp_k\":%d,"
                 "\"load_ms\":%.0f,\"warm_ms\":%.0f,"
                 "\"engram_hits\":%llu,\"engram_misses\":%llu,"
                 "\"last_metrics\":{\"prefill_tok_s\":%.1f,\"decode_tok_s\":%.2f,"
                 "\"mtp_acceptance_pct\":%.1f,\"avg_tok_round\":%.2f}}",
                 st_str, json_escape(stage).c_str(), busy_.load() ? "true" : "false",
                 json_escape(model_name_).c_str(), json_escape(cfg_.model_dir).c_str(),
                 mapped_gb, cfg_.max_seq, cfg_.default_mtp_k, lms, wms,
                 (unsigned long long)eh, (unsigned long long)em,
                 p_tps, d_tps, m_acc, t_rd);
        send_json(fd, 200, "OK", buf);
    }

    void handle_models(int fd) {
        std::string body = "{\"object\":\"list\",\"data\":[{\"id\":\"" + json_escape(model_name_) +
                           "\",\"object\":\"model\",\"owned_by\":\"qflash-m1-ultra\"}]}";
        send_json(fd, 200, "OK", body);
    }

    static std::string extract_content(const JsonValue& m) {
        if (!m.contains("content") || m["content"].is_null()) return "";
        if (m["content"].is_str()) return m["content"].as_str();
        if (m["content"].is_arr()) {
            std::string out;
            for (const auto& part : m["content"].arr) {
                if (part.contains("text") && part["text"].is_str()) out += part["text"].as_str();
            }
            return out;
        }
        return "";
    }

    std::string build_chat_prompt(const JsonValue& req, bool enable_thinking, const std::string& reasoning_effort,
                                  size_t& out_sys_end_len, size_t& out_turn_end_len) {
        out_sys_end_len = 0;
        out_turn_end_len = 0;
        std::string reasoning_inst;
        if (enable_thinking) {
            if (reasoning_effort == "xhigh" || reasoning_effort == "high") {
                reasoning_inst = "Reasoning effort is set to xhigh. Please think carefully through the task, validate key assumptions, consider plausible alternatives, and prioritize correctness, consistency, and clarity in the final answer.";
            } else if (reasoning_effort == "low" || reasoning_effort == "minimal") {
                reasoning_inst = "Reasoning effort is set to low. Keep your thinking brief and focused, moving directly to the conclusion without unnecessary elaboration.";
            }
        }

        bool has_tools = req.contains("tools") && req["tools"].is_arr() && !req["tools"].arr.empty();
        std::vector<JsonValue> msgs;
        if (req.contains("messages") && req["messages"].is_arr()) {
            msgs = req["messages"].arr;
        } else if (req.contains("prompt") && req["prompt"].is_str()) {
            JsonValue um;
            um.type = JsonValue::Object;
            JsonValue r; r.type = JsonValue::String; r.s = "user";
            JsonValue c; c.type = JsonValue::String; c.s = req["prompt"].as_str();
            um.obj["role"] = r; um.obj["content"] = c;
            msgs.push_back(um);
        }

        std::string first_sys;
        size_t start_idx = 0;
        if (!msgs.empty() && msgs[0].contains("role") && msgs[0]["role"].is_str() &&
            (msgs[0]["role"].as_str() == "system" || msgs[0]["role"].as_str() == "developer")) {
            first_sys = trim_ws(extract_content(msgs[0]));
            start_idx = 1;
        }

        std::string prompt;
        if (has_tools) {
            prompt += "<|im_start|>system\n";
            if (!reasoning_inst.empty()) prompt += reasoning_inst + "\n\n";
            prompt += "# Tools\n\nYou have access to the following functions:\n\n<tools>";
            for (const auto& t : req["tools"].arr) {
                prompt += "\n" + json_dump(t);
            }
            prompt += "\n</tools>\n\nIf you choose to call a function ONLY reply in the following format with NO suffix:\n\n"
                      "<tool_call>\n<function=example_function_name>\n<parameter=example_parameter_1>\nvalue_1\n</parameter>\n"
                      "<parameter=example_parameter_2>\nThis is the value for the second parameter\nthat can span\nmultiple lines\n</parameter>\n"
                      "</function>\n</tool_call>\n\n<IMPORTANT>\nReminder:\n"
                      "- Function calls MUST follow the specified format: an inner <function=...></function> block must be nested within <tool_call></tool_call> XML tags\n"
                      "- Required parameters MUST be specified\n"
                      "- You may provide optional reasoning for your function call in natural language BEFORE the function call, but NOT after\n"
                      "- If there is no function call available, answer the question like normal with your current knowledge and do not tell the user about function calls\n"
                      "</IMPORTANT>";
            if (!first_sys.empty()) prompt += "\n\n" + first_sys;
            prompt += "<|im_end|>\n";
        } else if (!first_sys.empty() || !reasoning_inst.empty()) {
            prompt += "<|im_start|>system\n";
            if (!reasoning_inst.empty()) {
                prompt += reasoning_inst;
                if (!first_sys.empty()) prompt += "\n\n";
            }
            prompt += first_sys + "<|im_end|>\n";
        }
        out_sys_end_len = prompt.size();

        for (size_t i = start_idx; i < msgs.size(); ++i) {
            const auto& m = msgs[i];
            std::string role = (m.contains("role") && m["role"].is_str()) ? m["role"].as_str() : "user";
            std::string content = trim_ws(extract_content(m));

            if (role == "system" || role == "developer") {
                prompt += "<|im_start|>user\n" + content + "<|im_end|>\n";
            } else if (role == "user") {
                prompt += "<|im_start|>user\n" + content + "<|im_end|>\n";
            } else if (role == "assistant") {
                std::string rc;
                if (m.contains("reasoning_content") && m["reasoning_content"].is_str()) {
                    rc = trim_ws(m["reasoning_content"].as_str());
                }
                prompt += "<|im_start|>assistant\n<think>\n" + rc + "\n</think>\n\n" + content;

                if (m.contains("tool_calls") && m["tool_calls"].is_arr() && !m["tool_calls"].arr.empty()) {
                    const auto& tcs = m["tool_calls"].arr;
                    for (size_t ti = 0; ti < tcs.size(); ++ti) {
                        const JsonValue& tc = (tcs[ti].contains("function") && tcs[ti]["function"].is_obj()) ? tcs[ti]["function"] : tcs[ti];
                        std::string fname = (tc.contains("name") && tc["name"].is_str()) ? tc["name"].as_str() : "";
                        if (ti == 0) {
                            prompt += content.empty() ? "<tool_call>\n<function=" + fname + ">\n"
                                                      : "\n\n<tool_call>\n<function=" + fname + ">\n";
                        } else {
                            prompt += "\n<tool_call>\n<function=" + fname + ">\n";
                        }
                        if (tc.contains("arguments")) {
                            JsonValue args_obj;
                            if (tc["arguments"].is_str()) {
                                try { args_obj = JsonParser::parse(tc["arguments"].as_str()); } catch (...) {}
                            } else if (tc["arguments"].is_obj()) {
                                args_obj = tc["arguments"];
                            }
                            if (args_obj.is_obj()) {
                                for (const auto& kv : args_obj.obj) {
                                    std::string aval = kv.second.is_str() ? kv.second.as_str() : json_dump(kv.second);
                                    prompt += "<parameter=" + kv.first + ">\n" + aval + "\n</parameter>\n";
                                }
                            }
                        }
                        prompt += "</function>\n</tool_call>";
                    }
                }
                prompt += "<|im_end|>\n";
            } else if (role == "tool") {
                bool prev_is_tool = (i > start_idx && msgs[i - 1].contains("role") && msgs[i - 1]["role"].as_str() == "tool");
                bool next_is_tool = (i + 1 < msgs.size() && msgs[i + 1].contains("role") && msgs[i + 1]["role"].as_str() == "tool");
                if (!prev_is_tool) prompt += "<|im_start|>user";
                prompt += "\n<tool_response>\n" + content + "\n</tool_response>";
                if (!next_is_tool) prompt += "<|im_end|>\n";
            }
        }
        out_turn_end_len = prompt.size();

        prompt += "<|im_start|>assistant\n";
        if (enable_thinking) {
            prompt += "<think>\n";
        } else {
            prompt += "<think>\n\n</think>\n\n";
        }
        return prompt;
    }

    void handle_chat_completions(int fd, const std::string& body) {
        if (state_.load() != 2) {
            send_json(fd, 503, "Service Unavailable",
                      "{\"error\":{\"message\":\"Engine is still loading or warming GPU pages. Check /health.\"}}");
            return;
        }

        JsonValue req;
        try {
            req = JsonParser::parse(body);
        } catch (...) {
            send_json(fd, 400, "Bad Request", "{\"error\":{\"message\":\"Invalid JSON payload\"}}");
            return;
        }

        auto get_bool = [&](const char* k, bool def) -> bool {
            return (req.contains(k) && req[k].type == JsonValue::Bool) ? req[k].b : def;
        };
        auto get_int = [&](const char* k, int def) -> int {
            return (req.contains(k) && (req[k].type == JsonValue::Int || req[k].type == JsonValue::Double))
                   ? (int)req[k].as_int(def) : def;
        };
        auto get_float = [&](const char* k, float def) -> float {
            return (req.contains(k) && (req[k].type == JsonValue::Int || req[k].type == JsonValue::Double))
                   ? (float)req[k].as_double(def) : def;
        };

        bool stream = get_bool("stream", false);
        int max_tokens = get_int("max_tokens", get_int("max_completion_tokens", 2048));
        if (max_tokens < 1) max_tokens = 1;
        if (max_tokens > 16384) max_tokens = 16384;
        int mtp_k = get_int("mtp_k", cfg_.default_mtp_k);
        if (mtp_k < 0) mtp_k = 0;
        if (mtp_k > 4) mtp_k = 4;

        SamplingParams sampling;
        sampling.temperature = get_float("temperature", 0.0f);
        if (sampling.temperature < 0.0f) sampling.temperature = 0.0f;
        sampling.top_p = get_float("top_p", 1.0f);
        if (sampling.top_p <= 0.0f || sampling.top_p > 1.0f) sampling.top_p = 1.0f;
        sampling.top_k = get_int("top_k", 0);
        if (sampling.top_k < 0) sampling.top_k = 0;
        if (req.contains("seed") && (req["seed"].type == JsonValue::Int || req["seed"].type == JsonValue::Double)) {
            sampling.seed = (uint64_t)req["seed"].as_int(0);
        }

        std::string reasoning_effort = "medium";
        if (req.contains("reasoning_effort") && req["reasoning_effort"].is_str()) {
            reasoning_effort = req["reasoning_effort"].as_str();
        }
        bool has_tools = req.contains("tools") && req["tools"].is_arr() && !req["tools"].arr.empty();
        bool enable_thinking = req.contains("enable_thinking")
            ? get_bool("enable_thinking", false)
            : (req.contains("reasoning_effort") || has_tools);

        size_t sys_end_len = 0, turn_end_len = 0;
        std::string full_prompt = build_chat_prompt(req, enable_thinking, reasoning_effort, sys_end_len, turn_end_len);
        auto ids = tok_.encode(full_prompt);
        if (ids.empty()) {
            send_json(fd, 400, "Bad Request", "{\"error\":{\"message\":\"Empty prompt\"}}");
            return;
        }
        if ((int)ids.size() >= cfg_.max_seq - 16) {
            send_json(fd, 400, "Bad Request", "{\"error\":{\"message\":\"Prompt exceeds max_seq (" + std::to_string(cfg_.max_seq) + ")\"}}");
            return;
        }

        std::vector<int> checkpoint_hints;
        if (sys_end_len > 0 && sys_end_len < full_prompt.size()) {
            int cp = (int)tok_.encode(full_prompt.substr(0, sys_end_len)).size();
            if (cp > 0 && cp < (int)ids.size()) checkpoint_hints.push_back(cp);
        }
        if (turn_end_len > sys_end_len && turn_end_len < full_prompt.size()) {
            int cp = (int)tok_.encode(full_prompt.substr(0, turn_end_len)).size();
            if (cp > 0 && cp < (int)ids.size()) checkpoint_hints.push_back(cp);
        }

        std::lock_guard<std::mutex> infer_lock(infer_mu_);
        busy_.store(true);

        using Clock = std::chrono::steady_clock;
        auto req_t0 = Clock::now();
        int64_t created_ts = std::chrono::duration_cast<std::chrono::seconds>(
            std::chrono::system_clock::now().time_since_epoch()).count();
        std::string req_id = "chatcmpl-qf-" + std::to_string(created_ts);

        uint64_t eg_hits_before = engine_.engram_hits();
        uint64_t eg_miss_before = engine_.engram_misses();

        if (stream) {
            std::string hdr = "HTTP/1.1 200 OK\r\n" + cors_headers() +
                              "Content-Type: text/event-stream; charset=utf-8\r\n"
                              "Cache-Control: no-cache\r\n"
                              "Connection: close\r\n\r\n";
            if (!send_str(fd, hdr)) {
                busy_.store(false);
                return;
            }
        }

        auto tp0 = Clock::now();
        PrefillResult pf = engine_.prefill_cached(ids, checkpoint_hints, sampling);
        int32_t first_tok = pf.first_token;
        auto tp1 = Clock::now();
        double prefill_ms = std::chrono::duration<double, std::milli>(tp1 - tp0).count();
        double ttft_ms = std::chrono::duration<double, std::milli>(tp1 - req_t0).count();

        // Streaming state machine: handles <think>...</think> -> reasoning_content
        // and <tool_call>...</tool_call> -> OpenAI tool_calls!
        enum ParseState { IN_THINK, AFTER_THINK_WS, IN_CONTENT, IN_TOOL_CALL };
        ParseState pstate = enable_thinking ? IN_THINK : IN_CONTENT;
        std::string utf8_pending;
        std::string parse_buf;
        std::string tool_buf;

        std::string full_reasoning;
        std::string full_content;
        std::vector<ParsedToolCall> parsed_tools;
        bool client_alive = true;
        int emitted_tokens = 0;

        auto send_delta_field = [&](const char* field, const std::string& delta) -> bool {
            if (delta.empty()) return true;
            if (strcmp(field, "reasoning_content") == 0) full_reasoning += delta;
            else full_content += delta;
            if (!stream) return true;
            std::string ev = "data: {\"id\":\"" + req_id + "\",\"object\":\"chat.completion.chunk\",\"created\":" +
                             std::to_string(created_ts) + ",\"model\":\"" + json_escape(model_name_) +
                             "\",\"choices\":[{\"index\":0,\"delta\":{\"" + std::string(field) + "\":\"" +
                             json_escape(delta) + "\"},\"finish_reason\":null}]}\n\n";
            return send_str(fd, ev);
        };

        auto emit_tool_call = [&](const ParsedToolCall& tc, int idx) -> bool {
            parsed_tools.push_back(tc);
            if (!stream) return true;
            std::string ev = "data: {\"id\":\"" + req_id + "\",\"object\":\"chat.completion.chunk\",\"created\":" +
                             std::to_string(created_ts) + ",\"model\":\"" + json_escape(model_name_) +
                             "\",\"choices\":[{\"index\":0,\"delta\":{\"tool_calls\":[{\"index\":" +
                             std::to_string(idx) + ",\"id\":\"" + json_escape(tc.id) +
                             "\",\"type\":\"function\",\"function\":{\"name\":\"" + json_escape(tc.name) +
                             "\",\"arguments\":\"" + json_escape(tc.arguments_json) +
                             "\"}}]},\"finish_reason\":null}]}\n\n";
            return send_str(fd, ev);
        };

        auto feed_text = [&](const std::string& piece, bool flush_all) -> bool {
            parse_buf += piece;
            static const std::string END_THINK = "</think>";
            static const std::string START_TC  = "<tool_call>";
            static const std::string END_TC    = "</tool_call>";

            while (!parse_buf.empty()) {
                if (pstate == IN_THINK) {
                    size_t pos = parse_buf.find(END_THINK);
                    if (pos != std::string::npos) {
                        if (!send_delta_field("reasoning_content", parse_buf.substr(0, pos))) return false;
                        parse_buf.erase(0, pos + END_THINK.size());
                        pstate = AFTER_THINK_WS;
                        continue;
                    }
                    if (flush_all) {
                        if (!send_delta_field("reasoning_content", parse_buf)) return false;
                        parse_buf.clear();
                        break;
                    }
                    size_t hold = partial_tag_suffix(parse_buf, END_THINK);
                    if (parse_buf.size() > hold) {
                        if (!send_delta_field("reasoning_content", parse_buf.substr(0, parse_buf.size() - hold))) return false;
                        parse_buf.erase(0, parse_buf.size() - hold);
                    }
                    break;
                } else if (pstate == AFTER_THINK_WS) {
                    size_t i = 0;
                    while (i < parse_buf.size() && (parse_buf[i] == '\n' || parse_buf[i] == '\r')) ++i;
                    parse_buf.erase(0, i);
                    if (!parse_buf.empty()) pstate = IN_CONTENT;
                    else break;
                } else if (pstate == IN_CONTENT) {
                    if (has_tools) {
                        size_t pos = parse_buf.find(START_TC);
                        if (pos != std::string::npos) {
                            if (!send_delta_field("content", parse_buf.substr(0, pos))) return false;
                            parse_buf.erase(0, pos + START_TC.size());
                            tool_buf.clear();
                            pstate = IN_TOOL_CALL;
                            continue;
                        }
                        if (flush_all) {
                            if (!send_delta_field("content", parse_buf)) return false;
                            parse_buf.clear();
                            break;
                        }
                        size_t hold = partial_tag_suffix(parse_buf, START_TC);
                        if (parse_buf.size() > hold) {
                            if (!send_delta_field("content", parse_buf.substr(0, parse_buf.size() - hold))) return false;
                            parse_buf.erase(0, parse_buf.size() - hold);
                        }
                        break;
                    } else {
                        if (!send_delta_field("content", parse_buf)) return false;
                        parse_buf.clear();
                        break;
                    }
                } else if (pstate == IN_TOOL_CALL) {
                    tool_buf += parse_buf;
                    parse_buf.clear();
                    size_t end_pos = tool_buf.find(END_TC);
                    if (end_pos != std::string::npos) {
                        std::string block = tool_buf.substr(0, end_pos);
                        std::string rest = tool_buf.substr(end_pos + END_TC.size());
                        tool_buf.clear();
                        ParsedToolCall tc;
                        if (parse_qwen_tool_call(block, (int)parsed_tools.size(), tc)) {
                            if (!emit_tool_call(tc, (int)parsed_tools.size())) return false;
                        }
                        parse_buf = rest;
                        pstate = AFTER_THINK_WS;
                        continue;
                    }
                    if (flush_all && !tool_buf.empty()) {
                        ParsedToolCall tc;
                        if (parse_qwen_tool_call(tool_buf, (int)parsed_tools.size(), tc)) {
                            if (!emit_tool_call(tc, (int)parsed_tools.size())) return false;
                        }
                        tool_buf.clear();
                    }
                    break;
                }
            }
            return true;
        };

        bool first_is_stop = (first_tok == tok_.eos_id || first_tok == tok_.im_end_id);
        if (!first_is_stop) {
            emitted_tokens++;
            utf8_pending += tok_.decode_token(first_tok);
            std::string clean = pop_valid_utf8(utf8_pending);
            if (!feed_text(clean, false)) client_alive = false;
        }

        auto td0 = Clock::now();
        MTPStats ms;
        if (!first_is_stop && client_alive && max_tokens > 1) {
            ms = engine_.generate_mtp(
                first_tok, max_tokens - 1, mtp_k, tok_.eos_id, tok_.im_end_id,
                [&](int32_t t) -> bool {
                    emitted_tokens++;
                    utf8_pending += tok_.decode_token(t);
                    std::string clean = pop_valid_utf8(utf8_pending);
                    if (!feed_text(clean, false)) {
                        client_alive = false;
                        return false;
                    }
                    return true;
                },
                sampling);
        }
        auto td1 = Clock::now();

        if (client_alive) {
            feed_text(utf8_pending, true);
            utf8_pending.clear();
        }

        double decode_ms = std::chrono::duration<double, std::milli>(td1 - td0).count();
        double prefill_tps = (pf.computed_tokens > 0 && prefill_ms > 0.0) ? (pf.computed_tokens * 1000.0 / prefill_ms) : 0.0;
        double decode_tps  = (ms.total_generated > 0 && decode_ms > 0.0) ? (ms.total_generated * 1000.0 / decode_ms) : 0.0;
        double mtp_acc_pct = (ms.total_drafted > 0) ? (100.0 * ms.total_accepted / ms.total_drafted) : 0.0;
        double avg_tok_rd  = (ms.rounds > 0) ? ((double)ms.total_generated / ms.rounds) : 1.0;
        uint64_t eg_hits_req = engine_.engram_hits() - eg_hits_before;
        uint64_t eg_miss_req = engine_.engram_misses() - eg_miss_before;

        {
            std::lock_guard<std::mutex> lk(status_mu_);
            last_prefill_tps_ = prefill_tps;
            last_decode_tps_  = decode_tps;
            last_mtp_acc_     = mtp_acc_pct;
            last_tok_round_   = avg_tok_rd;
        }

        char metrics_json[1024];
        snprintf(metrics_json, sizeof(metrics_json),
                 "{\"prefill_tokens\":%zu,\"cached_tokens\":%d,\"computed_tokens\":%d,\"completion_tokens\":%d,\"prefill_ms\":%.1f,\"decode_ms\":%.1f,"
                 "\"ttft_ms\":%.1f,\"prefill_tok_s\":%.1f,\"decode_tok_s\":%.2f,"
                 "\"mtp_k\":%d,\"mtp_rounds\":%d,\"mtp_accepted\":%d,\"mtp_drafted\":%d,"
                 "\"mtp_acceptance_pct\":%.1f,\"avg_tok_round\":%.2f,"
                 "\"draft_ms\":%.1f,\"verify_ms\":%.1f,\"rollback_ms\":%.1f,"
                 "\"engram_hits\":%llu,\"engram_misses\":%llu}",
                 ids.size(), pf.cached_tokens, pf.computed_tokens, emitted_tokens, prefill_ms, decode_ms, ttft_ms, prefill_tps, decode_tps,
                 mtp_k, ms.rounds, ms.total_accepted, ms.total_drafted, mtp_acc_pct, avg_tok_rd,
                 ms.rounds > 0 ? ms.draft_ms / ms.rounds : 0.0,
                 ms.rounds > 0 ? ms.verify_ms / ms.rounds : 0.0,
                 ms.rounds > 0 ? ms.rollback_ms / ms.rounds : 0.0,
                 (unsigned long long)eg_hits_req, (unsigned long long)eg_miss_req);

        bool hit_stop = first_is_stop || ms.hit_eos;
        const char* finish_reason = !parsed_tools.empty()
            ? "tool_calls"
            : ((!hit_stop && emitted_tokens >= max_tokens) ? "length" : "stop");
        fprintf(stderr, "[qflash-http] %zu prompt (%d cached, %d new) -> %d gen (%zu tools) | prefill %.1f tok/s (%.0f ms) | decode %.2f tok/s | MTP-K=%d acc=%.1f%% (%.2f tok/rd)\n",
                ids.size(), pf.cached_tokens, pf.computed_tokens, emitted_tokens, parsed_tools.size(), prefill_tps, prefill_ms, decode_tps, mtp_k, mtp_acc_pct, avg_tok_rd);

        if (stream) {
            if (client_alive) {
                std::string fin = "data: {\"id\":\"" + req_id + "\",\"object\":\"chat.completion.chunk\",\"created\":" +
                                  std::to_string(created_ts) + ",\"model\":\"" + json_escape(model_name_) +
                                  "\",\"choices\":[{\"index\":0,\"delta\":{},\"finish_reason\":\"" + finish_reason + "\"}],"
                                  "\"usage\":{\"prompt_tokens\":" + std::to_string(ids.size()) +
                                  ",\"prompt_tokens_details\":{\"cached_tokens\":" + std::to_string(pf.cached_tokens) +
                                  "},\"completion_tokens\":" + std::to_string(emitted_tokens) +
                                  ",\"total_tokens\":" + std::to_string(ids.size() + emitted_tokens) +
                                  "},\"qflash_metrics\":" + metrics_json + "}\n\n"
                                  "data: [DONE]\n\n";
                send_str(fd, fin);
            }
        } else {
            std::string msg_json = "{\"role\":\"assistant\",\"content\":\"" + json_escape(full_content) + "\"";
            if (!full_reasoning.empty()) {
                msg_json += ",\"reasoning_content\":\"" + json_escape(full_reasoning) + "\"";
            }
            if (!parsed_tools.empty()) {
                msg_json += ",\"tool_calls\":[";
                for (size_t i = 0; i < parsed_tools.size(); ++i) {
                    if (i > 0) msg_json += ",";
                    msg_json += "{\"id\":\"" + json_escape(parsed_tools[i].id) +
                                "\",\"type\":\"function\",\"function\":{\"name\":\"" + json_escape(parsed_tools[i].name) +
                                "\",\"arguments\":\"" + json_escape(parsed_tools[i].arguments_json) + "\"}}";
                }
                msg_json += "]";
            }
            msg_json += "}";

            std::string resp = "{\"id\":\"" + req_id + "\",\"object\":\"chat.completion\",\"created\":" +
                               std::to_string(created_ts) + ",\"model\":\"" + json_escape(model_name_) +
                               "\",\"choices\":[{\"index\":0,\"message\":" + msg_json +
                               ",\"finish_reason\":\"" + finish_reason + "\"}],"
                               "\"usage\":{\"prompt_tokens\":" + std::to_string(ids.size()) +
                               ",\"prompt_tokens_details\":{\"cached_tokens\":" + std::to_string(pf.cached_tokens) +
                               "},\"completion_tokens\":" + std::to_string(emitted_tokens) +
                               ",\"total_tokens\":" + std::to_string(ids.size() + emitted_tokens) +
                               "},\"qflash_metrics\":" + metrics_json + "}";
            send_json(fd, 200, "OK", resp);
        }

        busy_.store(false);
    }

    void handle_client(int fd) {
        int one = 1;
        setsockopt(fd, SOL_SOCKET, SO_NOSIGPIPE, &one, sizeof(one));
        setsockopt(fd, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));

        std::string raw;
        raw.reserve(4096);
        char buf[4096];
        size_t header_end = std::string::npos;
        size_t content_length = 0;

        while (true) {
            ssize_t n = recv(fd, buf, sizeof(buf), 0);
            if (n <= 0) break;
            raw.append(buf, (size_t)n);
            if (header_end == std::string::npos) {
                header_end = raw.find("\r\n\r\n");
                if (header_end != std::string::npos) {
                    std::string hdrs = raw.substr(0, header_end);
                    std::string lower = hdrs;
                    for (char& c : lower) if (c >= 'A' && c <= 'Z') c += 32;
                    size_t cl = lower.find("content-length:");
                    if (cl != std::string::npos) {
                        size_t eol = lower.find("\r\n", cl);
                        std::string val = hdrs.substr(cl + 15, (eol == std::string::npos ? hdrs.size() : eol) - (cl + 15));
                        try { content_length = (size_t)std::stoul(val); } catch (...) { content_length = 0; }
                    }
                }
            }
            if (header_end != std::string::npos && raw.size() >= header_end + 4 + content_length) break;
            if (raw.size() > 16 * 1024 * 1024) break;
        }

        if (header_end == std::string::npos) {
            close(fd);
            return;
        }

        std::string req_line = raw.substr(0, raw.find("\r\n"));
        std::istringstream iss(req_line);
        std::string method, path;
        iss >> method >> path;
        size_t qpos = path.find('?');
        if (qpos != std::string::npos) path = path.substr(0, qpos);

        std::string body = (raw.size() >= header_end + 4) ? raw.substr(header_end + 4, content_length) : "";

        if (method == "OPTIONS") {
            std::string resp = "HTTP/1.1 204 No Content\r\n" + cors_headers() + "Connection: close\r\n\r\n";
            send_str(fd, resp);
        } else if (method == "GET" && path == "/health") {
            handle_health(fd);
        } else if (method == "GET" && (path == "/v1/models" || path == "/models")) {
            handle_models(fd);
        } else if (method == "GET" && (path == "/" || path == "/showcase" || path == "/showcase.html")) {
            send_html_file(fd, cfg_.showcase_path);
        } else if (method == "POST" && (path == "/v1/chat/completions" || path == "/chat/completions")) {
            handle_chat_completions(fd, body);
        } else {
            send_json(fd, 404, "Not Found", "{\"error\":{\"message\":\"Not found\"}}");
        }
        close(fd);
    }

public:
    explicit HttpServer(const ServerConfig& cfg) : cfg_(cfg) {
        model_name_ = basename_of(cfg_.model_dir);
    }

    int run() {
        signal(SIGPIPE, SIG_IGN);

        int srv = socket(AF_INET, SOCK_STREAM, 0);
        if (srv < 0) {
            perror("socket");
            return 1;
        }
        int opt = 1;
        setsockopt(srv, SOL_SOCKET, SO_REUSEADDR, &opt, sizeof(opt));

        sockaddr_in addr{};
        addr.sin_family = AF_INET;
        addr.sin_port = htons((uint16_t)cfg_.port);
        inet_pton(AF_INET, cfg_.host.c_str(), &addr.sin_addr);

        if (bind(srv, (sockaddr*)&addr, sizeof(addr)) < 0) {
            perror("bind");
            close(srv);
            return 1;
        }
        if (listen(srv, 16) < 0) {
            perror("listen");
            close(srv);
            return 1;
        }

        fprintf(stderr, "[qflash-server] Listening on http://%s:%d (model: %s, max_seq: %d)\n",
                cfg_.host.c_str(), cfg_.port, model_name_.c_str(), cfg_.max_seq);
        fflush(stderr);

        std::thread loader([this]() {
            using Clock = std::chrono::steady_clock;
            auto t0 = Clock::now();
            if (!tok_.load(cfg_.model_dir)) {
                std::lock_guard<std::mutex> lk(status_mu_);
                stage_msg_ = "Failed to load tokenizer from " + cfg_.model_dir;
                state_.store(-1);
                return;
            }
            {
                std::lock_guard<std::mutex> lk(status_mu_);
                stage_msg_ = "Zero-copy mmap of 74 GB safetensors + compiling Metal shaders...";
            }
            if (!engine_.init(cfg_.model_dir, cfg_.kernel_dir, cfg_.max_seq, cfg_.warm, cfg_.no_engram)) {
                std::lock_guard<std::mutex> lk(status_mu_);
                stage_msg_ = "Engine initialization failed";
                state_.store(-1);
                return;
            }
            auto t1 = Clock::now();
            {
                std::lock_guard<std::mutex> lk(status_mu_);
                load_ms_ = std::chrono::duration<double, std::milli>(t1 - t0).count();
                stage_msg_ = "Wiring M1 Ultra GPU page tables (one-time warm pass)...";
            }
            state_.store(1);

            auto tw0 = Clock::now();
            {
                std::lock_guard<std::mutex> lk(infer_mu_);
                auto warm_ids = tok_.encode("<|im_start|>user\nHi<|im_end|>\n<|im_start|>assistant\n<think>\n\n</think>\n\n");
                int32_t ft = engine_.prefill(warm_ids);
                engine_.generate_mtp(ft, 4, cfg_.default_mtp_k, tok_.eos_id, tok_.im_end_id, [](int32_t) { return true; });
                engine_.reset_state();
            }
            auto tw1 = Clock::now();
            {
                std::lock_guard<std::mutex> lk(status_mu_);
                warm_ms_ = std::chrono::duration<double, std::milli>(tw1 - tw0).count();
                stage_msg_ = "Ready";
            }
            state_.store(2);
            fprintf(stderr, "[qflash-server] READY (load=%.0f ms, GPU warm=%.0f ms, mapped=%.2f GB, MTP-K=%d)\n",
                    load_ms_, warm_ms_, (double)engine_.mapped_weight_bytes() / 1e9, cfg_.default_mtp_k);
            fflush(stderr);
        });
        loader.detach();

        while (running_.load()) {
            sockaddr_in cli{};
            socklen_t clilen = sizeof(cli);
            int cfd = accept(srv, (sockaddr*)&cli, &clilen);
            if (cfd < 0) continue;
            std::thread(&HttpServer::handle_client, this, cfd).detach();
        }
        close(srv);
        return 0;
    }
};

} // namespace qflash
