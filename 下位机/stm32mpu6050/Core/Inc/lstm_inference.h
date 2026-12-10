/**
 * @file    lstm_inference.h
 * @brief   Lightweight LSTM forward inference for STM32F103 (20KB SRAM)
 * @author  Dong Xing
 *
 * Architecture: 1-layer LSTM with 16 hidden units, input window = 32 samples
 * Memory footprint: ~3 KB SRAM (weights + state + buffers)
 * Inference time: < 500 us @ 72 MHz (estimated)
 *
 * This is a concept-validation deployment. The full 128-unit LSTM from the
 * PC-based paper experiments cannot fit on STM32F103; this reduced model
 * demonstrates real-time feasibility on resource-constrained MCUs.
 */

#ifndef __LSTM_INFERENCE_H
#define __LSTM_INFERENCE_H

#ifdef __cplusplus
extern "C" {
#endif

#include <stdint.h>

/* --- Configuration --- */
#define LSTM_INPUT_SIZE    1    /**< Single-channel gyro input */
#define LSTM_HIDDEN_SIZE   16   /**< Hidden units (reduced for STM32F103) */
#define LSTM_WINDOW_SIZE   32   /**< Input window in samples (320 ms @ 100 Hz) */
#define LSTM_NUM_LAYERS    1    /**< Single LSTM layer */

/* --- LSTM weight types (INT8 quantized for storage efficiency) --- */
typedef struct {
    const int8_t *W_ih;   /**< Input-to-hidden weights  [4*HIDDEN][INPUT] */
    const int8_t *W_hh;   /**< Hidden-to-hidden weights [4*HIDDEN][HIDDEN] */
    const int8_t *b_ih;   /**< Input-to-hidden bias     [4*HIDDEN] */
    const int8_t *b_hh;   /**< Hidden-to-hidden bias    [4*HIDDEN] */
    const int8_t *fc_W;   /**< FC projection weights    [1][HIDDEN] */
    const int8_t *fc_b;   /**< FC projection bias       [1] */

    /* Quantization parameters */
    float W_scale;         /**< Weight quantization scale */
    float b_scale;         /**< Bias quantization scale */
    float input_scale;     /**< Input quantization scale */
    float output_scale;    /**< Output quantization scale */
} lstm_weights_t;

/* --- LSTM state --- */
typedef struct {
    float h[LSTM_HIDDEN_SIZE];  /**< Hidden state */
    float c[LSTM_HIDDEN_SIZE];  /**< Cell state */
    float window[LSTM_WINDOW_SIZE];  /**< Input ring buffer */
    uint8_t window_idx;          /**< Current write position */
    uint8_t window_full;         /**< Has the window been filled? */
} lstm_state_t;

/* --- Public API --- */

/**
 * @brief  Initialize LSTM state
 * @param  state  Pointer to uninitialized state struct
 */
void lstm_init(lstm_state_t *state);

/**
 * @brief  Feed one gyro sample into the LSTM and get denoised output
 *
 * This function maintains an internal ring buffer of the last WINDOW_SIZE
 * samples. When the buffer has at least WINDOW_SIZE samples, it runs one
 * LSTM forward pass and outputs the denoised center value.
 *
 * @param  state    LSTM state (must be initialized via lstm_init)
 * @param  weights  Pre-loaded LSTM weights (const, in Flash)
 * @param  gyro_z   Raw gyro Z-axis input (°/s)
 * @param  output   Pointer to store denoised output (°/s), or NULL if
 *                  window not yet full (output not available)
 * @return          1 if output is valid, 0 if window not yet full
 */
int lstm_predict(lstm_state_t *state, const lstm_weights_t *weights,
                 float gyro_z, float *output);

/**
 * @brief  Measure inference latency using DWT cycle counter
 *
 * Call this after feeding N samples to benchmark.
 *
 * @return  Number of CPU cycles for last inference (72 MHz = 1 cycle / 13.9 ns)
 */
uint32_t lstm_get_last_cycles(void);

#ifdef __cplusplus
}
#endif

#endif /* __LSTM_INFERENCE_H */
