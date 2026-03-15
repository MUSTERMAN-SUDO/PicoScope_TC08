# LabVIEW Building Guide: Combined PicoScope 2000 + TC-08 VI

Step-by-step instructions for building a single LabVIEW VI that combines
PicoScope 2000 oscilloscope measurements with USB TC-08 thermocouple
temperature readings, displaying temperatures as digital indicators with
selectable active channels.

## Prerequisites

- LabVIEW 2015 or later
- PicoScope 2000 Series SDK (provides `ps2000.dll` and `PicoScope2000.llb`)
- USB TC-08 SDK (provides `usbtc08.dll` and `USBTC08Lib` SubVI library)
- NI DAQmx drivers (for ULx AI/AO SubVIs, if analog I/O is needed)
- NI LabVIEW Report Generation Toolkit (for Excel export, optional)

## Reference Files

The following existing VIs serve as the basis for the combined solution:

- `PicoScope2000ExampleBlock_Andrey_AO.vi` — PicoScope block acquisition, signal generator, voltage/current display, PID, Excel export
- `USBTC08StreamingExample.vi` — TC-08 streaming with 9 channels (cold junction + 8 thermocouples)

---

## Part 1: Front Panel Design

Create a new VI and design the front panel with three visual sections using
Decorations (Insert > Decorations > Flat Frame).

### Section 1: PicoScope 2000 Controls & Indicators (Left Side)

#### Controls (copy from existing `PicoScope2000ExampleBlock_Andrey_AO.vi`):

| Control | Type | Notes |
|---------|------|-------|
| Channel A Enable | Boolean (toggle) | Mechanical action: Switch When Pressed |
| Channel A Coupling | Enum (AC, DC) | |
| Channel A Range | Enum (20mV..20V) | Values: 20, 50, 100, 200, 500, 1000, 2000, 5000, 10000, 20000 |
| Channel B Enable | Boolean (toggle) | Same as Ch A |
| Channel B Coupling | Enum (AC, DC) | |
| Channel B Range | Enum (20mV..20V) | |
| Trigger Source | Enum (Ch A, Ch B, None) | None = value 5 in ps2000 API |
| Trigger Threshold | Numeric I16 | ADC counts |
| Trigger Direction | Enum (Rising, Falling) | |
| Auto Trigger (ms) | Numeric I16 | 0 = wait forever |
| Timebase | Numeric U16 | Index value (0-255) |
| Number of Samples | Numeric I32 | |
| RUN | Boolean | Latch When Released |

#### Signal Generator Controls:

| Control | Type | Notes |
|---------|------|-------|
| Offset Voltage | Numeric I32 | In microvolts (uV) |
| Peak-to-Peak | Numeric U32 | In microvolts (uV) |
| Wave Type | Enum | Sine=0, Square=1, Triangle=2, RampUp=3, RampDown=4, DC=5 |
| Start Frequency | Numeric DBL | Hz |
| Stop Frequency | Numeric DBL | Hz |
| Increment | Numeric DBL | Hz |
| Dwell Time | Numeric DBL | Seconds |
| SET SIG GEN | Boolean | Latch When Released |

#### Indicators (Digital Style):

| Indicator | Type | Format |
|-----------|------|--------|
| Voltage A | Numeric DBL | Silver style, `.2f` |
| Voltage B | Numeric DBL | Silver style, `.2f` |
| DC Value | Numeric DBL | |
| RMS Value | Numeric DBL | |
| Frequency | Numeric DBL | Hz |
| Amplitude | Numeric DBL | mV |
| Current | Numeric DBL | Optional, derived |

### Section 2: TC-08 Temperature Channels (Right Side)

#### Configuration Controls:

| Control | Type | Notes |
|---------|------|-------|
| Mains Frequency | Enum or Radio (50Hz, 60Hz) | |
| Ch1 Enable .. Ch8 Enable | 8 x Boolean toggle | Controls channel visibility |
| Ch1 TC Type .. Ch8 TC Type | 8 x Enum (K,J,T,E,B,N,R,S) | Thermocouple type |

#### Temperature Indicators (Digital Style):

Create 9 digital indicators matching the style of the PicoScope voltage indicators:

1. Right-click an existing voltage indicator on the Front Panel > **Copy**
2. Paste 9 times
3. Rename labels: "Cold Junction", "Ch 1 Temp (C)", "Ch 2 Temp (C)", ... "Ch 8 Temp (C)"
4. Right-click each > Properties > Display Format > Floating Point, 2 decimal places
5. Ensure Representation is **DBL**

The Cold Junction indicator is always visible. Ch 1-8 indicators will be
shown/hidden dynamically based on the Enable checkboxes (see Block Diagram
instructions below).

### Section 3: Common Controls (Bottom)

| Control/Indicator | Type | Notes |
|-------------------|------|-------|
| STOP | Boolean | Latch When Released |
| File Path | File Path control | For Excel/CSV export |
| LOG DATA | Boolean | Latch When Released |
| Status | String indicator | Shows connection/error status |
| Error Out | Error Cluster | Standard LabVIEW error cluster |

---

## Part 2: Block Diagram Design

### Step 1: Outer While Loop

1. Place a **While Loop** encompassing the entire diagram
2. Wire the **STOP** button to the conditional terminal (Stop If True)
3. Add Error wire through **shift registers**

### Step 2: Flat Sequence Structure

Inside the While Loop, place a **Flat Sequence Structure** with 3 frames:
**Initialize**, **Run**, **Cleanup**.

### Step 3: Initialize Frame

#### PicoScope Initialization:

1. **Open unit**: Place a Call Library Function Node (CLFN):
   - Library: `ps2000.dll`
   - Function: `ps2000_open_unit`
   - Calling convention: `stdcall`
   - Return type: `int16` (this IS the handle)
   - Store return in a wire/local variable → `PS Handle`

2. **Set channels**: Place two instances of `set_channel.vi` from `PicoScope2000.llb`:
   - Wire `PS Handle` to handle input
   - Wire Channel enum, Enable, Coupling, Range from front panel controls

3. **Set trigger**: Place CLFN for `ps2000_set_trigger`:
   - Parameters: `handle(I16), source(I16), threshold(I16), direction(I16), delay(I16), auto_ms(I16)`

#### TC-08 Initialization:

4. **Open unit**: Place `USBTC08OpenUnit.vi` from `USBTC08Lib`
   - Returns TC-08 handle → store as `TC Handle`

5. **Set mains**: Place `USBTC08SetMainsFrequency.vi`
   - Wire `TC Handle` and mains frequency selection

6. **Configure channels**: Use a **For Loop** (i = 1 to 8):
   - Inside the loop, place a **Case Structure** gated by the corresponding `ChN Enable` Boolean
   - **True case**: Place `USBTC08ChannelSetting.vi`
     - Wire `TC Handle`, channel number (loop index + 1), thermocouple type
   - **False case**: Place `USBTC08ChannelSetting.vi` with type = space character (ASCII 32, disabled)
   - Pass error wire through both cases

### Step 4: Run Frame — Main Acquisition Loop

This frame contains a nested **While Loop** for continuous operation.

#### PicoScope Block Acquisition (Event-Driven):

Use a **Case Structure** gated by the RUN button:

**True Case** (RUN pressed):

1. `ps2000_run_block` CLFN:
   - Params: `handle(I16), no_of_samples(I32), timebase(I16), oversample(I16), &time_indisposed(I32*)`

2. **Poll loop**: Small While Loop calling `ps2000_ready` CLFN until nonzero:
   - Add **Wait (ms)** of 1 ms inside poll loop

3. `ps2000_get_times_and_values` CLFN:
   - Params: `handle(I16), &times(I32[]), &bufferA(I16[]), &bufferB(I16[]), &bufferC(I16[]), &bufferD(I16[]), &overflow(I16*), timeUnits(I16), no_of_values(I32)`
   - Pre-allocate arrays using **Initialize Array** nodes

4. **ADC to mV conversion**: Multiply buffer values by `(range_mV / 32767.0)`

5. Wire voltage array to `Basic Averaged DC-RMS.vi` (from `madcrms.llb`)
   - Outputs: DC value, RMS value

6. Wire voltage array to `Extract Single Tone Information.vi` (from `matone.llb`)
   - Outputs: Frequency (Hz), Amplitude

7. Wire all results to the digital indicators

#### Signal Generator (Event-Driven):

Use a **Case Structure** gated by SET SIG GEN button:

**True Case**: `ps2000_set_sig_gen_built_in` CLFN:
- Params: `handle(I16), offsetVoltage(I32), pkToPk(U32), waveType(I16), startFreq(FLOAT), stopFreq(FLOAT), increment(FLOAT), dwellTime(FLOAT), sweepType(I16), sweeps(U16)`
- **CRITICAL**: Frequency parameters MUST be `float` (single precision), not `double`!

#### TC-08 Temperature Reading (Parallel):

Place a **separate inner While Loop** or **Timed Loop** running alongside the PicoScope loop:

1. Call `USBTC08StreamingRun.vi` once before the loop to start streaming
2. Inside the loop, call `USBTC08StreamingGetTemp.vi`:
   - Returns an array of 9 temperatures (index 0 = cold junction, 1-8 = channels)
3. Use **Index Array** to extract each temperature value
4. Wire each value to its corresponding digital indicator
5. Add a **Wait (ms)** node with the desired polling interval (e.g., 1000 ms)

### Step 5: Show/Hide Temperature Channels — Property Nodes

This is the key feature for selectable active channels.

For **each** temperature indicator and its associated TC type dropdown:

1. On the Front Panel, right-click the indicator → **Create** → **Property Node** → **Visible**
2. This creates a **Property Node** on the Block Diagram that accepts a Boolean input
3. Wire the corresponding `ChN Enable` Boolean control to this Visible property

**Recommended approach using Event Structure:**

Instead of polling enable checkboxes every loop iteration, use an **Event Structure**:

1. Place an **Event Structure** inside the main While Loop
2. Add a **"Value Change"** event case for each `ChN Enable` control (right-click Event Structure border → Add Event Case)
3. In each event case, wire the Boolean to:
   - `ChN Temp Indicator.Visible` Property Node
   - `ChN TC Type Dropdown.Visible` Property Node
   - Any associated decoration/label visibility
4. Also in the True path: call `USBTC08ChannelSetting.vi` to enable the channel
5. In the False path: call `USBTC08ChannelSetting.vi` with type = space to disable

The wiring pattern for each channel:

```
[ChN Enable Boolean] ──┬──> [Property Node: ChN Temp.Visible]
                        ├──> [Property Node: ChN TC Type.Visible]
                        └──> [Case Structure]
                              ├─ True:  USBTC08ChannelSetting(handle, N, tc_type)
                              └─ False: USBTC08ChannelSetting(handle, N, ' ')
```

Add a **Timeout** event case (e.g., 100 ms) that handles continuous temperature
reading updates from the TC-08 and PicoScope display updates.

### Step 6: Cleanup Frame

1. `ps2000_stop` CLFN → wire PS Handle
2. `ps2000_close_unit` CLFN → wire PS Handle
3. `USBTC08Close.vi` → wire TC Handle
4. Optional: `Ex_Inst_Write LabVIEW Excel File.vi` to save accumulated data

### Step 7: Error Handling

1. Use **Merge Errors.vi** to combine error wires from both device paths
2. Wire merged error through shift registers on the outer While Loop
3. Add a **Case Structure** at loop start: if error is present, break out to cleanup
4. Display errors in the Error Out cluster on the Front Panel

---

## Part 3: Parallel Operation Notes

LabVIEW supports dataflow parallelism natively. The PicoScope and TC-08
code paths can run in parallel if they are in separate, unwired branches.

For a cleaner architecture, consider:

- **Producer-Consumer pattern** with two independent loops and a **Queue**
  - Loop 1 (Producer): PicoScope acquisitions + TC-08 temperature readings
  - Loop 2 (Consumer): Data logging and display updates
  - This prevents slow file I/O from blocking acquisition

---

## Part 4: Required SubVI Libraries

| Library | SubVIs Used | Source |
|---------|------------|--------|
| `PicoScope2000.llb` | `set_channel.vi` | PicoScope SDK |
| `USBTC08Lib` | `USBTC08OpenUnit.vi`, `USBTC08Close.vi`, `USBTC08ChannelSetting.vi`, `USBTC08GetInfo.vi`, `USBTC08SetMainsFrequency.vi`, `USBTC08StreamingRun.vi`, `USBTC08StreamingGetTemp.vi` | TC-08 SDK |
| `ExFileWriteBlock.llb` | `Ex_Inst_Write LabVIEW Excel File.vi` | LabVIEW Report Toolkit |
| `madcrms.llb` | `Basic Averaged DC-RMS.vi` | PicoScope SDK examples |
| `matone.llb` | `Extract Single Tone Information.vi` | PicoScope SDK examples |
| `pid.llb` | `PID.vi` | Optional, for PID control |

---

## Part 5: Tips & Troubleshooting

1. **ps2000 vs ps2000a**: The existing VI uses `ps2000.dll` (not `ps2000a.dll`). Use the corresponding CLFN calls. The function signatures differ between the two APIs.

2. **Signal generator float parameters**: The `ps2000_set_sig_gen_built_in` function requires frequency parameters as **single-precision float**, not double. Configure the CLFN parameter type accordingly.

3. **TC-08 channel 0**: Always the cold junction. Never set its thermocouple type to anything other than the default. Only configure channels 1-8.

4. **Property Node performance**: Frequent `.Visible` property changes inside a tight loop can slow the UI. The Event Structure approach only updates visibility when the user clicks a checkbox, which is much more efficient.

5. **TC-08 minimum interval**: Call `usb_tc08_get_minimum_interval_ms` after configuring all channels to determine the minimum streaming interval. Using a shorter interval than this will produce errors.

6. **Array pre-allocation**: Before calling `ps2000_get_times_and_values`, use **Initialize Array** to create properly sized I16 and I32 arrays. Failing to pre-allocate will cause memory errors.
