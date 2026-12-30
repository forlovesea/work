# NUCLEO-F401RE
CubeMX에서 STM32F401RETx, SYS Serial Wire, PA10/S1 및 PB3/S2 pull-up 입력, PA5 초기 LOW 출력, USART2 PA2/PA3 AF7 115200 8N1 및 NVIC IRQ, IWDG LSI 분주 32 reload 1999 설정. 외부 4.7 kΩ 풀업 및 active low는 결선 전 확인.
Core/Src에 monitor.c를 넣고 main.c USER CODE PFP에 void monitor_init(void); void monitor_poll(void); 선언. 초기화 후 monitor_init(), while 루프에서 monitor_poll() 호출. HAL UART 완료 콜백 중복 정의 금지. PB5 미사용.
Cube 생성 프로젝트와 실제 클럭, IRQ, watchdog, 센서 극성 및 보드 빌드는 미검증. 모터 제어 경로 없음.
