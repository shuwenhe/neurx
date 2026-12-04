#include <limits.h>
int bridge_identity(int x) { return x; }
int bridge_edges8(int a, int b, int c, int d, int e, int f, int g, int h) {
    return a == -1 && b == -2 && c == -3 && d == -4 && e == -5 && f == -6 && g == INT_MIN && h == INT_MAX ? 42 : 0;
}
extern long s_native_entry(void);
int main(void) { return (int)s_native_entry(); }
