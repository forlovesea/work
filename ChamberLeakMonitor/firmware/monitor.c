#include "main.h"
#include <stdint.h>
#include <stdio.h>
#include <string.h>
extern UART_HandleTypeDef huart2;
extern IWDG_HandleTypeDef hiwdg;
typedef struct {unsigned raw,state; uint32_t since;} Sensor;
static Sensor sensors[2];
static const char *names[]={"UNKNOWN","DRY","WET"};
typedef struct {char bytes[512]; int n;} Frame;
static Frame events[8], latest, active;
static unsigned head,count,lost;
static uint32_t seq,sample,status,led;
static volatile int sending;

static uint16_t crc(const char *s,int n){
    uint16_t v=0xffff;
    while(n--){
        v^=(uint16_t)(unsigned char)*s++ << 8;
        for(int j=0;j<8;j++) v=(v&0x8000)?(v<<1)^0x1021:v<<1;
    }
    return v;
}
static void publish(const char *kind,uint32_t now,int periodic){
    if(!periodic && count==8){lost=1;return;}
    Frame *f=periodic?&latest:&events[(head+count)%8];
    Sensor a=sensors[0],b=sensors[1];
    int n=snprintf(f->bytes,512,
        "@{\"v\":1,\"type\":\"%s\",\"seq\":%lu,\"uptime_ms\":%lu,\"fw\":\"1.0.0\","
        "\"s1\":{\"raw\":%u,\"state\":\"%s\"},\"s2\":{\"raw\":%u,\"state\":\"%s\"},\"overflow\":%s}",
        kind,(unsigned long)seq++,(unsigned long)now,a.raw,names[a.state],b.raw,names[b.state],lost?"true":"false");
    if(n<1 || n>504){lost=1;f->n=0;return;}
    snprintf(f->bytes+n,512-n,"*%04X\r\n",(unsigned)crc(f->bytes+1,n-1));
    f->n=n+7;
    if(periodic) lost=0;
    else {count++;latest.n=0;}
}
void HAL_UART_TxCpltCallback(UART_HandleTypeDef *u){
    if(u==&huart2) sending=0;
}
static unsigned raw(int i){
    return HAL_GPIO_ReadPin(i?GPIOB:GPIOA,i?GPIO_PIN_3:GPIO_PIN_10)==GPIO_PIN_SET;
}
void monitor_init(void){
    sample=status=led=HAL_GetTick();
    for(int i=0;i<2;i++) sensors[i]=(Sensor){raw(i),0,sample};
    publish("boot",sample,0);
}
void monitor_poll(void){
    uint32_t t=HAL_GetTick();
    if(t-sample>=50){
        unsigned changed=0;
        for(int i=0;i<2;i++){
            Sensor *s=&sensors[i];
            unsigned r=raw(i), next=r?1:2;
            if(r!=s->raw || t-sample>100){s->raw=r;s->since=t;}
            if(t-s->since>=(r?3000u:300u) && next!=s->state){
                s->state=next;changed=1;
            }
        }
        sample=t;
        if(changed) publish("event",t,0);
        HAL_IWDG_Refresh(&hiwdg);
    }
    if(t-status>=1000){status=t;publish("status",t,1);}
    if(t-led>=((sensors[0].state==2||sensors[1].state==2)?250u:1000u)){
        led=t;HAL_GPIO_TogglePin(GPIOA,GPIO_PIN_5);
    }
    if(!sending && (count||latest.n)){
        active=count?events[head]:latest;
        sending=1;
        if(HAL_UART_Transmit_IT(&huart2,(uint8_t*)active.bytes,active.n)!=HAL_OK) sending=0;
        else if(count){head=(head+1)%8;count--;}
        else latest.n=0;
    }
}
