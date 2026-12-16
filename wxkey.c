#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <mach/mach.h>

#define MAX_STORED 60000
static char *store[MAX_STORED];
static int nstore = 0;

static unsigned long long hash_str(const char *s){
  unsigned long long h = 1469598103934665603ULL;
  for(; *s; s++){ h ^= (unsigned char)*s; h *= 1099511628211ULL; }
  return h;
}
static int seen(const char *s){
  unsigned long long h = hash_str(s) % MAX_STORED;
  for(int i=0;i<MAX_STORED;i++){
    int idx=(h+i)%MAX_STORED;
    if(!store[idx]) return 0;
    if(!strcmp(store[idx],s)) return 1;
  }
  return 0;
}
static void add(const char *s, int len){
  if(nstore>=MAX_STORED) return;
  if(len<24 || len>200) return;
  if(seen(s)) return;
  char *c = strndup(s,len);
  unsigned long long h = hash_str(c) % MAX_STORED;
  for(int i=0;i<MAX_STORED;i++){
    int idx=(h+i)%MAX_STORED;
    if(!store[idx]){ store[idx]=c; nstore++; return; }
  }
}
static int ishex(unsigned char c){
  return (c>='0'&&c<='9')||(c>='a'&&c<='f')||(c>='A'&&c<='F');
}
int main(int argc,char**argv){
  if(argc<2){fprintf(stderr,"usage: wxkey <pid>\n");return 2;}
  int pid=atoi(argv[1]);
  task_t task; kern_return_t kr;
  kr = task_for_pid(mach_task_self(), pid, &task);
  if(kr!=KERN_SUCCESS){ fprintf(stderr,"task_for_pid failed: %s (errno %d)\n", mach_error_string(kr), kr); return 1; }
  fprintf(stderr,"task_for_pid OK for pid %d, scanning...\n", pid);

  vm_address_t addr = 0;
  long regions=0, bytes=0;
  char *buf = malloc(1u<<28); /* 256MB chunk cap */
  if(!buf) return 3;
  while(1){
    vm_size_t size=0;
    struct vm_region_basic_info_64 info;
    mach_msg_type_number_t cnt = VM_REGION_BASIC_INFO_COUNT_64;
    mach_port_t obj = MACH_PORT_NULL;
    kr = vm_region_64(mach_task_self(), &addr, &size, VM_REGION_BASIC_INFO_64,
                      (vm_region_info_t)&info, &cnt, &obj);
    if(kr!=KERN_SUCCESS) break;
    regions++;
    if((info.protection & VM_PROT_READ) && size>0){
      vm_size_t sz = size > (1u<<28) ? (1u<<28) : size;
      vm_size_t got=0;
      kr = vm_read_overwrite(task, addr, sz, (vm_address_t)buf, &got);
      if(kr==KERN_SUCCESS && got>0){
        bytes += got;
        int runlen=0; char runstart=0;
        for(vm_size_t i=0;i<got;i++){
          unsigned char c=(unsigned char)buf[i];
          if(ishex(c)){ if(runlen==0) runstart=(char)i; runlen++; }
          else { if(runlen>=24) add(buf+runstart, runlen); runlen=0; }
        }
        if(runlen>=24) add(buf+runstart, runlen);
      }
    }
    addr += size;
    if(size==0) { /* avoid infinite loop on zero-size */ addr += 0x1000; }
  }
  fprintf(stderr,"scanned %ld regions, %ld MB readable\n", regions, bytes>>20);
  for(int i=0;i<MAX_STORED;i++) if(store[i]) printf("%s\n", store[i]);
  return 0;
}
