#include "ring_hr.h"
struct ring_hr g_state;
struct ring_hr_out g_out;
float g_acc[3];
volatile float g_ppg;
int harness_push(void) { return ring_hr_push(&g_state, g_ppg, g_acc, &g_out); }
void harness_init(void) { ring_hr_init(&g_state); }
