// 口岸白名单查对·外场 V1.1（C++ 物种）：升照签一轨
// 同一主件（口岸白名单_主件_汉语_V1_0.txt），同一账、同一进料——与 PY 器对拍用。
// 法器分家：本件只实现查对所需内建子集，不增一法。
#include <cstdio>
#include <cstdlib>
#include <fstream>
#include <iostream>
#include <map>
#include <sstream>
#include <string>
#include <variant>
#include <vector>

using Val = std::variant<long long, std::string>;
static std::vector<Val> 栈;
static std::map<std::string, Val> 名;
static std::map<std::string, std::map<std::string, std::string>> 账簿;
static std::vector<std::string> 进料 = {"问", "读，写，网，时钟，起子，pip"};
static std::vector<std::string> 出数;

static std::string 串形(const Val &v) {
    if (auto p = std::get_if<long long>(&v)) {
        char b[32];
        std::snprintf(b, sizeof b, "%lld", *p);
        return b;
    }
    return std::get<std::string>(v);
}
static long long 数形(const Val &v) {
    if (auto p = std::get_if<long long>(&v)) return *p;
    std::cerr << "链错：须为数，实为串\n";
    std::exit(1);
}
static Val 弹() {
    if (栈.empty()) { std::cerr << "链错：栈亏\n"; std::exit(1); }
    Val v = 栈.back(); 栈.pop_back(); return v;
}

struct Tok {
    int type; // 0=op(单字) 1=str 2=num 3=name
    std::string v;
    long long n = 0;
};
static std::vector<std::vector<Tok>> 链们;
static std::map<std::string, int> 标位; // 标名 -> 链号（往 跳链首）

static void 铸(const std::string &源) {
    std::vector<Tok> 链;
    auto flush = [&]() { if (!链.empty()) { 链们.push_back(链); 链.clear(); } };
    size_t i = 0, n = 源.size();
    while (i < n) {
        char c = 源[i];
        if (c == ' ' || c == '\t' || c == '\r' || c == '\n') { i++; continue; }
        if ((unsigned char)c == 0xE3 && i + 2 < n && (unsigned char)源[i+1] == 0x80 && (unsigned char)源[i+2] == 0x8C) { // 「
            size_t j = 源.find("」", i + 3);
            if (j == std::string::npos) { std::cerr << "链错：引号未闭\n"; std::exit(1); }
            Tok t; t.type = 1; t.v = 源.substr(i + 3, j - (i + 3)); 链.push_back(t);
            i = j + 3; continue;
        }
        if ((unsigned char)c == 0xE3 && i + 2 < n && (unsigned char)源[i+1] == 0x80 && (unsigned char)源[i+2] == 0x82) { // 。
            flush(); i += 3; continue;
        }
        if (c >= '0' && c <= '9') {
            long long v = 0;
            while (i < n && 源[i] >= '0' && 源[i] <= '9') v = v * 10 + (源[i++] - '0');
            Tok t; t.type = 2; t.n = v; t.v = std::to_string(v); 链.push_back(t); continue;
        }
        if ((unsigned char)c == 0xE3 && i + 2 < n && (unsigned char)源[i+1] == 0x80 && (unsigned char)源[i+2] == 0x87) { // 〇
            Tok t; t.type = 2; t.n = 0; t.v = "0"; 链.push_back(t); i += 3; continue;
        }
        // 双字指令「否则」（与 PY 器铸链特判同轨）
        if ((unsigned char)c == 0xE5 && i + 5 < n && 源.compare(i, 6, "否则") == 0) {
            Tok t; t.type = 0; t.v = "否则"; 链.push_back(t); i += 6; continue;
        }
        // 其余按单字指令（UTF-8 三字节汉字 / 单字节字符）
        size_t len = ((unsigned char)c >= 0x80) ? 3 : 1;
        Tok t; t.type = 0; t.v = 源.substr(i, len); 链.push_back(t);
        i += len;
    }
    flush();
    for (size_t k = 0; k < 链们.size(); k++)
        for (size_t m = 0; m + 1 < 链们[k].size(); m++)
            if (链们[k][m].type == 0 && 链们[k][m].v == "标")
                标位[链们[k][m + 1].v] = (int)k;
}

static int 跑链(int k) {
    size_t i = 0;
    while (i < 链们[k].size()) {
        auto &链 = 链们[k];
        Tok &t = 链[i];
        if (t.type == 1 || t.type == 2) { 栈.push_back(t.type == 1 ? Val(t.v) : Val(t.n)); i++; continue; }
        const std::string &op = t.v;
        if (op == "终") return -1;
        if (op == "说") { 出数.push_back(串形(弹())); i++; continue; }
        if (op == "问") {
            if (进料.empty()) { std::cerr << "链错：问 无进料\n"; std::exit(1); }
            栈.push_back(Val(进料.front())); 进料.erase(进料.begin()); i++; continue;
        }
        if (op == "记") { 名[链[i + 1].v] = 弹(); i += 2; continue; }
        if (op == "取") { 栈.push_back(名[链[i + 1].v]); i += 2; continue; }
        if (op == "标") { i += 2; continue; }
        if (op == "往") { k = 标位[链[i + 1].v]; i = 0; continue; }
        if (op == "若") {
            long long c = 数形(弹());
            if (c) { i++; continue; }
            size_t j = i + 1;
            while (j < 链.size() && !(链[j].type == 0 && 链[j].v == "否则")) j++;
            i = (j == 链.size()) ? 链.size() : j + 1; continue;
        }
        if (op == "否则") { i++; continue; }
        if (op == "有") {
            Val 键 = 弹(), 账名 = 弹();
            auto b = 账簿.find(串形(账名));
            栈.push_back((long long)(b != 账簿.end() && b->second.count(串形(键))));
            i++; continue;
        }
        if (op == "摘") {
            Val 数 = 弹(), 串 = 弹();
            std::string s = 串形(串);
            long long idx = 数形(数);
            std::vector<std::string> 项;
            std::string cur;
            for (size_t m = 0; m <= s.size();) {
                if (m == s.size() || ((unsigned char)s[m] == 0xEF && m + 2 < s.size() && (unsigned char)s[m+1] == 0xBC && (unsigned char)s[m+2] == 0x8C)) {
                    项.push_back(cur); cur.clear();
                    if (m == s.size()) break;
                    m += 3;
                } else {
                    size_t len = ((unsigned char)s[m] >= 0x80) ? 3 : 1;
                    cur += s.substr(m, len); m += len;
                }
            }
            if (idx < 0 || idx >= (long long)项.size()) { std::cerr << "链错：摘越界\n"; std::exit(1); }
            栈.push_back(项[idx]); i++; continue;
        }
        if (op == "数") {
            std::string s = 串形(弹());
            long long c = 1;
            for (size_t m = 0; m + 2 < s.size(); m++)
                if ((unsigned char)s[m] == 0xEF && (unsigned char)s[m+1] == 0xBC && (unsigned char)s[m+2] == 0x8C) c++;
            栈.push_back(c); i++; continue;
        }
        if (op == "接") {
            Val b = 弹(), a = 弹();
            栈.push_back(串形(a) + 串形(b)); i++; continue;
        }
        if (op == "比") {
            Val b = 弹(), a = 弹();
            栈.push_back((long long)(数形(a) < 数形(b))); i++; continue;
        }
        if (op == "增") { 栈.push_back(数形(弹()) + 1); i++; continue; }
        std::cerr << "链错：未知指令 " << op << "\n";
        std::exit(1);
    }
    return k; // 链尽：回报所在链，主循环从 k+1 续（与 PY 器 outer k+=1 同 semantics）
}

int main(int argc, char **argv) {
    const char *主件径 = argc > 1 ? argv[1] : "口岸白名单_主件_汉语_V1_1.txt";
    std::ifstream f(主件径, std::ios::binary);
    if (!f) { std::cerr << "打不开主件 " << 主件径 << "\n"; return 1; }
    std::stringstream ss; ss << f.rdbuf();
    铸(ss.str());
    账簿["卡"] = {{"读", "库"}, {"写", "库"}, {"说", "台"}, {"问", "台"}};
    账簿["察"] = {{"时钟", "试运行"}};
    账簿["照"] = {{"起子", "照一号"}};
    for (int k = 0; k >= 0 && (size_t)k < 链们.size();) {
        int endk = 跑链(k);
        if (endk < 0) break; // 终：全跑收兵
        k = endk + 1;
    }
    for (auto &s : 出数) std::cout << s << "\n";
    return 0;
}