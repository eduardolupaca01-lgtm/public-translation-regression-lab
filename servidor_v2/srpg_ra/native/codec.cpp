// Original Servidor adapter around a pinned MIT-licensed project parser.
// Only the SDTS project tail is read or encoded. Archive assets are opaque.
#include <windows.h>
#include <filesystem>
#include <fstream>
#include <iostream>
#include <stdexcept>
#include <vector>
#include <array>
#include <cstring>
#include <algorithm>
#include "Crypt.h"
#include "SRPG/SRPG_Project.h"

namespace fs=std::filesystem;
using Bytes=std::vector<uint8_t>;
static constexpr uint64_t MAXPROJECT=128ull*1024*1024;
static uint32_t word(const uint8_t* p){return uint32_t(p[0])|(uint32_t(p[1])<<8)|(uint32_t(p[2])<<16)|(uint32_t(p[3])<<24);}
static void require(bool ok){if(!ok)throw std::runtime_error("SRPG_CODEC_CONTRACT");}
static Bytes read(const fs::path& path){
    auto n=fs::file_size(path);require(n>0&&n<=MAXPROJECT);
    Bytes b(static_cast<size_t>(n));std::ifstream in(path,std::ios::binary);
    require(bool(in.read(reinterpret_cast<char*>(b.data()),b.size())));return b;
}
static void write(const fs::path& path,const Bytes& b){
    require(!fs::exists(path));std::ofstream out(path,std::ios::binary);
    require(bool(out.write(reinterpret_cast<const char*>(b.data()),b.size())));out.close();require(bool(out));
}
struct Input{uint32_t version,flags,encrypted;Bytes plain;};
static Input project(const fs::path& source){
    auto n=fs::file_size(source);require(n>=200&&n<=4ull*1024*1024*1024);
    std::array<uint8_t,168> h{};std::ifstream in(source,std::ios::binary);
    require(bool(in.read(reinterpret_cast<char*>(h.data()),h.size())));
    require(std::memcmp(h.data(),"SDTS",4)==0);
    Input r{word(h.data()+8),word(h.data()+16),word(h.data()+4),{}};
    uint32_t relative=word(h.data()+20);uint64_t offset=168ull+relative;
    require(r.version==1209&&r.flags==63&&r.encrypted<=1&&offset<n&&n-offset>=32&&n-offset<=MAXPROJECT);
    for(size_t i=24;i<h.size();i+=4)require(word(h.data()+i)<=relative);
    r.plain.resize(static_cast<size_t>(n-offset));in.seekg(offset);
    require(bool(in.read(reinterpret_cast<char*>(r.plain.data()),r.plain.size())));
    auto original=r.plain;Crypt::EnableCrypt(r.encrypted==1);
    Crypt::DecryptData(r.plain);
    auto check=r.plain;Crypt::EncryptData(check);require(check==original);
    return r;
}
static Bytes exactRoundtrip(SRPG_Project& p,const fs::path& scratch,const Bytes& expected){
    require(!fs::exists(scratch));fs::create_directory(scratch);p.Dump(scratch);
    auto data=read(scratch/"project.dat");require(data==expected);
    fs::remove_all(scratch);return data;
}
static int run(int argc,wchar_t** argv){
    if(argc==2&&std::wstring(argv[1])==L"--self-test"){
        Bytes a={1,2,3,4,5,6,7,8,9,10},b=a;Crypt::EnableCrypt(true);
        Crypt::EncryptData(b);require(b!=a);Crypt::DecryptData(b);require(b==a);
        std::cout<<"SRPG_CODEC_CRYPT_ROUNDTRIP_PASS\n";return 0;
    }
    require(argc==4||argc==6);std::wstring mode=argv[1];
    const fs::path source=argv[2],out=argv[3];
    require(fs::is_directory(out)&&fs::is_empty(out));
    auto input=project(source);
    SRPG_Project parsed({input.version,input.flags,input.plain});
    exactRoundtrip(parsed,out/".identity",input.plain);
    if(mode==L"inspect"&&argc==4){
        parsed.WritePatch(out);
        std::cout<<"SRPG_TYPED_IDENTITY_PASS\n";return 0;
    }
    require(mode==L"apply"&&argc==6&&fs::is_directory(argv[4])&&fs::is_directory(argv[5]));
    parsed.ApplyPatch(argv[4]);
    const fs::path scratch=out/".translated";fs::create_directory(scratch);parsed.Dump(scratch);
    auto changed=read(scratch/"project.dat");require(changed.size()>=32&&std::equal(changed.begin(),changed.begin()+16,input.plain.begin()));
    SRPG_Project verified({input.version,input.flags,changed});
    exactRoundtrip(verified,out/".reparse",changed);
    const auto verify=out/"verify";fs::create_directory(verify);verified.WritePatch(verify);
    // Reapply the original typed catalog. A reversible patch must reconstruct
    // the exact original project, not just the exported text subset.
    verified.ApplyPatch(argv[5]);exactRoundtrip(verified,out/".reverse",input.plain);
    auto encrypted=changed;Crypt::EnableCrypt(input.encrypted==1);Crypt::EncryptData(encrypted);
    auto check=encrypted;Crypt::DecryptData(check);require(check==changed);
    write(out/"project.enc",encrypted);fs::remove_all(scratch);
    std::cout<<"SRPG_TYPED_APPLY_ROUNDTRIP_PASS\n";return 0;
}
int wmain(int argc,wchar_t** argv){
    try{return run(argc,argv);}
    catch(...){std::cerr<<"SRPG_CODEC_REJECTED\n";return 1;}
}
