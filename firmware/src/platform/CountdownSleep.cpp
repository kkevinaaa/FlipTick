#include "CountdownSleep.h"
#if FLIPTICK_LAB
#include "../config/BoardConfig.h"
#include <Arduino.h>
#include <driver/gpio.h>
#include <esp_sleep.h>
#include <esp_timer.h>
#include <hal/usb_serial_jtag_ll.h>

namespace fliptick {
void CountdownSleep::observe(TimeMs now,const Snapshot& state,const InputFrame& input) {
    const bool counting=state.state==AppState::Countdown;
    if(!counting || !counting_ || input.activity || input.tap || input.shake || input.settingsActivity ||
       state.stableFace!=lastFace_ || state.rotation!=lastRotation_)idleSince_=now;
    counting_=counting;lastFace_=state.stableFace;lastRotation_=state.rotation;
}
bool CountdownSleep::run(TimeMs deadline) {
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
    error=gpio_wakeup_enable(gpio_num_t(board::kAccelerometerIntPin),GPIO_INTR_HIGH_LEVEL);
    if(!error)error=esp_sleep_enable_gpio_wakeup();
    const int64_t remainingUs=int64_t(deadline)*1000-esp_timer_get_time();
    pinBefore=gpio_get_level(gpio_num_t(board::kAccelerometerIntPin));
    if(error || remainingUs<2000 || pinBefore) {
        esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
        gpio_wakeup_disable(gpio_num_t(board::kAccelerometerIntPin));
        return false;
    }
    error=esp_sleep_enable_timer_wakeup(uint64_t(remainingUs));
    if(error) {
        esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
        gpio_wakeup_disable(gpio_num_t(board::kAccelerometerIntPin));return false;
    }
    // Native USB cannot operate in Light-sleep. Explicit detach/re-enumeration
    // is the same hardware-tested workaround as the isolated sleep experiment.
    USB_SERIAL_JTAG.conf0.pad_pull_override=1;
    USB_SERIAL_JTAG.conf0.dp_pullup=0;
    USB_SERIAL_JTAG.conf0.dp_pulldown=1;
    USB_SERIAL_JTAG.conf0.dm_pullup=0;
    USB_SERIAL_JTAG.conf0.dm_pulldown=1;
    const int64_t entered=esp_timer_get_time();enteredAt=entered/1000;
    remainingBefore=deadline>enteredAt?deadline-enteredAt:0;
    error=esp_light_sleep_start();
    const int64_t woke=esp_timer_get_time();wokeAt=woke/1000;sleptUs=woke-entered;
    cause=int(esp_sleep_get_wakeup_cause());
    pinAfter=gpio_get_level(gpio_num_t(board::kAccelerometerIntPin));++count;
    esp_sleep_disable_wakeup_source(ESP_SLEEP_WAKEUP_ALL);
    gpio_wakeup_disable(gpio_num_t(board::kAccelerometerIntPin));
    usb_serial_jtag_ll_enable_pad(true);
    USB_SERIAL_JTAG.conf0.dp_pulldown=0;
    USB_SERIAL_JTAG.conf0.dm_pulldown=0;
    USB_SERIAL_JTAG.conf0.dp_pullup=1;
    USB_SERIAL_JTAG.conf0.pad_pull_override=0;
    return true;
}
void CountdownSleep::publish(JsonDocument& doc) const {
    doc["countdown_sleep_idle_seconds"]=idleSeconds;
    doc["mcu_sleeping"]=false;doc["sleep_count"]=count;
    doc["sleep_error"]=error;doc["wake_cause"]=cause;
    doc["sleep_entered_ms"]=enteredAt;doc["sleep_woke_ms"]=wokeAt;
    doc["sleep_duration_us"]=sleptUs;doc["sleep_gpio_before"]=pinBefore;doc["sleep_gpio_after"]=pinAfter;
    doc["sleep_remaining_before_ms"]=remainingBefore;doc["sleep_remaining_after_ms"]=remainingAfter;
    doc["sleep_gpio_probe"]=probe;
}
}
#endif
