#ifndef SAFETY_MODES_TESLA_PREAP_H
#define SAFETY_MODES_TESLA_PREAP_H

// Pre-Autopilot Tesla Model S (2012-2014), selected by SAFETY_TESLA param
// flag 32 (TESLA_FLAG_PREAP) so no new SafetyModel enum value is needed.
// Prior art / credit: Tinkla (Boggyver), NotAutopilot, and BogPilot's
// bogpilot-1.0-testing pre-AP port. This implementation was written and
// verified independently against the 1.0 safety framework; see
// PREAP-1.0-PORT.md for what was adopted vs kept.
//
// Standalone safety mode for Pre-AP Model S: no Autopilot ECU, no harness
// relay, panda connects directly to the car's CAN bus (party bus 0, optional
// Bosch radar on bus 1, optional comma pedal interceptor on bus 0 or 2).
// Successor to the Tinkla/NotAutopilot pre-AP safety code.
//
// check_relay=false / disable_static_blocking=true on TX messages: there is
// no relay and no stock ECU to detect, so relay-malfunction detection would
// permanently block all TX. Forwarding (0<->2) is blocked in the fwd hook.
//
// All mutable state lives in SafetyState/SafetySetup (the dual A/B copies);
// there are no writable file-scope globals (see tests/test_globals.py).
// controls_allowed is only written via enter_controls()/exit_controls().
//
// GTW radar emulation (rx_all): the Bosch radar expects gateway-translated
// frames on bus 1. rx_all sees every RX frame, re-addresses/patches a fixed
// table of bus-0 frames and transmits them on bus 1 with skip_tx_hook=true.
// That bypass is gated, never ungated: it only fires when ALL of these hold:
//   - PREAP_FLAG_RADAR_EMULATION safety param flag is set,
//   - ignition is on (GTW_status 0x348 GTW_driveRailReq, counter-validated),
//   - no relay malfunction,
//   - source is bus 0, address+length exactly match the fixed table,
//   - destination is the fixed bus-1 address from the same table.
// The decision is computed in both safety copies (state stays identical);
// the actual can_send only happens in the primary copy so frames are not
// transmitted twice.
//
// RX checksum/counter: EPAS_sysStatus (0x370) checksum+counter are enforced.
// Other RX messages still ignore checksum/counter (algorithms not verified
// across pre-AP firmware; do not invent them). Verify 0x370 on-car: if a
// firmware variant's checksum differs, controls will exit on EPAS frames.

#include "opendbc/safety/declarations.h"

// Forward declarations for panda firmware CAN send (defined in can_common.h)
#if defined(STM32H7) || defined(STM32F4)
void can_send(CANPacket_t *to_push, uint8_t bus_number, bool skip_tx_hook);
void can_set_checksum(CANPacket_t *packet);
#endif

// Safety param flags (match opendbc/car/tesla/preap/interface.py)
#define TESLA_FLAG_PREAP                  32U
#define PREAP_FLAG_ENABLE_PEDAL           1U
#define PREAP_FLAG_RADAR_EMULATION        2U
#define PREAP_FLAG_RADAR_BEHIND_NOSECONE  4U
#define PREAP_FLAG_STALK_ACC              8U
// 16U was the "ignore door sensors" opt-in; doors no longer matter here. Do not reuse.
// 32U is TESLA_FLAG_PREAP
#define PREAP_FLAG_AUTO_WIPE              64U
#define PREAP_FLAG_AUTO_BEAM              128U
// Bits 8 to 11 are the NAPStalkPush setting. 0: the maximum moves by 1 or 5 per press, as the car does.
#define PREAP_STALK_PUSH_SHIFT            8U
// Bit 12: parked diagnostic commands (Toolbox through comma). Owner-directed
// 2026-12-29: unblock the diagnostic addresses after a warning prompt on the
// comma. The TX hook below is the real gate; this flag alone allows nothing.
#define PREAP_FLAG_DIAGNOSTIC_TX          4096U
#define PREAP_DIAG_TX_GAP_US              50000U  // min 50 ms between diagnostic frames
#define PREAP_STALK_PUSH_MASK             15U
// stalk_push.py has 450 ms here, between two frames of the stalk. Its clock and this one differ a little, so
// each direction has the side that leaves the higher maximum
#define PREAP_PUSH_REPEAT_FIRST_UP_US     420000U
#define PREAP_PUSH_REPEAT_FIRST_DOWN_US   480000U
#define PREAP_PUSH_REPEAT_US              300000U
#define PREAP_PUSH_GAP_US                 250000U  // no real frame for this long: that hold is over
#define PREAP_PUSH_MAX_CLICKS             20
// The experimental choices (nap_params.py)
// slow and go
#define PREAP_PUSH_HELD                   2
// by speed
#define PREAP_PUSH_FAST                   3
// match traffic
#define PREAP_PUSH_MATCH                  4
// calm traffic
#define PREAP_PUSH_CALM                   5
// gap
#define PREAP_PUSH_GAP                    6
// ramp
#define PREAP_PUSH_RAMP                   7
// pass
#define PREAP_PUSH_PASS                   8
// The host decides at 650 ms, see PREAP_PUSH_REPEAT_FIRST_UP_US
#define PREAP_PUSH_HELD_DOWN_US           680000U
#define PREAP_PUSH_HELD_UP_US             620000U
#define PREAP_PUSH_RAMP_US                400000U  // as the host
#define PREAP_PUSH_RAMP_FAST_US           200000U
#define PREAP_PUSH_RAMP_SLOW_CLICKS       5
#define PREAP_PUSH_RAMP_CLICKS            40

// What a full push does to the latched maximum, once it is more than a click
#define PREAP_JOB_NONE   0
#define PREAP_JOB_RETURN 1  // back to the driver's own from before a push down
#define PREAP_JOB_SLOW   2  // follows the car's speed down for as long as it is held
#define PREAP_JOB_NOW    3  // the present speed
#define PREAP_JOB_KEEP   4  // stays where it was

#define PREAP_STALK_FRESH_US 300000U   // wiper and beam frames need a real stalk frame this recent
#define PREAP_WIPE_GAP_US    1000000U  // between two single wipes
#define PREAP_BEAM_GAP_US    80000U    // between two beam frames

#define PREAP_SPOOF_ECHO_WINDOW_US 300000U  // echo of our own 0x45 spoof TX only
#define PREAP_SPOOF_ECHO_REARM_US  1000000U // a host spoof may open the echo window at most once per second
#define PREAP_UP_STEP_WAIT_US      1000000U // after an up-step, wait for readback to move (or 1 s)
#define PREAP_DRIVER_MOVE_SYNC_US  3000000U // after a real driver up/down move, follow the set speed for 3 s
#define PREAP_MOVE_HELD_US         450000U  // lever held down this long: the car repeats, more than was pressed counts
#define PREAP_MOVE_ANSWER_US       700000U  // and this long after its last frame (MOVE_*_MS in engagement.py)
// After firm steering, the driver's brake, or our own cancel in a hard slowdown, the
// next pull may keep the driver's earlier maximum this long (KEEP_MAX_MS in
// engagement.py). The time runs only while the car is fast enough for cruise.
#define PREAP_KEEP_MAX_US          90000000U
// 5-unit down steps (lever 8): longer spacing before and after one, and never
// under the speed stock cruise holds. 5-unit up steps are never allowed.
#define PREAP_STEP_WAIT_US          200000U
#define PREAP_FIVE_STEP_WAIT_US     500000U
#define PREAP_MIN_SET_MPH           18
#define PREAP_MIN_SET_KPH           29
#define PREAP_PULL_CANCEL_US        1000000U  // a host cancel this soon after a pull belongs to that pull
#define PREAP_GEAR_FRESH_US         500000U  // engage needs a known gear seen within 500ms
#define PREAP_GEAR_INVALID          0         // DI_gear DI_GEAR_INVALID (init: unknown)
#define PREAP_GEAR_PARK             1         // DI_gear DI_GEAR_P
#define PREAP_GEAR_REVERSE          2         // DI_gear DI_GEAR_R
#define PREAP_GEAR_DRIVE            4         // DI_gear DI_GEAR_D

// P, R, N or D. Invalid (0), SNA (7) and unused values are unknown.
static bool preap_gear_known(void) {
  return (safety.tesla_preap_gear >= PREAP_GEAR_PARK) && (safety.tesla_preap_gear <= PREAP_GEAR_DRIVE);
}

// Steering stays engaged in every gear, but no steering command goes out in
// reverse (the model looks forward) or while the gear is unknown.
static bool preap_steer_gear_ok(void) {
  return preap_gear_known() && (safety.tesla_preap_gear != PREAP_GEAR_REVERSE);
}

// Move the latched maximum by as much as the cluster's set speed moved since
// the driver's up or down press: never by more than was pressed, except down while
// the lever is held, which the car repeats.
// Same rule as _follow_driver_move in engagement.py.
static void preap_follow_driver_move(void) {
  int delta = safety.tesla_preap_move_count;
  if ((safety.tesla_preap_di_cruise_state == 2) && (safety.tesla_preap_move_from > 0)) {
    const int moved = safety.tesla_preap_di_cruise_set - safety.tesla_preap_move_from;
    if ((moved > 0) && (delta > moved)) {
      delta = moved;
    } else if ((moved < 0) && (delta < 0)) {
      if (safety.tesla_preap_move_held &&
          (safety_get_ts_elapsed(microsecond_timer_get(), safety.tesla_preap_move_held_us) < PREAP_MOVE_ANSWER_US)) {
        if (moved < safety.tesla_preap_move_count) {
          safety.tesla_preap_move_count = moved;
        }
        delta = moved;
      } else if (moved > delta) {
        delta = moved;
      } else {
        // something else moved it further: go by the presses
      }
    } else {
      // not moved yet, or not the way that was pressed: go by the presses
    }
  }
  int new_max = safety.tesla_preap_move_base + delta;
  if (new_max < 0) { new_max = 0; }
  if (new_max > 200) { new_max = 200; }
  safety.tesla_preap_driver_max_set = new_max;
}

static int preap_max(int a, int b) {
  return (a > b) ? a : b;
}

static int preap_min(int a, int b) {
  return (a < b) ? a : b;
}

static float preap_speed_units(void) {
  return vehicle_speed_ms(safety.vehicle_speed.values[0]) * (safety.tesla_preap_speed_units_kph ? 3.6f : 2.23694f);
}

// The brake keeps the maximum for the next pull while openpilot is engaged, and slower
// than cruise can go the time for that does not run: a red light may take longer.
static void preap_keep_max_waits(bool brake) {
  const uint32_t now_us = microsecond_timer_get();
  if (brake && safety.controls_allowed && (safety.tesla_preap_driver_max_set >= 0)) {
    safety.tesla_preap_keep_max = true;
    safety.tesla_preap_keep_max_us = now_us;
  }
  const float slow = safety.tesla_preap_speed_units_kph ? (float)PREAP_MIN_SET_KPH : (float)PREAP_MIN_SET_MPH;
  if (safety.tesla_preap_keep_max) {
    if (safety_get_ts_elapsed(now_us, safety.tesla_preap_keep_max_us) >= PREAP_KEEP_MAX_US) {
      safety.tesla_preap_keep_max = false;
    } else if (brake || (preap_speed_units() < slow)) {
      safety.tesla_preap_keep_max_us = now_us;
    } else {
      // the time runs
    }
  }
}

static void preap_push_reset(void) {
  safety.tesla_preap_push_dir = 0;
  safety.tesla_preap_return_max = -1;
}

// The experimental choices: what is this full push about by now?
static int preap_push_job(int dir, uint32_t held_us) {
  int job = PREAP_JOB_NONE;
  const int choice = safety_setup.tesla_preap_stalk_push;
  const int slow_or_return = (dir < 0) ? PREAP_JOB_SLOW : PREAP_JOB_RETURN;
  const bool held_long = held_us >= ((dir < 0) ? PREAP_PUSH_HELD_DOWN_US : PREAP_PUSH_HELD_UP_US);
  // slow and go
  if ((choice == PREAP_PUSH_HELD) && held_long) {
    job = slow_or_return;
  }
  // by speed
  if ((choice == PREAP_PUSH_FAST) && safety.tesla_preap_push_fast) {
    job = slow_or_return;
  }
  // match traffic
  if (choice == PREAP_PUSH_MATCH) {
    job = (dir < 0) ? PREAP_JOB_NOW : PREAP_JOB_RETURN;
  }
  // calm traffic: the host holds the lower ceiling
  if (choice == PREAP_PUSH_CALM) {
    job = (dir < 0) ? PREAP_JOB_KEEP : PREAP_JOB_RETURN;
  }
  // gap
  if (choice == PREAP_PUSH_GAP) {
    job = PREAP_JOB_KEEP;
  }
  // pass
  if ((choice == PREAP_PUSH_PASS) && held_long) {
    job = (dir < 0) ? PREAP_JOB_SLOW : PREAP_JOB_KEEP;
  }
  SAFETY_UNUSED(choice);
  SAFETY_UNUSED(slow_or_return);
  SAFETY_UNUSED(held_long);
  return job;
}

// The push has a job: base is the latched maximum from before it.
static int preap_push_job_max(bool starts, bool held) {
  const int base = safety.tesla_preap_push_base;
  const int own = preap_max(base, safety.tesla_preap_push_base_ret);
  const int speed = (int)(preap_speed_units() + 1.0f);  // to the next unit: never behind the host
  int new_max = starts ? base : preap_min(base, safety.tesla_preap_driver_max_set);  // the click that came first does not count
  if (safety.tesla_preap_push_job == PREAP_JOB_RETURN) {
    new_max = own;
    safety.tesla_preap_return_max = -1;
  } else {
    if ((safety.tesla_preap_push_job == PREAP_JOB_SLOW) && held) {
      new_max = preap_min(new_max, speed);
    }
    if ((safety.tesla_preap_push_job == PREAP_JOB_NOW) && starts) {
      new_max = preap_min(new_max, preap_max(speed, safety.tesla_preap_speed_units_kph ? PREAP_MIN_SET_KPH : PREAP_MIN_SET_MPH));
    }
    safety.tesla_preap_return_max = own;
  }
  return new_max;
}

// NAPStalkPush: what the driver's lever does to the latched maximum, frame by
// frame, from idle to idle. Same rules as stalk_push.py. The car jumps by 5 on a
// full push itself and the host takes that back, so it counts as one unit here, or
// has the job of an experimental choice: the only one that raises the maximum goes
// back to what it was before a push down. A small click counts one, and one more
// per 300 ms while real frames say that it is still held. Down never leaves the
// maximum higher than it was before, and a lost frame ends what is held.
static void preap_push_frame(int lever, uint32_t now_us) {
  const int dir = ((lever == 16) || (lever == 4)) ? 1 : (((lever == 32) || (lever == 8)) ? -1 : 0);
  const bool full = (lever == 4) || (lever == 8);
  const bool lost = safety_get_ts_elapsed(now_us, safety.tesla_preap_push_frame_us) > PREAP_PUSH_GAP_US;
  const bool ramp = (safety_setup.tesla_preap_stalk_push == PREAP_PUSH_RAMP) && full;
  safety.tesla_preap_push_frame_us = now_us;

  if ((dir == 0) || (safety.tesla_preap_driver_max_set < 0)) {
    safety.tesla_preap_push_dir = 0;
  } else {
    if (safety.tesla_preap_push_dir != dir) {
      safety.tesla_preap_push_dir = dir;
      safety.tesla_preap_push_base = safety.tesla_preap_driver_max_set;
      safety.tesla_preap_push_base_ret = safety.tesla_preap_return_max;
      safety.tesla_preap_push_count = 1;
      safety.tesla_preap_push_full = false;
      safety.tesla_preap_push_left = false;
      safety.tesla_preap_push_over = false;
      safety.tesla_preap_push_job = PREAP_JOB_NONE;
      // The host decides at 35 mph or 56 km/h. Close to that the answer that allows more, or it could not go back up.
      safety.tesla_preap_push_fast = preap_speed_units() >= ((safety.tesla_preap_speed_units_kph ? 56.0f : 35.0f) - ((float)dir * 1.5f));
      safety.tesla_preap_push_from_us = now_us;
      safety.tesla_preap_push_wait_us = (dir > 0) ? PREAP_PUSH_REPEAT_FIRST_UP_US : PREAP_PUSH_REPEAT_FIRST_DOWN_US;
    } else if (lost) {
      safety.tesla_preap_push_over = true;  // until the lever has been idle
    } else {
      // held
    }
    if (full && !safety.tesla_preap_push_full) {
      safety.tesla_preap_push_full = true;
      safety.tesla_preap_push_full_us = now_us;
    }
    if (!full && safety.tesla_preap_push_full) {
      safety.tesla_preap_push_left = true;
    }
    const bool held = full && !safety.tesla_preap_push_left && !safety.tesla_preap_push_over;
    const bool job_before = safety.tesla_preap_push_job != PREAP_JOB_NONE;
    if (held && !job_before) {
      safety.tesla_preap_push_job = preap_push_job(dir, safety_get_ts_elapsed(now_us, safety.tesla_preap_push_full_us));
    }

    int new_max;
    if (safety.tesla_preap_push_job != PREAP_JOB_NONE) {
      new_max = preap_push_job_max(!job_before, held);
    } else {
      // A held click down ends where cruise does
      const int min_set = safety.tesla_preap_speed_units_kph ? PREAP_MIN_SET_KPH : PREAP_MIN_SET_MPH;
      const bool room = (dir > 0) || ((safety.tesla_preap_push_base - safety.tesla_preap_push_count) > min_set);
      const bool counts = !safety.tesla_preap_push_over && (ramp ? !safety.tesla_preap_push_left : !safety.tesla_preap_push_full);
      const int most = ramp ? PREAP_PUSH_RAMP_CLICKS : PREAP_PUSH_MAX_CLICKS;
      if (counts && room && (safety.tesla_preap_push_count < most) &&
          (safety_get_ts_elapsed(now_us, safety.tesla_preap_push_from_us) >= safety.tesla_preap_push_wait_us)) {
        safety.tesla_preap_push_count += 1;
        safety.tesla_preap_push_from_us += safety.tesla_preap_push_wait_us;
        safety.tesla_preap_push_wait_us = PREAP_PUSH_REPEAT_US;
        if (ramp) {
          safety.tesla_preap_push_wait_us = (safety.tesla_preap_push_count < PREAP_PUSH_RAMP_SLOW_CLICKS) ? PREAP_PUSH_RAMP_US : PREAP_PUSH_RAMP_FAST_US;
        }
      }
      new_max = preap_max(preap_min(safety.tesla_preap_push_base + (dir * safety.tesla_preap_push_count), 200), 0);
      if ((dir > 0) && (new_max >= safety.tesla_preap_push_base_ret)) {
        safety.tesla_preap_return_max = -1;
      }
    }
    safety.tesla_preap_driver_max_set = new_max;
  }
}

// After slow and go the driver's foot may take the maximum back up, to the speed the
// car then has and never past what it was before the push. Not while cruise is on: its
// own power request reads as an accelerator pedal.
static void preap_push_foot(void) {
  bool slow_and_go = false;
  // slow and go
  slow_and_go |= safety_setup.tesla_preap_stalk_push == PREAP_PUSH_HELD;
  // by speed
  slow_and_go |= safety_setup.tesla_preap_stalk_push == PREAP_PUSH_FAST;
  if (slow_and_go && (safety.tesla_preap_return_max >= 0) && (safety.tesla_preap_push_dir == 0) && safety.gas_pressed &&
      (safety.tesla_preap_di_cruise_state != 2) && (safety.tesla_preap_driver_max_set >= 0)) {
    const int reached = preap_min((int)(preap_speed_units() + 0.5f), safety.tesla_preap_return_max);
    safety.tesla_preap_driver_max_set = preap_max(safety.tesla_preap_driver_max_set, reached);
  }
}

// Read 4 bytes little-endian, zero-filling past the actual frame length so
// short frames (e.g. ESP_115h, 6 bytes) never read stale buffer bytes.
static uint32_t preap_get_bytes_le(const CANPacket_t *msg, int start) {
  uint32_t ret = 0U;
  const int len = (int)GET_LEN(msg);
  for (int i = 0; i < 4; i++) {
    if ((start + i) < len) {
      ret |= ((uint32_t)msg->data[start + i]) << ((uint32_t)i * 8U);
    }
  }
  return ret;
}

static void preap_word_to_bytes(uint8_t *dst, uint32_t src) {
  dst[0] = (uint8_t)(src & 0xFFU);
  dst[1] = (uint8_t)((src >> 8U) & 0xFFU);
  dst[2] = (uint8_t)((src >> 16U) & 0xFFU);
  dst[3] = (uint8_t)((src >> 24U) & 0xFFU);
}

// ============================================
// Checksum and counter
// ============================================

static uint8_t tesla_preap_get_counter(const CANPacket_t *msg) {
  uint8_t counter = 0U;
  if (msg->addr == 0x370U) {
    counter = msg->data[6] & 0x0FU;  // EPAS_sysStatusCounter
  }
  return counter;
}

static uint32_t tesla_preap_get_checksum(const CANPacket_t *msg) {
  uint32_t checksum = 0U;
  if (msg->addr == 0x370U) {
    checksum = msg->data[7];  // EPAS_sysStatusChecksum
  } else if (msg->addr == 0x488U) {
    checksum = msg->data[3];  // DAS_steeringControlChecksum
  }
  return checksum;
}

static uint32_t tesla_preap_compute_checksum(const CANPacket_t *msg) {
  // Tesla byte-sum checksum: address bytes + all data bytes except checksum byte
  int checksum_byte = -1;
  if (msg->addr == 0x370U) {
    checksum_byte = 7;
  } else if (msg->addr == 0x488U) {
    checksum_byte = 3;
  }
  uint32_t chksum = 0U;
  if (checksum_byte != -1) {
    chksum = (uint32_t)(msg->addr & 0xFFU) + (uint32_t)((msg->addr >> 8U) & 0xFFU);
    const int len = (int)GET_LEN(msg);
    for (int i = 0; i < len; i++) {
      if (i != checksum_byte) {
        chksum += msg->data[i];
      }
    }
    chksum &= 0xFFU;
  }
  return chksum;
}

// CRC-8 (poly 0x1D, init 0xFF, xorout 0xFF) for steering angle re-addressing
static int preap_compute_crc8(uint32_t lo, uint32_t hi, int msg_len) {
  uint8_t crc = 0xFFU;
  for (int x = 0; x < msg_len; x++) {
    const uint8_t v = (x <= 3) ? (uint8_t)((lo >> (x * 8)) & 0xFFU) : (uint8_t)((hi >> ((x - 4) * 8)) & 0xFFU);
    crc = crc8_update(crc, v, 0x1DU);
  }
  return (int)(crc ^ 0xFFU);
}

static uint8_t preap_byte_sum_checksum(const CANPacket_t *pkt) {
  uint32_t chksum = (uint32_t)(pkt->addr & 0xFFU) + (uint32_t)((pkt->addr >> 8U) & 0xFFU);
  const int len = (int)GET_LEN(pkt);
  for (int i = 0; i < (len - 1); i++) {
    chksum += pkt->data[i];
  }
  return (uint8_t)(chksum & 0xFFU);
}

// ============================================
// GTW emulation (rx_all)
// ============================================

// Transmit one gateway frame on bus 1. Both copies record the decision;
// only the primary copy actually sends (skip_tx_hook is gated by the caller).
static void preap_gtw_send(CANPacket_t *pkt) {
  safety.tesla_preap_gtw_tx_count += 1U;
  safety.tesla_preap_gtw_last_addr = pkt->addr;
#if defined(STM32H7) || defined(STM32F4)
  if (safety_is_primary_copy()) {
    can_set_checksum(pkt);
    can_send(pkt, 1U, true);
  }
#else
  (void)pkt;
#endif
}

static void preap_radar_readdr(const CANPacket_t *src, uint16_t new_addr) {
  CANPacket_t pkt = {.bus = 1U, .addr = new_addr, .data_len_code = src->data_len_code, .extended = src->extended};
  const int len = (int)GET_LEN(src);
  for (int i = 0; i < len; i++) {
    pkt.data[i] = src->data[i];
  }
  preap_gtw_send(&pkt);
}

static void tesla_preap_rx_all_hook(const CANPacket_t *msg) {
  if (!safety_setup.tesla_preap) {
    return;  // modern Tesla safety mode: no gateway emulation
  }
  // Ignition: GTW_status (0x348) GTW_driveRailReq = byte0 bit0, counter is
  // the low nibble of byte 6 (GTW_statusCounter). Only trust sequential
  // counters, same as ignition.h. Tracked regardless of radar flag so the
  // gate is already correct if the flag is set.
  if (msg_matches(msg, 0x348U, 0U, 8U)) {
    const uint8_t counter = msg->data[6] & 0x0FU;
    if (safety.tesla_preap_ignition_counter_seen &&
        (counter == (uint8_t)((safety.tesla_preap_ignition_counter_prev + 1U) % 16U))) {
      safety.tesla_preap_ignition = (msg->data[0] & 0x01U) != 0U;
    }
    safety.tesla_preap_ignition_counter_prev = counter;
    safety.tesla_preap_ignition_counter_seen = true;
  }

  if (!safety_setup.tesla_preap_radar_emulation || !safety.tesla_preap_ignition || safety.relay_malfunction) {
    return;
  }

  // Radar status tracking (bus 1, informational only)
  if (msg->bus == 1U) {
    if ((msg->addr == 0x631U) && (safety.tesla_preap_radar_status == 0)) {
      safety.tesla_preap_radar_status = 1;
    }
    if ((msg->addr == 0x300U) && (safety.tesla_preap_radar_status == 1)) {
      safety.tesla_preap_radar_status = 2;
    }
    return;
  }
  if (msg->bus != 0U) {
    return;
  }

  const int len = (int)GET_LEN(msg);
  switch (msg->addr) {
    // Group A: simple re-addresses (source lengths from DBC/fingerprint)
    case 0x45U:  if (len == 8) { preap_radar_readdr(msg, 0x219U); } break;  // STW_ACTN_RQ
    case 0x108U: if (len == 8) { preap_radar_readdr(msg, 0x109U); } break;  // DI_torque1
    case 0x145U: if (len == 8) { preap_radar_readdr(msg, 0x149U); } break;  // ESP_145h
    case 0x20AU: if (len == 8) { preap_radar_readdr(msg, 0x159U); } break;  // BrakeMessage -> ESP_C
    case 0x308U: if (len == 8) { preap_radar_readdr(msg, 0x209U); } break;  // GTW_odo
    case 0x30AU: if (len == 8) { preap_radar_readdr(msg, 0x2D9U); } break;  // BC_status
    case 0x405U: if (len == 8) { preap_radar_readdr(msg, 0x2B9U); } break;  // VIP_405HS

    // Group B: GTW_carConfig (0x398) -> 0x2A9 with bitfield patching
    case 0x398U: {
      if (len == 8) {
        CANPacket_t pkt = {.bus = 1U, .addr = 0x2A9U, .data_len_code = msg->data_len_code, .extended = msg->extended};
        uint32_t lo = preap_get_bytes_le(msg, 0);
        uint32_t hi = preap_get_bytes_le(msg, 4);
        lo = (lo & 0xFFFFF33FU) | 0x100U | 0x440U;  // country=US, radar_type=Bosch
        hi = (hi & 0xCFFF0F0FU) | 0x10000000U |
             ((uint32_t)safety_setup.tesla_preap_radar_position << 4U) |
             ((uint32_t)safety_setup.tesla_preap_radar_epas_type << 12U);
        preap_word_to_bytes(&pkt.data[0], lo);
        preap_word_to_bytes(&pkt.data[4], hi);
        pkt.data[7] = preap_byte_sum_checksum(&pkt);
        preap_gtw_send(&pkt);
      }
      break;
    }

    // Group B: STW_ANGLHP_STAT (0x0E) -> 0x199 with SNA replacement
    case 0x0EU: {
      if (len == 8) {
        CANPacket_t pkt = {.bus = 1U, .addr = 0x199U, .data_len_code = msg->data_len_code, .extended = msg->extended};
        uint32_t lo = preap_get_bytes_le(msg, 0);
        uint32_t hi = preap_get_bytes_le(msg, 4);
        if (((lo >> 16U) & 0xFF3FU) == 0xFF3FU) {
          lo = (lo & 0x00C0FFFFU) | (0x0020U << 16U);
          hi = (hi & 0x00FFFFF0U) | 0x00000004U;  // force DELPHI sensor ID
          const int crc = preap_compute_crc8(lo, hi, 7);
          hi |= ((uint32_t)crc << 24U);
        }
        preap_word_to_bytes(&pkt.data[0], lo);
        preap_word_to_bytes(&pkt.data[4], hi);
        preap_gtw_send(&pkt);
      }
      break;
    }

    // Group C: ESP_115h (0x115, 6 bytes) -> 0x129 + synthetic DI_espControl (0x1A9)
    case 0x115U: {
      if (len == 6) {
        preap_radar_readdr(msg, 0x129U);
        const uint32_t hi_src = preap_get_bytes_le(msg, 4);
        const int counter = (int)((hi_src & 0xF0U) >> 4U) & 0x0F;
        const uint32_t syn_lo = 0x000C0000U | ((uint32_t)counter << 28U);
        const int cksm = (0x38 + 0x0C + (counter << 4)) & 0xFF;
        CANPacket_t pkt = {.bus = 1U, .addr = 0x1A9U, .data_len_code = 5U};
        preap_word_to_bytes(&pkt.data[0], syn_lo);
        preap_word_to_bytes(&pkt.data[4], (uint32_t)cksm);
        preap_gtw_send(&pkt);
      }
      break;
    }

    // Group C: DI_torque2 (0x118, 6 bytes) -> 0x119 + synthetic ESP_wheelSpeeds (0x169)
    case 0x118U: {
      if (len == 6) {
        preap_radar_readdr(msg, 0x119U);
        const uint32_t lo = preap_get_bytes_le(msg, 0);
        const int ws_counter = (int)(preap_get_bytes_le(msg, 4) & 0x0FU);
        const int raw_speed = (int)((0xFFF0000U & lo) >> 16U);
        int speed;
        if (raw_speed == 0xFFF) {
          speed = 0x1FFF;
        } else {
          const int mph_x100 = raw_speed * 5 - 2500;
          const int kph_x100 = mph_x100 * 1609 / 1000;
          speed = (kph_x100 < 0) ? 0 : ((kph_x100 / 4) & 0x1FFF);
        }
        const uint32_t ws_lo = (uint32_t)(speed | (speed << 13) | (speed << 26));
        uint32_t ws_hi = (uint32_t)((speed >> 6) | (speed << 7) | (ws_counter << 20)) & 0x00FFFFFFU;
        int ws_cksm = 0x76;
        ws_cksm = (ws_cksm + (int)(ws_lo & 0xFFU) + (int)((ws_lo >> 8U) & 0xFFU) +
                   (int)((ws_lo >> 16U) & 0xFFU) + (int)((ws_lo >> 24U) & 0xFFU)) & 0xFF;
        ws_cksm = (ws_cksm + (int)(ws_hi & 0xFFU) + (int)((ws_hi >> 8U) & 0xFFU) +
                   (int)((ws_hi >> 16U) & 0xFFU)) & 0xFF;
        ws_hi |= ((uint32_t)ws_cksm << 24U);
        CANPacket_t pkt = {.bus = 1U, .addr = 0x169U, .data_len_code = 8U};
        preap_word_to_bytes(&pkt.data[0], ws_lo);
        preap_word_to_bytes(&pkt.data[4], ws_hi);
        preap_gtw_send(&pkt);
      }
      break;
    }

    default: break;
  }
}

// ============================================
// RX hook (whitelisted messages only)
// ============================================

static void tesla_preap_rx_hook(const CANPacket_t *msg) {
  // Pedal interceptor GAS_SENSOR (0x552), bus 0 or 2 depending on wiring.
  // First bus seen wins; TX is restricted to that bus in the tx hook.
  // Gas threshold 650 raw from real pre-AP drive data (rest noise p99.9=602,
  // real press p10=607); Python DI_pedalPos is primary, this is a backstop.
  if (safety_setup.tesla_preap_enable_pedal && (msg->addr == 0x552U)) {
    if (safety.tesla_preap_pedal_can == -1) {
      safety.tesla_preap_pedal_can = (int)msg->bus;
    }
    if ((int)msg->bus == safety.tesla_preap_pedal_can) {
      const int pedal_val = ((int)msg->data[0] << 8) | (int)msg->data[1];
      safety.gas_pressed = pedal_val > 650;
    }
    return;
  }
  if (msg->bus != 0U) {
    return;
  }

  // EPAS_sysStatus (0x370): steering angle, hands-on level, disengage
  if (msg->addr == 0x370U) {
    const int angle_meas_new = (int)((((uint32_t)msg->data[4] & 0x3FU) << 8U) | msg->data[5]) - 8192;
    update_sample(&safety.angle_meas, angle_meas_new);

    const int hands_on_level = (int)msg->data[4] >> 6;
    const int eac_status = (int)msg->data[6] >> 5;
    const int eac_error_code = (int)msg->data[2] >> 4;

    // Disengage on hands-on override or EPAS rejecting steering commands
    // (error 6/7/8 = angle/rate validators, 9 = safety layer).
    const bool epas_rejecting = (eac_status == 0) && (eac_error_code >= 6) && (eac_error_code <= 9);
    safety.steering_disengage = (hands_on_level >= 3) || epas_rejecting;
    if (safety.steering_disengage && !safety.tesla_preap_steering_disengage_prev) {
      // Re-arm: reset cruise_engaged_prev so the next stalk pull is a
      // clean rising edge for enter_controls().
      pcm_cruise_check(false);
      safety.tesla_preap_keep_max = true;
      safety.tesla_preap_keep_max_us = microsecond_timer_get();
    }
    safety.tesla_preap_steering_disengage_prev = safety.steering_disengage;
  }

  // ESP_B (0x155): vehicle speed / moving
  if (msg->addr == 0x155U) {
    const float speed = ((float)(((uint32_t)msg->data[5] << 8U) | msg->data[6]) * 0.01f) * KPH_TO_MS;
    UPDATE_VEHICLE_SPEED(speed);
    safety.vehicle_moving = speed > (0.5f * KPH_TO_MS);
  }

  // DI_torque1 (0x108): gas from DI_pedalPos (byte 6, 0.4%/unit; >2% = raw>5,
  // matching Python PEDAL_DI_PRESSED) when no pedal interceptor is fitted.
  if ((msg->addr == 0x108U) && !safety_setup.tesla_preap_enable_pedal) {
    safety.gas_pressed = msg->data[6] > 5U;
    preap_push_foot();
  }

  // BrakeMessage (0x20A): brake does not drop lateral controls on pre-AP
  // (stock cruise cancels itself on brake; pedal/stalk-ACC longitudinal
  // brake handling is in the Python engagement FSM). Keep brake_pressed
  // false so generic_rx_checks does not exit controls on brake alone.
  if (msg->addr == 0x20AU) {
    safety.brake_pressed = false;
    preap_keep_max_waits(((msg->data[0] >> 2) & 0x03U) == 2U);  // driverBrakeStatus
  }

  // DI_state (0x368): cruise state for stalk-ACC TX gating + standstill.
  // DI_cruiseSet is byte 6, scale 1, display units (tesla_preap.dbc;
  // existing signal, verified by test_di_state_layout.py). Latched here
  // for the panda upward set-speed bound; readback alone never raises
  // the driver maximum (a runaway up-stepper must not raise its own cap).
  if (msg->addr == 0x368U) {
    const int cruise_state = ((int)msg->data[1] >> 4) & 0x0F;
    safety.tesla_preap_di_cruise_state = cruise_state;
    safety.tesla_preap_di_cruise_set = (int)msg->data[6];
    safety.tesla_preap_speed_units_kph = (msg->data[3] & 0x80U) != 0U;
    safety.tesla_preap_di_state_seen = true;
    if (cruise_state != 2) {
      safety.tesla_preap_move_from = 0;  // a set speed from after cruise was off is not what the last press did
    }
    // After a real driver move the maximum follows what the DI made of it
    // (held stalk, 2nd detent). Without one, readback never changes the latch.
    if ((safety.tesla_preap_driver_max_set >= 0) && safety.tesla_preap_driver_moved &&
        (safety_get_ts_elapsed(microsecond_timer_get(), safety.tesla_preap_last_driver_move_us) < PREAP_DRIVER_MOVE_SYNC_US)) {
      preap_follow_driver_move();
    }
    if (cruise_state == 3) {  // STANDSTILL
      safety.vehicle_moving = false;
    }
  }

  // DI_torque2 (0x118): gear. Init is unknown. A gear change does not exit
  // controls: the TX hook pauses steering in reverse or an unknown gear, and
  // allows cruise steps and the pedal only in Drive. Leaving Drive for another
  // known gear clears the driver maximum, so speed can go up again only after
  // a new stalk pull in Drive.
  if (msg->addr == 0x118U) {
    safety.tesla_preap_gear = ((int)msg->data[1] >> 4) & 0x07;
    safety.tesla_preap_gear_seen = true;
    safety.tesla_preap_gear_ts = microsecond_timer_get();
    if (preap_gear_known() && (safety.tesla_preap_gear != PREAP_GEAR_DRIVE)) {
      safety.tesla_preap_driver_max_set = -1;
      safety.tesla_preap_keep_max = false;
      preap_push_reset();
    }
  }

  // GTW_carState (0x318) carries the doors, hood and trunk. None of them
  // block or exit controls; the message is only watched for lost communication.

  // STW_ACTN_RQ (0x45): stalk engagement with echo-filtered cancel.
  // MC_STW_ACTN_RQ counter (byte 6 HIGH nibble, DBC 52|4@1+; the low bits
  // are WprSw6Posn, the wiper switch, which does not change frame to frame,
  // so reading them hid every stalk pull and cancel) dedupes retransmitted/echo
  // frames: a frame with the same counter as the previous one is not a new
  // driver action. Engage only on the lever transition into RWD. A cancel
  // with a fresh counter is honored immediately -- including within 600 ms
  // of the engage pull (audit blocker) -- except the echo of our own
  // spoofed CANCEL within PREAP_SPOOF_ECHO_WINDOW_US of its TX. A held
  // cancel repeats with fresh counters and cancels once that passes.
  if (msg->addr == 0x45U) {
    const uint8_t counter = msg->data[6] >> 4;
    const int lever = (int)msg->data[0] & 0x3F;
    const bool new_counter = !safety.tesla_preap_stalk_counter_seen ||
                             (counter != safety.tesla_preap_stalk_counter_prev);
    if (new_counter) {
      const uint32_t now_us = microsecond_timer_get();
      bool same_as_spoof = false;
      if ((lever == 2) && (safety.tesla_preap_stalk_lever_prev != 2)) {  // RWD pull = enable
        const bool gear_fresh = safety.tesla_preap_gear_seen && preap_gear_known() &&
                                (safety_get_ts_elapsed(now_us, safety.tesla_preap_gear_ts) < PREAP_GEAR_FRESH_US);
        if (gear_fresh) {
          preap_push_reset();
          // A fresh pull transition is a new engage request even if a
          // previous exit (heartbeat, rx lag) left cruise_engaged_prev set.
          pcm_cruise_check(false);
          pcm_cruise_check(true);
          safety.tesla_preap_last_stalk_engage_us = now_us;
          // Latch the driver maximum for the upward bound: current speed
          // (the engage spoof sets cruise there), or the cluster set speed
          // if cruise is ENABLED above that. A set speed below the current
          // speed is the car resuming an old one on this very pull. The
          // earlier maximum counts too shortly after firm steering or our
          // own cancel. No plausible speed leaves it unset and up-steps
          // stay blocked (fail closed), as they do for a pull outside Drive.
          if (safety.tesla_preap_gear != PREAP_GEAR_DRIVE) {
            safety.tesla_preap_driver_max_set = -1;
          } else {
            const float v_ms = vehicle_speed_ms(safety.vehicle_speed.values[0]);
            const float v_units = v_ms * (safety.tesla_preap_speed_units_kph ? 3.6f : 2.23694f);
            int new_max = (v_units >= 1.0f) ? (int)(v_units + 0.5f) : -1;
            if ((safety.tesla_preap_di_cruise_state == 2) && safety.tesla_preap_di_state_seen &&
                (safety.tesla_preap_di_cruise_set > new_max) && (safety.tesla_preap_di_cruise_set <= 200)) {
              new_max = safety.tesla_preap_di_cruise_set;
            }
            if (safety.tesla_preap_keep_max && (safety.tesla_preap_driver_max_set > new_max) &&
                (safety_get_ts_elapsed(now_us, safety.tesla_preap_keep_max_us) < PREAP_KEEP_MAX_US)) {
              new_max = safety.tesla_preap_driver_max_set;
            }
            safety.tesla_preap_driver_max_set = new_max;
            safety.tesla_preap_driver_moved = false;
          }
        }
      } else if (lever == 1) {  // FWD push = cancel
        const bool own_spoof_echo = (safety.tesla_preap_last_spoof_lever == 1) &&
          (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_spoof_tx_us) < PREAP_SPOOF_ECHO_WINDOW_US);
        if (!own_spoof_echo) {
          pcm_cruise_check(false);
          safety.tesla_preap_keep_max = false;
          preap_push_reset();
        }
      }
      if ((lever != 32) && (lever != 8)) {
        safety.tesla_preap_move_down = false;
      } else if (!safety.tesla_preap_move_down) {
        safety.tesla_preap_move_down = true;
        safety.tesla_preap_move_down_us = now_us;
      } else if (safety_get_ts_elapsed(now_us, safety.tesla_preap_move_down_us) >= PREAP_MOVE_HELD_US) {
        safety.tesla_preap_move_held = true;
        safety.tesla_preap_move_held_us = now_us;
        if (safety.tesla_preap_driver_moved &&
            (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_driver_move_us) < PREAP_DRIVER_MOVE_SYNC_US)) {
          safety.tesla_preap_last_driver_move_us = now_us;
        }
      } else {
        // a tap so far
      }
      if (safety_setup.tesla_preap_stalk_push != 0) {
        const bool own_echo = (safety.tesla_preap_last_spoof_lever == lever) && (lever != 0) &&
          (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_spoof_tx_us) < PREAP_SPOOF_ECHO_WINDOW_US);
        if (!own_echo) {
          preap_push_frame(lever, now_us);
        }
      }
      // Real driver up/down moves the latched maximum by the step the DI
      // applies natively. Our own spoof echo (same lever shortly after
      // our TX) must not: that is exactly the runaway this bound stops.
      if (((lever == 16) || (lever == 4) || (lever == 32) || (lever == 8)) &&
          (safety_setup.tesla_preap_stalk_push == 0) && (safety.tesla_preap_stalk_lever_prev != lever)) {
        const bool own_spoof_echo = (safety.tesla_preap_last_spoof_lever == lever) &&
          (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_spoof_tx_us) < PREAP_SPOOF_ECHO_WINDOW_US);
        if (!own_spoof_echo && (safety.tesla_preap_driver_max_set >= 0)) {
          const int step = ((lever == 4) || (lever == 8)) ? 5 : 1;
          const int delta = ((lever == 16) || (lever == 4)) ? step : -step;
          if (!safety.tesla_preap_driver_moved ||
              (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_driver_move_us) >= PREAP_DRIVER_MOVE_SYNC_US)) {
            safety.tesla_preap_move_base = safety.tesla_preap_driver_max_set;
            safety.tesla_preap_move_from = (safety.tesla_preap_di_cruise_state == 2) ? safety.tesla_preap_di_cruise_set : 0;
            safety.tesla_preap_move_count = 0;
          }
          safety.tesla_preap_move_count += delta;
          safety.tesla_preap_last_driver_move_us = now_us;
          safety.tesla_preap_driver_moved = true;
          preap_follow_driver_move();
        }
        same_as_spoof = own_spoof_echo;
      }
      // A press that starts right after our own step looks like its echo. Still
      // held after the echo window, it counts as the driver's.
      safety.tesla_preap_stalk_lever_prev = same_as_spoof ? 0 : lever;
    }
    for (int i = 0; i < 8; i++) {
      safety.tesla_preap_stalk_frame[i] = msg->data[i];
    }
    safety.tesla_preap_stalk_frame_us = microsecond_timer_get();
    safety.tesla_preap_stalk_frame_seen = true;
    safety.tesla_preap_stalk_counter_prev = counter;
    safety.tesla_preap_stalk_counter_seen = true;
  }
}

// ============================================
// TX hook
// ============================================

// One press of the wiper button: the newest real stalk frame again, with only
// that button, the counter and the checksum changed. The cruise lever must be
// idle in both, so this can't be a cruise, turn signal or horn request.
static bool preap_wipe_frame_ok(const CANPacket_t *msg, uint32_t now_us) {
  bool ok = safety_setup.tesla_preap_auto_wipe && (safety.tesla_preap_gear == PREAP_GEAR_DRIVE) &&
            safety.tesla_preap_stalk_frame_seen &&
            (safety_get_ts_elapsed(now_us, safety.tesla_preap_stalk_frame_us) < PREAP_STALK_FRESH_US) &&
            (!safety.tesla_preap_wiped || (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_wipe_us) >= PREAP_WIPE_GAP_US));
  const uint8_t *real = safety.tesla_preap_stalk_frame;
  ok = ok && ((real[0] & 0x3FU) == 0U) && ((real[2] & 0x30U) == 0U) && (msg->data[2] == (real[2] | 0x10U));  // WprWashSw_Psd = TIPWIPE
  for (int i = 0; i < 6; i++) {
    if ((i != 2) && (msg->data[i] != real[i])) {
      ok = false;
    }
  }
  const uint8_t next_counter = ((real[6] >> 4) + 1U) & 0x0FU;
  return ok && ((msg->data[6] & 0x0FU) == (real[6] & 0x0FU)) && ((msg->data[6] >> 4) == next_counter);
}

// DAS_bodyControls: may only ask for low beams (1) or have no opinion (0), and
// only while the driver holds the beam lever at high. Everything else in it is
// fixed: headlights on, wipers "invalid", no turn signals, no hazards.
static bool preap_beam_frame_ok(const CANPacket_t *msg, uint32_t now_us) {
  bool ok = safety_setup.tesla_preap_auto_beam && (safety.tesla_preap_gear == PREAP_GEAR_DRIVE) &&
            safety.tesla_preap_stalk_frame_seen &&
            (safety_get_ts_elapsed(now_us, safety.tesla_preap_stalk_frame_us) < PREAP_STALK_FRESH_US) &&
            (((safety.tesla_preap_stalk_frame[2] >> 2) & 0x03U) == 1U) &&  // HiBmLvr_Stat
            (!safety.tesla_preap_beam_sent || (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_beam_us) >= PREAP_BEAM_GAP_US));
  const uint8_t decision = (msg->data[1] >> 2) & 0x03U;
  ok = ok && (msg->data[0] == 0xF1U) && ((msg->data[1] & 0x83U) == 0U) && (decision <= 1U);
  for (int i = 2; i < 6; i++) {
    if (msg->data[i] != 0U) {
      ok = false;
    }
  }
  return ok && ((msg->data[6] & 0x0FU) == 0U) && (msg->data[7] == preap_byte_sum_checksum(msg));
}

// Diagnostic requests (UDS over ISO-TP): battery unit 0x602 (public-report
// evidence: drivetrain-bus diagnostic address, reachability from bus 0 is
// what the parked reachability stage proves) and steering unit 0x730 (in
// this repo's fingerprints). No other diagnostic address is whitelisted.
// Fail closed: flag set, gear Park known and fresh, speed zero, controls
// not allowed, bus 0, length 8, sane ISO-TP first byte, rate limited.
static bool preap_diagnostic_frame_ok(const CANPacket_t *msg, uint32_t now_us) {
  const uint8_t pci = msg->data[0] >> 4;  // ISO-TP frame type
  bool ok = safety_setup.tesla_preap_diagnostic_tx && (msg->bus == 0U) && (GET_LEN(msg) == 8U) &&
            !safety.controls_allowed &&
            safety.tesla_preap_gear_seen && (safety.tesla_preap_gear == PREAP_GEAR_PARK) &&
            (safety_get_ts_elapsed(now_us, safety.tesla_preap_gear_ts) < PREAP_GEAR_FRESH_US) &&
            (vehicle_speed_ms(safety.vehicle_speed.values[0]) == 0.0f) &&
            (pci <= 3U) &&  // single / first / consecutive / flow-control only
            (!safety.tesla_preap_diag_tx_seen ||
             (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_diag_tx_us) >= PREAP_DIAG_TX_GAP_US));
  if ((pci == 0U) && ((msg->data[0] & 0x0FU) == 0U)) {
    ok = false;  // single frame must carry 1..7 payload bytes
  }
  return ok;
}

static bool tesla_preap_tx_hook(const CANPacket_t *msg) {
  const AngleSteeringLimits PREAP_STEERING_LIMITS = {
    .max_angle = 3600,  // 360 deg, EPAS faults above this
    .angle_deg_to_can = 10.0f,
    .frequency = 50U,
  };
  // Same platform as HW1/HW2/HW3 Model S: mass-normalized vehicle model,
  // wheelbase 2.960 m, steer ratio 15.0. Must match the Python limiter.
  const AngleSteeringParams PREAP_STEERING_PARAMS = {
    .slip_factor = -0.0005666f,
    .steer_ratio = 15.0f,
    .wheelbase = 2.96f,
  };

  bool violation = false;

  if (msg->addr == 0x488U) {  // DAS_steeringControl, bus 0 only
    const int raw_angle_can = (int)((((uint32_t)msg->data[0] & 0x7FU) << 8U) | msg->data[1]);
    const int desired_angle = raw_angle_can - 16384;
    const int steer_control_type = (int)msg->data[2] >> 6;
    const bool steer_control_enabled = steer_control_type == 1;
    if (msg->bus != 0U) {
      violation = true;
    }
    if (steer_angle_cmd_checks_vm(desired_angle, steer_control_enabled, PREAP_STEERING_LIMITS, PREAP_STEERING_PARAMS)) {
      violation = true;
    }
    if ((steer_control_type != 0) && (steer_control_type != 1)) {
      violation = true;
    }
    if (steer_control_enabled && !preap_steer_gear_ok()) {
      violation = true;
    }
  } else if (msg->addr == 0x214U) {  // EPB_epasControl: EAC allow
    const int epas_control_type = (int)msg->data[0] & 0x07;  // EPB_epasEACAllow
    if (msg->bus != 0U) {
      violation = true;
    }
    if (epas_control_type > 1) {
      violation = true;
    }
    // Enabling EPAS external angle control requires controls_allowed and a
    // gear it may steer in; disabling (mode 0) is always allowed.
    if ((epas_control_type == 1) && (!safety.controls_allowed || !preap_steer_gear_ok())) {
      violation = true;
    }
  } else if (msg->addr == 0x45U) {  // STW_ACTN_RQ stalk spoof, bus 0 only
    // CANCEL (1) always allowed. SET_ACCEL (16) engage spoof only while
    // controls allowed; as a +1 speed step (cruise ENABLED) it also needs
    // the stalk-ACC flag. DECEL 1-unit (32) is a speed step: stalk-ACC
    // flag + controls + cruise ENABLED + 200ms rate limit. DECEL 5-unit (8)
    // is the same with 500ms before and after it and a lowest set speed.
    // ACCEL 5-unit (4) and MAIN (2) spoofs are never allowed. Apart from
    // CANCEL, nothing is allowed outside Drive.
    const int lever = (int)msg->data[0] & 0x3F;
    const bool in_drive = safety.tesla_preap_gear == PREAP_GEAR_DRIVE;
    const bool is_speed_step = (lever == 32) || (lever == 8) || (lever == 4) ||
                               ((lever == 16) && (safety.tesla_preap_di_cruise_state == 2));
    if (msg->bus != 0U) {
      violation = true;
    } else if (lever == 0) {
      const uint32_t now_us = microsecond_timer_get();
      if (preap_wipe_frame_ok(msg, now_us)) {
        safety.tesla_preap_last_wipe_us = now_us;
        safety.tesla_preap_wiped = true;
      } else {
        violation = true;
      }
    } else if (lever == 1) {
      // cancel: always allowed
    } else if ((lever == 16) && !is_speed_step) {
      if (!safety.controls_allowed || !in_drive) {
        violation = true;
      }
    } else if (is_speed_step) {
      const uint32_t now_us = microsecond_timer_get();
      // Upward bound (audit blocker): a +1 step may never take the set
      // speed past the latched driver maximum. Unset maximum or unseen
      // DI_state blocks up-steps (fail closed); down-steps are unaffected.
      const bool up_step_over_max = (lever == 16) &&
        (!safety.tesla_preap_di_state_seen || (safety.tesla_preap_driver_max_set < 0) ||
         ((safety.tesla_preap_di_cruise_set + 1) > safety.tesla_preap_driver_max_set) ||
         // previous up-step not yet seen in readback: a lagging readback
         // must not let two steps through and overshoot the maximum
         ((safety_get_ts_elapsed(now_us, safety.tesla_preap_last_up_step_us) < PREAP_UP_STEP_WAIT_US) &&
          (safety.tesla_preap_di_cruise_set <= safety.tesla_preap_last_up_step_set)));
      const int min_set = safety.tesla_preap_speed_units_kph ? PREAP_MIN_SET_KPH : PREAP_MIN_SET_MPH;
      const bool five_step_too_low = (lever == 8) &&
        (!safety.tesla_preap_di_state_seen || ((safety.tesla_preap_di_cruise_set - 5) < min_set));
      const uint32_t step_wait = ((lever == 8) || safety.tesla_preap_last_step_five) ? PREAP_FIVE_STEP_WAIT_US : PREAP_STEP_WAIT_US;
      if (!safety_setup.tesla_preap_stalk_acc || !safety.controls_allowed || !in_drive ||
          (safety.tesla_preap_di_cruise_state != 2) || (lever == 4) ||
          up_step_over_max || five_step_too_low ||
          (safety_get_ts_elapsed(now_us, safety.tesla_preap_last_stalk_step_us) < step_wait)) {
        violation = true;
      } else {
        safety.tesla_preap_last_stalk_step_us = now_us;
        safety.tesla_preap_last_step_five = lever == 8;
        if (lever == 16) {
          safety.tesla_preap_last_up_step_us = now_us;
          safety.tesla_preap_last_up_step_set = safety.tesla_preap_di_cruise_set;
        }
      }
    } else {
      violation = true;
    }
    if (!violation && (lever != 0)) {  // a wipe must not touch the cruise echo window
      // A host CANCEL is always allowed, but it may open the driver-cancel
      // echo window at most once per second: a host that repeats CANCEL
      // must not be able to mask a driver's held cancel indefinitely.
      const uint32_t tx_now = microsecond_timer_get();
      if ((lever != 1) || (safety_get_ts_elapsed(tx_now, safety.tesla_preap_last_cancel_arm_us) >= PREAP_SPOOF_ECHO_REARM_US)) {
        safety.tesla_preap_last_spoof_tx_us = tx_now;
        safety.tesla_preap_last_spoof_lever = lever;
        if (lever == 1) {
          safety.tesla_preap_last_cancel_arm_us = tx_now;
          // Not the cancel that follows every first pull: this one is a hard
          // slowdown, and the driver's maximum still stands afterwards.
          if (safety.controls_allowed && (safety.tesla_preap_di_cruise_state == 2) &&
              (safety_get_ts_elapsed(tx_now, safety.tesla_preap_last_stalk_engage_us) >= PREAP_PULL_CANCEL_US)) {
            safety.tesla_preap_keep_max = true;
            safety.tesla_preap_keep_max_us = tx_now;
          }
        }
      }
    }
  } else if (msg->addr == 0x3E9U) {  // DAS_bodyControls, dipped beams
    const uint32_t now_us = microsecond_timer_get();
    if ((msg->bus == 0U) && preap_beam_frame_ok(msg, now_us)) {
      safety.tesla_preap_last_beam_us = now_us;
      safety.tesla_preap_beam_sent = true;
    } else {
      violation = true;
    }
  } else if (msg->addr == 0x551U) {  // comma pedal GAS_COMMAND
    // ENABLE bit = data[4] bit7, GAS_COMMAND = bytes 0-1 big-endian
    // (physical 0 = raw 450). ENABLE=1 is authoritative actuation, gated by
    // get_longitudinal_allowed(). ENABLE=0 is driver passthrough release;
    // still require near-zero command as defense in depth.
    // Bus is restricted to the bus the pedal interceptor was seen on
    // (0x552); before it is seen, pedal TX is blocked (fail closed).
    if (!safety_setup.tesla_preap_enable_pedal ||
        (safety.tesla_preap_pedal_can == -1) ||
        ((int)msg->bus != safety.tesla_preap_pedal_can)) {
      violation = true;
    } else {
      const bool pedal_enable = (msg->data[4] & 0x80U) != 0U;
      const int raw_gas_cmd = ((int)msg->data[0] << 8) | (int)msg->data[1];
      if (pedal_enable) {
        if (!get_longitudinal_allowed() || (safety.tesla_preap_gear != PREAP_GEAR_DRIVE)) {
          violation = true;
        }
      } else if (raw_gas_cmd > 500) {
        violation = true;
      }
    }
  } else if ((msg->addr == 0x602U) || (msg->addr == 0x730U)) {  // diagnostic requests, parked only
    const uint32_t now_us = microsecond_timer_get();
    if (preap_diagnostic_frame_ok(msg, now_us)) {
      safety.tesla_preap_last_diag_tx_us = now_us;
      safety.tesla_preap_diag_tx_seen = true;
    } else {
      violation = true;
    }
  } else {
    // Anything else (including DAS_control 0x2B9, which pre-AP must never
    // send: there is no DAS ECU and no AEB/longitudinal command path)
    // is blocked. The TX whitelist already excludes it; this is depth.
    violation = true;
  }

  return !violation;
}

// ============================================
// Forwarding hook
// ============================================

static bool tesla_preap_fwd_hook(int bus_num, int addr) {
  (void)bus_num;
  (void)addr;
  // No AP ECU on bus 2; block default 0<->2 forwarding. Radar bus-1 traffic
  // reaches the host via RX, gateway frames are sent explicitly by rx_all.
  return true;
}

// ============================================
// Init
// ============================================

static safety_config tesla_preap_init(uint16_t param) {
  safety_setup.tesla_preap_enable_pedal = GET_FLAG(param, PREAP_FLAG_ENABLE_PEDAL);
  safety_setup.tesla_preap_radar_emulation = GET_FLAG(param, PREAP_FLAG_RADAR_EMULATION);
  safety_setup.tesla_preap_radar_behind_nosecone = GET_FLAG(param, PREAP_FLAG_RADAR_BEHIND_NOSECONE);
  safety_setup.tesla_preap_stalk_acc = GET_FLAG(param, PREAP_FLAG_STALK_ACC);
  safety_setup.tesla_preap_auto_wipe = GET_FLAG(param, PREAP_FLAG_AUTO_WIPE);
  safety_setup.tesla_preap_auto_beam = GET_FLAG(param, PREAP_FLAG_AUTO_BEAM);
  safety_setup.tesla_preap_diagnostic_tx = GET_FLAG(param, PREAP_FLAG_DIAGNOSTIC_TX);
  // Only for following by stalk steps: nothing else goes by the latched maximum
  safety_setup.tesla_preap_stalk_push = safety_setup.tesla_preap_stalk_acc ? (int)((param >> PREAP_STALK_PUSH_SHIFT) & PREAP_STALK_PUSH_MASK) : 0;
  safety_setup.tesla_preap_radar_position = safety_setup.tesla_preap_radar_behind_nosecone ? 1 : 0;
  safety_setup.tesla_preap_radar_epas_type = 0;

  safety.tesla_preap_di_cruise_state = 0;
  safety.tesla_preap_last_stalk_step_us = 0U;
  safety.tesla_preap_last_step_five = false;
  safety.tesla_preap_pedal_can = -1;
  safety.tesla_preap_gear = PREAP_GEAR_INVALID;  // unknown until DI_torque2 seen
  safety.tesla_preap_gear_seen = false;
  safety.tesla_preap_gear_ts = 0U;
  safety.tesla_preap_last_stalk_engage_us = 0U;
  safety.tesla_preap_stalk_counter_prev = 0U;
  safety.tesla_preap_stalk_counter_seen = false;
  safety.tesla_preap_stalk_lever_prev = 0;
  safety.tesla_preap_steering_disengage_prev = false;
  safety.tesla_preap_ignition = false;
  safety.tesla_preap_ignition_counter_prev = 0U;
  safety.tesla_preap_ignition_counter_seen = false;
  safety.tesla_preap_radar_status = 0;
  safety.tesla_preap_last_spoof_tx_us = 0U;
  safety.tesla_preap_last_spoof_lever = 0;
  safety.tesla_preap_di_cruise_set = 0;
  safety.tesla_preap_di_state_seen = false;
  safety.tesla_preap_speed_units_kph = false;
  safety.tesla_preap_driver_max_set = -1;
  safety.tesla_preap_last_cancel_arm_us = 0U;
  safety.tesla_preap_last_up_step_us = 0U;
  safety.tesla_preap_last_up_step_set = 0;
  safety.tesla_preap_last_driver_move_us = 0U;
  safety.tesla_preap_driver_moved = false;
  safety.tesla_preap_move_base = 0;
  safety.tesla_preap_move_from = 0;
  safety.tesla_preap_move_count = 0;
  safety.tesla_preap_move_down = false;
  safety.tesla_preap_move_down_us = 0U;
  safety.tesla_preap_move_held = false;
  safety.tesla_preap_move_held_us = 0U;
  safety.tesla_preap_keep_max = false;
  safety.tesla_preap_keep_max_us = 0U;
  safety.tesla_preap_push_dir = 0;
  safety.tesla_preap_push_base = 0;
  safety.tesla_preap_push_count = 0;
  safety.tesla_preap_push_over = false;
  safety.tesla_preap_push_base_ret = -1;
  safety.tesla_preap_push_full = false;
  safety.tesla_preap_push_left = false;
  safety.tesla_preap_push_fast = false;
  safety.tesla_preap_push_job = PREAP_JOB_NONE;
  safety.tesla_preap_push_full_us = 0U;
  safety.tesla_preap_return_max = -1;
  safety.tesla_preap_push_frame_us = 0U;
  safety.tesla_preap_push_from_us = 0U;
  safety.tesla_preap_push_wait_us = PREAP_PUSH_REPEAT_FIRST_UP_US;
  for (int i = 0; i < 8; i++) {
    safety.tesla_preap_stalk_frame[i] = 0U;
  }
  safety.tesla_preap_stalk_frame_us = 0U;
  safety.tesla_preap_stalk_frame_seen = false;
  safety.tesla_preap_last_wipe_us = 0U;
  safety.tesla_preap_wiped = false;
  safety.tesla_preap_last_beam_us = 0U;
  safety.tesla_preap_beam_sent = false;
  safety.tesla_preap_last_diag_tx_us = 0U;
  safety.tesla_preap_diag_tx_seen = false;
  safety.tesla_preap_gtw_tx_count = 0U;
  safety.tesla_preap_gtw_last_addr = 0U;

  static const CanMsg PREAP_TX_MSGS[] = {
    {0x488, 0, 4, .check_relay = false, .disable_static_blocking = true},  // DAS_steeringControl
    {0x214, 0, 3, .check_relay = false, .disable_static_blocking = true},  // EPB_epasControl
    {0x551, 0, 6, .check_relay = false, .disable_static_blocking = true},  // pedal (bus restricted in tx hook)
    {0x551, 2, 6, .check_relay = false, .disable_static_blocking = true},  // pedal (bus restricted in tx hook)
    {0x45,  0, 8, .check_relay = false, .disable_static_blocking = true},  // STW_ACTN_RQ stalk spoof
    {0x3E9, 0, 8, .check_relay = false, .disable_static_blocking = true},  // DAS_bodyControls, dipped beams only
    {0x602, 0, 8, .check_relay = false, .disable_static_blocking = true},  // BMS diagnostic request (parked gate in TX hook)
    {0x730, 0, 8, .check_relay = false, .disable_static_blocking = true},  // EPS diagnostic request (parked gate in TX hook)
  };

  // 0x370 checksum+counter enforced; other messages ignore checksum/counter
  // until their algorithms are verified (see header comment).
  static const RxCheck preap_rx_checks[] = {
    {.msg = {{0x370, 0, 8, .frequency = 25U,  .max_counter = 15U, .ignore_quality_flag = true}, {0}, {0}}},  // EPAS_sysStatus
    {.msg = {{0x108, 0, 8, .frequency = 100U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // DI_torque1
    {.msg = {{0x118, 0, 6, .frequency = 100U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // DI_torque2
    {.msg = {{0x20A, 0, 8, .frequency = 50U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // BrakeMessage
    {.msg = {{0x368, 0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // DI_state
    {.msg = {{0x318, 0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // GTW_carState
    {.msg = {{0x45,  0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // STW_ACTN_RQ
    {.msg = {{0x155, 0, 8, .frequency = 50U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},  // ESP_B
  };

  // Pedal variant adds GAS_SENSOR (0x552) on bus 0 or 2. Separate array so
  // cars without a pedal don't trip rx-check lagging on a missing message.
  static const RxCheck preap_rx_checks_with_pedal[] = {
    {.msg = {{0x370, 0, 8, .frequency = 25U,  .max_counter = 15U, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x108, 0, 8, .frequency = 100U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x118, 0, 6, .frequency = 100U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x20A, 0, 8, .frequency = 50U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x368, 0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x318, 0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x45,  0, 8, .frequency = 10U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x155, 0, 8, .frequency = 50U,  .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}, {0}}},
    {.msg = {{0x552, 0, 6, .frequency = 50U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true},
             {0x552, 2, 6, .frequency = 50U, .ignore_checksum = true, .ignore_counter = true, .ignore_quality_flag = true}, {0}}},  // GAS_SENSOR
  };

  return safety_setup.tesla_preap_enable_pedal ? BUILD_SAFETY_CFG(preap_rx_checks_with_pedal, PREAP_TX_MSGS)
                                               : BUILD_SAFETY_CFG(preap_rx_checks, PREAP_TX_MSGS);
}


#endif  // SAFETY_MODES_TESLA_PREAP_H
