#include <Arduino.h>
#include <MDA.h>
#include <math.h>

MDA display;
#include "christmas.h"

#define SCENE_PIN_BIT0 8
#define SCENE_PIN_BIT1 20
#define SCENE_PIN_BIT2 21

#define SCENE_BORDER 1
#define SCENE_DIAGONAL 2
#define SCENE_CHECKERBOARD 3
#define SCENE_QUADRANTS 4
#define SCENE_NOISE 5

void drawBorder() {
  for (unsigned x = 0; x < MDA_WIDTH; x++) {
    display.putpixel(x, 0, x % 2);
    display.putpixel(x, 16, 3);
    display.putpixel(x, 32, 1);
    display.putpixel(x, 64, 3);
    display.putpixel(x, MDA_HEIGHT - 1, x % 4);
  }
  for (unsigned y = 0; y < MDA_HEIGHT; y++) {
    display.putpixel(0, y, y % 2);
    display.putpixel(16, y, 3);
    display.putpixel(32, y, 1);
    display.putpixel(64, y, 3);
    display.putpixel(MDA_WIDTH - 1, y, y % 4);
  }
}

void drawDiagonal() {
  for (unsigned i = 0; i < MDA_HEIGHT; i++) {
    display.putpixel(i, i, i % 4);
  }
}

void drawCheckerboard() {
  for (unsigned x = 0; x < MDA_WIDTH; x++) {
    for (unsigned y = 0; y < MDA_HEIGHT; y++) {
      display.putpixel(x, y, (x + y) % 4);
    }
  }
}

void drawQuadrants() {
  display.fillrect(0, 0, MDA_WIDTH / 2, MDA_HEIGHT / 2, 0);
  display.fillrect(MDA_WIDTH / 2, 0, MDA_WIDTH / 2, MDA_HEIGHT / 2, 1);
  display.fillrect(0, MDA_HEIGHT / 2, MDA_WIDTH / 2, MDA_HEIGHT / 2, 2);
  display.fillrect(MDA_WIDTH / 2, MDA_HEIGHT / 2, MDA_WIDTH / 2, MDA_HEIGHT / 2, 3);
}

void drawNoise() {
  for (unsigned j = 0; j < 10000; j++) {
    display.putpixel(rand() % MDA_WIDTH, rand() % MDA_HEIGHT, j % 4);
  }
}

// Fixed-seed 16-bit LFSR: selected noise is stable and reproducible.
void drawSelectedNoise() {
  uint16_t state = 0xACE1;
  for (unsigned y = 0; y < MDA_HEIGHT; y++) {
    for (unsigned x = 0; x < MDA_WIDTH; x++) {
      state = (state >> 1) ^ ((state & 1) ? 0xB400 : 0);
      display.putpixel(x, y, state & 3);
    }
  }
}

byte readSceneSelection() {
  byte scene = 0;
  if (digitalRead(SCENE_PIN_BIT0) == LOW) scene |= 1;
  if (digitalRead(SCENE_PIN_BIT1) == LOW) scene |= 2;
  if (digitalRead(SCENE_PIN_BIT2) == LOW) scene |= 4;
  return scene;
}

void runDemoLoop() {
  drawBorder();
  display.delay(20000);
  drawDiagonal();
  display.delay(10000);
  drawCheckerboard();
  display.delay(10000);
  drawQuadrants();
  display.delay(10000);
  drawNoise();
}

void setup() {
  pinMode(SCENE_PIN_BIT0, INPUT_PULLUP);
  pinMode(SCENE_PIN_BIT1, INPUT_PULLUP);
  pinMode(SCENE_PIN_BIT2, INPUT_PULLUP);
  display.begin();
}

void loop() {
  static byte previousScene = 255;
  byte scene = readSceneSelection();
  bool changed = scene != previousScene;
  previousScene = scene;
  if (!changed && scene >= SCENE_BORDER && scene <= SCENE_NOISE) return;
  if (changed || scene != 0) display.clear(0);
  if (scene == 0) {
    Christmas::animate(changed);
    return;
  }
  switch (scene) {
    case SCENE_BORDER:
      drawBorder();
      break;
    case SCENE_DIAGONAL:
      drawDiagonal();
      break;
    case SCENE_CHECKERBOARD:
      drawCheckerboard();
      break;
    case SCENE_QUADRANTS:
      drawQuadrants();
      break;
    case SCENE_NOISE:
      drawSelectedNoise();
      break;
    default:
      runDemoLoop();
      break;
  }
}
