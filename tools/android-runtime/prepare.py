from pathlib import Path
def patch(path, changes):
 p=Path(path);s=p.read_text()
 for a,b in changes:
  assert a in s,(path,a)
  s=s.replace(a,b)
 p.write_text(s)
patch('native/main.c',[('Frameworks/librecomp.dylib','Frameworks/libbbaot.dylib'),('"BB_RECOMP_LIB"','"BB_AOT"'),('setenv("BB_DATA_DIR",root,1);','''setenv("BB_DATA_DIR",root,1);
    char misses[4096];
    snprintf(misses,sizeof misses,"%s/aot-misses.log",root);
    setenv("BB_AOT_MISS_LOG",misses,1);''')])
patch('scripts/package-native.sh',[('output/native-diagnostics.o output/init-trace.o','output/libbbcpu.dylib -Wl,-rpath,@executable_path/Frameworks output/native-diagnostics.o output/init-trace.o')])
base='upstream-runtime/src/'
patch(base+'platform.c',[('if (pthread_setspecific(guest_tls_key,tcb))','extern void guest_cpu_set_gs(void*); guest_cpu_set_gs(tcb);\n    if (pthread_setspecific(guest_tls_key,tcb))'),('return (uint32_t)guest_tls_key*8;', 'return 0;')])
patch(base+'probe.c',[('static void *allocate(size_t size) {','''extern void guest_cpu_init(void* (*)(size_t,int));
extern void guest_cpu_code(uintptr_t,size_t);
extern uintptr_t guest_cpu_host_function(void*);
static void *allocate(size_t size) {'''),
('image = allocate(round_page(size));','''guest_cpu_init(runtime_low_map);
    image = allocate(round_page(size));'''),
('if (resolved) value = resolved + relocs[i].addend;', '''if (resolved) value = relocs[i].kind == 1 ? guest_cpu_host_function((void*)(resolved+relocs[i].addend)) : resolved+relocs[i].addend;'''),
('value=(host ? host : (uintptr_t)image+address)+relocs[i].addend;', '''value=(host ? host : (uintptr_t)image+address)+relocs[i].addend;
                if (host && relocs[i].kind==1) value=guest_cpu_host_function((void*)value);'''),
('bbcpu_recomp_load(bb_image_base);','guest_cpu_code((uintptr_t)image,size);')])
# Keep internal CPU support symbols local, but resolve calls from the runtime to the new engine.
patch('upstream-runtime/scripts/ios/build-core.sh',[('compile "$source" -std=gnu11','compile "$source" -Dbbcpu_call=legacy_call -Dbbcpu_call_on_stack=legacy_call_on_stack -Dbbcpu_call_full=legacy_call_full -Dbbcpu_set_thread_pointer=legacy_set_thread_pointer -std=gnu11')])

# All stack-bound entry points (including guest pthreads) must use the same
# native engine. Keep the host stack and guest stack separate.
patch(base+'platform.c',[('uint32_t bb_guest_tls_displacement(void) {\n    pthread_once', '''extern void guest_cpu_thread_stack(void*, size_t);
extern uint64_t guest_cpu_call(uintptr_t, unsigned, const uint64_t*);
uint64_t bbcpu_call_on_stack(uintptr_t fn, int n, const uint64_t* args, void* stack, size_t size) {
    if (!stack || size < 4096 || n < 0 || (n && !args)) abort();
    guest_cpu_thread_stack((char*)stack + size, size);
    return guest_cpu_call(fn, (unsigned)n, args);
}
uint32_t bb_guest_tls_displacement(void) {
    pthread_once''')])
patch(base+'runtime_thread.c',[
 ('static void *host_start(void *p) {','''extern void guest_cpu_abandon(void);
extern void guest_cpu_thread_end(void);
static void *host_start(void *p) {'''),
 ('    runtime_thread_keys_cleanup();','''    // A guest pthread_exit can longjmp across the CPU entry frame.
    // Reset nesting before invoking any guest TLS destructor.
    guest_cpu_abandon();
    runtime_thread_keys_cleanup();
    guest_cpu_thread_end();''')
])

# The AOT artifact contains the statically patched image, but no alternate
# implementations for executable-code mutations made by the legacy GPU hooks.
# Do not install those hooks in this native-only runtime. The GPU's host
# initialization and all static image patches remain unchanged; the engine
# still validates every compiled unit against the final image.
patch(base+'probe.c',[
 ('    if (!cpu_only) bbgpu_patch_image(image, size);',
  '    if (!cpu_only) puts("AOT compatibility: legacy dynamic GPU guest hooks disabled; static image patches retained");'),
 ('puts("CPU: guest code runs through bbcpu (BB_CPU=interp)");',
  'puts("CPU: native AOT execution; unit hash verification enabled");')
])
patch('native/main.c',[
 ('setenv("BB_IOS_ADAPTIVE_30","1",1);','''setenv("BB_IOS_ADAPTIVE_30","0",1);
    setenv("BB_GAME_HOOKS","0",1);
    setenv("BB_FRAME_HOOKS","0",1);
    setenv("BB_GAME_LOCK","0",1);
    setenv("BB_AOT_DEBUG","1",1);'''),
 ('puts("Bloodborne iOS build 51; bounded GPU drain and scheduler timing.");',
  'puts("BB-Android build 3; native-compatible static patch profile.");')
])
