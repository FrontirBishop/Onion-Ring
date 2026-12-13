#ifndef ONION_MAX30208_H
#define ONION_MAX30208_H
#define MAX30208_REG_STATUS       0x00
#define MAX30208_REG_FIFO_COUNT   0x07
#define MAX30208_REG_FIFO_DATA    0x08
#define MAX30208_REG_SYS_CTRL     0x0c
#define MAX30208_REG_TEMP_SETUP   0x14
#define MAX30208_REG_PART_ID      0xff
#define MAX30208_PART_ID          0x30
#define MAX30208_STATUS_TEMP_RDY  0x01
#define MAX30208_CONVERT          0xc1
#define MAX30208_LSB_MC           5     /* 0.005 C */
#endif
