// test_patch.cpp - the shared build_patched_cwiz() full-ROM API.
//
// The CLI used to keep the #patch relocation path to itself; build_patched_cwiz()
// now owns it for both wizc and the IDE toolchain.  These checks exercise that
// API directly against the stock CY-23D dump, without going through a driver
// and without writing any files.
#include <string>
#include <vector>

#include "build.hpp"
#include "harness.hpp"

namespace {

const char* kPatchSource =
    "#patch cwreloc1\n"
    "void main() { clear(); print(1, 1, \"hi\"); while (1) { delay(1); } }\n";

std::vector<uint8_t> stock_rom() {
    bool ok = false;
    std::vector<uint8_t> rom = wiz::read_binary_file(wt::root_path("CY-23D/rom.bin"), &ok);
    return ok ? rom : std::vector<uint8_t>();
}

bool has_key(const std::string& text, const char* key) {
    return text.find(std::string("\"") + key + "\"") != std::string::npos;
}

}  // namespace

namespace wt {

void run_patch() {
    const std::vector<uint8_t> rom = stock_rom();
    check("#patch: CY-23D stock ROM is available", rom.size() == 262144,
          "expected 262144 bytes, got " + std::to_string(rom.size()));
    if (rom.size() != 262144) return;

    std::string desc;
    std::vector<std::string> notes, warnings;
    wiz::BuildResult br;
    std::string error;
    try {
        br = wiz::build_patched_cwiz(kPatchSource, "t.cwiz", rom, desc, notes, warnings);
    } catch (const std::exception& e) {
        error = e.what();
    }
    check("#patch: build_patched_cwiz succeeds", error.empty(), error);
    if (!error.empty()) return;

    check("#patch: full 262144-byte patched ROM", br.rom.size() == 262144,
          "got " + std::to_string(br.rom.size()) + " bytes");
    check("#patch: already-patched image has no pending patch", br.patch_target.empty());
    check("#patch: assembler listing is retained", !br.full_asm.empty());

    check("#patch: descriptor has dispatch_case", has_key(desc, "dispatch_case"), desc);
    check("#patch: descriptor has new_entry", has_key(desc, "new_entry"), desc);
    check("#patch: descriptor has halt_addr", has_key(desc, "halt_addr"), desc);
    check("#patch: descriptor has exit_stub", has_key(desc, "exit_stub"), desc);
    check("#patch: notes record the modified regions", !notes.empty());

    // No #patch directive: a clear CompileError, not a silent blob build.
    std::string d2;
    std::vector<std::string> n2, w2;
    std::string missing;
    try {
        wiz::build_patched_cwiz("void main() { }", "plain.cwiz", rom, d2, n2, w2);
    } catch (const wiz::CompileError& e) {
        missing = e.what();
    }
    check("#patch: missing directive throws CompileError", !missing.empty());
    check("#patch: missing-directive error mentions #patch",
          missing.find("#patch") != std::string::npos, missing);

    // A bad base ROM must fail loudly rather than emit a short image.
    std::string d3;
    std::vector<std::string> n3, w3;
    std::string bad;
    try {
        wiz::build_patched_cwiz(kPatchSource, "t.cwiz", std::vector<uint8_t>(1024),
                                d3, n3, w3);
    } catch (const wiz::CompileError& e) {
        bad = e.what();
    }
    check("#patch: bad base ROM throws CompileError", !bad.empty());
    check("#patch: patch failure error is reported",
          bad.find("#patch failed") != std::string::npos, bad);
}

}  // namespace wt
