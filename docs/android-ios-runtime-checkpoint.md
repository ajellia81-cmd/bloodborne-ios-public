# Android-derived iOS runtime checkpoint

The device fixture from [run 50446043470](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/50446043470) links a synthetic ABI 2 unit and Metal compute test for iPhoneOS ARM64. This establishes packaging, not launch, Metal execution on a device, or gameplay.

[Android 2.4.2](https://github.com/ducvd89/Bloodborne-Android/releases/tag/android-2.4.2) adds a startup stall report, a gameplay cheat fix and an Adreno driver update. The [change from the pinned 2.4.1 source](https://github.com/ducvd89/Bloodborne-Android/compare/307fbf99866d3675dea9099dc9c5ce3f0406ebd1...d9750900a6472eedc511748e1e640a8798533075) does not add an iPhoneOS runtime or change the AOT contract. The startup report is an independent diagnostic candidate. The Adreno update has no native Metal equivalent.

The Rebuild Tool's [main](https://github.com/ducvd89/Bloodborne-android-rebuild-tool/blob/6ebb33b0c729a3942fddaa03965360c699d7d900/src/codegen.cpp) and [macOS host branch](https://github.com/ducvd89/Bloodborne-android-rebuild-tool/blob/ec6561240b7a0fb0a081075cc737933ba8bfe76f/src/codegen.cpp) both select the Android target for AArch64 output. A macOS host build does not produce an iPhoneOS library. Build 51's personal ABI 4 library is for the existing iOS runtime.

The next runtime milestone requires a compatible, authorized iPhoneOS ABI 2 input plus its Darwin host and Metal runtime integration. Acceptance is a gameplay launch on the iPhone, followed by the paired frame-time comparison documented in the fixture README. The fixture IPA and older build 51 are separate artifacts.
