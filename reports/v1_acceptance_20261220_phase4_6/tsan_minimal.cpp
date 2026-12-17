#include <thread>
int main(){int x=0;std::thread t([&]{x=1;});t.join();return x==1?0:1;}
