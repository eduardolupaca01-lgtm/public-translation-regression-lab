// Neutral test programme; not a copy of any game.
#include <windows.h>
#include <cstdio>
#include <cstring>
namespace agtk { namespace data {
class __declspec(dllexport) TextData{
 public: explicit TextData(const char* value):source(value){}
 __declspec(noinline) const char* getText(const char* locale);
 private: const char* source;
};
const char* TextData::getText(const char* locale){
 if(locale==nullptr||strlen(locale)<3)return "Unknown locale";
 return source;
}
class __declspec(dllexport) FontData{
 public: explicit FontData(const char* p):source(p){}
 __declspec(noinline) const char* getFontName();
 private: const char* source;
};
const char* FontData::getFontName(){if(source&&strlen(source)>0)return source;return "default";}
}}
int main(){
 wchar_t p[32768];if(!GetEnvironmentVariableW(L"IA_PGMM_SIDE",p,32768))return 2;
 wchar_t out[32768];swprintf_s(out,L"%s\\fixture-results.txt",p);
 FILE* f=nullptr;if(_wfopen_s(&f,out,L"wb")||!f)return 3;
 agtk::data::TextData a("Hello traveller"),b("Second notice"),c("Unknown original");
 agtk::data::FontData f1("neutralfont"),f2("otherfont");
 for(int i=0;i<100;i++){
  fprintf(f,"%s|%s|%s|%s|%s\n",a.getText("en_US"),b.getText("en_US"),c.getText("en_US"),f1.getFontName(),f2.getFontName());fflush(f);Sleep(50);
 }
 fclose(f);return 0;
}
