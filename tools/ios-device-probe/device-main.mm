// SPDX-License-Identifier: GPL-2.0-or-later
#import <UIKit/UIKit.h>
#import <Metal/Metal.h>
#include <cstdlib>
#include <cstring>
#include <cstdint>

int run_aot_probe(int argc, char** argv);

@interface ProbeDelegate : UIResponder <UIApplicationDelegate>
@property(nonatomic, strong) UIWindow* window;
@end

@implementation ProbeDelegate
- (BOOL)application:(UIApplication*)app didFinishLaunchingWithOptions:(NSDictionary*)options {
    (void)app;
    (void)options;
    UIViewController* controller = [UIViewController new];
    controller.view.backgroundColor = UIColor.systemBackgroundColor;
    UILabel* result = [UILabel new];
    result.translatesAutoresizingMaskIntoConstraints = NO;
    result.numberOfLines = 0;
    result.textAlignment = NSTextAlignmentCenter;
    result.text = @"AOT · Metal 확인 중";
    [controller.view addSubview:result];
    UILayoutGuide* area = controller.view.safeAreaLayoutGuide;
    [NSLayoutConstraint activateConstraints:@[
        [result.centerXAnchor constraintEqualToAnchor:area.centerXAnchor],
        [result.centerYAnchor constraintEqualToAnchor:area.centerYAnchor],
        [result.widthAnchor constraintLessThanOrEqualToAnchor:area.widthAnchor multiplier:0.9]
    ]];
    self.window = [[UIWindow alloc] initWithFrame:UIScreen.mainScreen.bounds];
    self.window.rootViewController = controller;
    [self.window makeKeyAndVisible];

    dispatch_async(dispatch_get_global_queue(QOS_CLASS_USER_INITIATED, 0), ^{
        NSBundle* bundle = NSBundle.mainBundle;
        NSString* unit = [bundle.privateFrameworksPath stringByAppendingPathComponent:@"Unit.dylib"];
        char name[] = "AOTProbe";
        char* arguments[] = {name, strdup(unit.fileSystemRepresentation), nullptr};
        const int code = arguments[1] ? run_aot_probe(2, arguments) : 3;
        free(arguments[1]);
        id<MTLDevice> device = MTLCreateSystemDefaultDevice();
        NSURL* shader = [bundle URLForResource:@"probe" withExtension:@"metallib"];
        id<MTLLibrary> library = shader ? [device newLibraryWithURL:shader error:nullptr] : nil;
        id<MTLFunction> function = [library newFunctionWithName:@"port_probe"];
        id<MTLComputePipelineState> pipeline = function
            ? [device newComputePipelineStateWithFunction:function error:nullptr] : nil;
        id<MTLBuffer> buffer = [device newBufferWithLength:sizeof(uint32_t)
                                                   options:MTLResourceStorageModeShared];
        id<MTLCommandQueue> queue = [device newCommandQueue];
        id<MTLCommandBuffer> command = [queue commandBuffer];
        id<MTLComputeCommandEncoder> encoder = [command computeCommandEncoder];
        if (pipeline && buffer && encoder) {
            [encoder setComputePipelineState:pipeline];
            [encoder setBuffer:buffer offset:0 atIndex:0];
            [encoder dispatchThreads:MTLSizeMake(1, 1, 1) threadsPerThreadgroup:MTLSizeMake(1, 1, 1)];
        }
        [encoder endEncoding];
        BOOL metalOK = NO;
        if (pipeline && buffer && encoder) {
            [command commit];
            [command waitUntilCompleted];
            metalOK = command.status == MTLCommandBufferStatusCompleted &&
                *static_cast<const uint32_t*>(buffer.contents) == 7;
        }
        dispatch_async(dispatch_get_main_queue(), ^{
            result.text = [NSString stringWithFormat:@"AOT ABI 2  %@\nMetal  %@",
                code == 0 ? @"통과" : [NSString stringWithFormat:@"실패 (%d)", code],
                metalOK ? @"통과" : @"실패"];
        });
    });
    return YES;
}
@end

int main(int argc, char** argv) {
    @autoreleasepool {
        return UIApplicationMain(argc, argv, nil, NSStringFromClass(ProbeDelegate.class));
    }
}
