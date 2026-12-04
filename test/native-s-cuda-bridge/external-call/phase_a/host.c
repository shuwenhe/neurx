int bridge_zero(void) { return 13; }
int bridge_negative(int x) { return -x; }
int bridge_sum7(int a, int b, int c, int d, int e, int f, int g) { return a+b+c+d+e+f+g; }
extern long s_native_entry(void);
int main(void) { return (int)s_native_entry(); }
