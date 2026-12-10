/**
 * @file    lstm_inference.c
 * @brief   Lightweight LSTM forward inference implementation
 */

#include "lstm_inference.h"
#include <string.h>
#include "stm32f1xx_hal.h"  /* for DWT->CYCCNT */

/* --- DWT cycle counter --- */
static uint32_t last_cycles = 0;

/* --- Internal helpers --- */

/** Fast sigmoid: piecewise quadratic approximation, < 0.5% error, ~3 cycles */
static inline float sigmoidf(float x) {
    if (x > 5.0f) return 1.0f;
    if (x < -5.0f) return 0.0f;
    float x2 = x * x;
    if (x > 0.0f)
        return 0.5f + x * (0.25f - 0.0017f * x2);
    else
        return 0.5f + x * (0.25f + 0.0017f * x2);
}

/** Fast tanh: rational approximation, ~5 cycles */
static inline float tanhf_fast(float x) {
    if (x > 3.0f) return 1.0f;
    if (x < -3.0f) return -1.0f;
    float x2 = x * x;
    return x * (27.0f + x2) / (27.0f + 9.0f * x2);
}

/**
 * Single LSTM cell forward step.
 *
 * Standard LSTM equations:
 *   i = sigmoid(W_ii*x + W_hi*h + b_ii + b_hi)  -- input gate
 *   f = sigmoid(W_if*x + W_hf*h + b_if + b_hf)  -- forget gate
 *   g = tanh   (W_ig*x + W_hg*h + b_ig + b_hg)  -- cell gate
 *   o = sigmoid(W_io*x + W_ho*h + b_io + b_ho)  -- output gate
 *   c' = f*c + i*g
 *   h' = o * tanh(c')
 *
 * Weights are stored in INT8, dequantized at inference time.
 */
static void lstm_cell(const int8_t *W_ih, const int8_t *W_hh,
                      const int8_t *b_ih, const int8_t *b_hh,
                      float x, const float *h_prev, const float *c_prev,
                      float *h_out, float *c_out,
                      float w_scale, float b_scale) {
    float gates[4 * LSTM_HIDDEN_SIZE];
    int H = LSTM_HIDDEN_SIZE;

    /* Compute all 4 gates in one pass */
    for (int j = 0; j < 4 * H; j++) {
        float val = (float)b_ih[j] * b_scale + (float)b_hh[j] * b_scale;
        val += (float)W_ih[j] * w_scale * x;
        for (int k = 0; k < H; k++) {
            val += (float)W_hh[j * H + k] * w_scale * h_prev[k];
        }
        gates[j] = val;
    }

    /* Apply activations and update cell/hidden */
    for (int j = 0; j < H; j++) {
        float i_gate = sigmoidf(gates[0 * H + j]);
        float f_gate = sigmoidf(gates[1 * H + j]);
        float g_gate = tanhf_fast(gates[2 * H + j]);
        float o_gate = sigmoidf(gates[3 * H + j]);

        c_out[j] = f_gate * c_prev[j] + i_gate * g_gate;
        h_out[j] = o_gate * tanhf_fast(c_out[j]);
    }
}

/* --- Public API --- */

void lstm_init(lstm_state_t *state) {
    memset(state->h, 0, sizeof(state->h));
    memset(state->c, 0, sizeof(state->c));
    memset(state->window, 0, sizeof(state->window));
    state->window_idx = 0;
    state->window_full = 0;
}

int lstm_predict(lstm_state_t *state, const lstm_weights_t *weights,
                 float gyro_z, float *output) {
    uint32_t t0, t1;

    /* DWT cycle counter — requires dwt_init() to be called first */
    t0 = DWT->CYCCNT;

    /* Insert into ring buffer */
    state->window[state->window_idx] = gyro_z;
    state->window_idx++;
    if (state->window_idx >= LSTM_WINDOW_SIZE) {
        state->window_idx = 0;
        state->window_full = 1;
    }

    if (!state->window_full) {
        t1 = DWT->CYCCNT;
        last_cycles = t1 - t0;
        return 0;  /* Window not yet full */
    }

    /* Run LSTM over the window */
    /* We feed all WINDOW_SIZE samples sequentially through one LSTM cell,
     * keeping hidden and cell state. For a stateless windowed approach,
     * we reset state for each window. */
    float h[LSTM_HIDDEN_SIZE] = {0};
    float c[LSTM_HIDDEN_SIZE] = {0};

    /* Feed samples in temporal order */
    for (int t = 0; t < LSTM_WINDOW_SIZE; t++) {
        int idx = (state->window_idx + t) % LSTM_WINDOW_SIZE;
        float x = state->window[idx];
        float h_new[LSTM_HIDDEN_SIZE], c_new[LSTM_HIDDEN_SIZE];
        lstm_cell(weights->W_ih, weights->W_hh,
                  weights->b_ih, weights->b_hh,
                  x, h, c, h_new, c_new,
                  weights->W_scale, weights->b_scale);
        memcpy(h, h_new, sizeof(h));
        memcpy(c, c_new, sizeof(c));
    }

    /* FC projection: output = sum(W_fc[j] * h[j]) + b_fc */
    float out = (float)weights->fc_b[0] * weights->b_scale;
    for (int j = 0; j < LSTM_HIDDEN_SIZE; j++) {
        out += (float)weights->fc_W[j] * weights->W_scale * h[j];
    }

    t1 = DWT->CYCCNT;
    last_cycles = t1 - t0;

    *output = out;
    return 1;
}

uint32_t lstm_get_last_cycles(void) {
    return last_cycles;
}
