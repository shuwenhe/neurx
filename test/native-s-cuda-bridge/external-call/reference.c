#include <stdint.h>
extern int bridge_test_zero(void);
extern int bridge_test(int);
extern int bridge_test_pointer(float *);
extern int bridge_test_add(const float *, const float *, float *, int64_t);
int reference(float *a, float *b, float *out, int64_t n) {
    return bridge_test_zero() + bridge_test(17) + bridge_test_pointer(a) + bridge_test_add(a,b,out,n);
}
extern float bridge_float(float, float);
float reference_float(float a, float b) { return bridge_float(a,b); }
