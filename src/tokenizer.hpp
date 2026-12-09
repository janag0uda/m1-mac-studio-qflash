#pragma once
#include "json.hpp"
#include <algorithm>
#include <cstdint>
#include <fstream>
#include <limits>
#include <sstream>
#include <string>
#include <unordered_map>
#include <vector>

namespace qflash {

class QwenTokenizer {
    std::unordered_map<std::string, int32_t> token_to_id_;
    std::vector<std::string> id_to_token_;
    std::unordered_map<std::string, int32_t> merge_ranks_;
    std::vector<std::pair<std::string, int32_t>> special_tokens_;

    // GPT-2 byte <-> unicode char tables
    std::string byte_to_utf8_[256];
    std::unordered_map<std::string, uint8_t> utf8_to_byte_;

    static void encode_utf8_cp(uint32_t cp, std::string& out) {
        if (cp < 0x80) {
            out.push_back((char)cp);
        } else if (cp < 0x800) {
            out.push_back((char)(0xC0 | (cp >> 6)));
            out.push_back((char)(0x80 | (cp & 0x3F)));
        } else {
            out.push_back((char)(0xE0 | (cp >> 12)));
            out.push_back((char)(0x80 | ((cp >> 6) & 0x3F)));
            out.push_back((char)(0x80 | (cp & 0x3F)));
        }
    }

    void init_byte_tables() {
        bool direct[256] = {};
        for (int b = '!'; b <= '~'; ++b) direct[b] = true;
        for (int b = 0xA1; b <= 0xAC; ++b) direct[b] = true;
        for (int b = 0xAE; b <= 0xFF; ++b) direct[b] = true;
        int n = 0;
        for (int b = 0; b < 256; ++b) {
            uint32_t cp = direct[b] ? (uint32_t)b : (uint32_t)(256 + n++);
            std::string u;
            encode_utf8_cp(cp, u);
            byte_to_utf8_[b] = u;
            utf8_to_byte_[u] = (uint8_t)b;
        }
    }

    // Simple fast GPT-2 / Qwen pre-tokenizer splitter (handles spaces, contractions, words, digits, punctuation)
    static std::vector<std::string> pre_tokenize(const std::string& text) {
        std::vector<std::string> chunks;
        size_t i = 0, n = text.size();
        auto is_letter = [](unsigned char c) {
            return (c >= 'A' && c <= 'Z') || (c >= 'a' && c <= 'z') || c >= 0x80;
        };
        auto is_digit = [](unsigned char c) { return c >= '0' && c <= '9'; };
        auto is_space = [](unsigned char c) { return c == ' ' || c == '\t'; };
        while (i < n) {
            unsigned char c = (unsigned char)text[i];
            if (c == '\r' || c == '\n') {
                size_t start = i;
                while (i < n && (text[i] == '\r' || text[i] == '\n')) ++i;
                chunks.push_back(text.substr(start, i - start));
            } else if (is_digit(c)) {
                // Qwen splits single digits!
                chunks.push_back(text.substr(i, 1));
                ++i;
            } else if (is_space(c)) {
                size_t start = i;
                if (i + 1 < n && is_letter((unsigned char)text[i + 1])) {
                    ++i;
                    while (i < n && is_letter((unsigned char)text[i])) ++i;
                    chunks.push_back(text.substr(start, i - start));
                } else if (i + 1 < n && !is_space((unsigned char)text[i + 1]) && text[i + 1] != '\n' && text[i + 1] != '\r' && !is_digit((unsigned char)text[i + 1])) {
                    ++i;
                    while (i < n && !is_space((unsigned char)text[i]) && !is_letter((unsigned char)text[i]) && !is_digit((unsigned char)text[i]) && text[i] != '\n' && text[i] != '\r') ++i;
                    chunks.push_back(text.substr(start, i - start));
                } else {
                    while (i < n && is_space((unsigned char)text[i])) ++i;
                    if (i > start + 1 && i < n && text[i] != '\n' && text[i] != '\r') --i;
                    chunks.push_back(text.substr(start, i - start));
                }
            } else if (is_letter(c)) {
                size_t start = i;
                while (i < n && is_letter((unsigned char)text[i])) ++i;
                chunks.push_back(text.substr(start, i - start));
            } else {
                // Contraction check ('s, 't, 're, 've, 'm, 'll, 'd)
                if (c == '\'' && i + 1 < n) {
                    char c1 = text[i + 1];
                    if (c1 == 's' || c1 == 't' || c1 == 'm' || c1 == 'd' || c1 == 'S' || c1 == 'T' || c1 == 'M' || c1 == 'D') {
                        chunks.push_back(text.substr(i, 2));
                        i += 2;
                        continue;
                    }
                    if (i + 2 < n) {
                        std::string two = text.substr(i + 1, 2);
                        if (two == "re" || two == "ve" || two == "ll" || two == "RE" || two == "VE" || two == "LL") {
                            chunks.push_back(text.substr(i, 3));
                            i += 3;
                            continue;
                        }
                    }
                }
                size_t start = i;
                while (i < n && !is_space((unsigned char)text[i]) && !is_letter((unsigned char)text[i]) && !is_digit((unsigned char)text[i]) && text[i] != '\n' && text[i] != '\r') ++i;
                chunks.push_back(text.substr(start, i - start));
            }
        }
        return chunks;
    }

    void bpe_encode_chunk(const std::string& chunk, std::vector<int32_t>& out) const {
        if (chunk.empty()) return;
        std::vector<std::string> word;
        word.reserve(chunk.size());
        for (unsigned char b : chunk) word.push_back(byte_to_utf8_[b]);

        while (word.size() > 1) {
            int32_t best_rank = std::numeric_limits<int32_t>::max();
            size_t best_idx = std::string::npos;
            for (size_t i = 0; i + 1 < word.size(); ++i) {
                std::string key = word[i] + " " + word[i + 1];
                auto it = merge_ranks_.find(key);
                if (it != merge_ranks_.end() && it->second < best_rank) {
                    best_rank = it->second;
                    best_idx = i;
                }
            }
            if (best_idx == std::string::npos) break;
            std::string merged = word[best_idx] + word[best_idx + 1];
            std::vector<std::string> next;
            next.reserve(word.size() - 1);
            for (size_t i = 0; i < word.size(); ) {
                if (i + 1 < word.size() && word[i] == word[best_idx] && word[i + 1] == word[best_idx + 1]) {
                    next.push_back(merged);
                    i += 2;
                } else {
                    next.push_back(std::move(word[i]));
                    i += 1;
                }
            }
            word = std::move(next);
        }

        for (const auto& tok : word) {
            auto it = token_to_id_.find(tok);
            if (it != token_to_id_.end()) {
                out.push_back(it->second);
            }
        }
    }

public:
    int32_t eos_id = 248044;
    int32_t im_start_id = 248045;
    int32_t im_end_id = 248046;

    bool load(const std::string& model_dir) {
        init_byte_tables();
        std::ifstream f(model_dir + "/tokenizer.json", std::ios::binary);
        if (!f) return false;
        std::string content((std::istreambuf_iterator<char>(f)), std::istreambuf_iterator<char>());
        JsonValue root = JsonParser::parse(content);

        const auto& vocab = root["model"]["vocab"].obj;
        int32_t max_id = 0;
        for (const auto& kv : vocab) {
            int32_t id = (int32_t)kv.second.as_int();
            if (id > max_id) max_id = id;
        }
        if (root.contains("added_tokens")) {
            for (const auto& at : root["added_tokens"].arr) {
                int32_t id = (int32_t)at["id"].as_int();
                if (id > max_id) max_id = id;
            }
        }
        id_to_token_.resize((size_t)max_id + 1);
        token_to_id_.reserve(vocab.size() + 64);
        for (const auto& kv : vocab) {
            int32_t id = (int32_t)kv.second.as_int();
            token_to_id_[kv.first] = id;
            id_to_token_[id] = kv.first;
        }
        if (root.contains("added_tokens")) {
            for (const auto& at : root["added_tokens"].arr) {
                int32_t id = (int32_t)at["id"].as_int();
                const std::string& content_str = at["content"].as_str();
                token_to_id_[content_str] = id;
                id_to_token_[id] = content_str;
                special_tokens_.push_back({content_str, id});
                if (content_str == "<|endoftext|>") eos_id = id;
                if (content_str == "<|im_start|>") im_start_id = id;
                if (content_str == "<|im_end|>") im_end_id = id;
            }
        }
        std::sort(special_tokens_.begin(), special_tokens_.end(),
                  [](const auto& a, const auto& b) { return a.first.size() > b.first.size(); });

        const auto& merges = root["model"]["merges"].arr;
        merge_ranks_.reserve(merges.size() * 2);
        for (size_t i = 0; i < merges.size(); ++i) {
            if (merges[i].is_str()) {
                merge_ranks_[merges[i].as_str()] = (int32_t)i;
            } else if (merges[i].is_arr() && merges[i].arr.size() == 2) {
                merge_ranks_[merges[i][0].as_str() + " " + merges[i][1].as_str()] = (int32_t)i;
            }
        }
        return true;
    }

    std::vector<int32_t> encode(const std::string& text) const {
        std::vector<int32_t> ids;
        size_t pos = 0;
        while (pos < text.size()) {
            // Check special tokens at current position
            bool matched = false;
            for (const auto& sp : special_tokens_) {
                if (text.compare(pos, sp.first.size(), sp.first) == 0) {
                    ids.push_back(sp.second);
                    pos += sp.first.size();
                    matched = true;
                    break;
                }
            }
            if (matched) continue;
            // Find next special token
            size_t next_sp = text.size();
            for (const auto& sp : special_tokens_) {
                size_t f = text.find(sp.first, pos);
                if (f != std::string::npos && f < next_sp) next_sp = f;
            }
            auto chunks = pre_tokenize(text.substr(pos, next_sp - pos));
            for (const auto& c : chunks) bpe_encode_chunk(c, ids);
            pos = next_sp;
        }
        return ids;
    }

    std::string decode_token(int32_t id) const {
        if (id < 0 || (size_t)id >= id_to_token_.size()) return "";
        const std::string& tok = id_to_token_[id];
        for (const auto& sp : special_tokens_) {
            if (sp.second == id) return tok;
        }
        std::string out;
        out.reserve(tok.size());
        size_t i = 0;
        while (i < tok.size()) {
            unsigned char c = (unsigned char)tok[i];
            size_t len = (c < 0x80) ? 1 : ((c & 0xE0) == 0xC0 ? 2 : ((c & 0xF0) == 0xE0 ? 3 : 4));
            if (i + len > tok.size()) len = tok.size() - i;
            std::string sym = tok.substr(i, len);
            auto it = utf8_to_byte_.find(sym);
            if (it != utf8_to_byte_.end()) out.push_back((char)it->second);
            else out.append(sym);
            i += len;
        }
        return out;
    }

    std::string decode(const std::vector<int32_t>& ids) const {
        std::string out;
        for (int32_t id : ids) out += decode_token(id);
        return out;
    }
};

} // namespace qflash
