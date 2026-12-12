#include <algorithm>
#include <cctype>
#include <cstdint>
#include <cstdlib>
#include <filesystem>
#include <fstream>
#include <initializer_list>
#include <sstream>
#include <string>
#include <vector>

#include "harness.hpp"
#include "rop.hpp"

using namespace wt;

namespace {

constexpr size_t kNoPos = static_cast<size_t>(-1);

bool has16(const std::vector<uint8_t>& bytes, uint32_t value) {
    const uint8_t lo = static_cast<uint8_t>(value & 0xFF);
    const uint8_t hi = static_cast<uint8_t>((value >> 8) & 0xFF);
    for (size_t i = 0; i + 1 < bytes.size(); ++i)
        if (bytes[i] == lo && bytes[i + 1] == hi) return true;
    return false;
}

size_t pool_offset(const std::vector<uint8_t>& bytes, const std::string& text) {
    auto it = std::search(bytes.begin(), bytes.end(), text.begin(), text.end());
    return it == bytes.end() ? bytes.size() : static_cast<size_t>(it - bytes.begin());
}

// ---------------------------------------------------------------- byte helpers
std::vector<uint8_t> seq(std::initializer_list<int> xs) {
    std::vector<uint8_t> v;
    for (int x : xs) v.push_back(static_cast<uint8_t>(x));
    return v;
}

// Offset of `needle` inside `hay`, kNoPos when it is not there.
size_t find_seq(const std::vector<uint8_t>& hay, const std::vector<uint8_t>& needle) {
    if (needle.empty() || needle.size() > hay.size()) return kNoPos;
    for (size_t i = 0; i + needle.size() <= hay.size(); ++i)
        if (std::equal(needle.begin(), needle.end(), hay.begin() + i)) return i;
    return kNoPos;
}

bool has_seq(const std::vector<uint8_t>& hay, const std::vector<uint8_t>& needle) {
    return find_seq(hay, needle) != kNoPos;
}

// `count` bytes starting at `pos`, or an empty vector.
std::vector<uint8_t> at(const std::vector<uint8_t>& bytes, size_t pos, size_t count) {
    if (pos == kNoPos || pos + count > bytes.size()) return {};
    return std::vector<uint8_t>(bytes.begin() + static_cast<long>(pos),
                                bytes.begin() + static_cast<long>(pos + count));
}

std::string hex_of(const std::vector<uint8_t>& bytes) {
    std::string s;
    for (size_t i = 0; i < bytes.size(); ++i) {
        if (i) s += ' ';
        s += wiz::fmt("%02X", bytes[i]);
    }
    return s;
}

// Minimal SHA-256, used to pin the RAC-compiled ROP outputs.
std::string sha256_hex(const std::vector<uint8_t>& data) {
    static const uint32_t k[64] = {
        0x428a2f98, 0x71374491, 0xb5c0fbcf, 0xe9b5dba5, 0x3956c25b, 0x59f111f1,
        0x923f82a4, 0xab1c5ed5, 0xd807aa98, 0x12835b01, 0x243185be, 0x550c7dc3,
        0x72be5d74, 0x80deb1fe, 0x9bdc06a7, 0xc19bf174, 0xe49b69c1, 0xefbe4786,
        0x0fc19dc6, 0x240ca1cc, 0x2de92c6f, 0x4a7484aa, 0x5cb0a9dc, 0x76f988da,
        0x983e5152, 0xa831c66d, 0xb00327c8, 0xbf597fc7, 0xc6e00bf3, 0xd5a79147,
        0x06ca6351, 0x14292967, 0x27b70a85, 0x2e1b2138, 0x4d2c6dfc, 0x53380d13,
        0x650a7354, 0x766a0abb, 0x81c2c92e, 0x92722c85, 0xa2bfe8a1, 0xa81a664b,
        0xc24b8b70, 0xc76c51a3, 0xd192e819, 0xd6990624, 0xf40e3585, 0x106aa070,
        0x19a4c116, 0x1e376c08, 0x2748774c, 0x34b0bcb5, 0x391c0cb3, 0x4ed8aa4a,
        0x5b9cca4f, 0x682e6ff3, 0x748f82ee, 0x78a5636f, 0x84c87814, 0x8cc70208,
        0x90befffa, 0xa4506ceb, 0xbef9a3f7, 0xc67178f2};
    uint32_t h[8] = {0x6a09e667, 0xbb67ae85, 0x3c6ef372, 0xa54ff53a,
                     0x510e527f, 0x9b05688c, 0x1f83d9ab, 0x5be0cd19};
    std::vector<uint8_t> msg = data;
    const uint64_t bits = (uint64_t)data.size() * 8;
    msg.push_back(0x80);
    while (msg.size() % 64 != 56) msg.push_back(0);
    for (int i = 7; i >= 0; --i) msg.push_back((uint8_t)(bits >> (i * 8)));
    auto rotr = [](uint32_t x, int n) { return (x >> n) | (x << (32 - n)); };
    for (size_t off = 0; off < msg.size(); off += 64) {
        uint32_t w[64];
        for (int i = 0; i < 16; ++i)
            w[i] = ((uint32_t)msg[off + i * 4] << 24) |
                   ((uint32_t)msg[off + i * 4 + 1] << 16) |
                   ((uint32_t)msg[off + i * 4 + 2] << 8) | (uint32_t)msg[off + i * 4 + 3];
        for (int i = 16; i < 64; ++i) {
            const uint32_t s0 = rotr(w[i - 15], 7) ^ rotr(w[i - 15], 18) ^ (w[i - 15] >> 3);
            const uint32_t s1 = rotr(w[i - 2], 17) ^ rotr(w[i - 2], 19) ^ (w[i - 2] >> 10);
            w[i] = w[i - 16] + s0 + w[i - 7] + s1;
        }
        uint32_t a = h[0], b = h[1], c = h[2], d = h[3], e = h[4], f = h[5], g = h[6], hh = h[7];
        for (int i = 0; i < 64; ++i) {
            const uint32_t s1 = rotr(e, 6) ^ rotr(e, 11) ^ rotr(e, 25);
            const uint32_t ch = (e & f) ^ (~e & g);
            const uint32_t t1 = hh + s1 + ch + k[i] + w[i];
            const uint32_t s0 = rotr(a, 2) ^ rotr(a, 13) ^ rotr(a, 22);
            const uint32_t maj = (a & b) ^ (a & c) ^ (b & c);
            const uint32_t t2 = s0 + maj;
            hh = g; g = f; f = e; e = d + t1; d = c; c = b; b = a; a = t1 + t2;
        }
        h[0] += a; h[1] += b; h[2] += c; h[3] += d;
        h[4] += e; h[5] += f; h[6] += g; h[7] += hh;
    }
    std::string out;
    for (uint32_t v : h) out += wiz::fmt("%08x", v);
    return out;
}

// The nX-U16 chain word of a gadget: [addr_lo, addr_hi, 0x30 | segment, variant].
std::vector<uint8_t> word(uint32_t addr, uint8_t variant = 0x30) {
    return seq({static_cast<int>(addr & 0xFF), static_cast<int>((addr >> 8) & 0xFF),
                static_cast<int>(0x30 | ((addr >> 16) & 0x0F)), static_cast<int>(variant)});
}

// The four bytes that follow a gadget word at `pos`.
std::vector<uint8_t> args_after(const std::vector<uint8_t>& bytes, const std::vector<uint8_t>& w) {
    return at(bytes, find_seq(bytes, w) + w.size(), 4);
}

const char* hello_source() {
    return "#rop\n"
           "#launcher common\n"
           "int main() {\n"
           "    print(0x30, 0x01, \"ROP ADDRESS\");\n"
           "    render();\n"
           "}\n";
}

// The retired direct "launcher chung" is no longer a production path; the
// launcher is always the RAC @section.launcher now.

}  // namespace

void wt::run_rop() {
    check("rop: source marker selects backend", wiz::source_is_rop(hello_source()));
    {
        // The direct key scanner is the cwapp `__key` loop without OS state.
        wiz::Assembler a("nX-U16/100");
        std::string src = "ORG 0\n" + wiz::rop_key_routine_asm();
        size_t rt = src.rfind("RT");
        src = src.substr(0, rt) + "B __key_halt\n__key_halt: B __key_halt\n";
        auto img = a.assemble(src);
        std::vector<uint8_t> rom(512, 0);
        for (const auto& kv : img) rom[kv.first] = kv.second;
        wiz::U8 pressed(rom, {wt::key_pair(40)}, "cwii", 0, 0);
        std::string why = pressed.run(5000);
        int got = pressed.r[0] | (pressed.r[1] << 8);
        check("rop: key() scanner returns the scan index",
              why.find("halt") != std::string::npos && got == 40,
              std::to_string(got) + " " + why);
        wiz::U8 idle(rom, {}, "cwii", 0, 0);
        std::string why2 = idle.run(5000);
        int none = idle.r[0] | (idle.r[1] << 8);
        check("rop: key() scanner returns -1 when no key is down",
              why2.find("halt") != std::string::npos && none == 0xFFFF,
              std::to_string(none) + " " + why2);
    }
    {
        const auto r = wiz::build_rop(
            "#rop\n#for 580\n#org 0xE9E0\n#launcher common\n"
            "int main() { key(); goto done; done: goto done; }\n", "580");
        wiz::Assembler a("nX-U16/100");
        auto img = a.assemble("ORG 0\n" + wiz::rop_key_routine_asm());
        std::vector<uint8_t> routine;
        uint32_t n = 0;
        for (const auto& kv : img) n = std::max(n, kv.first + 1);
        for (uint32_t i = 0; i < n; i++) routine.push_back(img.count(i) ? img[i] : 0);
        size_t off = find_seq(r.bytes, routine);
        std::vector<uint8_t> call_word = word(0xD730 + (uint32_t)off);
        check("rop: key() emits the direct matrix-scan routine",
              r.ok && off != kNoPos && has_seq(r.bytes, call_word) &&
                  r.log.find("__rop_key matrix scan") != std::string::npos,
              r.error.empty() ? r.log : r.error);
        const auto ex = wiz::build_rop(
            "#rop\n#for 580\n#org 0xE9E0\n#launcher common\n"
            "int main() { setlr(); setsfr(); screen_del();"
            " print(0x30, 0x01, \"KEY() MATRIX SCAN\"); render(); key();"
            " goto done; done: goto done; }\n", "580");
        check("rop: key() example compiles", ex.ok, ex.error);
        const auto alias = wiz::build_rop(
            "#rop\n#for 580\n#org 0xE9E0\n#launcher common\n"
            "int main() { key_scan(); read_key(); goto done; done: goto done; }\n", "580");
        check("rop: key() aliases compile", alias.ok, alias.error);
    }
    check("rop: #rop must be the exact directive token",
          !wiz::source_is_rop("#rop is not a thing\nint main() { }\n") &&
              !wiz::source_is_rop("// #rop\nint main() { }\n"));
    check("rop: #rop inside an inactive #if 0 is ignored",
          !wiz::source_is_rop("#if 0\n#rop\n#endif\nint main() { }\n"));

    // Cross-compiled with RAC/hdcompiler's equivalent low-level source.
    // The direct byte emitter is debug-only now; production ROP output comes
    // from the RSC -> RAC pipeline (tested below).
    const auto rac_equivalent = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { screen_del(); print(0x30, 0x01, \"HELLO ROP\"); "
        "render(); }\n", "580");
    const auto legacy_setup = wiz::build_rop(
        "#rop\n#org E9E0\nint main() { setlr_pc(); setsfr(); screen_del(); }\n", "580");
    check("rop: setlr_pc is the real setlr_pc gadget", legacy_setup.ok &&
          legacy_setup.bytes.size() >= 4 && legacy_setup.bytes[0] == 0xD0 &&
          legacy_setup.bytes[1] == 0x08 && legacy_setup.bytes[2] == 0x33);
    check("rop: 580 common launcher target is the input area",
          rac_equivalent.launcher_base == 0xD180 && rac_equivalent.base == 0xE9E0);

    const auto r580 = wiz::build_rop(hello_source(), "580");
    const size_t p580 = pool_offset(r580.bytes, "ROP ADDRESS");
    check("rop: 580 common build succeeds", r580.ok && !r580.bytes.empty());
    check("rop: 580 payload stays at injection address", r580.base == 0xE9E0);
    check("rop: 580 common launcher uses input area", r580.launcher_base == 0xD180);
    check("rop: 580 main payload uses RAC call tags",
          r580.bytes.size() >= 4 && r580.bytes[2] == 0x30 && r580.bytes[3] == 0x30,
          r580.bytes.size() >= 4 ? wiz::fmt("%02X %02X %02X %02X", r580.bytes[0], r580.bytes[1],
                                            r580.bytes[2], r580.bytes[3]) : "short");
    check("rop: 580 pointers target backup payload", p580 < r580.bytes.size() &&
                                                       has16(r580.bytes, 0xE9E0 + p580));
    check("rop: 580 pointers do not target copied execution address",
          p580 >= r580.bytes.size() || !has16(r580.bytes, 0xD730 + p580));

    // ---------------------------------------------------------------- segments
    // The third byte of a chain word carries the code segment of the gadget
    // address (0x30 | segment): printline lives at 0x23DC8, which is segment 2,
    // so it is called as "C8 3D 32 30".
    check("rop: printline carries the address segment",
          has_seq(rac_equivalent.bytes, seq({0xC8, 0x3D, 0x32, 0x30})) &&
              !has_seq(rac_equivalent.bytes, seq({0xC8, 0x3D, 0x30, 0x30})));
    check("rop: pop xr0 carries the address segment",
          has_seq(rac_equivalent.bytes, seq({0x34, 0x7B, 0x31, 0x30})));
    check("rop: setlr carries the address segment",
          has_seq(rac_equivalent.bytes, seq({0xA8, 0x9F, 0x30, 0x30})));
    check("rop: gadget at 0x33030 carries segment 3",
          has_seq(rac_equivalent.bytes, word(0x33030)) &&
              at(rac_equivalent.bytes, 28, 4) == seq({0x30, 0x30, 0x33, 0x30}),
          hex_of(at(rac_equivalent.bytes, 28, 4)));
    check("rop: chain words follow the community encoding",
          has_seq(rac_equivalent.bytes, word(0x09FA8)) &&
              has_seq(rac_equivalent.bytes, word(0x17B34)) &&
              has_seq(rac_equivalent.bytes, word(0x23DC8)) &&
              has_seq(rac_equivalent.bytes, word(0x0947E)) &&
              has_seq(rac_equivalent.bytes, word(0x33030)));

    // ---------------------------------------------------------------- print
    // print(pad, linepos, "text") -> pop xr0 [linepos, pad, adr_lo, adr_hi]
    const auto r_print = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                        "int main() { print(0x30, 0x21, \"PRINT\"); }\n", "580");
    const size_t pp = pool_offset(r_print.bytes, "PRINT");
    check("rop: print emits pop xr0", has_seq(r_print.bytes, seq({0x34, 0x7B, 0x31, 0x30})));
    check("rop: print argument block is [linepos, pad, adr_lo, adr_hi]",
          pp < r_print.bytes.size() &&
              args_after(r_print.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
                  seq({0x21, 0x30, static_cast<int>((0xE9E0 + pp) & 0xFF),
                       static_cast<int>(((0xE9E0 + pp) >> 8) & 0xFF)}),
          hex_of(args_after(r_print.bytes, seq({0x34, 0x7B, 0x31, 0x30}))));
    check("rop: print calls printline", has_seq(r_print.bytes, seq({0xC8, 0x3D, 0x32, 0x30})));

    // The string may also come first: print("text", pad, linepos).
    const auto r_print2 = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                         "int main() { print(\"PRINT2\", 0x30, 0x21); }\n", "580");
    const size_t pp2 = pool_offset(r_print2.bytes, "PRINT2");
    check("rop: print accepts the text first",
          pp2 < r_print2.bytes.size() &&
              args_after(r_print2.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
                  seq({0x21, 0x30, static_cast<int>((0xE9E0 + pp2) & 0xFF),
                       static_cast<int>(((0xE9E0 + pp2) >> 8) & 0xFF)}),
          hex_of(args_after(r_print2.bytes, seq({0x34, 0x7B, 0x31, 0x30}))));

    // ---------------------------------------------------------------- smallprint
    // print_small(font, linepos, "text") -> pop xr0 [font, linepos, adr]
    const auto r_small = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                         "int main() { print_small(0x0E, 0x11, \"SMALL\"); }\n", "580");
    const size_t ps = pool_offset(r_small.bytes, "SMALL");
    check("rop: print_small calls smallprint", has_seq(r_small.bytes, seq({0xCC, 0x3D, 0x32, 0x30})));
    check("rop: print_small argument block is [font, linepos, adr_lo, adr_hi]",
          ps < r_small.bytes.size() &&
              args_after(r_small.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
                  seq({0x0E, 0x11, static_cast<int>((0xE9E0 + ps) & 0xFF),
                       static_cast<int>(((0xE9E0 + ps) >> 8) & 0xFF)}),
          hex_of(args_after(r_small.bytes, seq({0x34, 0x7B, 0x31, 0x30}))));
    const auto r_small2 = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                          "int main() { print_small(\"SMALL2\", 0x0E, 0x11); }\n", "580");
    const size_t ps2 = pool_offset(r_small2.bytes, "SMALL2");
    check("rop: print_small accepts the text first",
          ps2 < r_small2.bytes.size() &&
              args_after(r_small2.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
                  seq({0x0E, 0x11, static_cast<int>((0xE9E0 + ps2) & 0xFF),
                       static_cast<int>(((0xE9E0 + ps2) >> 8) & 0xFF)}));

    // ---------------------------------------------------------------- line/rect
    // line(x1, y1, x2, y2) -> pop xr0 [x1, y1, x2, y2], then line_draw.
    const auto r_line = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                        "int main() { line(0x00, 0x10, 0xC0, 0x3F); }\n", "580");
    check("rop: line argument block is [x1, y1, x2, y2]",
          args_after(r_line.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
              seq({0x00, 0x10, 0xC0, 0x3F}),
          hex_of(args_after(r_line.bytes, seq({0x34, 0x7B, 0x31, 0x30}))));
    check("rop: line calls line_draw", has_seq(r_line.bytes, seq({0x62, 0x8E, 0x30, 0x30})));
    // The argument block comes before the call, never after it.
    {
        const size_t pop = find_seq(r_line.bytes, seq({0x34, 0x7B, 0x31, 0x30}));
        const size_t call = find_seq(r_line.bytes, seq({0x62, 0x8E, 0x30, 0x30}));
        check("rop: line arguments precede the call", pop != kNoPos && call != kNoPos &&
                                                       call == pop + 8,
              wiz::fmt("pop=%zu call=%zu", pop, call));
    }
    // rect(x, y, w, h) draws four line_draw edges: top, bottom, left, right.
    const auto r_rect = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                        "int main() { rect(0x05, 0x06, 0x07, 0x08); }\n", "580");
    {
        const std::vector<uint8_t> call = word(0x08E62);
        size_t count = 0;
        for (size_t i = 0; i + call.size() <= r_rect.bytes.size(); ++i)
            if (std::equal(call.begin(), call.end(), r_rect.bytes.begin() + (long)i)) ++count;
        check("rop: rect draws four line_draw edges", r_rect.ok && count == 4,
              wiz::fmt("%zu line_draw calls", count));
        check("rop: rect uses x+w and y+h for the far edges",
              has_seq(r_rect.bytes, seq({0x05, 0x06, 0x0C, 0x06})) &&
                  has_seq(r_rect.bytes, seq({0x05, 0x0E, 0x0C, 0x0E})) &&
                  has_seq(r_rect.bytes, seq({0x05, 0x06, 0x05, 0x0E})) &&
                  has_seq(r_rect.bytes, seq({0x0C, 0x06, 0x0C, 0x0E})),
              hex_of(r_rect.bytes));
    }

    // ---------------------------------------------------------------- bitmap
    // bitmap(x, y, w, h, "ff81...") -> pop xr0 [x, y, w, h], render_bitmap,
    // pop er0 with the bitmap address, then render.
    const auto r_bitmap = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { bitmap(0x0A, 0x0A, 0x08, 0x08, \"ff818181818181ff\"); }\n", "580");
    check("rop: bitmap argument block is [x, y, w, h]",
          args_after(r_bitmap.bytes, seq({0x34, 0x7B, 0x31, 0x30})) ==
              seq({0x0A, 0x0A, 0x08, 0x08}),
          hex_of(args_after(r_bitmap.bytes, seq({0x34, 0x7B, 0x31, 0x30}))));
    check("rop: bitmap calls render_bitmap", has_seq(r_bitmap.bytes, seq({0x48, 0x98, 0x30, 0x30})));
    check("rop: bitmap loads the address with pop er0",
          has_seq(r_bitmap.bytes, seq({0x02, 0x26, 0x31, 0x30})));
    check("rop: bitmap calls render afterwards", has_seq(r_bitmap.bytes, seq({0x7E, 0x94, 0x30, 0x30})));
    {
        const size_t pop = find_seq(r_bitmap.bytes, seq({0x34, 0x7B, 0x31, 0x30}));
        const size_t rb = find_seq(r_bitmap.bytes, seq({0x48, 0x98, 0x30, 0x30}));
        const size_t pe = find_seq(r_bitmap.bytes, seq({0x02, 0x26, 0x31, 0x30}));
        const size_t rn = find_seq(r_bitmap.bytes, seq({0x7E, 0x94, 0x30, 0x30}));
        check("rop: bitmap chain order is pop/args, render_bitmap, pop er0, render",
              pop != kNoPos && rb == pop + 8 && pe == rb + 4 && rn == pe + 6,
              wiz::fmt("pop=%zu render_bitmap=%zu pop_er0=%zu render=%zu", pop, rb, pe, rn));
    }
    // Space separated hex bytes are accepted as well.
    const auto r_bitmap2 = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { bitmap(1, 2, 8, 8, \"ff 81 81 ff\"); }\n", "580");
    check("rop: bitmap accepts space separated hex bytes",
          has_seq(r_bitmap2.bytes, seq({0xFF, 0x81, 0x81, 0xFF})));

    // ---------------------------------------------------------------- delay / pixel
    const auto r_delay = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                         "int main() { delay(0x1F40); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x12602);   // pop er0
        const size_t p = find_seq(r_delay.bytes, pop);
        check("rop: delay loads er0 before the delay gadget",
              p != kNoPos && at(r_delay.bytes, p + 4, 2) == seq({0x40, 0x1F}) &&
                  at(r_delay.bytes, p + 6, 4) == word(0x09F3C),
              hex_of(r_delay.bytes));
    }
    const auto r_pixel = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                         "int main() { pixel(0x0A, 0x14, 1); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x17B34);   // pop xr0
        const size_t p = find_seq(r_pixel.bytes, pop);
        check("rop: pixel argument block is [x, y, color, pad]",
              p != kNoPos && at(r_pixel.bytes, p + 4, 4) == seq({0x0A, 0x14, 0x01, 0x00}),
              hex_of(r_pixel.bytes));
        check("rop: pixel calls pixel_draw",
              has_seq(r_pixel.bytes, word(0x091FC)));
    }
    const auto r_shift = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                         "int main() { waitshift(); }\n", "580");
    check("rop: waitshift calls the waitshift gadget",
          has_seq(r_shift.bytes, word(0x23DDE)), hex_of(r_shift.bytes));

    // ---------------------------------------------------------------- number helpers
    const auto r_calc = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { calc_func(0xD947, 0xD92E); }\n", "580");
    {
        const size_t p = find_seq(r_calc.bytes, word(0x17B34));
        check("rop: calc_func passes [ptr, result] in xr0",
              p != kNoPos && at(r_calc.bytes, p + 4, 4) == seq({0x47, 0xD9, 0x2E, 0xD9}) &&
                  has_seq(r_calc.bytes, word(0x17922)),
              hex_of(r_calc.bytes));
    }
    const auto r_nts = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { num_to_str(0xD92E, 0xD947); }\n", "580");
    {
        const size_t p = find_seq(r_nts.bytes, word(0x17B34));
        check("rop: num_to_str passes [number, text] in xr0",
              p != kNoPos && at(r_nts.bytes, p + 4, 4) == seq({0x2E, 0xD9, 0x47, 0xD9}) &&
                  (has_seq(r_nts.bytes, word(0x279B8)) || has_seq(r_nts.bytes, word(0x279B6))),
              hex_of(r_nts.bytes));
    }

    // ---------------------------------------------------------------- memory
    const auto r_memcpy = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { memcpy(0xD630, 0xD184, 0x02FE); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x12DA8);   // pop qr8
        const size_t p = find_seq(r_memcpy.bytes, pop);
        check("rop: memcpy argument block is [dst, src, length, pad]",
              p != kNoPos && at(r_memcpy.bytes, p + 4, 8) ==
                                 seq({0x30, 0xD6, 0x84, 0xD1, 0xFE, 0x02, 0x00, 0x00}),
              hex_of(r_memcpy.bytes));
        check("rop: memcpy calls memcpy_length_rn/8",
              has_seq(r_memcpy.bytes, word(0x10F20)));
    }
    const auto r_strcpy = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { strcpy(0xD630, 0xD184); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x17B34);   // pop xr0
        const size_t p = find_seq(r_strcpy.bytes, pop);
        check("rop: strcpy argument block is [dst, src]",
              p != kNoPos && at(r_strcpy.bytes, p + 4, 4) == seq({0x30, 0xD6, 0x84, 0xD1}),
              hex_of(r_strcpy.bytes));
        check("rop: strcpy calls BL strcpy", has_seq(r_strcpy.bytes, word(0x203CC)));
    }
    const auto r_strcat = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { str_cat(0xD100, 0xD120); }\n", "580");
    {
        const size_t p = find_seq(r_strcat.bytes, word(0x17B34));
        check("rop: str_cat loads destination/source and calls the BL gadget",
              r_strcat.ok && p != kNoPos && at(r_strcat.bytes, p + 4, 4) ==
                  seq({0x00, 0xD1, 0x20, 0xD1}) && has_seq(r_strcat.bytes, word(0x203E0)),
              r_strcat.error);
    }
    const auto r_strlen = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { str_len(0xD100); }\n", "580");
    {
        const size_t p = find_seq(r_strlen.bytes, word(0x12602));
        check("rop: str_len loads ER0 before calling strlen",
              r_strlen.ok && p != kNoPos && at(r_strlen.bytes, p + 4, 2) == seq({0x00, 0xD1}) &&
                  has_seq(r_strlen.bytes, word(0x29A2C)),
              r_strlen.error);
    }
    const auto r_setb = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { set_byte(0xD138, 0x01); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x17B34);
        const size_t p = find_seq(r_setb.bytes, pop);
        check("rop: set_byte argument block is [addr, value, pad]",
              p != kNoPos && at(r_setb.bytes, p + 4, 4) == seq({0x38, 0xD1, 0x01, 0x00}),
              hex_of(r_setb.bytes));
        check("rop: set_byte calls [er0]=r2", has_seq(r_setb.bytes, word(0x203D2)));
    }
    const auto r_setw = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { set_word(0xD138, 0x1234); }\n", "580");
    {
        const std::vector<uint8_t> pop = word(0x17B34);
        const size_t p = find_seq(r_setw.bytes, pop);
        check("rop: set_word argument block is [addr, value]",
              p != kNoPos && at(r_setw.bytes, p + 4, 4) == seq({0x38, 0xD1, 0x34, 0x12}),
              hex_of(r_setw.bytes));
        check("rop: set_word calls [er0]=er2,rt", has_seq(r_setw.bytes, word(0x139D8)));
    }
    const auto r_addw = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { add_word(0xF039, 0x0102); }\n", "580");
    {
        const size_t p2 = find_seq(r_addw.bytes, word(0x18974));   // pop er2
        const size_t p8 = find_seq(r_addw.bytes, word(0x0A8A6));   // pop er8
        check("rop: add_word loads the delta into er2 and the address into er8",
              p2 != kNoPos && p8 == p2 + 6 &&
                  at(r_addw.bytes, p2 + 4, 2) == seq({0x02, 0x01}) &&
                  at(r_addw.bytes, p8 + 4, 2) == seq({0x39, 0xF0}),
              hex_of(r_addw.bytes));
        check("rop: add_word calls [er8]+=er2,pop xr8 and pops xr8",
              has_seq(r_addw.bytes, word(0x09CA0)) &&
                  at(r_addw.bytes, find_seq(r_addw.bytes, word(0x09CA0)) + 4, 4) ==
                      seq({0x30, 0x30, 0x30, 0x30}));
    }

    // ---------------------------------------------------------------- keytable
    const auto r_keys = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() {\n"
        "  getkey();\n"
        "  keytable(0x0480, up, 0x0840, down, 0x0000, loop);\n"
        "up: print(0x30, 0x21, \"UP\"); render(); goto loop;\n"
        "down: print(0x30, 0x31, \"DOWN\"); render(); goto loop;\n"
        "loop: delay(0x40); goto loop;\n"
        "}\n", "580");
    // Community raw pattern (trex.asm):
    //   er0 = adr(key); getkey; pop er0; key: 00 00
    const size_t pe = find_seq(r_keys.bytes, word(0x12602));
    const size_t gk = find_seq(r_keys.bytes, word(0x2F5EA));
    check("rop: getkey uses the raw 2F5EA entry and an inline slot",
          r_keys.ok && pe != kNoPos && gk != kNoPos && gk == pe + 4 + 2 &&
              at(r_keys.bytes, gk + 4, 4) == word(0x09FA8) &&  // setlr
              at(r_keys.bytes, gk + 8, 4) == word(0x12602) &&  // pop er0
              at(r_keys.bytes, gk + 12, 2) == seq({0x00, 0x00}),
          wiz::fmt("pop_er0=%zu getkey=%zu", pe, gk));
    {
        const size_t ea = find_seq(r_keys.bytes, word(0x1EC0C));   // pop ea
        const size_t cmp = find_seq(r_keys.bytes, word(0x09C20));
        const size_t get = find_seq(r_keys.bytes, word(0x1C64A));
        const size_t sp = find_seq(r_keys.bytes, word(0x21F74));
        check("rop: keytable loads the table and runs cmp_ea on ER0",
              gk != kNoPos && ea == gk + 14 && cmp == ea + 6 &&
                  get == cmp + 4 && sp == get + 12 &&
                  at(r_keys.bytes, get + 4, 4) == word(0x09FA8) &&
                  at(r_keys.bytes, get + 8, 4) == word(0x0A05C) &&
                  at(r_keys.bytes, get + 12, 4) == word(0x21F74),
              wiz::fmt("getkey=%zu pop_ea=%zu cmp=%zu er6=%zu sp=%zu", gk, ea, cmp, get, sp));
        check("rop: keytable table contains the key words",
              has_seq(r_keys.bytes, seq({0x80, 0x04})) &&
                  has_seq(r_keys.bytes, seq({0x40, 0x08})) &&
                  has_seq(r_keys.bytes, seq({0x00, 0x00})));
        check("rop: keytable reports the entries",
              r_keys.log.find("keytable: 3 entries") != std::string::npos, r_keys.log);
        const auto r_no_default = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() {\n"
            "  getkey();\n"
            "  keytable(0x0480, up);\n"
            "up: delay(0x40); goto up;\n"
            "}\n", "580");
        check("rop: keytable warns when the 0x0000 default is missing",
              r_no_default.log.find("W005") != std::string::npos, r_no_default.log);
        // The table is part of the payload and is copied with the code, so its
        // address uses the execution address (home), right behind the final brk.
        const size_t brk = find_seq(r_keys.bytes, word(0x33030));
        uint32_t table_addr = 0;
        if (ea != kNoPos && ea + 6 <= r_keys.bytes.size())
            table_addr = (uint32_t)r_keys.bytes[ea + 4] |
                         ((uint32_t)r_keys.bytes[ea + 5] << 8);
        check("rop: keytable address points into the execution copy",
              brk != kNoPos && table_addr == 0xD730 + (uint32_t)brk + 4,
              wiz::fmt("table=%04X expected=%04X", table_addr,
                       0xD730 + (uint32_t)brk + 4));
    }
    {
        // T1: the FCxx -> raw conversion follows the ROM table
        // (bank0 0x7B0E/0x83DA): FC1C=UP, FC1D=DOWN, FC1E=RIGHT, FC1F=LEFT.
        const auto fc = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { getkey();\n"
            "  keytable(0xFC1C, up, 0xFC1D, down, 0xFC1E, right, 0xFC1F, left,\n"
            "           0x0000, loop);\n"
            "up: goto loop;\ndown: goto loop;\nright: goto loop;\nleft: goto loop;\n"
            "loop: goto loop;\n}\n", "580");
        check("rop: FC1C/FC1D/FC1E/FC1F map to UP/DOWN/RIGHT/LEFT",
              fc.ok && has_seq(fc.bytes, seq({0x80, 0x04})) &&
                  has_seq(fc.bytes, seq({0x40, 0x08})) &&
                  has_seq(fc.bytes, seq({0x80, 0x08})) &&
                  has_seq(fc.bytes, seq({0x40, 0x04})),
              fc.error);
    }
    {
        // T2: the 580 getkey clears the inline slot at run time before reading.
        const auto r = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { getkey(); goto done; done: goto done; }\n", "580");
        const size_t px = find_seq(r.bytes, word(0x17B34));  // pop xr0
        const size_t gk = find_seq(r.bytes, word(0x2F5EA));  // getkey ROP entry
        bool clear_ok = false;
        if (px != kNoPos && gk != kNoPos && px + 22 <= r.bytes.size()) {
            clear_ok = at(r.bytes, px + 4, 2) == at(r.bytes, px + 16, 2) &&
                       at(r.bytes, px + 6, 2) == seq({0x00, 0x00}) &&
                       at(r.bytes, px + 8, 4) == word(0x139D8) &&  // [er0]=er2,rt
                       at(r.bytes, px + 12, 4) == word(0x12602) && // pop er0
                       gk == px + 18;
        }
        check("rop: 580 getkey clears the inline slot at run time", clear_ok,
              wiz::fmt("pop_xr0=%zu getkey=%zu", px, gk));
    }
    {
        // T3: getscancode uses the BL ENTER entry 1:F24E, not 1:F24C.
        const auto sc = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { getscancode(); goto done; done: goto done; }\n", "580");
        check("rop: getscancode uses the ROP entry 1F24E",
              sc.ok && has_seq(sc.bytes, word(0x1F24E)) &&
                  !has_seq(sc.bytes, word(0x1F24C)),
              sc.error);
        check("rop: getkey uses the ROP entry 2F5EA",
              r_keys.ok && has_seq(r_keys.bytes, word(0x2F5EA)) &&
                  !has_seq(r_keys.bytes, word(0x2F5E8)),
              hex_of(r_keys.bytes));
    }
    {
        const std::string cwiz =
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { screen_del(); print(0x30, 0x01, \"HELLO ROP\"); render(); }\n";
        const std::string wiz_src =
            "#rop\nfor 580\n#org E9E0\n#launcher common\n"
            "def main():\n    screen_del()\n    print(0x30, 0x01, \"HELLO ROP\")\n    render()\n";
        const auto c = wiz::build_rop(cwiz, "580", "cwiz");
        const auto w = wiz::build_rop(wiz_src, "580", "wiz");
        check("rop: Wiz and CWiz syntaxes emit the same RAC chain",
              c.ok && w.ok && c.bytes == w.bytes && c.launcher == w.launcher,
              w.error.empty() ? hex_of(w.bytes) : w.error);

        const auto alias = wiz::build_rop(
            "#rop\n#for 580\nint main() { getscancode_nodelay(); }\n", "580");
        const auto short_alias = wiz::build_rop(
            "#rop\n#for 580\nint main() { get_key(); }\n", "580");
        check("rop: getkey aliases use the nonblocking inline-slot ABI",
              alias.ok && short_alias.ok && alias.bytes == short_alias.bytes,
              alias.error.empty() ? alias.log : alias.error);
        const auto render = wiz::build_rop("#rop\n#for 580\nint main() { render(); }\n", "580");
        const auto flip = wiz::build_rop("#rop\n#for 580\nint main() { flip(); }\n", "580");
        check("rop: flip aliases the display render gadget", render.ok && flip.ok &&
                  render.bytes == flip.bytes,
              flip.error);
    }
    {
        const std::string src =
            "#rop\n#for 580\nint main() { print(0x30, 0x01, \"580\"); }\n"
            "----\n#for 880\nint main() { print(0x30, 0x01, \"880\"); }\n";
        const auto r580_section = wiz::build_rop(src, "580");
        const auto r880_section = wiz::build_rop(src, "880");
        check("rop: target sections select only the matching ROP body",
              r580_section.ok && r880_section.ok &&
                  pool_offset(r580_section.bytes, "580") < r580_section.bytes.size() &&
                  pool_offset(r580_section.bytes, "880") == r580_section.bytes.size() &&
                  pool_offset(r880_section.bytes, "880") < r880_section.bytes.size() &&
                  pool_offset(r880_section.bytes, "580") == r880_section.bytes.size());

        const auto bad_getkey = wiz::build_rop(
            "#rop\n#for 580\nint main() { getkey(1); }\n", "580");
        check("rop: invalid getkey arguments are diagnosed", !bad_getkey.ok &&
                  bad_getkey.error.find("takes no arguments") != std::string::npos,
              bad_getkey.error);
        const auto bad_if = wiz::build_rop(
            "#rop\n#for 580\nint main() { if (1 < 2) { render(); } }\n", "580");
        // Literal-only conditions are folded and remain legal; a variable condition
        // is rejected rather than compiled as an unconditional branch.
        const auto dynamic_if = wiz::build_rop(
            "#rop\n#for 580\nint main() { if (flag) { render(); } }\n", "580");
        check("rop: dynamic control flow is rejected instead of miscompiled",
              bad_if.ok && !dynamic_if.ok &&
                  dynamic_if.error.find("dynamic if conditions") != std::string::npos,
              dynamic_if.error);
        const auto no_880_table = wiz::build_rop(
            "#rop\n#for 880\nint main() { getkey(); keytable(0x0480, up, 0, up); up: render(); }\n", "880");
        check("rop: unsupported 880 keytable reports a target-specific error",
              !no_880_table.ok && no_880_table.error.find("not supported") != std::string::npos,
              no_880_table.error);
    }

    // ---------------------------------------------------------------- branch target
    // Branch gadgets pop PC from "label - 2", so both goto and key tables
    // store a biased address.
    const auto r_jump = wiz::build_rop(
        "#rop\n#for 580\n#org E9E0\n#launcher common\n"
        "int main() { goto done; done: render(); }\n", "580");
    {
        const size_t pop = find_seq(r_jump.bytes, word(0x13AB0));   // pop er6
        const size_t rn = find_seq(r_jump.bytes, word(0x0947E));    // render
        uint32_t target = 0;
        if (pop != kNoPos && pop + 6 <= r_jump.bytes.size())
            target = (uint32_t)r_jump.bytes[pop + 4] |
                     ((uint32_t)r_jump.bytes[pop + 5] << 8);
        check("rop: goto target is label - 2",
              pop != kNoPos && rn != kNoPos && target == 0xD730 + (uint32_t)rn - 2,
              wiz::fmt("target=%04X expected=%04X", target, 0xD730 + (uint32_t)rn - 2));
    }
    {
        const auto dup = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { up: render(); up: render(); }\n", "580");
        check("rop: duplicate label is an error",
              !dup.ok && dup.error.find("duplicate label 'up'") != std::string::npos,
              dup.error);
    }
    {
        const auto undef = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { goto nowhere; render(); }\n", "580");
        check("rop: undefined goto label is an error",
              !undef.ok && undef.error.find("undefined label 'nowhere'") != std::string::npos,
              undef.error);
    }
    {
        const auto dupg = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int a; int a; int main() { render(); }\n", "580");
        check("rop: duplicate global is an error",
              !dupg.ok && dupg.error.find("duplicate global 'a'") != std::string::npos,
              dupg.error);
    }
    {
        const auto bad_dir = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#lauchr common\n"
            "int main() { render(); }\n", "580");
        check("rop: unknown directive is an error with a suggestion",
              !bad_dir.ok && bad_dir.error.find("unknown ROP directive '#lauchr'") !=
                                  std::string::npos &&
                  bad_dir.error.find("'#launcher'") != std::string::npos,
              bad_dir.error);
    }
    {
        const auto dupf = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "void f() { render(); }\nvoid f() { render(); }\n"
            "int main() { f(); }\n", "580");
        check("rop: duplicate function is an error",
              !dupf.ok && dupf.error.find("duplicate function 'f'") != std::string::npos,
              dupf.error);
    }

    // ---------------------------------------------------------------- 880
    const auto r880 = wiz::build_rop(hello_source(), "880");
    const size_t p880 = pool_offset(r880.bytes, "ROP ADDRESS");
    check("rop: 880 common build succeeds", r880.ok && !r880.bytes.empty());
    check("rop: 880 payload stays at execution address", r880.base == 0xE330);
    check("rop: 880 common launcher uses input area", r880.launcher_base == 0x9268);
    const auto r880_key = wiz::build_rop(
        "#rop\n#for 880\n#org E330\n#launcher common\nint main() { getkey(); }\n", "880");
    check("rop: 880 getkey uses its own gadget with an inline word slot",
          r880_key.ok && has_seq(r880_key.bytes, word(0x47C9C)) &&
              has_seq(r880_key.bytes, word(0x13B92)) &&
              r880_key.log.find("inline KI/KO slot") != std::string::npos,
          r880_key.error);
    check("rop: 880 main payload uses RAC call tags",
          r880.bytes.size() >= 4 && r880.bytes[2] == 0x30 && r880.bytes[3] == 0x30,
          r880.bytes.size() >= 4 ? wiz::fmt("%02X %02X %02X %02X", r880.bytes[0], r880.bytes[1],
                                            r880.bytes[2], r880.bytes[3]) : "short");
    check("rop: 880 pointers target in-place payload", p880 < r880.bytes.size() &&
                                                       has16(r880.bytes, 0xE330 + p880));
    // The 880 has no printline: print falls back to line_print (0x395A6,
    // segment 3).
    check("rop: 880 print falls back to line_print",
          has_seq(r880.bytes, seq({0xA6, 0x95, 0x33, 0x30})) &&
              !has_seq(r880.bytes, seq({0xC8, 0x3D, 0x32, 0x30})));
    const auto r880_small = wiz::build_rop("#rop\n#for 880\n#org E9E0\n#launcher common\n"
                                            "int main() { print_small(0x0E, 0x11, \"SMALL\"); }\n", "880");
    check("rop: 880 print_small uses the 880 smallprint",
          has_seq(r880_small.bytes, seq({0xC2, 0xFA, 0x31, 0x30})));
    const auto r880_line = wiz::build_rop("#rop\n#for 880\n#org E9E0\n#launcher common\n"
                                          "int main() { line(0, 1, 2, 3); }\n", "880");
    check("rop: 880 line uses the 880 line_draw",
          has_seq(r880_line.bytes, seq({0xFA, 0x9C, 0x30, 0x30})) &&
              has_seq(r880_line.bytes, seq({0x38, 0x64, 0x31, 0x30})));
    const auto r880_bitmap = wiz::build_rop(
        "#rop\n#for 880\n#org E9E0\n#launcher common\n"
        "int main() { bitmap(1, 2, 8, 8, \"ff8181ff\"); }\n", "880");
    check("rop: 880 bitmap uses the 880 gadgets",
          has_seq(r880_bitmap.bytes, seq({0x60, 0x7E, 0x30, 0x30})) &&
              has_seq(r880_bitmap.bytes, seq({0x58, 0x89, 0x31, 0x30})));
    // The launcher bytes themselves come from RAC now; the direct build only
    // records where the launcher goes.
    check("rop: 880 common launcher stays in the input area",
          r880.launcher_base == 0x9268, wiz::fmt("%04X", r880.launcher_base));

    // ---------------------------------------------------------------- custom launcher
    const auto r_custom = wiz::build_rop("#rop\n#for 580\n#org E9E0\n"
                                         "#launcher common long D800 D900\n"
                                         "int main() { print(0x30, 0x01, \"CUSTOM\"); }\n",
                                         "580");
    const size_t p_custom = pool_offset(r_custom.bytes, "CUSTOM");
    check("rop: custom common backup is the write address",
          r_custom.ok && r_custom.base == 0xD800);
    check("rop: custom common pointers target backup address",
          r_custom.ok && p_custom < r_custom.bytes.size() &&
              has16(r_custom.bytes, 0xD800 + p_custom));

    const auto rsimple = wiz::build_rop("#rop\n#launcher simple\nint main() { render(); }\n", "580");
    check("rop: simple launcher remains in-place", rsimple.ok && rsimple.base == 0xE9E0 &&
                                                        rsimple.launcher_simple);

    // ---------------------------------------------------------------- guide primitives
    {
        const auto shift = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { waitshift(); }\n", "580");
        const auto alias = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { wait_shift(); }\n", "580");
        check("rop: wait_shift aliases waitshift", shift.ok && alias.ok &&
                  shift.bytes == alias.bytes && has_seq(shift.bytes, word(0x23DDE)),
              alias.error.empty() ? hex_of(alias.bytes) : alias.error);

        const auto striped = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { wait_shift_striped(); }\n", "580");
        check("rop: wait_shift_striped calls waitshift_striped",
              striped.ok && has_seq(striped.bytes, word(0x23DDA)), striped.error);

        const auto code = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { getkeycode(); }\n", "580");
        check("rop: getkeycode uses the raw key entry",
              code.ok && has_seq(code.bytes, word(0x2F5EA)),
              code.error.empty() ? hex_of(code.bytes) : code.error);
    }
    {
        // The shape of the community guide, written in CWiz: SHIFT-gated
        // Vietnamese text, a bitmap, a line, then arrow-key dispatch.
        const auto guide = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() {\n"
            "  setlr(); setsfr(); screen_del();\n"
            "  waitshift();\n"
            "  print(0x30, 0x01, \"Mẹ các bạn béo   \");\n"
            "  print(0x30, 0x11, \"CUỘC SỐNG        \");\n"
            "  render();\n"
            "  waitshift();\n"
            "  bitmap(0x20, 0x20, 16, 16, \"0007000F001F003E007C60F871F03BE01FC01F800F001F803BC0F1E0E060E000\");\n"
            "  line(0, 0, 191, 63);\n"
            "  render();\n"
            "  goto keys;\n"
            "up: print(0x30, 0x21, \"UP\"); render(); goto keys;\n"
            "down: print(0x30, 0x21, \"DOWN\"); render(); goto keys;\n"
            "left: print(0x30, 0x21, \"LEFT\"); render(); goto keys;\n"
            "right: print(0x30, 0x21, \"RIGHT\"); render(); goto keys;\n"
            "keys:\n"
            "  getkey();\n"
            "  keytable(0x0480, up, 0x0840, down, 0x0440, left, 0x0880, right, 0x0000, keys);\n"
            "}\n", "580");
        check("rop: guide example builds", guide.ok, guide.error);
        check("rop: guide example uses the display gadgets",
              has_seq(guide.bytes, word(0x23DDE)) && has_seq(guide.bytes, word(0x09848)) &&
                  has_seq(guide.bytes, word(0x08E62)) && has_seq(guide.bytes, word(0x0947E)),
              hex_of(guide.bytes));
        check("rop: guide example encodes Vietnamese as F4 glyphs",
              has_seq(guide.bytes, seq({0xF4})), hex_of(guide.bytes));
        check("rop: guide example keytable has the arrow scancodes",
              has_seq(guide.bytes, seq({0x80, 0x04})) &&
                  has_seq(guide.bytes, seq({0x40, 0x08})) &&
                  has_seq(guide.bytes, seq({0x40, 0x04})) &&
                  has_seq(guide.bytes, seq({0x80, 0x08})),
              guide.log);
        check("rop: guide example reports five keytable entries",
              guide.log.find("keytable: 5 entries") != std::string::npos, guide.log);
    }

    // ---------------------------------------------------------------- payload size
    const std::string big_text(900, 'X');
    const auto r_big = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common\n#nopad\n"
                                       "int main() { print(0x30, 0x01, \"" + big_text + "\"); }\n",
                                       "580");
    check("rop: oversized payload warns about the launcher length code",
          r_big.ok && r_big.log.find("payload too large for launcher length code") !=
                          std::string::npos,
          r_big.log);
    const auto r_big_long = wiz::build_rop("#rop\n#for 580\n#org E9E0\n#launcher common long\n#nopad\n"
                                            "int main() { print(0x30, 0x01, \"" + big_text + "\"); }\n",
                                            "580");
    check("rop: long launcher length code accepts a bigger payload",
          r_big_long.ok && r_big_long.log.find("payload too large for launcher length code") ==
                               std::string::npos,
          r_big_long.log);

    // ---------------------------------------------------------------- listing
    // The .asm listing is written as a source in the community ROP style:
    // `lbl` blocks, gadget mnemonics, `hex` data and `adr(...)` references.
    check("rop: listing shows the setlr gadget",
          rac_equivalent.log.find("    setlr") != std::string::npos &&
              rac_equivalent.log.find("# 09FA8") != std::string::npos,
          rac_equivalent.log);
    check("rop: listing shows the pop gadget and its string pointer",
          rac_equivalent.log.find("    pop xr0") != std::string::npos &&
              rac_equivalent.log.find("hex 01 30") != std::string::npos &&
              rac_equivalent.log.find("eval(adr(str_1)+dist.main)") != std::string::npos,
          rac_equivalent.log);
    check("rop: listing shows the printline gadget",
          rac_equivalent.log.find("    printline") != std::string::npos &&
              rac_equivalent.log.find("# 23DC8") != std::string::npos,
          rac_equivalent.log);
    check("rop: listing declares the section and the injection address",
          rac_equivalent.log.find("@section.main at 0xd730 backup 0xe9e0") !=
                  std::string::npos &&
              rac_equivalent.log.find("injected @ E9E0") != std::string::npos &&
              rac_equivalent.log.find("executed @ D730") != std::string::npos,
          rac_equivalent.log);
    check("rop: listing labels the function and the string pool",
          rac_equivalent.log.find("lbl main") != std::string::npos &&
              rac_equivalent.log.find("lbl str_1") != std::string::npos &&
              rac_equivalent.log.find("\"HELLO ROP\"") != std::string::npos,
          rac_equivalent.log);
    check("rop: listing spells key table entries and targets like the sources",
          r_keys.log.find("lbl keytable_1") != std::string::npos &&
              r_keys.log.find("KEY_UP") != std::string::npos &&
              r_keys.log.find("adr(up) - 2") != std::string::npos,
          r_keys.log);

    // ---------------------------------------------------------------- RAC source
    // --emit-rsc writes a real RAC source: sections, labels, mnemonics,
    // string literals and eval(adr(...)) references.
    {
        std::string err;
        const std::string rsc = wiz::rop_to_rsc(rac_equivalent, err);
        check("rop: --emit-rsc emits a RAC main section",
              err.empty() && rsc.find("@section.main at 0xd730 backup 0xe9e0") !=
                                std::string::npos,
              err);
        check("rop: --emit-rsc uses RAC mnemonics",
              rsc.find("    setlr") != std::string::npos &&
                  rsc.find("    setsfr") != std::string::npos &&
                  rsc.find("    buffer_clear") != std::string::npos &&
                  rsc.find("    printline") != std::string::npos &&
                  rsc.find("    render.ddd4") != std::string::npos &&
                  rsc.find("    pop xr0") != std::string::npos,
              rsc);
        check("rop: --emit-rsc uses string literals and eval(adr()) pointers",
              rsc.find("\"HELLO~ROP\"") != std::string::npos &&
                  rsc.find("eval(adr(str_1)+dist.main)") != std::string::npos,
              rsc);
        check("rop: --emit-rsc always emits the RAC launcher",
              rsc.find("@section.launcher at 0xd180") != std::string::npos &&
                  rsc.find("    hex fd 24 30 30") != std::string::npos &&
                  rsc.find("    setlr\n") != std::string::npos &&
                  rsc.find("    setsfr\n") != std::string::npos &&
                  rsc.find("pr_org(main), pr_backup(main)") != std::string::npos &&
                  rsc.find("call 09451") != std::string::npos &&
                  rsc.find("hex fe 01") != std::string::npos,
              rsc);
        std::string err2;
        const auto simple = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher simple\nint main() { render(); }\n", "580");
        const std::string rsc_simple = wiz::rop_to_rsc(simple, err2);
        check("rop: #launcher simple emits the RAC stub",
              rsc_simple.find("    pop er14") != std::string::npos &&
                  rsc_simple.find("    eval(pr_org(main) - 2)") != std::string::npos &&
                  rsc_simple.find("    sp = er14, pop er14") != std::string::npos,
              rsc_simple);
    }

    // ---------------------------------------------------------------- keytable4 ER4 base
    // The 0x1939E pivot pops PC from [ER4 + 0x32 + 4 + 8] = [ER4 + 62].
    // A high-level chain has no launcher `pop xr4` preamble, so keytable4 must
    // establish ER4 = execution base itself before the pivot.
    {
        const auto wide = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() {\n"
            "  getkey();\n"
            "  keytable4(0x0480, 0x0000, 0x0000, up, 0x0000, 0x0000, 0x0000, loop);\n"
            "up: render(); goto loop;\n"
            "loop: goto loop;\n"
            "}\n", "580");
        check("rop: keytable4 builds with an ER4 base", wide.ok, wide.error);
        const size_t pop_er4 = find_seq(wide.bytes, word(0x250A6));
        const size_t pivot = find_seq(wide.bytes, word(0x1939E));
        check("rop: keytable4 establishes ER4 before the 1939E pivot",
              wide.ok && pop_er4 != kNoPos && pivot != kNoPos && pop_er4 < pivot &&
                  at(wide.bytes, pop_er4 + 4, 2) == seq({0x30, 0xD7}),
              wiz::fmt("pop_er4=%zu pivot=%zu", pop_er4, pivot));
        check("rop: keytable4 still uses 1C2C0 and adr_of[-62] targets",
              wide.ok && has_seq(wide.bytes, word(0x1C2C0)) &&
                  wide.log.find("ER4 base [D730]") != std::string::npos,
              wide.log);

        std::string err3;
        const std::string wide_rsc = wiz::rop_to_rsc(wide, err3);
        const bool er4_line =
            wide_rsc.find("    er4 = eval(adr(main) + dist.main)") != std::string::npos ||
            (wide_rsc.find("    pop er4") != std::string::npos &&
             wide_rsc.find("hex 30 d7") != std::string::npos);
        check("rop: keytable4 RAC source sets ER4 from the execution base",
              err3.empty() && er4_line &&
                  (wide_rsc.find("    sp = er4, sp+=32h, pop xr4, pop qr8") !=
                       std::string::npos ||
                   wide_rsc.find("call 1939e") != std::string::npos) &&
                  (wide_rsc.find("adr_of [-62] up") != std::string::npos ||
                   wide_rsc.find("eval(adr(up) - 62)") != std::string::npos),
              wide_rsc);
    }

    // ---------------------------------------------------------------- loop-safe key read
    // The OS overwrites the execution copy at D730 while it services the
    // blocking key read.  A looping ROP program must refresh it on every
    // iteration, and `loop_restore` must repair LR before looping back
    // (`restore`'s `di, rt` returns through a stale LR and leaves the chain).
    {
        const auto looping = wiz::build_rop(
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int k;\n"
            "void main() {\n"
            "  setlr(); setsfr();\n"
            "read_input:\n"
            "  restore_payload();\n"
            "  k = getscankey();\n"
            "  keytable(0x0480, up, 0x0000, restore);\n"
            "up: render(); goto restore;\n"
            "restore:\n"
            "  loop_restore();\n"
            "}\n", "580");
        check("rop: loop-safe key read builds", looping.ok, looping.error);
        std::string err4;
        const std::string loop_rsc = wiz::rop_to_rsc(looping, err4);
        size_t copies = 0, pos = 0;
        while ((pos = loop_rsc.find("51 94 30 30", pos)) != std::string::npos) {
            ++copies;
            pos += 11;
        }
        check("rop: loop-safe key read refreshes the payload each iteration",
              looping.ok && err4.empty() && copies >= 2 &&
                  (loop_rsc.find("sp = er14, pop er14") != std::string::npos ||
                   loop_rsc.find("call 20d60") != std::string::npos) &&
                  (loop_rsc.find("adr(read_input) - 0x2") != std::string::npos ||
                   loop_rsc.find("adr(read_input) - 2") != std::string::npos),
              wiz::fmt("copies=%zu %s", copies, err4.c_str()));
        size_t gadgets = 0;
        for (size_t i = 0; i + 4 <= looping.bytes.size(); ++i)
            if (looping.bytes[i] == 0x51 && looping.bytes[i + 1] == 0x94 &&
                looping.bytes[i + 2] == 0x00 || looping.bytes[i + 2] == 0x30)
                ++gadgets;
        check("rop: loop-safe payload contains both memcpy refresh words",
              looping.ok && gadgets >= 2,
              wiz::fmt("09451 words=%zu", gadgets));
    }

    // ---------------------------------------------------------------- raw-rsc
    {
        std::string raw, err;
        const std::string src = "#rop\n#for 580\n#org E9E0\n#launcher common\n"
                                "#raw-rsc {\n"
                                "@section.main at 0xd730 backup 0xe9e0\n"
                                "lbl start\n    hex 00\n"
                                "@section.launcher at 0xd180\n    hex 00\n"
                                "}\n";
        check("rop: #raw-rsc is extracted",
              wiz::extract_raw_rsc(src, raw, err) && raw.find("lbl start") != std::string::npos,
              err);
        std::string rsc_err;
        const std::string rsc = wiz::rop_source_to_rsc(src, "580", "cwiz", rsc_err);
        check("rop: #raw-rsc becomes the RAC source verbatim",
              rsc.find("@section.main at 0xd730") != std::string::npos &&
                  rsc.find("lbl start") != std::string::npos,
              rsc_err);
        const std::string bad = "#rop\n#for 580\n#raw-rsc {\n"
                                "@section.main at 0xd730 backup 0xe9e0\n}\n";
        const std::string bad_rsc = wiz::rop_source_to_rsc(bad, "580", "cwiz", rsc_err);
        check("rop: #raw-rsc validates the launcher address",
              bad_rsc.empty() && rsc_err.find("launcher") != std::string::npos, rsc_err);
    }

    // RAC is mandatory: no direct fallback and no image on failure.
    {
        const std::string rsc_path =
            (std::filesystem::current_path() / "rop-missing-rac.rsc").string();
        const auto rr = wiz::build_rop_rac(hello_source(), "580", "cwiz", rsc_path,
                                           "/nonexistent/rac.py");
        check("rop: missing RAC is a hard error (no direct fallback)",
              !rr.ok && rr.payload.empty() && rr.launcher.empty() &&
                  rr.error.find("fetch_rac.sh") != std::string::npos,
              rr.error);
        std::error_code ec;
        std::filesystem::remove(rsc_path, ec);
    }

    // RAC discovery: the environment wins, so a Finder-launched app can be
    // pointed at a checkout without relying on the bundle's working directory.
    {
        const char* previous = std::getenv("RAC_COMPILER");
        const std::string saved = previous ? previous : "";
        const std::string override_path = "/nonexistent/rac-from-env.py";
        setenv("RAC_COMPILER", override_path.c_str(), 1);
        check("rop: RAC_COMPILER overrides RAC discovery",
              wiz::default_rac_path() == override_path, wiz::default_rac_path());
        if (previous)
            setenv("RAC_COMPILER", saved.c_str(), 1);
        else
            unsetenv("RAC_COMPILER");
    }

    // ---------------------------------------------------------------- RAC goldens
    // The payloads are now the RAC compiler's bytes.  These hashes pin the
    // emitted sources for the committed examples; the first entry is the
    // verified arrow-keys program and must never change.
    {
        const std::string rac = wiz::default_rac_path();
        if (!wiz::rac_available(rac)) {
            std::printf("NOTE rop: RAC compiler not found at %s; skipping the RAC "
                        "golden tests (tools/fetch_rac.sh)\n",
                        rac.c_str());
        } else {
            struct Golden {
                const char* rel;
                size_t payload;
                size_t launcher;
                const char* payload_sha;
                const char* launcher_sha;
            };
            const Golden goldens[] = {
                {"examples/rop/arrow_keys.cwiz", 232, 36,
                 "3472dd6dd095bd3305faf0563501b0c34d474eccdbc3972457409290f8f5da56",
                 "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0"},
                {"examples/rop/01_hello.cwiz", 294, 36,
                 "e7ca7c2004baec6908f27d73e7b282e8dad0ee2af44421ac9f398df8b9ae7f2b",
                 "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0"},
                {"examples/rop/02_line.cwiz", 306, 36,
                 "c8a10d570dee2cb4953f700dbf2e5cb11769c9e24fb69650dc5d20dd49f32510",
                 "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0"},
                {"examples/rop/03_common.cwiz", 320, 36,
                 "6e44cfb1a5dd6452756ccb44885f5b511c26e41d010704ad08d5f51dc432ccc4",
                 "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0"},
            };
            for (const Golden& g : goldens) {
                std::ifstream in(wt::root_path(g.rel), std::ios::binary);
                if (!in) {
                    std::printf("NOTE rop: %s not found; skipping the RAC golden\n", g.rel);
                    continue;
                }
                std::stringstream buffer;
                buffer << in.rdbuf();
                const std::string rsc =
                    (std::filesystem::current_path() / "rop-golden.rsc").string();
                const wiz::RacRopResult rr =
                    wiz::build_rop_rac(buffer.str(), "580", "cwiz", rsc, rac);
                const std::string payload_sha = sha256_hex(rr.payload);
                const std::string launcher_sha = sha256_hex(rr.launcher);
                check(std::string("rop: RAC payload golden ") + g.rel,
                      rr.ok && rr.payload.size() == g.payload &&
                          payload_sha == g.payload_sha,
                      rr.error.empty() ? wiz::fmt("%zu bytes, sha %s", rr.payload.size(),
                                                 payload_sha.c_str())
                                       : rr.error);
                check(std::string("rop: RAC launcher golden ") + g.rel,
                      rr.ok && rr.launcher.size() == g.launcher &&
                          launcher_sha == g.launcher_sha,
                      wiz::fmt("%zu bytes, sha %s", rr.launcher.size(), launcher_sha.c_str()));
                // The .rsc written to disk is exactly what --emit-rsc emits.
                std::string rsc_err;
                const std::string emitted =
                    wiz::rop_source_to_rsc(buffer.str(), "580", "cwiz", rsc_err);
                check(std::string("rop: --emit-rsc output is the compiled source ") + g.rel,
                      !emitted.empty() && emitted == rr.rsc_text, rsc_err);
                std::error_code ec2;
                std::filesystem::remove(rsc, ec2);
            }

            // The verified arrow-keys bytes, explicitly.
            std::ifstream in(wt::root_path("examples/rop/arrow_keys.cwiz"), std::ios::binary);
            std::stringstream buffer;
            buffer << in.rdbuf();
            const std::string rsc =
                (std::filesystem::current_path() / "rop-arrow.rsc").string();
            const wiz::RacRopResult arrow =
                wiz::build_rop_rac(buffer.str(), "580", "cwiz", rsc, rac);
            check("rop: arrow_keys payload is 232 bytes at E9E0",
                  arrow.ok && arrow.payload.size() == 232 && arrow.payload_base == 0xE9E0 &&
                      arrow.payload.size() >= 16 && arrow.payload[0] == 0xD0 &&
                      arrow.payload[1] == 0x08 && arrow.payload[2] == 0x03 &&
                      arrow.payload[3] == 0x00 && arrow.payload[8] == 0x02 &&
                      arrow.payload[9] == 0x26);
            check("rop: arrow_keys launcher is the verified 36 bytes",
                  arrow.ok && arrow.launcher_base == 0xD180 && arrow.launcher.size() == 36 &&
                      arrow.launcher[0] == 0xFD && arrow.launcher[1] == 0x24 &&
                      arrow.launcher[4] == 0xA8 && arrow.launcher[5] == 0x9F &&
                      arrow.launcher[8] == 0xE0 && arrow.launcher[9] == 0xA0 &&
                      arrow.launcher[32] == 0x60 && arrow.launcher[33] == 0x0D);
            check("rop: arrow_keys payload sha256",
                  sha256_hex(arrow.payload) ==
                      "3472dd6dd095bd3305faf0563501b0c34d474eccdbc3972457409290f8f5da56",
                  sha256_hex(arrow.payload));
            check("rop: arrow_keys launcher sha256",
                  sha256_hex(arrow.launcher) ==
                      "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0",
                  sha256_hex(arrow.launcher));
            std::error_code ec2;
            std::filesystem::remove(rsc, ec2);

            // The same reference through the #raw-rsc escape hatch: both forms
            // must compile to the same bytes.
            const std::filesystem::path reference =
                std::filesystem::path(rac).parent_path() / "rsc_ropchain" /
                "arrow_keys.rsc";
            std::error_code rec;
            if (!std::filesystem::is_regular_file(reference, rec)) {
                std::printf("NOTE rop: %s not found; skipping the #raw-rsc "
                            "arrow comparison\n",
                            reference.string().c_str());
            } else {
                std::ifstream ref_in(reference, std::ios::binary);
                std::stringstream ref_text;
                ref_text << ref_in.rdbuf();
                const std::string raw_source =
                    "#rop\n#for 580\n#org 0xE9E0\n#launcher common\n"
                    "#raw-rsc {\n" +
                    ref_text.str() + "\n}\n";
                const std::string raw_rsc =
                    (std::filesystem::current_path() / "rop-arrow-raw.rsc").string();
                const wiz::RacRopResult passthrough =
                    wiz::build_rop_rac(raw_source, "580", "cwiz", raw_rsc, rac);
                check("rop: #raw-rsc arrow_keys matches the same payload",
                      passthrough.ok && passthrough.payload.size() == 232 &&
                          sha256_hex(passthrough.payload) ==
                              "3472dd6dd095bd3305faf0563501b0c34d474eccdbc3972457409290f8f5da56",
                      passthrough.error);
                check("rop: #raw-rsc arrow_keys matches the same launcher",
                      passthrough.ok && passthrough.launcher.size() == 36 &&
                          sha256_hex(passthrough.launcher) ==
                              "d47950caf9b6e48d5a8e7097ad3eefc411baa5b31751cf2e4a97d3b2d9be95d0",
                      passthrough.error);
                // Byte-for-byte regression against the pinned reference: this
                // catches single-word emitter regressions (e.g. 09450 vs the
                // hardware-verified 09451) even when a length check passes.
                check("rop: high-level arrow_keys is byte-identical to the reference RAC",
                      arrow.ok && passthrough.ok &&
                          arrow.payload == passthrough.payload &&
                          arrow.launcher == passthrough.launcher &&
                          arrow.payload.size() == 232 && arrow.launcher.size() == 36,
                      wiz::fmt("payload %zu/%zu launcher %zu/%zu", arrow.payload.size(),
                               passthrough.payload.size(), arrow.launcher.size(),
                               passthrough.launcher.size()));
                std::filesystem::remove(raw_rsc, ec2);
            }
        }
    }

    // ------------------------------------------------- generic RAC model registry
    // The compiler must work for every RAC model directory, not just 580/880.
    // The registry is built from tools/rac-compiler/*/config.json at run time,
    // including models added after this source was written (fx92b, ...).
    {
        namespace rm = wiz::rop_model;
        const auto ids = rm::discover_model_ids();
        check("rop: model registry discovers the RAC model directories",
              ids.size() >= 5 && std::find(ids.begin(), ids.end(), "580") != ids.end() &&
                  std::find(ids.begin(), ids.end(), "880") != ids.end() &&
                  std::find(ids.begin(), ids.end(), "cy23d") != ids.end(),
              "count=" + std::to_string(ids.size()));

        for (const auto& dir : rm::discover_dir_names()) {
            const auto d = rm::load_descriptor_from_dir(rm::model_dir_path(dir));
            const std::string tag = "rop: model " + dir;
            check(tag + " descriptor loads", d.valid && d.org != 0 && d.launcher_base != 0 &&
                                                 d.pivot_addr != 0 && !d.pivot_call.empty(),
                  d.error);
            const std::string src = "#rop\n#for " + d.id +
                                    "\n#launcher common\nint main() { render(); }\n";
            const auto built = wiz::build_rop(src, d.id);
            check(tag + " compiles a chain and emits a launcher",
                  built.ok && !built.bytes.empty() && !built.launcher.empty() &&
                      built.model == d.id,
                  built.error.empty() ? hex_of(built.launcher) : built.error);
            std::string rsc_error;
            const std::string rsc = wiz::rop_source_to_rsc(src, d.id, "cwiz", rsc_error);
            check(tag + " emits RAC launcher source",
                  !rsc.empty() && rsc.find("@section.launcher at") != std::string::npos &&
                      rsc.find("eval(pr_") != std::string::npos,
                  rsc_error);
        }

        // Byte-for-byte compatibility for the two historic models.  These are
        // the direct-emitter golden launchers; the RAC goldens above pin the
        // production bytes and both sets must remain unchanged.
        auto launcher_hex = [](const std::vector<uint8_t>& bytes) {
            std::string s;
            for (uint8_t b : bytes) s += wiz::fmt("%02X", b);
            return s;
        };
        auto fnv = [](const std::vector<uint8_t>& bytes) {
            unsigned long long h = 1469598103934665603ULL;
            for (uint8_t b : bytes) { h ^= b; h *= 1099511628211ULL; }
            return wiz::fmt("%016llx", h);
        };
        const char* compat_src_580 =
            "#rop\n#for 580\n#org E9E0\n#launcher common\nint main() { render(); }\n";
        const char* compat_src_880 =
            "#rop\n#for 880\n#org E9E0\n#launcher common\nint main() { render(); }\n";
        const auto c580 = wiz::build_rop(compat_src_580, "580");
        const auto c880 = wiz::build_rop(compat_src_880, "880");
        check("rop: 580 direct launcher golden is unchanged",
              c580.ok && launcher_hex(c580.launcher) ==
                             "FD243030DA7B3130FE02E0E930D72ED7328931303030741F3248",
              launcher_hex(c580.launcher));
        check("rop: 880 direct launcher golden is unchanged",
              c880.ok && launcher_hex(c880.launcher) == "FD26DEE9C0753230",
              launcher_hex(c880.launcher));
        // Same program with the model's default #org (E330) -- pinned from the
        // pre-change compiler output.
        const auto c880_default = wiz::build_rop(
            "#rop\n#for 880\n#launcher common\nint main() { render(); }\n", "880");
        check("rop: 880 default-org launcher golden is unchanged",
              c880_default.ok && launcher_hex(c880_default.launcher) == "FD262EE3C0753230",
              launcher_hex(c880_default.launcher));
        check("rop: 580 payload golden signature is unchanged",
              c580.ok && fnv(c580.bytes) == "bd164083632bddc3", fnv(c580.bytes));
        check("rop: 880 payload golden signature is unchanged",
              c880.ok && fnv(c880.bytes) == "77327de7569f8696", fnv(c880.bytes));
        std::string e580, e880;
        const auto s580 = wiz::rop_source_to_rsc(compat_src_580, "580", "cwiz", e580);
        const auto s880 = wiz::rop_source_to_rsc(compat_src_880, "880", "cwiz", e880);
        check("rop: 580 RAC launcher source is unchanged",
              s580.find("@section.launcher at 0xd180\n\n    hex fd 24 30 30\n"
                        "    setlr\n    setsfr\n"
                        "    xr0 = pr_org(main), pr_backup(main)\n"
                        "    call 09451\n    hex fe 01\n"
                        "    er14 = eval(pr_org(main) - 2)\n"
                        "    sp = er14, pop er14\n") != std::string::npos,
              e580);
        check("rop: 880 RAC launcher source is unchanged",
              s880.find("@section.launcher at 0x9268\n\n    hex fd 26\n"
                        "    eval(pr_backup(main) - 2)\n"
                        "    call 3275C0\n") != std::string::npos,
              e880);

        // The analysis path itself: translate the canonical 880 launcher pivot
        // from disassembly bytes alone (no override file involved).
        {
            std::string ev;
            const uint32_t a880 = rm::analyze_pivot_gadget(rm::model_dir_path("880btg"),
                                                           "880", &ev);
            check("rop: 880 pivot recovered by byte signature from ROM disassembly",
                  a880 == 0x275C0 && ev.find("12-byte") != std::string::npos, ev);
            const std::string fx_dir0 = rm::model_dir_path("fx92b");
            std::error_code ec0;
            if (std::filesystem::is_directory(fx_dir0, ec0)) {
                const uint32_t afx = rm::analyze_pivot_gadget(fx_dir0, "880", &ev);
                check("rop: fx92b 880 pivot translated by ROM signature",
                      afx == 0x22856 && ev.find("12-byte") != std::string::npos, ev);
            }
        }

        // A freshly added 880-family model (fx92b) supplies a launcher.json
        // descriptor.  The translated pivot and the emitted bytes must match
        // that evidence exactly -- no address is invented by the compiler.
        const std::string fx_dir = rm::model_dir_path("fx92b");
        std::error_code ec;
        if (std::filesystem::is_regular_file(fx_dir + "/launcher.json", ec)) {
            const auto d = rm::load_descriptor_from_dir(fx_dir);
            check("rop: fx92b launcher.json selects the 880 family and input area",
                  d.family == "880" && d.launcher_base == 0x9268 && d.org == 0xE330 &&
                      d.pivot_evidence.find("launcher.json") != std::string::npos,
                  d.pivot_evidence);
            const auto fx = wiz::build_rop(
                "#rop\n#for fx92b\n#launcher common\nint main() { render(); }\n", "fx92b");
            std::ifstream in(fx_dir + "/launcher.json");
            std::stringstream buf;
            buf << in.rdbuf();
            const std::string text = buf.str();
            std::string expected;
            const size_t at = text.find("\"launcher_bytes\"");
            if (at != std::string::npos) {
                const size_t q = text.find('"', at + 16);
                const size_t q2 = text.find('"', q + 1);
                if (q != std::string::npos && q2 != std::string::npos) {
                    for (char c : text.substr(q + 1, q2 - q - 1))
                        if (!std::isspace((unsigned char)c))
                            expected += (char)std::toupper((unsigned char)c);
                }
            }
            check("rop: fx92b translated 880 launcher matches launcher.json",
                  fx.ok && !expected.empty() && launcher_hex(fx.launcher) == expected,
                  launcher_hex(fx.launcher) + " vs " + expected);
        }

        // A per-model override must work on a directory the C++ never heard of.
        const std::string tmp = (std::filesystem::current_path() / "rop-model-override-test").string();
        std::filesystem::create_directories(tmp, ec);
        {
            std::ofstream(tmp + "/config.json") << "{\"overflow_initial_sp\": 59872}";
            std::ofstream(tmp + "/rop_model.json")
                << "{\"id\":\"testmodel\",\"family\":\"880\",\"org\":\"0xE330\","
                   "\"launcher_base\":\"0x9268\",\"memcpy_wrapper\":\"13ea6\","
                   "\"pivot_gadget\":\"0x12345\"}";
        }
        const auto overridden = rm::load_descriptor_from_dir(tmp);
        check("rop: rop_model.json overrides an unknown model without C++ changes",
              overridden.valid && overridden.id == "testmodel" && overridden.family == "880" &&
                  overridden.org == 0xE330 && overridden.launcher_base == 0x9268 &&
                  overridden.memcpy_wrapper == "13ea6" && overridden.pivot_addr == 0x12345 &&
                  overridden.pivot_call == "312345",
              overridden.pivot_call + " " + overridden.memcpy_evidence);
        std::filesystem::remove(tmp + "/config.json", ec);
        std::filesystem::remove(tmp + "/rop_model.json", ec);
        std::filesystem::remove(tmp, ec);
    }
}
