# 챔버 누수 감시 및 배수펌프 원격제어 시스템
## NUCLEO-F401RE 기반 통합 개발 상세 사양서 (VS Code + Codex)

| 문서 항목 | 내용 |
|---|---|
| 프로젝트명 | Chamber Leak Monitor / Chamber Guard |
| 문서 버전 | Rev.2.2 |
| 작성일 | 2026-12-30 (KST) |
| 대상 | 챔버 1대, 배수펌프 1대, 누수센서 2채널, C320WS IP 카메라 1대 |
| SW 최초 릴리즈 목표 | v1.0.0 |
| 범위 | STM32 펌웨어, Windows 현장 관제, Ubuntu 20.04 LTS 공인 IP Relay 서버, Galaxy S25 이상 Android 관리 앱, 통합 검증 |
| 문서 성격 | 구현용 요구사항 및 설계 사양. 실물 검증 전이며 시험 결과를 의미하지 않음 |

## 개정 이력 및 설계 확정

| 버전 | 변경 내용 |
|---|---|
| Rev.1.0 | 누수 센서·USB 카메라·스마트 콘센트 후보군 기반 초기 상세 사양 |
| Rev.2.0 | SEN0454 2개, NUCLEO-F401RE, Tapo P110M, C320WS, ipTIME N604SR 확정. 기존 DC12V 2A 어댑터 재사용, IP 카메라 RTSP, LAN IP 계획/결선/시험 구체화 |
| Rev.2.1 | Windows 관제/제어·Ubuntu 20.04 Relay 환경 및 서비스 배포·Galaxy S25(Android 15 이상) 앱 구현 상세화. Android SDK 35/36, 실기기 및 원격망 시험 추가. |
| Rev.2.2 | Python 3.10 고정, P110M 실시간 전력 및 계측 품질 계약, 구성별 Codex 개발 프롬프트와 시험 추가 |

> 본 문서는 Rev.2.0~2.1의 하드웨어 결선, 통신 계약 및 안전 정책을 계승하는 독립적인 최신 구현 기준이다. 모델 선정은 확정이며, 실물 전기 정격·펌프 구동 적합성·실제 통신 호환성·설치 승인까지 검증되었다는 의미는 아니다. 영상은 기본 실시간 감시용으로, microSD 및 Tapo Care 가입은 필요하지 않다. 기존 사건 증거 저장 기능은 Windows/서버에서 선택적으로 활성화한다(기본 OFF).

## 확정 개발 범위 (Rev.2.2)

**목표: Windows가 현장 장치를 감시·제어하고, 공인 IP Ubuntu 20.04 Relay 서버가 외부 Galaxy 앱과 안전하게 상태/명령/영상/알람을 중계한다.** 기존 NUCLEO-F401RE 펌웨어도 함께 개발한다. 서버는 카메라 또는 P110M에 직접 접근하지 않으며 Windows가 현장 제어의 유일한 소프트웨어 실행 주체이다.

| 구성 | 개발 기준 | 결과물 |
|---|---|---|
| STM32 | HAL C / SEN0454 두 채널 / USB VCP | CubeMX 프로젝트, HEX/BIN |
| Windows | Windows 10/11 x64 / Python 3.10 / PySide6 | ChamberGuard.exe (onedir 설치 패키지), simulator |
| Relay Server | 기존 공인 IP Ubuntu 20.04 LTS / Python 3.10 독립 환경 / FastAPI / Mosquitto / PostgreSQL / Nginx / systemd | 서버 소스, 설치/환경설정/서비스 파일, 관리자 문서 |
| Android | Galaxy S25/S25+/Ultra 및 후속 호환 단말 / Android 15 이상(API 35) / Kotlin + Compose, target/compile 36 | 소스, Debug APK, 서명된 Release APK 빌드 절차 |
| 전송 | 현장 Windows→Relay outbound MQTT TLS 8883 및 HTTPS/WSS 443; Android↔Relay HTTPS/WSS 443; FCM | 상태 동기화, 영상 중계, 제어 결과, 긴급 알림 |

Android 최소 OS 기준은 API 35이며 모델명만으로 설치를 제한하지 않는다. 실제 S25 및 후속 기기 호환성은 실물 시험 결과로 확인. Ubuntu 서버 설치나 앱 빌드가 완료되었다는 의미가 아니며, Codex 구현 및 검증 지시 사항이다.

## 목차

1. [Codex 개발 지시 및 완료 조건](#1-codex-개발-지시-및-완료-조건)
2. [프로젝트 목표와 시스템 구성](#2-프로젝트-목표와-시스템-구성)
3. [하드웨어 구매 및 설치](#3-하드웨어-구매-및-설치)
4. [하드웨어 결선 및 핀맵](#4-하드웨어-결선-및-핀맵)
5. [STM32 펌웨어 상세 사양](#5-stm32-펌웨어-상세-사양)
6. [USB 시리얼 프로토콜](#6-usb-시리얼-프로토콜)
7. [Windows 프로그램 사양](#7-windows-프로그램-사양)
8. [Ubuntu 서버 사양](#8-ubuntu-서버-사양)
9. [MQTT 및 API 계약](#9-mqtt-및-api-계약)
10. [영상 서비스](#10-영상-서비스)
11. [Android 앱 사양](#11-android-앱-사양)
12. [알람 및 제어 상태 머신](#12-알람-및-제어-상태-머신)
13. [장애 대응 및 보안](#13-장애-대응-및-보안)
14. [Repository 및 개발 환경](#14-repository-및-개발-환경)
15. [시험성적서 기준 및 인수시험](#15-시험성적서-기준-및-인수시험)
16. [구현 순서 및 배포](#16-구현-순서-및-배포)
17. [실물 확인 항목 및 참고 자료](#17-실물-확인-항목-및-참고-자료)
18. [VS Code + Codex 단계별 개발 요청 프롬프트](#18-vs-code--codex-단계별-개발-요청-프롬프트)

## 1. Codex 개발 지시 및 완료 조건

본 파일이 프로젝트 구현 기준이다. VS Code에서 프로젝트 루트를 열고 Codex에 본 문서를 전달한다. 기존 파일이 있으면 먼저 구조와 Git 상태를 조사하고, 사용자가 작성한 코드와 설정을 보존한다. 새 프로젝트라면 14장 디렉터리 구조를 생성한다.

### 1.1 반드시 준수할 사항

- 요구사항 ID를 코드, 테스트, 문서에 연결한다. 구현 전 `docs/IMPLEMENTATION_PLAN.md`에 순서와 의존성 및 위험을 작성한다.
- NUCLEO-F401RE를 누수센서 수집 보드로 사용한다. Arduino 및 USB-RS485 모듈은 기본 BOM에 없다.
- C320WS와 P110M은 ipTIME N604SR의 2.4GHz LAN에 연결한다. Windows는 유선 LAN을 기본으로 하며 RTSP 영상과 P110M 로컬 제어를 담당한다. STM32는 영상이나 220V 전원 제어를 직접 담당하지 않는다.
- 실물 없이도 실행 가능한 Simulator/Mock을 먼저 만들고 실제 장비 어댑터를 교체 가능한 인터페이스로 구현한다.
- 실제 장비 ON/OFF 기능은 초기 기본값 **비활성화**. 펌프 정격·현장 승인·콘센트 로컬 API 호환성 검증 전에는 Mock 또는 무해한 시험 부하에서만 시험한다.
- 누수 감지 시 기본 동작은 **경보 및 영상 확인 요청**, 자동 펌프 OFF 금지. 배수펌프 정지는 침수 위험을 증가시킬 수 있으므로 사용자가 확인하고 별도로 판단한다.
- 감지 실패/통신 장애는 NORMAL로 표시하지 않는다. 값 미확인 상태는 UNKNOWN 또는 OFFLINE으로 표시한다.
- 위험한 명령의 재전송, 지연 실행, 자동 재기동을 방지한다. 인증·권한·실행 결과 재조회·사용자 이력을 모두 구현한다.
- API 키, 비밀번호, 토큰, 인증서 개인키, FCM 서비스 계정은 소스에 포함하지 않는다.
- 테스트하지 않은 결과를 PASS라고 기록하지 않는다. 실물 미검증 항목은 NOT_RUN 표시.
- 파일 변경 후 실제 build/test 명령을 실행하고 결과를 기록한다. 어느 단계에서 막히면 원인과 재현 절차를 기록하고 나머지 Mock 개발을 계속한다.

### 1.2 납품 산출물

| 구성 | 산출물 |
|---|---|
| MCU | CubeMX .ioc, C/H 소스, STM32CubeIDE 프로젝트, 빌드 방법, .hex/.bin (빌드 성공 시) |
| Windows | Python 소스, requirements lock, 설정 예시, 실행/빌드 스크립트, PyInstaller 배포 패키지 |
| Ubuntu | FastAPI 소스, DB migration, systemd 서비스 및 운영 설치 스크립트, Mosquitto/Nginx 설정 예시, 선택 개발용 Compose, 배포·백업·복구 절차 |
| Android | Kotlin/Compose 프로젝트, Gradle wrapper, API 35/36 설정, Debug APK, Release APK 서명 안내, Galaxy S25 시험 결과 |
| 공통 | protocol schema, 테스트 fixture, Mock, 로그 명세, README, 시험 항목 및 결과 |
| 버전 | 각 구성 v1.0.0 목표; 실제 build 가능한 상태에서 릴리즈 태그 부여 |

## 2. 프로젝트 목표와 시스템 구성

### 2.1 사용자 요구사항

| ID | 요구사항 | 우선 |
|---|---|---|
| SYS-01 | 챔버 후면 바닥의 독립된 두 지점에서 누수 검출 | P0 |
| SYS-02 | Windows에서 센서·카메라·콘센트 상태 실시간 표시 | P0 |
| SYS-03 | Ubuntu 공인 IP 서버를 통해 외부 Android 앱에서 감시 | P0 |
| SYS-04 | 누수 발생 시 스마트폰 사이렌 효과음·진동·붉은 긴급 경고 및 발생 지점 표시 | P0 |
| SYS-05 | 앱에서 C320WS 실시간 영상 열기; 증거 영상/이미지는 별도 저장 옵션 | P0 |
| SYS-06 | 사용자 확인 후 펌프 OFF/ON, 실제 출력 상태 확인 및 로그 | P0 |
| SYS-07 | 인터넷 장애 중 현장 누수 감시·로컬 경보·이벤트 저장 유지 | P0 |
| SYS-08 | 장비 장애 검출, 자동 재연결, 알람/제어 이력, 부팅 시 자동 실행 | P0 |
| SYS-09 | P110M 실측 순간 소비전력(W) 수집 및 Windows/Android 실시간 표시, 계측 품질·시각 | P0 |
| SYS-10 | 미확인 알람 재통보 및 추가 관리자 통보 | P1 |
| SYS-11 | 다중 챔버 확장, 저지연 WebRTC 영상 고도화 | P2 |
| SYS-12 | P110M이 실제 제공하는 일/월 누적 사용량(kWh), 전압(V), 전류(A), 최근 전력 추이(선택) | P1 |

P0: 최초 릴리즈 필수, P1: 후속 기능 포함 가능, P2: 확장.

### 2.2 전체 시스템 구성도

VS Code의 Mermaid 지원 Markdown Preview 또는 GitHub에서 아래 다이어그램을 렌더링할 수 있다. 원격 Android 앱은 현장 LAN에 직접 붙지 않고 Ubuntu 서버를 통해서만 접근한다.

```mermaid
flowchart TB
  subgraph SITE["현장 / 챔버 시험실"]
    direction TB
    S1["SEN0454 #1 / 트레이 외측"]
    S2["SEN0454 #2 / 배관 하부"]
    PS["DC 12V 2A / 기존 보유"]
    MCU["NUCLEO-F401RE / 3.3V GPIO"]
    WIN["Windows 10/11 / Python PySide6"]
    R["ipTIME N604SR / 192.168.50.1"]
    C["Tapo C320WS / 192.168.50.20"]
    P["Tapo P110M / 192.168.50.30"]
    PU["배수 펌프 / 명판 확인 후 연결"]
    PS -->|"DC 12V 병렬"| S1
    PS -->|"DC 12V 병렬"| S2
    S1 -->|"COM/NO · D2 PA10"| MCU
    S2 -->|"COM/NO · D3 PB3"| MCU
    MCU <-->|"ST-LINK USB VCP 115200"| WIN
    WIN <-->|"100Mbps LAN · 192.168.50.10"| R
    C -->|"2.4GHz Wi-Fi · RTSP 554"| R
    R <-->|"2.4GHz Wi-Fi · 로컬 제어/조회"| P
    P -->|"AC 220V 완제품 연결 · 승인 후"| PU
  end
  R <-->|"WAN / 회사 승인 인터넷"| NET(("Internet"))
  NET <-->|"MQTT TLS 8883 / HTTPS WSS 443"| U["Ubuntu 공인 IP 서버 / Nginx · FastAPI · MQTT · DB"]
  U -->|"FCM high priority"| F["Firebase Cloud Messaging"]
  F --> A["Android 관리자 앱 / Kotlin"]
  A <-->|"HTTPS WSS 443 / 상태·영상·제어"| U
```

텍스트 구성도(렌더러 없이도 확인 가능):

```text
SEN0454 #1 ─ COM/NO ─ D2(PA10) ┐
                               ├─ NUCLEO-F401RE ─ USB VCP ─ Windows PC
SEN0454 #2 ─ COM/NO ─ D3(PB3) ┘                              │ LAN
DC12V 2A ── 병렬 전원 ── 두 센서                 ┌─────────────┴─────────────┐
                                                │ ipTIME N604SR (2.4GHz)  │
C320WS (9V 별도) ── Wi-Fi / RTSP 554 ────────────┤ LAN                      │
P110M (AC220V) ─── Wi-Fi / 제어·상태 ────────────┤ LAN                      │
     └─ 펌프 AC 전원 (현장 승인 후)                └─────────────┬─────────────┘
                                                              │ WAN
                                                         회사 인터넷
                                                              │ TLS
                                                      Ubuntu 공인 IP 서버
                                                      ├── HTTPS/WSS ─ 앱
                                                      └── FCM ──── 긴급 알림
```

- Windows ↔ Ubuntu는 현장에서 outbound 접속(443/8883)만 필요하다. 현장 N604SR에 RTSP/ONVIF/콘센트 포트를 인터넷 공개하거나 DMZ를 설정하지 않는다.
- 센서는 Wi-Fi 장비가 아니다. USB로 연결된 NUCLEO가 접점을 수집하며 카메라 영상 및 콘센트 제어는 NUCLEO를 거치지 않는다.
- 노트북·센서·공유기·카메라 전원은 펌프 전원과 분리한다. 펌프 OFF에도 감시가 유지돼야 한다.
- N604SR은 2.4GHz 전용 공유기이며 WAN/LAN 100Mbps. 장비 수가 적은 본 설계에는 충분한 사양이나 금속 챔버 주변 신호 품질은 실측한다.
- USB는 내장 ST-LINK VCP(USB-UART 브리지)이며 MCU USB CDC를 새로 구현하지 않는다.
- 목표 카메라 1개·콘센트 1개·센서 2개, 다중 챔버는 P2.

### 2.3 목표 성능 (개발 목표, 보장치 아님)

| 지표 | 목표 |
|---|---|
| 센서 샘플링 | 50ms |
| 누수 확정 | 연속 WET 300ms |
| 정상 복귀 확정 | 연속 DRY 3초 |
| 현장 표시 | 감지 확정 후 1초 이내 |
| 원격 알림 | 정상 네트워크에서 센서 접촉→앱 표시 5초 이내 목표; FCM 지연/실패 허용 상황 기록 |
| UART 주기 상태 | 1초, 상태 변경 즉시 전송 |
| UART timeout | 5초 |
| MQTT heartbeat | 5초, 서버 OFFLINE 판정 20초 |
| 펌프 제어 결과 | 정상 연결에서 명령 요청 후 5초 목표, 10초 내 최종 상태 또는 UNKNOWN |
| C320WS RTSP 캡처 | stream1 실제 해상도/fps 자동 확인, PC 표시 목표 15fps(최대 2560×1440급); 필요 시 다운스케일 |
| MVP 원격 영상 | 640~1280px 폭, 3~5fps, 최신 프레임 표시 지연 1~3초 목표 |
| 장기 안정성 | 72시간 사전 시험, 4주 Aging 권장 |

## 3. 하드웨어 구매 및 설치

### 3.1 확정 장비 및 구매 목록

아래 5종 모델은 확정이다. 전원 어댑터 DC12V 2A 및 NUCLEO/PC/서버는 기존 보유 기준. 구매 가격은 이전 조회 참고이며 발주 시 재고·배송비·VAT를 확인한다.

| ID | 장비·정격 | 수량 | 상태/가격 참고 | 구매/공식 |
|---|---|---:|---|---|
| HW-01 | ST NUCLEO-F401RE (MB1136, STM32F401RE) | 1 | 보유 | [ST](https://www.st.com/en/evaluation-tools/nucleo-f401re.html) |
| HW-02 | DFRobot SEN0454, IP66, DC7~18V, 릴레이 COM/NO/NC | 2 | 29,000원/개 참고 | [원스톱](https://one-stop.co.kr/goods/view?no=21790), [디바이스마트](https://www.devicemart.co.kr/goods/view?no=14761098) |
| HW-03 | 정전압 DC12V 2A 어댑터 | 1 | 보유, 건전성 확인 | 기존 사용품 |
| HW-04 | ST-LINK USB 데이터 케이블(실물 커넥터 확인) | 1 | 보유/필요 시 구입 | 국내 전자부품몰 |
| HW-05 | 4.7kΩ 1/4W 저항, 단자대, 케이스, DC 암잭·케이블·글랜드 | 1식 | 예상 5,000~15,000원 | 국내 전자부품몰 |
| HW-06 | Tapo P110M 스마트 콘센트 | 1 | 확정, 펌프 사용 승인 조건부 | [Tapo 공식몰](https://kr.store.tapo.com/products/tapo-p110m1-pack) |
| HW-07 | Tapo C320WS IP 카메라, 기본 제공 9V 어댑터 | 1 | 62,900원 참고 | [Tapo 공식몰](https://kr.store.tapo.com/products/tapo-c320ws) |
| HW-08 | ipTIME N604SR (2.4GHz 802.11n, 4 LAN + WAN 100Mbps) | 1 | 23,900원 참고, 배송 별도 | [컴퓨존](https://www.compuzone.co.kr/product/product_detail.htm?ProductNo=1339547) |
| HW-09 | CAT.5e/6 LAN 케이블, 거치대 및 보호용 부속 | 1식 | 현장 길이/환경에 맞춰 구매 | 국내 전자부품몰 |
| HW-10 | 현장 독립 경보기 및 UPS(권장 보완) | 1식 | 별도 검토 | 현장 담당자 선정 |

센서 2개 58,000원 + 공유기 23,900원 + 카메라 62,900원 = 144,800원(콘센트·배선·부속·배송 제외). 센서 연결만 기준으로 기존 전원·보드 재사용 시 63,000~73,000원(센서 단가와 부속에 따라 차이). 이전 5~6만원 목표는 센서 판매처 및 부속 비용에 따라 초과할 수 있다. P110M 가격은 발주 시 확인.

### 3.1.1 모델별 기술 사양과 확인 사항

| 장비 | 확인된 주요 사양 | 설치/검증 조건 |
|---|---|---|
| SEN0454 | 7~18V DC, 30mA 미만/개, 응답 50ms 미만, -10~60℃, IP66, 직경 47×높이 30mm | 두 센서 합산 60mA 미만(정상 사양), 실제 배출수 전도도, 접점 최소 부하 및 무전압 확인 |
| NUCLEO | STM32F401RE, GPIO 3.3V, ST-LINK VCP | 기존 보드의 연결 이슈 우선 해결, PA10/PB3 입력, PA2/PA3 UART |
| P110M | 2.4GHz Wi-Fi, 전력 측정, 국내 비교 페이지 16A/3680W 저항부하 및 1/6 HP 모터 표기 | 정격은 국내 실제 HW revision/명판과 제조사 답변 우선; 모터 적합성·기동전류·복전·local API 실검증 |
| C320WS | 최대 2560×1440급, RTSP/ONVIF, 2.4GHz 또는 RJ45 100Mbps, IP66, 공식 사양 9V 0.6A | 동봉 전원 사용; HW revision별 해상도/fps/동시 접속 및 실제 스트림 확인, microSD 미사용 |
| N604SR | 2.4GHz 802.11b/g/n, 최대 링크 300Mbps, 5dBi×2, LAN 4포트 100Mbps, RAM64MB | 기본 20MHz, WAN/LAN IP 분리, DHCP 예약, 금속 챔버 외부 설치, 펌웨어 업데이트 |

**P110M 모델은 확정되었으나 실제 펌프 연결은 승인 전 금지.** 스마트 플러그의 저항부하 정격 16A/3680W를 펌프 모터 정격으로 해석하지 않는다. 국내 사양의 1/6 HP 모터 제한 및 제조사 확인, 실제 펌프 명판·기동전류 검증을 모두 충족해야 한다. 미충족 시 실물 펌프 제어는 NOT_RUN, 모의 또는 허용된 시험부하까지 진행. 전기 담당자가 승인한 모터용 제어장치로 변경하는 것은 별도 변경 승인 후 PowerAdapter 구조를 재사용한다.

### 3.2 설치 배치

첨부 사진의 노란색 배수 트레이·챔버 후면을 기준으로 한다(아래는 설치 개념도이며 실제 치수·경사 확인 필요).

```text
       챔버 후면 벽
┌───────────────────────────────────┐
│   배수호스/연결부         [C320WS] │  ← 위쪽 건조한 위치에서 아래를 촬영
│          ▼                 ↙      │
│  [S2] ●       ┌─────────────┐    │
│  배관 쪽      │ 노란색 트레이 │    │
│  낮은 바닥    │  배수 펌프   │    │
│               └─────────────┘    │
│                ● [S1] 전면 바닥   │
└───────────────────────────────────┘
    물이 고이는 최저점 확인 후 센서 위치 확정

벽면 건조한 위치: 보호함 + NUCLEO + DC12V 분기 단자
별도 건조한 위치: AC IoT 콘센트 및 노트북
```

- S1은 트레이 외측 전면의 물 유입 예상 최저점, S2는 챔버 뒤 배관/호스 연결부 하단. 바닥 경사와 배수구 방향을 확인한다.
- SEN0454의 두 전극이 바닥의 물을 검출할 높이로 설치한다. IP66은 장기 침수 정격이 아니다. 접속부, 12V 어댑터, USB 보드, 공유기는 물이 튀지 않는 높은 위치의 보호함에 설치한다.
- C320WS 화면에서 트레이, 펌프, S1/S2가 모두 보이도록 고정. 필요 시 조명 및 방적 보호 적용.
- 실제 배출수(수돗물/정제수/첨가제 등)로 최소 검출 수량 및 20회 반복 시험. 저전도도 물에서는 전극 감지 실패 가능. 누수 위치에 맞는 감지 전극 높이 설정.
- 배선은 AC 전원선과 저전압 신호선을 분리하고 케이블 스트레인 릴리프와 라벨 적용.

## 4. 하드웨어 결선 및 핀맵

### 4.1 SEN0454 2채널 실제 결선도

**전원과 신호는 분리.** 기존 12V 2A 정전압 어댑터의 저전압 출력만 사용한다. 2A는 최대 공급 가능 전류이며 센서에 강제로 흐르지 않는다. 전원은 병렬 분기한다. NUCLEO는 PC USB로 별도 공급한다.

```text
[기존 DC12V 2A 어댑터]              SEN0454 #1           SEN0454 #2
     +12V ──[분기단자 +]───────────── RED (+) ──────────── RED (+)
       0V ──[분기단자 -]──────────── BLACK (-) ────────── BLACK (-)

[NUCLEO-F401RE 신호 영역: 3.3V ONLY]

 CN6 pin4 3V3 ──┬── [R1 4.7kΩ] ──●──────── CN9 pin3 D2 / PA10
               │                 └──────── S1 NO(실측 확인)
               └── [R2 4.7kΩ] ──●──────── CN9 pin4 D3 / PB3
                                 └──────── S2 NO(실측 확인)
 CN6 pin6 GND ──┬────────────────────────── S1 COM(실측 확인)
               └────────────────────────── S2 COM(실측 확인)
 S1 NC, S2 NC ── 각각 미연결, 끝단 개별 절연

 센서 전원 0V와 NUCLEO GND는 별도 유지 (무전압 절연 접점 확인 조건).
 NUCLEO ST-LINK USB ── 데이터 케이블 ── Windows USB
```

```mermaid
flowchart LR
  A["DC12V / 2A"] -->|"+12V RED / 0V BLACK"| S1["SEN0454 #1"]
  A -->|"+12V RED / 0V BLACK"| S2["SEN0454 #2"]
  V["NUCLEO CN6-4 / 3V3"] --> R1["R1 4.7kΩ"]
  V --> R2["R2 4.7kΩ"]
  R1 --- N1(("S1 신호"))
  R2 --- N2(("S2 신호"))
  S1 ---|"NO 확인 후"| N1
  S2 ---|"NO 확인 후"| N2
  N1 --- D2["CN9-3 / D2 PA10"]
  N2 --- D3["CN9-4 / D3 PB3"]
  S1 ---|"COM 확인 후"| G["CN6-6 / GND"]
  S2 ---|"COM 확인 후"| G
```

| 센서 전선 | 제조사 사이트 표기 | S1 연결 | S2 연결 |
|---|---|---|---|
| RED | 전원 + | +12V 분기 단자 | +12V 분기 단자 |
| BLACK | 전원 - | 0V 분기 단자 | 0V 분기 단자 |
| BLUE | COM | 확인 후 CN6 GND | 확인 후 CN6 GND |
| GREEN | NO (자료 간 불일치) | 실제 NO 확인 후 D2 | 실제 NO 확인 후 D3 |
| YELLOW | NC (자료 간 불일치) | 실제 NC는 개별 절연 | 실제 NC는 개별 절연 |

**전선 색상만 믿고 연결 금지.** DFRobot 공식 페이지는 GREEN=NO/YELLOW=NC이나 Mouser 제품 개요 PDF는 반대이다. COM도 실물 확인하고, 제조사 또는 판매처의 해당 revision 결선 자료를 요청한다. 실제 접점이 12V와 절연된 무전압인지, 낮은 접점 전류(4.7kΩ에서 약 0.70mA)가 안정적으로 동작하는지 확인할 것. 불확실하면 직접 GPIO 결선하지 않고 검증된 절연 입력 인터페이스로 변경하거나 제조사 확인 후 진행한다.

| NUCLEO 커넥터 | MCU 핀 | 기능 | 연결 |
|---|---|---|---|
| CN9 pin 3 / D2 | PA10 | GPIO input | S1 NO, 외부 4.7kΩ 풀업 |
| CN9 pin 4 / D3 | PB3 | GPIO input | S2 NO, 외부 4.7kΩ 풀업 |
| CN6 pin 6/7 | GND | 신호 공통 | S1 COM/S2 COM |
| CN6 pin 4 / 3V3 | 3.3V | 풀업 전원 | R1/R2 각각 4.7kΩ |
| ST-LINK 내부 | PA2/PA3 | USART2 TX/RX | VCP, 외부 배선 없음 |
| LD2/D13 | PA5 | 내장 상태 LED | GPIO output |
| CN9 D4 | PB5 | 선택 부저 | 별도 저전압 드라이버, 직접 구동 금지 |

기본 MB1136 설정에서 USART2 PA2/PA3는 ST-LINK VCP에 연결되어 있으며 Arduino D0/D1에서 분리되었을 수 있다. SB13/SB14 ON, SB62/SB63 OFF는 UM1724 기본 구성 예시이므로 실물 revision 확인. PB3의 SWO trace는 비활성화, CubeMX SYS Debug=Serial Wire.

전원 준비: 케이블을 자르기보다 규격 맞는 DC 암잭 단자대를 권장. 절단이 필요하면 AC 플러그 제거 상태에서 **DC 출력 케이블만** 절단. 어댑터 외함 및 AC 입력선 손대지 않음. 두 출력선이 단락되지 않도록 절연된 단자에 고정하고 DC 전압/극성 확인 후 다시 전원 제거하여 결선. 12V 출력 극성과 규격/건전성 확인. 케이블 및 분기 보호는 현장 전기 담당자가 선정. AC 부품은 바닥에 놓지 않는다.

센서 결선 검사 순서:
1. MCU와 접점 미연결 상태에서 12V 출력·극성을 확인하고 전원 OFF 후 RED/BLACK 결선.
2. 전원 인가 후 접점 후보 간 DC 전압 확인; 제조사 자료로 전원 회로와 접점 절연을 확인한다. 전압이 나타나거나 종류 불확실하면 중단한다.
3. 무전압 접점으로 확인된 경우에만 멀티미터 도통 모드로 COM↔NO/NC 건조·젖음·센서 전원 OFF 조건을 기록한다. 젖었을 때 닫히는 접점이 본 설계의 NO이다.
4. 전원 OFF 후 R1/R2와 접점 배선; 센서 12V 전원을 GPIO/3V3/VIN에 연결하지 않는다. USB 전원 ON 후 3.3V 입력 레벨을 확인한다.
5. 각 채널 개별 물 접촉 및 제거 시험, 동시 감지 시험, 전원 OFF/단선 시험. 결과를 docs/HARDWARE_CHECKLIST.md에 기록.

### 4.2 감지 논리 및 검증

| 센서 상태 | NO 접점 | GPIO 원시값 | 해석 |
|---|---|---|---|
| DRY | Open | 1 | 정상 |
| WET | Closed | 0 | 누수 |
| 센서 전원 OFF/배선 단선 | Open 가능 | 1 가능 | 단순 NO 방식에서는 정상과 구분 불가 |

- 외부 4.7kΩ 풀업을 기본으로 하고 내부 Pull-up은 보조 설정으로 허용한다. 저전류 접점 안정성은 실물 확인이 필요하다. 신호 케이블이 길거나 노이즈 심하면 보호/절연 입력 회로 설계 재검토.
- 배선 전 테스터로 릴레이 COM-NO/NC 도통 및 무전압 여부를 확인한다. 건조/젖음/센서 전원 OFF 3가지 조건에서 측정한다. 센서 제조사 매뉴얼과 실물 라벨 확인; 제품마다 배선 색이 다르다.
- 무전압 접점이 아닌 12V 출력 제품에는 위 결선을 사용하지 말고 정격에 맞는 절연 입력 회로를 적용한다.
- NUCLEO USB와 별도 센서 전원은 무전압 접점 경로로 분리한다. 센서 0V와 NUCLEO GND를 불필요하게 직결하지 않는다.
- 기본 NO 2선으로 단선·센서 자체 전원 장애를 감지할 수 없다. 이를 UI/문서에 명시한다. 정식 운영은 종단저항 감시 회로 또는 단선 감지 산업용 센서로 전환하거나 별도 전원감시/정기 수동 검증을 적용해야 한다.
- 부저는 GPIO 직접 부하 구동 금지. 저전압 부저 정격에 맞춘 NPN/MOSFET 드라이버 및 필요 시 플라이백 보호를 사용한다. 초기 필수 경보는 보드 LED 및 Windows 사이렌, 장기 무인 운영 시 독립 현장 경보를 실제로 설치·검증한다.

### 4.3 전체 전원 결선도 (완제품 연결 기준)

```text
[AC 220V / 접지 및 누전·과전류 보호 확인]
  ├── 일반 상시 콘센트 ─ 노트북 충전 어댑터 ─ Windows
  │                       └─ USB 5V ─ NUCLEO ST-LINK
  ├── 일반 상시 콘센트 ─ 기존 DC12V 2A ─ SEN0454 #1/#2 병렬
  ├── 일반 상시 콘센트 ─ N604SR 동봉 어댑터 ─ 공유기
  ├── 일반 상시 콘센트 ─ C320WS 동봉 9V 어댑터 ─ IP 카메라
  └── 별도 제어 대상 콘센트 ─ P110M ─ 배수펌프 완제품 플러그
                                      (실물 모터 적합성 승인 후만)

[데이터]
 노트북 USB ── NUCLEO
 노트북 LAN ── N604SR LAN 1
 N604SR WAN ── 회사 인터넷 LAN (IT 승인)
 N604SR 2.4GHz ── C320WS (또는 LAN 2)
 N604SR 2.4GHz ── P110M
```

펌프를 끄더라도 센서, 보드, 카메라, 공유기와 노트북의 전원은 유지된다. 모든 AC 연결은 완제품 플러그 수준만 설명하며 내부 AC 배선/개조 지시는 아님. 전기 담당자에게 접지, 누전 보호, 모터 부하, 건조 위치 및 정지 시 영향 확인. 펌프 OFF가 누수를 악화시킬 수 있으므로 원인별 현장 조치 절차를 정한다.

### 4.4 ipTIME N604SR 연결·설정

| 항목 | 예시/정책 |
|---|---|
| WAN | 회사 승인 유선 인터넷 / DHCP(또는 IT 지정) |
| 내부 IP | 192.168.50.1/24 (회사망 충돌 시 변경) |
| Windows | DHCP 예약 192.168.50.10 |
| C320WS | DHCP 예약 192.168.50.20 (Wi-Fi MAC 기준; 유선 전환 시 MAC 재예약) |
| P110M | DHCP 예약 192.168.50.30 |
| DHCP pool | 예: 192.168.50.100~199; 예약주소 허용 범위는 실제 공유기 설정 검증 후 필요 시 조정 |
| SSID | CHAMBER_IOT (예시) |
| 무선 | 2.4GHz, 20MHz, 채널 1/6/11 중 실측 최적 채널 |
| 암호 | WPA2-PSK AES, 고유 강력 비밀번호 |
| AP isolation | Windows↔장비 통신을 허용하는 전용 WLAN에서 OFF |
| 보안 | 관리자 고유 비밀번호, 최신 지원 FW 검토, WPS/UPnP/원격관리/DMZ/포트포워딩 OFF |
| 인터넷 외부 접근 | Windows outbound HTTPS/WSS 443, MQTT TLS 8883; 방화벽/FCM 별도 확인 |

설치 순서: (1) IT 승인과 WAN/LAN 대역 확인 (2) 노트북 LAN 연결 후 공유기 기본 주소를 확인하고 관리자 설정 (3) LAN IP 변경·재연결 (4) Tapo 앱 초기 설정 시 스마트폰을 같은 SSID에 연결 (5) P110M/C320WS DHCP 할당 확인 및 예약 (6) PC에서 각 장비 로컬 연결 시험 (7) Ubuntu 외부 연결 시험. P110M은 앱에서 초기 등록 및 펌웨어/인증 설정을 확인하고 그 후 PC에서 로컬 제어 검증. 공유기 관리 UI 명칭은 설치된 펌웨어에 따라 다를 수 있다.

PowerShell 진단 예시(실제 IP/호스트로 대체):

```powershell
ipconfig /all
Test-NetConnection 192.168.50.20 -Port 554
Test-NetConnection chamber.example.com -Port 443
Test-NetConnection chamber.example.com -Port 8883
```

ICMP 응답 여부만으로 카메라/콘센트의 서비스 상태를 판정하지 않는다. RTSP 실제 프레임 및 P110M 상태 조회를 검증. Wi-Fi 간섭이 크면 C320WS를 LAN 2에 유선 연결(전원은 별도 9V, 이 구성은 PoE가 아님). 회사망 직접 접속/개인 공유기 설치 가능 여부를 IT 담당자에게 확인한다. 임의 포트 개방 금지.

## 5. STM32 펌웨어 상세 사양

### 5.1 개발 환경 및 초기 설정

- VS Code + Codex: 소스 관리/편집/테스트. STM32CubeMX 또는 CubeIDE로 .ioc 생성, STM32CubeProgrammer로 다운로드. 컴파일은 STM32CubeIDE 또는 설치된 arm-none-eabi-gcc+CMake를 택일하고 정확한 버전/빌드 절차 기록.
- MCU STM32F401RETx / NUCLEO-F401RE, HAL C, SYS Serial Wire, USART2 asynchronous 115200 8N1 no flow control.
- 클럭: CubeMX 보드 기본 설정 또는 84MHz 검증 설정. IWDG 타이밍은 LSI 오차 고려. 실제 클럭/시리얼 데이터 검증.
- GPIO PA10/PB3 Input (외부 4.7kΩ; 내부 Pull-up 보조), PA5 output 초기 LOW. PB5 선택 부저 output 초기 OFF.
- USART2 TX는 interrupt/DMA 또는 짧은 timeout 큐 기반으로 구현. 통신 막힘이 감지 주기를 방해하면 안 됨.
- 생성 코드 변경은 USER CODE 영역 또는 별도 소스 사용.

### 5.2 태스크 및 요구사항

| ID | 기능 | 기준 |
|---|---|---|
| FW-01 | GPIO 초기화 | 부팅 후 초기 UNKNOWN, 정상/누수 샘플 확정 전 정상 선언 금지 |
| FW-02 | 샘플링 및 debounce | 50ms, WET 300ms/DRY 3초 연속 조건 |
| FW-03 | 즉시 전송 | 안정 상태 변동 즉시 EVENT, 1초마다 STATUS |
| FW-04 | 로컬 표시 | WET 시 LD2 빨리 점멸(250ms 토글), 정상 시 느리게(1초 토글); 선택 부저 동작 |
| FW-05 | Watchdog | 약 2초 목표, 정상 루프 진행 검증 후 refresh |
| FW-06 | 상태 슬롯 | 센서 각각 독립 상태, seq 증가, uptime_ms, firmware_version |
| FW-07 | 전원 복귀/리셋 | 센서 재판정, BOOT frame, MCU가 펌프를 제어하지 않음 |
| FW-08 | 오류/포화 처리 | 프레임 최대 512B, bounded queue, 상태 frame은 latest wins, 이벤트 유실 시 overflow 플래그 및 STATUS 재동기화 |

센서 상태는 UNKNOWN/DRY/WET. 샘플링 시점 기반 상태 전이를 구현하고 HAL_Delay로 장시간 블로킹하지 않는다. millis wrap-safe unsigned 차분 사용. 누수가 잠깐 검출되었다가 사라지면 재샘플링, WET 확정 이후 로컬 경보 유지 범위는 현재 WET 상태 기준(서버 알람 확인/해제 정책과 별개). 초기 부팅 시 WET이면 즉시 새로운 실제 누수 상태로 이벤트 생성.

### 5.3 구현 모듈

```text
firmware/
  Core/Inc/leak_sensor.h
  Core/Src/leak_sensor.c
  Core/Inc/serial_protocol.h
  Core/Src/serial_protocol.c
  Core/Src/alarm_indicator.c
  Core/Src/watchdog_service.c
  Core/Src/main.c
  tests/   # host-side C unit test 가능
```

개념 코드(완전한 HAL 프로젝트 아님):

```c
void monitor_tick(uint32_t now) {
    bool wet1 = HAL_GPIO_ReadPin(GPIOA, GPIO_PIN_10) == GPIO_PIN_RESET;
    bool wet2 = HAL_GPIO_ReadPin(GPIOB, GPIO_PIN_3) == GPIO_PIN_RESET;
    bool changed = sensor_update(&s1, wet1, now);
    changed |= sensor_update(&s2, wet2, now);
    if (changed) protocol_enqueue_event(now, &s1, &s2);
    if (elapsed(now, last_status, 1000)) {
        last_status = now;
        protocol_enqueue_status(now, &s1, &s2);
    }
    alarm_indicator_update(now, s1.state == WET || s2.state == WET);
}
```

## 6. USB 시리얼 프로토콜

### 6.1 물리/프레이밍

115200 bps, 8 data bits, no parity, 1 stop bit, flow control OFF. UART 프레임은 ASCII 호환 UTF-8 JSON, CRC-16/CCITT-FALSE, CRLF 종료.

```text
@<compact JSON>*<CRC4 uppercase hex>\r\n
```

- CRC 입력은 @ 다음부터 마지막 * 직전까지의 JSON 원본 바이트(UTF-8). CRC 다항식 0x1021, init 0xFFFF, refin=false, refout=false, xorout=0x0000. 검증 벡터 ASCII "123456789" → 0x29B1.
- JSON 한 줄, raw CR/LF 금지, 최대 wire frame 512 bytes(CRLF 포함). 수신기는 @로 재동기화, 끝의 * 기준 분리, CRC 확인 후 JSON 파싱. 예시의 CRC는 설명용 임의값을 넣지 말고 코드에서 생성.
- STATUS, EVENT, BOOT는 동일 schema. `seq` 32bit unsigned 순환 증가, `uptime_ms` uint32. PC 재접속, BOOT 또는 uptime reset 감지 시 새 serial_session UUID 부여(순환과 재시작을 구분).
- MCU 시간은 실제 날짜가 아닌 uptime. UTC 시간은 Windows가 수신 시 기록.
- 오류 프레임 무시, crc_error_count 증가. CRC 오류도 heartbeat로 인정하지 않는다. 정상 frame 5초 이상 없으면 COMM_LOST. 중복 seq는 동일 session 내 dedup. 값 복귀 시 STATUS로 최신 상태 동기화.

### 6.2 JSON payload 예시

```json
{"v":1,"type":"status","seq":1052,"uptime_ms":120000,"fw":"1.0.0","s1":{"raw":1,"state":"DRY"},"s2":{"raw":0,"state":"WET"},"overflow":false}
```

| 필드 | 타입 | 설명 |
|---|---|---|
| v | int | 프로토콜 버전 1 |
| type | enum | boot/status/event |
| seq | uint32 | 메시지 순번 |
| uptime_ms | uint32 | 부팅 이후 ms |
| fw | string | 펌웨어 버전 |
| s1/s2.raw | 0/1 | GPIO 원시값 |
| s1/s2.state | enum | UNKNOWN/DRY/WET |
| overflow | bool | 이벤트 큐 손실 가능 플래그 |

Windows는 seq 누락 또는 overflow 확인 시 COMM_DEGRADED 기록 후 최신 STATUS 기반 동기화. MCU는 상태를 주기 송신하므로 PC 명령 없이 복구한다. USB 초기 연결 시 리셋이 발생할 수 있어 BOOT/UNKNOWN 처리 후 정상 판정.

Python 프레임 생성 예시(테스트 fixture용):

```python
import binascii, json
def encode_frame(data: dict) -> bytes:
    payload = json.dumps(data, separators=(",", ":"), ensure_ascii=True).encode("utf-8")
    crc = binascii.crc_hqx(payload, 0xFFFF)
    frame = b"@" + payload + f"*{crc:04X}\r\n".encode("ascii")
    if len(frame) > 512:
        raise ValueError("frame too large")
    return frame
```

## 7. Windows 프로그램 사양

### 7.1 기본 환경

Python 3.10 x64 / PySide6 / pyserial / paho-mqtt / python-kasa / opencv-python / httpx / websockets / pydantic / SQLite / pytest / PyInstaller. FFmpeg는 별도 실행파일 및 라이선스 안내. Windows 10/11 x64. 실제 호환 버전 lock 파일 작성. 기존 MSVC/USB 드라이버 확인. 노트북에서 GUI가 닫혀도 감시가 지속되어야 한다. MVP는 단일 tray 프로세스(닫기=트레이, 종료=확인) + 작업 스케줄러로 시작하고, 로그인 전/로그오프 상태에서도 감시가 필요한 운영 배포는 독립 Windows Agent 서비스 + GUI 분리로 구현·검증한다. 로그인 전 감시를 검증하지 못하면 해당 제약을 명시하고 24시간 무인 합격 처리하지 않는다.

**Python 3.10 공통 제약:** Windows와 Relay 모두 3.10.x로 고정한다. 각 OS의 3.10 venv에서 설치·검증된 dependency lock을 사용하고 python --version, pip check, pytest 결과를 남긴다. Python 3.10은 2026-10-01 upstream 지원 종료 상태이므로, 공인 인터넷 운영은 조직 승인 보안 유지보수 런타임 및 라이브러리 보안 대응 경로가 확인된 경우에만 허용한다. 불가하면 외부망에 배포하지 말고 사용자에게 런타임 변경 승인을 요청한다. 시스템 Python 교체 금지. TaskGroup, tomllib, datetime.UTC 등 3.10에 없는 표준 API 사용 금지; 검증된 backport 또는 동등 기능 사용.

### 7.2 GUI 와이어프레임

```text
┌────────────────────── Chamber Leak Monitor v1.0.0 ──────────────────────┐
│ CHAMBER_01    ● MCU CONNECTED   ● SERVER ONLINE   ● CAMERA   ● PLUG    │
│ [대시보드] [실시간 영상] [알람 이력] [제어 이력] [설정] [진단/로그]       │
├─────────────────────┬────────────────────┬────────────────────────────┤
│ 센서 1: DRY 정상    │ 센서 2: WET 누수   │ 펌프 전원: ON               │
│ 배수 트레이 전면    │ 챔버 후면 배관     │ 전력: 45.2W (예시)          │
│ 마지막 RX 1s 전     │ 발생 10:30:15      │ 실제 운전: 추정/미확인     │
├──────────────────────────────────────────┬────────────────────────────┤
│ C320WS LIVE / RTSP / 실제 FPS            │ 긴급 알람                  │
│                                          │ [센서 2 누수 발생]         │
│       현장 영상 (트레이와 센서 포함)      │ [확인/음소거] [사진 저장]   │
│                                          │ [펌프 OFF] [펌프 ON]       │
│ [전체화면] [스냅샷] [클립]               │ 상태 확인/실행 결과         │
├──────────────────────────────────────────┴────────────────────────────┤
│ 이벤트 로그   [스크롤 일시정지] [재개] [필터] [폴더 열기] [CSV 저장]     │
│ 10:30:15 WARN SENSOR2_LEAK ...                                          │
│ 10:30:17 INFO SERVER_EVENT_ACK ...                                      │
└────────────────────────────────────────────────────────────────────────┘
```

화면의 전력 숫자는 설명용 예시이며 실제 값이 없으면 '--'. 정상 녹색, 누수 적색, 장애 황색/주황, OFFLINE/UNKNOWN 회색. 색상만으로 구분하지 않고 텍스트와 아이콘 병기. 빨강 점멸(1Hz 이하 권장, 정적 경고 전환 설정)과 사이렌 음소거 제공. 고정 최소 크기 1000×680, 화면 크기 변경 가능. 한글 기본, 식별자/진단 로그 영어 허용.

### 7.3 Worker 구조 및 요구사항

| ID | Worker/기능 | 구현 |
|---|---|---|
| WIN-01 | SerialWorker | COM 검색(VID/PID/장치 serial number 가능 시 저장), 선택/연결/자동 재접속(1,2,4,8,30s 상한), frame parser/CRC/timeout |
| WIN-02 | StateReducer | 단일 authoritative local state, thread-safe queue로 상태 업데이트; DB/alarm 전이 |
| WIN-03 | PowerWorker | python-kasa 비동기 실행(별도 event loop), 제조사 지원 API 검증, 상태·전력 2초 polling, timeout 및 계측 품질 독립 처리 |
| WIN-04 | CameraWorker | RTSP FFmpeg backend 또는 별도 FFmpeg subprocess, TCP 기본, 최신 프레임 큐 maxsize 1, 프레임 timeout/네트워크 장애 재연결 |
| WIN-05 | ClipWorker | 선택 설정 ON인 경우 프리롤/포스트롤 로컬 녹화 및 이벤트 스냅샷, 쓰기 실패 별도 알람 |
| WIN-06 | MqttWorker | TLS, QoS1, 연결 유지, outbox 업로드, 장치 heartbeat, cmd 수신 |
| WIN-07 | VideoTransportWorker | HTTPS/WSS 영상 유효 세션에서만 최신 프레임 전송, 느린 연결 시 드롭 |
| WIN-08 | DbWorker | SQLite WAL, outbox/events/commands 상태 영속화, 단일 쓰기 큐 |
| WIN-09 | UI | Qt signals/slots로 main thread 업데이트, sensor/영상/알람/제어 분리, UI 응답 유지 |
| WIN-10 | 설정/시작 | config 검증, single instance(QSharedMemory 또는 OS named mutex), tray, 자동시작/재연결 |
| WIN-11 | 로그 | RotatingFileHandler 5MiB×10 기본, 실시간 로그 표 최대 1000행, CSV export |
| WIN-12 | 시뮬레이터 | 키/토글로 WET, DRY, 통신 끊김, CRC 오류, 카메라 끊김, 콘센트 timeout/ACK 불일치/정전 재현 |

Worker끼리 직접 UI에 접근하지 않는다. 센서 Worker 및 MQTT 제어는 영상 프레임 처리와 별도 큐/스레드. 네트워크/디스크 I/O는 UI thread 금지. 이벤트 큐는 bounded이며 overflow 시 상태 동기화 및 오류 로그. 이미지 큐는 최신 프레임 우선, 이벤트/제어 이력은 outbox 우선. 종료 시 캡처/DB flush, 새 명령 접수 차단, 콘센트 상태를 임의 변경하지 않는다.

### 7.4 콘센트 연동

인터페이스(Python protocol):

```python
class PowerAdapter:
    async def connect(self) -> None: ...
    async def get_state(self) -> dict: ...
    async def set_output(self, desired: str) -> None: ...
    async def close(self) -> None: ...
```

구현: MockPowerAdapter / TapoPowerAdapter. 후속 모터용 장치도 이 인터페이스를 구현한다. 앱에서는 콘센트 출력 ON/OFF/UNKNOWN과 실측 전력 W를 구분한다. 전력으로 펌프 가동을 추정할 때는 RUNNING_ESTIMATED/IDLE_ESTIMATED/UNKNOWN 표시(수압·유량 또는 실제 회전 센서 미포함이므로 가동 확인 아님).

- Tapo P110M 실물 수령 후 실제 국내 버전 및 펌웨어에서 python-kasa 검색, 계정 인증, get/set, 에너지 모니터링, WAN 단절 시 로컬 제어 동작을 안전한 시험 부하에서 확인한다.
- LAN DHCP reservation 또는 고정 설정으로 IP 관리. 자격증명은 Windows Credential Manager 또는 OS 보안 저장소. 콘센트 제조사 앱과 동시에 제어하는 경우도 실제 상태 변경 로그.
- 제어 시 desired ON/OFF 명령 → 반환 OK만으로 성공 선언 금지 → 상태 갱신 후 readback 비교. 전력은 추가 참고.
- 출력 상태 불명확하면 결과 UNKNOWN; 자동 ON/재시도 금지. 같은 command_id의 중복은 재실행하지 않는다. 신규 수동 제어 전에 실제 상태를 재조회한다.
- 초기 설정 `real_power_enabled: false`, `allow_remote_on: false`. simulator에서는 모의 명령만 허용하고 상태/로그/화면에 SIMULATION을 명시한다. 안전 검증 후 현장 권한자가 각각 변경. 수동 OFF 역시 펌프 정지가 안전한 상황에서만.
- 콘센트가 저항성 부하용 사양인지 확인. 한국 제조사 비교 페이지는 P110M 16A/3680W 저항부하 및 1/6 HP Motor 표기. HP를 전기 입력 W와 동일시하지 말고 국내 실물 정격 및 제조사 확인 필요. 16A 표기만으로 판단 금지.
- 복전 시 콘센트 자체 동작 옵션을 실제로 시험하고 안전 정책에 맞게 설정한다. OFF 시 배수가 중단되는 특성이므로 공장 기본값이나 일반적인 fail-off를 무조건 적용하지 않는다. 복전 후 소프트웨어가 상태를 강제로 변경하지 않는다.

### 7.4.1 P110M 로컬 연동 사전 시험

Tapo 앱으로 P110M을 CHAMBER_IOT에 등록, 장치 IP/MAC/HW revision/FW version을 기록한다. Python 3.10 가상환경에서 python-kasa 지원 목록 및 사용 중인 버전의 CLI 도움말을 확인하고 로컬 discovery 또는 지정 IP 연결을 시험한다. 필요한 TP-Link 계정 인증 값은 OS 비밀 저장소로 입력. CLI 명령줄/로그에 실 계정 암호를 넣지 않는다. 라이브러리에서 실제 장비 인증·update/get_state·turn_on/turn_off·전력 feature 호출을 검증한 뒤 동작 버전을 lock한다. 비공식 라이브러리와 firmware 조합에 따라 실패할 수 있으므로 호환성 미검증 시 Mock 유지. Matter 지원은 제품 기능이나 이 프로젝트의 기본 제어 경로는 아니다. 별도 Matter controller 연동은 후속 대안으로 변경 승인 후 설계한다.

### 7.4.2 P110M 에너지 모니터링 상세 (SYS-09 P0 / SYS-12 P1)

- P110M → Windows PowerWorker → MQTT status → Ubuntu device_state → REST/WS → Android 홈 카드. Android 및 Ubuntu에서 P110M 직접 접속 금지. MCU UART에는 전력 필드를 추가하지 않는다.
- 제조사 P110M은 순간 소비전력과 에너지 모니터링을 제공한다. 로컬 API 필드·단위·갱신 주기는 실제 펌웨어 및 라이브러리에서 확인한다.
- 최신 python-kasa는 Python 3.10 미지원 버전이 존재한다. PyPI Requires-Python, 의존성, 지원 모델, 보안 상태를 확인해 3.10 호환 후보 선정 및 실제 HW/FW에서 에너지 읽기 검증 후 lock. API 이름은 선택 버전 문서/코드로 확인. 검증된 W 단위를 사용하고 mW 원시값이면 한 번만 1000으로 나눈다.
- 2초 주기 상태 갱신으로 출력/전력을 조회. 내부 계측 주기보다 빠른 새 데이터는 보장하지 않는다. 성공 시 PC 조회 성공 UTC 시각을 기록(기기 자체 측정시각은 아님). timeout, 미지원, 누락, NaN, 음수는 0W로 대체하지 않는다. 출력과 계측 품질 독립 판단.
- 전력값/품질 변화 시 status 게시, 늦어도 5초 주기로 전체 snapshot 전송. 누수 이벤트/제어 ACK는 별도 즉시 송신. 유효 조회 이후 10초 경과하면 STALE 및 현재 W=null; 실패 시 UNAVAILABLE, 미지원 UNSUPPORTED. 마지막 유효값은 별도 선택 필드로 유지. 실제 0.0 W는 그대로 표시. 서버 offline이면 현재값으로 사용 금지.
- Windows/앱 홈에 전원 상태, 실시간 소비전력 45.2 W(예시), 계측 품질, 마지막 확인 시각 표시. 미확인/미지원/오프라인에는 '-- W'와 이유, 마지막값은 과거 라벨. SIMULATION은 모의값 표시.
- 일/월 누적 에너지(kWh), 전압(V), 전류(A)는 실제 capability 확인 후 선택 표시. W와 kWh 혼용 금지. 일/월 기간·시간대 확인 후 표시, 불명확하면 숨김. 선택 최근 전력 추이는 실제 시각/유효 표본만 표시; 결측은 그래프 단절. 누적값을 순간 W 단순 합산으로 만들지 않는다. 장기 추이 저장은 별도 P1 승인 및 보존 정책.
- 전력만으로 실제 펌프 배수·회전 확인 불가. 전력 변화에 따른 자동 ON/OFF 금지. 제조사 자동화/전력 보호/복전 정책 변경은 현장 승인 필요.
- 실제 검증 시 Tapo 공식 앱, Windows/Android, 가능하면 기준 전력계 비교. 조회시각 차이·장치/라이브러리 버전·오차 기록. 정밀도는 제조사 사양과 실제 시험 기준으로 판단. P0 계측 실패 시 Mock 개발은 가능하지만 실물 합격/운영 완료로 처리하지 않는다.

### 7.5 설정 예시

```yaml
device_id: CHAMBER_01
mode: simulator                 # simulator | hardware
serial:
  port: auto
  baudrate: 115200
  read_timeout_ms: 200
  stale_timeout_s: 5
power:
  driver: mock                 # mock | tapo
  local_host: "192.168.50.30"  # P110M DHCP 예약 예시
  credential_ref: "chamber/p110m"
  real_power_enabled: false
  allow_remote_on: false
  poll_interval_s: 2
  meter_stale_timeout_s: 10
camera:
  driver: mock                  # mock | rtsp
  host: "192.168.50.20"
  port: 554
  stream: stream1
  fallback_stream: stream2
  credential_ref: "chamber/c320ws"
  transport: tcp
  connect_timeout_s: 5
  frame_timeout_s: 3
  preview_width: 1280
  preview_fps_limit: 15
  event_recording_enabled: false  # 실시간 감시 기본, 선택 기능
  remote_fps: 5
  pre_roll_s: 10
  post_roll_s: 60
server:
  api_base: "https://chamber.example.com"
  mqtt_host: "chamber.example.com"
  mqtt_port: 8883
  tls_verify: true
storage:
  local_dir: "%LOCALAPPDATA%/ChamberGuard"
  clip_retention_days: 7
  max_clip_storage_gib: 5
  log_max_bytes: 5242880
  log_backups: 10
alarm:
  reminder_interval_s: 60
  reminder_max: 5
```

실제 사용자 비밀번호, MQTT password, device credential, 콘센트 계정은 별도 비밀 저장소. example.com은 설정 예시. 설정 저장은 temp file + 원자적 rename; 유효성 검증 실패 시 기존 설정 유지. 비밀은 로그/UI export에서 마스킹.

### 7.6 Windows 현장 운영 GUI와 설정 상세

| 메뉴 | 조작/표시 | 제약 |
|---|---|---|
| Dashboard | S1/S2 독립상태·raw·마지막 프레임, 콘센트 ON/OFF/UNKNOWN, 실측 W/전압/전류(지원 feature만), MCU/Camera/Relay 연결 표시 | 장비 미연결은 회색 UNKNOWN, 알람 발생은 적색, 장비 통신 장애는 별도 주황 |
| Video | C320WS 최신 프레임, 실제 fps, 프레임 수신 시각, LIVE/STALE/OFFLINE, 전체화면 | 영상 끊김 시 마지막 화면을 LIVE로 표시 금지 |
| Control | 펌프 전원 ON/OFF, 확인 팝업, 제어사유, 권한·인터록·실행결과, 로컬 제어와 원격 제어 출처 구분 | 사용자 요청→readback 최종 확인 전 성공 표시 금지, 승인 전 mock |
| Alarm History | 발생 지점·발생/확인/복구/종료 시각, 확인자, 음소거 | 확인과 실제 복구는 구분 |
| Settings | COM 자동/수동 선택, 115200 기본, 카메라 IP/RTSP 스트림, 콘센트 IP, 서버 도메인/포트, 암호화 자격증명 입력, 연결시험, 선택 저장 설정 | 적용 전 검증, 실물 제어 활성화는 관리자 별도 권한 |
| Diagnostic | TX/RX 카운터, CRC, MCU uptime, RTSP fps, 지연, MQTT/HTTPS health, outbox 개수, 로그 회전·검색·CSV | 스크롤 정지/재개, 암호/토큰 마스킹 |
| Simulator | S1/S2 WET/DRY, MCU offline, RTSP 장애, WAN 장애, 콘센트 timeout/mismatch, 모의 알람 및 모의 명령 | 모의 상태는 별도 SIMULATION 배지 및 테스트 장치 ID; 운영 데이터와 혼합 금지 |

- 상태 갱신은 이벤트 주도 + 화면 100~250ms throttle, 상태 폴링 1초 이내, P110M 2초. 이미지 최신 프레임만 표출한다. UI thread blocking 금지.
- 펌프 입력 전원 공급 상태와 실제 모터 동작은 다르다. 전력으로만 회전/유량/배수 성공을 확정하지 않는다.
- 서버 연결은 PC에서 TCP 8883 outbound와 HTTPS/WSS 443 outbound. 장치별 등록 credential 및 MQTT ACL, 서버 API token 별도. WAN 장애 시 현장 제어는 승인 범위에서만 동작하고 이벤트를 저장; 원격 명령은 지연 재실행하지 않는다.
- Windows 로그인 자동 시작 및 실패 재시작 설치 스크립트와 제거 스크립트를 생성한다. 실제 서비스 계정 사용 시 Credential Manager/DPAPI 저장 범위 및 사용자 계정 격리 확인. 비밀 파일은 접근 권한 제한.
- 단일 EXE 이름 ChamberGuard.exe, 설치 결과는 기본 onedir(FFmpeg/Qt plugin 등 포함), Python 미설치 Windows에서 검증. 배포 ZIP에는 README, 라이선스, config.example.yaml, 버전, checksum 포함. 실물 및 모의 실행 방법 분리.
- 설치 스크립트는 사용자/IT 승인 없이 전원 정책 변경, 방화벽 변경, 드라이버 강제 설치, 기존 작업 스케줄러 삭제를 수행하지 않는다.

### 7.7 Windows → Ubuntu 연결 및 원격 명령 처리 계약

1. 서버 도메인·장치 ID 등록, TLS 인증서 검증, MQTT 연결 및 새 session_id 생성.
2. presence/heartbeat + 전체 status publish; 센서 변화 즉시 EVENT, plug 조회/카메라 상태 변화 즉시 status. 1초마다 내부 상태 반영, 서버 status는 변화 또는 5초 주기로 전송.
3. 사건 이벤트는 SQLite outbox에 commit 후 전송. 서버 application ACK까지 보존. MQTT PUBACK만으로 사건 기록 삭제 금지.
4. MQTT power/cmd 수신 → JSON schema, 세션 UUID, 장치 ID, 명령 만료, 중복, 현재 로컬 권한·안전 상태를 확인.
5. PowerWorker는 현장 UI/원격 명령을 직렬화하여 동일 처리 경로 사용. 실행 전/후 readback, 실제 관측값과 결과를 기록하고 power/ack 발송.
6. WSS 카메라 세션 요청은 9/10장과 일치하는 session 및 인증 확인 후 시작. 제어·센서 우선, 영상은 대역폭 부족 시 최신 프레임 우선 드롭.
7. WAN 장애 또는 서버 재기동 시 backoff 재접속, 새 명령만 처리, 최신 status 재전송, 과거 이벤트는 발생 시각과 함께 이력 동기화.

## 8. Ubuntu 서버 사양

### 8.1 구성

기존 공인 IP Ubuntu 20.04 LTS (Focal)를 고정 배포 대상으로 사용한다. 표준 지원은 2025-05-31 종료되었으므로 Ubuntu Pro/ESM 활성화 및 실제 보안 패치 상태를 확인해야 한다. ESM 미확인/미적용 등 보안 유지 불가 상태에서는 외부 운영 배포를 중단하고 로컬 개발만 진행하며 운영자에게 보완을 요청한다. 기존 Nginx/HTTPS 서비스와 포트/가상호스트 충돌 확인. 공인 IP에 연결되는 DNS 도메인과 인증서 준비(실주소는 사용자 제공). 운영 설치 기본은 native systemd이며, 최신 Docker Engine 공식 Ubuntu 설치 지원 목록에 Focal이 없으므로 신규 Docker 설치를 필수로 하지 않는다. Docker Compose는 호환되는 별도 개발 환경에서만 선택적으로 사용한다.

```mermaid
flowchart LR
  W["Windows Agent"] -->|"TLS 8883"| M["Mosquitto"]
  W <-->|"HTTPS/WSS 443"| N["Nginx TLS"]
  A["Android"] <-->|"HTTPS/WSS 443"| N
  N --> F["FastAPI (내부 포트 8000)"]
  M <--> F
  F <--> P["PostgreSQL + outbox"]
  F --> Q["FCM notification worker"]
  F <--> V["영상 세션/파일 저장"]
  Q --> A
```

- FastAPI REST + WebSocket, SQLAlchemy/Alembic, PostgreSQL, Mosquitto, Firebase Admin SDK, Nginx, systemd native 운영 배포. Docker Compose v2는 선택 개발용. 영상 세션 공유 상태가 필요한 멀티 worker 확장 전 Redis 등을 이용할 수 있으나 MVP는 API 단일 worker 프로세스의 lifespan에서 MQTT consumer 및 영상 세션을 관리하고 FCM/정리 작업은 별도 DB 기반 background worker로 분리. MQTT consumer는 단일 인스턴스 중복 방지, 수신 처리 idempotent.
- DB·API 내부 포트는 외부 공개 금지. 443/8883만 필수 공개, 80은 HTTPS 리다이렉트/ACME 필요 시, SSH 관리 제한. 방화벽 운영 중 기존 서비스 영향 확인.
- FCM outbound HTTPS 허용. 토큰/credential은 secret 파일 권한 제한. 개발 서버는 Mock FCM sender로 먼저 구현.
- systemd restart policy 및 HTTP healthcheck, 시간 동기화(NTP), 로그 로테이션. 기존 서버 포트 및 도메인 변경은 사용자 확인 후 배포.
- 상태 저장은 UTC, 사용자 화면은 KST 기본. DB 시간은 timezone-aware.

### 8.2 서버 기능

| ID | 기능 | 요구사항 |
|---|---|---|
| SRV-01 | 사용자 인증/권한 | viewer(읽기), operator(알람 확인/OFF), administrator(복구 승인 및 ON/설정), device(자기 site만) |
| SRV-02 | 장치 등록 | device_id, 이름, sensor labels, last_seen, capability, serial/plug/camera 상태 |
| SRV-03 | MQTT 상태 수집 | event/schema validation, QoS1 중복 제거, last-state 갱신, application ACK |
| SRV-04 | 알람 처리 | sensor별 event index 및 incident 생성, ACK/복구 이력, FCM 작업 enqueue |
| SRV-05 | 제어 요청 | HTTPS POST → DB command → MQTT cmd → 결과 응답; 만료, 권한, 감사 |
| SRV-06 | 영상 | 세션 token, 인증된 최신 영상 relay, snapshot/clip 업로드/조회, 용량 제한 |
| SRV-07 | 실시간 상태 | 인증된 WebSocket, 초기 snapshot, 재연결 재동기화 |
| SRV-08 | FCM | 장치 token 등록/갱신/폐기, 실패 기록 및 제한 재시도, 알람 ID dedup |
| SRV-09 | 저장/정리 | 로그/파일 보존 기간, 자동 정리, DB 백업/복구 시험 |
| SRV-10 | 진단 | /healthz, /readyz, offline 감시, 운영자 장애 알림 |
| SRV-11 | 전력 중계(P0) | W/품질/관측시각/capability를 검증, device_state 저장, REST/WS 전달. stale/offline, 가짜 0W 차단. |

### 8.3 DB 스키마 (최소)

| Table | 주요 컬럼/제약 |
|---|---|
| users | id UUID PK, username UNIQUE, password_hash, role, active, created_at |
| device_acl | user_id, device_id, role_scope, UNIQUE(user_id,device_id) |
| devices | device_id PK, label, capabilities JSONB, last_seen_at, connection_state |
| device_state | device_id PK/FK, revision bigint, payload JSONB, observed_at, received_at |
| events | event_id UUID PK, device_id, type, sensor_id nullable, severity, observed_at, received_at, payload JSONB |
| incidents | incident_id UUID PK, device_id, sensor_id, opened_at, last_seen_at, ack_at, ack_user, recovered_at, status, version |
| commands | command_id UUID PK, device_id, requested_by, desired, reason, issued_at, expires_at, state, observed_output, result_code, finished_at |
| notifications | id UUID PK, incident_id, user_id, fcm_token_id, delivery_state, attempt, next_retry_at, provider_message_id |
| fcm_tokens | id UUID PK, user_id, token encrypted/secure storage, platform, last_seen_at, revoked_at |
| media | media_id UUID PK, device_id, incident/event_id, storage_key, content_type, bytes, sha256, start_at, duration_s, status |
| audit_log | id UUID PK, actor_type/id, device_id, action, target_id, time, result, metadata |
| server_outbox | id UUID PK, destination, payload, state, attempts, next_retry_at, expires_at |

events(device_id, observed_at), incidents(device_id,status), commands(device_id,issued_at), media(device_id,start_at) index. sensor별 active incident 중복 방지 partial unique index 또는 transaction lock. DB transaction으로 event/incident/notification outbox 생성. 상태 기록은 revision/observed_at 및 장치 session+sequence로 stale update 방지. 온라인 상태는 서버 수신 시각 기준.

### 8.4 Ubuntu 20.04 공인 IP Relay 환경 구축 (운영 기준)

#### 8.4.1 사전 조사 및 운영 배포 Gate

Ubuntu 20.04 기본 Python 3.8은 최신 프로젝트 패키지 요구와 맞지 않을 수 있다. 시스템 Python 교체 금지. Python 3.10은 upstream 보안 지원이 종료되었다. 조직이 보안 패치 및 취약점 대응을 유지하는 별도 런타임을 승인한 경우에만 공급하고 `/opt/chamberguard/runtime/bin/python3.10`에 배치하는 것을 예시로 한다. 런타임 실제 경로는 설치 스크립트 인자로 받는다. Mosquitto/PostgreSQL/Nginx는 유지보수 중인 승인된 실제 버전을 확인하고 호환 테스트 후 pin. Focal 기본 DB/broker 버전이 지원 종료 또는 미패치일 경우 최신 지원 버전의 승인된 별도 설치 또는 기존 관리형 서비스를 사용한다. 보안 지원 불가 시 공인 운영 배포 금지.

서버에 실제 접속하기 전 다음 read-only 점검 결과를 사용자에게 요청하거나 승인된 SSH 세션으로 확인한다. 기존 블로그/기타 서비스의 Nginx, systemd, 방화벽, DB, 인증서를 변경하거나 재시작하지 않는다.

```bash
cat /etc/os-release
uname -m
uname -r
pro status
pro security-status
python3 --version
command -v python3.10 || true
df -h
free -h
sudo ss -lntup
systemctl list-units --type=service --state=running
sudo nginx -t
timedatectl status
```

최소 자원 목표(챔버 1대, 시청자 1명): 2 vCPU, RAM 2~4GB, OS 제외 10GB 여유 공간; 저장 옵션 ON이면 추가 공간. 실제 시스템 기존 부하·대역폭·디스크 확인. OS/프로그램 업데이트를 수행할 경우 별도 사용자 승인, 기존 서비스 백업 및 점검 시간 확보.

#### 8.4.2 네트워크 및 포트 정책

| 포트 | 방향 | 기능 |
|---|---|---|
| TCP 443 | inbound Windows/Android | HTTPS REST, WSS 상태·영상 |
| TCP 8883 | inbound Windows only(가능 시 source 제한) | MQTT TLS, 사용자/장치 ACL |
| TCP 80 | 조건부 inbound | 기존 HTTP redirect 및 ACME HTTP-01에 필요할 때만 |
| TCP 22 | 관리용 inbound | 기존 SSH 정책/허용 IP 유지 |
| TCP 8000 | 127.0.0.1 only | Uvicorn FastAPI |
| TCP 5432 | loopback 또는 승인된 사설망 | PostgreSQL |
| TCP 1883 | loopback only, 필요 시 | 서버 내부 MQTT; 외부 연결 금지, 인증 필요 |
| TCP 443 | outbound | FCM Admin SDK, 외부 인증서/업데이트(승인 정책) |

도메인 예시 `chamber.example.com` 및 기존 공인 IP는 별도 입력값. Android는 도메인 HTTPS 인증서 사용(TLS 검증 활성). IP 단독 사용은 해당 IP SAN 유효 인증서가 준비된 경우만; 인증서 오류 무시 금지. 인증서 만료·갱신 테스트. 외부 8883 연결에 회사망 방화벽 제한 시 관리자 확인 후 허용(필요 시 MQTT over WSS 443은 변경 승인된 후속 기능), 임의 터널/포트 우회 금지.

#### 8.4.3 경로 및 사용자

| 위치 | 역할 |
|---|---|
| /opt/chamberguard/releases/<version>/ | 버전별 소스/lock 및 venv |
| /opt/chamberguard/current | 현재 릴리즈 symlink |
| /etc/chamberguard/relay.env | root/service 권한 제한, runtime 설정 |
| /etc/chamberguard/secrets/ | FCM 서비스계정·MQTT credentials·DB 접속 비밀, 제한 권한 |
| /var/lib/chamberguard/ | 선택 저장 media, 작업 상태 |
| /var/backups/chamberguard/ | 정책에 맞춘 암호화 백업 또는 별도 저장소 |
| journalctl -u chamberguard-api | API/MQTT 및 영상 relay 운영 로그 |
| journalctl -u chamberguard-worker | FCM/정리 작업 로그 |

비특권 전용 서비스 계정 `chamberguard` 사용. 릴리즈는 관리자 읽기/서비스 실행 권한만, state 저장 위치만 쓰기 허용. Secret은 서비스 읽기 필요 시 root 소유 그룹 읽기 0640 또는 해당 계정 0600. DB 별도 사용자/DB/스키마, 최소 권한. 실제 키·URL을 Git이나 명령행에 넣지 않는다.

#### 8.4.4 Codex가 생성할 배포 산출물

- `deploy/preflight.sh`: read-only 점검 및 지원/충돌/디스크 fail report.
- `deploy/install.sh`: 승인된 runtime/DB/broker/Nginx가 준비되었을 때만 서비스 계정, 경로 생성, release copy/venv/lock 설치; 기존 설정 덮어쓰기 방지, dry-run 기본, 명시적 apply.
- `deploy/chamberguard-api.service`, `deploy/chamberguard-worker.service`, `deploy/nginx/chamberguard.conf.example`, `deploy/mosquitto/chamberguard.conf.example`, ACL·credential 설정 예시, `deploy/relay.env.example`.
- `deploy/migrate.sh`: DB backup/현재 revision 확인 후 Alembic migration. `deploy/rollback.sh`: 버전 symlink 및 호환성 확인, DB 복구는 별도 승인. 서비스와 기존 Nginx/broker 설정의 diff 제공.
- `deploy/verify.sh`: health/ready, TLS, DB, MQTT 응답 및 systemd active 상태. `deploy/backup.sh`: DB dump, 설정/선택 media 백업 및 checksum. 실제 원격망 App 시험 별도.
- 서버 설치 가이드에는 사용 중인 패키지 버전, ESM 상태, 실제 도메인, 승인된 포트, 기존 서비스 충돌 검토와 롤백 기록을 남긴다.

설치 개념 명령(승인된 Python 런타임, 서비스 계정 및 경로 준비 후; Codex가 실행 가능한 스크립트에 반영):

```bash
cd /opt/chamberguard/releases/1.0.0
/opt/chamberguard/runtime/bin/python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pytest -q
# DB 환경변수는 보호된 env 파일에서 서비스 권한으로 주입
# 별도 migrate.sh에서 DB backup 후 alembic upgrade head 실행
```

FastAPI unit 예시(실제 설치 파일은 preflight/migration 통과 뒤 적용, 서비스 UID 및 path 확인):

```ini
[Unit]
Description=ChamberGuard Relay API
After=network-online.target
Wants=network-online.target

[Service]
Type=simple
User=chamberguard
Group=chamberguard
WorkingDirectory=/opt/chamberguard/current
EnvironmentFile=/etc/chamberguard/relay.env
ExecStart=/opt/chamberguard/current/.venv/bin/uvicorn app.main:app --host 127.0.0.1 --port 8000 --workers 1
Restart=on-failure
RestartSec=5
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/lib/chamberguard
UMask=0077

[Install]
WantedBy=multi-user.target
```

Worker unit은 같은 보안/경로 정책이며 ExecStart=.../.venv/bin/python -m app.worker, DB-backed FCM outbox 처리/보존정리. API lifespan의 MQTT consumer는 단일 프로세스로 실행. WebSocket live session은 API 프로세스 메모리에 유지하고 재시작 시 세션 만료 후 재생성. FCM job은 DB commit으로 유지.

Nginx는 기존 운영 가상호스트를 변경하지 않고 별도 도메인에 구성. WebSocket upgrade map은 http context에 중복 없는 이름으로 등록. 다음은 별도 TLS server block 내부 예시이며 실제 인증서 설정 및 기존 구성은 승인된 환경에 맞춘다.

```nginx
location /api/v1/ {
    proxy_pass http://127.0.0.1:8000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_set_header X-Forwarded-For $remote_addr;
    proxy_set_header Upgrade $http_upgrade;
    proxy_set_header Connection $chamber_connection_upgrade;
    proxy_read_timeout 60s;
    proxy_send_timeout 60s;
    proxy_buffering off;
}
location = /healthz {
    proxy_pass http://127.0.0.1:8000;
}
```

http context에 `map $http_upgrade $chamber_connection_upgrade { default upgrade; '' close; }` (기존 정의 확인). upload 제한은 실제 선택 녹화 정책과 일치하도록 별도 location에서 설정. TLS 검증, rate limit, body 크기, WSS idle timeout, access log 비밀 마스킹 구현. /readyz 상세는 로컬 관리에서만 확인. X-Forwarded-* 신뢰는 loopback Nginx에만 부여. Mosquitto TLS는 별도 8883 listener 및 인증, 허용 ACL, 인증서 체인/개인키 읽기 권한을 검증한다. 기존 broker listener 중복을 확인하고 임의로 초기화하지 않는다.

```text
device_chamber01: publish chamber/v1/CHAMBER_01/{presence,heartbeat,status,event,power/ack}
device_chamber01: subscribe chamber/v1/CHAMBER_01/{event/ack,power/cmd,video/request}
relay service: 해당 장치 topic에 필요한 방향만 허용
anonymous: DENY
other device topics: DENY
```

위 ACL은 설명용 축약으로 실제 Mosquitto ACL에는 topic별 행을 생성한다. 사용자 인증/TLS/ACL 시험 후 적용. 1883을 사용한다면 서버 loopback에서만 인증 접속하거나 서버 서비스도 8883 TLS로 접근.

운영 승인 후 명령 예시(서버 서비스 파일이 이미 생성/배치되고 검증되었다는 전제):

```bash
sudo nginx -t
sudo systemctl daemon-reload
sudo systemctl enable --now chamberguard-api.service
sudo systemctl enable --now chamberguard-worker.service
# 별도 승인된 Nginx 설정 반영 후에만:
sudo systemctl reload nginx
systemctl is-active chamberguard-api chamberguard-worker
curl --fail http://127.0.0.1:8000/healthz
curl --fail https://chamber.example.com/healthz
sudo journalctl -u chamberguard-api -n 100 --no-pager
```

기존 DB/broker/Nginx 서비스를 신규 앱 때문에 임의 restart하지 않는다. 모든 명령 예시는 실제 환경에 맞춰 조정하고 결과를 기록.

### 8.5 Relay 서버의 상태·제어·알림 책임

- 상태: Windows의 session_id/state_seq와 서버 revision을 구분. MQTT 수신 → validate → DB 반영 → 앱 WS 전달. 초기 앱 연결/복귀는 REST snapshot 후 WS revision 동기화. stale status는 마지막 시각과 UNKNOWN 명시.
- 명령: 앱 인증/ACL/인터록 검증 및 idempotency 기록 → MQTT 전송 → Windows ACK → DB audit → 앱 WS/REST 결과. DB 접수는 실제 성공 아님. 장치 disconnected/세션 불일치/만료 명령 재전송 금지.
- 영상: 인증된 앱이 요청할 때만 Windows가 WSS로 JPEG 최신 프레임 업로드, Relay가 시청자에 전달. 카메라 RTSP 주소/계정은 현장에만 저장. Android에 직접 노출 금지.
- 알람: incident/event DB 저장과 FCM job enqueue는 동일 트랜잭션. FCM 서비스계정은 Relay에서만 사용, 관리자별 토큰/권한 확인. 중복 incident/ACK/복구/재알림 정책은 12장.
- 운영: SQL migration, daily DB dump 및 주기적 복구 시험, TLS 갱신, 용량/CPU/메모리/heartbeat 점검. nginx 또는 MQTT 오류가 있어도 Windows 현장 감시 지속.

## 9. MQTT 및 API 계약

### 9.1 MQTT 규약

Topic prefix: `chamber/v1/{device_id}/`. MQTT TLS 8883, 인증 및 device별 ACL, QoS1(중복 가능), keepalive 15초, heartbeat 5초. retained는 상태 snapshot 및 presence에만 사용. command·ACK·event는 retain=false. control broker ACL에 앱 직접 접근 금지; 앱은 HTTP만. 장치별 cmd 구독은 clean session/start 및 session expiry=0으로 오프라인 명령 큐 방지. 만료와 command_id 검증은 별도로 필수. Last Will은 presence offline (retain=true). 재접속 시 presence online 및 최신 상태 publish.

| 상대 topic | 방향 | QoS/retain | 의미 |
|---|---|---|---|
| presence | W→S | 1/true | 연결 상태, session_id |
| heartbeat | W→S | 1/false | 5초 주기, connection/health |
| status | W→S | 1/true | 최신 센서/콘센트/카메라 종합 상태 |
| event | W→S | 1/false | 누수·복구·장애, UUID, 로컬 발생 시간 |
| event/ack | S→W | 1/false | event_id 영속 저장 완료 ACK |
| power/cmd | S→W | 1/false | 유효시간 있는 제어 명령 |
| power/ack | W→S | 1/false | 실행 상태 + 실제 output, 동일 command_id |
| video/request | S→W | 1/false | video session open/close (만료/권한 포함) |

모든 payload 공통 `v=1`, `device_id`, `session_id`(Windows 프로세스 부팅 UUID), `ts`(UTC ISO8601 with Z), event/command에는 독립 UUID. power command는 공통 ts 대신 issued_at을 사용하고, event/ack는 장치 ID와 event_id만으로 상관관계를 확인하는 축약 예외. schema validate. retain snapshot은 fresh heartbeat와 ts 확인 후만 NORMAL/ON으로 표시; stale이면 UNKNOWN.

### 9.1.1 소비전력 공통 데이터 계약 (power 객체)

| 필드 | 형식 | 규칙 |
|---|---|---|
| output | ON/OFF/UNKNOWN | 실제 출력 readback |
| quality | 기존 출력 품질 enum | 출력 관측 품질(계측 품질과 별개) |
| watts | number 또는 null | W, 유한한 0 이상; meter_quality=VALID일 때만 값 허용 |
| meter_quality | VALID/STALE/UNAVAILABLE/UNSUPPORTED/UNKNOWN | 조회 성공/10초 이상 경과/실패/미지원/초기 미확인 |
| meter_observed_at | UTC ISO8601 또는 null | 마지막 유효 전력 조회 성공 시각 |
| last_watts | number 또는 null, 선택 | 마지막 유효 관측값; 현재 W 아님 |
| volts, amps | number 또는 null, 선택 | V/A 실측 지원 필드만 |
| energy_today_kwh, energy_month_kwh | number 또는 null, 선택 | kWh; 기간·시간대와 장치 지원 검증 후 |
| capabilities.power_meter | boolean 또는 null | true/false/미확인; 전체 status capabilities 객체에 포함 |

status, REST snapshot의 power, WS state.data.power에서 같은 단위/의미를 유지한다. ACK의 watts는 제어 후 실제 계측한 경우만 채우며 성공 판정은 output readback으로만 한다. 이전 계측 품질 필드 없는 상태는 UNKNOWN으로 수용하고 watts는 현재값으로 제공하지 않는다. 새 송신기 v1 호환 fixture 검증. 서버는 session/state_seq 최신성 검증 및 관측시각 기준 stale 처리, 수신시각을 계측시각으로 덮어쓰지 않는다. 비정상 미래시각 무효화 및 진단. 장치 전체 offline이면 현재 계측 무효; 앱은 REST/WS 단절에도 로컬 타이머로 노화 처리. Optional 계측 필드도 해당 관측 출처/시각 및 지원 여부를 검증 후 제공한다.

### 9.2 메시지 예시

status:

```json
{
  "v":1,"device_id":"CHAMBER_01","session_id":"cfe35d12-abd3-4a76-a993-64bd274286aa",
  "ts":"2026-12-30T01:30:15Z","state_seq":108,
  "sensors":{"S1":{"state":"DRY","raw":1},"S2":{"state":"WET","raw":0}},
  "sensor_link":"ONLINE","power":{"output":"ON","watts":45.2,"quality":"VALID","meter_quality":"VALID","meter_observed_at":"2026-12-30T01:30:14Z","last_watts":45.2},
  "camera":{"state":"ONLINE","fps":15},"mode":"hardware",
  "capabilities":{"real_power_enabled":false,"allow_remote_on":false,"power_meter":true}
}
```

계측 실패 예시(출력 ON은 확인됨):

```json
{"output":"ON","quality":"VALID","watts":null,"meter_quality":"UNAVAILABLE","meter_observed_at":"2026-12-30T01:30:14Z","last_watts":45.2}
```

실제 0W 예시:

```json
{"output":"OFF","quality":"VALID","watts":0.0,"meter_quality":"VALID","meter_observed_at":"2026-12-30T01:30:16Z","last_watts":0.0}
```

event:

```json
{
  "v":1,"device_id":"CHAMBER_01","session_id":"cfe35d12-abd3-4a76-a993-64bd274286aa",
  "ts":"2026-12-30T01:30:15Z","event_id":"cfe35d12-abd3-4a76-a993-64bd274286ab",
  "type":"LEAK_DETECTED","sensor_id":"S2","severity":"CRITICAL",
  "source_seq":1052,"source_quality":"VALID","snapshot_pending":false
}
```

`snapshot_pending`은 증거 저장 기능이 활성화된 경우에만 true로 설정한다. 기본 live-only에서는 false.

event ACK: `{"v":1,"device_id":"CHAMBER_01","event_id":"...","stored":true}` (서버 DB commit 이후). DB commit 전에 ACK 금지. Windows outbox는 app ACK 전까지 기록 보존 및 재전송. 서버 event_id unique 처리. 과거 이벤트는 이력으로 보존하되 오래된 상태가 최신 상태를 역전하지 않도록 한다. 오프라인 중 누수 발생·복구 이력은 묶어서 후속 통보(현재 WET 여부와 구분), 현재 지속 누수는 복구 직후 통보.

power command:

```json
{
  "v":1,"device_id":"CHAMBER_01","session_id":"cfe35d12-abd3-4a76-a993-64bd274286aa",
  "command_id":"95ace6dd-91f1-4e4b-bfe3-56f753657a72",
  "desired":"OFF","actor_id":"operator-01","reason":"현장 영상 확인 후 차단",
  "issued_at":"2026-12-30T01:31:00Z","expires_at":"2026-12-30T01:31:10Z"
}
```

power ACK:

```json
{
  "v":1,"device_id":"CHAMBER_01","session_id":"cfe35d12-abd3-4a76-a993-64bd274286aa",
  "command_id":"95ace6dd-91f1-4e4b-bfe3-56f753657a72",
  "ts":"2026-12-30T01:31:03Z","state":"SUCCEEDED",
  "desired":"OFF","observed_output":"OFF","watts":null,"meter_quality":"UNKNOWN","meter_observed_at":null,"result_code":"READBACK_MATCH"
}
```

state enum: PENDING(서버 접수), RECEIVED, EXECUTING, SUCCEEDED, FAILED, UNKNOWN, REJECTED, EXPIRED. ACK는 단계별 가능. Local/remote 제어 동일 PowerWorker 직렬 큐, 동시에 하나만 실행. HTTP/MQTT 재연결 후 이전 cmd 자동 재실행 금지. receipt 상태를 영속화한 뒤 호출, 결과를 저장한 뒤 ACK. 호출 중 프로세스 종료 시 재시작 후 UNKNOWN 기록 및 readback, 물리 명령 자동 재시도 금지. duplicate cmd_id는 기존 결과 반환. 다른 device/session, 오래된 cmd, 권한/설정 불일치, 센서 WET/UNKNOWN 상태에서 ON은 거부. OFF는 실제 운영 승인 및 콘센트 상태 확인 후 수동으로만 수행. 결과 timeout의 UNKNOWN 및 late ACK는 감사 기록에 추가하고 최신 실제 상태 기준으로 표시. 절대 timeout 성공으로 변환하지 않는다.

### 9.3 HTTP REST API (prefix /api/v1)

| Method | Endpoint | 사용/응답 |
|---|---|---|
| POST | /auth/login | 사용자 로그인 → access/refresh |
| POST | /auth/refresh | rotate refresh token |
| POST | /auth/logout | refresh/device notification revoke 선택 |
| GET | /devices | 허용 장치 목록 |
| GET | /devices/{id}/state | revision+last_seen+현재 상태(power 객체 및 품질 포함) |
| GET | /devices/{id}/events?cursor=&limit= | 이력(최대 100/page) |
| GET | /devices/{id}/incidents?status=&cursor= | 알람 목록 |
| POST | /incidents/{id}/ack | 확인자/시각 및 음소거 요청(확인≠복구) |
| POST | /incidents/{id}/resolve | 복구 상태에서 관리자 종료 |
| POST | /devices/{id}/power/commands | 제어 요청 → 202 + command_id |
| GET | /devices/{id}/power/commands/{cmd_id} | 실행 결과 |
| POST | /devices/{id}/video/sessions | 인증된 시청 세션 생성 |
| DELETE | /devices/{id}/video/sessions/{session_id} | 시청 종료 |
| GET | /devices/{id}/media?event_id= | 증거 영상 목록 |
| GET | /media/{media_id} | 인증된 파일/Range streaming |
| POST | /devices/{id}/media | Windows 장치 업로드, checksum 및 크기 검증 |
| POST | /push/tokens | FCM token 등록/갱신 |
| DELETE | /push/tokens/{id} | token revoke |
| GET | /healthz | 프로세스 health (비밀 미노출) |
| GET | /readyz | DB/broker readiness (외부 상세 비노출) |

healthz/readyz는 운영 진단용 /healthz 및 로컬 /readyz 루트 경로를 사용한다(표의 공통 /api/v1 prefix 예외). 나머지 API는 /api/v1 prefix. 모든 JSON 응답 `v`/표준 오류 구조. 401 미인증, 403 권한, 404 없는/접근 불가 리소스, 409 interlock/동시 제어, 422 schema, 429 rate limit, 503 device offline. 응답 오류 `{"error":{"code":"DEVICE_OFFLINE","message":"장치 연결이 끊겼습니다","request_id":"..."}}`. idempotency header `Idempotency-Key` 제어 요청에 필수, 동일 사용자/장치/내용 기준 중복 처리.

제어 요청 body 예시:

```json
{"desired":"OFF","reason":"영상으로 누수 원인 확인","confirmed":true}
```

응답:

```json
{"command_id":"95ace6dd-91f1-4e4b-bfe3-56f753657a72","state":"PENDING","expires_at":"2026-12-30T01:31:10Z"}
```

### 9.4 WebSocket

- 앱 상태 채널: `wss://{host}/api/v1/ws/state` (Bearer 인증 헤더). 초기 subscribe 허용 device list; 서버는 ACL 확인 후 snapshot 제공. payload `{"type":"state","device_id":"CHAMBER_01","revision":108,"data":{...}}`.
- 타입 state/incident/command_result/heartbeat/error. revision gap 시 REST 재조회, exponential backoff, 15초 heartbeat/30초 timeout. 앱 background에서는 불필요한 WS 유지하지 않으며 Push 사용. foreground 복귀 REST refresh.
- 영상 전용 WS는 10장. 영상/제어 채널 분리.

## 10. 영상 서비스

### 10.1 C320WS RTSP 영상 수집 및 중계

카메라는 **계속 로컬 실시간 감시**, Android 시청 중에만 원격 프레임을 송신한다. 기본 설정은 live-only이며 microSD/Tapo Care 없이 동작하도록 한다. 선택적 스냅샷/사건 MP4는 Windows/Ubuntu에 저장하며 초기 기본 OFF. 화면에 저장 기능 상태를 표시한다. P0 원격 영상은 TLS WSS JPEG 3~5fps; P2는 H.264/WebRTC 목표 15fps. 오디오는 기본 미수집.

```mermaid
flowchart LR
  C["C320WS / stream1"] -->|"2.4GHz RTSP TCP 554"| W["Windows RTSP camera worker"]
  W --> B["최신 프레임 / bounded queue"]
  B --> G["Windows GUI 15fps 목표"]
  B --> J["JPEG downscale 3~5fps"]
  J -->|"시청 중 WSS TLS"| S["Ubuntu relay"]
  S -->|"인증된 WSS"| A["Android LIVE"]
  B -.->|"선택 설정 ON"| R["10초 ring / 사건 MP4"]
  R -.->|"선택 HTTPS upload"| S
```

초기 등록: Tapo 앱에서 C320WS → 설정 → 고급 설정 → 카메라 계정 생성. 이 계정은 TP-Link ID와 별개이며 카메라 고유 비밀번호 사용. 동봉 9V 전원 연결 후 N604SR의 2.4GHz SSID 등록. 네트워크 연결, 프라이버시 모드, 펌웨어 및 타사 RTSP 지원 여부 확인.

| 용도 | 주소 예시 |
|---|---|
| 고화질 | rtsp://192.168.50.20:554/stream1 |
| 저화질 | rtsp://192.168.50.20:554/stream2 |
| ONVIF 탐색(필요 시) | 192.168.50.20:2020 (LAN 범위) |

VLC에서 네트워크 스트림을 열고 카메라 계정으로 로그인하여 10분 이상 재생 확인. 인증 정보는 프로그램 비밀 저장소로 관리하고 내부에서 URI URL 인코딩하여 구성(실제 credential 포함 URI를 로깅하지 않음). RTSP는 인터넷으로 직접 공개하지 않음.

구현 요구사항:
- CameraAdapter 공통 인터페이스 start/stop/get_latest_frame/status. MockCameraAdapter와 RtspCameraAdapter 구현.
- TCP transport 기본; OpenCV FFmpeg backend의 open/read timeout 지원 여부와 환경변수 적용을 실검증. 블로킹 해제가 보장되지 않으면 별도 FFmpeg subprocess로 격리하여 watchdog timeout 시 terminate/kill 후 재연결. UI/센서 처리와 분리.
- 카메라 실제 스트림 해상도/fps/코덱은 probe로 확인하여 UI에 표시. stream1 품질 우선, 약한 신호에서 운용자 승인/설정에 따라 stream2로 전환하고 해상도 변경 표시. 중복 카메라 연결 최소화; Windows에서 단일 decode 후 여러 소비자로 분배.
- 마지막 신규 프레임 수신 3초 이상 stale, 10초 이상 offline. 타임스탬프는 Windows 수신 시각으로 명시(카메라 자체 capture timestamp로 오인 금지). decoded frame seq 증가, 큐 max 1, 오래된 프레임 폐기.
- 재연결 간격 1/2/4/8/30초 상한, 연결 복구 후 첫 유효 프레임부터 LIVE. RTSP 인증 오류·네트워크 오류·decode 오류를 구분할 수 있는 범위에서 분류, 비밀 미기록.
- 2.4GHz 실효 속도 저하 시 공유기 위치/채널 변경 또는 C320WS LAN 유선 전환. 실측 프레임률·지연·stale 발생률을 보고한다.
- 비활성 시 clip/snapshot 파일 생성·업로드하지 않음. 이벤트 메타데이터와 알람 이력은 계속 저장.

### 10.2 세션 및 프레임 계약

- POST /devices/{id}/video/sessions: ACL 검증 후 session_id UUID, 시청 token(짧은 TTL, 서버 저장/서명), expires_at(예: 120초), viewer_ws_url 반환. 서버는 video/request OPEN을 장치에 보냄. 장치 MQTT session 일치·만료 확인 후 publish WS 연결.
- 시청자 WS: `/api/v1/ws/video/view/{session_id}`, 장치 송신 WS: `/api/v1/ws/video/publish/{session_id}`. TLS + 별도 역할/인증. 시청 token은 HTTP Authorization 헤더, url query token 기본 금지. 장치 자격증명과 session 정보 모두 검증.
- 각 WS binary message: [8 bytes frame_seq unsigned BE][8 bytes captured_at Unix ms BE][JPEG bytes]. 여기서 captured_at은 Windows가 유효 프레임을 수신/디코드한 UTC 시각으로 정의하며 카메라 센서의 실제 노출 시각은 아니다. max message 1MiB, JPEG SOI/EOI 및 크기 검증; 악성 입력 차단. Android는 sequence/time 확인 후 백그라운드 decode, 최신 프레임만 표출. 서버는 viewer별 queue max 1.
- 세션 1개 viewer 기본, lease refresh(시청자 WS에서 60초마다 인증된 lease heartbeat 메시지, 서버가 120초 만료 시각 갱신; 송신 장치에 갱신 통보), 종료/이탈 시 close relay 및 Windows 송신 중단. 끊기면 앱 재시청 세션 생성. 다중 사용자 동시 시청은 P2에서 fanout 관리.
- 프레임 목표 640~1280px, JPEG quality 55~75, 3~5fps(adaptive). 영상 3초 새 프레임 없음: STALE + 마지막 프레임 timestamp/회색 overlay; 10초: OFFLINE 안내.
- 예상 원격 사용량은 실제 프레임 크기에 비례. 예: 40KB×5fps=약 1.6Mbps(약 720MB/h, 오버헤드 제외). 필요한 경우 낮은 해상도/fps로 조정. 지속 업로드 모드는 기본 비활성화.
- P2: FFmpeg RTMPS push → MediaMTX → Android WebRTC(WHEP) 또는 HLS 대안. 공인 서버 TLS, TURN/STUN/UDP 방화벽 및 토큰/ACL 별도 검증. 720p 15fps H.264 0.5~1Mbps는 설정 목표. HLS는 지연 더 큼.

### 10.3 이벤트 녹화 (선택 기능, 기본 OFF)

기본은 실시간 감시 전용. 사용자가 저장을 활성화한 경우에만 아래 요구사항을 적용한다. microSD 카드 사용 불필요. 기능 OFF이면 Windows·Android의 저장 버튼과 영상 조회 기능은 비활성화하고 API는 기능 비활성 상태를 명시한다. 알람/제어 기록은 영상 저장 설정과 무관하게 유지한다.

- 캡처 원본은 최신 GUI 프레임과 별개로 저장 옵션 ON인 경우 10초 순환 버퍼. 메모리 제한(예: JPEG 압축 버퍼 최대 100MiB) 및 시간 동시 제한.
- WET 확정 즉시 스냅샷 JPEG, 이벤트 이전 10초 + 이후 최소 60초 MP4. 연속 이벤트는 클립 공유 가능하되 event_id별 연결. 최대 clip 5분, 누수 계속 시 분할. 저장 옵션 구현 시 MP4 생성은 FFmpeg 또는 OpenCV backend 코덱 확인, Android 재생 검증(H.264/AAC 없는 영상 only, MP4 faststart).
- 캡처 timestamps 기록, 프레임 드롭 및 actual pre-roll 기록. 장애 시 clip_partial 처리, 대체로 snapshot이라도 저장.
- 파일명: `CHAMBER_01/2026-12-30/<event_uuid>_01.mp4` (서버 key는 임의 UUID, 경로 traversal 금지). 업로드 재시도 시 sha256 dedup. 권한 없는 외부 URL 공개 금지.
- Windows 7일/5GiB, 서버 30일/20GiB 기본, 사용량 80% 경고. 삭제 정책/보존 예외 설정. outbox 미전송 이벤트 metadata는 파일 정리보다 우선 보존. 보존 실패는 명시 상태로 기록.

## 11. Android 앱 사양

### 11.1 환경 및 화면 구조

Android Studio SDK/Gradle로 빌드, VS Code + Codex로 Kotlin 소스 개발 가능. Kotlin + Jetpack Compose Material 3, ViewModel/StateFlow, Navigation Compose, Retrofit/OkHttp, Firebase Messaging, Room 또는 DataStore(비밀은 Android Keystore 보호), Media3 ExoPlayer(녹화 영상), Coroutines. 최소 Android 15(API 35), minSdk=35, targetSdk=36, compileSdk=36, JDK17 기반. Galaxy S25/S25+/Ultra(출시 Android 15/One UI 7) 및 후속 호환 모델을 목표로 한다. SDK는 모델 화이트리스트가 아닌 OS 호환 조건이며, API 36 기기에서도 검증한다. 실제 출시 정책과 SDK 버전은 릴리즈 시 재확인한다. 선택 AGP/Gradle/Kotlin/Compose/FCM 버전은 공식 호환표에 맞춰 lock. 앱 package `com.example.chamberguard` (임시; 사내 배포 전 실제 ID 확정).

```text
정상 대시보드                       누수 발생 대시보드
┌───────────────────────┐          ┌───────────────────────┐
│ CHAMBER GUARD         │          │ CHAMBER GUARD          │
│ 챔버 01 ● ONLINE      │          │ 챔버 01 ● ONLINE       │
│ ┌───────────────────┐ │          │ ┌───────────────────┐  │
│ │ 정상 감시 중      │ │          │ │ ⚠ 긴급 누수 발생  │  │
│ └───────────────────┘ │          │ │ 센서 2 / 배관 하부 │  │
│ S1 정상  S2 정상      │          │ │ 10:30:15 / 미확인  │  │
│ ┌───────────────────┐ │          │ └───────────────────┘  │
│ │ 실시간 CCTV 영상  │ │          │ S1 정상   S2 누수      │
│ │ [영상 보기]       │ │          │ ┌───────────────────┐  │
│ └───────────────────┘ │          │ │ LIVE  물 발생 위치│  │
│ 콘센트: ON / 45.2 W   │          │ └───────────────────┘  │
│ [전원 ON] [전원 OFF]  │          │ 전원: ON (실제 조회)   │
│ [홈][영상][이력][설정] │          │ [전원 OFF] [전원 ON]   │
└───────────────────────┘          │ [알람 확인/음소거]     │
                                   │ [홈][영상][이력][설정]  │
                                   └───────────────────────┘
```

화면은 설계 예시. 실제 카메라 없음/영상 지연 시 대체 이미지와 마지막 촬영 시간을 표시하고 LIVE 라벨 제거. 펌프 전원 표시와 추정 운전 상태 분리. 화면에는 모형 수치/사이렌 테스트 표시를 실제 값과 혼동하지 않게 SIMULATION 배지 적용.

### 11.1.1 Galaxy S25 이상 대응 빌드 및 프로젝트 규칙

| 항목 | 결정 |
|---|---|
| 기준 실기기 | Galaxy S25, S25+, S25 Ultra 등 호환 단말 및 후속 모델 |
| 최소 OS | Android 15 (API 35) |
| target/compile | API 36 (Android 16) |
| JDK | 17 |
| Android Studio/SDK | API 36 지원 stable 버전, SDK platform 35/36, platform-tools, emulator |
| AGP | API 36 지원 8.9.1 이상, 안정 버전 선택 후 Gradle wrapper 호환표 준수(버전 카탈로그 고정) |
| 소스 | Kotlin, Compose Material 3; MVVM / repository, Coroutines / StateFlow |
| ABI | Kotlin/JVM 기본; 네이티브 라이브러리 추가 시 arm64-v8a 및 16KB page-size 호환 검증 |
| 설치 | Debug APK, Release APK(서명), 필요 시 AAB |
| UI | 세로 기본, 영상 가로 전체화면, edge-to-edge 및 safe insets 처리, 접근성/큰 글꼴 |

Gradle 설정 핵심(실제 plugin/버전은 호환 검증):

```kotlin
android {
    namespace = "com.example.chamberguard"
    compileSdk = 36
    defaultConfig {
        applicationId = "com.example.chamberguard"
        minSdk = 35
        targetSdk = 36
        versionCode = 1
        versionName = "1.0.0"
    }
}
```

- 사용자 요청의 갤럭시 25는 Galaxy S25 시리즈로 해석한다. API 35 미만 기기는 설치되지 않으며 다른 제조사의 Android 15+도 OS 수준으로는 설치 가능. S25 이후 모든 기기에 대한 실물 동작을 보증하는 것이 아니라 지원 목표이다.
- Compose Scaffold contentWindowInsets 및 시스템 bar/IME insets 처리. 화면 회전 및 다크 모드, 큰 글꼴, 접근성 label, 터치 영역 48dp 이상을 검증한다. 삼성 One UI의 잠금화면/알림 설정 및 배터리 절전 조건 확인.
- 운영 APK는 인터넷 권한, 알림 권한, 진동 권한 및 네트워크 상태 조회 권한만 기본 선언. FCM SDK가 요구하는 manifest merge 항목 확인. 스마트폰 카메라/마이크/위치/Bluetooth/로컬 네트워크 접근은 기본 기능에 불필요. 앱은 서버에서 영상 수신만 한다.
- `android:usesCleartextTraffic="false"` 및 TLS 인증서 검증. mock은 외부 연결 불필요한 fixture로 구성하고 운영 flavor에 test endpoint·mock credentials 포함 금지.
- 앱 모듈은 mock/live flavor를 구성하여 Firebase 미설정 개발 환경에서도 mockDebug 빌드 가능. Google Services plugin은 live variant용 설정을 조건부 적용하는 구성 또는 mock/live 별도 모듈 중 실제 Gradle 검증된 방식을 구현. Firebase 설정 누락 시 live 빌드는 명확한 오류; 채워진 가짜 파일 금지.
- 앱 내부 저장소: 단기 access token 메모리, refresh token Android Keystore 키로 암호화한 저장소, 설정 DataStore. 로그아웃 시 token revoke/실시간 연결 종료, 보호 데이터 삭제. 로컬 캐시 화면은 마지막 갱신 시각 표시하고 실제 제어 금지.

### 11.2 화면별 요구사항

| ID | 화면 | 기능 |
|---|---|---|
| APP-01 | 로그인 | HTTPS 서버 주소 설정(관리자), 사용자 ID/PW, 로그인, 세션 만료 안내 |
| APP-02 | 현황 홈 | 장치 online/last_seen, 센서1/2 독립, 펌프 output/전력, 카메라 상태, 최신 미확인 알람 |
| APP-03 | 긴급 알람 | 적색 경고, 센서 위치/발생 시각/지속시간, 효과음/진동/알람 확인, 현장 영상 바로 열기 |
| APP-04 | 실시간 영상 | 인증된 세션 열기, 전체화면, 재연결, frame timestamp, 세션 종료, snapshot |
| APP-05 | 전원 제어 | ON/OFF 확인 팝업, 이유 입력, 권한/인터록, 전송중/결과/UNKNOWN 표시, 제어 중 중복 클릭 금지 |
| APP-06 | 알람 이력 | 필터 (기간/센서/장애/상태), 상세 및 발생/확인/복구/처리 이력 |
| APP-07 | 제어 이력 | 요청 사용자, 이유, 요청/처리 시간, 실제 결과 |
| APP-08 | 설정 | 알람음 테스트, 알림 권한, 진동, 재알림 정책 안내, 서버 상태, 로그아웃 |
| APP-09 | 미연결 | stale/offline 표기, 마지막 확인 시간, 재접속, 제어 비활성화 |
| APP-10 | 앱 권한 | Viewer는 제어 버튼 숨김/비활성화, Operator OFF 가능(승인 정책), Admin ON 가능(복구 승인 후) |

앱 ON 제어: 이전 누수 active(ACK 여부 무관), sensor offline/unknown, plug unknown, remote_on disabled일 때 차단. 복구 이후에도 관리자 현장 확인 사유와 별도 확인 동작(재시작 승인) 필요. 앱 OFF도 확인 팝업에서 “배수 중단 시 물이 고일 수 있습니다. 현장 상황을 확인했습니까?” 표시. 제어 가능 여부 서버와 Windows에서 재검증. 홈의 상태 색 변경이 요청 접수만으로 일어나지 않도록 한다.

### 11.2.1 앱 소비전력 카드 (P0)

```text
┌────────────────────────────┐
│ 펌프 전원         ● ON      │
│ 실시간 소비전력     45.2 W   │
│ 정상 계측 · 10:30:14 (KST)   │
│ 오늘 사용량       0.12 kWh  │ ← 지원 확인 시 선택
│ 이번 달 사용량    1.84 kWh  │ ← 지원 확인 시 선택
│ [전원 ON]      [전원 OFF]    │
└────────────────────────────┘
```

- 수치는 화면 예시. APP-11(P0): StateFlow snapshot에서 출력·W·품질·시각을 받아 홈 및 펌프 상세 표시. WS 갱신 및 초기 REST/복귀 재동기화. VALID 0.0 W와 null 구분. STALE/UNAVAILABLE/UNSUPPORTED/UNKNOWN 및 서버 offline 명시, 마지막값은 과거 라벨과 시간 표시. ACL 적용.
- APP-12(P1): 실제 지원하는 일/월 kWh 등 선택 정보 및 최근 유효 W 표본 추이(결측 구간은 공백). 누락 데이터 생성 금지. 시간 경과 시 stale 타이머 동작. 전력값을 ON/OFF 성공이나 실제 배수 판정으로 사용하지 않는다.
- 전력 계측 실패만으로 센서/카메라 감시를 중단하지 않는다.

### 11.3 긴급 알람 동작

- Firebase Cloud Messaging(FCM) user-visible high priority 알림 사용. Firebase Admin SDK 및 공식 문서를 기준으로 지원되는 high priority 메시지 형태를 적용. Google services 설정 및 실제 프로젝트 구성 필요.
- 메시지 payload: incident_id, device_id, sensor_id, event_type, 발생 시각, severity, app deep link. FCM에는 인증 비밀·영상 원본·개인정보를 넣지 않는다.
- Android 8+ NotificationChannel: `leak_critical_v1` importance HIGH, SOUND + VIBRATION, 사용자 설정 존중. `system_fault_v1` 별도 채널. Android 13+ POST_NOTIFICATIONS 런타임 권한 요청 및 상태 진단. 앱 설정에서 알림 상태와 테스트 기능.
- 잠금화면에는 시스템이 허용하는 heads-up/lockscreen 알림. 터치 시 해당 알람 상세 및 LIVE 진입 가능. full-screen intent는 기본 MVP에서 필수 의존하지 않음; Android 14+ 허용 조건·권한 및 배포 정책 적합성이 확인된 경우 선택 기능으로만 구현. 권한 우회 금지.
- 앱 foreground 알람: 붉은 경고 UI, 사이렌 효과음(자체 제작/라이선스 확인 원음) 및 진동; 사용자가 확인하거나 음소거 시 중단. 경고 점멸 최대 1Hz 권장, 정적 경고/소리 설정 가능.
- background는 시스템 알림 음향·진동 및 서버 재통보로 제공. 무기한 백그라운드 강제 사이렌을 보장하지 않는다. Doze, 알림 권한 거부, 방해금지, 절전, 앱 강제 종료, 오프라인은 전달을 지연/차단할 수 있음. Android OS 정책의 제한을 UI에서 설명한다.
- 알람 ACK는 서버에 사용자/시각을 남기고 여러 앱에 동기화. 확인은 인정(ack)이며 누수 상태가 DRY로 바뀌지 않는다. 로컬 음소거는 사용자 기기에서만. 새 incident 발생 시 새 경보. 재알림은 서버에서 60초 간격 최대 5회 기본, 미확인 지속 시 추가 관리자 통보/현장 대응 절차. FCM 성공은 서비스 접수이며 사용자 실제 수신을 보장하지 않음.
- 동일 incident_id로 Notification ID를 안정적으로 매핑하고 중복 데이터 알림을 dedup. ACK/recovered 또는 이미 만료된 이벤트를 현재 긴급 알람으로 잘못 표시하지 않도록 API 재조회.
- 원격 알람은 유일한 안전 경보수단이 아니어야 한다. 현장 부저·운영자 비상 대응 절차 별도 적용.

### 11.4 앱 소스 모듈 및 서버 연결

```text
android_app/
  app/src/main/java/com/example/chamberguard/
    data/remote/RelayApi.kt
    data/remote/StateWebSocket.kt
    data/remote/VideoWebSocket.kt
    data/repository/ChamberRepository.kt
    data/security/TokenStore.kt
    domain/model/DeviceState.kt
    domain/model/Incident.kt
    domain/model/PowerCommand.kt
    ui/login/  ui/home/  ui/alarm/  ui/live/  ui/history/  ui/settings/
    notification/LeakMessagingService.kt
    notification/LeakNotificationManager.kt
    MainActivity.kt
  app/src/main/res/raw/leak_alarm.ogg
  app/src/test/     # State reducer, command gate, dedup
  app/src/androidTest/ # UI, 권한, 화면 회전
  gradle/libs.versions.toml
```

- 서버 URL은 예시 https://chamber.example.com; 실제 운영 도메인을 설정 화면/관리 배포 config에 입력. 앱은 공인 서버 443만 사용한다.
- 로그인 REST → 장치 목록 → 현재 상태 GET → WS state subscribe. 화면 활성화 시 재조회, 네트워크 변경/WS 끊김 시 backoff 최대 30초, 마지막 서버 revision gap이면 snapshot 재동기화.
- 앱 홈에는 S1/S2 각각 정상/누수/미확인, camera online/stale, 출력 ON/OFF/UNKNOWN, 전력 W, MCU/Relay 연결, 마지막 수신 시각. 값이 없음/권한 없음/오프라인을 구분한다.
- 알람 화면 열기 → 이벤트 상세 REST, 영상 버튼 → session POST → WSS binary frame 수신 → 최신 JPEG만 디코드하여 Compose 화면 표시. 앱 background/화면 종료 시 session close, 재진입 시 새 session. 이미지 decode는 coroutine background, 1 frame buffer. 기본 3~5fps, 실제 지연 표시.
- 펌프 ON/OFF: 권한 조회, 현재 출력과 요청 상태 비교, 현장 확인/이유 입력 → 명시 재확인 → UUID Idempotency-Key → POST → 202 접수 표시 → WS command_result 또는 GET 결과. 요청 중 버튼 잠금. 10초 이내 ACK가 없으면 UNKNOWN 표시, 자동 재호출 금지. 서버/현장 상태 새로 조회 후 사용자 신규 명령 승인.
- 화면 OFF/LTE/5G/Wi-Fi 전환 시 백그라운드 WS 상시 유지에 기대지 않는다. 알람은 FCM으로 전달한다.

### 11.4.1 Firebase 설정 및 연동 순서

1. 운영자가 승인한 Firebase 프로젝트를 만든다(개발/운영 환경 분리). Android 앱 package/applicationId를 확정하고 Firebase 프로젝트에 동일 ID로 등록한다.
2. live flavor의 실제 google-services.json을 해당 모듈에 제공한다. 운영 Firebase Admin SDK 서비스 계정 credential은 Ubuntu 보호 경로에만 제공한다. Android/Windows/소스 Git에 Admin 비밀 배포 금지.
3. Android에서 알림 권한을 사용자에게 요청, Firebase token 획득 및 onNewToken 처리. 로그인한 사용자/단말을 인증하여 POST /api/v1/push/tokens 등록, 로그아웃·토큰 변경 시 폐기/갱신.
4. Relay 서버의 FCM worker는 authorized user와 active token을 조회하고 사건 outbox 전송. 인증 오류·등록 해제 token·일시 장애를 구분, 영구 실패 token은 폐기. 일시 실패는 제한된 backoff, 만료된 알람은 현재 알람으로 재전송하지 않는다.
5. 시험용 DEVICE_SIM과 mock notification sender로 먼저 검증. 실제 liveDebug 설치 후 테스트 사건을 사용자 승인한 시험 환경에서 발생시켜 foreground/background/잠금/이동통신 조건을 실측한다.
6. 결과를 event_id/incident_id/token의 비식별 정보와 서버 접수·알림 표시·사용자 ACK 시각으로 기록한다. Firebase 서비스 접수 성공은 실제 스마트폰 표시 성공 보장이 아니다.

### 11.5 Galaxy 긴급 알람 구현 및 실제 단말 시험

- FCM data message high priority, incident_id·device_id·sensor_id·observed_at·notification_id·severity 등 최소 정보. 앱에서 수신 즉시 user-visible NotificationChannel 알림을 게시하고 상세 조회는 추가 작업으로 수행. 알림음 리소스는 자체 제작 또는 적법한 라이선스 확인 소스를 사용한다.
- `leak_critical_v1`: importance HIGH, 사용자에게 경보음/진동 권한 및 알림 카테고리 안내. 짧고 명확한 사이렌 효과음(피해방지/청각 안전 고려)과 진동 패턴, 화면 내 붉은 배너/1Hz 이하 점멸. 잠금화면에서도 시스템 허용 범위 내 알림. 앱 foreground에서는 사용자 확인 또는 음소거 전까지 반복 가능하되 운영 정책상 제한 시간 설정(예: 30초, 지속 알람은 재통보). 무음/DND 강제 해제, 상시 강제 화면 점등, OS 제한 우회 금지.
- 알림 액션은 "현장 영상 보기", "알람 확인" 진입. OFF/ON은 알림에서 직접 실행하지 않음. 앱 로그인/권한·확인 절차를 거쳐야 한다.
- Android 15 이상 full-screen intent는 부적절한 용도 및 권한 우회 금지. 일반 누수 앱은 기본적으로 heads-up/잠금화면 고우선 알림을 사용한다. background 사이렌의 무한 실행을 약속하지 않는다.
- FCM 서버 접수·OS 알림 표시·사용자 확인을 구분하고 테스트 타임라인 기록. 알림 권한 거부/앱 강제종료/Doze/삼성 절전·깊은 절전·DND 조건에서 제한 안내. 앱 내부 상태 진단 및 사용자 주도 설정 페이지 이동만 제공.
- Galaxy S25 실제 OS 버전/One UI 버전/보안 패치 기록. Android 15/16 에뮬레이터 시험과 실기기 Wi-Fi, 이동통신, 화면 잠금, 회전, 배터리 절전, 권한 거부, 앱 종료 및 재실행, 앱 업그레이드 시 토큰 갱신을 시험한다. S25 이후 모델은 확보 시 시험하며 미확보는 NOT_RUN.

## 12. 알람 및 제어 상태 머신

### 12.1 누수 알람

```mermaid
stateDiagram-v2
    [*] --> UNKNOWN
    UNKNOWN --> DRY: 유효한 정상 샘플 지속
    UNKNOWN --> WET: 누수 샘플 지속
    DRY --> WET: 300ms 연속 감지
    WET --> DRY: 3초 연속 정상
    WET --> UNKNOWN: 통신 단절
    DRY --> UNKNOWN: 통신 단절
```

물리 센서 상태와 Incident 업무 처리 상태를 별도로 유지한다.

| Incident 상태 | 전이 조건 |
|---|---|
| OPEN_UNACKED | WET 확인 시 생성; 동일 센서 활성 incident는 중복 생성 금지 |
| OPEN_ACKED | 관리자가 확인. 센서는 계속 WET일 수 있다 |
| RECOVERED_UNACKED | 열린 누수 incident가 물리 DRY 확인, 미확인 상태 |
| RECOVERED_ACKED | 정상 복귀 및 확인 완료(순서 무관) |
| CLOSED | 관리자 최종 종료 (DRY 확인 및 ACK 필요) |
| 상태 미확인 | 센서 통신 끊김 시 별도 health alarm 생성; 기존 물리 incident 보존, 자동 복구 금지 |

복구 후 재발: 이전 incident는 복구 시점 기록 유지, 새 incident 생성(종료되지 않은 복구 incident와 분리 가능하도록 active unique 조건은 OPEN*에만 적용). MCU 재부팅/USB 복귀는 신규 이벤트가 기존 서버 WET와 동일한 경우 dedup하고 latest snapshot과 reconcile. 복귀 전 유지 중 WET의 정확한 최초 발생 시각은 모를 수 있으므로 최초 관측 시각과 source quality 표시.

### 12.2 알람 흐름

```mermaid
sequenceDiagram
 participant S as 센서
 participant M as NUCLEO
 participant W as Windows
 participant U as Ubuntu
 participant F as FCM
 participant A as Android
 S->>M: 물 접촉, 접점 닫힘
 M->>M: 300ms debounce, LD2/부저
 M->>W: EVENT + STATUS
 W->>W: DB outbox, 저장 기능 ON인 경우 증거 캡처
 W->>U: MQTT event (UUID)
 U->>U: DB commit + incident 생성
 U-->>W: event/ack
 U->>F: high priority 알림
 F-->>A: 알람 표시 (전달 가능 상태)
 A->>U: 영상 세션 생성
 U-->>A: 인증된 실시간 프레임
 A->>U: incident ACK
 U-->>A: 확인 상태 및 시간
```

### 12.3 전원 제어 흐름

```mermaid
sequenceDiagram
 participant A as Android
 participant U as Ubuntu
 participant W as Windows
 participant P as IoT 콘센트
 A->>A: 영상 확인 / 이유 입력 / 재확인
 A->>U: POST power command + Idempotency-Key
 U->>U: ACL, 정책, 장치 online 확인 및 DB 기록
 U-->>A: 202 PENDING + command_id
 U->>W: MQTT cmd / 만료 10초
 W->>W: cmd ID 저장·중복/만료/session/정책 검증
 W->>P: get_state (현재 상태)
 W->>P: set_output OFF 또는 승인된 ON
 W->>P: get_state (실제 출력 재조회)
 P-->>W: output 상태 (또는 실패)
 W->>U: power/ack + readback
 U->>U: command result 및 감사 로그 commit
 U-->>A: WS command_result / REST 조회 가능
```

제어 state: PENDING → RECEIVED → EXECUTING → SUCCEEDED / FAILED / UNKNOWN / REJECTED / EXPIRED. 서버 timeout 후 late ACK와 실제 상태가 도착하면 근거와 별도 시각을 기록하고 사용자에게 결과 갱신 안내. command_id 단위 재실행 금지. OFF 우선 정책이 필요한 경우에도 이미 실행중 ON을 무작정 중첩하지 않고 readback 후 신규 승인된 OFF만 실행.

### 12.4 제어 인터록 표

| 조건 | OFF | ON |
|---|---|---|
| operator 권한 + 실제 제어 승인 + 현재 plug 확인 | 사용자 재확인 후 허용 | 기본 금지 |
| administrator + 복구 승인 + DRY/연결/plug 정상 + allow_remote_on | 재확인 후 허용 | 재확인 후 허용 |
| 센서 WET | 현장 확인 후 승인된 경우만 | 금지 |
| 센서/MCU UNKNOWN | 실제 콘센트 상태 확인 및 현장 승인 시만(원격 정책 기본 차단) | 금지 |
| 장치 offline / plug UNKNOWN | 원격 금지, 현장 확인 | 금지 |
| 기존 명령 실행중 | 대기/새 요청 거부 | 대기/새 요청 거부 |
| 모터 적합성 검증 미완료 | Mock만 | Mock만 |

Windows UI와 Android 동일 정책 적용. 현장 수동 긴급조작은 독립 전기 안전 절차에 따르며 소프트웨어가 해당 작업을 대신하지 않는다. 인터넷 장애 시 현장 사용자가 Windows에서 승인된 직접 제어 수행 가능; 대기 중 원격 명령은 복귀 후 실행하지 않는다.

## 13. 장애 대응 및 보안

### 13.1 장애 유형별 처리

| 장애 | 감지 | 동작 |
|---|---|---|
| USB 분리/MCU 정지 | 정상 frame 5s 미수신 | 센서 UNKNOWN, MCU_OFFLINE 알람, 자동 COM 재연결 |
| CRC/serial overflow | 오류 카운트 또는 seq gap | COMM_DEGRADED 로그, 정상 frame 기준만 상태 갱신 |
| 센서 단선/전원 꺼짐 | 기본 NO 방식은 구분 불가 | 정기 테스트/전원감시/산업용 단선 감지 업그레이드 필요 |
| 인터넷 끊김 | MQTT disconnect/heartbeat timeout | Windows 감시 유지, outbox DB, 로컬 영상 감시 및 선택 저장, remote OFFLINE |
| 서버 재부팅 | 연결 오류 | backoff 재접속, retained freshness 검증, 과거 command 재실행 금지 |
| 영상 끊김 | 3초 stale / 10초 offline | 타임스탬프·카메라 장애 표시, 재연결 |
| 콘센트 실패 | polling timeout/명령 실패 | output UNKNOWN, 제어 실패, 자동 ON 금지 |
| DB/디스크 부족 | 오류/80% 한도 | 저우선 영상 먼저 정리, 실패 알람, 이벤트 metadata 우선 |
| 앱 종료/알림 거부 | token 또는 권한 상태 | 운영자 확인, 별도 현장 경보 유지 |
| 정전·복전 | 모든 상태 재조회 | 자동 재가동 하지 않음; 콘센트 자체 복전 정책 실검증 |
| Windows GUI 비정상 종료 | 작업 스케줄러/감시 tick | 재실행, 기존 명령 unknown 처리, 재전송 금지 |

### 13.2 보안

- 서버 HTTPS TLS 1.2 이상, 유효 인증서 확인, self-signed trust bypass 금지. MQTT TLS 인증서 검증, device별 고유 credentials(또는 조직 정책상 mTLS), topic ACL. 모의 계정은 운영 서버에 배포 금지.
- 로그인 password hash Argon2id 또는 bcrypt, access token 단기(예: 15분), refresh rotation 및 revoke, 계정별 device ACL. 비밀번호 5회 실패 제한/백오프, API rate limit.
- 토큰 발급/시간/권한 체크는 서버에서 강제. Windows는 자기 장치와 session 대상 cmd만 실행, local physical enable/remote_on 별도 검사.
- 관리자 명령 감사 로그 및 제어 사유 보존, 변경 이력 삭제 정책 관리. FCM은 사용자 식별 후 authorized device subscribers만. 로그 및 HTTP URIs에 비밀 토큰·비밀번호·영상 접근 정보 미기록.
- 필수 최소 포트만 노출, DB/MQTT 관리 인터페이스 내부, 비밀번호 인증 SSH 최소화, OS 및 패키지 보안 업데이트.
- 카메라는 필요한 챔버 영역만 촬영, 마이크 기본 비활성. 접근자 제한, 보존일 설정, 관리자 동의 및 현장 개인정보/회사 정책 검토.
- App은 서버 TLS 기본 확인, Android Keystore-backed 저장, refresh token 평문 로그 금지, 디버그용 cleartext 연결 운영 앱 금지.
- Git .gitignore: .env, 실제 config, *.pem, *.key, google-services.json(사내 정책에 따라 별도 공급), service-account.json, *.jks, *.keystore, build/dist, *.db, recordings, logs, .venv, __pycache__, Gradle cache. 실제 키 및 민감 파일 커밋 이력 확인.
- 영상 upload MIME/size/sha256 검사 및 path traversal 방지. 200MiB/clip 기본 limit(설정), upload timeout/속도 제한. 미인증 요청 및 장치간 무단 조회 테스트.
- 회사망 정책, AWS/서버 방화벽 및 FCM 인터넷 사용 가능 여부는 현장 담당자와 검증. 공인 IP/실제 자격증명을 문서에 넣지 않는다.

## 14. Repository 및 개발 환경

### 14.1 초기 폴더

```text
Chamber_Leak_Monitor/
├── AGENTS.md                 # 본 문서 준수 지시 및 build/test 규칙
├── README.md
├── VERSION
├── .gitignore
├── docs/
│   ├── SPEC.md               # 본 문서 복사
│   ├── IMPLEMENTATION_PLAN.md
│   ├── HARDWARE_CHECKLIST.md
│   ├── DEPLOYMENT.md
│   ├── TEST_REPORT.md
│   └── CHANGELOG.md
├── protocol/
│   ├── schemas/              # serial/status/event/command/ack JSON Schema
│   ├── fixtures/             # 정상/CRC오류/중복/만료/복구
│   └── README.md
├── firmware/
│   ├── ChamberLeak.ioc
│   ├── Core/
│   ├── Drivers/
│   ├── tests/
│   └── README.md
├── windows_client/
│   ├── app/
│   │   ├── main.py
│   │   ├── core/
│   │   ├── ui/
│   │   ├── workers/
│   │   ├── adapters/        # serial, mock, tapo, camera
│   │   ├── protocols/
│   │   └── storage/
│   ├── config.example.yaml
│   ├── requirements.in
│   ├── requirements.lock.txt
│   ├── tests/
│   ├── scripts/
│   └── chamber_monitor.spec
├── ubuntu_server/
│   ├── app/
│   │   ├── main.py
│   │   ├── api/
│   │   ├── auth/
│   │   ├── mqtt/
│   │   ├── video/
│   │   ├── notifications/
│   │   ├── models/
│   │   └── services/
│   ├── migrations/
│   ├── deploy/              # systemd, preflight/install/migrate/backup/verify
│   ├── requirements.lock.txt
│   ├── compose.yaml         # 선택 개발용
│   ├── Dockerfile
│   ├── nginx/
│   ├── mosquitto/
│   ├── .env.example
│   └── tests/
├── android_app/
│   ├── gradlew / gradlew.bat
│   ├── gradle/
│   ├── settings.gradle.kts
│   ├── app/
│   └── README.md
└── integration_tests/
    ├── simulator/
    ├── fixtures/
    └── README.md
```

### 14.2 개발 도구 및 명령

Windows (프로젝트 생성 후 README의 실제 명령과 일치시키기):

```powershell
cd windows_client
py -3.10 -m venv .venv
.\.venv\Scripts\Activate.ps1
python -m pip install -r requirements.lock.txt
python -m pytest -q
python -m app.main --mode simulator
pyinstaller chamber_monitor.spec
```

Ubuntu 20.04 (운영 기본 native; 개발 전 승인된 Python 3.10 런타임 및 테스트 DB 준비). 로컬 개발 환경에서 예시:

```bash
cd ubuntu_server
/path/to/approved/python3.10 -m venv .venv
.venv/bin/python -m pip install -r requirements.lock.txt
.venv/bin/python -m pytest -q
# 비밀 없는 개발용 설정 또는 별도 테스트 DB/Mock FCM 설정 후
.venv/bin/python -m uvicorn app.main:app --host 127.0.0.1 --port 8000
```

운영 서버의 실제 설치는 8.4장 preflight → 승인 → install/migrate/verify → systemd 방식. Compose 명령은 Focal 운영 서버에 강제하지 않고 지원되는 개발 호스트에서만 선택 실행.

Android (SDK 및 Firebase 개발 프로젝트 설정 후):

```powershell
cd android_app
.\gradlew.bat testMockDebugUnitTest
.\gradlew.bat assembleMockDebug
# Firebase live 설정 및 실제 장치 연결/개발자 모드 허용 후:
.\gradlew.bat assembleLiveDebug
.\gradlew.bat installLiveDebug
adb devices
adb shell getprop ro.build.version.sdk
```

위 명령은 구현 후 성립하도록 Codex가 프로젝트/스크립트를 구성할 계약이며 이미 실행한 결과는 아님. Firebase 미설정 시 debug Mock 플래버 제공(실제 Push 비활성). STM32는 CubeMX 설치 또는 .ioc 생성 수단이 필요할 수 있어 자동 생성 소스의 라이선스/경로 확인. CubeIDE로 프로젝트 첫 빌드/다운로드 후 VS Code에서 소스 유지. 도구가 설치되지 않았으면 설치 안내와 대체 빌드 방법 문서화.

## 15. 시험성적서 기준 및 인수시험

### 15.1 시험 기록 형식

| 시험 ID | 요구사항 | 장비/환경 | 조건 | 측정값/관찰 | 판정 | 시험일/시험자 | 증빙 |
|---|---|---|---|---|---|---|---|
| 예시 | SYS-01 | 시뮬레이터 또는 실물 | 명시 | 기록 | PASS/FAIL/NOT_RUN | 기록 | 로그/사진 |

시뮬레이터 PASS와 실물 PASS를 분리. 실물 전원 제어 시험은 먼저 램프 등 허용된 시험 부하에서, 펌프 실물은 모터 적합성 검증 뒤 진행한다. 배수 중단·복전·누전 위험 시험은 전기 담당자 및 운용 관리자 승인 필요.

### 15.2 시험 항목

| ID | 시험 방법 | 합격 기준 |
|---|---|---|
| TC-01 | 센서 미연결 상태에서 ST-LINK USB 연결, CubeProgrammer MCU 연결, GPIO LED 테스트 | MCU 식별, build/download 정상, 가상 COM 확인 |
| TC-02 | COM 연결 115200 8N1, STATUS 캡처 | CRC 정상, 1초 주기, version/seq/uptime 수신 |
| TC-03 | S1 실제 배출수 접촉/제거 20회 | S1만 WET 검출, DRY 복귀, 위치 일치, 누락 0 목표 |
| TC-04 | S2 동일 시험 20회 | S2만 감지, S1 정상 유지 |
| TC-05 | S1/S2 동시 물 접촉 | 두 지점 독립 incident 및 각각 복구 |
| TC-06 | 짧은 접촉/결로/노이즈 검증 | 300ms 미만 단속 WET 조건은 debounce 필터, 실제 연속 감지 시험 결과 기록 |
| TC-07 | 실제 배출수 종류별 감지, 바닥 경사/검출 높이 확인 | 목표 누수량에서 반복 검출; 정제수 미검출 시 센서 변경 |
| TC-08 | USB 분리 후 10초 대기 및 재연결 | 5초 내 UNKNOWN/COMM_LOST 표시, 기존 WET incident 유지, 자동 재연결 |
| TC-09 | CRC 오류/일부분 프레임/512B 초과/seq 중복 fixture 주입 | 무효 프레임 무시, 오류 로그, 다음 정상 프레임 재동기화 |
| TC-10 | Windows 정상 상태/누수/ACK/복구 화면 | 색상+텍스트 정확, ACK가 센서 상태를 바꾸지 않음 |
| TC-11 | C320WS 전원 또는 Wi-Fi 분리/재연결 | stale/offline 표시, 자동 복구, 센서 처리 지연 없음 |
| TC-12 | 정상망에서 누수 20회 → Ubuntu Event/FCM | timestamp 기록, 5초 이내 목표 충족률 보고, 중복 incident 없음 |
| TC-13 | Android foreground/background/잠금/Doze/알림 권한 거부/강제 종료 | 허용 상태에서 시스템 알림, 제한 상태의 안내/미수신 위험 확인 |
| TC-14 | 이벤트 ACK 및 재알림 | ACK 이전 일정 재통보, ACK 이후 종료, 누수 표시 유지, 중복 푸시 방지 |
| TC-15 | 인터넷 분리 후 누수/복구, 재접속 | 로컬 감시/선택 녹화 지속, outbox event 재전송·ACK, 최신 상태 역전 없음 |
| TC-16 | 관리자 앱에서 실시간 영상 보기(외부 LTE/5G 포함) | 인증된 프레임/시각, 3~5fps 목표, 지연 기록, 종료 시 전송 중지 |
| TC-17 | 이벤트 전후 영상 (저장 옵션 ON 시험) | 이전 10초/이후 60초 목표, MP4 앱 재생, 시간/센서 표시, partial 처리 |
| TC-18 | 안전한 시험 부하로 ON/OFF 20회 | 실제 readback 일치, 제어 결과와 감사 기록 일치, 중복 0 |
| TC-19 | plug API timeout/readback mismatch 주입 | UNKNOWN 또는 FAILED, 성공 표시 금지, 자동 ON/재시도 없음 |
| TC-20 | WET/UNKNOWN 상태에서 ON 명령 | Windows/API 모두 거부, 실제 출력 불변 |
| TC-21 | 만료/중복/잘못된 session_id cmd 전달 | 출력 변경 없음, 결과 EXPIRED/REJECTED/기존 ACK |
| TC-22 | Viewer/타 장치 접근 권한 테스트 | 제어 차단, 영상/이력 무단 접근 불가 |
| TC-23 | 서버/PC 재시작 또는 제어 중 프로세스 kill | 이전 명령 재실행 금지, readback 재동기화, UNKNOWN 이력 |
| TC-24 | 디스크 용량 한도, 로그 5MiB 초과 | 회전/정리, 오류 명시, metadata 보존 우선 |
| TC-25 | Windows 부팅/로그인, 중복 실행 | 자동 시작 및 복구, 단일 instance |
| TC-26 | 72시간 Aging(센서/영상/서버/앱) | 감시 중단 없음 목표, 메모리/CPU/디스크 추이 기록 |
| TC-27 | 4주 Aging(현장 권장) | 검출 성능·부식·결로·연결 장애·로그 점검, 불량 조치 기록 |
| TC-28 | 복전 정책 검증(승인된 시험 부하) | 콘센트 전원 복귀 상태 기록·안전 승인, SW 자동 변경 없음 |
| TC-29 | 실제 펌프 연결 전 안전 점검 | 정격/기동전류/접지/누전차단/건조 설치 및 현장 승인 완료 |
| TC-30 | 실제 펌프 수동 제어(승인 후) | 배수 중단 위험 검토, 실제 ON/OFF readback, 물 유입·배수 상태 확인 |
| TC-31 | 12V 2A 어댑터 및 SEN0454 각 채널 접점 검증 | 극성/전압 적합, 색상 실제 기록, 전원 회로와 접점 분리, GPIO 0/3.3V 확인 |
| TC-32 | N604SR WAN/LAN 및 DHCP 예약, C320WS/P110M Wi-Fi 재연결 | IP 충돌 없음, PC에서 서비스 접근 가능, 포트포워딩 불필요 |
| TC-33 | C320WS stream1/2 VLC 및 Program RTSP 10분 이상 | 유효한 실제 해상도/fps/인증 확인, RTSP credential 미노출, 프레임 stale 검증 |
| TC-34 | microSD 미삽입, event_recording_enabled=false | 실시간 PC/앱 영상 정상, 사건 메타데이터 저장, 영상 파일/업로드 없음 |
| TC-35 | P110M 로컬 제어 시험(승인된 시험부하, WAN 분리) | 실제 인증 및 readback 결과, WAN 장애 시 로컬 기능 범위 기록, 실패 시 Mock 유지 |
| TC-36 | 공유기·카메라 전원 차단 및 복구 / Wi-Fi 신호 저하 | 장치별 장애 명시, 센서 USB 감시는 유지, 자동 재연결, LAN 대안 시험 |
| TC-37 | P110M OFF 상태에서 나머지 장치 확인 (시험부하) | NUCLEO/센서/카메라/N604SR/노트북 전원 및 감시 유지 |
| TC-38 | 실제 배출수, 센서 전원 OFF/접점 단선/장시간 방치 | 미검출 한계 기록, 무전압 저전류 접점 반복 검증, 독립 안전대책 확인 |
| TC-39 | Ubuntu 20.04 preflight 및 보안/기존 서비스 점검 | ESM 및 승인된 runtime/DB/broker 패치 확인, 충돌 미발생, 미충족 시 배포 중단 |
| TC-40 | Relay API/worker systemd 재기동 및 서버 재부팅 | 자동 시작, health 정상, DB 이벤트/FCM outbox 보존, 명령 재실행 없음 |
| TC-41 | 외부망 443/8883 TLS 및 포트 점검 | 인증서 검증 성공, DB/API 내부 포트 외부 접근 차단, 장치 ACL 정상 |
| TC-42 | Galaxy S25 실기기 APK 설치, 실행, 화면 회전 및 큰 글꼴 | API 35+ 정상, 시스템 bar/IME 중첩 없음, 화면 UI 정상 |
| TC-43 | Android 15/API35 및 Android16/API36 emulator 빌드/시험 | 로그인·상태·영상·제어 Mock 정상 실행, API 34 설치 불가 의도 확인 |
| TC-44 | Galaxy Wi-Fi/5G 전환 및 잠금/Doze/절전/알림권한 거부 | 조건별 알림 및 재접속 검증, 제약 표시, 지연/실패 기록 |
| TC-45 | Galaxy → Ubuntu → Windows → P110M 모의 또는 승인 시험부하 | command_id와 readback 일치, 중복/만료 차단, 실제 성공/UNKNOWN 구분 |
| TC-46 | Windows가 서버 장애 중 WET/DRY 이벤트 저장 후 복구 | outbox 이력 동기화, 최신 상태 보존, 이전 제어 재실행 없음 |
| TC-47 | 앱 release 빌드/서명/재설치·업데이트 | 서명 검증, 비밀 미포함, 토큰 및 알림 권한 재확인, 실제 배포 APK 기록 |
| TC-48 | Windows 로그인/로그오프·절전·재부팅 및 자동 복구 | 운영 모드에서 무인 감시 요구 충족 여부 확인, 불충족 시 제약/서비스 분리 |
| TC-49 | Mock W fixture(45.2, 0.0, null, 잘못된 단위/NaN/음수) | 유효 0W 보존, 변환 정확, 오류값 무효, 출력/계측 품질 독립 |
| TC-50 | P110M 실제 에너지 API 및 Tapo 앱/기준 전력계 비교(승인 시험부하) | Python 3.10 호환 lock, 실측 W 성공, 조회시점/오차/버전 기록 |
| TC-51 | Windows → MQTT → DB → REST/WS → Android 전력 변경 | 같은 W·품질·시각 전달, 정상망 최대 5초 송신 주기 목표 |
| TC-52 | 에너지 API timeout, 계측 갱신 중단 및 WAN/WS 끊김/복구 | -- W/STALE/UNAVAILABLE, 마지막값 별도, 0W 오표시/역전 없음 |
| TC-53 | P110M OFF readback 성공·전력 미확인 및 ON+0W | 제어 성공은 readback, 추정 운전과 실제 출력·전력 분리 |
| TC-54 | 선택 kWh/V/A capability 유무 및 기간 | 지원 확인 필드만 표시, 단위·기간 정확 |
| TC-55 | Windows/Relay Python 3.10 새 venv 재현 | interpreter/lock 설치, pip check/pytest 성공, 공인 운영 보안 승인 별도 |

### 15.3 시험 계측 및 로그

멀티미터로 접점 도통 및 전원전압 확인(AC 설비 측정은 전기 담당자). Windows 장치 관리자 스크린샷, 시리얼 로그/CRC 통계, MQTT broker 로그/서버 DB, 스마트폰 화면 녹화 또는 FCM 타임라인, 영상 frame 타임스탬프(Windows 수신 시각), 콘센트 readback 및 소비전력 값으로 증거 확보. MCU uptime과 PC/server/app UTC 시각을 함께 기록하여 지연 측정. FCM OS 상태별 시험 결과는 평균/P95 및 최대값, 실패 횟수 기재. 5초 목표 미달이면 원인분석 및 개선; 목표를 실측 없이 보장치로 기록하지 않음.

Aging 중 CPU/memory/GPU/카메라 fps, queue/DB outbox 수, 디스크 사용량, serial CRC/error, heartbeat gap을 1분 주기 기록. 비정상 종료/복구 횟수 및 알람 누락 분석.

## 16. 구현 순서 및 배포

| 단계 | 작업 | 완료 기준 |
|---|---|---|
| M0 | 장비 확인 및 Mock 공통 schema/fixture 작성 | 사용 보드/핑맵 확인, Simulator mode, 테스트 기반 |
| M1 | STM32 CubeMX/펌웨어 및 USB serial parser | TC-01/02/08/09, 실물 없으면 NOT_RUN |
| M2 | Windows GUI + local DB + 센서/RTSP 카메라 | Mock 및 실물 sensor/영상 동작, local 알람/로그 |
| M3 | PowerAdapter 및 권한/제어 상태 | Mock/안전 시험 부하에서 readback, timeout/dedup 및 실측 W, TC-49/50/53 |
| M4 | Ubuntu 20.04 Relay MQTT/API/DB/outbox 및 native 배포 | ESM/preflight, systemd 설치, TLS, dedup/stale/권한 시험 |
| M5 | Galaxy S25 이상 Android 로그인/홈/알람/이력/제어 | API 35/36 mock 빌드, 실제 Firebase 설정 후 실기기 Push 검증, 전력 상태 TC-51/52 |
| M6 | RTSP/세션 relay 및 선택 녹화 통합 | 외부망 영상, 선택 저장 ON일 때 사건 파일 확인 |
| M7 | 장애시험, 배포, Aging | TC 표 기록, build artifact 및 운영 인수인계 |

예상 일정은 개발자 1명 기준 약 4~6주(장비 수급·FCM 계정 설정·실물 검증에 따라 변경)이며, 4주 Aging은 별도 시간이 필요할 수 있음.

### 16.1 Windows 배포

- Python virtualenv로 먼저 설치/실행 확인 후 PyInstaller onedir x64 패키지 권장. Python 미설치 Windows 테스트 환경에서 실행 파일, Qt plugins, OpenCV/FFmpeg(필요 시), serial driver 확인.
- 작업 스케줄러: 사용자 로그인 후 자동 시작, 실패 시 재시작 정책. tray 최소화, 중복실행 mutex. 로그오프 전에도 24시간 운용해야 할 경우 Agent를 Windows Service로 분리하고 GUI 별도 프로세스(P1에서 시험; 서비스 계정의 네트워크 접근·credential 저장소·RTSP/FFmpeg 실행 권한 확인).
- Windows 절전/USB 선택적 절전 정책은 IT 관리자 승인 후 설정. 실험 PC 자동 업데이트 및 재부팅 정책도 검토. 운영자 로컬 비상 대응 절차.
- 설정 및 DB/로그 경로는 실행 폴더와 분리. 기존 configuration 유지, 업그레이드 시 DB schema migration 및 백업.

### 16.2 Ubuntu 20.04 Relay 배포

- 8.4장 native/systemd 기준을 적용. 기존 공인 IP/도메인/Nginx/DB 서비스 조사, ESM 및 패치 상태 확인, 기존 업무 서비스 보호. 보안 승인 전 공인 서비스 오픈 금지.
- 새 별도 서비스 계정/경로/DB/ACL, 승인된 Python 3.10 런타임, 가상환경 및 lock 설치. 환경변수/secret 준비, DB migration 및 백업/롤백 확인. 설치 후 systemd enable 및 health test.
- 기존 Nginx에 독립 가상호스트를 등록하고 nginx -t 성공 후 승인된 reload. 인증서 갱신, 443 및 MQTT 8883 통신, 내부 DB/API 비공개 확인.
- `journalctl` 및 /healthz /readyz, daily DB dump 및 월간 복원 검증. FCM 프로젝트/자격증명은 사용자 계정에서 생성하고 서버에만 보관.
- 업데이트 server backward compatible schema → Windows → Android → 필요 시 MCU. 롤백 릴리즈 유지, 실제 운영 DB 변경 전 승인.

### 16.3 Android 배포

- Debug APK는 실제 단말에서 시험. 운영 APK는 release 서명, keystore/비밀번호 별도 관리 및 사내 배포 정책 준수. 앱 설치/업데이트 후 알림 권한과 FCM token 재등록 점검.
- 앱 설정(서버 URL, 사용자 계정) 운영자가 입력. 인증서/계정 자격증명 앱 코드에 하드코딩 금지.
- 테스트 단말 Galaxy S25 이상(Android 15+), API 35/36 에뮬레이터 및 확보된 Galaxy 실기기 필수. 이후 모델 실물 미확보 상태는 NOT_RUN으로 구분.
- 릴리즈 노트 및 알림 권한/제어 승인/복구 정책 사용자 매뉴얼 제공.

## 17. 실물 확인 항목 및 참고 자료

### 17.1 개발 시작 체크리스트

- [ ] 보유 NUCLEO-F401RE의 ST-LINK 정상 인식 / 펌웨어 다운로드 / VCP COM Port 확인 (과거 보드 연결 이슈가 있었으므로 먼저 확인)
- [ ] NUCLEO 실제 보드 revision, USB 커넥터 및 기본 solder bridge 상태 확인
- [ ] SEN0454 2개 수령, 해당 revision 전선 색/COM/NO/NC, 무전압 및 최소 접점 부하 확인
- [ ] 센서 전원/릴레이 소비전류·안전 어댑터 정격 및 연결 단자 검증
- [ ] 실제 챔버 배출수 종류, 바닥 경사/센서 위치, 검출 높이/최소 누수량, 결로·오염 조건 시험
- [ ] 펌프 제품명/명판 전압·전류·W·HP, 기동전류 및 복전 상태 검증
- [ ] 펌프 정지가 누수 확대를 막는지/반대로 침수를 증가시키는지 원인별 대응 절차 및 승인
- [ ] P110M 국내 모델·KC 및 펌프 부하 정격 확인; 실제 펌웨어 local API 호환성 확인
- [ ] 별도 접지 및 누전차단/건조 위치, 현장 담당자 승인; 필요 시 전자접촉기 대안
- [ ] N604SR WAN 승인/2.4GHz SSID/DHCP 예약, C320WS 카메라 계정·RTSP stream1/2·실제 fps 및 LAN 대안, PC 유선 및 외부 방화벽 확인
- [ ] 기존 12V 2A 정전압 어댑터 극성 및 전압·절연·DC 잭 확인; C320WS와 N604SR 동봉 어댑터 별도 사용
- [ ] Ubuntu 20.04 OS 및 ESM/patch 상태, 공인 IP/도메인, 인증서, 기존 Nginx/DB/broker/포트, 승인된 Python 3.10 런타임과 저장 공간
- [ ] Galaxy S25 실기기 Android/One UI 버전, Android API35/36 SDK/JDK17/Gradle 환경, Firebase 계정 및 APK 설치 권한
- [ ] FCM 프로젝트/사내 Android 배포 방식 및 관리자 계정/권한 정책
- [ ] 정상/장애 시험 및 Aging 기록, 안전 검증 전 real_power_enabled=false 유지

### 17.2 참고 링크 (제조사/공식 개발 문서)

- ST NUCLEO-F401RE: https://www.st.com/en/evaluation-tools/nucleo-f401re.html
- ST UM1724 Nucleo-64 user manual: https://www.st.com/resource/en/user_manual/dm00105823.pdf (핀맵, VCP/bridge)
- ST-LINK 드라이버: https://www.st.com/en/development-tools/stsw-link009.html
- STM32CubeProgrammer: https://www.st.com/en/development-tools/stm32cubeprog.html
- STM32CubeIDE: https://www.st.com/en/development-tools/stm32cubeide.html
- SEN0454 국내 구매: https://www.devicemart.co.kr/goods/view?no=14761098
- SEN0454 Mouser 제품 개요(전선 색상 상충): https://www.mouser.com/pdfDocs/Product-Overview-DFRobot-SEN0454.pdf
- DFRobot SEN0454 제조사 사양: https://www.dfrobot.com/product-2316.html
- Tapo P110M 국내 제품: https://www.tp-link.com/kr/home-networking/smart-plug/tapo-p110m/
- Tapo P110M 국내 비교(모터 별도 정격): https://www.tp-link.com/kr/compare/?productIds=72486%2C59202&typeId=5258
- Tapo C320WS: https://www.tp-link.com/kr/home-networking/cloud-camera/tapo-c320ws/
- Tapo 카메라 계정: https://www.tp-link.com/kr/support/faq/2790/
- Tapo RTSP/ONVIF FAQ: https://www.tp-link.com/kr/support/faq/4465/
- ipTIME N604SR 공식: https://iptime.com/products/839?pd=1
- Python 지원 상태: https://devguide.python.org/versions/
- python-kasa 패키지 Requires-Python: https://pypi.org/project/python-kasa/
- TP-Link 에너지 기능 안내: https://www.tp-link.com/kr/support/faq/3490/
- python-kasa 지원 목록: https://python-kasa.readthedocs.io/en/stable/SUPPORTED.html
- python-kasa P110M 호환 사례: https://github.com/python-kasa/python-kasa/issues/1696
- pyserial: https://pyserial.readthedocs.io/
- Qt for Python: https://doc.qt.io/qtforpython-6/
- FastAPI: https://fastapi.tiangolo.com/
- Ubuntu ESM: https://ubuntu.com/security/esm
- Docker 공식 지원 OS: https://docs.docker.com/engine/install/ubuntu/
- Samsung Galaxy S25 공식 스펙: https://images.samsung.com/is/content/samsung/assets/us/business/mobile/phones/galaxy-s25/02052025/S25_Series_B2B_Spec_Sheet_HRc.pdf
- Android AGP/SDK 호환: https://developer.android.com/build/releases/about-agp
- Android Play target 정책: https://developer.android.com/google/play/requirements/target-sdk
- Android 15 UI 및 동작 변경: https://developer.android.com/about/versions/15/behavior-changes-15
- Mosquitto: https://mosquitto.org/documentation/
- Firebase FCM Android 우선순위: https://firebase.google.com/docs/cloud-messaging/android-message-priority
- Android 알림 및 Android 14 정책: https://developer.android.com/develop/ui/compose/notifications/create-notification / https://developer.android.com/about/versions/14/behavior-changes-14
- MediaMTX WebRTC(고도화): https://mediamtx.org/docs/read/webrtc
- MediaMTX RTMP/RTMPS(고도화): https://mediamtx.org/docs/publish/rtmp-clients

### 17.3 Codex에 전달할 첫 실행 지시문

```text
첨부한 Chamber_Leak_Monitor_NUCLEO_F401RE_Codex_Spec_v2.2.md를 전체 읽고
그 문서를 기준으로 통합 프로젝트를 개발해줘.

1. 기존 작업 폴더 및 Git 상태를 조사하고 기존 코드가 있으면 보존해.
2. docs/IMPLEMENTATION_PLAN.md에 요구사항 ID, 우선순위, 구현 순서, 위험 및 테스트 계획을 먼저 작성해.
3. protocol/schemas와 fixtures, Simulator/Mock으로 Windows 관제 프로그램부터 실행되게 만들어.
4. NUCLEO-F401RE의 CubeMX .ioc 및 HAL C 펌웨어를 생성해. PA10/D2, PB3/D3 외부 4.7kΩ Pull-up 및 GPIO,
   USART2 VCP 115200, CRC frame, 50ms sampling/300ms WET/3s DRY 정책을 적용해.
5. Windows 프로그램에서 시리얼, PowerAdapter(P110M), C320WS RTSP, MQTT, DB를 독립 Worker로 구현해.
   네트워크는 N604SR 2.4GHz 및 DHCP 예약, 노트북 LAN 연결을 기본으로 하고 microSD는 사용하지 않아.
   영상은 실시간 감시 기본, 증거 저장 기능은 별도 활성화 옵션으로 구현해.
6. 기존 공인 IP Ubuntu 20.04 LTS Relay 서버는 native systemd 기준으로 설치/서비스 파일 및 preflight/backup/rollback를 작성해. ESM 및 기존 사용자 서비스 확인 전 실제 공인 배포하지 마.
   FastAPI/Mosquitto/PostgreSQL/Nginx 및 FCM을 구현하고 PC/앱 연결 및 요청→실제 readback 경로를 검증해.
   Galaxy S25 이상(Android 15+) 앱은 Kotlin/Compose, minSdk 35, compile/target 36, JDK17, 실제 S25 알림 시험 기준으로 구현해. Mock APK와 실제 서버용 APK를 구분해.
7. 실제 펌프 제어는 기본 비활성화하고 모든 전원 명령은 먼저 Mock으로 검증해.
8. 장비가 연결되지 않아도 Simulator mode로 알람, 실제 출력 확인 ACK, 영상/장애 이력을 시험할 수 있게 해.
9. 각 단계에서 unit/integration build/test를 수행하고 docs/TEST_REPORT.md에 실제 결과를 기록해.
10. 설치 환경/계정/실물 보드 검증이 필요한 작업은 임의의 IP·비밀·시험 결과를 만들지 말고
    NOT_RUN 및 사용자 확인 항목으로 정리해.

Windows와 Relay Python은 3.10으로 고정하고 P110M 실측 W/계측 품질/시각을 앱까지 전달해.
18장 구성별 독립 프롬프트를 사용해 단계별 완료 후 이동해.

우선 M0~M2 완료 및 Windows Simulator 실행을 목표로 해. 이후 M3~M7을 순차 진행해.
각 단계에서 다음 단계로 넘어갈 수 있는 실제 시험 결과 및 남은 NOT_RUN 항목을 보고해.
사용자 확인이 필요한 실제 도메인/SSH/ESM/DB/FCM/펌프 승인/실기기 사항은 임의 결정하지 마.
```



## 18. VS Code + Codex 단계별 개발 요청 프롬프트

### 18.1 사용 순서 및 작업 규칙

1. 빈 Git 프로젝트 또는 기존 프로젝트의 루트를 VS Code에서 연다. 본 파일을 루트 또는 docs/SPEC.md에 복사하고 원본 문서를 보존한다.
2. Codex 채팅에서 아래 18.2의 공통 준비 프롬프트를 실행한다. 공통 계약 및 테스트 fixture가 생성되면 18.3~18.6의 프롬프트를 **한 단계씩 복사**하여 실행한다. 각 요청은 별도 Codex 세션에서도 사용할 수 있다.
3. 단계마다 실제 빌드·시험 결과와 미검증 사항을 확인한다. 펌웨어 실물이 없어도 Mock PC로 진행 가능하지만 실물 검증은 남겨둔다. 다음 구성은 앞 구성의 protocol/schemas와 fixture를 그대로 읽어 사용한다.
4. 마지막 18.7 통합 프롬프트로 전체 경로를 시험한다. 실제 SSH 접속·공인 서버 변경·모터 구동·실기기 설치에는 사용자 승인 및 환경 확인이 필요하다. Codex가 실물 시험을 수행하지 못하면 NOT_RUN으로 남겨 사용자 시험 절차를 제공한다.

| 실행 순서 | 프롬프트 | 단계 | 다음 단계에 전달할 핵심 산출물 |
|---|---|---|---|
| 0 | 공통 준비 | M0 | JSON schema, CRC fixture, 공통 ID/상태 계약 |
| 1 | STM32 펌웨어 | M1 | .ioc, HAL C, HEX/BIN, 실제 시리얼 시험 기록 |
| 2 | Windows 프로그램 | M2~M3 | PySide6 GUI, Mock/장비 어댑터, MQTT/영상 클라이언트, Python 3.10 lock |
| 3 | Ubuntu Relay | M4 | API/OpenAPI, MQTT, DB/FCM, 배포/복구 절차 |
| 4 | Android 앱 | M5 | Galaxy S25 호환 mockDebug/live APK 빌드 및 알람 시험 |
| 5 | 시스템 통합 | M6~M7 | 영상/제어/전력/알람 E2E 시험, 운영 배포 산출물 |

각 프롬프트는 역할, 입력, 구현 순서, 완료 조건을 포함한다. 실제 환경에 없는 SDK/툴을 임의 설치하거나 운영 PC/서버의 방화벽을 변경하지 말고 먼저 확인한다. 전체 작업을 자동화할 수 없는 경우에도 실제 생성된 소스와 재현 가능한 명령을 제공한다.

### 18.2 [프롬프트 0] 공통 개발 환경 및 계약 준비 (M0)

```text
너는 이 프로젝트의 수석 SW 아키텍트이자 구현 담당자야.
작업 폴더의 Chamber_Leak_Monitor_NUCLEO_F401RE_Codex_Spec_v2.2.md
(또는 docs/SPEC.md의 Rev.2.2)를 정독하고 M0 단계만 구현해줘.

1. 현재 디렉터리, Git 변경 사항, 기존 소스 및 사용자 설정을 먼저 조사해.
   기존 코드를 덮어쓰거나 초기화하지 말고 변경 충돌은 알려줘.
2. 14장 구조 및 docs/IMPLEMENTATION_PLAN.md, HARDWARE_CHECKLIST.md,
   TEST_REPORT.md, CHANGELOG.md를 작성해. 요구사항 ID와 TC를 연결해.
3. firmware, windows_client, ubuntu_server, android_app, integration_tests를 구분해.
   실제 폴더가 존재하면 기존 구조를 우선 존중하고 차이를 문서화해.
4. protocol/schemas에 UART, MQTT status/event/event ACK/command/power ACK,
   video request, REST/WS 응답 schema를 버전 관리해.
   protocol/fixtures에 정상, WET, DRY, UNKNOWN, CRC 오류, overflow, seq wrap,
   중복/만료 명령, meter VALID 45.2W, VALID 0W, null/STALE/UNAVAILABLE/
   UNSUPPORTED/UNKNOWN, ACK 전력 미확인, 출력을 바꾸지 않는 오류 등을 넣어.
   정확한 CRC-16/CCITT-FALSE 테스트 벡터 및 512B 제한을 확인해.
5. power 객체의 watts/meter_quality/meter_observed_at/last_watts를
   9.1.1장대로 정의해. optional kWh/V/A는 검증된 capability 조건으로.
   Windows가 유일한 현장 제어 주체이며, 센서 GPIO 프로토콜과 전력을 분리해.
6. Windows/Relay Python은 무조건 3.10.x로 지정해. 각 OS의 lock을 별도 검증하고
   interpreter/의존성 버전 및 보안 상태를 기록해. 지원 종료 공인배포 조건은 7.1장 준수.
   3.10 외 다른 버전으로 몰래 대체하지 마. 미설치면 설치 절차와 NOT_RUN 기록.
7. 모든 Mock/Simulator 구동은 실제 하드웨어 명령·실제 FCM과 분리해.
   실제 계정/주소/비밀 사용 금지. sample config에 placeholder만 사용.
8. JSON schema validation/CRC fixture 검증을 실제 실행하고 결과 기록.
   모든 서비스가 소비하는 계약을 protocol/README.md로 정리해.
9. 완료 보고: 생성/변경 파일, 실행 명령 및 결과, 미결 사항, M1 진입 가능 여부.
   이번 단계는 실물 펌프 구동이나 서버 배포를 하지 마.
```

### 18.3 [프롬프트 1] NUCLEO-F401RE STM32 펌웨어 구현 (M1)

```text
너는 STM32 HAL C 임베디드 펌웨어 개발자야.
Rev.2.2 사양서의 3~6장, 12장, 15장 및 protocol/schemas, fixtures를 읽고
firmware/ 범위의 M1을 구현해줘. M0 미완이면 필요한 계약부터 정리해.

[개발 환경]
- NUCLEO-F401RE, STM32F401RETx, STM32CubeMX/CubeIDE, VS Code + Codex,
  STM32CubeProgrammer/ST-LINK VCP. 기존 .ioc가 있으면 보존하고 검토해.
- 컴파일러 및 HAL 버전 기록. CubeMX 자동 생성 파일은 USER CODE 영역 또는
  별도 모듈로 수정하며 생성 파일을 실제 생성했다고 허위 보고하지 마.
- CubeIDE 또는 설치되어 검증된 arm-none-eabi-gcc 기반으로 빌드해.
  도구가 없다면 프로젝트 생성 방법과 .ioc 설정을 상세 안내하고 NOT_RUN.

[하드웨어 및 초기화]
- SEN0454 2개는 별도 승인된 DC12V 전원, 무전압 접점만 GPIO에 연결.
  PA10(D2)/PB3(D3) 외부 4.7kΩ 3.3V pull-up, 접점 공통 GND.
  접점/핀맵은 4장 실물 확인 조건 준수. 12V를 MCU 입력에 인가하지 마.
- USART2 115200 8N1, no flow control, ST-LINK VCP.
  PA5 LD2, PB5 선택 부저(구동회로 승인 시). PB3의 SWO 충돌 확인.
  초기 UNKNOWN, 실제 센서 극성은 검증 후 config로 확정.
- SYS Serial Wire, 보드 클럭 검증. watchdog 약 2초 충족 여부 측정.

[구현 순서]
1. leak_sensor.c/h: 독립 S1/S2 raw input, UNKNOWN/DRY/WET 상태,
   50ms sampling, WET 300ms / DRY 3초 연속 debounce,
   uint32 tick wrap-safe, GPIO 증거와 상태 분리.
2. serial_protocol.c/h: BOOT/EVENT/STATUS, 1초 STATUS, 즉시 EVENT,
   seq/uptime/fw/overflow 포함. CRC-16/CCITT-FALSE ASCII 123456789=29B1.
   @JSON*CRC4 CRLF, 512B 제한, bounded queue, busy/overflow 대책.
3. alarm_indicator.c: WET LD2 250ms toggle, DRY 1초 toggle, UNKNOWN 별도
   식별; 센서/통신 작업을 막지 않는 nonblocking 동작.
4. watchdog_service.c: 정상 루프 진행 검증 후 IWDG refresh.
   오류 및 재부팅 후 BOOT/UNKNOWN부터 상태 복구. MCU는 펌프 제어하지 않아.
5. HAL main의 scheduler/tick 통합. 장시간 HAL_Delay 및 무한 UART 기다림 금지.
   부팅/시리얼 끊김/재연결 시 상태 정합성 유지.
6. host-side unit test: S1/S2 독립, 동시 누수, 299/300ms 경계,
   3초 DRY, noise, tick/seq wrap, crc, frame 길이, queue overflow.

[납품 및 단계 완료]
- .ioc, Core/Inc·Src, tests, README(핀맵·결선·build/flash 및 COM 확인),
  실제 빌드된 경우 .elf/.hex/.bin, compiler 출력 및 map.
- PC에서 UART frame을 수신하고 6장 fixture와 비교하는 Python 3.10 테스트
  스크립트 또는 Windows 공통 parser fixture를 제공해.
- TC-01~09, TC-31/38(실물 승인된 경우)를 TEST_REPORT에 기록해.
  실제 배출수 감지, 단선/전원 상실 검출 한계는 실물 없으면 NOT_RUN.
- 임의로 ST-LINK flash/erase를 실행하지 말고 보드/사용자 확인 후 진행해.
- 변경 파일·빌드/시험 결과·메모리 사용·NOT_RUN·M2 전달사항을 보고해.
```

### 18.4 [프롬프트 2] Windows 현장 감시·제어 프로그램 구현 (M2~M3)

```text
너는 Windows Python 3.10/PySide6 및 IoT 통신 개발자야.
Rev.2.2 사양서 4, 6, 7, 9, 10, 12~16장과 M0/M1 결과를 읽고
windows_client/를 실제 실행 가능한 프로그램으로 구현해줘.
펌웨어/실물 미준비여도 simulator로 개발·시험을 진행해.

[개발 환경]
- Windows 10/11 x64, Python 3.10.x, PySide6, pyserial, paho-mqtt,
  python-kasa, OpenCV/FFmpeg, SQLite, pytest, PyInstaller.
- requirements.in/requirements.lock.txt 작성. Python 3.10의 실제 venv에서
  패키지 Requires-Python과 호환성 확인, pip check/test.
  버전이 맞지 않으면 후보 검증 후 pin, 임의 Python 변경 금지.
- 사용자 비밀은 Credential Manager 또는 승인 저장소. RTSP/TP-Link 계정,
  MQTT credential 로그 금지. 기본 mode=simulator, real_power_enabled=false.

[1차: GUI 및 시리얼]
1. app/main.py, core/StateReducer, ui와 독립 worker/adapters/storage 구성.
   GUI는 한글 대시보드/실시간 영상/알람·제어 이력/설정/진단 로그.
   S1/S2 독립 상태, 마지막 수신시각, MCU/PLUG/CAMERA/SERVER 상태.
2. SerialWorker: COM 검색/선택/자동 재접속, UART 115200,
   512B 제한과 CRC validation, seq dedup/wrap/reset, 5초 RX timeout.
   상태 UNKNOWN/COMM_LOST, WET incident는 끊김으로 복구 처리 금지.
3. Qt UI thread를 I/O로 막지 마. signal/slot과 bounded queue,
   SQLite WAL 단일 쓰기, outbox, 로그 5MiB×10, 화면 1000행,
   CSV, 스크롤 일시정지/재개/필터, tray, single instance.
4. Simulator는 두 센서 및 CRC/통신 장애, 카메라 영상/끊김,
   콘센트 출력/전력/timeout/ACK mismatch를 개별 조작 가능하게 해.

[2차: C320WS 영상]
5. CameraWorker: N604SR LAN, 인증된 RTSP stream1/stream2, TCP,
   stale 표시/재연결, 최신 1 frame queue 및 별도 영상 전송 worker.
   PC에서 실시간 영상, fullscreen, 선택 snapshot/recording.
   microSD 및 클라우드 가입 의존 금지; 녹화 기본 OFF.
   영상이 느려져도 센서/제어 큐가 지연되지 않도록 해.
6. 서버 미준비 상태는 MockVideoTransport로 시험하고,
   10장 WSS 세션/lease/종료/프레임 제한을 구현해.

[3차: P110M 제어 및 전력 (필수)]
7. PowerAdapter/MockPowerAdapter/TapoPowerAdapter를 구현해.
   python-kasa 3.10 지원 후보 및 국내 P110M HW/FW 인증·energy feature 확인.
   실제 장비의 W 단위 확인, 원시 mW라면 정확히 한 번 환산.
   출력과 meter_quality 별도, 2초 poll, 10초 stale, 5초 이내 status 송신.
   watts=null과 0.0 구분, 마지막값·시각 별도. ON이면 특정 W가 나온다고
   가정 금지. 최초/오류/미지원/오래된 계측은 -- W로 표시해.
   Windows GUI에 소비전력(W), 계측 시각/품질, 지원 시 선택 kWh/V/A.
   추정 운전을 실제 가동 또는 배수 완료라고 표시하지 마.
8. ON/OFF는 로컬/원격 동일 직렬 큐, 사전 권한·interlock·장치 상태 확인,
   command_id/session/expiry/dedup, 영속화 → 호출 → 실제 readback → ACK.
   실제 모터 연결 전 승인된 무해 부하로만 실물 시험. 누수 자동 OFF 및
   명령 자동 재호출/복전 자동 ON 금지. ON은 복구·승인·권한 모두 확인.
9. 실제 장비 전력 기능이 미지원/실패면 Mock과 진단 로그를 유지하고
   실물 기능 완료로 표시하지 마. Tapo 공식 앱 비교 절차 제공.

[4차: Relay 연동]
10. MqttWorker TLS 8883, device ACL, LWT, heartbeat 5초, status,
    event outbox + application ACK, cmd/ACK, video request 처리.
    사양 9장 schema, meter fields 동일하게. offline 로컬 감시 및
    최신 snapshot 재전송, 과거 명령 재실행 차단. 서버 없이도 UI 동작.
11. config.example.yaml, 실제/모의 환경 분리, 입력 검증, 비밀 마스킹.
    README와 진단 메뉴에 COM/LAN/카메라/P110M/Relay 연결 절차.

[완료 기준]
- py -3.10 -m venv .venv 및 lock 설치, pytest -q,
  python -m app.main --mode simulator 실행. 가능하면 GUI 직접 smoke test.
- TC-08~11/15/18~25/31~38/45~46/48~53/55 중 해당 항목을 검증.
  45.2W, 0W, null, timeout, stale, unsupported, 출력 상태와 계측 분리,
  시리얼 장애 중 PowerWorker 유지, 영상 끊김 중 감시 유지 시험 필수.
- PyInstaller onedir x64 .spec 및 build 스크립트, EXE 빌드 성공 시 결과물,
  PC 재시작/로그인 자동 시작과 rollback 안내. 로그인 전 무인 운용
  미구현이면 명시하고 서비스 분리 옵션/제약을 기록해.
- 변경 파일/실제 실행 명령·결과/스크린샷 가능 시/미검증 항목/Relay 전달
  계약을 docs/TEST_REPORT.md 및 README에 정리해줘.
```

### 18.5 [프롬프트 3] 공인 IP Ubuntu 20.04 Relay 서버 구현 (M4)

```text
너는 Python 3.10 FastAPI, MQTT, PostgreSQL, Ubuntu 운영 개발자야.
Rev.2.2 사양서 8~10장, 12~16장, protocol/schemas,
Windows status/event/ACK fixture 및 README를 읽고 ubuntu_server/를 구현해줘.
기존 운영 Ubuntu 20.04 서버에는 직접 접속하거나 변경하지 말고,
로컬 테스트 및 배포 스크립트 작성부터 해.

[런타임/보안]
- Python 3.10.x 별도 venv, OS 기본 Python 3.8 교체 금지.
  FastAPI/SQLAlchemy/Alembic/Mosquitto client/Firebase Admin SDK에
  Python 3.10 호환 검증 및 lock, pip check, pytest.
- Python 3.10 upstream EOL 및 Ubuntu 20.04 ESM 상태 확인.
  승인된 보안관리 런타임·OS·DB/broker 패치 확인 전 공인 배포 금지.
- native systemd 기본. Docker Compose는 별도 지원 개발 환경에서 선택.
  실제 공인 IP/도메인, SSH, 방화벽/포트, 기존 DB/Nginx 서비스는 승인 필요.

[구현 순서]
1. app/main.py, app/api/auth/mqtt/video/notifications/models/services,
   .env.example, migrations. 테스트 DB 및 Mock MQTT/FCM 환경부터 준비.
2. PostgreSQL 테이블과 Alembic migration, 장치/사용자 ACL, password hash,
   access/refresh rotation, role, device token, rate limit/audit.
3. MQTT TLS 8883, device별 ACL, topic prefix chamber/v1/{device_id}/,
   QoS1 dedup, status ordering(session/state_seq), presence 및 20초 offline,
   event DB commit 후 application ACK. event/incident/outbox transaction.
4. 전력 상태 relay: power.watts/meter_quality/meter_observed_at/
   last_watts/capabilities를 schema 검증하고 device_state.payload 저장.
   출력 ON/OFF와 전력 독립, 0W와 null 구분, 오래된 update 방지,
   meter 10초 stale, heartbeat offline 처리. optional kWh/V/A는
   지원되고 검증된 값만 전달. 가짜 0W·서버 수신시각으로 대체 금지.
   GET /api/v1/devices/{id}/state + ws/state에서 동일 스냅샷 전달.
5. REST와 WS 9장 계약 구현: 사용자 인증, 목록, 상태/이벤트/incident,
   ACK/resolve, 제어 요청/결과, 영상 session/파일, FCM token, health.
   OpenAPI JSON 생성 및 API 응답 fixture 저장. state revision gap 처리.
6. 명령: 서버의 ACL/interlock 및 DB PENDING → MQTT power/cmd → ACK.
   expires_at, Idempotency-Key, session 검증, pending/unknown 결과,
   감사로그. retain false 및 offline 명령 큐 금지. Windows readback
   없이는 성공 표시 금지. 재시작 후 임의 명령 재실행 금지.
7. FCM: Firebase Admin service account 외부 secret, mock sender,
   high priority user-visible 알림, token 등록/폐기, incident dedup,
   ACK 이후 재통보 중지, 재시도·outbox 영속. 실제 사용자에게 임의 발송 금지.
8. WSS 영상: 인증된 시청 세션 TTL/lease/open/close, publisher Windows,
   viewer 앱, 최신 JPEG 유효성/크기·rate 제한, session 종료.
   장치 RTSP/계정 서버에 저장하지 마. clip 업로드는 선택 기능 기본 OFF.
9. deploy/ preflight/install/migrate/verify/backup/restore/rollback,
   systemd API 및 FCM worker, Mosquitto TLS ACL, Nginx WSS proxy 설정.
   신규 별도 서비스 계정/경로/DB, API bind 127.0.0.1, DB 외부 금지.
   root 권한 작업 분리, 기존 사이트/인증서/서비스 변경 전 dry-run 및 승인.

[완료 기준]
- 승인된 python3.10 -m venv .venv, lock 설치, pip check, pytest.
  test DB에 migration 적용 및 rollback 검증, uvicorn localhost startup,
  health/ready 및 REST/WS smoke. Docker 강제 사용 금지.
- Mock Windows로 누수/status/power 45.2W/0W/null/timeout/stale,
  event dedup, command expiry/readback/error, ACL, FCM dedup 및
  WS reconnect/권한/영상 순서 확인. TC-12/14~16/19~23/39~41/
  45~46/49~55 해당 항목 기록. 운영 미실행은 NOT_RUN.
- Android용 OpenAPI, WS fixture, mock login/권한 테스트 자료 제공
  (운영 계정 아님). 설치 README에 환경 변수, ESM/runtime 확인,
  systemd enable, nginx -t, 로그·백업·복구 절차 정리.
- 실제 서버 변경 전 사용자가 알려줄 항목과 보안 승인 gate를 정리하고
  변경 파일·명령·결과·남은 위험/NOT_RUN을 보고해.
```

### 18.6 [프롬프트 4] Galaxy S25 이상 Android 앱 구현 (M5)

```text
너는 Kotlin/Jetpack Compose Android 앱 개발자야.
Rev.2.2 사양서 9~13장, 15~16장, Relay의 OpenAPI 및 WS fixture를 읽고
android_app/ 프로젝트를 실제 빌드 가능하도록 구현해줘.
Galaxy S25/S25+/Ultra 및 후속 Android 15 이상을 지원해.
minSdk 35, compileSdk 36, targetSdk 36, JDK17 기본.
AGP/Gradle/Kotlin/Compose/SDK의 실제 호환성을 확인해 버전을 고정해.
모델명으로 제한하지 말고 API 35 및 36에서 검증해.

[프로젝트 및 화면]
1. Kotlin, Compose Material3, Navigation, ViewModel/StateFlow,
   Retrofit/OkHttp, Coroutines, DataStore, Android Keystore,
   Firebase Messaging, 필요한 선택 녹화 재생 Media3.
   gradlew 및 gradlew.bat 포함. mock/live 빌드 variant 구성.
   mockDebug는 Firebase credential 없어도 빌드 및 사용 가능하게 해.
2. 로그인, 홈, 긴급 알람, 실시간 영상, 펌프 제어, 알람/제어 이력,
   설정 및 연결 진단 화면. 한글, 명확한 상태 텍스트/아이콘,
   접근성, 큰 글꼴, 화면 회전, edge-to-edge 및 시스템 bar/IME 대응.
   장치/센서 독립 상태, 이전/현재 데이터 구분, SIMULATION 표시.
3. 홈/펌프 상세 카드에 출력 ON/OFF/UNKNOWN 및 P110M 실시간 W를
   큰 글씨로 제공해. power.watts, meter_quality, meter_observed_at,
   last_watts, capabilities를 단일 state flow에서 바인딩.
   VALID 45.2W/0.0W와 null을 구분. STALE/UNAVAILABLE/
   UNSUPPORTED/UNKNOWN 및 server offline에 -- W와 사유, 마지막 관측시각
   KST 표시. 마지막값은 과거 라벨. 10초 계측 stale 타이머(WS 단절 포함).
   지원 확인 시 선택 일/월 kWh, V/A 및 최근 유효 전력 추이.
   순간 W와 누적 kWh 구분. 추이 결측은 공백. 전력으로 제어 성공 판정 금지.

[Relay 연동]
4. HTTPS 인증, access/refresh, Keystore 보호, logout, ACL,
   GET /devices 및 state snapshot → WS subscribe → revision 갱신.
   Wi-Fi↔LTE/5G, 앱 재진입, revision gap이면 REST refresh,
   재연결 backoff. 카메라/콘센트 직접 접근 금지.
5. 영상: 인증된 session POST, WSS binary JPEG 최신 1 frame,
   background decode, frame timestamp, 지연/stale, full screen,
   종료/앱 background 시 세션 close, 재진입 새 세션.
6. 펌프 ON/OFF는 Viewer 차단, Operator/Admin 역할, 현재 상태와 안전조건,
   재확인/사유 입력, Idempotency-Key, POST 202 접수와 실제 readback
   성공 구분, 중복 클릭 금지. 10초 결과 timeout UNKNOWN.
   자동 재호출 금지. 원격 ON 복구 승인 조건, WET/UNKNOWN 차단.
7. 긴급 누수: FCM high priority user-visible, 채널 leak_critical_v1
   HIGH 및 독자적인 알람 음원/진동(자체 제작 또는 사용권 확인).
   foreground 붉은 경고/1Hz 이하 점멸/효과음/진동/음소거,
   background 및 잠금화면은 OS 허용 알림/heads-up, 알림 터치 → 상세
   및 LIVE 바로가기. incident_id dedup, ACK≠DRY, 서버 동기화.
   POST_NOTIFICATIONS 권한 요청·진단, 방해금지/Doze/강제종료 제약 안내.
   full-screen intent/상시 강제 경보에 의존하거나 OS 정책 우회하지 마.
8. Firebase 설정 안내 및 토큰 갱신/폐기. live 설정이 없으면 빌드 오류
   명확히 안내. 서비스 계정/운영 secret 앱 내 포함 금지. cleartext 금지.
   Mock은 local fixture로 로그인/상태/영상/알람/제어/전력 흐름 구현.

[완료 기준]
- .\gradlew.bat testMockDebugUnitTest, assembleMockDebug 및 가능한 lint,
  SDK 35/36 emulator에서 화면과 연결/권한/알람/전력 상태 테스트.
  macOS/Linux에서는 ./gradlew 동등 명령 사용.
- 실제 Firebase live 설정이 제공되면 assembleLiveDebug 검증 후 사용자
  승인된 Galaxy S25에 설치 테스트. release 서명/빌드 방법 제공.
  가짜 credential/서명키/APK 생성 금지. APK는 실제 빌드 성공 시 제공.
- TC-13/14/16/20~22/42~47/49/51~54, 화면 회전·큰 글꼴·
  Wi-Fi/cellular 전환, 알림 권한 거부/잠금/Doze 등 조건별 확인.
  45.2W/0W/null/stale/unsupported 표기, 제어 대기/실제 결과 구분 필수.
- 기기/FCM 미준비 시 실물 NOT_RUN, 앱 OS 제약 명시.
  APK 경로, Gradle 버전/명령·결과, 화면 목록, 스크린샷 가능 시,
  서버/Windows 연동 요구 사항과 남은 문제를 README 및 TEST_REPORT에 기록.
```

### 18.7 [프롬프트 5] 통합 E2E 검증 및 운영 준비 (M6~M7)

```text
Rev.2.2 문서와 M0~M5 산출물 및 Git diff를 전부 검토하고
integration_tests/에 자동화 가능한 통합 시험을 구현해줘.
운영 장비는 승인 전 실제 전원 변경/네트워크 설정/공인 배포 금지.

1. Windows Simulator → Relay 로컬 테스트 DB/MQTT/Mock FCM →
   Android mock/live 테스트 빌드의 API 및 WS 계약을 비교해.
   계약 불일치는 한 구성만 임의 변경하지 말고 schema와 fixture를 함께 수정해.
2. 누수 S1/S2 발생 → incident → 앱 알람 → ACK → 영상 세션 → DRY/복구,
   누수/정상/장애 및 알람 이력 분리. UART CRC/seq / MCU 통신 장애 검증.
3. 승인된 시험부하 이전에는 Mock으로 ON/OFF, 202와 readback 구분,
   중복, timeout, 명령 만료, 권한, WET/UNKNOWN ON 차단, 재기동 재실행 금지.
4. 실시간 전력 검증: 45.2W→0.0W→null→STALE→복구를 모의 주입,
   MQTT status/DB/REST/WS/앱에서 동일 값·품질·시각 확인.
   오래된 packet/재접속으로 값 역전 금지. 실제 P110M은 Python 3.10
   로컬 에너지 모듈 지원 검증 후 Tapo 앱 및 기준 전력계 비교.
   optional kWh/V/A는 지원 확인 시만 시험. OFF라도 계측이 없으면 null.
5. C320WS RTSP 및 WSS 실시간 중계, 미삽입 microSD/기본 녹화 OFF,
   영상 장애 중 센서·제어 우선, 외부 LTE/5G 영상 시험 절차.
6. 인터넷/USB/공유기/카메라/콘센트 장애, DB/outbox, 서버/PC 재기동,
   72시간 및 4주 Aging 계획과 측정 로그 작성. 실물 시험은 승인 후 별도.
7. Windows 3.10 및 Ubuntu 3.10 build/test 재현, 배포 EXE/firmware/APK와
   운영 설치 절차 확인. Python 3.10 보안 유지 경로와 Ubuntu ESM 및
   TLS 인증서/기존 서비스 충돌 승인 없이 공인 인바운드 활성화 금지.
8. TC-01~55 요구사항-시험 추적표. PASS/FAIL/NOT_RUN과
   Simulator/Hardware/Production 환경 구분. 실측 없는 수치/합격률 생성 금지.
   docs/DEPLOYMENT.md, TEST_REPORT.md, CHANGELOG.md, RELEASE_CHECKLIST.md
   및 각 모듈 README 보완. 실제 성공한 빌드만 릴리즈 대상으로 정리.
9. 사용자에게 시스템 실행 순서, 실제 설정 필요 항목,
   단계별 재현 명령, 남은 문제, 운영 전 안전 확인 사항을 알려줘.
```

**문서 종료 — Rev.2.2**
