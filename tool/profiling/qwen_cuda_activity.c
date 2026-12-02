#define _GNU_SOURCE
#include <cupti_activity.h>
#include <cupti_callbacks.h>
#include <dlfcn.h>
#include <stdio.h>
#include <stdlib.h>
#include <unistd.h>
#include <pthread.h>
#include <errno.h>
static FILE *out;
static pthread_mutex_t lock = PTHREAD_MUTEX_INITIALIZER;
static ssize_t (*read_next)(int, void *, size_t, off_t);
static void check(CUptiResult x) {
  if (x != CUPTI_SUCCESS) {const char *s; cuptiGetResultString(x,&s); fprintf(stderr,"%s\n",s); abort();}
}
static void CUPTIAPI request(uint8_t **buf,size_t *size,size_t *max) {
  *size=4<<20; *buf=malloc(*size); if (!*buf) abort(); *max=0;
}
static void CUPTIAPI complete(CUcontext ctx,uint32_t stream,uint8_t *b,size_t size,size_t valid) {
  if (valid) {
    CUpti_Activity *record = NULL;
    pthread_mutex_lock(&lock);
    while (cuptiActivityGetNextRecord(b,valid,&record)==CUPTI_SUCCESS) {
      if (record->kind == CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL) {
        CUpti_ActivityKernel9 *k=(void*)record;
        fprintf(out,"kernel,%lu,%lu,%u,%d,%s\n",k->start,k->end,k->correlationId,k->gridX,k->name);
      } else if (record->kind == CUPTI_ACTIVITY_KIND_MEMCPY) {
        CUpti_ActivityMemcpy5 *m=(void*)record;
        fprintf(out,"copy,%lu,%lu,%u,%lu,%u\n",m->start,m->end,m->correlationId,m->bytes,m->copyKind);
      } else if (record->kind == CUPTI_ACTIVITY_KIND_RUNTIME || record->kind == CUPTI_ACTIVITY_KIND_DRIVER) {
        CUpti_ActivityAPI *a=(void*)record; const char *name=NULL;
        cuptiGetCallbackName(record->kind == CUPTI_ACTIVITY_KIND_RUNTIME ? CUPTI_CB_DOMAIN_RUNTIME_API : CUPTI_CB_DOMAIN_DRIVER_API, a->cbid,&name);
        fprintf(out,"%s,%lu,%lu,%u,0,%s\n",record->kind==CUPTI_ACTIVITY_KIND_RUNTIME?"api":"driver",a->start,a->end,a->correlationId,name?name:"unknown");
      }
    }
    size_t dropped=0; cuptiActivityGetNumDroppedRecords(ctx,stream,&dropped);
    if (dropped) fprintf(stderr,"CUPTI dropped %lu records\n",dropped);
    pthread_mutex_unlock(&lock);
  }
  free(b);
}
__attribute__((constructor)) static void init(void) {
  read_next=dlsym(RTLD_NEXT,"pread");
  out=fopen(getenv("NEURX_PERF_TRACE"),"w"); if(!out) abort();
  check(cuptiActivityRegisterCallbacks(request,complete));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_CONCURRENT_KERNEL));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_MEMCPY));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_RUNTIME));
  check(cuptiActivityEnable(CUPTI_ACTIVITY_KIND_DRIVER));
}
__attribute__((destructor)) static void finish(void) {check(cuptiActivityFlushAll(0)); fclose(out);}
ssize_t pread(int fd, void *dest,size_t n, off_t offset) {
  if(n<1048576 || !out) return read_next(fd,dest,n,offset);
  uint64_t a,b; cuptiGetTimestamp(&a);
  ssize_t ret=read_next(fd,dest,n,offset);
  int saved_errno=errno;
  cuptiGetTimestamp(&b);
  pthread_mutex_lock(&lock); fprintf(out,"pread,%lu,%lu,0,%zd,%ld\n",a,b,ret,offset); pthread_mutex_unlock(&lock);
  errno=saved_errno;
  return ret;
}
