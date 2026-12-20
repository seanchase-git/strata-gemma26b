// Compile with xcrun clang++ -std=c++17 -fobjc-arc -framework Metal -framework Foundation
// tests/attention.mm -o .runtime/attention-test and pass the patched flash_mma.metal path.
#import <Foundation/Foundation.h>
#import <Metal/Metal.h>
#include <algorithm>
#include <cmath>
#include <random>
#include <vector>

struct Args {
    uint64_t p[11], pos;
    int dim,heads,kv,rows,window,ring,whole,stride,rot,sections,kind;
    float scale,eps;
};

int main(int argc, char** argv) {
    @autoreleasepool {
        if (argc != 2) return 2;
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        NSError* err = nil;
        NSString* src = [NSString stringWithContentsOfFile:@(argv[1]) encoding:NSUTF8StringEncoding error:&err];
        if (!src) { NSLog(@"%@", err); return 1; }
        auto lib = [device newLibraryWithSource:src options:nil error:&err];
        if (!lib) { NSLog(@"%@", err); return 1; }
        auto fn = [lib newFunctionWithName:@"gemma_global_512"];
        auto pipeline = [device newComputePipelineStateWithFunction:fn error:&err];
        if (!pipeline) { NSLog(@"%@", err); return 1; }
        auto queue = [device newCommandQueue];
        std::mt19937 rng(51);
        std::normal_distribution<float> rand;
        for (int pos : {0, 5, 191, 2048, 65023}) {
            Args a = {};
            a.pos = pos;
            a.dim = 512; a.heads = 4; a.kv = 2; a.rows = pos ? 17 : 32; a.scale = 1.f;
            const size_t qn = a.heads*a.dim*a.rows, kn = (pos+a.rows)*a.kv*a.dim;
            id<MTLBuffer> b[4];
            for (int i = 0; i < 4; ++i) {
                b[i] = [device newBufferWithLength:i==1 || i==2 ? kn*2 : qn*4 options:MTLResourceStorageModeShared];
                a.p[i] = b[i].gpuAddress;
            }
            auto q = (float*)b[0].contents, o = (float*)b[3].contents;
            auto k = (__fp16*)b[1].contents, v = (__fp16*)b[2].contents;
            for (size_t i = 0; i < qn; ++i) q[i] = rand(rng) * .18f;
            for (size_t i = 0; i < kn; ++i) { k[i] = rand(rng); v[i] = rand(rng); }
            auto cb = [queue commandBuffer];
            auto enc = [cb computeCommandEncoder];
            for (int i = 0; i < 4; ++i) [enc useResource:b[i] usage:i==3 ? MTLResourceUsageWrite : MTLResourceUsageRead];
            [enc setComputePipelineState:pipeline];
            [enc setBytes:&a length:sizeof a atIndex:0];
            [enc dispatchThreadgroups:MTLSizeMake(a.heads,(a.rows+7)/8,1) threadsPerThreadgroup:MTLSizeMake(128,1,1)];
            [enc endEncoding]; [cb commit]; [cb waitUntilCompleted];
            if (cb.error) { NSLog(@"%@", cb.error); return 1; }
            double worst = 0;
            for (int r = 0; r < a.rows; r += pos > 4096 ? 8 : 1) for (int h = 0; h < a.heads; ++h) {
                int qi = (r*a.heads+h)*512;
                std::vector<float> s(pos+r+1);
                for (int j = 0; j <= pos+r; ++j) {
                    int ki = (j*a.kv+h/2)*512;
                    for (int d = 0; d < 512; ++d) s[j] += float((__fp16)q[qi+d])*float(k[ki+d]);
                }
                float m = *std::max_element(s.begin(),s.end());
                double z = 0, ref[512] = {};
                for (int j = 0; j <= pos+r; ++j) {
                    double p = std::exp(s[j]-m);
                    z += p;
                    for (int d = 0; d < 512; ++d) ref[d] += p*float(v[(j*a.kv+h/2)*512+d]);
                }
                for (int d = 0; d < 512; ++d) {
                    if (!std::isfinite(o[qi+d])) return 1;
                    worst = std::max(worst, std::abs(o[qi+d]-ref[d]/z));
                }
            }
            printf("prefix=%d max absolute error %.6g\n",pos,worst);
            if (worst > .002) return 1;
        }
    }
}
