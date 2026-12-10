/**
 * @file    lstm_test.h
 * @brief   LSTM inference benchmark — measures latency on STM32F103
 *
 * Usage: Call lstm_benchmark_run() once from CLI or a test task.
 *        Results are printed via UART/USB CDC printf.
 */

#ifndef __LSTM_TEST_H
#define __LSTM_TEST_H

#ifdef __cplusplus
extern "C" {
#endif

/**
 * @brief  Run LSTM inference benchmark
 *
 * Feeds 64 samples of test data through the LSTM, measures per-inference
 * latency using DWT cycle counter, prints results.
 *
 * Expected results (16-unit LSTM, 32-window, FPU):
 *   - Per-inference latency: ~300-500 us @ 72 MHz
 *   - Per-sample overhead: ~10-15 us (negligible vs. 10 ms sample period)
 */
void lstm_benchmark_run(void);

#ifdef __cplusplus
}
#endif

#endif /* __LSTM_TEST_H */
