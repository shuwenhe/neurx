#include <chrono>
#include "lifecycle_tracker.h"
#include <iostream>
int main() {
 auto& tracker=LifecycleTracker::instance();
 auto a=tracker.get_or_create("independent-terminal","test");
 a->terminal_transition_count=2;a->registry_unregister_count=1;a->worker_acquire_count=1;a->worker_release_count=1;a->cleanup_completion_count=1;
 auto t=tracker.check_invariants(a);std::cout<<"duplicate_terminal "<<(t.passed?"MISSED":"DETECTED")<<" "<<t.message<<"\n";
 auto b=tracker.get_or_create("independent-resource","test");
 b->terminal_transition_count=1;b->registry_unregister_count=1;b->worker_acquire_count=1;b->worker_release_count=1;b->cleanup_completion_count=1;
 b->cuda_allocated.insert("r1");b->cuda_released.insert("r1");b->cuda_released.insert("r1");
 auto r=tracker.check_invariants(b);std::cout<<"duplicate_cuda_release "<<(r.passed?"MISSED":"DETECTED")<<" "<<r.message<<"\n";
 auto c=tracker.get_or_create("independent-missing-registry","test");c->terminal_transition_count=1;c->worker_acquire_count=1;c->worker_release_count=1;c->cleanup_completion_count=1;
 auto u=tracker.check_invariants(c);std::cout<<"missing_unregister "<<(u.passed?"MISSED":"DETECTED")<<" "<<u.message<<"\n";
 return !t.passed && !r.passed && !u.passed ? 0 : 1;
}
