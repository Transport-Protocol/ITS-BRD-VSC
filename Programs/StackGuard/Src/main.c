/**
 ******************************************************************************
 * @file    main.c
 * @author  Franz Korf
 * @brief   Kleines Testprogramm fuer neu erstelle Fonts.
 ******************************************************************************
 */
/* Includes ------------------------------------------------------------------*/

#include "LCD_GUI.h"
#include "init.h"
#include "lcd.h"
#include "stackguard.h"
#include "stm32f4xx_hal.h"

#define STACK_SIZE   2048  // check gegen Startup Code notwendig

int test(int arr_on_head_size){
   int erg = 0;
   char arr[arr_on_head_size];
   for (unsigned int i = 0; i < sizeof(arr); i++ ) {
      arr[i] = (char) i;
   }
   for (unsigned int i = 0; i < sizeof(arr); i++ ) {
      erg += (int) arr[i];
   }
   return erg;
}

static const int POLL_DELAY = 10000;

void hold_on_false(bool cond, char *test) {
   lcdPrintS(test);
   if (cond) {
      lcdPrintlnS(" passed.");
   } else {
      lcdPrintlnS(" failed.");
      while (1) {
         HAL_Delay(POLL_DELAY);
      }
   }
}

int test_ok(void) {
   return test(STACK_SIZE / 2);  
}

int test_fail(void) {
   return test(STACK_SIZE - STACK_GUARD_SIZE + 10);  
}

int main(void) {
   initITSboard(); // Initialisierung des ITS Boards

   GUI_init(DEFAULT_BRIGHTNESS); // Initialisierung des LCD Boards mit Touch

   lcdPrintlnS("Stack Guard Test");

   // Test in Endlosschleife
   while (1) {
      stack_guard_init();
      test_ok();
      hold_on_false(stack_guard_check(), "Test 1");

      test_fail();
      hold_on_false(!stack_guard_check(), "Test 2");

      test_ok();
      // Fehler muss immer noch vorliegen
      hold_on_false(!stack_guard_check(), "Test 3");

      HAL_Delay(POLL_DELAY);
   }
}

// EOF
