// test_cwapp_directive.cpp - the `#cwapp` source spelling after
// `#for 880` / `#for cwii`, and the removal of `#cwapp_cwii` from source.
//
// Wire this suite into tests/main.cpp (declare + run_guarded) and add the file
// to `wiztests` in compiler/CMakeLists.txt.  Those two files are owned by the
// integration agent; this file is self-contained and can also be linked into a
// standalone test main against wizcore.
#include <cstdio>
#include <filesystem>
#include <string>
#include <vector>

#include "build.hpp"
#include "cpre.hpp"
#include "harness.hpp"
#include "targets.hpp"

using namespace wt;

// harness.hpp is owned by the integration agent; declare the suite entry here
// so this translation unit compiles standalone as well as inside wiztests.
namespace wt {
void run_cwapp_directive();
}

namespace {

const char* const kSrc880 =
    "#for 880\n"
    "#cwapp\n"
    "void main() { clear(); while (1) { } }\n";

const char* const kSrcCwii =
    "#for cwii\n"
    "#cwapp\n"
    "void main() { clear(); while (1) { } }\n";

const char* const kLegacyDirective =
    "#for 880\n"
    "#cwapp_cwii\n"
    "void main() { clear(); }\n";

void write_source(const std::filesystem::path& dir, const std::string& name,
                  const std::string& text) {
    wiz::write_text_file((dir / name).string(), text);
}

}  // namespace

void wt::run_cwapp_directive() {
    using namespace wiz;
    namespace fs = std::filesystem;

    // (a) `#for 880` + `#cwapp` auto-selects the CWII cwapp target.
    {
        const std::vector<std::string> dt = declared_targets(kSrc880);
        check("#cwapp directive: #for 880 + #cwapp declares the CWII app target",
              dt == std::vector<std::string>{"cwapp_cwii"}, ss(dt));
        check("#cwapp directive: source resolver maps #for 880 to cwapp_cwii",
              cwapp_target_for_source(kSrc880) == "cwapp_cwii");

        BuildResult br;
        bool built = true;
        try {
            br = build_cwiz(kSrc880, "cwapp_cwii", "directive_880.cwiz", 0x503BA);
        } catch (const std::exception& e) {
            built = false;
            check(std::string("#cwapp directive: #for 880 build failed: ") + e.what(), false);
        }
        if (built) {
            check("#cwapp directive: #for 880 + #cwapp builds as a firmware app", br.cwapp,
                  fmt("cwapp=%d", (int)br.cwapp));
            check("#cwapp directive: build uses the CWII runtime, not the 580 menu runtime",
                  br.full_asm.find("cwapp_cwii") != std::string::npos &&
                      br.full_asm.find("2AD4C") == std::string::npos,
                  "");
            check("#cwapp directive: CWII _APP entry and __cwapp_return are present",
                  br.syms.count("_APP") && br.syms.count("__cwapp_return") &&
                      br.syms.at("_APP") > 0x503BA && br.syms.at("__cwapp_return") > 0x503BA,
                  br.syms.count("_APP") ? fmt("entry %X", br.syms.at("_APP")) : "no _APP");
        }

        // No --target flag is needed: -S skips the ROM patch step (no CWII ROM
        // fixture required) but still runs full source/target resolution.
        fs::path dir = fs::path(root_path("temp/cwapp_directive"));
        std::error_code ec;
        fs::create_directories(dir, ec);
        write_source(dir, "app880.cwiz", kSrc880);
        CliResult r = cli_run(dir.string(), {"app880.cwiz", "-S", "-o", "app880.asm"});
        check("#cwapp directive: CLI selects cwapp_cwii without --target",
              r.rc == 0 && r.out.find("cwapp_cwii") != std::string::npos, r.out);
    }

    // (b) `#for cwii` + `#cwapp` is accepted as the same CWII app spelling.
    {
        const std::vector<std::string> dt = declared_targets(kSrcCwii);
        check("#cwapp directive: #for cwii + #cwapp declares the CWII app target",
              dt == std::vector<std::string>{"cwapp_cwii"}, ss(dt));

        std::string pp;
        bool ok = true;
        try {
            pp = preprocess_cwiz(kSrcCwii, "directive_cwii.cwiz", "cwapp_cwii");
        } catch (const std::exception& e) {
            ok = false;
            check(std::string("#cwapp directive: #for cwii preprocessing failed: ") + e.what(),
                  false);
        }
        if (ok)
            check("#cwapp directive: #for cwii + #cwapp preprocesses cleanly",
                  pp.find("for cwapp") != std::string::npos, "");

        BuildResult br;
        bool built = true;
        try {
            br = build_cwiz(kSrcCwii, "cwapp_cwii", "directive_cwii.cwiz", 0x503BA);
        } catch (const std::exception& e) {
            built = false;
            check(std::string("#cwapp directive: #for cwii build failed: ") + e.what(), false);
        }
        if (built)
            check("#cwapp directive: #for cwii + #cwapp builds as a CWII app", br.cwapp, "");
    }

    // The CWII target is also selected from ROM bytes: FY-523A -> cwapp_880plus.
    {
        std::vector<uint8_t> fy(0x60000, 0xFF);
        const char sig[] = "FY-523A";
        for (size_t i = 0; i + 1 < sizeof(sig); ++i)
            fy[0x5FFEE + i] = (uint8_t)sig[i];
        check("#cwapp directive: FY-523A ROM maps #for 880 + #cwapp to cwapp_880plus",
              cwapp_target_for_source(kSrc880, &fy) == "cwapp_880plus",
              cwapp_target_for_source(kSrc880, &fy));
        std::vector<uint8_t> other(0x60000, 0xFF);
        check("#cwapp directive: a non-FY ROM keeps the cwapp_cwii default",
              cwapp_target_for_source(kSrc880, &other) == "cwapp_cwii");
        check("#cwapp directive: a source without #cwapp has no cwapp target",
              cwapp_target_for_source("#for 880\nvoid main() { }\n").empty());
    }

    // (c) `#cwapp_cwii` is rejected as a source directive with the new hint.
    {
        std::string msg;
        try {
            preprocess_cwiz(kLegacyDirective, "legacy.cwiz", "cwapp_cwii");
        } catch (const CwizError& e) {
            msg = e.what();
        }
        check("#cwapp directive: #cwapp_cwii is rejected by the preprocessor", !msg.empty(), msg);
        check("#cwapp directive: rejection explains it is an internal target id and gives the "
              "canonical spelling",
              msg.find("internal target id") != std::string::npos &&
                  msg.find("#cwapp") != std::string::npos &&
                  msg.find("#for 880") != std::string::npos,
              msg);

        fs::path dir = fs::path(root_path("temp/cwapp_directive"));
        write_source(dir, "legacy.cwiz", kLegacyDirective);
        CliResult r = cli_run(dir.string(), {"legacy.cwiz", "-S", "-o", "legacy.asm"});
        check("#cwapp directive: CLI rejects #cwapp_cwii with the spelling hint",
              r.rc != 0 && r.out.find("internal target id") != std::string::npos &&
                  r.out.find("#for 880") != std::string::npos,
              r.out);

        // The legacy `#for cwapp_cwii` section spelling is rejected too.
        std::string for_msg;
        try {
            preprocess_cwiz("#for cwapp_cwii\n#cwapp\nvoid main() { }\n", "legacy_for.cwiz",
                            "cwapp_cwii");
        } catch (const CwizError& e) {
            for_msg = e.what();
        }
        check("#cwapp directive: #for cwapp_cwii is rejected with the same hint",
              for_msg.find("internal target id") != std::string::npos &&
                  for_msg.find("#for 880") != std::string::npos,
              for_msg);
    }

    // (d) The internal ids still work as explicit --target overrides.
    {
        auto c = canonical("cwapp_cwii");
        auto cp = canonical("cwapp_880plus");
        check("#cwapp directive: legacy --target cwapp_cwii still canonicalises",
              c && *c == "cwapp_cwii");
        check("#cwapp directive: --target cwapp_880plus still canonicalises",
              cp && *cp == "cwapp_880plus");
        check("#cwapp directive: both internal targets are still registered",
              get_target("cwapp_cwii").name == "cwapp_cwii" &&
                  get_target("cwapp_880plus").name == "cwapp_880plus");

        fs::path dir = fs::path(root_path("temp/cwapp_directive"));
        CliResult r = cli_run(dir.string(), {"app880.cwiz", "-S", "--target", "cwapp_cwii",
                                             "-o", "override_cwii.asm"});
        check("#cwapp directive: CLI --target cwapp_cwii still works",
              r.rc == 0 && r.out.find("cwapp_cwii") != std::string::npos, r.out);
        CliResult rp = cli_run(dir.string(), {"app880.cwiz", "-S", "--target", "cwapp_880plus",
                                              "-o", "override_plus.asm"});
        check("#cwapp directive: CLI --target cwapp_880plus still works",
              rp.rc == 0 && rp.out.find("cwapp_880plus") != std::string::npos, rp.out);
    }

    // No regression for the fx-580VN X spelling: `#for 580` + `#cwapp` stays
    // the plain `cwapp` target.
    {
        const std::string src580 =
            "#for 580\n#cwapp\nvoid main() { clear(); while (1) { } }\n";
        auto dt = declared_targets(src580);
        check("#cwapp directive: #for 580 + #cwapp still declares cwapp",
              contains(dt, "cwapp"), ss(dt));
        check("#cwapp directive: source resolver maps #for 580 + #cwapp to cwapp",
              cwapp_target_for_source(src580) == "cwapp");
    }
}
