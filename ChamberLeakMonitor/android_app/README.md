# Android 모의 앱

JDK 17, Gradle 8.11.1, AGP 8.10.1, Kotlin 2.1.21, SDK 36, minSdk 35.
프로젝트 루트의 .sdk가 Android SDK다. JAVA_HOME은 JDK 17로 설정한다. 이 저장소에서는 기존 BatteryWatch/android-app/.toolchain/java의 JDK를 읽기 전용으로 사용했다.
```powershell
$env:ANDROID_HOME="$pwd\.sdk"
$env:GRADLE_USER_HOME="$pwd\.gradle-home"
Set-Location android_app
.\gradlew.bat --no-watch-fs testMockDebugUnitTest assembleMockDebug
```
모의 센서와 경보 확인, 전력 결측과 10초 노화, 수동 요청 및 사유 입력만 지원한다. 네트워크 권한 없음. 실제 로그인, 라이브 제어, FCM, 영상, 기기 및 에뮬레이터 시험은 미완료. Android 단위 시험 소스가 없으면 testMockDebugUnitTest는 NO-SOURCE로 처리된다.

2026-12-30 Gradle 8.11.1 testMockDebugUnitTest 및 assembleMockDebug 성공. PolicyTest 2건 통과. app/build/outputs/apk/mock/debug/app-mock-debug.apk 생성. 실기기 설치는 NOT_RUN.
