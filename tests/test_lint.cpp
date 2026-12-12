// test_lint.cpp - wizlint core tests.
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>
#include <vector>

#include "font6x8.hpp"
#include "harness.hpp"
#include "lint.hpp"

using namespace wt;

namespace {

const wiz::LintDiagnostic* find_rule(const std::vector<wiz::LintDiagnostic>& diags,
                                     const std::string& rule) {
    for (const auto& d : diags)
        if (d.rule == rule) return &d;
    return nullptr;
}

bool has(const std::vector<wiz::LintDiagnostic>& diags, const std::string& rule) {
    return find_rule(diags, rule) != nullptr;
}

std::vector<wiz::LintDiagnostic> lint(const std::string& src, const std::string& file = "t.cwiz",
                                      const std::string& target = "cwii") {
    return wiz::lint_source(src, file, target);
}

std::pair<int, std::string> run_wizlint(const std::vector<std::string>& args) {
    namespace fs = std::filesystem;
    std::string exe = (fs::path(g_wizc()).parent_path() / "wizlint").string();
    std::string cmd = "'" + exe + "'";
    for (const auto& a : args) cmd += " '" + a + "'";
    cmd += " 2>&1";
    FILE* p = popen(cmd.c_str(), "r");
    if (!p) return {-1, ""};
    std::string out;
    char buf[2048];
    while (std::fgets(buf, sizeof(buf), p)) out += buf;
    int st = pclose(p);
    return {WIFEXITED(st) ? WEXITSTATUS(st) : st, out};
}

}  // namespace

void wt::run_lint() {
    // A clean program has no findings.
    {
        auto d = lint("int main() {\n    return 0;\n}\n");
        check("lint: clean CWiz program is quiet", d.empty(),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }

    // Declared but never read.
    {
        auto d = lint("int unused = 0;\nint main() { return 0; }\n");
        const auto* hit = find_rule(d, "readability/unused-variable");
        check("lint: unused variable", hit && hit->line == 1);
    }

    // A used variable is not reported.
    {
        auto d = lint("int used = 0;\nint main() { used = 1; return used; }\n");
        check("lint: used variable is not unused", !has(d, "readability/unused-variable"));
    }

    // Locals hiding a global.
    {
        auto d = lint("int value = 1;\nint main() {\n    int value = 2;\n    return value;\n}\n");
        const auto* hit = find_rule(d, "correctness/shadowed-variable");
        check("lint: shadowed global", hit && hit->line == 3);
    }

    // Nothing can follow return in the same block.
    {
        auto d = lint("int main() {\n    return 0;\n    return 1;\n}\n");
        const auto* hit = find_rule(d, "correctness/unreachable-code");
        check("lint: unreachable statement", hit && hit->line == 3);
    }

    // Style rules.
    {
        std::string long_line = "int main() { return 0; } // " + std::string(120, 'x') + "\n";
        auto d = lint(long_line);
        check("lint: long line", has(d, "style/line-length"));
    }
    {
        auto d = lint("int main() {   \n    return 0;\n}\n");
        check("lint: trailing whitespace", has(d, "style/trailing-whitespace"));
    }
    {
        auto d = lint("int main() {\n\treturn 0;\n}\n");
        check("lint: tab indentation", has(d, "style/tabs"));
    }
    {
        auto d = lint("// TODO: finish this\nint main() { return 0; }\n");
        check("lint: todo marker", has(d, "style/todo"));
    }

    // Preprocessor sections.
    {
        auto d = lint("#for 880\n#for 880\nint main() { return 0; }\n");
        check("lint: duplicate #for", has(d, "preproc/duplicate-target"));
    }
    {
        auto d = lint("#for 880\n#cwapp\nint main() { return 0; }\n");
        check("lint: #cwapp after the wrong target",
              has(d, "preproc/cwapp-order") && find_rule(d, "preproc/cwapp-order")->line == 2);
    }
    {
        auto d = lint("#for 580\n#cwapp\n#slot 3\nint main() { return 0; }\n", "t.cwiz", "cwapp");
        check("lint: #slot after #cwapp is accepted",
              !has(d, "preproc/slot-order") && !has(d, "preproc/slot-range"), "");
    }
    {
        auto d = lint("#slot 3\nint main() { return 0; }\n", "t.cwiz", "cwapp");
        check("lint: #slot before #cwapp", has(d, "preproc/slot-order"));
    }
    {
        auto d = lint("#for 580\n#cwapp\n#slot 25\nint main() { return 0; }\n", "t.cwiz", "cwapp");
        check("lint: #slot outside 1..24", has(d, "preproc/slot-range"));
    }
    {
        auto d = lint("#for 580\n#cwapp\n#slot 2\n#slot 3\nint main() { return 0; }\n", "t.cwiz",
                      "cwapp");
        check("lint: duplicate #slot", has(d, "preproc/duplicate-slot"));
    }

    // #patch sources: a patch target makes #slot legal just like #cwapp.  The
    // IDE calls lint_source with its selected target ("cw" below), so these
    // also cover pre-selecting the relocation target for the compiler pass.
    {
        auto d = lint("#for 580\n#patch cwreloc1\n#slot 2\n"
                      "int main() { return 0; }\n", "t.cwiz", "cw");
        check("lint: #patch cwreloc1 + #slot 2 is clean", d.empty(),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }
    {
        auto d = lint("#for 580\n#patch cwreloc1 addf4table // two tokens\n#slot 2\n"
                      "int main() { return 0; }\n", "t.cwiz", "cw");
        check("lint: #patch accepts several tokens and a trailing comment", d.empty(),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }
    {
        auto d = lint("#for 580\n#patch cwreloc1\n#patch addf4table\n#slot 2\n"
                      "int main() { return 0; }\n", "t.cwiz", "cw");
        check("lint: #patch tokens on separate lines are clean", d.empty(),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }
    {
        auto d = lint("#for 580\n#patch no_such_target\nint main() { return 0; }\n",
                      "t.cwiz", "cw");
        const auto* hit = find_rule(d, "preproc/patch-target");
        check("lint: unknown #patch token is an error",
              hit && hit->severity == wiz::LintSeverity::Error &&
                  hit->hint.find("cwreloc1") != std::string::npos &&
                  hit->hint.find("addf4table") != std::string::npos,
              hit ? hit->message + " / " + hit->hint : "no diagnostic");
    }
    {
        auto d = lint("#for 580\n#slot 2\n#patch cwreloc1\n"
                      "int main() { return 0; }\n", "t.cwiz", "cw");
        const auto* hit = find_rule(d, "preproc/slot-order");
        check("lint: #slot before #patch still errors", hit && hit->line == 2);
    }

    // ROP directives are handled by the ROP backend, not the ordinary CWiz
    // preprocessor.  In particular, #org and #launcher must not be reported as
    // unknown directives by the linter.
    {
        const std::string rop =
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { screen_del(); print(0x30, 0x01, \"LINT ROP\"); render(); }\n";
        auto d = lint(rop, "t.cwiz", "cw");
        check("lint: ROP directives compile", !has(d, "compile"),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }

    // The 580 text and graphics builtins have their own ABI and must not be
    // reported as unknown functions.
    {
        const std::string rop =
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() {\n"
            "    setlr();\n"
            "    setsfr();\n"
            "    screen_del();\n"
            "    print(0x30, 0x01, \"LINT ROP\");\n"
            "    print_small(0x0E, 0x11, \"SMALL\");\n"
            "    line(0, 0, 192, 63);\n"
            "    rect(1, 2, 3, 4);\n"
            "    pixel(5, 6, 1);\n"
            "    bitmap(10, 10, 8, 8, \"ff818181818181ff\");\n"
            "    delay(0x1F40);\n"
            "    waitshift();\n"
            "    set_byte(0xD138, 1);\n"
            "    set_word(0xD138, 0x1234);\n"
            "    add_word(0xF039, 0x0102);\n"
            "    memcpy(0xD630, 0xD184, 0x2FE);\n"
            "    strcpy(0xD630, 0xD184);\n"
            "    getkey();\n"
            "    keytable(0x0480, up, 0x0000, done);\n"
            "up:\n"
            "    goto done;\n"
            "done:\n"
            "    render();\n"
            "}\n";
        auto d = lint(rop, "t.cwiz", "cw");
        check("lint: ROP builtins compile", !has(d, "compile"),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }

    // The text may also be the first argument of print / print_small.
    {
        const std::string rop =
            "#rop\n#for 580\n#org E9E0\n#launcher common\n"
            "int main() { print(\"SWAP\", 0x30, 0x01); print_small(\"SWAP\", 0x0E, 0x11); }\n";
        auto d = lint(rop, "t.cwiz", "cw");
        check("lint: ROP print accepts the text first", !has(d, "compile"),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }

    // The community launcher takes a length code and the backup / execution
    // addresses; the linter must accept them.
    {
        const std::string rop =
            "#rop\n#for 580\n#org E9E0\n#launcher common long E9E0 D730\n"
            "int main() { render(); }\n";
        auto d = lint(rop, "t.cwiz", "cw");
        check("lint: ROP launcher options compile", !has(d, "compile"),
              d.empty() ? "" : d[0].rule + ": " + d[0].message);
    }

    // Compiler errors are part of the linter output.
    {
        auto d = lint("int main() { return does_not_exist; }\n");
        check("lint: compiler error", has(d, "compile"));
    }

    // Wiz (Python-like) assignments are declarations too.
    {
        auto d = lint("def main():\n    x = 1\n", "t.wz", "cwii");
        check("lint: unused Wiz variable", has(d, "readability/unused-variable"));
    }

    // ------------------------------------------------------------ expanded rules
    {
        auto d = lint("int f(int used, int unused) { return used; }\n");
        check("lint: unused parameter", has(d, "readability/unused-parameter"));
    }
    {
        auto d = lint("int f() { int x = 1; }\n");
        check("lint: non-void function without return", has(d, "correctness/missing-return"));
    }
    {
        auto d = lint("int a[2];\nint main() { a[2] = 1; return 0; }\n");
        check("lint: constant index outside the array", has(d, "correctness/out-of-bounds"));
    }
    {
        auto d = lint("int main() { int x = 0; if (x = 1) { return 1; } return 0; }\n");
        check("lint: assignment in a condition", has(d, "correctness/assignment-in-condition"));
    }
    {
        auto d = lint("int main() { int x = 1; x = x; return x; }\n");
        check("lint: self assignment", has(d, "correctness/self-assignment"));
    }
    {
        auto d = lint("int main() { int x = 4 / 0; return x; }\n");
        check("lint: division by zero", has(d, "correctness/division-by-zero"));
    }
    {
        auto d = lint("int main() { while (false) { } return 0; }\n");
        check("lint: empty block", has(d, "readability/empty-block"));
        check("lint: constant false condition", has(d, "correctness/constant-condition"));
    }
    {
        auto d = lint("int main() { int x = 1; if (x == true) { return 1; } return 0; }\n");
        check("lint: redundant boolean comparison", has(d, "readability/redundant-boolean"));
    }
    {
        auto d = lint("int print = 1;\nint main() { return print; }\n");
        check("lint: declaration hides a built-in", has(d, "correctness/shadowed-builtin"));
    }
    {
        auto d = lint("#wibble\nint main() { return 0; }\n");
        check("lint: unknown directive", has(d, "preproc/unknown-directive"));
    }
    {
        auto d = lint("#lauchr common\nint main() { return 0; }\n");
        const auto* hit = find_rule(d, "preproc/unknown-directive");
        check("lint: unknown directive suggests the nearest directive",
              hit && hit->hint.find("'#launcher'") != std::string::npos,
              hit ? hit->hint : "no diagnostic");
    }
    {
        auto d = lint("#forr 880\nint main() { return 0; }\n");
        const auto* hit = find_rule(d, "preproc/unknown-directive");
        check("lint: #forr suggests #for",
              hit && hit->hint.find("'#for'") != std::string::npos,
              hit ? hit->hint : "no diagnostic");
    }
    {
        auto d = lint("int x;\nint x;\nint main() { return 0; }\n");
        const auto* hit = find_rule(d, "compile");
        check("lint: duplicate global reaches the compiler diagnostic",
              hit && hit->code == "sema.duplicate-global",
              hit ? hit->code : "no diagnostic");
    }
    {
        auto d = lint("int main() { switch (1) { case 1: return 1; } return 0; }\n");
        check("lint: switch is accepted", !has(d, "compile"),
              has(d, "compile") ? find_rule(d, "compile")->message : "");
    }
    {
        auto d = lint("#for cw\nint main() { return 0; }\n");
        const auto* hit = find_rule(d, "preproc/noncanonical-directive");
        check("lint: #for alias is flagged", hit && hit->hint.find("#for 580") != std::string::npos,
              hit ? hit->hint : "no diagnostic");
    }
    {
        auto d = lint("#for 580\n#cwapp\n#org E9E0\nint main() { return 0; }\n", "t.cwiz",
                      "cwapp");
        const auto* hit = find_rule(d, "preproc/noncanonical-directive");
        check("lint: bare-hex #org is flagged", hit &&
                  hit->hint.find("#org 0xE9E0") != std::string::npos,
              hit ? hit->hint : "no diagnostic");
    }
    {
        auto d = lint("rom8 int table[2];\nint main() { return 0; }\n");
        check("lint: non-canonical rom8 element type is flagged",
              has(d, "preproc/noncanonical-type"));
    }
    {
        auto d = lint("__normalized__ int table[2] = \"a\";\nint main() { return 0; }\n");
        check("lint: __normalized__ placement is flagged", has(d, "preproc/noncanonical-type"));
    }
    {
        auto d = lint("#if 1\nint main() { return 0; }\n", "t.cwiz", "cwii");
        check("lint: missing #endif", has(d, "preproc/unbalanced-conditional"));
    }
    {
        // '#' starts a Wiz comment, so the identifier inside it is not a read.
        auto d = lint("x = 1\n# x is used later\ndef main():\n    return x\n", "t.wz", "cwii");
        check("lint: Wiz comments do not count as reads",
              !has(d, "readability/unused-variable"));
    }
    {
        // A TODO inside a string is not an unfinished-work marker.
        auto d = lint("int main() { text(0, 0, \"TODO\"); return 0; }\n");
        check("lint: TODO in a string is ignored", !has(d, "style/todo"));
    }
    {
        // Block comments may span lines; identifiers inside are not declarations.
        auto d = lint("/*\nint hidden = 1;\n*/\nint main() { return 0; }\n");
        check("lint: multi-line block comment is ignored",
              !has(d, "readability/unused-variable"));
    }
    {
        auto d = lint("int a = 1, b = 2, c[2] = {3, 4};\n"
                      "int main() { return a + b + c[0] + c[1]; }\n");
        check("lint: multiple declarators are all seen", !has(d, "readability/unused-variable"));
    }

    {
        auto d = lint("int main() { return 0; }\n", "UP.CWIZ");
        check("lint: language detection is case-insensitive", !has(d, "compile"),
              has(d, "compile") ? find_rule(d, "compile")->message : "");
    }

    {
        std::string p = wt::root_path("temp/lint_cli.cwiz");
        std::filesystem::create_directories(std::filesystem::path(p).parent_path());
        wiz::write_text_file(p, "int main() { return 0; }\n");
        auto bad_target = run_wizlint({"--target", "foo", p});
        check("lint CLI: an unknown --target is rejected",
              bad_target.first != 0 && bad_target.second.find("unknown target") != std::string::npos,
              bad_target.second);
        auto bad_color = run_wizlint({"--color=bogus", p});
        check("lint CLI: --color=bogus is a clean error, not a crash",
              bad_color.first != 0 && bad_color.second.find("invalid value") != std::string::npos,
              bad_color.second);
    }

    // The compiled-program font is the original Wiz 6x8 ASCII font
    // (font6x8.py, libcw.c YsFont6x8).  These are the glyph '0' bytes; a
    // regression to any other table changes them, so this documents the intent.
    {
        const unsigned char zero[8] = {0x70, 0x88, 0x98, 0xA8, 0xC8, 0x88, 0x70, 0x00};
        check("lint/font: compiled programs use the CW glyphs",
              std::memcmp(FONT6X8 + (0x30 - 32) * 8, zero, 8) == 0);
    }
}
