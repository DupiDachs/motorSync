import numpy as np

# numpy 2.0 renamed trapz to trapezoid (trapz is deprecated); keep older numpy working
trapezoid = getattr(np, "trapezoid", None) or np.trapz

# The running accelerometer client is kept on Klipper's printer object:
# extended_template loads every function file as its own module, so module
# globals are not shared between the start and the evaluation function.
CLIENT_ATTR = "_motorsync_accel_client"


def _klipper_printer(printer):
    # The template's "printer" is a status wrapper holding the real printer
    return getattr(printer, "printer", printer)


def start_accel(printer, chip):
    # Start recording from now (the toolhead's last move time) on, like
    # ACCELEROMETER_MEASURE does, but in memory and without console output
    kprinter = _klipper_printer(printer)
    sensor = kprinter.lookup_object(chip)
    setattr(kprinter, CLIENT_ATTR, sensor.start_internal_client())
    return ""


def _stop_accel(printer):
    # Stop recording at the toolhead's last move time and return the samples
    # as arrays (time, x, y, z)
    kprinter = _klipper_printer(printer)
    client = getattr(kprinter, CLIENT_ATTR, None)
    if client is None:
        print("motorSync: no accelerometer measurement was started")
        return None
    setattr(kprinter, CLIENT_ATTR, None)

    toolhead = kprinter.lookup_object("toolhead")
    client.request_end_time = toolhead.get_last_move_time()
    toolhead.wait_moves()
    # The sensor delivers its samples in batches, so the last ones arrive a
    # little after the move ended. Wait for a batch reaching the end time
    # before closing the client (a closed client drops later batches).
    reactor = kprinter.get_reactor()
    deadline = reactor.monotonic() + 1.0
    while reactor.monotonic() < deadline:
        if any(m["data"] and m["data"][-1][0] >= client.request_end_time
               for m in client.msgs):
            break
        reactor.pause(reactor.monotonic() + 0.05)
    client.is_finished = True

    samples = client.get_samples()
    if not samples:
        return None
    return np.array([(s.time, s.accel_x, s.accel_y, s.accel_z) for s in samples]).T


def get_noise(printer):
    # Average of a measurement at rest: gravity and static offset per axis
    data = _stop_accel(printer)
    if data is None:
        return (1, 1, 1)
    return (float(np.average(data[1])), float(np.average(data[2])), float(np.average(data[3])))


# No longer returned (a small peak is the synchronized case, not noise); kept
# so MOTSYNC_RETRY_NOISY / MOTSYNC_RECORD in MotorSync.cfg still match
NOISY = 888888
# Window around the peak that is integrated (seconds)
BEFORE = 0.005
AFTER = 0.020
# Fewer samples before the window than this: the vibration level is unknown
MIN_BASELINE_SAMPLES = 5


def get_accel(printer, noise):
    data = _stop_accel(printer)
    if data is None:
        print("motorSync: unusable measurement (no samples)")
        return 999999
    time = data[0]

    # Remove gravity and static noise, then determine magnitude
    magnitude = np.sqrt((data[1] - noise[0])**2 + (data[2] - noise[1])**2 + (data[3] - noise[2])**2)

    # The peak is the snap of the stepper being enabled. The window is anchored
    # to it, so vibration elsewhere in the recording does not stretch it.
    max_ind = int(np.argmax(magnitude))
    t_peak = time[max_ind]
    window = (time >= t_peak - BEFORE) & (time <= t_peak + AFTER)

    # Vibration level before the snap (fans, ringing after the buzz, loose
    # parts): its RMS is subtracted. A peak that does not stand out from it is
    # NOT an error: at the synchronized position the snap is supposed to be
    # tiny, so such a measurement just comes out close to 0.
    before = magnitude[time < t_peak - BEFORE]
    baseline = 0.0
    if len(before) >= MIN_BASELINE_SAMPLES:
        baseline = float(np.sqrt(np.mean(before**2)))

    # Integrate over the window
    integral = float(trapezoid(np.clip(magnitude[window] - baseline, 0, None), time[window]))
    # A window of less than two samples has no area: that is a broken
    # measurement, not a perfect synchronization.
    if np.count_nonzero(window) < 2 or not np.isfinite(integral) or integral < 0:
        print("motorSync: unusable measurement (%d samples, %d in window)"
              % (len(magnitude), np.count_nonzero(window)))
        return 999999
    return integral
