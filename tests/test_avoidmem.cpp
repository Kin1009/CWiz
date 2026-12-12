// test_avoidmem.cpp - the #avoidmem auto-placement exclusion directive.
//
// Standalone executable (avoidmem_tests): it uses only the build_cwiz API, so
// it needs no CLI driver or ROM fixture.  Run via `ctest -R avoidmem` or directly.
#include <cstdio>
#include <exception>
#include <string>

#include "build.hpp"
#include "cli.hpp"
#include "cwiz.hpp"
#include "diag.hpp"
#include "harness.hpp"

namespace {

const char* const kCw = "#for 580\n";
const char* const kApp = "#for 580\n#cwapp\n";

// Inclusive windows that sit in each target's allocatable RAM and already hold
// the third int of `int a, b, c;` when no directive is present.
constexpr int kCwLo = 0xD004, kCwHi = 0xD00F;
constexpr int kAppLo = 0xE824, kAppHi = 0xE82F;

int addr_of(const std::string& src, const std::string& target, const char* name) {
    wiz::BuildResult br = wiz::build_cwiz(src, target);
    return br.variables.at(name);
}

std::string error_code(const std::string& src, const std::string& target,
                       std::string* msg = nullptr) {
    try {
        wiz::build_cwiz(src, target);
    } catch (const wiz::CompileError& e) {
        if (msg) *msg = e.what();
        return e.code;
    } catch (const std::exception& e) {
        if (msg) *msg = e.what();
        return "unexpected-exception";
    }
    return "";
}

void cw_tests() {
    // Baseline: without the directive the third global lands in the range.
    {
        const std::string src = std::string(kCw) + "int a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: without directive a global lands in the range",
                  addr_of(src, "cw", "c") == kCwLo);
    }
    // With the directive the global is placed after the range.
    {
        const std::string src = std::string(kCw) +
            "#avoidmem 0xD004 0xD00F\nint a, b, c;\nvoid main() { }\n";
        const int a = addr_of(src, "cw", "a");
        const int b = addr_of(src, "cw", "b");
        const int c = addr_of(src, "cw", "c");
        wt::check("avoidmem cw: directive places the global after the range",
                  a == 0xD000 && b == 0xD002 && c == kCwHi + 1,
                  wt::ex(a, b, c));
    }
    // An explicit [[at]] pin is allowed inside the reserved range ...
    {
        const std::string src = std::string(kCw) +
            "#avoidmem 0xD004 0xD00F\n[[at(0xD006)]] int pinned;\n"
            "int a, b, c;\nvoid main() { }\n";
        const wiz::BuildResult br = wiz::build_cwiz(src, "cw");
        wt::check("avoidmem cw: [[at]] inside the range is allowed",
                  br.variables.at("pinned") == 0xD006);
        // ... and other globals skip both the range and the pinned variable.
        wt::check("avoidmem cw: globals avoid the range and the pin",
                  br.variables.at("a") == 0xD000 &&
                      br.variables.at("b") == 0xD002 &&
                      br.variables.at("c") == 0xD010);
    }
    // Multiple overlapping/duplicate lines merge into one exclusion.
    {
        const std::string src = std::string(kCw) +
            "#avoidmem 0xD004 0xD008\n#avoidmem 0xD006 0xD00B\n"
            "#avoidmem 0xD00A 0xD00F\n#avoidmem 0xD00A 0xD00F\n"
            "int a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: overlapping and duplicate ranges merge",
                  addr_of(src, "cw", "c") == kCwHi + 1);
    }
    // Adjacent ranges merge too.
    {
        const std::string src = std::string(kCw) +
            "#avoidmem 0xD004 0xD007\n#avoidmem 0xD008 0xD00F\n"
            "int a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: adjacent ranges merge",
                  addr_of(src, "cw", "c") == kCwHi + 1);
    }
    // Decimal addresses use the same number grammar as other directives.
    {
        const std::string src = std::string(kCw) +
            "#avoidmem 53252 53263\nint a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: decimal addresses are accepted",
                  addr_of(src, "cw", "c") == kCwHi + 1);
    }
    // A directive in an inactive #if branch has no effect.
    {
        const std::string src = std::string(kCw) +
            "#if 0\n#avoidmem 0xD004 0xD00F\n#endif\n"
            "int a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: inactive #if branch is ignored",
                  addr_of(src, "cw", "c") == kCwLo);
    }
    // A commented-out directive must not reserve anything.
    {
        const std::string src = std::string(kCw) +
            "/*\n#avoidmem 0xD004 0xD00F\n*/\n"
            "int a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cw: directive inside a block comment is ignored",
                  addr_of(src, "cw", "c") == kCwLo);
    }
}

void cwapp_tests() {
    // Baseline and excluded, using the cwapp global window.
    {
        const std::string base = std::string(kApp) + "int a, b, c;\nvoid main() { }\n";
        const std::string avoided = std::string(kApp) +
            "#avoidmem 0xE824 0xE82F\nint a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cwapp: without directive a global lands in the range",
                  addr_of(base, "cwapp", "c") == kAppLo);
        wt::check("avoidmem cwapp: directive places the global after the range",
                  addr_of(avoided, "cwapp", "c") == kAppHi + 1);
    }
    // [[at]] inside the range is allowed; the rest still avoid it.
    {
        const std::string src = std::string(kApp) +
            "#avoidmem 0xE824 0xE82F\n[[at(0xE826)]] int pinned;\n"
            "int a, b, c;\nvoid main() { }\n";
        const wiz::BuildResult br = wiz::build_cwiz(src, "cwapp");
        wt::check("avoidmem cwapp: [[at]] inside the range is allowed",
                  br.variables.at("pinned") == 0xE826);
        wt::check("avoidmem cwapp: globals avoid the range and the pin",
                  br.variables.at("a") == 0xE820 &&
                      br.variables.at("b") == 0xE822 &&
                      br.variables.at("c") == kAppHi + 1);
    }
    // The documented example is inside the cwapp RAM window even though
    //      it is below var_base (the app stack lives there).
    {
        const std::string src = std::string(kApp) +
            "#avoidmem 0xD000 0xD16B\nint a, b, c;\nvoid main() { }\n";
        wt::check("avoidmem cwapp: documented 0xD000..0xD16B range is accepted",
                  addr_of(src, "cwapp", "c") == 0xE824);
    }
    // #preserve is unchanged when avoidmem is present.
    {
        const std::string src = std::string(kApp) +
            "#preserve 0xDBE8 1\n#avoidmem 0xE824 0xE82F\n"
            "int a, b, c;\nvoid main() { }\n";
        const wiz::BuildResult br = wiz::build_cwiz(src, "cwapp");
        wt::check("avoidmem cwapp: #preserve still works",
                  br.syms.count("__cwapp_preserve_state") != 0 &&
                      br.variables.at("c") == kAppHi + 1);
    }
}

void error_tests() {
    // Reversed endpoints.
    {
        std::string msg;
        const std::string code = error_code(
            std::string(kCw) + "#avoidmem 0xD010 0xD004\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: reversed range is rejected",
                  code == "directive.avoidmem-range", msg);
    }
    // Above 16-bit address space.
    {
        std::string msg;
        const std::string code = error_code(
            std::string(kCw) + "#avoidmem 0xD004 0x10000\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: address above 0xFFFF is rejected",
                  code == "directive.avoidmem-argument", msg);
    }
    // Below the target RAM window.
    {
        std::string msg;
        const std::string code = error_code(
            std::string(kCw) + "#avoidmem 0x0100 0x0200\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: address below target RAM is rejected",
                  code == "directive.avoidmem-range", msg);
    }
    // Above the target RAM window.
    {
        std::string msg;
        const std::string code = error_code(
            std::string(kCw) + "#avoidmem 0xD004 0xE000\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: address above target RAM is rejected",
                  code == "directive.avoidmem-range", msg);
    }
    // Wrong argument count and a malformed number.
    {
        std::string msg;
        const std::string one = error_code(
            std::string(kCw) + "#avoidmem 0xD004\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: a missing endpoint is rejected",
                  one == "directive.avoidmem-argument", msg);
        const std::string bad = error_code(
            std::string(kCw) + "#avoidmem 0xD004 0xZZZZ\nvoid main() { }\n", "cw", &msg);
        wt::check("avoidmem: a malformed number is rejected",
                  bad == "directive.avoidmem-argument", msg);
    }
    // Overlap with another pinned symbol is still rejected.
    {
        std::string msg;
        const std::string code = error_code(
            std::string(kCw) + "#avoidmem 0xD004 0xD00F\n"
            "[[at(0xD006)]] int a;\n[[at(0xD006)]] int b;\nvoid main() { }\n",
            "cw", &msg);
        wt::check("avoidmem: overlapping pins are still rejected",
                  code == "sema.attribute-at-overlap", msg);
    }
}

}  // namespace

int main(int argc, char** argv) {
    (void)argc;
    wiz::g_argv0 = argv[0];
    wiz::set_data_dir(wiz::autodetect_data_dir(argv[0]));
    try {
        cw_tests();
        cwapp_tests();
        error_tests();
    } catch (const std::exception& e) {
        wt::check("avoidmem suite raised", false, e.what());
    }
    std::printf("\n%d checks, %d failure(s)\n", wt::checks(), (int)wt::fails().size());
    for (const auto& f : wt::fails()) std::printf("FAILED: %s\n", f.c_str());
    return wt::fails().empty() ? 0 : 1;
}
