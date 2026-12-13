// test_cwapp.cpp - cwapp target: a Wiz program living in segment 3 (patched into a
// firmware) (ported from tests/test_cwapp.py).
#include <cstdio>
#include <cstring>
#include <filesystem>
#include <string>

#include "builtin_rom.hpp"
#include "build.hpp"
#include "cwlink.hpp"
#include "cwmode.hpp"
#include "cwmode_880plus.hpp"
#include "harness.hpp"
#include "patch.hpp"
#include "sha256.hpp"
#include "targets.hpp"
#include "ram_policy_880plus.hpp"

using namespace wt;

namespace {

std::string bin_sibling(const std::string& name) {
    return (std::filesystem::path(g_wizc()).parent_path() / name).string();
}

Machine run_built(wiz::BuildResult br, const std::string& tg, long steps, bool press = false,
                  long press_steps = 0, const std::string& key = "") {
    int csr = -1, pc = -1;
    std::vector<std::pair<int, int>> stop;
    if (tg == "cwapp") {
        // Enter through _TRAMP with the app's mode id, like the firmware's
        // set_mode hook does (this also clears the boot-path flag).
        int tramp = br.syms.at("_TRAMP");
        csr = tramp >> 16;
        pc = tramp & 0xFFFF;
        // MENU/exit() draw the firmware mode menu through 2:AD4C; the reset
        // handler is only the fallback when the saved stack did not fit.
        stop = {{2, 0xAD4C}, {2, 0x5E22}, {0, 0xA1CE}};
    }
    wiz::U8 m(br.rom, {}, tg, csr, pc, stop);
    if (csr >= 0) m.r[8] = 0xE0;
    if (press) m.run(press_steps);
    if (press) {
        int k = wiz::key_consts(tg).at(key);
        m.keys.push_back(key_pair(k));
    }
    std::string why = m.run(steps);
    return Machine{std::move(m), br.variables, why, br.rom, br.full_asm, br.syms};
}

Machine run_app(const std::string& src, const std::string& tg, long steps, bool press = false,
                long press_steps = 0, const std::string& key = "") {
    return run_built(wiz::build_source(src, tg), tg, steps, press, press_steps, key);
}

Machine run_cwiz_app(const std::string& src, long steps, bool press = false, long press_steps = 0,
                     const std::string& key = "") {
    return run_built(wiz::build_cwiz(src, "cwapp"), "cwapp", steps, press, press_steps, key);
}

int run_prog(const std::string& prog, const std::vector<std::string>& args, std::string* out) {
    std::string cmd = "'" + prog + "'";
    for (auto& a : args) cmd += " '" + a + "'";
    cmd += " 2>&1";
    FILE* p = popen(cmd.c_str(), "r");
    if (!p) return -1;
    char buf[4096];
    while (std::fgets(buf, sizeof(buf), p)) {
        if (out) *out += buf;
    }
    int st = pclose(p);
    return WIFEXITED(st) ? WEXITSTATUS(st) : st;
}

}  // namespace

void wt::run_cwapp() {
    std::string SRC = wiz::read_text_file(root_path("examples/cwapp/02_app_hello.wz"));
    wiz::BuildResult br = wiz::build_source(SRC, "cwapp");
    check("cwapp: code is placed at 3:0E40 (trampoline first)",
          br.syms.at("_TRAMP") == 0x30E40 && br.syms.at("_APP") > 0x30E40);
    bool blank = true;
    size_t lim = std::min<size_t>(0x30E40, br.rom.size());
    for (size_t i = 0; i < lim; i++)
        if (br.rom[i] != 0xFF) blank = false;
    check("cwapp: nothing is emitted before 3:0E40 (image below it is blank flash, 0xFF)", blank);

    Machine a = run_app(SRC, "cwapp", 3000000);
    std::string cw_src = SRC;
    cw_src = wiz::replace_all(cw_src, "for cwapp", "for cw");
    cw_src = wiz::replace_all(cw_src, "exit()", "pass");
    Machine b = run_app(cw_src, "cw", 3000000);
    int hashes = 0;
    for (char ch : a.m.ascii())
        if (ch == '#') hashes++;
    check("cwapp: screen is pixel-identical to the same program built for cw (segment 0)",
          a.m.ascii() == b.m.ascii() && hashes > 50, std::to_string(hashes));
    Machine c = run_app(SRC, "cwapp", 6000000, true, 1500000, "K_AC");
    check("cwapp: AC reaches key_down and the app's exit() opens the firmware menu",
          c.why == "stop at 2:AD4C", c.why);

    // Key polling app: AC must come back as scan index 34, MENU must leave
    // through the saved set_mode continuation without a reset, and exit() /
    // returning from main() must use the same clean path.
    const std::string key_src =
        "int R = -2;\n"
        "void main() { while (1) { int k = key(); if (k >= 0) { R = k; delay(1); } } }\n";
    Machine ac = run_cwiz_app(key_src, 2000000, true, 300000, "K_AC");
    check("cwapp: key() returns K_AC (34) while the app keeps running",
          uvar_of(ac.m, ac.vars, "R") == 34 && ac.why == "max steps",
          wiz::fmt("%d %s", uvar_of(ac.m, ac.vars, "R"), ac.why.c_str()));
    Machine menu = run_cwiz_app(key_src, 3000000, true, 1500000, "K_MENU");
    check("cwapp: MENU opens the firmware menu without resetting",
          menu.why == "stop at 2:AD4C", menu.why);

    const std::string exit_src = "void main() { clear(); render(); exit(); }\n";
    Machine ex = run_cwiz_app(exit_src, 3000000);
    check("cwapp: exit() opens the firmware menu without resetting", ex.why == "stop at 2:AD4C",
          ex.why);
    const std::string ret_src = "void main() { clear(); render(); }\n";
    Machine rt = run_cwiz_app(ret_src, 3000000);
    check("cwapp: returning from main() opens the firmware menu without resetting",
          rt.why == "stop at 2:AD4C", rt.why);

    // Shift+AC (OFF) follows the stock power-off path: LCD off (F03D), FCON
    // clear (F00A), every interrupt masked (F010..F017), then STOPACP/SBYCON.
    {
        const std::string off_src = "void main() { while (1) { key(); delay(1); } }\n";
        wiz::BuildResult ob = wiz::build_cwiz(off_src, "cwapp");
        int tramp = ob.syms.at("_TRAMP");
        const auto& kc = wiz::key_consts("cwapp");
        wiz::U8 m(ob.rom,
                  {key_pair(kc.at("K_SHIFT")), key_pair(kc.at("K_AC"))},
                  "cwapp", tramp >> 16, tramp & 0xFFFF, {});
        m.r[8] = 0xE0;
        std::string why = m.run(2000000);
        bool masked = true;
        for (int i = 0; i < 8; i++)
            if (m.mem[0xF010 + i] != 0) masked = false;
        check("cwapp: Shift+AC powers down (F03D/F00A cleared, F008=0xA0, F009=0x02)",
              m.mem[0xF03D] == 0 && m.mem[0xF00A] == 0 && m.mem[0xF008] == 0xA0 &&
                  m.mem[0xF009] == 0x02 && masked,
              wiz::fmt("F03D=%02X F00A=%02X F008=%02X F009=%02X %s", m.mem[0xF03D],
                       m.mem[0xF00A], m.mem[0xF008], m.mem[0xF009], why.c_str()));
    }

    // wizc embeds the 580 ROM and patches #cwapp programs without --cwapp.
    {
        namespace fs = std::filesystem;
        fs::path dir = fs::path(wt::root_path("temp/cwapp"));
        std::error_code ec;
        fs::create_directories(dir, ec);
        const std::string src =
            "#for 580\n"
            "void reveal() { }\n"
            "#cwapp\n"
            "#slot 9\n"
            "void reveal() { exit(); }\n"
            "----\n"
            "void main() { clear(); while (1) { } }\n";
        check("test setup: writes a #slot source", wiz::write_text_file((dir / "slot.cwiz").string(), src), "");
        CliResult r = cli_run(dir.string(), {"slot.cwiz", "-o", "slot.bin", "--no-asm"});
        check("wizc: #cwapp is patched automatically (no --cwapp)", r.rc == 0, r.out);
        bool ok = false;
        std::vector<uint8_t> bin = wiz::read_binary_file((dir / "slot.bin").string(), &ok);
        check("wizc: output is a complete 256 KB ROM", ok && bin.size() == 262144,
              std::to_string(bin.size()));
        if (bin.size() == 262144) {
            check("wizc: installs the seg-3 hook", bin[0x25E1E] == 0x00 && bin[0x25E1F] == 0xF3 &&
                                                    bin[0x25E20] == 0x40 && bin[0x25E21] == 0x0E,
                  wiz::fmt("%02x %02x %02x %02x", bin[0x25E1E], bin[0x25E1F], bin[0x25E20],
                           bin[0x25E21]));
            const size_t slot9 = 0x7FF8 + 6 * 8 + 2;
            check("wizc: selects the #slot menu entry", bin[slot9] == 0xE0 && bin[slot9 + 1] == 0x00,
                  wiz::fmt("%02x %02x", bin[slot9], bin[slot9 + 1]));
        }
        std::string runlog;
        int rc = run_prog(bin_sibling("wizrun"),
                          {(dir / "slot.bin").string(), "580", "--steps", "5000"}, &runlog);
        check("wizrun: runs the patched .bin with a model number", rc == 0 && runlog.find("ran") != std::string::npos,
              runlog);
    }

    // Regression: the default internal target is cwii, not the user-facing
    // string "880"; wizrun must still pick the 880 memory map.
    {
        std::string runlog;
        int rc = run_prog(bin_sibling("wizrun"),
                          {root_path("examples/hello/01_hello.cwiz"), "--steps", "300000"},
                          &runlog);
        check("wizrun: a default 880 source runs on the cwii memory map",
              rc == 0 && runlog.find("write to ROM") == std::string::npos, runlog);
        runlog.clear();
        rc = run_prog(bin_sibling("wizrun"),
                      {root_path("examples/hello/01_hello.cwiz"), "--keys", "0xF801"},
                      &runlog);
        check("wizrun: an out-of-range key code is rejected", rc != 0 &&
                  runlog.find("out of range") != std::string::npos,
              runlog);
    }

    // ROM-level checks on the patched image.  The baseline is the bundled
    // firmware dump embedded in wizcore, written under the repo temp area.
    std::string fixture = root_path("temp/cwapp/baseline.bin");
    std::filesystem::create_directories(std::filesystem::path(fixture).parent_path());
    std::vector<uint8_t> baseline(wiz::kFx580VnRom,
                                  wiz::kFx580VnRom + wiz::kFx580VnRomSize);
    // The bundled dump is the known-variant image used by wizc's patcher; make
    // the menu hook bytes match the expected sequence so patch_menu accepts it.
    if (baseline.size() > 0x25E21) {
        baseline[0x25E1E] = 0x03;
        baseline[0x25E1F] = 0xE8;
        baseline[0x25E20] = 0x30;
        baseline[0x25E21] = 0x68;
    }
    wiz::write_binary_file(fixture, baseline);
    std::vector<std::string> candidates = {fixture};
    for (const auto& rp : candidates) {
        std::string out = wt::root_path("temp/cwapp/_cwapp_patched.bin");
        std::string log;
        int rc = run_prog(bin_sibling("patch_menu"),
                          {rp, root_path("examples/cwapp/02_app_hello.wz"), out}, &log);
        check("patch_menu.py runs on the sample ROM", rc == 0, log);
        bool ok1 = false, ok2 = false;
        std::vector<uint8_t> pr = wiz::read_binary_file(out, &ok1);
        std::vector<uint8_t> orig = wiz::read_binary_file(rp, &ok2);
        if (ok1 && ok2) {
            bool only = true;
            for (size_t i = 0; i < orig.size(); i++)
                if (i < pr.size() && orig[i] != pr[i]) {
                    bool inrange = (i >= 0x25E1E && i < 0x25E22) ||
                                   (i >= 0x29448 && i < 0x2944C) || i == 0x8000 || i >= 0x30E40;
                    if (!inrange) only = false;
                }
            check("patch changes only the hook, the boot dispatcher, one menu byte and the "
                  "program area",
                  only);

            const uint32_t bd = (uint32_t)br.syms.at("_BOOT_DISPATCH");
            check("patch: the power-on dispatcher branches to _BOOT_DISPATCH",
                  pr.size() > 0x2944B && pr[0x29448] == 0x01 &&
                      pr[0x29449] == (uint8_t)(0xF0 | ((bd >> 16) & 0xF)) &&
                      pr[0x2944A] == (uint8_t)(bd & 0xFF) &&
                      pr[0x2944B] == (uint8_t)((bd >> 8) & 0xFF),
                  wiz::fmt("%02X %02X %02X %02X -> %05X", pr[0x29448], pr[0x29449],
                           pr[0x2944A], pr[0x2944B], bd));

            // A reboot reaches the mode dispatcher with the running mode id.  E0
            // must re-enter the app; every other id must fall through to the
            // stock menu function so MENU/0x0D still paints the menu.
            {
                wiz::U8 m(pr, {}, "cwapp", bd >> 16, bd & 0xFFFF, {{2, 0xE234}});
                m.r[0] = 0x0D;
                std::string why = m.run(100000);
                check("boot dispatcher: mode 0D falls through to the stock menu at 2:E234",
                      why == "stop at 2:E234", why);
            }
            {
                const uint32_t app_addr = (uint32_t)br.syms.at("_APP");
                wiz::U8 m(pr, {}, "cwapp", bd >> 16, bd & 0xFFFF,
                          {{(int)(app_addr >> 16), (int)(app_addr & 0xFFFF)}});
                m.r[0] = 0xE0;
                std::string why = m.run(100000);
                check("boot dispatcher: mode E0 re-enters the app on the boot path",
                      why == wiz::fmt("stop at %X:%04X", app_addr >> 16, app_addr & 0xFFFF) &&
                          m.mem[0xE7F4] == 1,
                      why);
            }
            struct MC {
                int mode;
                int csr, pc;
            };
            MC modes[] = {{0x03, 2, 0x5E88}, {0x06, 2, 0x5E22}, {0x45, 2, 0x5E22}};
            for (auto& mm : modes) {
                wiz::U8 m(pr, {}, "cwapp", 3, 0x0E40, {{2, 0x5E88}, {2, 0x5E22}});
                m.r[8] = mm.mode;
                m.run(100000);
                check(wiz::fmt("trampoline: mode %02X continues at %X:%04X", mm.mode, mm.csr, mm.pc),
                      m.csr == mm.csr && m.pc == mm.pc);
            }
        }
        break;
    }

    // Non-cwapp images must stay byte-identical.  These SHA-256 values were
    // recomputed for the current runtime, which now includes the unsigned-int
    // helpers (__udiv16/__shr16); the cwapp-only runtime lines are filtered out.
    {
        std::string hello = wiz::read_text_file(root_path("examples/hello/01_hello.cwiz"));
        const std::string hcw = wt::sha256_hex(wiz::build_cwiz(hello, "cw").rom);
        const std::string hcwii = wt::sha256_hex(wiz::build_cwiz(hello, "cwii").rom);
        check("non-cwapp: cw runtime image is unchanged",
              hcw == "2f62e8220c17001ae4a2db96e03ade1c716831e86225cafcb75b9206cdaf42be", hcw);
        check("non-cwapp: cwii runtime image is unchanged",
              hcwii == "cafb81c6772ced28b27b9b70ee1550bee37163fe4ccf0b318d2a159bdba80ee5", hcwii);
    }
}

// --- genuine #cwapp for the fx-92B Secondaire (CWII / nX-U8/100) -----------
void wt::run_cwapp_cwii() {
    using namespace wiz;
    const Target& t = get_target("cwapp_cwii");
    check("cwapp_cwii: target exists with the CWII chip/core and rom_seg != 0",
          t.name == "cwapp_cwii" && t.chip == "ML620909" && t.core == "nX-U8/100" &&
              t.planes == 2 && t.rows == 64 && t.rom_seg != 0,
          fmt("%s %s seg=%d rows=%d", t.chip.c_str(), t.core.c_str(), t.rom_seg, t.rows));
    check("cwapp_cwii: globals/heap window is below SB2 and the app stack",
          !t.alloc_windows.empty() && t.alloc_windows[0].first == 0xA800 &&
              t.alloc_windows[0].second == 0xC9FF);
    bool has_sb2 = false, has_sys = false;
    for (const auto& r : t.reserved_ram) {
        if (r.first == 0xCA54 && r.second == 0xE253) has_sb2 = true;
        if (r.first == 0x9000 && r.second == 0x91FF) has_sys = true;
    }
    check("cwapp_cwii: SB2 and the firmware variable page are excluded", has_sb2 && has_sys);
    // __rpeek must treat the app's 0xA800..0xC9FF globals as RAM, not ROM,
    // otherwise text() loops forever on a RAM char buffer instead of drawing.
    {
        const std::string rt = runtime_for(t, false, false, RuntimePart::Full);
        check("cwapp_cwii: __rpeek RAM threshold covers 0xA800 globals",
              rt.find("CMP R1, #090H") != std::string::npos &&
                  rt.find("CMP R1, #0D0H") == std::string::npos);
        const std::string rt580 = runtime_for(get_target("cwapp"), false, false,
                                              RuntimePart::Full);
        check("cwapp: __rpeek keeps the 580's 0xD000 threshold",
              rt580.find("CMP R1, #0D0H") != std::string::npos);
    }
    for (const char* alias : {"cwapp880", "cwappcwii", "880app", "cwapp_cwii"}) {
        auto c = canonical(alias);
        check(fmt("cwapp_cwii: target alias %s still canonicalises", alias),
              c && *c == "cwapp_cwii");
    }

    const std::string SRC =
        "#for 880\n"
        "#cwapp 1 \"TEST\"\n"
        "void main() { clear(); print(0,8,\"HI\"); render(); while(1){ if(key()==48) exit(); } }\n";
    const uint32_t ORG = 0x503BA;  // signature-discovered free flash on EY-007A
    BuildResult br;
    bool built = true;
    try {
        br = build_cwiz(SRC, "cwapp_cwii", "cwapp_cwii_test.cwiz", ORG);
    } catch (const std::exception& e) {
        built = false;
        check(std::string("cwapp_cwii: build fails: ") + e.what(), false);
    }
    if (built) {
        check("cwapp_cwii: app entry and return trampoline are in the 0x5xxxx window",
              br.syms.count("_APP") && br.syms.at("_APP") > (int)ORG &&
                  br.syms.count("__cwapp_return") &&
                  br.syms.at("__cwapp_return") > (int)ORG,
              br.syms.count("_APP") ? fmt("entry %X", br.syms.at("_APP")) : "no _APP");
        const int ret = br.syms.at("__cwapp_return");
        const uint8_t* p = br.rom.data() + ret;
        check("cwapp_cwii: trampoline loads the 0x9200/0x9201 save pointer",
              p[0] == 0x10 && p[1] == 0x90 && p[2] == 0x00 && p[3] == 0x92 &&
                  p[4] == 0x10 && p[5] == 0x91 && p[6] == 0x01 && p[7] == 0x92);
        check("cwapp_cwii: no 580 mode-menu call or D111/D113 poke in the trampoline",
              br.full_asm.find("2AD4C") == std::string::npos &&
                  br.full_asm.find("D111") == std::string::npos &&
                  br.full_asm.find("D113") == std::string::npos);
        check("cwapp_cwii: exit returns with POP PC into the cwmode dispatcher",
              br.full_asm.find("pop pc") != std::string::npos);
    }

    // The full link path is exercised when a real CWII ROM is available.  It
    // is deliberately optional: the unit suite must run without /Applications.
    const char* env_rom = std::getenv("WIZ_92B_ROM");
    std::string rom_path = env_rom ? env_rom
        : "/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-92B Secondaire/rom.bin";
    bool ok = false;
    std::vector<uint8_t> base = read_binary_file(rom_path, &ok);
    if (ok && base.size() >= 0x60000) {
        namespace fs = std::filesystem;
        fs::path dir = fs::temp_directory_path() / "wiz_cwapp_cwii_test";
        fs::create_directories(dir);
        const std::string src_path = (dir / "app.cwiz").string();
        const std::string project_path = (dir / "project.cwapplink").string();
        write_text_file(src_path, SRC);
        write_text_file(project_path, "#nosharedruntime\napp.cwiz\n");
        const CwappLinkResult lr = build_cwapplink(project_path, base, false);
        check("cwapp_cwii: .cwapplink builds a 92B ROM without --force", lr.ok, lr.error);
        if (lr.ok) {
            check("cwapp_cwii: the linked image is a complete ROM",
                  lr.rom.size() == base.size() && lr.apps.size() == 1);
            const cwmode::Analysis a = cwmode::analyze(base, cwmode::Model::Cw880);
            check("cwapp_cwii: the base ROM has valid CWII signatures", a.ok, a.error);
            check("cwapp_cwii: cwmode incremented the firmware mode count",
                  a.ok && lr.rom[a.mode_num_addr] == (uint8_t)(a.mode_count + 1));
            if (a.ok) {
                // The mode dispatcher must BL the app entry.  BL encoding is
                // 01 F{(addr>>16)&0xf} lo hi, stored little-endian as F5 01 lo hi
                // for a 0x5xxxx target (see cwmode::BL / the live disassembly).
                const uint32_t entry = lr.apps[0].entry;
                const uint8_t bl[4] = {0x01, 0xF5, (uint8_t)(entry & 0xFF),
                                       (uint8_t)((entry >> 8) & 0xFF)};
                bool launches_app = false;
                for (size_t i = 0; i + 4 <= lr.rom.size(); i++)
                    if (std::memcmp(lr.rom.data() + i, bl, 4) == 0) { launches_app = true; break; }
                check("cwapp_cwii: cwmode dispatcher calls the app's _APP", launches_app);
            }
        }
    }
}

// --- genuine #cwapp for the fx-880BTG PLUS (FY-523A, u16_mode=true) --------
void wt::run_cwapp_880plus() {
    using namespace wiz;
    const Target& t = get_target("cwapp_880plus");
    check("cwapp_880plus: target exists with ML620909 / nX-U16 core and rom_seg != 0",
          t.name == "cwapp_880plus" && t.chip == "ML620909" && t.core == "nX-U16/100" &&
              t.planes == 2 && t.rows == 64 && t.rom_seg != 0,
          fmt("%s %s seg=%d rows=%d", t.chip.c_str(), t.core.c_str(), t.rom_seg, t.rows));
    check("cwapp_880plus: globals/heap window is 0xA800..0xC9FF (below SB2)",
          !t.alloc_windows.empty() && t.alloc_windows[0].first == 0xA800 &&
              t.alloc_windows[0].second == 0xC9FF);
    bool has_sb2 = false, has_sys = false, has_stack = false;
    for (const auto& r : t.reserved_ram) {
        if (r.first == 0xCA54 && r.second == 0xE253) has_sb2 = true;
        if (r.first == 0x9000 && r.second == 0x91FF) has_sys = true;
        if (r.first == 0x9800 && r.second == 0xA7FF) has_stack = true;
    }
    check("cwapp_880plus: SB2, app stack and firmware variable page are excluded",
          has_sb2 && has_sys && has_stack);
    {
        const std::string rt = runtime_for(t, false, false, RuntimePart::Full);
        check("cwapp_880plus: __rpeek RAM threshold covers 0xA800 globals",
              rt.find("CMP R1, #090H") != std::string::npos &&
                  rt.find("CMP R1, #0D0H") == std::string::npos);
    }
    check("cwapp_880plus: FY-523A RAM policy rejects SB2 and the firmware stack",
          ram880plus::overlaps(0xCA54, 1) && ram880plus::overlaps(0xE254, 1) &&
              !ram880plus::overlaps(0xA800, 0x100));
    for (const char* alias : {"cwapp880plus", "880plusapp", "cwapp_880plus"}) {
        auto c = canonical(alias);
        check(fmt("cwapp_880plus: alias %s canonicalises", alias),
              c && *c == "cwapp_880plus");
    }
    // Both CWII-family app targets select the `for 880` source section.
    const std::string SRC =
        "#for 880\n"
        "#cwapp 1 \"APP\"\n"
        "void main() { clear(); print(0,8,\"HI\"); render(); while(1){ if(key()==48) exit(); } }\n";
    bool section_ok = true;
    try {
        std::string sel = select_sections(SRC, t);
        section_ok = sel.find("void main()") != std::string::npos;
    } catch (const std::exception&) { section_ok = false; }
    check("cwapp_880plus: selects the 'for 880' section", section_ok);

    const uint32_t ORG = 0x5C812;  // signature-discovered free flash on FY-523A
    BuildResult br;
    bool built = true;
    try {
        br = build_cwiz(SRC, "cwapp_880plus", "cwapp_880plus_test.cwiz", ORG);
    } catch (const std::exception& e) {
        built = false;
        check(std::string("cwapp_880plus: build fails: ") + e.what(), false);
    }
    if (built) {
        check("cwapp_880plus: app entry and return trampoline are in the 0x5xxxx window",
              br.syms.count("_APP") && br.syms.at("_APP") > (int)ORG &&
                  br.syms.count("__cwapp_return") && br.syms.at("__cwapp_return") > (int)ORG,
              br.syms.count("_APP") ? fmt("entry %X", br.syms.at("_APP")) : "no _APP");
        const int ret = br.syms.at("__cwapp_return");
        const uint8_t* p = br.rom.data() + ret;
        check("cwapp_880plus: trampoline restores the 0x9200/0x9201 save pointer",
              p[0] == 0x10 && p[1] == 0x90 && p[2] == 0x00 && p[3] == 0x92 &&
                  p[4] == 0x10 && p[5] == 0x91 && p[6] == 0x01 && p[7] == 0x92);
        check("cwapp_880plus: exit returns with POP PC, no 580 menu call or D111/D113 poke",
              br.full_asm.find("pop pc") != std::string::npos &&
                  br.full_asm.find("2AD4C") == std::string::npos &&
                  br.full_asm.find("D111") == std::string::npos &&
                  br.full_asm.find("D113") == std::string::npos);
        check("cwapp_880plus: FY-523A MENU scan is ki=7/ko=1 (HOME), not 92B's ki=3",
              br.full_asm.find("MOV R2, #01H") != std::string::npos &&
                  br.full_asm.find("MOV R3, #40H") != std::string::npos);
    }

    // Full link path when a real FY-523A ROM is available.  Optional so the
    // unit suite runs without /Applications.
    const char* env_rom = std::getenv("WIZ_880PLUS_ROM");
    std::string rom_path = env_rom ? env_rom
        : "/Applications/CasioEmuMsvc.app/Contents/MacOS/models/fx-880BTG PLUS/rom.bin";
    bool ok = false;
    std::vector<uint8_t> base = read_binary_file(rom_path, &ok);
    if (ok && base.size() >= 0x60000) {
        namespace fs = std::filesystem;
        const cwmode880plus::Analysis a = cwmode880plus::analyze(base);
        check("cwapp_880plus: FY-523A signatures discovered from the stock ROM", a.ok, a.error);
        if (a.ok) {
            check("cwapp_880plus: discovered addresses match the verified FY-523A map",
                  a.mode_num_addr == 0x230C && a.sys_mode_table == 0x655E &&
                      a.sys_str_table == 0x6938 && a.menu_hook == 0xEBF8 &&
                      a.main_hook == 0x3D8FC && a.comp_func == 0x4B338 &&
                      a.mode_hook_1 == 0x49E92 && a.mode_hook_2 == 0x4A10A &&
                      a.code_end == 0x5C812,
                  fmt("count %X table %X str %X menu %X main %X end %X", a.mode_num_addr,
                      a.sys_mode_table, a.sys_str_table, a.menu_hook, a.main_hook, a.code_end));
            fs::path dir = fs::temp_directory_path() / "wiz_cwapp_880plus_test";
            fs::create_directories(dir);
            const std::string src_path = (dir / "app.cwiz").string();
            const std::string project_path = (dir / "project.cwapplink").string();
            write_text_file(src_path, SRC);
            write_text_file(project_path, "#nosharedruntime\napp.cwiz\n");
            const CwappLinkResult lr = build_cwapplink(project_path, base, false);
            check("cwapp_880plus: .cwapplink builds an FY-523A ROM without --force", lr.ok,
                  lr.error);
            if (lr.ok) {
                check("cwapp_880plus: linked image is a complete 512 KiB ROM",
                      lr.rom.size() == base.size() && lr.apps.size() == 1);
                check("cwapp_880plus: firmware mode count incremented",
                      lr.rom[a.mode_num_addr] == (uint8_t)(a.canon.mode_count + 1));
                const uint32_t entry = lr.apps[0].entry;
                const uint8_t bl[4] = {0x01, 0xF5, (uint8_t)(entry & 0xFF),
                                       (uint8_t)((entry >> 8) & 0xFF)};
                bool launches_app = false;
                for (size_t i = 0; i + 4 <= lr.rom.size(); i++)
                    if (std::memcmp(lr.rom.data() + i, bl, 4) == 0) { launches_app = true; break; }
                check("cwapp_880plus: generated dispatcher calls the app's _APP", launches_app);
                const CwappLinkResult lr2 = build_cwapplink(project_path, base, false);
                check("cwapp_880plus: build is deterministic",
                      lr2.ok && sha256_hex(lr.rom) == sha256_hex(lr2.rom));
                // Bytes planted only for signature discovery must not leak into
                // the final ROM outside the patcher's own changes.
                check("cwapp_880plus: planted signature bytes are restored",
                      lr.rom[0xEC86] == base[0xEC86] && lr.rom[0xEC87] == base[0xEC87] &&
                          lr.rom[0x49E80] == base[0x49E80]);
                check("cwapp_880plus: base ROM is not modified in memory",
                      base[a.mode_num_addr] == a.canon.mode_count);

                // Root-cause regression: a large #cwapp (the hex editor) does
                // not fit in the executable segment-5 window (0x5C812..0x5DFFF)
                // and would BRK into the firmware's `B $` halt vector.  It must
                // be relocated to the fully mapped segment 6 at 0x60000, with
                // its ROM-table DSRI prefixes retargeted to bank 6.
                std::string big = "#for 880\n#cwapp 1 \"BIG\"\nrom8 char pad[7000] = {";
                for (int i = 0; i < 7000; i++) big += (i ? ",1" : "1");
                big += "};\nvoid main() { clear(); if (pad[0] == 1) print(0,8,\"OK\"); "
                       "render(); while(1){ if(key()==48) exit(); } }\n";
                const std::string big_src_path = (dir / "big.cwiz").string();
                const std::string big_project_path = (dir / "big.cwapplink").string();
                write_text_file(big_src_path, big);
                write_text_file(big_project_path, "#nosharedruntime\nbig.cwiz\n");
                const CwappLinkResult big_link = build_cwapplink(big_project_path, base, false);
                check("cwapp_880plus: oversized cwapp links without --force", big_link.ok,
                      big_link.error);
                if (big_link.ok) {
                    check("cwapp_880plus: oversized cwapp is relocated to segment 6",
                          big_link.apps.size() == 1 && big_link.apps[0].base == 0x60000 &&
                              big_link.apps[0].entry >= 0x60000,
                          big_link.apps.empty() ? "no app" : fmt("base %X entry %X",
                              big_link.apps[0].base, big_link.apps[0].entry));
                    const uint32_t be = big_link.apps[0].entry;
                    check("cwapp_880plus: relocated entry begins with PUSH LR",
                          be + 2 <= big_link.rom.size() && big_link.rom[be] == 0xCE &&
                              big_link.rom[be + 1] == 0xF8);
                    size_t dsri6 = 0;
                    for (size_t i = big_link.apps[0].base; i + 1 < big_link.rom.size(); i += 2)
                        if (big_link.rom[i] == 0x06 && big_link.rom[i + 1] == 0xE3) dsri6++;
                    check("cwapp_880plus: relocated ROM tables use DSRI #6", dsri6 > 0,
                          fmt("%zu prefixes", dsri6));
                }
            }
        }
    }
}
