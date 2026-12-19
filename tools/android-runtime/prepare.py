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
extern void guest_cpu_thread_stack(void*,size_t);
extern uint64_t guest_cpu_call(uintptr_t,unsigned,const uint64_t*);
static uint64_t android_stack_call(uintptr_t fn,int n,const uint64_t* args,void *stack,size_t size) {
    guest_cpu_thread_stack((char*)stack+size,size);
    return guest_cpu_call(fn,(unsigned)n,args);
}
static void *allocate(size_t size) {'''),
('bbcpu_call_on_stack(', 'android_stack_call('),
('image = allocate(round_page(size));','''guest_cpu_init(runtime_low_map);
    image = allocate(round_page(size));'''),
('if (resolved) value = resolved + relocs[i].addend;', '''if (resolved) value = relocs[i].kind == 1 ? guest_cpu_host_function((void*)(resolved+relocs[i].addend)) : resolved+relocs[i].addend;'''),
('value=(host ? host : (uintptr_t)image+address)+relocs[i].addend;', '''value=(host ? host : (uintptr_t)image+address)+relocs[i].addend;
                if (host && relocs[i].kind==1) value=guest_cpu_host_function((void*)value);'''),
('bbcpu_recomp_load(bb_image_base);','guest_cpu_code((uintptr_t)image,size);')])
# Keep internal CPU support symbols local, but resolve calls from the runtime to the new engine.
patch('upstream-runtime/scripts/ios/build-core.sh',[('compile "$source" -std=gnu11','compile "$source" -Dbbcpu_call=legacy_call -Dbbcpu_call_full=legacy_call_full -Dbbcpu_set_thread_pointer=legacy_set_thread_pointer -std=gnu11')])
