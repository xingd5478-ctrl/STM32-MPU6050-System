/**
 * micro_bias_cnn.c — Auto-generated STM32 inference code.
 *
 * Full INT8 inference of a 2-layer Conv1d + FC bias estimator.
 * No dynamic allocation — all buffers are stack-allocated.
 * Inference cost: ~300 INT32 MACs.
 */

#include "micro_bias_cnn.h"
#include <string.h>  // memcpy for window copy

// Internal: INT8 convolution layer with ReLU
static void conv1d_relu(
    const int8_t *weight, const int32_t *bias,
    int in_ch, int out_ch, int kernel, int length,
    const int8_t *input, int8_t *output,
    int8_t scale_out)  // unused in pure INT8; kept for API
{
    (void)scale_out;
    for (int oc = 0; oc < out_ch; oc++) {
        int32_t best_val = INT32_MIN;
        for (int t = 0; t < length; t++) {
            int32_t acc = bias[oc];
            for (int ic = 0; ic < in_ch; ic++) {
                for (int k = 0; k < kernel; k++) {
                    int pos = t + k - kernel / 2;
                    if (pos >= 0 && pos < length) {
                        acc += (int32_t)weight[
                            ((oc * in_ch + ic) * kernel) + k
                        ] * (int32_t)input[ic * length + pos];
                    }
                }
            }
            // ReLU: clamp negative to 0
            if (acc < 0) acc = 0;
            if (acc > 127) acc = 127;
            output[oc * length + t] = (int8_t)acc;
        }
    }
}

float micro_bias_cnn_predict(const float window[BIAS_CNN_WINDOW])
{
    // ---- Step 0: Normalize input & quantize to INT8 ----
    int8_t input_q[BIAS_CNN_WINDOW];
    for (int i = 0; i < BIAS_CNN_WINDOW; i++) {
        float val = (window[i] - BIAS_CNN_MEAN) / BIAS_CNN_STD;
        int v = (int)(val * (127.0f / BIAS_CNN_SCALE1));
        if (v > 127) v = 127;
        if (v < -128) v = -128;
        input_q[i] = (int8_t)v;
    }

    // ---- Step 1: Conv1d (1→8, k=3) + ReLU ----
    int8_t hidden1[8 * BIAS_CNN_WINDOW];
    conv1d_relu(
        conv1_weight, conv1_bias_int32,
        1, 8, 3, BIAS_CNN_WINDOW,
        input_q, hidden1,
        BIAS_CNN_SCALE2
    );

    // ---- Step 2: Conv1d (8→4, k=3) + ReLU ----
    int8_t hidden2[4 * BIAS_CNN_WINDOW];
    conv1d_relu(
        conv2_weight, conv2_bias_int32,
        8, 4, 3, BIAS_CNN_WINDOW,
        hidden1, hidden2,
        BIAS_CNN_SCALE3
    );

    // ---- Step 3: AdaptiveAvgPool1d + FC ----
    int32_t pooled[4] = {0, 0, 0, 0};
    for (int c = 0; c < 4; c++) {
        for (int t = 0; t < BIAS_CNN_WINDOW; t++) {
            pooled[c] += (int32_t)hidden2[c * BIAS_CNN_WINDOW + t];
        }
        pooled[c] /= BIAS_CNN_WINDOW;  // average pool
    }

    // FC layer: y = sum(w_i * x_i) + b → dequantize
    int32_t result_q = fc_bias_int32[0];
    for (int c = 0; c < 4; c++) {
        result_q += (int32_t)fc_weight[c] * pooled[c];
    }

    // ---- Step 4: Dequantize to float °/s ----
    float result = (float)result_q * BIAS_CNN_SCALE1 * BIAS_CNN_SCALE2
                   * BIAS_CNN_SCALE3 * BIAS_CNN_STD / (127.0f * 127.0f * 127.0f);
    result += BIAS_CNN_MEAN;

    return result;
}
