#include <bits/stdc++.h>
using namespace std; using I=long long; using W=__int128_t;
struct E{I v,a,b;char o;};
using P=vector<E>;

#ifndef INDEX_MODE
#define INDEX_MODE 0
#endif
// The union of known and dict is monotone: dict.erase happens only after known.insert.
struct MemberIndex {
 static uint64_t mix(uint64_t x){x^=x>>30;x*=0xbf58476d1ce4e5b9ULL;x^=x>>27;x*=0x94d049bb133111ebULL;return x^(x>>31);}
#if INDEX_MODE == 1
 vector<I> slots=vector<I>(4096,0); size_t count=0;
 bool contains(I v) const {if(v<=0)return false;size_t m=slots.size()-1,j=mix(v)&m;while(slots[j]&&slots[j]!=v)j=(j+1)&m;return slots[j]==v;}
 void insert(I v){if(v<=0)throw runtime_error("index nonpositive");size_t m=slots.size()-1,j=mix(v)&m;while(slots[j]&&slots[j]!=v)j=(j+1)&m;if(slots[j])return;slots[j]=v;if(++count*2>=slots.size()){vector<I> old;old.swap(slots);slots.resize(old.size()*2);m=slots.size()-1;for(I x:old)if(x){j=mix(x)&m;while(slots[j])j=(j+1)&m;slots[j]=x;}}}
#elif INDEX_MODE == 2
 static constexpr size_t N=1<<21; vector<uint64_t> bits=vector<uint64_t>(N/64,0);
 void insert(I v){auto h=mix(v);size_t a=h&(N-1),b=(h>>32)&(N-1);bits[a>>6]|=1ULL<<(a&63);bits[b>>6]|=1ULL<<(b&63);}
 bool contains(I v) const {if(v<=0)return false;auto h=mix(v);size_t a=h&(N-1),b=(h>>32)&(N-1);return (bits[a>>6]>>(a&63)&1)&&(bits[b>>6]>>(b&63)&1);}
#else
 void insert(I){}
#endif
};

struct Solver{
 MemberIndex membership;
 I L; vector<I>s,ts,active; unordered_map<I,E> graph; unordered_set<I> root,known; unordered_map<I,vector<E>> dict; mt19937_64 rng; int width,mode; vector<I> probes,bases,all_values; unordered_map<I,P> memo; unordered_map<I,int> used_at, depdepth; int tick=0; int variant=0; array<unordered_map<I,P>,6> dmemo; long long hits=0, cross=0, probes_mitm=0, mitm_wins=0; unordered_map<I,int> lastdepth;
 Solver(I l,vector<I> ss,vector<I> tt,int w,int m):L(l),s(ss),ts(tt),rng(1909),width(w),mode(m){dict.reserve(200000); for(I x:s){root.insert(x);known.insert(x);membership.insert(x);active.push_back(x);} for(I a:s)for(I b:s)pair(a,b); seed();}
 void put(W v,I a,I b,char o){if(v<1||v>L||known.count((I)v))return;auto &es=dict[(I)v]; if(es.empty())membership.insert((I)v); if(es.size()>=3)return;for(auto e:es)if(e.a==a&&e.b==b&&e.o==o)return;es.push_back({(I)v,a,b,o});}
 void pair(I a,I b){put((W)a+b,a,b,'+');put((W)a*b,a,b,'*');if(a>b)put(a-b,a,b,'-');if(b>a)put(b-a,b,a,'-');if(a%b==0)put(a/b,a,b,'/');if(b%a==0)put(b/a,b,a,'/');}
 void add(E e){if(known.count(e.v))return;if(!known.count(e.a)||!known.count(e.b))throw runtime_error("dependency");graph[e.v]=e; ++tick; used_at[e.a]=used_at[e.b]=used_at[e.v]=tick; depdepth[e.v]=1+max(depdepth[e.a],depdepth[e.b]);known.insert(e.v);membership.insert(e.v);dict.erase(e.v);for(I a:active)pair(a,e.v);pair(e.v,e.v);active.push_back(e.v);}
 bool has(I v){
#if INDEX_MODE == 1
 return membership.contains(v);
#elif INDEX_MODE == 2
 return membership.contains(v)&&(known.count(v)||dict.count(v));
#else
 return known.count(v)||dict.count(v);
#endif
 }
 double pressure(I v){if(root.count(v)||!known.count(v))return 0.; auto it=used_at.find(v);int age=tick-(it==used_at.end()?0:it->second);int d=depdepth[v];return .12*min(2.0,age/64.)*min(4,d);}
 P leaf(I v){if(known.count(v))return {};auto it=dict.find(v);if(it==dict.end())throw runtime_error("missing");auto best=it->second.front();double bc=pressure(best.a)+((best.a==best.b)?0.:pressure(best.b));for(auto e:it->second){double c=pressure(e.a)+(e.a==e.b?0.:pressure(e.b));if(c<bc){bc=c;best=e;}}return {best};}
 double plan_cost(const P& p){unordered_set<I> ext;for(auto e:p){if(known.count(e.a))ext.insert(e.a);if(known.count(e.b))ext.insert(e.b);}double cost=p.size();for(I v:ext)cost+=pressure(v);return cost;}
 void seed(){if(!known.count(1))add({1,s[0],s[0],'/'}); // materialize dense small seeds; unused nodes pruned
  for(I v=2;v<=min<I>(16,L);v++){if(!known.count(v)){if(has(v))add(leaf(v)[0]);else add({v,v-1,1,'+'});}}
  for(I v=32;v<=min<I>(mode>=3?256:65536,L);v*=2){if(!known.count(v))add({v,v/2,v/2,'+'});}
 }
 int bits(I x){return 64-__builtin_clzll(x);}
 void prepare(){probes=active; bases.clear(); vector<vector<I>> buckets(64); for(auto &kv:dict){I v=kv.first;if(v>1)buckets[bits(v)].push_back(v);} for(auto &b:buckets){sort(b.begin(),b.end()); int nb=profile?10:18; if(b.size()<=nb){probes.insert(probes.end(),b.begin(),b.end());continue;} for(int i=0;i<nb;i++)probes.push_back(b[(b.size()-1)*i/(nb-1)]); if(mode)for(int i=0;i<(profile?4:10);i++)probes.push_back(b[rng()%b.size()]);} sort(probes.begin(),probes.end());probes.erase(unique(probes.begin(),probes.end()),probes.end()); for(I a:probes)if(a>1)bases.push_back(a);all_values=active;for(auto &kv:dict)all_values.push_back(kv.first);sort(all_values.begin(),all_values.end());memo.clear();lastdepth.clear();for(auto &m:dmemo)m.clear();}
 void append(P& p,const P& q){for(auto e:q){if(known.count(e.v))continue;bool found=false;for(auto z:p)if(z.v==e.v){found=true;break;}if(!found)p.push_back(e);}}
 void push(P& p,E e){if(known.count(e.v))return;for(auto z:p)if(z.v==e.v)return;p.push_back(e);}
 I collecting=0; vector<P> archive; long long offered=0,retained=0,changed=0,union_saved=0, pairs_tested=0; int policy=0;
 vector<I> values(const P&p){vector<I> v;for(auto e:p)v.push_back(e.v);sort(v.begin(),v.end());return v;}
 void offer(const P&p){if(!collecting||p.empty()||p.back().v!=collecting)return;offered++;auto v=values(p);double c=plan_cost(p);for(auto &q:archive){auto w=values(q);if(includes(v.begin(),v.end(),w.begin(),w.end())&&plan_cost(q)<=c)return;}archive.erase(remove_if(archive.begin(),archive.end(),[&](const P&q){auto w=values(q);return includes(w.begin(),w.end(),v.begin(),v.end())&&c<=plan_cost(q);}),archive.end());archive.push_back(p);stable_sort(archive.begin(),archive.end(),[&](const P&a,const P&b){return plan_cost(a)<plan_cost(b);});if(archive.size()>8)archive.resize(8);}
 vector<P> alternatives(I v){collecting=v;archive.clear();P p=solve(v,5);offer(p);collecting=0;vector<P> r=archive; if(r.empty()||values(r[0])!=values(p))r.insert(r.begin(),p);else r[0]=p;retained+=r.size();return r;}
 void update(P&best,P p){offer(p);if(!p.empty()&&(best.empty()||plan_cost(p)<plan_cost(best)))best=move(p);}
 void direct(I v,P& best, bool wide){ // candidate operands may be one-step virtual values
  auto scan=[&](I a){if(a==v)return;auto check=[&](W bb,char op,bool rev){if(bb<1||bb>L||bb==v)return;I b=bb;if(!has(b))return;P p=leaf(a);append(p,leaf(b));push(p,{v,rev?b:a,rev?a:b,op});update(best,move(p));};check((W)v-a,'+',false);check((W)a-v,'-',false);check((W)v+a,'-',true);if(v%a==0)check(v/a,'*',false);check((W)v*a,'/',true);if(a%v==0)check(a/v,'/',false);}; for(I a:probes){scan(a);if(best.size()==1)return;} if(wide&&(best.empty()||best.size()>3)){for(auto &kv:dict){scan(kv.first);if(best.size()<=3)return;}}
 }

 template<class F> void inv(I v,I a,F f){auto emit=[&](W x,char o,bool left){if(x>=1&&x<=L)f((I)x,o,left);};emit((W)v-a,'+',true);emit((W)v+a,'-',true);emit((W)a-v,'-',false);if(v%a==0)emit(v/a,'*',true);emit((W)v*a,'/',true);if(a%v==0)emit(a/v,'/',false);}
 void mitm(I v,P&best){if(!best.empty()&&best.size()<=2)return; double old=best.empty()?1e9:plan_cost(best); vector<I>A=active;
 if(A.size()>64){vector<I>B(A.end()-48,A.end());B.insert(B.end(),A.begin(),A.begin()+16);A=move(B);} long long budget=24000;
 for(I a:A){if(budget<=0)break;inv(v,a,[&](I m,char o,bool left){if(m==v||has(m)||budget<=0)return;for(I b:A){if(budget<=0)break;inv(m,b,[&](I x,char p,bool xl){if(budget--<=0)return;probes_mitm++;if(x==v||x==m||!has(x))return;P z=leaf(x);push(z,{m,xl?x:b,xl?b:x,p});push(z,{v,left?m:a,left?a:m,o});update(best,move(z));});}});}
 if(!best.empty()&&plan_cost(best)<old)mitm_wins++;
 }
 P fallback(I v){if(has(v))return leaf(v);I a=v<256?16:256;if(a>=v)a=2;I q=v/a,r=v%a;P p=fallback(q);append(p,fallback(a));I prod=a*q;if(prod!=q&&prod!=a)push(p,{prod,q,a,'*'});if(r){append(p,fallback(r));push(p,{v,prod,r,'+'});}return p;}

 int profile=0; int trajectory=0; uint64_t seed_id=1909; bool resumed=false; long long pair_calls=0; long long lookahead_calls=0, order_changes=0; int factor_mode=0; long long fact_calls=0,fact_pairs=0,fact_eval=0,fact_wins=0,rho_steps=0;
 unordered_map<I,vector<I>> factor_cache;
 using U=uint64_t; using UW=__uint128_t;
 U mulmod(U a,U b,U n){return (UW)a*b%n;}
 U powmod(U a,U b,U n){U r=1;for(;b;b>>=1,a=mulmod(a,a,n))if(b&1)r=mulmod(r,a,n);return r;}
 bool prime(U n){if(n<2)return false;for(U p:{2,3,5,7,11,13,17,19,23,29,31,37})if(n%p==0)return n==p;U d=n-1;int k=0;while(!(d&1)){d>>=1;k++;}for(U a:{2ULL,325ULL,9375ULL,28178ULL,450775ULL,9780504ULL,1795265022ULL}){if(a%n==0)continue;U x=powmod(a%n,d,n);if(x==1||x==n-1)continue;bool ok=false;for(int j=1;j<k;j++){x=mulmod(x,x,n);if(x==n-1){ok=true;break;}}if(!ok)return false;}return true;}
 U rho(U n){if(!(n&1))return 2;for(U c=1;c<=3;c++){U x=2+c,y=x,d=1;auto f=[&](U z){return (mulmod(z,z,n)+c)%n;};for(int j=0;j<3000&&d==1;j++){x=f(x);y=f(f(y));d=gcd(x>y?x-y:y-x,n);rho_steps++;}if(d>1&&d<n)return d;}return n;}
 void splitf(U n,vector<U>&v){if(n==1)return;if(prime(n)){v.push_back(n);return;}U d=rho(n);if(d==n){v.push_back(n);return;}splitf(d,v);splitf(n/d,v);}
 const vector<I>& divisors(I n){auto it=factor_cache.find(n);if(it!=factor_cache.end())return it->second;fact_calls++;U m=n;vector<U>f;for(U p=2;p<=97;p++)while(m%p==0){f.push_back(p);m/=p;}splitf(m,f);sort(f.begin(),f.end());vector<I>d={1};for(size_t i=0;i<f.size();){size_t j=i;while(j<f.size()&&f[j]==f[i])j++;size_t old=d.size();U a=1;for(size_t k=i;k<j;k++){a*=f[i];for(size_t l=0;l<old;l++)d.push_back((UW)d[l]*a);}i=j;}sort(d.begin(),d.end());return factor_cache.emplace(n,move(d)).first->second;}
 void factor_search(I v,P&best,int depth){if(!factor_mode||depth!=5||(!best.empty()&&best.size()<=3))return;struct F{double cost;I a,b,r,n;char op;};vector<F>c;vector<I> offsets={0};if(factor_mode>=2){for(I r=1;r<=8;r++)if(has(r))offsets.push_back(r);for(I r:s)if(r<=1024)offsets.push_back(r);sort(offsets.begin(),offsets.end());offsets.erase(unique(offsets.begin(),offsets.end()),offsets.end());}
 auto cost=[&](I x){return known.count(x)?pressure(x):dict.count(x)?1.:max(2.,(bits(x)-5)*.21);};
 for(I r:offsets)for(int sign:{-1,1}){if(!r&&sign==1)continue;W z=(W)v+sign*(W)r;if(z<=3||z>L)continue;I n=z;for(I a:divisors(n)){if(a<=1)continue;I b=n/a;if(a>b)break;if(a>=v||b>=v||a*b!=n||b<=1)continue;if(has(a)||has(b))continue;fact_pairs++;double est=cost(a)+(a==b?0:cost(b))+1+(r?1+cost(r):0);c.push_back({est,a,b,r,n,sign==1?'-':'+'});}}
 sort(c.begin(),c.end(),[](auto a,auto b){return tie(a.cost,a.a,a.b,a.r)<tie(b.cost,b.a,b.b,b.r);});double old=best.empty()?1e9:plan_cost(best);int cnt=0;for(auto x:c){if(cnt++>=8)break;fact_eval++;P p=solve(x.a,depth-1);append(p,solve(x.b,depth-1));push(p,{x.n,x.a,x.b,'*'});if(x.r){append(p,leaf(x.r));push(p,{v,x.n,x.r,x.op});}update(best,move(p));}if(!best.empty()&&plan_cost(best)<old)fact_wins++;}

 long long cf_calls=0,cf_candidates=0,cf_evaluated=0,cf_wins=0;
 void rational_search(I v,P&best,int depth){
#if FRACTION_MODE
 if(depth!=5||v<32||L/v<2||(!best.empty()&&best.size()<=3))return;
 cf_calls++; I maxd=min<I>(64,L/v);
 struct R{double est;I a,p,d,r,prod,num;char op;};vector<R> cand;
 auto est=[&](I x){return known.count(x)?pressure(x):has(x)?1.:max(2.,(bits(x)-7)*.19);};
 double old=plan_cost(best);
 for(I a:bases){if(a<2||a>=v)continue;
  auto trial=[&](I d){if(d<2||d>maxd||d>=v||!has(d))return;I num=v*d;I q=num/a;for(I p:{q,q+1}){if(p<2||p>=v)continue;W w=(W)a*p;if(w<1||w>L||w==v)continue;I prod=w,r=llabs(num-prod);if(r>=v||(r&&!has(r)))continue;double c=(has(num)?est(num):est(a)+(a==p?0:est(p))+1+(r?est(r)+1:0))+est(d)+1; if(!best.empty()&&c>old+1.0)continue; cand.push_back({c,a,p,d,r,prod,num,prod>num?'-':'+'});cf_candidates++;}};
  I x=v,y=a,dm2=1,dm1=0;while(y){I k=x/y;W dw=(W)k*dm1+dm2; if(dm1){I bound=(maxd-dm2)/dm1;for(I j:{I(1),min(k,bound),min(k,bound)-1})if(j>0&&j<=k)trial(j*dm1+dm2);}if(dw>maxd)break;trial((I)dw);dm2=dm1;dm1=(I)dw;I rem=x%y;x=y;y=rem;}
  for(I d=2;d<=min<I>(4,maxd);d++)trial(d);
 }
 sort(cand.begin(),cand.end(),[](R a,R b){return tie(a.est,a.a,a.p,a.d,a.r)<tie(b.est,b.a,b.p,b.d,b.r);});
 set<tuple<I,I,I>> seen;int count=0;
 for(auto x:cand){if(!seen.insert({x.a,x.p,x.d}).second)continue;if(count++>=4)break;cf_evaluated++;P p;
  if(has(x.num))p=leaf(x.num);else{if(has(x.prod))p=leaf(x.prod);else{p=solve(x.p,depth-1);append(p,leaf(x.a));push(p,{x.prod,x.a,x.p,'*'});}if(x.r){append(p,leaf(x.r));push(p,{x.num,x.prod,x.r,x.op});}}
  append(p,leaf(x.d));push(p,{v,x.num,x.d,'/'});unordered_set<I> avail=known;bool ok=true;for(auto e:p){if(!avail.count(e.a)||!avail.count(e.b)){ok=false;break;}avail.insert(e.v);}if(ok&&avail.count(v))update(best,move(p));
 }if(plan_cost(best)<old)cf_wins++;
#endif
 }
 struct Split{double est;I a,q,r;char op;};
 P solve(I v,int depth){if(has(v))return leaf(v);if(depth==0)return fallback(v);auto &cache=(variant&1)?dmemo[depth]:memo;auto it=cache.find(v);if(it!=cache.end()){hits++;if(!(variant&1)&&lastdepth[v]!=depth)cross++;return it->second;}P best;direct(v,best,depth==5);if(!best.empty()&&best.size()<=2){cache[v]=best;lastdepth[v]=depth;return best;}
 vector<Split> c; c.reserve(bases.size()*2);
 auto trial=[&](I a,I q,I r,char op){if(q<1||q>=v||a>=v||r==v||(W)a*q>L||(r&&!has(r)))return;I p=a*q;double cost=(known.count(a)?pressure(a):1)+(r?(known.count(r)?pressure(r):1):0)+(has(p)?(known.count(p)?0:1):1)+(r?1:0); if(has(q))cost+=known.count(q)?pressure(q):1; else cost+=max(2.0, (bits(q)-7)*.19); c.push_back({cost,a,q,r,op});};
 for(I a:bases){if(a>=v)break;I q=v/a,r=v%a;trial(a,q,r,'+');if(r)trial(a,q+1,a-r,'-'); // nearby known quotient, nonstandard residues
  if(mode){auto it=lower_bound(probes.begin(),probes.end(),q);for(int k=0;k<2;k++){if(it!=probes.end()){I b=*it;W p=(W)a*b;if(p<=L&&p>0&&p!=v)trial(a,b,(I)(p>v?p-v:v-p),p>v?'-':'+');++it;}}}
 }
 if(depth>=4&&profile!=1){for(I a:bases){if(a>=v)break;I q=v/a;auto it=lower_bound(all_values.begin(),all_values.end(),q);int pos=it-all_values.begin();for(int k=max(0,pos-5);k<min((int)all_values.size(),pos+6);k++){I b=all_values[k];W p=(W)a*b;if(p<=L&&p>0&&p!=v)trial(a,b,(I)(p>v?p-v:v-p),p>v?'-':'+');}}}
 if(depth==5&&profile!=1){for(auto &kv:dict){I a=kv.first;if(a<=1||a>=v||a>v/2)continue;I q=v/a,r=v%a;trial(a,q,r,'+');if(r)trial(a,q+1,a-r,'-');}}
 sort(c.begin(),c.end(),[](auto a,auto b){return tie(a.est,a.q,a.a,a.r)<tie(b.est,b.q,b.a,b.r);}); if(profile==2){vector<Split> front,rest; unordered_set<I> seenq; for(auto x:c){if(seenq.insert(x.q).second)front.push_back(x);else rest.push_back(x);} front.insert(front.end(),rest.begin(),rest.end());c.swap(front);} int n=0;set<tuple<I,I,I,char>> unique_splits;for(auto x:c){if(!unique_splits.insert({x.a,x.q,x.r,x.op}).second)continue;if(n++>=width)break;if(!best.empty()&&x.est>best.size()+2)break;P p=solve(x.q,depth-1);append(p,leaf(x.a));I prod=x.a*x.q;if(has(prod))append(p,leaf(prod));else push(p,{prod,x.a,x.q,'*'});if(x.r){append(p,leaf(x.r));push(p,{v,prod,x.r,x.op});}update(best,move(p));}
 if(best.empty())best=fallback(v);else {P f=fallback(v);update(best,move(f));}if((variant&2)&&depth==5)mitm(v,best);factor_search(v,best,depth);rational_search(v,best,depth);cache[v]=best;lastdepth[v]=depth;return best;
 }
 vector<I> forced; bool override_basis=false; int picked=0,covered=0; double predicted=0;
 void global_basis(){
  prepare(); vector<I> residues={0};for(I i=1;i<=24;i++)if(has(i))residues.push_back(i);
  for(I x:s)if(x<=256)residues.push_back(x);sort(residues.begin(),residues.end());residues.erase(unique(residues.begin(),residues.end()),residues.end());
  vector<vector<I>> shifted(ts.size());for(size_t i=0;i<ts.size();i++){I t=ts[i];for(I r:residues){if(t>r)shifted[i].push_back(t-r);if(r&&(W)t+r<=L)shifted[i].push_back(t+r);}}
  unordered_map<I,int> hits;for(size_t i=0;i<ts.size();i++)for(size_t j=0;j<i;j++)for(I a:shifted[i])for(I b:shifted[j]){I h=gcd(a,b);if(h>=64&&!known.count(h)&&h<max(ts[i],ts[j]))hits[h]++;}
  vector<std::pair<int,I>> cand;for(auto [h,c]:hits)cand.push_back({c,h});sort(cand.rbegin(),cand.rend());if(cand.size()>1200)cand.resize(1200);
  vector<std::pair<double,I>> ranked;for(auto [cnt,h]:cand){double score=-max(1.,(bits(h)-6)*.23);int n=0;for(I t:ts){I q=t/h,r=t%h;if(!q)continue;if(r&&h-r<r){q++;r=h-r;}if((W)q*h>L||r>256||(r&&!has(r)))continue;double c=1+(r!=0)+(r&&!known.count(r))+(has(q)?(!known.count(q)):max(1.,(bits(q)-6)*.23));double baseline=max(1.,(bits(t)-6)*.23);if(baseline>c){score+=baseline-c;n++;}}if(n>=2&&score>0)ranked.push_back({score,h});}sort(ranked.rbegin(),ranked.rend());
  cerr<<" candidates";for(int j=0;j<min(4,(int)ranked.size());j++)cerr<<" "<<ranked[j].second;cerr<<"\n";if(override_basis){for(I h:forced){if(h<1||h>L||known.count(h))continue;prepare();P hub=solve(h,5);for(E e:hub)add(e);picked++;}return;}int attempts=0;for(auto [est,h]:ranked){if(picked>=2||attempts++>=8)break;if(known.count(h))continue;prepare();P hub=solve(h,5);P baseline,combined=hub;vector<I> members;for(I t:ts){if(known.count(t)||t<=h)continue;I q=t/h,r=t%h;char op='+';if(r&&h-r<r){q++;r=h-r;op='-';}if((W)q*h>L||r>256||(r&&!has(r)))continue;P p=hub;append(p,solve(q,4));I prod=q*h;if(!known.count(prod))push(p,{prod,q,h,'*'});if(r){append(p,leaf(r));push(p,{t,prod,r,op});}P solo=solve(t,5);if(p.size()>solo.size()+hub.size())continue;append(baseline,solo);append(combined,p);members.push_back(t);}
   if(members.size()<2)continue;unordered_set<I> have=known;bool ok=true;for(E e:combined){if(!have.count(e.a)||!have.count(e.b)){ok=false;break;}have.insert(e.v);}for(I t:members)if(!have.count(t))ok=false;double gain=plan_cost(baseline)-plan_cost(combined);if(!ok||gain<1)continue;for(E e:hub)add(e);picked++;covered+=members.size();predicted+=gain;}
 }
 void run(){if(mode==3&&!resumed)global_basis();rng.seed(seed_id);if(mode%2==0)sort(ts.rbegin(),ts.rend());else sort(ts.begin(),ts.end());if(trajectory==1){mt19937_64 order_rng(9173);shuffle(ts.begin(),ts.end(),order_rng);}while(true){vector<I> todo;for(I t:ts)if(!known.count(t))todo.push_back(t);if(todo.empty())break;prepare();
 auto readiness=[&](I t){if(has(t))return known.count(t)?0.:1.;double best=max(2.,(bits(t)-7)*.23);for(I a:active){if(a<2||a>=t)continue;I q=t/a,r=t%a;double v=1.+(has(q)?(known.count(q)?pressure(q):1.):max(2.,(bits(q)-7)*.23))+(r?1.+(has(r)?(known.count(r)?pressure(r):1.):max(2.,(bits(r)-7)*.23)):0.);best=min(best,v);}return best;};
 I chosen=0;double best=1e100;vector<std::pair<double,I>> ranks;for(I t:todo){double benefit=0;for(I u:todo){if(t==u)continue;I a=max(t,u),b=min(t,u);if(a%b==0&&has(a/b))benefit+=1.;if(has(a-b))benefit+=1.;}double score=readiness(t)-.35*min(4.,benefit);ranks.push_back({score,t});if(score<best){chosen=t;best=score;}}
 P p;if(!policy){
 if(trajectory==1){if(chosen!=todo.front())order_changes++;chosen=todo.front();p=solve(chosen,5);}
 else if(trajectory==2||trajectory==5){
 stable_sort(ranks.begin(),ranks.end(),[](auto a,auto b){return a.first<b.first;});
 I original=chosen;double bestscore=1e100;int count=0;vector<tuple<double,I,P>> shortlist;
 for(auto [rd,t]:ranks){if(count++>=(profile?2:3))break;memo.clear();lastdepth.clear();P cand=solve(t,5);lookahead_calls++;
 // New opportunities: one newly generated operand and an available operand.
 unordered_set<I> fresh;for(auto e:cand)fresh.insert(e.v);double gain=0;
 for(auto [ur,u]:ranks){if(u==t)continue;if(fresh.count(u)){gain+=max(0.,ur);continue;}if(has(u))continue;
 bool reachable=false;for(I x:fresh){inv(u,x,[&](I y,char,bool){if(known.count(y)||fresh.count(y))reachable=true;});if(reachable)break;}
 if(reachable)gain+=max(0.,ur-1.);
 }
 double score=plan_cost(cand)-.65*gain;
 shortlist.push_back({score,t,cand});
 if(score<bestscore){bestscore=score;chosen=t;p=move(cand);}
 }
 if(trajectory==5&&todo.size()>2&&p.size()>1){
 stable_sort(shortlist.begin(),shortlist.end(),[](const auto&a,const auto&b){return get<0>(a)<get<0>(b);});
 double pairbest=1e100;int tested=0;
 for(auto &[sc,t,first]:shortlist){if(tested++>=2)break;
  Solver sim=*this;for(auto e:first)sim.add(e);sim.prepare();
  I next=0;for(auto [rd,u]:ranks)if(!sim.known.count(u)){next=u;break;}
  P second;if(next)second=sim.solve(next,5);pair_calls++;
  int covered=0;for(I u:todo)covered+=sim.known.count(u);for(auto e:second)if(find(todo.begin(),todo.end(),e.v)!=todo.end())covered++;
  double joint=(plan_cost(first)+sim.plan_cost(second))/max(1,covered)+.25*(sc-plan_cost(first));
  if(joint<pairbest){pairbest=joint;chosen=t;p=first;}
 }
 }if(chosen!=original)order_changes++;
 }else p=solve(chosen,5);
 }else{
 auto first=alternatives(chosen);p=first[0];
 if(first.size()>1&&todo.size()>1){
 vector<std::pair<double,I>> order;for(I u:todo)if(u!=chosen)order.push_back({readiness(u),u});sort(order.begin(),order.end());
 double bestgain=0;P pick=p, joint;int examined=0;
 for(auto [rd,u]:order){if(examined++>=2)break;auto second=alternatives(u);P base=p;append(base,second[0]);double baseline=plan_cost(base);
 for(auto &a:first){if(plan_cost(a)>plan_cost(p)+2.0)continue;for(auto &b:second){P z=a;append(z,b);pairs_tested++;double gain=baseline-plan_cost(z);if(gain>bestgain+1e-8){bestgain=gain;pick=a;joint=z;}}}}
 if(bestgain>0){changed++;union_saved+=llround(bestgain);p=(policy==2)?joint:pick;}
 }}for(auto e:p)add(e);if(!known.count(chosen))throw runtime_error("target missing");} unordered_set<I> used;P order;function<void(I)> visit=[&](I v){if(root.count(v)||used.count(v))return;auto e=graph.at(v);visit(e.a);visit(e.b);used.insert(v);order.push_back(e);};for(I t:ts)visit(t);cerr<<"offered "<<offered<<" retained "<<retained<<" pairs "<<pairs_tested<<" changed "<<changed<<" predicted_union_saved "<<union_saved<<"\n";cerr<<"cache_hits "<<hits<<" cross_depth "<<cross<<" mitm_probes "<<probes_mitm<<" mitm_wins "<<mitm_wins<<"\n";cerr<<"trajectory "<<trajectory<<" lookahead_calls "<<lookahead_calls<<" pair_calls "<<pair_calls<<" order_changes "<<order_changes<<"\n";cerr<<"factor_calls "<<fact_calls<<" factor_pairs "<<fact_pairs<<" factor_eval "<<fact_eval<<" factor_wins "<<fact_wins<<" rho_steps "<<rho_steps<<"\n";cerr<<"cf_calls "<<cf_calls<<" cf_candidates "<<cf_candidates<<" cf_evaluated "<<cf_evaluated<<" cf_wins "<<cf_wins<<"\n";cerr<<"hubs "<<picked<<" covered "<<covered<<" gain "<<predicted<<"\n";cout<<order.size()<<'\n';for(auto e:order)cout<<e.v<<' '<<e.o<<' '<<e.a<<' '<<e.b<<'\n';}
};
int main(int argc,char**argv){ios::sync_with_stdio(false);cin.tie(nullptr);I L;int ns,nt;if(!(cin>>L>>ns>>nt))return 1;vector<I>s(ns),t(nt);for(I&x:s)cin>>x;for(I&x:t)cin>>x;try{Solver sol(L,s,t,argc>1?atoi(argv[1]):4,argc>2?atoi(argv[2]):1);if(argc>3)sol.trajectory=atoi(argv[3]);if(argc>4)sol.seed_id=stoull(argv[4]);if(argc>5){int k;cin>>k;for(int j=0;j<k;j++){I v,a,b;char o;cin>>v>>o>>a>>b;sol.add({v,a,b,o});}sol.resumed=true;}if(const char* p=getenv("SANTA_PROFILE"))sol.profile=atoi(p);sol.run();}catch(exception&e){cerr<<e.what()<<'\n';return 2;}}
