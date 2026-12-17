#include "barrier.h"
#include <chrono>
#include <iostream>
int main(int argc,char** argv) {
 int count=argc>1?std::atoi(argv[1]):1;
 for(int i=0;i<count;++i) {
   std::cout<<"before "<<i<<std::endl;
   test_barrier("terminal","test");
   std::cout<<"after "<<i<<std::endl;
 }
}
