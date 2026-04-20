#ifndef __DATA_PROTOCOL_H
#define __DATA_PROTOCOL_H

#include <stdint.h>

uint16_t crc16(uint8_t *data, uint16_t len);
void Protocol_SendQuatAndAccel(float *q, int16_t *accel);
void Protocol_SendEulerAndAccel(float *euler, int16_t *accel);

#endif