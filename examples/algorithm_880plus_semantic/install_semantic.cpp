// install_semantic.cpp - install the Algorithm mode into FY-523A using the
// existing cwmode writer + FY-523A signature adapter.  Read-only consumer of
// compiler/src; nothing under compiler/** is edited.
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
    if (argc != 7) {
        std::cerr << "usage: install_semantic <stock.bin> <92b.bin> <payload.bin> <entry-hex> <out.bin> <report.txt>\n";
        return 2;
    }
    uint32_t entry = (uint32_t)strtoul(argv[4], nullptr, 16);
    auto rom = read(argv[1]);
    auto src = read(argv[2]);
    auto pay = read(argv[3]);
    auto a = cwmode880plus::analyze(rom);
    if (!a.ok) { std::cerr << "FY-523A analysis failed: " << a.error << "\n"; return 1; }

    cwmode::ModeSpec m;
    m.code = 0xE1;
    m.icon = icon_from_planes(src, 0x46974);
    m.text_images.push_back(text_from_bits(src, 0x485C6));
    m.text_images.push_back(text_from_bits(src, 0x485C6));
    m.entry = entry;

    cwmode::Options opt;
    opt.model = cwmode::Model::Cw880;
    opt.at = a.code_end;
    auto r = cwmode880plus::patch(rom, a, {m}, opt);
    if (!r.ok) { std::cerr << "patch failed: " << r.error << "\n"; return 1; }

    for (size_t i = 0; i < pay.size() && 0x60000 + i < r.rom.size(); ++i)
        r.rom[0x60000 + i] = pay[i];

    // Point the FY-523A dispatcher at the payload trampoline, as in the
    // proven cwmode path (stock jump table leaves R0 = mode-id on out-of-range).
    {
        auto j = pay.size();
        (void)j;
        // Out-of-range id 0xE1 => dispatched through the stub at 0x5C9F6.
        // BL encoding: 01 F6 <offset-lo> <offset-hi> branches to 0x60000+offset.
        r.rom[0x5C9F6] = 0x01; r.rom[0x5C9F7] = 0xF6;
        r.rom[0x5C9F8] = (uint8_t)(entry & 0xFF);
        r.rom[0x5C9F9] = (uint8_t)((entry >> 8) & 0xFF);
    }
    write(argv[5], r.rom);
    std::ofstream rep(argv[6]);
    rep << "FY-523A: mode table " << std::hex << a.sys_mode_table
        << " str " << a.sys_str_table << " code end " << a.code_end
        << " target " << r.target << " icon " << r.icon_addr.at(0)
        << " count " << std::dec << (int)r.mode_count_after << "\n";
    std::cout << "OK target=" << std::hex << r.target << " icon=" << r.icon_addr.at(0)
              << " count=" << std::dec << (int)r.mode_count_after << "\n";
    return 0;
}
