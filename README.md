# motorSync

This repository contains klipper Macros and python scripts to do motor synchronization for AWD 3D printers. It has been applied and verified on a VZbot.

WARNING: Please apply the script standalone first. Check the output. If everything makes sense, incorporate it in your flow.

[Update 2026-July-14]: Range parameter added (can be used like 'MOTSYNC_SYNC RANGE=0.25' for optimizing within a range of a quarter of a fullstep). Accelerometer is now read from config. No need to adapt in Macro.

[Update 2026-December]: Adaptive search that stops as soon as the minimum is confirmed. `range` is now the search limit and defaults to +/- 2 fullsteps (a stepper's whole electrical cycle); the new `initial_step` (default a quarter fullstep) is the step the search starts with. Both can be given per call: `MOTSYNC_SYNC RANGE=2.0 STEP=0.25`. A result at the search limit is reported as a warning.

[Update 2026-December]: The accelerometer is read directly in memory instead of via `ACCELEROMETER_MEASURE` and CSV files in /tmp. Each measurement waits until its samples have really been recorded (`M400`), and empty or broken measurements are rejected instead of counting as perfect. The console output is condensed to one line per measurement and a result per axis; `motorSync_noise.py` is merged into `motorSync_accel.py` (remove its old link in `~/klipper_functions`).

## Prerequisite

Install https://github.com/droans/klipper_extras (i.e. https://github.com/droans/klipper_extras/tree/main/extended_macro). The synchronization procedure makes use of python scripts from within klipper Macros.
At the moment, there is a small bug within the klipper_extras installer. If prompted to update your printer_data/config/moonraker.conf for updating the
repository, prompt with no to complete. Add the update section to your printer_data/config/moonraker.conf manually.

## Installation

The folder structure of the repository represents the home directory. Copy the provided files accordingly OR create symbolic links. Using links has the advantage that updates of the repository will automatically apply when pulling the changes from GitHub.

Clone the repository in your home directory.
```
cd
git clone https://github.com/DupiDachs/motorSync.git
```
This is the file that records the accelerometer and evaluates motor synchronization and noise.
```
cd
mkdir klipper_functions
cd klipper_functions
ln -s ../motorSync/klipper_functions/motorSync_accel.py motorSync_accel.py
```
Symbolic link for the yaml file for letting klipper know where to find the python files.
```
cd
mkdir printer_data/functions
cd printer_data/functions
ln -s ../../motorSync/printer_data/functions/config.yaml config.yaml
```
Symbolic link to the config file containing the motorSync Macros.
```
cd
cd printer_data/config
ln -s ../../motorSync/printer_data/config/MotorSync.cfg MotorSync.cfg
```
Take a look at `motorSync/printer_data/config/printer.cfg` and add the changes to your `printer.cfg` file.

### Changes to printer_data/config/motorSync.cfg
- no other changes required anymore with newest version, but you can play with range, etc. See the file for this.
 
## Usage

The synchronization macro is executed with `MOTSYNC_SYNC`. Call this before starting a print. There is no need to PAUSE or RESUME your print.

## Some background

The Macro does not use any delayed gcode, PAUSE or RESUME, and it still stops as soon as it is done.
Klipper expands a macro's template once, when the macro is called, and a macro cannot call itself. Nested macros, however, are only expanded when they are reached.
`MOTSYNC_OPTIMIZE_AXIS` therefore schedules up to `max_iter` calls of `MOTSYNC_STEP`. Each step reads the current search state, takes at most one measurement and does nothing once the minimum has been found.

The search per axis:
1. Measure the current position.
2. Walk downhill with `initial_step` (a quarter fullstep by default), never leaving `range` (+/- 2 fullsteps by default).
3. When both neighbours are worse, halve the step and continue on the side of the lower neighbour.
4. Stop as soon as both neighbours are worse at the finest step (1/32 fullstep, at least one microstep).

Every measurement is cached, so no position is measured twice. Depending on how far off the motors are, this takes about 6 to 12 measurements per axis instead of a fixed number.

The Macro determines static noise of your accelerometer (and gravity) and removes it from the measurement, which makes the approach more reliable.

To bring down the quality of the synchronization to a single number, the peak vibration is determined and then the area of the chart is determined within an (arbitrary) 20ms timespan. The data that was cleaned from noise looks like this:

<img src="Vibrations.png" width="500">

Now the magnitude is calculated and the area between the two markers is calculated via integration, representing the quality of the synchronization.

<img src="Magnitude.png" width="500">

## Kudos
Kudos goes to Altzbox with his initial script: https://github.com/altzbox/motors_sync/wiki/Motor-synchronization-on-printers-with-QuadXY-kinematics-(AWD)
I tried to improve on some of the limitations.

Differences between the two scripts
|                   | motors_sync                                                                           | motorSync                                                 |
|-------------------|---------------------------------------------------------------------------------------|-----------------------------------------------------------|
| master            | python script invoced via system call. uses klippy.serial to invoke klipper movements | klipper Macro. uses klipper_extras to call python scripts |
| timing            | hard coded manually                                                                   | klipper times Macro automatically                         |
| PAUSE&RESUME macro| needed to synchronize Python and Klipper                                              | Not needed. Klipper is master of the timing               |
| motor sync factor | determined by highest peaks of magnitude and moving average                           | integrate to determine area of magnitude                  |

motors_sync has a big potential of speedup using the BUZZ Macro of motorSync. Getting a result accurate to a 1/32 fullstep took 46sec + homing with the previous fixed-iteration search. With the adaptive search, the example below took 27sec + homing for both axes (16 measurements).

## Example output
A VZbot 330 with a Beacon accelerometer and 32 microsteps.
```
$ MOTSYNC_SYNC
MOTSYNC: start (beacon, 32 microsteps, fullstep 0.2 mm)
MOTSYNC: x 0: 244.0
MOTSYNC: x 8: 13.5
MOTSYNC: x 16: 465.3
MOTSYNC: x 4: 153.8
MOTSYNC: x 12: 188.0
MOTSYNC: x 6: 82.6
MOTSYNC: x 10: 94.1
MOTSYNC: x 7: 35.9
MOTSYNC: x 9: 39.3
MOTSYNC: x done: 8 microsteps, factor 13.5 (9 measurements)
MOTSYNC: y 0: 39.7
MOTSYNC: y 8: 339.3
MOTSYNC: y -8: 301.0
MOTSYNC: y -4: 180.8
MOTSYNC: y 4: 122.1
MOTSYNC: y 2: 30.1
MOTSYNC: y 1: 15.4
MOTSYNC: y done: 1 microsteps, factor 15.4 (7 measurements)
```
