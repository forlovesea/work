# 48V CAN Simulator — Linux C v1.0.0

Windows Python v1.0.1의 CAN 응용 규격을 Linux POSIX C11로 이식한 초기 버전입니다. CAN Rev 0.3 / wire version 1.2 / Node 1 / Classical CAN 11-bit / 8 byte / little endian. 실제 전력 제어기가 아닌 시험용 시뮬레이터입니다.

## 1. 빌드
Ubuntu 20.04 이상 등 glibc 기반 Linux에서 대상 아키텍처로 직접 빌드하는 것을 권장합니다. 인터넷은 빌드 도구 설치 시에만 필요합니다.

```sh
sudo apt update
sudo apt install build-essential
make
file rectifier_sim battery_sim
```
64-bit x86 Ubuntu에서 32-bit x86용으로 교차 빌드:
```sh
sudo apt install gcc-multilib libc6-dev-i386
make clean
make ARCH=-m32
file rectifier_sim battery_sim
```
64-bit x86 빌드: `make clean && make ARCH=-m64`. ARM32/ARM64는 대상 장치의 native GCC로 `make` 또는 맞는 cross compiler로 `make CC=arm-linux-gnueabihf-gcc` / `make CC=aarch64-linux-gnu-gcc` (별도 toolchain/sysroot 필요). 32/64는 ABI이며 CPU 아키텍처는 별도입니다. 빌드 결과를 다른 Linux로 옮길 때 glibc ABI 호환 여부를 확인하세요. 가장 오래된 지원 대상에서 빌드하거나 대상에서 직접 빌드하십시오. `make clean && make CFLAGS='-O2 -std=c11 -Wall -Wextra -static'` 는 static libc가 설치된 환경에서 선택적으로 시험 가능합니다. Windows EXE와는 별개입니다.

## 2. 연결
USB2CANFD 2개를 HOST에 연결, CAN-H↔H, CAN-L↔L, 장비 지침에 따른 GND 및 양 끝 120Ω 종단. 48V 전원 연결 불필요. 기존 Python/다른 CAN 도구가 포트를 점유하지 않도록 종료하십시오.
```sh
ls -l /dev/ttyACM* /dev/ttyUSB* /dev/serial/by-id/ 2>/dev/null
sudo usermod -aG dialout "$USER"
```
그룹 변경 후 로그아웃/로그인. 장치가 재연결되면 번호가 달라질 수 있으므로 고유한 `/dev/serial/by-id/...` 권장. 두 프로그램에서 각각 다른 장치를 선택. 펌웨어가 SLCAN C/S5/O 명령과 CR 응답을 지원해야 합니다. USB serial baud 115200 기본, CAN 250kbps 기본, 500kbps 선택 가능.

## 3. 실행 (별도 터미널 2개)
```sh
./rectifier_sim rectifier.json
./battery_sim battery.json
```
각 터미널에서 `set device /dev/ttyACM0` 또는 `set device /dev/ttyACM1`, `connect`, `on`, `watch` 입력. 명령마다 Enter. `watch`는 2초 상태 출력 토글, `status`는 즉시 출력, `help`/`keys`는 메뉴와 설정 목록. `off`/`disconnect`/`quit`로 종료. 파일 편집은 프로그램 종료 후 권장; `save` 명령은 JSON을 임시 파일에 작성 후 rename. 다음 실행에서 읽음. 전원은 설정에 저장하지 않으며 항상 OFF 시작. JSON은 평탄한 object(숫자, 이스케이프 없는 문자열, 측정값 null)만 지원; 중첩/배열/불리언/문자열 escape 미지원. 공백 없는 경로 권장(터미널 명령 토큰 제약).

## 4. 사용 예
정류기: `charge 1`, `charge 0`, `discharge 1`, `discharge 0`, `reevaluate`, `read INFO`, `read STAT`, `read LIM`, `read THERM`, `read STATE`, `read ALM`. 제어는 왕복 HB 3회 및 STATE 제어 활성화 이후 가능. `set rect_state 0/1/2/3` 초기/정상/AC 정전/장애. 정전 선택이 자동 전류 변화를 발생시키지 않음.
배터리: `set voltage 48.5`, `set current -3.2`, `set soc 85`, `set mode 1` 대기 / 2 충전 / 3 방전, `set voltage null` 무효값, `set fw_patch 4`. `alarm protection 14 1` 만충 예외(접점1 Close 유지), `alarm protection 6 1` 고온 충전 차단, `alarm fault 8 1` 보호장치 고장. 마지막 숫자 0으로 해제. `set sleep 1`, `set indoor 0`, `set local_charge 0`, `set drop_hbr 1`, `set drop_hb 1`, `set bad_echo 1`, `set drop_ack 1`, `set busy 1` 장애 주입. 원래대로 돌리려면 0 또는 해당 기본값 설정. 실제 임계값 자동 판정/물리 모델은 없음. `badframe`은 의도적으로 DLC 오류를 송신.
두 프로그램: `set link 0` 통신 차단, `set link 1` 복구. `set logdir /tmp`, `set live_log 1`, `set show_log 1` 로그 활성. 파일당 5,000,000 byte, 현재 세션 20개, 이전 세션 유지. 로그는 메모리에 누적하지 않고 직접 기록; 디스크 동기 flush 및 화면 출력이 지연되면 타이밍에 영향 가능. 장시간 시험은 show_log 0 권장. Windows판의 스크롤/메모리 로그 내보내기 UI는 이식하지 않음.

## 5. CAN 메시지
HB 101 (500ms), HBR 111 (100ms 이내), CMD 121, ACK 141, ALM 161 (1s), STAT 181 (500ms), LIM 1A1 (500ms), THERM 1C1 (1s), STATE 1E1 (500ms), REQ 201, INFO 221 (요청 시). 모두 16진수. HB B3 왕복 확인. 1.5s timeout. CMD/REQ 재시도 최대 2회, 간격 200ms(기존 Python 구현값). 접점1/2 정상 Close, 접점3 정상 Open. 만충 및 Indoor ΔT 예외 유지. STAT/LIM/THERM/INFO 필드의 스케일/무효값은 sim.c fields 및 payload 참고. 제어 허가와 실제 전류값은 독립 시험값입니다.
개선: INFO 자동 조회 3초(정류기 `set auto_info 0`으로 해제), 10초 유효시간 및 통신 상실 시 표시 N/A, 중복 REQ ACK+데이터 재전송, 수동 제어 우선. 기존 CAN ID/Payload 불변. HBR/ACK는 앱 응답이며 CAN 하드웨어 ACK와 다름. OFF는 마지막 STATE로만 판단하며 실제 USB adapter 전원은 유지.

## 6. 검증 및 제한
64-bit x86 Linux에서 GCC 빌드(경고 없음), JSON 저장 및 재로드, PTY 기반 SLCAN 두 프로세스 연동시험 PASS: HB/HBR, INFO 자동 조회, 충전 ACK/상태, HBR 단절/복구. `python3 test_pty.py`로 재현(테스트만 Python 필요). 실제 Ubuntu 20.04, 32-bit 빌드, ARM, USB2CANFD 물리 장치, 5MB rotation stress, 전체 103개 공동시험은 미검증. 제공 소스는 C 초기 버전이며 생산용 BMS/정류기 firmware가 아닙니다. 기존 Windows GUI의 모든 편의 기능이나 즉시 이벤트 ALM/STATE 송신 타이밍과 완전히 동일하지 않습니다(주기 송신, 사용자 설정 변경 시 즉시 예약). 실장비 연동 전에 시험용 버스에서 검증하십시오.
