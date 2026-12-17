#include "12_accounting.h"
#include <cassert>
#include <iostream>
int main() {
 using namespace phase42;
 Record ok(1);ok.terminal();ok.unregister();ok.acquire();ok.release();ok.allocate(10,Kind::Cuda);ok.free(10);ok.allocate(11,Kind::KV);ok.free(11);ok.cleanup();assert(ok.check().empty());
 Record duplicate(2);duplicate.terminal();duplicate.terminal();duplicate.unregister();duplicate.cleanup();assert(!duplicate.check().empty());
 Record duplicate_free(3);duplicate_free.terminal();duplicate_free.unregister();duplicate_free.allocate(42,Kind::Cuda);duplicate_free.free(42);duplicate_free.free(42);duplicate_free.cleanup();assert(!duplicate_free.check().empty());
 Record missing(4);missing.terminal();missing.unregister();missing.allocate(43,Kind::KV);missing.cleanup();assert(!missing.check().empty());
 Record unregistered(5);unregistered.terminal();unregistered.cleanup();assert(!unregistered.check().empty());
 std::cout<<"PASS: valid lifecycle and four negative controls\n";
}
