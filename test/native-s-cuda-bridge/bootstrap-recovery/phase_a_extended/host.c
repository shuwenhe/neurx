#include <limits.h>
int bridge_min(void) { return INT_MIN; }
int bridge_max(void) { return INT_MAX; }
int bridge_sum6(int a,int b,int c,int d,int e,int f) { return a+b+c+d+e+f; }
int bridge_sum8(int a,int b,int c,int d,int e,int f,int g,int h) { return a+b+c+d+e+f+g+h; }
extern long s_native_entry(void);
int main(void) { return (int)s_native_entry(); }
