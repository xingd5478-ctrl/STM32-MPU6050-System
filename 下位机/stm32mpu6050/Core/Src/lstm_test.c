/**
 * @file    lstm_test.c
 * @brief   LSTM inference benchmark — no-printf edition (fits STM32F103 64KB Flash)
 *
 * Uses HAL_UART_Transmit directly to avoid printf's ~10KB overhead.
 */
#include "lstm_inference.h"
#include "lstm_weights.h"
#include <string.h>
#include "stm32f1xx_hal.h"

extern UART_HandleTypeDef huart1;

/* ---- hex digit helper ---- */
static char hex_digit(uint8_t v) { return v < 10 ? '0'+v : 'A'+(v-10); }

/* ---- minimal itoa ---- */
static int u32_to_str(uint32_t val, char *buf)
{
    char tmp[12]; int i = 0;
    do { tmp[i++] = '0' + (val % 10); val /= 10; } while (val);
    int j = 0; while (i--) buf[j++] = tmp[i]; buf[j] = '\0';
    return j;
}

/* ---- minimal ftoa (1 decimal place) ---- */
static int ftoa1(float val, char *buf)
{
    if (val < 0) { *buf++ = '-'; val = -val; }
    uint32_t ip = (uint32_t)val;
    uint32_t fp = (uint32_t)((val - (float)ip) * 10.0f + 0.5f);
    int n = u32_to_str(ip, buf); buf += n;
    *buf++ = '.'; *buf++ = '0' + fp; *buf = '\0';
    return n + 2;
}

static void uart_send(const char *s)
{
    HAL_UART_Transmit(&huart1, (uint8_t*)s, strlen(s), 1000);
}

static void uart_send_u32(const char *label, uint32_t val)
{
    char buf[64], num[12];
    u32_to_str(val, num);
    int i = 0; while (label[i]) buf[i] = label[i++];
    int j = 0; while (num[j]) buf[i++] = num[j++];
    buf[i++] = '\r'; buf[i++] = '\n'; buf[i] = '\0';
    uart_send(buf);
}

static void uart_send_f1(const char *label, float val, const char *unit)
{
    char buf[64], num[12];
    int n = ftoa1(val, num);
    int i = 0; while (label[i]) buf[i] = label[i++];
    int j = 0; while (num[j]) buf[i++] = num[j++];
    int k = 0; while (unit[k]) buf[i++] = unit[k++];
    buf[i++] = '\r'; buf[i++] = '\n'; buf[i] = '\0';
    uart_send(buf);
}

/* ---- DWT init ---- */
static void dwt_init(void)
{
    CoreDebug->DEMCR |= CoreDebug_DEMCR_TRCENA_Msk;
    DWT->CYCCNT = 0;
    DWT->CTRL |= DWT_CTRL_CYCCNTENA_Msk;
}

/* ---- test data ---- */
/* LCG-based noise — no math library dependency, fits STM32F103 */
static void gen_test_data(float *buf, int n)
{
    uint32_t seed = 12345;
    for (int i = 0; i < n; i++) {
        /* Quick LCG: X_{n+1} = (1103515245 * X_n + 12345) mod 2^31 */
        seed = seed * 1103515245 + 12345;
        /* Approximate sine via 3-term Taylor: sin(x) ≈ x - x^3/6 + x^5/120 */
        float t = (float)i * 0.01f;  /* i/100 */
        float phase = 3.14159f * t;  /* 2*pi*0.5*t = pi*t */
        /* Wrap to [-pi, pi] */
        while (phase > 3.14159f) phase -= 6.28318f;
        while (phase < -3.14159f) phase += 6.28318f;
        float p2 = phase * phase;
        float sine = phase * (1.0f - p2 * (1.0f/6.0f - p2 * 1.0f/120.0f));
        /* Normalized noise [-0.5, 0.5] */
        float noise = 0.1f * (((float)(seed & 0x7FFFFFFF) / 2147483647.0f) - 0.5f) * 3.0f;
        buf[i] = 5.0f * sine + noise;
    }
}

/* ---- main benchmark ---- */
void lstm_benchmark_run(void)
{
    uart_send("\r\n=== LSTM Benchmark STM32F103 ===\r\n");

    /* --- DWT --- */
    dwt_init();
    uint32_t hclk = HAL_RCC_GetHCLKFreq();
    uart_send_u32("[DWT] HCLK=", hclk);

    /* --- Model info --- */
    uart_send_u32("[Model] Hidden=", LSTM_W_HIDDEN);
    uart_send_u32("[Model] Window=", LSTM_WINDOW_SIZE);
    char sz[32]; u32_to_str(sizeof(lstm_state_t), sz);
    uart_send("[Model] State SRAM="); uart_send(sz); uart_send(" B\r\n");

    /* --- LSTM init --- */
    lstm_state_t state;
    lstm_init(&state);

    /* --- Test data --- */
    #define N_TEST 200
    float test[N_TEST];
    gen_test_data(test, N_TEST);

    /* --- Warmup --- */
    float dummy;
    for (int i = 0; i < LSTM_WINDOW_SIZE; i++)
        lstm_predict(&state, &lstm_weights, test[i], &dummy);
    lstm_init(&state);

    /* --- Benchmark 50 inferences --- */
    #define N_BENCH 50
    uint32_t cycles[N_BENCH];
    uint32_t min_c = 0xFFFFFFFF, max_c = 0, sum_c = 0;
    int si = 0, ri = 0;

    while (ri < N_BENCH && si < N_TEST) {
        float out;
        if (lstm_predict(&state, &lstm_weights, test[si], &out)) {
            uint32_t c = lstm_get_last_cycles();
            cycles[ri] = c; sum_c += c;
            if (c < min_c) min_c = c;
            if (c > max_c) max_c = c;
            ri++; (void)out;
        }
        si++;
    }

    /* --- Results --- */
    float f_hclk = (float)hclk;
    float avg_us = (float)(sum_c / ri) / f_hclk * 1e6f;
    float min_us = (float)min_c / f_hclk * 1e6f;
    float max_us = (float)max_c / f_hclk * 1e6f;

    uart_send("\r\n=== RESULTS ===\r\n");
    uart_send_u32("  Count=", ri);
    uart_send_u32("  AvgCycles=", sum_c / ri);
    uart_send_u32("  MinCycles=", min_c);
    uart_send_u32("  MaxCycles=", max_c);
    uart_send_f1("  AvgLatency=", avg_us, " us");
    uart_send_f1("  MinLatency=", min_us, " us");
    uart_send_f1("  MaxLatency=", max_us, " us");
    uart_send_f1("  Overhead%=", avg_us / 100.0f, " % of 10ms\r\n");

    if (avg_us < 10000) {
        uart_send("  [PASS] Real-time OK!\r\n");
    } else {
        uart_send("  [FAIL] Too slow.\r\n");
    }
    uart_send("=== END ===\r\n");
}
