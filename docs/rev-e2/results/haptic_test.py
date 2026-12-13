"""Host replay of the target work callback with synchronous mock Zephyr APIs."""
import pathlib, subprocess, tempfile, re
src=pathlib.Path('firmware/ring/src')
code=(src/'haptic.c').read_text()
ble=(src/'ble.c').read_text()
assert re.findall(r'bt_bas_set_battery_level\((\d+)\)',ble)==['80']
assert 'motor-pwm' not in pathlib.Path('firmware/ring/boards/nrf54lm20dk_nrf54lm20b_cpuapp.overlay').read_text()
code=re.sub(r'^#include (?:<zephyr/.*>|"app.h")','',code,flags=re.M)
stub=r"""
#include <stdint.h>
#include <stdio.h>
#include <assert.h>
#include <errno.h>
#include "ring_haptic.h"
#define LOG_MODULE_REGISTER(...)
#define LOG_INF(...)
#define DT_NODE_EXISTS(x) WITH_ALIAS
#define PWM_DT_SPEC_GET(x) {0}
#define K_WORK_DELAYABLE_DEFINE(a,b) int a
#define k_work_reschedule(a,b) ((void)0)
#define PWM_HZ(hz) (1000000000u/(hz))
struct k_work {int dummy;};
struct pwm_dt_spec {int dummy;};
static unsigned int level=80,pulse;
static unsigned int bt_bas_get_battery_level(void){return level;}
static int pwm_set_dt(const struct pwm_dt_spec *p,unsigned period,unsigned value){
 pulse=value*1000/period;
 return 0;
}
"""
test=r"""
int main(void) {
 unsigned int active=0, max_duty=0;
 for(level=0;level<=100;level++){
  assert(battery_mv()>=RING_HAPTIC_MIN_MV);
 }
 level=80;
 assert(battery_mv()==4140);
 assert(ring_haptic_duty(3,255,200,3399)==0);
 assert(haptic_play(3,255)==0);
 for(int ms=0; ms<8000; ms+=5){
  if(ms && ms%800==0) assert(haptic_play(3,255)==0);
  step(NULL);
  if(pulse)active+=5;
  if(pulse>max_duty)max_duty=pulse;
 }
 printf("PWM alias %d, BAS %u, inferred mV %u, software peak %u/1000, PWM request peak %u/1000, nonzero command duration %u of 8000 ms\n", WITH_ALIAS,level,battery_mv(),peak,max_duty,active);
 assert(peak==724);
 assert(WITH_ALIAS ? active==7950 : active==0);
 step(NULL);
 assert(pulse==0);
}
"""
with tempfile.TemporaryDirectory() as td:
 for flag in (0,1):
  exe=td+'/replay'
  subprocess.run(['cc','-std=c11','-Ifirmware/lib',f'-DWITH_ALIAS={flag}','-x','c','-','firmware/lib/ring_haptic.c','-o',exe],input=stub+code+test,text=True,check=True)
  subprocess.run([exe],check=True)
