int bridge_two(int a, int b) { return a + 10*b; }
int bridge_three(int a, int b, int c) { return a + 10*b + 100*c; }
int bridge_four(int a, int b, int c, int d) { return a + 10*b + 100*c + 1000*d; }
int bridge_five(int a, int b, int c, int d, int e) { return a + 10*b + 100*c + 1000*d + 10000*e; }
extern long s_native_entry(void);
int main(void) { return (int)s_native_entry(); }
