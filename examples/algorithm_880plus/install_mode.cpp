// install_mode.cpp - install the Algorithm mode into FY-523A using the
// existing, proven cwmode writer with the FY-523A signature adapter.
// Read-only consumer of compiler/src; nothing under compiler/** is edited.
#include "cwmode.hpp"
#include "cwmode_880plus.hpp"

#include <cstdint>
#include <fstream>
#include <iostream>
#include <iterator>
#include <vector>

using namespace wiz;

static std::vector<uint8_t> read(const char* p) {
    std::ifstream f(p, std::ios::binary);
    return std::vector<uint8_t>(std::istreambuf_iterator<char>(f),
                                std::istreambuf_iterator<char>());
}
static void write(const char* p, const std::vector<uint8_t>& b) {
    std::ofstream f(p, std::ios::binary);
    f.write((const char*)b.data(), (std::streamsize)b.size());
}

// 64x16 two-plane icon -> RGBA image whose pack_set3 output is byte-identical.
static cwmode::Image icon_from_planes(const std::vector<uint8_t>& b, uint32_t at) {
    cwmode::Image im;
    im.width = 64; im.height = 16; im.rgba.assign(64 * 16 * 4, 0);
    for (int y = 0; y < 16; ++y)
        for (int x = 0; x < 64; ++x) {
            int p1 = (b[at + y * 8 + x / 8] >> (7 - (x & 7))) & 1;
            int p2 = (b[at + 0x80 + y * 8 + x / 8] >> (7 - (x & 7))) & 1;
            int blue = (((1 - p1) & 1) | (((1 - p2) & 1) << 1)) << 6;
            size_t o = ((size_t)y * 64 + x) * 4;
            im.rgba[o] = (uint8_t)blue; im.rgba[o + 1] = im.rgba[o + 2] = 0;
            im.rgba[o + 3] = 255;
        }
    return im;
}

// 64x13 1bpp text bitmap -> image whose pack_set4 output is byte-identical.
static cwmode::Image text_from_bits(const std::vector<uint8_t>& b, uint32_t at) {
    cwmode::Image im;
    im.width = 64; im.height = 13; im.rgba.assign(64 * 13 * 4, 0);
    for (int y = 0; y < 13; ++y)
        for (int x = 0; x < 64; ++x) {
            int bit = (b[at + y * 8 + x / 8] >> (7 - (x & 7))) & 1;
            size_t o = ((size_t)y * 64 + x) * 4;
            im.rgba[o] = bit ? 0 : 0x80;
            im.rgba[o + 3] = 255;
        }
    return im;
}

int main(int argc, char** argv) {
    if (argc != 5) {
        std::cerr << "usage: install_mode <stock.bin> <92b.bin> <out.bin> <report.txt>\n";
        return 2;
    }
    auto rom = read(argv[1]);
    auto src = read(argv[2]);
    auto a = cwmode880plus::analyze(rom);
    if (!a.ok) { std::cerr << "FY-523A analysis failed: " << a.error << "\n"; return 1; }

    // Original fx-92B Algorithm icon and label, discovered from its mode table.
    cwmode::ModeSpec m;
    m.code = 0xE1;
    m.icon = icon_from_planes(src, 0x46974);
    m.text_images.push_back(text_from_bits(src, 0x485C6));
    m.text_images.push_back(text_from_bits(src, 0x485C6));
    m.entry = 0x60000;  // literal translated 92B Algorithm core (segment 6)

    cwmode::Options opt;
    opt.model = cwmode::Model::Cw880;
    opt.at = a.code_end;  // discovered first erased run
    auto r = cwmode880plus::patch(rom, a, {m}, opt);
    if (!r.ok) { std::cerr << "patch failed: " << r.error << "\n"; return 1; }

    // Install the literal translated Algorithm payload in segment-6 flash.
    auto pay = read("/Volumes/System (USB)/tmp/algo880plus/build/literal_payload.bin");
    for (size_t i = 0; i < pay.size() && 0x60000 + i < r.rom.size(); ++i)
        r.rom[0x60000 + i] = pay[i];
    // Verified cwapp render() (SB2 -> SB1, plane select 0) copied to executable
    // segment-5 flash so the literal loop can flush the turtle/text drawing.
    {
        auto rr = read("/Volumes/Code/Wiz/examples/algorithm_880plus/build/render_bytes.bin");
        if (rr.size() > 0x2A) rr.resize(0x2A);

        for (size_t i = 0; i < rr.size(); ++i) r.rom[0x5D000 + i] = rr[i];
    }
    // Relocated key tables live in bank-0 flash at 0xFC00/0xFC30 so DSR=0
    // data loads reach them and RAM writes stay in data space.
    {
        auto tab = read("/Volumes/System (USB)/tmp/algo880plus/build/tables_at_fc00.bin");
        for (size_t i = 0; i < tab.size() && 0xFC00 + i < r.rom.size(); ++i)
            r.rom[0xFC00 + i] = tab[i];
    }
    // Point the FY-523A dispatcher at the loop trampoline embedded in the
    // literal payload (see literal_relocations.json: "trampoline").
    {
        auto pay = read("/Volumes/System (USB)/tmp/algo880plus/build/literal_payload.bin");
        std::ifstream lf("/Volumes/System (USB)/tmp/algo880plus/build/literal_relocations.json");
        std::string lr((std::istreambuf_iterator<char>(lf)), std::istreambuf_iterator<char>());
        auto j = lr.find("\"trampoline\": \"0x");
        uint32_t tramp = (uint32_t)strtoul(lr.substr(j + 17, 8).c_str(), nullptr, 16);
        r.rom[0x5C9F6] = 0x01; r.rom[0x5C9F7] = 0xF6;
        r.rom[0x5C9F8] = (uint8_t)tramp; r.rom[0x5C9F9] = (uint8_t)(tramp >> 8);
    }
    write(argv[3], r.rom);
    std::ofstream rep(argv[4]);
    rep << "FY-523A analysis: mode table " << std::hex << a.sys_mode_table
        << " str table " << a.sys_str_table << " code end " << a.code_end
        << " menu hook " << a.menu_hook << " main hook " << a.main_hook
        << " comp func " << a.comp_func << "\n";
    rep << "patched target " << r.target << " final cursor " << r.final_cursor
        << " icon table " << r.icon_table << " str table " << r.str_table
        << " icon addr " << r.icon_addr.at(0) << " mode count " << (int)r.mode_count_after << "\n";
    std::cout << "OK target=" << std::hex << r.target << " icon=" << r.icon_addr.at(0)
              << " count=" << std::dec << (int)r.mode_count_after << "\n";
    return 0;
}
