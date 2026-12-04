/* At System V callee entry, the return address makes %rsp congruent to 8. */
#define ALIGN_FN(name, args) __attribute__((naked)) int name args { __asm__("mov %rsp,%rax\n\tand $15,%eax\n\tret"); }
ALIGN_FN(alignment0, (void))
ALIGN_FN(alignment7, (int a,int b,int c,int d,int e,int f,int g))
ALIGN_FN(alignment8, (int a,int b,int c,int d,int e,int f,int g,int h))
extern int check_preserved(void);
int main(void) { return check_preserved(); }
__asm__(
".text\n"
".globl check_preserved\n"
"check_preserved:\n"
"push %rbp\n push %rbx\n push %r12\n push %r13\n push %r14\n push %r15\n sub $8,%rsp\n"
"mov $22,%rbp\n mov $17,%rbx\n mov $18,%r12\n mov $19,%r13\n mov $20,%r14\n mov $21,%r15\n"
"call s_native_entry\n test %eax,%eax\n jne 2f\n"
"cmp $22,%rbp\n jne 1f\n cmp $17,%rbx\n jne 1f\n cmp $18,%r12\n jne 1f\n cmp $19,%r13\n jne 1f\n cmp $20,%r14\n jne 1f\n cmp $21,%r15\n jne 1f\n jmp 2f\n"
"1: mov $99,%eax\n"
"2: add $8,%rsp\n pop %r15\n pop %r14\n pop %r13\n pop %r12\n pop %rbx\n pop %rbp\n ret\n"
);
