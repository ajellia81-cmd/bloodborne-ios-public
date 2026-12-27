# iOS 런타임 최적화 개발 이력 (Build 1–52)

기록 기준: 2026-12-27 (KST). 이 문서는 기존 맥 기반 iOS 런타임의 개발 이력을 보존하는 종료 시점의 기술 기록이다. 새로운 게임 구현, 새 빌드 또는 배포를 수행하는 문서가 아니다. 공개 소스, Git 커밋, 공개 Actions 결과, 이전 사용자 실기 피드백 중 비민감 요약만 다룬다.

## 1. 최종 기준점 및 범위

- `main`: Build 51, [3baf156072a0b77ed938b97cd1041d441a0c1cac](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/3baf156072a0b77ed938b97cd1041d441a0c1cac). 마지막 사용자 실기 실행이 확인된 개인 빌드의 공개 런타임 기준점. 공개 CI [성공 #47497021460](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47497021460) 및 [SDK 검사 성공 #47497021428](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47497021428).
- `mac-host-renderer-build52`: [395df359f589b12b09f57cc2fd980173d5bbc548](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/395df359f589b12b09f57cc2fd980173d5bbc548). Build 51 바로 다음의 한 커밋, 공개 소스 파일 4개 변경. [소스 비교](https://github.com/ajellia81-cmd/bloodborne-ios-public/compare/3baf156072a0b77ed938b97cd1041d441a0c1cac...395df359f589b12b09f57cc2fd980173d5bbc548). 공개 런타임 CI [성공 #50831294210](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/50831294210); 개인 AOT 포함 최종 IPA는 미생성, 실기는 미검증. main과 병합하지 않았다.
- 이력의 iOS 경로는 Bloodborne-native 공개 runtime의 네이티브 Metal 경로이다. BB-Android 실험은 별도 계열이며 중단되었고 본 맥 기반 최적화 이력에 합치지 않는다.
- 사용자 목표: iPhone 18 Pro Max 2868×1320 출력에서 실제 렌더 30 FPS, 정상 게임 속도, cold-cache 첫 방문과 반복 방문의 stutter 최소화. 렌더 품질과 기존 화면비 유지, 동적 해상도/프레임 생성은 최종 최적화 범위에서 제외. 30 FPS의 기준 프레임 시간은 33.33 ms.
- 공개 저장소에는 게임 파일, 원본 실행 코드, 생성 게임 코드, 개인 AOT, 개인 IPA, 개인 기기 원본 로그 또는 사용자 식별 정보가 포함되지 않는다. 개인 이미지/게임 음원도 새로 추가하지 않는다. GPL 런타임 소스와 의존성 고지는 기존 LICENSE 및 관련 문서에 따른다. 이전 개인 제작 이력은 현재 작업의 이용 권한을 자동으로 확정하지 않는다.

## 2. 초기 실행 기반부터 Build 12까지

초기 1–4의 정확한 빌드 번호별 배포 매핑은 현재 공개 커밋만으로 확정할 수 없다. 아래는 확인 가능한 초기 단계와 최초로 명시된 빌드 번호의 연대기이며, 임의로 초기 번호를 부여하지 않는다.

| 시기 | 공개 근거 | 변경·관찰 |
| --- | --- | --- |
| 초기 feasibility | [fc70fc0df2](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/fc70fc0df240b5b0b0f41241a2dfa450cada3283), [e424c5d956](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/e424c5d95667b86def71a79b8fae12935b7c750e) | 실제 iOS SDK의 Metal 선언 부족 문제를 Xcode 26.3 선택으로 해결. 공개 컴파일 [성공 #40976604972](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/40976604972). |
| CPU runtime | [9786359629](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/9786359629cf04c25498f2ceafd5fa8bdd5d7343), [673b666880](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/673b6668806725288b6f6fa1f04ad8a912b0fbe3) | CPU 링크 및 게임 없는 진단 harness; 합성 연산 인터프리터 실행 [성공 #40978238814](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/40978238814). 실제 게임 FPS를 뜻하지 않음. |
| Native Metal 첫 패키지 | [29545d68ae](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/29545d68ae07feaad97496e26c0f000585792f4e), [c66834bd03](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/c66834bd03b4c459c1b5b9ae71f0607738c05da1), [d1345aa3af](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/d1345aa3af811659a02c02bce9b0e15fc62e2d2b) | 실제 Metal GPU/runtime 통합, unsigned 공개 런타임 패키징 [성공 #40979870364](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/40979870364). Bash 및 의존 라이브러리 링크 수정 포함. |
| Native display | [6c861aea4a](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/6c861aea4a20fa98f7ac2dac64392b5dda6adcb1), [15ad58d896](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/15ad58d896b099aded24e0155880b8a8fb5930bb), [542ee07d14](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/542ee07d14355118a22c5363c47e2e0d20ea7bd0) | Retina landscape 픽셀·aspect 자동 설정, 사용자 설정 보존, 시스템 바 숨김. 고정 540p 패치 중단. zlib 링크 보완 및 [성공 #41284868696](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41284868696). |
| 초기 로더 안정성 | [04922488cf](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/04922488cfb3dfe730ac334e69ea658eb9901a4e), [c58ef93e9f](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/c58ef93e9feac8f990fdf91b8994885a9095e2ff) | 표준 로더와 Mach-O guard segment 호환성 보완; 파일 구조 검증. |
| 5 | [b9df40eed3](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/b9df40eed3b8e284420929c282debe284a0c2d21) | 초기 진단 마커로 pre-main 중단 추적. |
| 6 | [11c786c6d0](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/11c786c6d0ff578bb76e95bc0d739249bc1153aa) | constructor 시작/끝 기록으로 초기화 병목 식별. |
| 7 | [47cd418ade](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/47cd418aded78bc90e6c81992eebf94f1baa95f9) | GPU writable path를 static initializer보다 먼저 준비해 초기 중단 개선. 사용자 로그에서 SDL/Metal/오디오 초기화 진입 확인. |
| 8 | [85cefbc848](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/85cefbc848629ff231967b3a32d26a3bd8de6133) | 시작 전 연결 및 hotplug 패드 인식, 인터프리터 오류의 진단 정보 개선. |
| 9 | [f11accf7b9](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/f11accf7b9f45cc37b8d18475f27c0d2651a33fe) | GPU heap 초기화 문제 관측; 단순 진단 단계. |
| 10 | [a70b9304b6](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/a70b9304b61f6a019255f2dd2260259778ecda67) | 고해상도에서 과도한 heap 요구량을 줄이고 display profile 유지. 이전 heap 초기화 오류를 통과했으나 회색 화면 남음. |
| 11 | [22efc1e13e](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/22efc1e13ed4cdd73084bf2b9a29fe85c6cecc4e) | 제한된 시간 동안 스레드 진행 상태 관측. 사용자 보고로 장시간 대기 후 게임 시작·느린 실행 확인; 교착으로 단정하지 않음. |
| 12 | [b2428e78d7](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/b2428e78d74d2db57a53b00d1acc9e6b65e6d6e1), [0281d6b896](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/0281d6b896ca956a769f9b6637d60b8f0c3e63d3), [8c717495e7](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/8c717495e77fbd5ba39fe4808137c0ebe2fc4ba5) | 터치 geometry 초기화 및 설정 화면 조작, 한국어 UI 폰트와 읽기 쉬운 배율, 주기적 진단 제거. 게임 실행 성능은 별도 평가. |

## 3. Build 13–22: 실행 성능, 메모리·햅틱·오디오 및 Metal 패스

| Build | 공개 근거 | 주요 최적화 / 검증 경계 |
| --- | --- | --- |
| 13 | [30cadabf18](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/30cadabf181117dd78dce05c3a12675ba3a5c132), [0b7377601e](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/0b7377601e96f68ff666bc07235a0d63fb4d884c), [성공 #41577577514](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41577577514) | 컨트롤러 Guide 설정 토글. 역사적으로 기존 개인 API4 AOT 사용으로 인터프리터 부담 감소를 시도했으며 실기 활성화 기록은 존재한다. 게임 코드/개인 AOT는 공개 산출물에 없음. 월드 진입 종료 보고는 원인 미확정. |
| 14 | [4da3f2bf22](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/4da3f2bf222f00a02b5341f4b705d0f0942f6477), [aeb263fe40](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/aeb263fe40487070ca4fa8a0bf071ba7d020cd03), [성공 #41618475369](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41618475369) | UIKit inactive 시 guest/audio 일시정지, Metal 제출 admission/lease 및 제한된 drain, 복귀 pacing 재설정. 기존 바이너리 archive 비활성화. SDK와 pause/resume fixture 성공; 실기 GPU 장애 원인 확정 아님. |
| 15 | [68c14e62da](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/68c14e62dafc92a24af446182040819153c153b0), [a706050882](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/a706050882cc263518e7513149a23031c87db6c8), [성공 #41627006284](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41627006284) | Build 14 로그에 Metal OOM이 확인됨. 2868×1320 출력 유지, 내부 1434×660 + MetalFX Performance로 해상도 의존 GPU 메모리 감소. 이는 내부 해상도 하향이며 동적 해상도는 아님. 한국어 Default 선택 관련 오류 수정. |
| 16 | [c129a5cbd5](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/c129a5cbd5f2ddbe421787bc99a8f454ec29952b), [성공 #41657669932](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41657669932) | 비긴급 텍스처 GC를 제출 사이에 분산(8ms 간격, 후보 스캔 2ms 예산), 임계 수집 유지, GC와 PSO 시간을 별도 집계. 한국어 Default는 후속 사용자 피드백에서 확인. |
| 17 | [4dd727687f](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/4dd727687f371f9d2831280178acf9d79fb24a34), [6d5a101554](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/6d5a101554059889fc38cf509e0dfe729abcf8b3), [199dd14f8d](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/199dd14f8dd1c3700b5cdaee92cf72a3259bf1b9), [성공 #41724719574](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41724719574) | 동일 PSO의 중복 동시 생성 병합; 개별 디바이스 로컬 아카이브 shard, 제한된 디스크/큐, utility writer와 quiet interval. 당시 로그상 개별 PSO 최대 약 262ms, GC 최대 약 1.82ms. cold miss 컴파일은 남음. |
| 18 | [6f9b5514d4](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/6f9b5514d470e356965233f38bf71ba90fc8565e), [성공 #41747245155](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41747245155) | 테셀레이션 patch-member layout 수정, 비용 기반 PSO 저장(8ms 이상), writer pacing, 게임 전 햅틱 준비, 5초 단위 frame/thermal/memory 관측. SPIR-V 및 정책 테스트 통과. 이후 사용자가 Hunter's Dream 화면 왜곡·첫 진동 hitch 개선을 확인했으나 잔여 stutter 존재. |
| 19 | [d0cba229ba](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/d0cba229babfc6f2074b08c098c9eb52018b9a03), [성공 #41766443014](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41766443014) | 플레이 중 신규 archive persistence 기본 off; 기존 읽기 유지. 오디오 reserve 2→4 guest buffer, 부분 refill 실제량 계산과 starvation 집계. 당시 20–26 FPS 구간 및 긴 background archive 작업 관찰; 그 작업 시간 전체가 프리즈라는 뜻은 아님. |
| 20 | [b3ddeed7a4](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/b3ddeed7a4c03f2e2073caada290529fa930ebd0), [abd5f63340](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/abd5f63340be9614cc9f68047f593baa3d22a734), [성공 #41771101274](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41771101274) | recording worker 1→2, 최대 준비 프레임 1→2로 겹침 증가, retained GPU ownership, scratch dependency barrier. 이후 실기에서 geometry 늘어짐 및 캡처 관련 멈춤 개선 보고. 잔여 저FPS/stutter 지속. |
| 21 | [255b162536](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/255b162536dee461ea0eaaa8f0a154574c078842), [b67823dfbf](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/b67823dfbfce86d747ad6a55fc36c19fe9e723ba), [성공 #41802162414](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/41802162414) | foreground 전역 mutex를 counted concurrent leases로 교체하고 독립 queue registry 잠금. Build 20 baseline 실패·신규 parallel-entry fixture 성공으로 직렬화 결함 입증. PS4 효과 기본을 1회만 저장하고 이후 설정 보존. 실제 FPS 이득은 별도 확인 필요. |
| 22 | [1086017f2e](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/1086017f2ef697ad7983e0d977e7f475c4580172), [9569162bbc](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/9569162bbcc32a1596e352bc6a5c8e39d8f7e368), [성공 #44266433945](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44266433945) | exact byte-range read tracking, attachment-aware barrier/pass 유지, invalid descriptor guard. 거짓 ring-buffer 충돌 및 불필요 attachment store/reload 완화. host GPU descriptor fixture 수정 후 실제 SDK/runtime CI 성공. 고정 display/quality 및 30 FPS 목표 유지. |

기존 상세 근거: [README.md](../README.md), [Build 20 performance audit](PERFORMANCE_AUDIT.md), [Build 22 backports and verification](build22.md).

## 4. Build 23–51: draw/PSO/메모리 및 프레임 대기 경로

아래 CI 결과는 조회 시점의 공개 `iOS Metal runtime build` 실행 결과다. 성공은 해당 공개 런타임의 compile/package 통과이며 개인 패키지 및 실제 기기 성능을 의미하지 않는다. 실기 개별 로그가 공개 이력에 없는 버전은 미확인으로 두고, 커밋 제목과 변경 파일에 근거해 최적화 목적을 기록한다.

| Build | 커밋 | 변경 요약 | 공개 CI |
| --- | --- | --- | --- |
| 23 | [06bfdf6e90](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/06bfdf6e9077f95e5e7a4b33cccdf9bc36acc8c6) | 버퍼 복사 기록 비용 및 Metal 인코더 전환을 감소. 복사 의존성 유지. | [취소됨 #44424864654](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44424864654) |
| 24 | [393292c4ec](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/393292c4ec4910bde38d08f2607e43160c1c3148) | 복사 최적화를 통합하고 단일 영역 fast path 추가. 복수 영역의 실제 충돌은 보존하며 지나치게 긴 복사 목록은 blit 경로 유지. | [성공 #44425999804](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44425999804) |
| 25 | [9645b1ad86](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/9645b1ad8684adc1d11e4f3b3981b46c0b1b598f) | 테셀레이션 단계의 반복 상태 할당 및 GPU 큐의 반복 등록 제거. | [성공 #44431101407](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44431101407) |
| 26 | [fc91135dfc](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/fc91135dfc7ba7257622216a38dac256fcffb599) | vertex stream 바인딩과 주소 기반 리소스 목록 재사용; 제출 일부를 샘플링해 GPU 완료 시간 관측. 리소스 의존성은 보존. | [성공 #44434832150](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44434832150) |
| 27 | [5380034012](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/538003401240978c1492f5f77e862d40e5476914) | 30 FPS 표시 주기는 유지하면서 제한된 활성 시간 기반 시뮬레이션 진행을 시도. 실제 렌더 FPS 향상과 구분해야 하며 원래 게임 속도 및 복귀 안정성 검증 필요. | [성공 #44441393404](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44441393404) |
| 28 | [51c5860d66](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/51c5860d66c998024d18fb8668895a01106642b8) | 활성화 시 패드 햅틱 미리 준비, 게임 진동의 별도 큐 처리, 오디오 버퍼 선준비. 첫 진동·오디오 초기화가 프레임을 막는 현상 완화 목적. | [성공 #44461190685](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44461190685) |
| 29 | [2c8461180e](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/2c8461180ef9d9e113c10a653ea9a32cd0135ce2) | 쓰기 없는 cold-cache 불필요한 probe, 중복 SPIR-V 데이터 복사, draw별 depth-state 조회 감소. 캐시 히트가 없어도 CPU 경로 비용을 낮추는 작업. | [성공 #44463168350](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44463168350) |
| 30 | [2d71ccfbb2](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/2d71ccfbb2c806cc2893869e7552376535452e6e) | 같은 viewport 변환 및 clip된 scissor 재사용. 화면비·렌더 크기를 바꾸지 않고 draw별 계산을 감소. | [성공 #44467248685](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44467248685) |
| 31 | [0011824e95](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/0011824e956947af556caafa28ec1c5d49d5a16f) | 지연 draw의 바인딩 스냅샷 압축 및 사용하지 않는 셰이더 크기 정보 생략. 실제 사용 리소스와 수명은 유지. | [성공 #44500444479](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/44500444479) |
| 32 | [9b2206b2fb](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/9b2206b2fbfdb2a953317aac6e83343be479d951) | slice view가 없는 경우 관련 진단용 잠금을 건너뛰는 fast path. | [성공 #45326717809](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45326717809) |
| 33 | [d7ec5bb336](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/d7ec5bb336398d13a29a7d37674067ec23306707) | upstream runtime d97fc67 및 분리된 bbcpu에 맞춰 공개 소스 기반 이동. 기존 iOS 패치와 로깅·라이프사이클 경로를 재정렬. | [성공 #45329226053](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45329226053) |
| 34 | [c33a044f3a](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/c33a044f3a030b5a40d97c05787061645d6b16a5) | 테셀레이션·geometry 경로에서 동일한 Metal kernel state 공유. 중복 파이프라인 생성 예방. | [성공 #45375158297](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45375158297) |
| 35 | [8e2ca72fbf](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/8e2ca72fbfe2f35469598e83afbae644d6c3a947) | 수요에 따라 매핑하는 16 MiB 단위 Metal pool 실험과 긴 presentation 단계별 타이밍 추가. 이 메모리 실험은 Build 36에서 원복. | [성공 #45406025199](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45406025199) |
| 36 | [76554577b4](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/76554577b4427ebe09ee5f16132b9ce55bd175f7) | Metal pool 연속 배치 원복. 사전검사 통과 시 초기 진단 화면을 거치지 않고 직접 시작. | [성공 #45515102494](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45515102494) |
| 37 | [dab3a2a1d8](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/dab3a2a1d859729850d8f4f8f288c58de482333a) | 고비용 PSO만 선별 저장하도록 캐시 쓰기 재활성화 및 최근 사용 텍스처의 조기 퇴출 완화. 후속 Build 45에서 플레이 중 PSO 저장은 다시 비활성화. | [성공 #45517589543](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45517589543) |
| 38 | [d900856c6c](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/d900856c6c7f52a5c57cd8c72d89746e26b21e1a) | 런타임이 발견한 컨트롤러의 햅틱 초기화를 큐에 넣어 동기 호출 부담 완화. | [성공 #45539322282](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45539322282) |
| 39 | [47427713bd](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/47427713bd7ac23a5b5250bd13424074d043fc1b) | 런타임 시작 전 패드 발견 및 성공한 motor preparation 결과 재사용. 햅틱 warmup 중복 방지 테스트 추가. | [성공 #45541343453](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45541343453) |
| 40 | [a60d4e5e85](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/a60d4e5e857864529a12b04cef987539f21d51da) | UIKit 메모리 경고를 텍스처 수집과 Metal cache admission에 반영. 메모리 압박 시 비필수 캐시 작업 억제. | [성공 #45553604891](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45553604891) |
| 41 | [dd759cf8e9](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/dd759cf8e909cc6dcb55098219b9bea738746ecc) | 유휴 텍스처를 더 일찍 회수하고 프로세스 메모리 경고를 OS 보고와 구분해 기록. 기본 압박 시 유휴 기준 5초로 설정한 역사적 변경. | [성공 #45593973134](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45593973134) |
| 42 | [1249dd95db](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/1249dd95db92f83cd45934f15adf3bc1dde6cb64) | 프레임 간격 옆에 완료 GPU workload를 기록. 단순 FPS와 GPU 실행시간을 분리해 병목 분석. | [성공 #45805779233](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45805779233) |
| 43 | [55452ec375](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/55452ec375adb8cdfab6c8457113d2a44f9b539c) | 비긴급 Metal 메모리 조회를 합치고 불완전한 로그 줄을 버퍼링. 텍스처 수집의 비긴급 probe를 조절. | [성공 #45828126939](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45828126939) |
| 44 | [70680540fa](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/70680540fa4a211eb51bdaa6f7c9b9e1b0de44fc) | 기록 스레드별로 번갈아 나타나는 Metal 버퍼 조회 결과 캐싱. 반복 바인딩의 조회 비용 감소. | [성공 #45854229825](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/45854229825) |
| 45 | [72e5a5b2a1](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/72e5a5b2a1ce32ebec0b001627a61882cc17623f) | PSO archive live write 비활성화, 반복/교대 Metal image 조회 캐시, upstream Apple range tracking 수정이 포함된 런타임 재정렬. 앞선 변경: [224289e518](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/224289e518930255132e65d6ec5a8ba7ff5caf87). | [성공 #46000927432](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/46000927432); [선행 실행 취소 #46000644307](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/46000644307) |
| 46 | [0b01ba0743](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/0b01ba07437614e0b3bc38091e6ed41221c950a2) | 임계 압박 이하에서는 최근 사용 텍스처를 더 오래 보관(기록상 pressure idle 9초)하여 재업로드·퇴출 반복 완화. | [성공 #46029926424](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/46029926424) |
| 47 | [700faa5ae6](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/700faa5ae65970b4e764cd2a1abc298876c5284d) | 공유 native fast-path 통계 업데이트를 배치해 빈번한 동기화·통계 집계 부담 감소. | [성공 #46090249624](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/46090249624) |
| 48 | [f383c1f84d](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/f383c1f84d384b416b3700c8c09a20914fb15d8d) | upstream Metal specialization 최적화와 runtime 통계 경량화. 이 커밋의 공개 CI는 실패했으므로 독립 성공으로 기록하지 않음. 이후 [0806de76a1](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/0806de76a135f8f04e22bfa79ad6938bba516b1b)에서 네트워크 의존 테스트 회귀 이전 Metal 최적화 기준을 고정. | [실패 #47032115049](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47032115049) |
| 49 | [c7bbdea4f9](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/c7bbdea4f9f23defb2c0219f1d90c55f747a8849) | Metal shader specialization 및 pipeline cache 경합 감소. 첫 CI 실패 후 [a4ee03f490](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/a4ee03f490dba49e4c9ca277c78c8c9deedae24b)에서 셰이더 캐시 로컬 변수 shadowing 수정; 후속 CI 성공. | [실패 #47228016083](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47228016083); [수정 후 성공 #47228780599](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47228780599) |
| 50 | [4bd57b7cd8](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/4bd57b7cd8de412671e452f49c3760a025ea0268) | 프레임 보고와 foreground 신호 전달 오버헤드 절감, 기존 라이프사이클·PSO·프레임 단계 계측 경량화. | [성공 #47267803764](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47267803764) |
| 51 | [3baf156072](https://github.com/ajellia81-cmd/bloodborne-ios-public/commit/3baf156072a0b77ed938b97cd1041d441a0c1cac) | 모든 GPU 큐 drain marker를 먼저 제출한 뒤 단일 제한 시간으로 대기. 100ms 이상 scheduler wait에 대한 제한된 진단 보고로 장시간 정체 식별. | [성공 #47497021460](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/47497021460) |

## 5. Build 52: 마지막 미배포 Metal 후보

[변경 내역](https://github.com/ajellia81-cmd/bloodborne-ios-public/compare/3baf156072a0b77ed938b97cd1041d441a0c1cac...395df359f589b12b09f57cc2fd980173d5bbc548) 기준:

- `scripts/backports/kernel-flight-candidate.patch`: 다른 parent pipeline이 공유하는 동일 compute kernel의 동시 cold miss를 fingerprint별로 직렬화한 후 정확한 cache key 재조회. 무관한 kernel은 별도 처리.
- `scripts/backports/render-state-reuse-candidate.patch`: 동일 native render pipeline 상태의 정확한 descriptor key 재사용. shader 함수 정체성·attachment format/blending·vertex layout·sample 수 등의 상태를 key에 반영. 캐시는 512개 상한, shader 함수의 수명 보존, 일반 raster 경로에 제한. 실제 생성 횟수/시간과 exact-state reuse 횟수를 분리 집계. 서로 다른 상태를 임의로 병합해서는 안 된다.
- `scripts/patch-ios-formats-performance.py`: 후보 patch 적용.
- `.github/workflows/ios-metal.yml`: 별도 ref별 CI concurrency와 macOS 15 선택; Build 51 main은 macos-15-intel이었다. 양쪽 모두 Xcode 26.3 및 동일 upstream runtime pin `9f0596350518efefcfd236d71e7b938eb3b8886f`. 빌드 호스트 아키텍처와 iPhoneOS 타깃 아키텍처는 별개다.

검증: [Actions 50831294210](https://github.com/ajellia81-cmd/bloodborne-ios-public/actions/runs/50831294210)의 real GPU descriptor/display check, 실제 iOS Metal GPU library·runtime compile, game-free native unsigned IPA packaging, artifact upload가 성공했다. Build 52는 public runtime 단계까지 성공이며 **개인 본편 IPA는 만들지 않았고 실기 결과도 없다.** API4 정적 계약 검사 7/7에 대한 이전 작업 기록은 있으나 실제 개인 AOT 초기화·실행 호환성, 최종 비공개 패키징 경로 및 해당 이용 권한 확인은 남았다. 게임 코드/개인 AOT를 재생성·변경하는 것을 이 후보의 성능 수정에 포함하지 않는다.

## 6. 최적화 영역별 결론 및 회귀 관리

### GPU 파이프라인/셰이더
- 첫 방문 shader/PSO 비용이 수백 ms까지 보고되었으므로 cold cache 성능과 cache hit 성능은 분리 측정해야 한다. Build 17의 shard, Build 18의 저장 비용 필터/quiet window, Build 19의 live write off, Build 37의 선별 write 재실험, Build 45의 write off 재적용으로 변화했다. 이전 설정이 현재도 켜져 있다고 가정하지 않는다.
- Build 22의 실제 byte range 의존성, attachment-safe pass 유지, Build 23–32의 copy/encoder/binding/scissor/descriptor fast paths, Build 34·49·52의 상태 생성·재사용이 핵심 CPU/GPU 경합 개선이다. 실제 resource dependency나 수명 보장을 삭제하지 말 것. 빈 command buffer도 fence/timeline을 전달할 수 있다.
- 52의 state reuse는 더 적은 PSO 생성이 목적이며 새로운 시각 품질 설정·화면 크기·게임 로직 변경이 아니다. 실제 correctness 및 stutter 개선은 미검증.

### 메모리 안정성 및 텍스처
- Build 10은 render heap 과대 설정, Build 15는 확인된 GPU OOM에 대응했다. 내부 렌더 크기 1434×660 예시는 당시의 고정 MetalFX Performance 프로필이다. 실제 내부 크기는 GPU alignment 및 사용자 저장 preset에 따라 다를 수 있다.
- Build 16의 비긴급 GC 분산, Build 35→36의 분할 pool 실험·원복, Build 37/40/41/46의 퇴출·메모리 경고 정책은 headroom과 재업로드 churn 사이의 균형을 맞추기 위한 것이다. 모든 메모리 종료의 원인이 확정된 것은 아니다. 시스템 메모리 보고에서 다른 프로세스 종료가 보이더라도 대상 앱이 종료됐다는 직접 근거로 간주하지 않는다.
- 포그라운드 복귀와 알림이 시간상 일치한 종료 보고는 있었지만 알림 자체가 원인이라는 증거는 없다.

### CPU, 프레임 페이싱 및 라이프사이클
- Build 14의 pause/audio/Metal drain, Build 20의 두 worker 및 bounded frame-ahead, Build 21의 concurrent foreground leases, Build 47–51의 로깅/통계/신호 비용 감소. 렌더 프레임, 시뮬레이션 속도 및 표시 cadence는 별도 지표다.
- Build 51은 큐마다 대기 예산이 누적되는 문제를 줄이기 위한 shared deadline 및 scheduler 관측이다. 실기 정상 동작과 완전한 성능 개선을 동일시하지 않는다.
- 안정성 및 데이터 보존은 속도 개선보다 먼저 검증한다. suspend/resume, memory warning, thermal state, controller reconnect, 오디오 경로 복귀를 함께 관찰한다.

### 햅틱 및 오디오
- Build 18/28/38/39: controller motor preparation, 성공 결과 재사용, 게임 루프 밖 별도 큐 처리. 첫 진동 hitch는 한때 개선 확인됐지만 이후 재발 보고가 있었다. 완전 해결로 기록하지 않는다.
- Build 14/19/28: pause/clear/restart pacing, reserve 확대, 실제 enqueued count 및 사전 준비. 오디오 끊김은 GPU 지연과 독립적으로 나타날 수도 있으므로 queue gap/starvation을 구분한다.

### 화질, UI, 화면비
- 원래 요구: native landscape 2868×1320 출력, 3D 풀스크린과 2D HUD/메뉴/자막/영상 원본 비율, 패드 연결되지 않을 때 터치 조작, 기본 한국어 및 저장 보존. 단순 가로 stretch를 올바른 카메라 화면비로 간주하지 않는다.
- Build 21은 PS4 효과·LOD 기본값 및 저장된 사용자 선택을 보존했다. 검은 화면과 초기 안내 화면의 개선은 사용자 확인을 받았으나 모든 화면의 2D/3D 분리 정확성이 검증된 것은 아니다. 별도 Android 실험에서 중단된 3D camera/culling 수정은 이 런타임의 완료 사항이 아니다.
- 동적 해상도·프레임 생성 없이 최적화 효과를 먼저 판단한다. 30 FPS 달성이나 정상 시뮬레이션 속도를 공개 CI만으로 보장하지 않는다.

## 7. 종료 시점 검증 체크리스트

| 구분 | 종료 시점 |
| --- | --- |
| 마지막 정상 사용자 실기 실행 이력 | Build 51 |
| 마지막 공개 수정 후보 및 CI | Build 52, 공개 compile/package 성공 |
| cold-cache 30 FPS 유지 및 33.33ms 이내 frame-time | 달성 증거 없음 |
| first-rumble / audio / streaming stutter 완전 해결 | 미확인 |
| CPU/GPU 대기·프레임 시간 분포 | 계측 경로 추가 이력 존재; 동일 조건의 51→52 실기 비교 없음 |
| Build 52 개인 AOT 시작/실기 호환성, 최종 개인 IPA | 미검증 / 미생성 |
| 빌드 비용/공개 업로드 | 종료 문서 작성은 문서만 커밋, 새로운 빌드·게임 파일 업로드 없음 |

향후 별도 권한·환경에서 일반 런타임 성능을 재검증한다면 같은 장면/카메라/설정/thermal 조건에서 first traversal와 repeat traversal, CPU recording/scheduler wait, drawable acquisition, GPU 완료 구간, shader/PSO 생성·reuse, texture GC, 오디오 starvation, 햅틱 첫 요청과 lifecycle을 비교한다. p50/p95/p99/max frame-time 및 33.33ms 초과율을 FPS 평균과 함께 보며 GPU command duration의 병렬 겹침을 고려한다. 실제 게임 코드나 데이터의 취급 권한과 실기 접근을 전제하지 않는 일반적인 계측 기준이다.

## 8. 참고 자료 및 보존 정책

- [main commit history](https://github.com/ajellia81-cmd/bloodborne-ios-public/commits/main) 및 [Build 52 branch](https://github.com/ajellia81-cmd/bloodborne-ios-public/tree/mac-host-renderer-build52)
- [PERFORMANCE_AUDIT.md](PERFORMANCE_AUDIT.md), [build22.md](build22.md), [README.md](../README.md), [LICENSE](../LICENSE)
- 이 문서는 공개 런타임 기술 기록이며 개인 파일/비공개 전달 경로, 개인 hash, 계정 정보, 원본 로그 등을 싣지 않는다. 계측 수치의 출처는 위 공개 README 및 개발 기록으로 한정하며 확인되지 않은 성능 수치를 새로 만들지 않았다.
- 본 문서의 작성은 기존 코드, 빌드 51/52 소스 ref, 사용자 산출물을 변경하거나 삭제하지 않는다.
