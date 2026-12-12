// test_preserve.cpp - cwapp #preserve / preserve() / restore_preserved().
#include <cstdio>
#include <cstdlib>
#include <string>
#include <utility>
#include <vector>

#include "build.hpp"
#include "cwiz.hpp"
#include "harness.hpp"
#include "sim.hpp"

using namespace wt;

namespace {

struct Run {
    wiz::U8 m;
    std::string why;
    wiz::BuildResult br;
};

// The dynamic-heap header is written at 0xE820..0xE821 during startup.  Keep
// the preserve state block off that address by allocating a global first.
const char* const kStateAnchor = "int pad;\n";

Run run_app(const std::string& src, std::vector<std::pair<int, int>> init = {},
            long steps = 2000000) {
    wiz::BuildResult br = wiz::build_cwiz(src, "cwapp");
    const int tramp = br.syms.at("_TRAMP");
    wiz::U8 m(br.rom, {}, "cwapp", tramp >> 16, tramp & 0xFFFF, {{2, 0xAD4C}});
    m.r[8] = 0xE0;
    for (const auto& kv : init) m.mem[kv.first] = (uint8_t)kv.second;
    std::string why = m.run(steps);
    return Run{std::move(m), why, std::move(br)};
}

bool compile_fails(const std::string& src, const std::string& needle, std::string* got = nullptr) {
    try {
        wiz::build_cwiz(src, "cwapp");
    } catch (const std::exception& e) {
        if (got) *got = e.what();
        return std::string(e.what()).find(needle) != std::string::npos;
    }
    return false;
}

const char* kHeader = "#for 580\n#cwapp\n#slot 1\n";

}  // namespace

void wt::run_preserve() {
    // One range: mutate it in main, exit, restore the exact byte.
    {
        const std::string src = std::string(kHeader) +
            "#preserve 0xF060 1\n" + kStateAnchor +
            "void main() { poke(0xF060, 0x42); delay(2); exit(); }\n";
        Run r = run_app(src, {{0xF060, 0x5A}});
        check("preserve: one range restores the byte on exit",
              r.why == "stop at 2:AD4C" && r.m.mem[0xF060] == 0x5A, r.why);
        const int st = r.br.syms.at("__cwapp_preserve_state");
        check("preserve: one descriptor is registered",
              r.m.mem[st] == 1 && r.m.mem[st + 1] == 1 &&
                  (r.m.mem[st + 2] | (r.m.mem[st + 3] << 8)) == 0xF060 &&
                  (r.m.mem[st + 4] | (r.m.mem[st + 5] << 8)) == 1);
    }

    // Multiple non-overlapping ranges in the free cwapp RAM window.
    {
        const std::string src = std::string(kHeader) +
            "#preserve 0xF060 1\n"
            "#preserve 0xDC00 4\n" + kStateAnchor +
            "void main() { poke(0xF060, 0x11); poke(0xDC00, 0x22); "
            "poke(0xDC03, 0x33); delay(2); exit(); }\n";
        Run r = run_app(src, {{0xF060, 0xA5}, {0xDC00, 0x5A}, {0xDC03, 0x77}});
        check("preserve: multiple ranges restore byte-exactly",
              r.why == "stop at 2:AD4C" && r.m.mem[0xF060] == 0xA5 &&
                  r.m.mem[0xDC00] == 0x5A && r.m.mem[0xDC03] == 0x77,
              r.why);
        const int st = r.br.syms.at("__cwapp_preserve_state");
        check("preserve: two descriptors and five snapshot bytes",
              r.m.mem[st] == 2 && r.m.mem[st + 1] == 5);
    }

    // Mid-run restore: after restore_preserved() the original value is back.
    {
        const std::string src = std::string(kHeader) +
            "#preserve 0xF060 1\n" + kStateAnchor +
            "void main() { poke(0xF060, 0x42); restore_preserved(); "
            "while (1) { delay(1); } }\n";
        Run r = run_app(src, {{0xF060, 0x5A}}, 300000);
        check("preserve: restore_preserved() restores in the middle of a run",
              r.m.mem[0xF060] == 0x5A, r.why);
    }

    // Dynamic registration.
    {
        const std::string src = std::string(kHeader) +
            "int ok = 0;\n" + kStateAnchor +
            "void main() { ok = preserve(0xF060, 1); poke(0xF060, 0x42); "
            "delay(2); exit(); }\n";
        Run r = run_app(src, {{0xF060, 0x5A}});
        check("preserve: preserve(addr, len) registers and restores on exit",
              r.why == "stop at 2:AD4C" && r.m.mem[0xF060] == 0x5A &&
                  uvar_of(r.m, r.br.variables, "ok") == 1,
              r.why);
    }

    // Runtime rejection: outside RAM, save area, and capacity overflow.
    {
        const std::string src = std::string(kHeader) +
            "int a = 0, b = 0, c = 0;\n" + kStateAnchor +
            "void main() { a = preserve(0x0100, 1); b = preserve(0xE5D3, 1);\n"
            "  preserve(0xF060,1); preserve(0xF061,1); preserve(0xF062,1);\n"
            "  preserve(0xF063,1); preserve(0xF064,1); preserve(0xF065,1);\n"
            "  preserve(0xF066,1); preserve(0xF067,1); c = preserve(0xF068,1);\n"
            "  delay(2); exit(); }\n";
        Run r = run_app(src);
        check("preserve: preserve() rejects bad addresses and a full table",
              r.why == "stop at 2:AD4C" && uvar_of(r.m, r.br.variables, "a") == 0 &&
                  uvar_of(r.m, r.br.variables, "b") == 0 &&
                  uvar_of(r.m, r.br.variables, "c") == 0,
              r.why);
    }

    // Compile-time validation diagnostics.
    {
        std::string got;
        check("preserve: address below RAM is rejected",
              compile_fails(std::string(kHeader) + "#preserve 0xCFFF 1\nvoid main() { }\n",
                            "outside cwapp RAM", &got), got);
        check("preserve: range crossing the top of RAM is rejected",
              compile_fails(std::string(kHeader) + "#preserve 0xFFFF 2\nvoid main() { }\n",
                            "outside cwapp RAM", &got), got);
        check("preserve: the saved stack area is rejected",
              compile_fails(std::string(kHeader) + "#preserve 0xE5D3 1\nvoid main() { }\n",
                            "save area", &got), got);
        check("preserve: overlapping directive ranges are rejected",
              compile_fails(std::string(kHeader) + "#preserve 0xF060 4\n"
                                                   "#preserve 0xF062 1\nvoid main() { }\n",
                            "overlaps", &got), got);
        std::string nine = std::string(kHeader);
        for (int i = 0; i < 9; i++) nine += wiz::fmt("#preserve 0x%04X 1\n", 0xF060 + i);
        nine += "void main() { }\n";
        check("preserve: more than 8 ranges is a compile error",
              compile_fails(nine, "at most 8", &got), got);
        check("preserve: more than 128 snapshot bytes is a compile error",
              compile_fails(std::string(kHeader) + "#preserve 0xF060 100\n"
                                                   "#preserve 0xDC50 40\nvoid main() { }\n",
                            "at most 128", &got), got);
    }

    // The hidden state block is allocated by the RAM allocator, never fixed.
    {
        const std::string a = std::string(kHeader) + "#preserve 0xF060 1\n"
                              "int x;\nvoid main() { x = 1; }\n";
        const std::string b = std::string(kHeader) + "#preserve 0xF064 2\n"
                              "int x;\nvoid main() { x = 1; }\n";
        wiz::BuildResult ba = wiz::build_cwiz(a, "cwapp");
        wiz::BuildResult bb = wiz::build_cwiz(b, "cwapp");
        const int sa = ba.syms.at("__cwapp_preserve_state");
        const int sb = bb.syms.at("__cwapp_preserve_state");
        const auto& wins = wiz::get_target("cwapp").alloc_windows;
        auto in_windows = [&](int a) {
            for (const auto& w : wins) if (a >= w.first && a < w.second) return true;
            return false;
        };
        check("preserve: the state block lives in allocated cwapp RAM",
              in_windows(sa) && in_windows(sb));
    }

    // E9D4-ED89 is the firmware stack / injection scratch window. It must be
    // reserved, completely outside every allocation window, and never used by
    // the allocator or the heap (the multi-window allocator's reason to exist).
    {
        const auto& tg = wiz::get_target("cwapp");
        bool reserved = false;
        for (const auto& r : tg.reserved_ram)
            if (r.first == 0xE9D4 && r.second == 0xED7F) reserved = true;
        check("allocator: cwapp stack/injection window is reserved", reserved);
        bool overlaps = false;
        for (const auto& w : tg.alloc_windows)
            if (w.first <= 0xED7F && w.second >= 0xE9D4) overlaps = true;
        check("allocator: no cwapp window overlaps E9D4-ED7F", !overlaps);
        wiz::BuildResult br = wiz::build_cwiz(std::string(kStateAnchor) + "int a[100];\n"
                                              "void main() { a[0] = 1; }\n", "cwapp");
        const size_t eq = br.full_asm.find("__HEAP_LO EQU 0x");
        int heap = 0;
        if (eq != std::string::npos)
            heap = (int)std::strtol(br.full_asm.c_str() + eq + 16, nullptr, 16);
        check("allocator: heap stays clear of the reserved window",
              eq != std::string::npos && (heap < 0xE9D4 || heap > 0xED7F));
    }
}
