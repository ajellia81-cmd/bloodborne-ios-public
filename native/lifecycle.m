#import <UIKit/UIKit.h>
#import <Metal/Metal.h>
#include "lifecycle.h"
#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include <time.h>
#include <stdatomic.h>
#include <pthread.h>
#import <os/proc.h>
#import <mach/mach.h>
#include <mach/mach_time.h>
#include <sys/resource.h>
#include <unistd.h>
/* In libproc; iOS ships the symbol but not the header. */
extern int proc_pid_rusage(int pid, int flavor, rusage_info_t *buffer);

extern void runtime_audio_set_paused(int paused);
static NSMutableSet<id<MTLCommandQueue>> *queues;
static int inactive;
static pthread_mutex_t queue_registry_lock=PTHREAD_MUTEX_INITIALIZER;
static _Atomic(time_t) pressure_until;
int bb_ios_memory_pressure(void) {
    time_t deadline = atomic_load(&pressure_until);
    return deadline && time(NULL) < deadline;
}
static void memory_report(const char *stage) {
    task_vm_info_data_t info={0};mach_msg_type_number_t count=TASK_VM_INFO_COUNT;
    if(task_info(mach_task_self(),TASK_VM_INFO,(task_info_t)&info,&count)==KERN_SUCCESS)
        printf("iOS memory (%s): footprint=%llu MiB, remaining allocation allowance=%llu MiB epoch=%lld\n",stage,
            (unsigned long long)(info.phys_footprint>>20),
            (unsigned long long)(os_proc_available_memory()>>20),(long long)time(NULL));
    /* Jetsam can kill for system-wide shortage while this process's footprint stays small:
     * wired GPU memory shows up here and not in phys_footprint. */
    vm_statistics64_data_t vm={0};mach_msg_type_number_t vm_count=HOST_VM_INFO64_COUNT;
    const mach_port_t host=mach_host_self();
    if(host_statistics64(host,HOST_VM_INFO64,(host_info64_t)&vm,&vm_count)==KERN_SUCCESS)
        printf("iOS system memory (%s): wired=%llu MiB, free=%llu MiB, compressor=%llu MiB\n",stage,
            (unsigned long long)(((uint64_t)vm.wire_count*vm_kernel_page_size)>>20),
            (unsigned long long)(((uint64_t)vm.free_count*vm_kernel_page_size)>>20),
            (unsigned long long)(((uint64_t)vm.compressor_page_count*vm_kernel_page_size)>>20));
    mach_port_deallocate(mach_task_self(),host);
}

static _Atomic(uint64_t) completed_gpu_us;

/* Build 53 telemetry: GPU busy time without counting overlapping command buffers twice.
 * Completion callbacks can arrive slightly out of order, so this is a close lower bound. */
static pthread_mutex_t gpu_busy_lock=PTHREAD_MUTEX_INITIALIZER;
static double gpu_busy_end,gpu_busy_seconds,gpu_busy_total;
static void note_gpu_interval(double start,double end){
    pthread_mutex_lock(&gpu_busy_lock);
    const double from=start>gpu_busy_end?start:gpu_busy_end;
    if(end>from){gpu_busy_seconds+=end-from;gpu_busy_total+=end-from;gpu_busy_end=end;}
    pthread_mutex_unlock(&gpu_busy_lock);
}
/* For the renderer's dynamic resolution (never reset). */
double bb_ios_gpu_busy_total(void){
    pthread_mutex_lock(&gpu_busy_lock);
    const double value=gpu_busy_total;
    pthread_mutex_unlock(&gpu_busy_lock);
    return value;
}
static double take_gpu_busy_seconds(void){
    pthread_mutex_lock(&gpu_busy_lock);
    const double value=gpu_busy_seconds;gpu_busy_seconds=0;
    pthread_mutex_unlock(&gpu_busy_lock);
    return value;
}

/* Per-thread CPU time since the previous report. Only the frame reporter calls this,
 * and it holds thread_report_lock, so the history needs no other protection. */
#define BB_THREADS 256
struct thread_sample{uint64_t id,cpu_ns;char name[64];double share;};
static pthread_mutex_t thread_report_lock=PTHREAD_MUTEX_INITIALIZER;
static int by_share(const void *a,const void *b){
    const double x=((const struct thread_sample*)a)->share,y=((const struct thread_sample*)b)->share;
    return x<y?1:x>y?-1:0;
}
static void thread_report(uint64_t elapsed_ns){
    static struct thread_sample previous[BB_THREADS],current[BB_THREADS];
    static unsigned previous_count;
    thread_act_array_t threads=NULL;mach_msg_type_number_t total=0;
    pthread_mutex_lock(&thread_report_lock);
    if(task_threads(mach_task_self(),&threads,&total)!=KERN_SUCCESS){
        pthread_mutex_unlock(&thread_report_lock);return;
    }
    unsigned count=0;double sum=0;
    for(mach_msg_type_number_t i=0;i<total;++i){
        thread_identifier_info_data_t ident;mach_msg_type_number_t ic=THREAD_IDENTIFIER_INFO_COUNT;
        thread_extended_info_data_t ext;mach_msg_type_number_t ec=THREAD_EXTENDED_INFO_COUNT;
        if(count<BB_THREADS &&
           thread_info(threads[i],THREAD_IDENTIFIER_INFO,(thread_info_t)&ident,&ic)==KERN_SUCCESS &&
           thread_info(threads[i],THREAD_EXTENDED_INFO,(thread_info_t)&ext,&ec)==KERN_SUCCESS){
            struct thread_sample *t=&current[count++];
            t->id=ident.thread_id;t->cpu_ns=ext.pth_user_time+ext.pth_system_time;
            snprintf(t->name,sizeof(t->name),"%.63s",ext.pth_name[0]?ext.pth_name:"unnamed");
            t->share=0;
            for(unsigned j=0;j<previous_count;++j) if(previous[j].id==t->id){
                if(t->cpu_ns>previous[j].cpu_ns)
                    t->share=100.0*(t->cpu_ns-previous[j].cpu_ns)/elapsed_ns;
                break;
            }
            sum+=t->share;
        }
        mach_port_deallocate(mach_task_self(),threads[i]);
    }
    vm_deallocate(mach_task_self(),(vm_address_t)threads,total*sizeof(thread_act_t));
    memcpy(previous,current,count*sizeof(current[0]));previous_count=count;
    qsort(current,count,sizeof(current[0]),by_share);
    char line[1024];size_t used=0;line[0]=0;
    for(unsigned i=0;i<count && i<8 && current[i].share>=1.0 && used<sizeof(line)-1;++i){
        const int n=snprintf(line+used,sizeof(line)-used," [%llu %s %.0f%%]",
            (unsigned long long)current[i].id,current[i].name,current[i].share);
        if(n<0)break;
        used+=(size_t)n;
    }
    printf("iOS CPU: total %.0f%% of one core, %u threads; top%s\n",sum,count,line);
    pthread_mutex_unlock(&thread_report_lock);
}

/* Where this process's CPU time ran since the previous report: how much of it on performance
 * cores, at what clock, and how long runnable threads waited for a core. It tells a thermal
 * slowdown from too many busy threads. One system call per report. */
static void core_report(uint64_t elapsed_ns){
    static struct rusage_info_v6 previous;static int have;
    static pthread_mutex_t lock=PTHREAD_MUTEX_INITIALIZER;
    struct rusage_info_v6 now;
    if(proc_pid_rusage(getpid(),RUSAGE_INFO_V6,(rusage_info_t*)&now)!=0)return;
    mach_timebase_info_data_t base;mach_timebase_info(&base);
    pthread_mutex_lock(&lock);
    if(have){
        const double ns=(double)base.numer/base.denom;
        const double cpu=ns*((now.ri_user_time+now.ri_system_time)-(previous.ri_user_time+previous.ri_system_time));
        const double pcpu=ns*((now.ri_user_ptime+now.ri_system_ptime)-(previous.ri_user_ptime+previous.ri_system_ptime));
        const double cycles=(double)(now.ri_cycles-previous.ri_cycles);
        const double pcycles=(double)(now.ri_pcycles-previous.ri_pcycles);
        const double runnable=ns*(now.ri_runnable_time-previous.ri_runnable_time);
        printf("iOS cores (frame interval): cpu %.0f%% of one core, %.0f%% of it on P cores; P %.2f GHz, "
               "E %.2f GHz; runnable %.0f%% of one core\n",
               100.0*cpu/elapsed_ns,cpu>0?100.0*pcpu/cpu:0,pcpu>0?pcycles/pcpu:0,
               cpu>pcpu?(cycles-pcycles)/(cpu-pcpu):0,100.0*runnable/elapsed_ns);
    }
    previous=now;have=1;
    pthread_mutex_unlock(&lock);
}

#define BB_FRAMES 1024
static uint64_t frame_samples[BB_FRAMES];
static unsigned frame_sample_count;
static int by_interval(const void *a,const void *b){
    const uint64_t x=*(const uint64_t*)a,y=*(const uint64_t*)b;
    return x<y?-1:x>y?1:0;
}

/* Called with the GPU lease held. All runtime Metal command buffers use this bridge. */
void bb_ios_metal_commit_locked(void *buffer) {
    id<MTLCommandBuffer> command = (__bridge id<MTLCommandBuffer>)buffer;
    if (!command) { fprintf(stderr,"iOS Metal: nil command buffer (allocation failed)\n"); return; }
    // The registry owns each queue for the app lifetime. Register on first use
    // by this thread and whenever it switches queues.
    static _Thread_local void *last_queue;
    id<MTLCommandQueue> queue = command.commandQueue;
    void *identity = (__bridge void *)queue;
    if (last_queue != identity) {
        pthread_mutex_lock(&queue_registry_lock);
        if (!queues) queues = [NSMutableSet new];
        [queues addObject:queue];
        pthread_mutex_unlock(&queue_registry_lock);
        last_queue = identity;
    }
    // Sample one submission in 32 on each submitting thread, using the existing callback.
    static _Thread_local unsigned sequence;
    const BOOL sampled = (++sequence & 31u) == 0;
    const uint64_t submitted = sampled ? clock_gettime_nsec_np(CLOCK_MONOTONIC) : 0;
    [command addCompletedHandler:^(id<MTLCommandBuffer> completed) {
        const double gpu_start = completed.GPUStartTime;
        const double duration = completed.GPUEndTime - gpu_start;
        if (duration > 0 && gpu_start > 0) {
            note_gpu_interval(gpu_start, gpu_start + duration);
            atomic_fetch_add_explicit(&completed_gpu_us, (uint64_t)(duration * 1e6),
                                      memory_order_relaxed);
        }
        if (sampled && duration > 0 && gpu_start > 0) {
            static pthread_mutex_t sample_lock = PTHREAD_MUTEX_INITIALIZER;
            static unsigned count;
            static double gpu_sum, gpu_max, latency_max;
            const double gpu = 1000.0 * duration;
            const double latency = (clock_gettime_nsec_np(CLOCK_MONOTONIC) - submitted) / 1e6;
            double report_mean = 0, report_gpu_max = 0, report_latency_max = 0;
            pthread_mutex_lock(&sample_lock);
            gpu_sum += gpu;
            if (gpu > gpu_max) gpu_max = gpu;
            if (latency > latency_max) latency_max = latency;
            if (++count == 32) {
                report_mean = gpu_sum / count;
                report_gpu_max = gpu_max;
                report_latency_max = latency_max;
                count = 0;
                gpu_sum = gpu_max = latency_max = 0;
            }
            pthread_mutex_unlock(&sample_lock);
            if (report_mean > 0) {
                printf("iOS Metal sampled submissions: GPU mean %.2f ms max %.2f ms, submit-to-callback max %.2f ms (32 samples)\n",
                       report_mean, report_gpu_max, report_latency_max);
            }
        }
        if (completed.status == MTLCommandBufferStatusError) {
            fprintf(stderr, "iOS Metal command failed: label=%s gpu=%.2f ms; %s\n",
                    completed.label.UTF8String, 1000.0 * duration, completed.error.description.UTF8String);
        }
    }];
    [command commit];
}
void bb_ios_metal_commit(void *buffer) {
    bb_ios_gpu_begin();
    bb_ios_metal_commit_locked(buffer);
    bb_ios_gpu_end();
}
static pthread_mutex_t frame_stats_lock=PTHREAD_MUTEX_INITIALIZER;
static uint64_t last_frame_ns,window_ns,frame_max_ns,frame_intervals;
static void reset_frame_stats(void){
    pthread_mutex_lock(&frame_stats_lock);
    last_frame_ns=window_ns=frame_max_ns=frame_intervals=0;
    frame_sample_count=0;
    pthread_mutex_unlock(&frame_stats_lock);
}
void bb_ios_note_frame(void){
    struct timespec ts;clock_gettime(CLOCK_MONOTONIC,&ts);
    const uint64_t now=(uint64_t)ts.tv_sec*1000000000ull+(uint64_t)ts.tv_nsec;
    pthread_mutex_lock(&frame_stats_lock);
    if(!last_frame_ns){atomic_exchange(&completed_gpu_us,0);take_gpu_busy_seconds();frame_sample_count=0;last_frame_ns=window_ns=now;pthread_mutex_unlock(&frame_stats_lock);return;}
    const uint64_t interval=now-last_frame_ns;last_frame_ns=now;++frame_intervals;
    if(interval>frame_max_ns)frame_max_ns=interval;
    if(frame_sample_count<BB_FRAMES)frame_samples[frame_sample_count++]=interval;
    const uint64_t elapsed=now-window_ns;
    if (elapsed < 5000000000ull) {
        pthread_mutex_unlock(&frame_stats_lock);
        return;
    }
    const uint64_t frames = frame_intervals;
    const uint64_t max_interval = frame_max_ns;
    const uint64_t gpu_us = atomic_exchange_explicit(&completed_gpu_us, 0, memory_order_relaxed);
    static uint64_t sorted[BB_FRAMES];
    static pthread_mutex_t percentile_lock = PTHREAD_MUTEX_INITIALIZER;
    pthread_mutex_lock(&percentile_lock);
    const unsigned samples = frame_sample_count;
    memcpy(sorted, frame_samples, samples * sizeof(sorted[0]));
    frame_sample_count = 0;
    window_ns = now;
    frame_max_ns = frame_intervals = 0;
    pthread_mutex_unlock(&frame_stats_lock);

    if (samples) {
        qsort(sorted, samples, sizeof(sorted[0]), by_interval);
        unsigned late = 0, stalls = 0;
        for (unsigned i = 0; i < samples; ++i) {
            late += sorted[i] > 34000000ull;
            stalls += sorted[i] > 100000000ull;
        }
        printf("iOS frame spread: p50 %.2f p95 %.2f p99 %.2f ms; over 34 ms %u, over 100 ms %u of %u frames\n",
               sorted[(samples - 1) * 50 / 100] / 1e6, sorted[(samples - 1) * 95 / 100] / 1e6,
               sorted[(samples - 1) * 99 / 100] / 1e6, late, stalls, samples);
    }
    pthread_mutex_unlock(&percentile_lock);
    printf("iOS GPU busy per presented frame: %.2f ms (overlaps counted once)\n",
           take_gpu_busy_seconds() * 1000.0 / frames);
    thread_report(elapsed);
    core_report(elapsed);

    static const char* names[] = {"nominal", "fair", "serious", "critical"};
    NSProcessInfo* info = NSProcessInfo.processInfo;
    const NSInteger thermal = info.thermalState;
    printf("iOS game frames: %.2f FPS, average %.2f ms, maximum %.2f ms; thermal=%s lowPower=%d\n",
           frames * 1000000000.0 / elapsed, elapsed / (frames * 1000000.0),
           max_interval / 1000000.0, thermal >= 0 && thermal < 4 ? names[thermal] : "unknown",
           (int)info.lowPowerModeEnabled);
    printf("iOS Metal completed command time per presented frame: %.2f ms (interval mean, overlaps included)\n",
           gpu_us / (1000.0 * frames));
    memory_report("frame interval");
}

extern void bb_ios_motor_suspend(void);
extern void bb_ios_motor_resume(void);
static void resume_game(void);
static void pause_game(void) {
    bb_ios_motor_suspend();
    if (inactive) return;
    // UIKit can notify reentrantly while this thread owns a drawable transaction.
    // Close admission now and drain after that transaction unwinds.
    if (bb_ios_gpu_in_lease()) {
        static int deferred;
        bb_ios_set_background(1);
        if (!deferred) {
            deferred=1;
            dispatch_async(dispatch_get_main_queue(),^{
                deferred=0;
                if (UIApplication.sharedApplication.applicationState==UIApplicationStateActive) {
                    resume_game();
                    if (!inactive) bb_ios_set_background(0);
                } else pause_game();
            });
        }
        return;
    }
    inactive=1;
    reset_frame_stats();
    memory_report("inactive");
    bb_ios_set_background(1);
    runtime_audio_set_paused(1);
    bb_ios_gpu_quiesce_begin();
    // Enqueue every drain marker before waiting, with one budget for all queues.
    dispatch_group_t drain = dispatch_group_create();
    const dispatch_time_t deadline = dispatch_time(DISPATCH_TIME_NOW, 500 * NSEC_PER_MSEC);
    unsigned markers = 0;
    unsigned unavailable = 0;
    for (id<MTLCommandQueue> queue in queues) {
        id<MTLCommandBuffer> fence = [queue commandBuffer];
        if (!fence) {
            ++unavailable;
            continue;
        }
        ++markers;
        fence.label = @"Bloodborne background drain";
        dispatch_group_enter(drain);
        [fence addCompletedHandler:^(id<MTLCommandBuffer> completed) {
            dispatch_group_leave(drain);
        }];
        [fence commit];
    }
    const long timed_out = dispatch_group_wait(drain, deadline);
    bb_ios_gpu_end();
    if (timed_out || unavailable) {
        fprintf(stderr, "iOS lifecycle: GPU drain timeout=%d markers=%u unavailable=%u (shared 500 ms budget)\n",
                timed_out != 0, markers, unavailable);
    }
    puts("iOS lifecycle: inactive; guest execution, audio and Metal submissions paused");
}
static void resume_game(void) {
    bb_ios_motor_resume();
    if (!inactive) return;
    runtime_audio_set_paused(0);
    inactive=0;
    reset_frame_stats();
    memory_report("active");
    bb_ios_set_background(0);
    puts("iOS lifecycle: active; audio reset and guest/Metal gates resumed");
}
static void pump_foreground(void) {
    if (![NSThread isMainThread]) return;
    while (bb_ios_is_background()) {
        @autoreleasepool {
            [[NSRunLoop mainRunLoop] runMode:NSDefaultRunLoopMode
                beforeDate:[NSDate dateWithTimeIntervalSinceNow:0.02]];
        }
    }
}
void bb_ios_lifecycle_install(void) {
    static dispatch_once_t once;
    dispatch_once(&once,^{
        bb_ios_main_pump=pump_foreground;
        memory_report("startup");
        NSNotificationCenter *center=[NSNotificationCenter defaultCenter];
        [center addObserverForName:UIApplicationWillResignActiveNotification object:nil queue:nil
                       usingBlock:^(NSNotification *note) { pause_game(); }];
        [center addObserverForName:UIApplicationDidEnterBackgroundNotification object:nil queue:nil
                       usingBlock:^(NSNotification *note) { pause_game(); }];
        [center addObserverForName:UIApplicationDidBecomeActiveNotification object:nil queue:nil
                       usingBlock:^(NSNotification *note) { resume_game(); }];
        [center addObserverForName:UIApplicationDidReceiveMemoryWarningNotification object:nil queue:nil
                       usingBlock:^(NSNotification *note) { atomic_store(&pressure_until, time(NULL) + 30); memory_report("UIKit memory warning"); }];
        if (UIApplication.sharedApplication.applicationState != UIApplicationStateActive) pause_game();
    });
}


