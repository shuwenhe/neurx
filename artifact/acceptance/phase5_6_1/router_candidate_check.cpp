#include <algorithm>
#include <cmath>
#include <cstdint>
#include <fstream>
#include <iostream>
#include <numeric>
#include <vector>
int main(){long count=0,sets=0,orders=0;for(int i=0;i<80;i++){auto p=std::string("artifact/acceptance/phase5_6_1/");std::ifstream meta(p+"moe_probe_routes/call_"+std::to_string(i)+".txt");int n,h,e,k;meta>>n>>h>>e>>k;if(!meta)return 1;std::vector<float> probs(n*e);std::vector<int32_t> actual(n*k);std::ifstream in(p+"moe_probe_routes/call_"+std::to_string(i)+"_probabilities.f32",std::ios::binary);in.read((char*)probs.data(),probs.size()*4);std::ifstream ref(p+"forced_router_ids/call_"+std::to_string(i)+"_indices.i32",std::ios::binary);ref.read((char*)actual.data(),actual.size()*4);if(!in||!ref)return 2;for(int t=0;t<n;t++){std::vector<int> ord(e);std::iota(ord.begin(),ord.end(),0);auto cmp=[&](int a,int b){return probs[t*e+a]>probs[t*e+b];};if(k*64<=e)std::partial_sort(ord.begin(),ord.begin()+k,ord.end(),cmp);else{std::nth_element(ord.begin(),ord.begin()+k-1,ord.end(),cmp);std::sort(ord.begin(),ord.begin()+k-1,cmp);}std::vector<int> a(ord.begin(),ord.begin()+k),b(actual.begin()+t*k,actual.begin()+(t+1)*k);orders+=a!=b;std::sort(a.begin(),a.end());std::sort(b.begin(),b.end());sets+=a!=b;count++;}}std::cout<<"positions="<<count<<" differing_sets="<<sets<<" differing_order="<<orders<<"\n";}
