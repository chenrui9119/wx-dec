#include <dlfcn.h>
#include <stdio.h>
#include <stdint.h>
typedef int (*bkfn)(int,const char*,size_t,const uint8_t*,size_t,uint32_t,unsigned,uint8_t*,size_t);
extern int CCKeyDerivationPBKDF(int, const char*, size_t, const uint8_t*, size_t, uint32_t, unsigned, uint8_t*, size_t);
static int mybk(int a,const char*p,size_t pl,const uint8_t*s,size_t sl,uint32_t f,unsigned ro,uint8_t*d,size_t dl){
    (void)pl;(void)sl;(void)f;(void)ro;(void)dl;
    void *rn = dlsym(RTLD_NEXT, "CCKeyDerivationPBKDF");
    void *rd = dlsym(RTLD_DEFAULT, "CCKeyDerivationPBKDF");
    Dl_info i1={0},i2={0};
    dladdr(rn,&i1); dladdr(rd,&i2);
    printf("RTLD_NEXT=%p img=%s sym=%s\n", rn, i1.dli_fname?i1.dli_fname:"?", i1.dli_sname?i1.dli_sname:"?");
    printf("RTLD_DEFAULT=%p img=%s sym=%s\n", rd, i2.dli_fname?i2.dli_fname:"?", i2.dli_sname?i2.dli_sname:"?");
    printf("direct_ref=%p mybk_self=%p\n", (void*)CCKeyDerivationPBKDF, (void*)mybk);
    uint8_t out[32];
    int res = ((bkfn)rn)(2,"pass",4,(const uint8_t*)"saltsalt1234567",16,3,1000,out,32);
    printf("call_via_RTNEXT: ret=%d out0=%02x%02x\n", res, out[0], out[1]);
    return 0;
}
__attribute__((used, section("__DATA,__interpose")))
static struct { const void *to, *repl; } itp[] = { { (void*)mybk, (void*)CCKeyDerivationPBKDF }, {0,0} };
int main(void){ uint8_t out[32]; mybk(2,"pass",4,(const uint8_t*)"saltsalt1234567",16,3,1000,out,32); return 0; }
