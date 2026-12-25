// Standalone GPL-3.0-compatible process, no proprietary application linkage.
// Protocol: little-endian uint32 compressed size, uint32 output size, bytes;
// reply uint32 output size (zero on failure), followed by output bytes.
#include "ooz.h"
#include <cstdio>
#include <cstdint>
#include <vector>
#if defined(_WIN32)
#include <io.h>
#include <fcntl.h>
#endif
int main(){
#if defined(_WIN32)
  _setmode(_fileno(stdin),_O_BINARY); _setmode(_fileno(stdout),_O_BINARY);
#endif
  uint32_t sizes[2];
  while(fread(sizes,4,2,stdin)==2){
    uint32_t a=sizes[0],b=sizes[1]; if(!a||!b||a>64u*1024*1024||b>64u*1024*1024)return 2;
    std::vector<unsigned char> in(a+64),out(b+OOZ_SAFE_SPACE);
    if(fread(in.data(),1,a,stdin)!=a)return 3;
    int got=Kraken_Decompress(in.data(),a,out.data(),b);
    uint32_t result=got==int(b)?b:0;
    if(fwrite(&result,4,1,stdout)!=1)return 4;
    if(result&&fwrite(out.data(),1,result,stdout)!=result)return 5;
    if(fflush(stdout))return 6;
  }
  return 0;
}
