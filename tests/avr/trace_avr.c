#include <avr_ioport.h>
#include <avr_timer.h>
#include <sim_avr.h>
#include <sim_elf.h>
#include <sim_io.h>
#include <sim_irq.h>
#include <sim_vcd_file.h>

#include <inttypes.h>
#include <stdio.h>
#include <stdlib.h>
#include <string.h>

#define MDA_FREQUENCY 16000000UL
#define MDA_FRAME_CYCLES 319488ULL

typedef struct {
  char port;
  int pin;
  const char *name;
} trace_signal_t;

enum { VSYNC_SIGNAL = 0 };

static const trace_signal_t signals[] = {
  {'B', 5, "VSYNC_PB5"},
  {'H', 6, "HSYNC_PH6"},
  {'B', 7, "VIDEO_PB7"},
  {'B', 6, "INTENSITY_PB6"},
};

static void fail(const char *message, const char *path) {
  if (path) {
    fprintf(stderr, "%s: %s\n", path, message);
  } else {
    fprintf(stderr, "%s\n", message);
  }
  exit(1);
}

// Run the dedicated timing fixture without collecting pixel waveforms.
// The one-second simulated deadline also detects a wait that never returns.
static void check_frame_waits(avr_t *avr) {
  const uint64_t deadline = avr->cycle + avr->frequency;
  uint64_t next_check = avr->cycle;
  unsigned status = 0;
  while (avr->cycle < deadline) {
    int state = avr_run(avr);
    if (state == cpu_Done || state == cpu_Crashed) {
      fail("timing fixture stopped before completing", NULL);
    }
    if (avr->cycle < next_check) continue;
    next_check = avr->cycle + MDA_FRAME_CYCLES;
    avr_ioport_state_t port;
    if (avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('A'), &port) != 0) {
      fail("cannot read timing fixture status", NULL);
    }
    if (port.ddr != 0xff) continue;
    status = port.pin;
    if (status == 0xff) {
      puts("Frame wait timing checks passed");
      return;
    }
    if (status & 0x80) {
      fprintf(stderr, "frame wait check %u failed\n", status & 0x7f);
      exit(1);
    }
  }
  fprintf(stderr, "frame wait checks timed out at check %u\n", status);
  exit(1);
}

int main(int argc, char **argv) {
  if (argc < 3 || argc > 6) {
    fprintf(stderr, "usage: %s FIRMWARE.elf OUTPUT.vcd [FRAMES] [DELAY_MS] [SCENE]\n", argv[0]);
    fprintf(stderr, "       %s TIMING_FIRMWARE.elf --frame-waits\n", argv[0]);
    return 2;
  }

  uint64_t frames = argc >= 4 ? strtoull(argv[3], NULL, 10) : 2;
  uint64_t delay_ms = argc >= 5 ? strtoull(argv[4], NULL, 10) : 0;
  if (argc >= 6 && (argv[5][0] < '0' || argv[5][0] > '7' || argv[5][1] != '\0')) {
    fail("scene must be a single digit 0-7", NULL);
  }
  unsigned scene = argc >= 6 ? (unsigned)(argv[5][0] - '0') : 0;
  if (frames == 0) {
    fail("frame count must be positive", NULL);
  }

  elf_firmware_t firmware;
  memset(&firmware, 0, sizeof(firmware));
  if (elf_read_firmware(argv[1], &firmware) != 0) {
    fail("cannot read ELF firmware", argv[1]);
  }

  const char *mcu = firmware.mmcu[0] ? firmware.mmcu : "atmega2560";
  avr_t *avr = avr_make_mcu_by_name(mcu);
  if (!avr) {
    fail("unsupported MCU", mcu);
  }
  if (avr_init(avr) != 0) {
    fail("cannot initialize MCU", mcu);
  }

  avr->frequency = firmware.frequency ? firmware.frequency : MDA_FREQUENCY;
  avr->log = LOG_ERROR;
  avr_load_firmware(avr, &firmware);

  if (argc == 3 && strcmp(argv[2], "--frame-waits") == 0) {
    check_frame_waits(avr);
    avr_terminate(avr);
    free(firmware.flash);
    free(firmware.eeprom);
    free(firmware.fuse);
    free(firmware.lockbits);
    return 0;
  }

  // PH5/PD1/PD0 correspond to scene bits 0/1/2. Keep grounded
  // inputs externally pulled low even when firmware enables its pull-ups.
  const unsigned selection_mask_h = 1 << 5;
  const unsigned selection_mask_d = (1 << 1) | (1 << 0);
  const unsigned grounded_h = (scene & 1) << 5;
  const unsigned grounded_d = (scene & 2) | ((scene & 4) >> 2);
  avr_ioport_external_t external_h = {
    .name = 'H', .mask = grounded_h, .value = 0
  };
  avr_ioport_external_t external_d = {
    .name = 'D', .mask = grounded_d, .value = 0
  };
  if (avr_ioctl(avr, AVR_IOCTL_IOPORT_SET_EXTERNAL('H'), &external_h) != 0 ||
      avr_ioctl(avr, AVR_IOCTL_IOPORT_SET_EXTERNAL('D'), &external_d) != 0) {
    fail("cannot configure external scene selection", NULL);
  }

  int state = cpu_Running;
  const uint64_t delay_end = avr->cycle + delay_ms * (avr->frequency / 1000);
  while (avr->cycle < delay_end && state != cpu_Done && state != cpu_Crashed) {
    state = avr_run(avr);
  }
  if (state == cpu_Crashed) {
    fail("firmware crashed during capture delay", argv[1]);
  }
  if (state == cpu_Done) {
    fail("firmware stopped during capture delay", argv[1]);
  }

  const uint64_t capture_start = avr->cycle;
  avr_vcd_t vcd;
  memset(&vcd, 0, sizeof(vcd));
  if (avr_vcd_init(avr, argv[2], &vcd, 1000) != 0) {
    fail("cannot initialize VCD output", argv[2]);
  }

  // simavr exposes PORTB latch writes on PB5 even when OC1A owns the
  // physical pin. Observe the actual Timer 1 compare output for VSYNC.
  avr_irq_t *vsync_irq = avr_io_getirq(
    avr, AVR_IOCTL_TIMER_GETIRQ('1'), TIMER_IRQ_OUT_COMP + AVR_TIMER_COMPA);
  if (!vsync_irq) {
    fail("cannot access simulated Timer 1 compare output", NULL);
  }

  for (size_t i = 0; i < sizeof(signals) / sizeof(signals[0]); ++i) {
    avr_irq_t *irq = i == VSYNC_SIGNAL ? vsync_irq : avr_io_getirq(
      avr, AVR_IOCTL_IOPORT_GETIRQ(signals[i].port), signals[i].pin);
    if (!irq) {
      fail("cannot access simulated output pin", signals[i].name);
    }
    if (avr_vcd_add_signal(&vcd, irq, 1, signals[i].name) != 0) {
      fail("cannot add VCD signal", signals[i].name);
    }
  }

  if (avr_vcd_start(&vcd) != 0) {
    fail("cannot start VCD capture", argv[2]);
  }

  // simavr starts VCD signals at x, even if a pin already has a stable
  // level. Seed the VCD observer IRQs only; never drive the MCU pin IRQs.
  for (size_t i = 0; i < sizeof(signals) / sizeof(signals[0]); ++i) {
    avr_ioport_state_t port;
    if (avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE(signals[i].port), &port) != 0) {
      fail("cannot read initial simulated pin state", signals[i].name);
    }
    // A capture started before pin initialization must not invent a level.
    if (port.ddr & (1 << signals[i].pin)) {
      if (i == VSYNC_SIGNAL) {
        if (!(avr_irq_get_flags(vsync_irq) & (IRQ_FLAG_INIT | IRQ_FLAG_FLOATING))) {
          avr_raise_irq(&vcd.signal[i].irq, vsync_irq->value & 1);
        }
      } else {
        avr_raise_irq(&vcd.signal[i].irq, (port.pin >> signals[i].pin) & 1);
      }
    }
  }

  const uint64_t end_cycle = avr->cycle + frames * MDA_FRAME_CYCLES;
  state = cpu_Running;
  while (avr->cycle < end_cycle && state != cpu_Done && state != cpu_Crashed) {
    state = avr_run(avr);
  }

  avr_vcd_stop(&vcd);
  avr_vcd_close(&vcd);

  if (state == cpu_Crashed) {
    fprintf(stderr,
      "%s: firmware crashed after %" PRIu64
      " cycles; partial VCD saved to %s\n",
      argv[1], (uint64_t)avr->cycle, argv[2]);
    exit(1);
  }
  if (state == cpu_Done) {
    fail("firmware stopped before the capture completed", argv[1]);
  }

  avr_ioport_state_t port_b;
  if (avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('B'), &port_b) != 0 ||
      !(port_b.ddr & (1 << signals[VSYNC_SIGNAL].pin))) {
    fail("VSYNC pin is not configured as an output", NULL);
  }

  avr_ioport_state_t port_h, port_d;
  if (avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('H'), &port_h) != 0 ||
      avr_ioctl(avr, AVR_IOCTL_IOPORT_GETSTATE('D'), &port_d) != 0 ||
      (port_h.ddr & selection_mask_h) != 0 ||
      (port_d.ddr & selection_mask_d) != 0 ||
      (port_h.pin & selection_mask_h) != (selection_mask_h & ~grounded_h) ||
      (port_d.pin & selection_mask_d) != (selection_mask_d & ~grounded_d)) {
    fail("simulated scene selection does not match the requested inputs", NULL);
  }

  printf("Captured %" PRIu64 " cycles at %u Hz on %s after %" PRIu64
    " ms delay (scene %u) -> %s\n",
    (uint64_t)(avr->cycle - capture_start), avr->frequency, avr->mmcu,
    delay_ms, scene, argv[2]);

  avr_terminate(avr);
  free(firmware.flash);
  free(firmware.eeprom);
  free(firmware.fuse);
  free(firmware.lockbits);
  return 0;
}
