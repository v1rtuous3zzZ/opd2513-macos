#!/usr/bin/env python3
"""Exercise the pinned A840 cache code with a sandbox policy double and real file I/O."""
from pathlib import Path
import subprocess
import sys
import tempfile

src = Path(sys.argv[1])
objc = (src / "objc/NativeAdrenoMetalV2/NativeAdrenoMetalV2.mm").read_text()
air = (src / "cpp/air-to-nir/src/air_cache.cpp").read_text()


def function(text, start):
    pos = text.index(start)
    return text[pos:text.index("\n}", pos) + 2]


guard = function(objc, "static bool nm_v2_shcache_create_denied(")
probe = function(objc, "    char probePath[1024]")
mkdir_p = function(air, "bool mkdir_p(")
test = r'''
#include <cassert>
#include <cerrno>
#include <cstdarg>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <fcntl.h>
#include <limits.h>
#include <string>
#include <sys/stat.h>
#include <unistd.h>
#include <filesystem>
namespace fs = std::filesystem;
static std::string allowed;
static int checked = 0;
// The fourth argument follows the variadic ABI on Darwin arm64.
static int policy(pid_t, const char* op, int flags, ...) {
    if (!op) return 1;
    assert(strcmp(op, "file-write-create")==0 && flags==0x40000001);
    va_list args;
    va_start(args, flags);
    const char* path = va_arg(args, const char*);
    va_end(args);
    assert(path);
    ++checked;
    return allowed != path;
}
#define dlsym(handle,symbol) static_cast<nm_sandbox_check_fn>(&policy)
#ifndef __APPLE__
#define strlcpy(out,in,n) size_t(snprintf(out,n,"%s",in))
#endif
#define arc4random() 2345u
#define YES true
#define NO false
static bool nm_v2_shcache_guard_on() {return true;}
''' + guard + '\n' + mkdir_p + r'''
static bool probe_dir(const char* utf8, const char* metalFilePrefix) {
''' + probe + r'''
int main() {
    auto root = fs::canonical(fs::current_path());
    allowed = root.string();
    fs::create_directory_symlink(root, "alias");
    assert(!nm_v2_shcache_create_denied((root/"alias/cache/ab").c_str()));
    assert(checked == 1);
    assert(nm_v2_shcache_create_denied("relative"));
    assert(nm_v2_shcache_create_denied(("/"+std::string(PATH_MAX,'x')).c_str()));
    assert(mkdir_p("cache/ab") && mkdir_p("cache/ab"));
    auto dir = root/"cache/ab";
    assert(nm_v2_shcache_create_denied((dir/"forbidden").c_str()));
    assert(!probe_dir(dir.c_str(),nullptr));
    allowed = dir.string();
    assert(probe_dir(dir.c_str(),nullptr) && fs::is_empty(dir));
    allowed.clear();
    assert(probe_dir(dir.c_str(),"functions") && fs::is_empty(dir));
    assert(!probe_dir((dir/"missing").c_str(),"functions"));
    auto file = dir/("functions"+std::to_string(getpid())+"2345.data.tmp");
    int fd = open(file.c_str(),O_CREAT|O_EXCL|O_WRONLY,0600);
    assert(fd>=0);
    close(fd);
    assert(!probe_dir(dir.c_str(),"functions") && fs::exists(file));
    assert(nm_v2_shcache_create_denied(file.c_str()));
    assert(!mkdir_p((file/"x").string()));
    puts("PASS: canonical paths, sandbox denials, Metal filenames, exclusive creation, cleanup, cache directories");
}
'''
with tempfile.TemporaryDirectory() as tmp:
    exe = Path(tmp) / "cache-test"
    subprocess.run(["c++", "-std=c++17", "-Wall", "-Wextra", "-Werror", "-x", "c++",
                    "-", "-o", exe], input=test, text=True, check=True)
    subprocess.run([exe], cwd=tmp, check=True)
