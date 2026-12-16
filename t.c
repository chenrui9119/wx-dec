#include <stdint.h>
#include <stddef.h>
#include <stdio.h>
extern int CCKeyDerivationPBKDF(int, const char*, size_t, const uint8_t*, size_t, uint32_t, unsigned, uint8_t*, size_t);
int main(void){
    uint8_t out[32];
    int r = CCKeyDerivationPBKDF(2, "pass", 4, (const uint8_t*)"saltsalt1234567", 16, 3, 1000, out, 32);
    printf("ret=%d out=", r);
    for(int i=0;i<8;i++) printf("%02x", out[i]);
    printf("...\n");
    return 0;
}
