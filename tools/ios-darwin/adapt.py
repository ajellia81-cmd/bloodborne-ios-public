from pathlib import Path
def replace(s,a,b,x):
 i=s.index(a);return s[:i]+x+s[s.index(b,i):]
p=Path('cpu/guest_cpu_native.cpp')
s=p.read_text().replace('<ucontext.h>','<sys/ucontext.h>').replace('<sys/syscall.h>','<mach/mach_time.h>')
s=replace(s,'#if defined(__aarch64__)\n    uint64_t f;', '\n}', '''    mach_timebase_info_data_t tb{};
    mach_timebase_info(&tb);
    return 1000000000ULL * tb.denom / tb.numer;''')
s=replace(s,"        // - cores:", "        cpuid_host.cores",'''        const long n = sysconf(_SC_NPROCESSORS_ONLN);
        unsigned cpus = n > 0 ? unsigned(n) : 1;
''')
s=replace(s,"        // - brand string:", "    });",'''        cpuid_host.midr = 0;
        cpuid_host.clzero = false;
''')
s=replace(s,'    uint64_t v;\n    __asm__','    return v <<','    uint64_t v = mach_absolute_time();\n')
s=replace(s,'    unsigned cpu = 0;', '    const bbaot::CpuidResult','    h.cpu = 0;\n')
s=replace(s,'    auto& m = static_cast<ucontext_t*>','    return true;', '''    auto& m = static_cast<ucontext_t*>(ucontext)->uc_mcontext->__ss;
    uint32_t insn;
    std::memcpy(&insn, reinterpret_cast<const void*>(m.__pc), 4);
    uint64_t regs[31];
    std::memcpy(regs, m.__x, sizeof(m.__x));
    regs[29] = m.__fp;
    regs[30] = m.__lr;
    if (!bbaot::EmulateAtomic(insn, regs, m.__sp) || regs[18] != m.__x[18]) return false;
    std::memcpy(m.__x, regs, sizeof(m.__x));
    m.__fp = regs[29];
    m.__lr = regs[30];
    m.__pc += 4;
''').replace('uc_mcontext.', 'uc_mcontext->__ss.__')
p.write_text(s)
p=Path('cpu/guest_cpu_aot.cpp')
s=p.read_text().replace('<ucontext.h>','<sys/ucontext.h>').replace('<sys/syscall.h>','<mach/mach.h>').replace('syscall(SYS_gettid)','pthread_mach_thread_np(pthread_self())').replace('pthread_setname_np(pthread_self(), ','pthread_setname_np(')
s=replace(s,'    iovec local','\n}', '''    mach_vm_size_t copied = 0;
    return vm_read_overwrite(mach_task_self(),address,sizeof(value),reinterpret_cast<vm_address_t>(&value),&copied)==KERN_SUCCESS && copied==sizeof(value) ? value : 0;''')
s=replace(s,'            char name[32] = "?", path','            std::fprintf(stderr, "    %-15s','''            char name[32];
            std::snprintf(name, sizeof(name), "thread-%d", int(t->tid));
''').replace('if (syscall(SYS_getcpu, &cpu, &node, nullptr) != 0) cpu = node = 0;', 'cpu = node = 0;')
p.write_text(s)
p=Path('cpu/host_call_arm64.S')
p.write_text('\n'.join(x.replace('bbcpu_host_call','_bbcpu_host_call') for x in p.read_text().splitlines() if not x.strip().startswith(('.type','.size','.section'))) + '\n')

# Preserve the complete SysV register arguments for Metal/HLE callbacks.
p=Path('cpu/guest_cpu_aot.cpp')
s=p.read_text().replace('mach_vm_size_t copied','vm_size_t copied')
sig='uint64_t guest_cpu_call_floats(uintptr_t fn, unsigned count, const uint64_t* args, unsigned nfloats, const float* floats)'
assert s.count(sig+' {')==1
s=s.replace(sig+' {','''static uint64_t CallRegisters(uintptr_t fn, unsigned count, const uint64_t* args, unsigned nfloats, const float* floats,
        const uint8_t (*vectors)[16], uint64_t* out, uint8_t (*resultVectors)[16]) {''')
s=s.replace('std::memcpy(s.xmm.sse.data[i], &floats[i], sizeof(float));','''if (vectors) std::memcpy(s.xmm.sse.data[i], vectors[i], 16);
        else std::memcpy(s.xmm.sse.data[i], &floats[i], sizeof(float));''')
s=s.replace('    const uint64_t result = s.gregs[RAX];','''    const uint64_t result = s.gregs[RAX];
    if (out) { out[0] = result; out[1] = s.gregs[RDX]; }
    if (resultVectors) std::memcpy(resultVectors, s.xmm.sse.data, 32);''')
s=s.replace('void guest_cpu_thread_stack(void* top, size_t) {',sig+''' {
    return CallRegisters(fn,count,args,nfloats,floats,nullptr,nullptr,nullptr);
}
extern "C" void bbcpu_call_full(uintptr_t fn, const uint64_t gpr[6], const uint8_t xmm[8][16],
                                uint64_t out_gpr[2], uint8_t out_xmm[2][16]) {
    const uint64_t zeros[6] = {};
    CallRegisters(fn,6,gpr ? gpr : zeros,xmm ? 8 : 0,nullptr,xmm,out_gpr,out_xmm);
}
extern "C" uint64_t bbcpu_call(uintptr_t fn, int count, const uint64_t* args) {
    if (count < 0 || count > 6) std::abort();
    return guest_cpu_call(fn,unsigned(count),args);
}
extern "C" void bbcpu_set_thread_pointer(uintptr_t tcb) {
    guest_cpu_set_gs(reinterpret_cast<void*>(tcb));
}
void guest_cpu_thread_stack(void* top, size_t) {''')
p.write_text(s)

