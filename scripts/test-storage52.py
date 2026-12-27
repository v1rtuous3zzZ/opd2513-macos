"""Replay the real UFS method. Pass the patched Iceland checkout."""
import os
from pathlib import Path
import subprocess
import sys
import tempfile


def span(text, start, end):
    i = text.index(start)
    return text[i:text.index(end, i)]


ufs = (Path(sys.argv[1]) / 'package/IcelandUfs.cpp').read_text()
host = Path(__file__).with_name('test-integrated.py').read_text()
# Reuse only the existing host device mocks and storage regression cases.
code = span(host, '#include <cassert>', "''' + span(ufs, '    struct Span {")
code = code.replace('++reads;', 'if(checkWindow) assert(lba>=3 && lba+sectors<=123); ++reads; transferred += sectors;')
code = 'bool checkWindow=false; unsigned transferred = 0;\n' + code
code += span(ufs, '    struct Span {', '    bool online_')
code += span(host, '    struct {bool writable=false;', 'volatile uint32_t gCpuWorkerReady')
code += 'void iceland_ufs_read_activity() {}\n'
code += span(ufs, 'IOReturn IcelandUfsWindow::doAsyncReadWrite(',
             'extern "C" IOService *iceland_create_ufs_window')
code += span(host, 'void checkStorage(){', 'void checkHint(){')
code += r"""
int main(){
    checkStorage();
    checkWindow=true;
    IcelandUfsWindow w;
    w.spec_.offset_bytes=3*4096;
    w.spec_.size_bytes=120*4096;
    w.capacityBlks_=120*8;
    auto request=[&](unsigned block,unsigned n){
        IOStorageCompletion c;
        IOMemoryDescriptor buf(512*n);
        assert(w.doAsyncReadWrite(&buf,block,n,nullptr,&c)==0);
        assert(c.status==0 && c.bytes==512*n && !locked && !w.copying_);
        assert(!memcmp(buf.b.data(),disk.data()+w.spec_.offset_bytes+512*block,512*n));
    };
    auto prime=[&](unsigned length){
        w.current_={}; w.previous_={};
        request(12*8,length*8);
        request(4*8,8);
        transferred=0; reads=0;
    };
    prime(28);
    request(5*8,8);
    request(5*8+3,28*8-3);
    fprintf(stderr,"UFS converging streams: %d transactions, %u sectors\n",reads,transferred);
    assert(reads==1 && transferred==7);
    prime(28);
    request(5*8+1,10*8-1); // demand extends into previous window
    fprintf(stderr,"UFS cached demand suffix: %d transactions, %u sectors\n",reads,transferred);
    assert(reads==1 && transferred==7);
    prime(20); // previous ends one sector short of proposed fetch
    request(5*8,8);
    assert(reads==1 && transferred==28);
    prime(28);
    failAbove=1;
    request(5*8,8);
    assert(reads==2 && transferred==8 && w.current_.count==1);
    failAbove=28;
    // Cover both slots during an in-progress unlocked copy. A nested
    // miss may replace the spare, but must never overwrite the primary.
    w.current_={}; w.previous_={};
    request(40*8,8*8); request(70*8,8*8);
    reads=0; transferred=0;
    IOMemoryDescriptor outer(4096);
    IOStorageCompletion completion;
    outer.onCopy=[&](){
        assert(!locked && w.copying_);
        std::thread nested([&](){
            auto inner=[&](unsigned b, bool fail=false){
                IOStorageCompletion c; IOMemoryDescriptor buf(1536);
                buf.onCopy=[](){assert(locked);};
                assert(w.doAsyncReadWrite(&buf,b,3,nullptr,&c)==0);
                if(fail) {assert(c.status==kIOReturnIOError && !c.bytes);return;}
                assert(!c.status && c.bytes==1536 && w.copying_);
                assert(!memcmp(buf.b.data(),disk.data()+w.spec_.offset_bytes+b*512,1536));
            };
            for (unsigned i=0;i<8;i++) {inner(70*8+i);inner(40*8+i);}
            fprintf(stderr,"UFS nested hits: %d transactions, %u sectors\n",reads,transferred);
            assert(reads==0 && transferred==0);
            inner(90*8);inner(90*8+2);assert(reads==1);
            failRead=true;inner(101*8,true);failRead=false;
            assert(w.previous_.count==0 && reads==2);
            inner(90*8);assert(reads==3);
        });
        nested.join();
    };
    assert(!w.doAsyncReadWrite(&outer,70*8,8,nullptr,&completion));
    assert(!completion.status && completion.bytes==4096 && !w.copying_ && !locked);
    assert(!memcmp(outer.b.data(),disk.data()+w.spec_.offset_bytes+70*4096,4096));
    // Failed DMA cannot publish a partially assembled range.
    prime(28);failRead=true;
    IOMemoryDescriptor bad(10*4096); IOStorageCompletion fault;
    assert(!w.doAsyncReadWrite(&bad,5*8,80,nullptr,&fault));
    assert(fault.status==kIOReturnIOError && !fault.bytes && !w.current_.count);
    failRead=false;
    request(5*8,80);
    unsigned seed=52;
    for(unsigned i=0;i<3000;++i){
        seed=1664525u*seed+1013904223u;
        unsigned start=(seed>>8)%960;
        request(start,1+(seed%std::min(960-start,305u)));
    }
}
"""
with tempfile.TemporaryDirectory() as tmp:
    binary = Path(tmp) / 'storage52'
    subprocess.run([os.environ.get('CXX', 'c++'), '-std=c++17', '-pthread',
                    '-O2', '-x', 'c++', '-', '-o', binary], input=code, text=True, check=True)
    subprocess.run([binary], check=True)
