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


def get_accel(printer, noise):
    data = _stop_accel(printer)
    if data is None:
        print("motorSync: unusable measurement (no samples)")
        return 999999
    time = data[0]

    # Remove gravity and static noise, then determine magnitude
    magnitude = np.sqrt((data[1] - noise[0])**2 + (data[2] - noise[1])**2 + (data[3] - noise[2])**2)

    # Determine representative index of maximum acceleration
    max_ind = np.argmax(magnitude)
    index_start = np.argmax(magnitude > magnitude[max_ind]/2)

    # Determine sensible timeframe (time at peak/2 ... +20ms after peak)
    after = 0.020
    index_end = np.abs(time - (time[max_ind] + after)).argmin()

    # These checks should not be necessary
    if (index_start < 0):
        index_start = 0
    elif (index_start >= len(magnitude)-1):
        index_start = len(magnitude)-2
        index_end = len(magnitude)
    if (index_end > len(magnitude)-1):
        index_end = len(magnitude)-1
    elif (index_end <= 0):
        index_end = 1
        index_start = 0
    if (index_end < index_start):
        stash = index_end
        index_end = index_start
        index_start = stash
    elif (index_end == index_start):
        index_end = index_start+1

    # Integrate over timeframe
    integral = float(trapezoid(magnitude[index_start:index_end], time[index_start:index_end]))
    # A window of less than two samples has no area: that is a broken
    # measurement, not a perfect synchronization.
    if index_end - index_start < 2 or not np.isfinite(integral) or integral <= 0:
        print("motorSync: unusable measurement (%d samples, window %d..%d)"
              % (len(magnitude), index_start, index_end))
        return 999999
    return integral
