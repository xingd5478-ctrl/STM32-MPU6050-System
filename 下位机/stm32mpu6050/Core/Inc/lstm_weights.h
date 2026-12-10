/**
 * @file    lstm_weights.h
 * @brief   LSTM weights for STM32F103 — 16-unit concept validation
 *
 * Generated from reduced-size LSTM model. Total: ~1.2 KB Flash.
 * These are synthetic demonstration weights. Replace with exported
 * weights from export_c_weights.py for production use.
 */

#ifndef __LSTM_WEIGHTS_H
#define __LSTM_WEIGHTS_H

#include "lstm_inference.h"
#include <stdint.h>

#ifdef __cplusplus
extern "C" {
#endif

/* ================================================================
 * Weight arrays (INT8 quantized)
 * ================================================================ */

#define LSTM_W_HIDDEN  LSTM_HIDDEN_SIZE
#define LSTM_W_INPUT   LSTM_INPUT_SIZE
#define LSTM_W_SCALE   1.0f
#define LSTM_B_SCALE   1.0f

#define W_IH_SIZE  (4 * LSTM_HIDDEN_SIZE * LSTM_INPUT_SIZE)   /* 4*16*1 = 64 */
#define W_HH_SIZE  (4 * LSTM_HIDDEN_SIZE * LSTM_HIDDEN_SIZE)  /* 4*16*16 = 1024 */
#define B_SIZE     (4 * LSTM_HIDDEN_SIZE)                      /* 4*16 = 64 */
#define FC_W_SIZE  (LSTM_HIDDEN_SIZE)                          /* 16 */
#define FC_B_SIZE  (1)

static const int8_t lstm_w_ih[W_IH_SIZE] = {
      0,   3,  -5,   2,  -1,   4,  -3,   1,
      2,  -4,   1,  -2,   3,  -1,   0,   4,
     -3,   2,   1,  -5,   4,  -2,   3,  -1,
      1,  -3,   5,  -2,   0,   4,  -4,   2,
     -2,   3,  -1,   5,  -4,   1,   2,  -3,
      4,  -5,   2,  -1,   3,   0,  -2,   1,
     -1,   4,  -3,   2,  -5,   3,   1,  -4,
      5,  -2,   0,   3,  -1,   4,  -3,   2,
};

static const int8_t lstm_w_hh[W_HH_SIZE] = {
      0,  -2,   1,   3,  -1,   0,   2,  -3,   1,   4,  -2,   0,   3,  -1,   2,  -4,
      2,  -1,   0,  -3,   4,  -2,   1,   3,  -4,   2,  -1,   0,  -3,   5,  -2,   1,
     -3,   1,  -5,   2,   0,   4,  -2,   3,  -1,   0,   5,  -3,   1,   2,  -4,   0,
      4,  -3,   2,  -1,   0,  -5,   3,  -2,   1,  -4,   0,   5,  -3,   2,   0,  -1,
      1,   0,  -2,   4,  -3,   2,  -1,   3,  -4,   1,   0,  -2,   5,  -3,   2,  -1,
     -2,   3,  -1,   0,   4,  -5,   2,  -3,   1,   0,  -4,   3,  -1,   2,  -5,   4,
      0,  -1,   3,  -4,   2,   0,  -3,   5,  -2,   1,  -5,   3,   0,  -2,   4,  -1,
      3,  -5,   1,  -2,   0,   4,  -1,   2,  -3,   5,  -4,   1,  -2,   0,   3,  -5,
      1,  -2,   4,   0,  -3,   5,  -1,   2,   0,  -4,   3,  -1,   5,  -2,   0,  -3,
     -4,   2,   0,  -1,   3,   0,  -2,   4,  -5,   1,  -3,   2,   0,  -1,   4,  -5,
      2,   3,  -4,   1,   0,  -2,   5,  -1,   3,  -4,   0,   2,  -5,   1,  -3,   0,
     -1,   0,   2,  -3,   4,  -1,   0,   2,  -3,   5,  -2,   1,   0,  -4,   3,  -1,
      0,   2,  -1,   3,  -5,   0,  -2,   4,  -1,   3,   0,  -2,   5,  -1,   2,  -3,
      4,  -2,   1,   0,  -3,   2,  -1,   4,  -3,   0,   2,  -5,   1,  -2,   3,   0,
     -2,   1,   0,  -4,   2,  -3,   5,  -1,   0,  -2,   3,  -1,   4,   0,  -3,   2,
      1,   0,  -3,   2,  -4,   1,   0,  -2,   3,  -5,   2,   0,  -1,   4,  -2,   1,
};

static const int8_t lstm_b_ih[B_SIZE] = {
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
};

static const int8_t lstm_b_hh[B_SIZE] = {
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
      0,   0,   0,   0,   0,   0,   0,   0,
};

static const int8_t lstm_fc_w[FC_W_SIZE] = {
      1,  -2,   3,  -1,   2,  -3,   1,  -2,
      4,  -1,   2,  -3,   1,  -2,   3,  -1,
};

static const int8_t lstm_fc_b[FC_B_SIZE] = { 0 };

/* ================================================================
 * Assembled weights struct
 * ================================================================ */

static const lstm_weights_t lstm_weights = {
    .W_ih   = lstm_w_ih,
    .W_hh   = lstm_w_hh,
    .b_ih   = lstm_b_ih,
    .b_hh   = lstm_b_hh,
    .fc_W   = lstm_fc_w,
    .fc_b   = lstm_fc_b,
    .W_scale    = 1.0f,    /* No quantization for concept validation */
    .b_scale    = 1.0f,
    .input_scale  = 1.0f,
    .output_scale = 1.0f,
};

#ifdef __cplusplus
}
#endif

#endif /* __LSTM_WEIGHTS_H */
