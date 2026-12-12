// patch.cpp - the ROM patch engine (see patch.hpp).
#include "patch.hpp"

#include <cstddef>
#include <cstring>
#include <string>
#include <vector>

#include "build.hpp"
#include "common.hpp"
#include "cwlink.hpp"

namespace wiz {
namespace {

constexpr int kRomSize = 262144;
constexpr int kMenuBase = 0x7FF8;  // menu table (580VN X 12); CY-23D 14 at 0x906A
constexpr int kMenuBaseCY23D = 0x906A;
constexpr int kNameBase = 0x5516;
constexpr int kNameBaseCY23D = 0x6332;
constexpr int kMenuSlots = 12;
constexpr int kMenuSlotsCY23D = 14;
constexpr int kHook = 0x25E1E;
constexpr int kHookCY23D = 0x2D542;
const uint8_t kHookOld[4] = {0x03, 0xE8, 0x30, 0x68};
const uint8_t kHookOldCY23D[4] = {0x03, 0x78, 0x3B, 0xC9};
const uint8_t kHookNew[4] = {0x00, 0xF3, 0x40, 0x0E};  // B 3:0E40
constexpr int kBase = 0x30E40;
constexpr int kBootDispatch = 0x29448;  // BL 2:E234 in the stock mode dispatcher
constexpr int kBootDispatchCY23D = 0x32E64;
const uint8_t kBootDispatchOld[4] = {0x01, 0xF2, 0x34, 0xE2};
const uint8_t kBootDispatchOldCY23D[4] = {0x01, 0xF3, 0x40, 0xB2};
const char* kSlotChars = "123456789ABCDEFGHIJKLMNOPQRSTUVWXYZ"; // 1..17 CY-23D needs up to H
inline bool is_cy23d(const std::vector<uint8_t>& r){ return r.size()>=0x40000 && r[0x3FFEE]== 'C' && r[0x3FFEE + 1]=='Y' && r[0x3FFEE + 3]=='2' && r[0x3FFEE + 4]=='3'; }
inline int menu_base(const std::vector<uint8_t>& r){ return is_cy23d(r)? kMenuBaseCY23D : kMenuBase; }
inline int name_base(const std::vector<uint8_t>& r){ return is_cy23d(r)? kNameBaseCY23D : kNameBase; }
inline int menu_slots(const std::vector<uint8_t>& r){ return is_cy23d(r)? kMenuSlotsCY23D : kMenuSlots; }
inline int hook_addr(const std::vector<uint8_t>& r){ return is_cy23d(r)? kHookCY23D : kHook; }
inline const uint8_t* hook_old(const std::vector<uint8_t>& r){ return is_cy23d(r)? kHookOldCY23D : kHookOld; }
inline int boot_dispatch(const std::vector<uint8_t>& r){ return is_cy23d(r)? kBootDispatchCY23D : kBootDispatch; }
inline const uint8_t* boot_old(const std::vector<uint8_t>& r){ return is_cy23d(r)? kBootDispatchOldCY23D : kBootDispatchOld; }

int u16(const std::vector<uint8_t>& r, int o) {
    return r[(size_t)o] | (r[(size_t)o + 1] << 8);
}

std::string cstr(const std::vector<uint8_t>& r, int a) {
    std::string s;
    while (a < (int)r.size() && r[(size_t)a] && s.size() < 40) {
        s += (char)r[(size_t)a];
        a++;
    }
    return s;
}

std::string hex_bytes(const uint8_t* p, size_t n) {
    std::string s;
    for (size_t i = 0; i < n; i++) {
        if (i) s += ' ';
        s += fmt("%02x", p[i]);
    }
    return s;
}

std::string check_menu(const std::vector<uint8_t>& r) {
    int n = menu_slots(r);
    int base = menu_base(r);
    int nb = name_base(r);
    for (int k = 0; k < n; k++) {
        int o = base + 6 * k;
        int ip = u16(r, o), dp = u16(r, o + 4);
        // CY-23D 14th entry has r[dp]=04 (small icon) not 02
        bool is_cy = is_cy23d(r);
        if (!(0x100 <= ip && ip <= kRomSize - 138) || r[(size_t)o + 3] ||
            r[(size_t)dp] != (is_cy && k==13 ? 4 : 2) || r[(size_t)dp + 2] || r[(size_t)dp + 3])
            return fmt("menu entry %c does not look right", kSlotChars[k]);
        std::string s = cstr(r, u16(r, nb + 2 * (r[(size_t)dp + 1] - 2)));
        bool ok = s.size() >= 3;
        for (char c : s)
            if (!((unsigned char)c >= 32 && (unsigned char)c < 127)) ok = false;
        if (!ok) return fmt("menu entry %c: cannot read its name", kSlotChars[k]);
    }
    return "";
}

std::string slot_name(const std::vector<uint8_t>& r, int k) {
    int o = menu_base(r) + 6 * k;
    return cstr(r, u16(r, name_base(r) + 2 * (r[(size_t)u16(r, o + 4) + 1] - 2)));
}

std::string slot_error(int max_slot) {
    return fmt("slot must be 1..%d", max_slot);
}

// Size, menu shape and hook checks shared by both entry points.
bool validate_rom(RomPatchReport& out, const std::vector<uint8_t>& rom, bool allow_hook_mismatch) {
    if ((int)rom.size() != kRomSize) {
        out.error = fmt("ROM is %d bytes; an fx-580VN X dump is %d", (int)rom.size(), kRomSize);
        return false;
    }
    std::string bad = check_menu(rom);
    if (!bad.empty()) {
        out.error = "this does not look like the ROM these addresses were read from: " + bad;
        return false;
    }
    int hook = hook_addr(rom);
    if (std::memcmp(&rom[(size_t)hook], hook_old(rom), 4) != 0) {
        if (!allow_hook_mismatch) {
            out.error = fmt("set_mode at %05X is %s, expected %s (different firmware?)", hook,
                            hex_bytes(&rom[(size_t)hook], 4).c_str(),
                            hex_bytes(hook_old(rom), 4).c_str());
            return false;
        }
        out.hook_forced = true;
        out.warnings.push_back(fmt("set_mode at %05X is %s; writing the hook anyway", hook,
                                   hex_bytes(&rom[(size_t)hook], 4).c_str()));
    }

    // Warn about slots whose mode id jumps into seg-3 stubs (0xFF) in this ROM.
    const int broken_modes[] = {0x06, 0x07, 0x0C, 0x88};
    std::vector<std::string> broken;
    int n = menu_slots(rom);
    int base = menu_base(rom);
    for (int k = 0; k < n; k++) {
        int m = rom[(size_t)(base + 6 * k + 2)];
        for (int b : broken_modes)
            if (b == m) broken.push_back(std::string(1, kSlotChars[k]));
    }
    if (!broken.empty())
        out.warnings.push_back(fmt("menu slots %s use firmware modes that jump to unimplemented "
                                   "seg-3 stubs in this ROM; selecting them on the real calculator "
                                   "will crash (a ROM issue, not the patch)",
                                   join(broken, ",").c_str()));
    return true;
}

// Write a compiled cwapp image into `rom` and select `slot`.
void apply_program(RomPatchReport& out, std::vector<uint8_t>& rom, const BuildResult& br,
                   int slot, bool force, bool patch_boot_entry) {
    out.slot = slot;
    std::vector<uint8_t> code;
    if (br.rom.size() > (size_t)kBase) code.assign(br.rom.begin() + kBase, br.rom.end());
    out.code_size = (int)code.size();

    if ((long)kBase + (long)code.size() > kRomSize) {
        out.error = fmt("program is %d bytes, only %d fit", (int)code.size(), kRomSize - kBase);
        return;
    }
    if (!force && !is_cy23d(rom)) {
        for (size_t i = 0; i < code.size(); i++)
            if (rom[(size_t)kBase + i] != 0xFF) {
                out.error = fmt("%05X.. is not free flash (not all FF); use force to overwrite anyway",
                                kBase);
                return;
            }
    }

    int hook = hook_addr(rom);
    // Debug: log which ROM type is detected
    out.changes.push_back(fmt("ROM type %s menu_base %04X hook %05X boot %05X", is_cy23d(rom)?"CY-23D":"580", menu_base(rom), hook, boot_dispatch(rom)));
    for (size_t i = 0; i < code.size(); i++) rom[(size_t)kBase + i] = code[i];
    out.changes.push_back(fmt("%05X  program (%d bytes)", kBase, (int)code.size()));
    for (int i = 0; i < 4; i++) rom[(size_t)hook + i] = kHookNew[i];
    out.changes.push_back(fmt("%05X  hook  %s -> %s", hook,
                              hex_bytes(hook_old(rom), 4).c_str(), hex_bytes(kHookNew, 4).c_str()));

    if (patch_boot_entry) {
        auto boot_sym = br.syms.find("_BOOT_DISPATCH");
        if (boot_sym == br.syms.end()) {
            out.error = "the cwapp image has no _BOOT_DISPATCH entry";
            return;
        }
        const uint32_t boot = (uint32_t)boot_sym->second;
        int boot_addr = boot_dispatch(rom);
        if (std::memcmp(&rom[(size_t)boot_addr], boot_old(rom), 4) != 0)
            out.warnings.push_back(fmt(
                "mode dispatcher at %05X is not the known BL 2:E234; ON/reboot may not "
                "relaunch the app", boot_addr));
        rom[(size_t)boot_addr] = 0x01;
        rom[(size_t)boot_addr + 1] = (uint8_t)(0xF0 | ((boot >> 16) & 0x0F));
        rom[(size_t)boot_addr + 2] = (uint8_t)(boot & 0xFF);
        rom[(size_t)boot_addr + 3] = (uint8_t)((boot >> 8) & 0xFF);
        out.changes.push_back(fmt("%05X  boot dispatcher BL 2:E234 -> BL %05X", boot_addr,
                                  boot));
    }

    int base = menu_base(rom);
    int o = base + 6 * (slot - 1) + 2;
    std::string old = hex_bytes(&rom[(size_t)o], 2);
    std::string name = slot_name(rom, slot - 1);
    rom[(size_t)o] = 0xE0;
    rom[(size_t)o + 1] = 0;
    out.changes.push_back(
        fmt("%05X  menu slot %c (%s) mode id %s -> E0 00", o, kSlotChars[slot - 1], name.c_str(),
            old.c_str()));

    auto app_it = br.syms.find("_APP");
    out.app_entry = app_it == br.syms.end() ? 0 : (uint32_t)app_it->second;
    out.rom = std::move(rom);
    out.ok = true;
}

}  // namespace

std::string validate_580_rom(const std::vector<uint8_t>& rom, bool allow_hook_mismatch) {
    RomPatchReport out;
    if (!validate_rom(out, rom, allow_hook_mismatch)) return out.error;
    return "";
}

RomPatchReport patch_rom(std::vector<uint8_t> rom, const std::string& source,
                         const std::string& source_name, int slot, bool force,
                         bool allow_hook_mismatch, bool patch_boot_entry) {
    RomPatchReport out;
    out.slot = slot;

    BuildResult br;
    try {
        if (ends_with(source_name, ".cwiz"))
            br = build_cwiz(source, "cwapp", source_name);
        else
            br = build_source(source, "cwapp");
    } catch (const CompileError& e) {
        out.error = e.what();
        out.error_line = e.line;
        out.error_col = e.col;
        return out;
    } catch (const std::exception& e) {
        out.error = e.what();
        return out;
    }

    // #cwapp-replace is a slot replacement, not an appended mode: use the
    // legacy patch path even when the source used the extra #cwapp form.
    if (br.cwapp_extra && br.cwapp_replace_slot == 0) {
        CwappLinkResult lr = build_cwapp_single(source_name, rom, force);
        for (const std::string& warning : lr.warnings) out.warnings.push_back(warning);
        if (!lr.ok) {
            out.error = lr.error;
            out.error_file = lr.error_file;
            out.error_line = lr.error_line;
            return out;
        }
        if (!lr.apps.empty()) {
            const CwappLinkApp& app = lr.apps.front();
            out.slot = app.slot;
            out.code_size = (int)app.size;
            out.app_entry = app.entry;
        }
        out.rom = std::move(lr.rom);
        out.changes = lr.summary;
        out.ok = true;
        return out;
    }

    if (!validate_rom(out, rom, allow_hook_mismatch)) return out;

    if (slot <= 0)
        slot = br.cwapp_replace_slot > 0 ? br.cwapp_replace_slot : br.slot;
    out.slot = slot;
    int max_slot = menu_slots(rom) + 3; // allow 15 for 12, 15-17 for 14 etc.
    if (!(1 <= slot && slot <= max_slot)) {
        out.error = slot_error(max_slot);
        return out;
    }
    apply_program(out, rom, br, slot, force, patch_boot_entry);
    return out;
}

RomPatchReport patch_rom_image(std::vector<uint8_t> rom, const BuildResult& image, int slot,
                               bool force, bool allow_hook_mismatch, bool patch_boot_entry) {
    RomPatchReport out;
    out.slot = slot;

    if (image.cwapp_extra && image.cwapp_replace_slot == 0) {
        out.error = "the extra #cwapp form needs its source file; use the .cwapplink builder";
        return out;
    }
    if (!validate_rom(out, rom, allow_hook_mismatch)) return out;

    if (slot <= 0)
        slot = image.cwapp_replace_slot > 0 ? image.cwapp_replace_slot : image.slot;
    out.slot = slot;
    int max_slot2 = menu_slots(rom) + 3;
    if (!(1 <= slot && slot <= max_slot2)) {
        out.error = slot_error(max_slot2);
        return out;
    }
    apply_program(out, rom, image, slot, force, patch_boot_entry);
    return out;
}

}  // namespace wiz
