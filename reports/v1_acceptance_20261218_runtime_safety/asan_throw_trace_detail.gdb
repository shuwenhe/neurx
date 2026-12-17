set pagination off
set confirm off
set disable-randomization off
set breakpoint pending on
break __cxa_throw
commands
silent
printf "\n--- C++ exception backtrace ---\n"
bt 20
frame 2
x/35i $pc-100
continue
end
run
