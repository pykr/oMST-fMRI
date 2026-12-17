#!/usr/bin/env python
# coding: utf-8

import random
import csv
import time
from pathlib import Path
from psychopy import core, event, visual, gui
from serial import Serial

# =========================================================
# PARTICIPANT INFORMATION
# =========================================================

# ADDED: Stimulus Set parameter to allow multiple unique runs per subject
expInfo = {'Participant': '', 'Run Number': '1', 'Stimulus Set (e.g., 1, 2, 3)': '1'}
dlg = gui.DlgFromDict(
    expInfo,
    title='oMST MRI Rapid Event-Related Recognition'
)

if not dlg.OK:
    core.quit()

participant = expInfo['Participant']
run_num = expInfo['Run Number']
stim_set = expInfo['Stimulus Set (e.g., 1, 2, 3)']

# =========================================================
# PATHS
# =========================================================

BASE_DIR = Path(r"C:\Users\user\Downloads\Assets\oMST")

# CHANGED: Dynamically load the folder and bin file based on the selected Stimulus Set
IMG_DIR = BASE_DIR / f"Set{stim_set}_rs"
BIN_FILE = BASE_DIR / f"Set{stim_set} bins.txt"
DATA_FILE = BASE_DIR / f"{participant}_Run{run_num}_Set{stim_set}_oMST_Recognition_MRI.csv"

# =========================================================
# RAPID EVENT-RELATED TIMING PARAMETERS
# =========================================================

STIM_TIME = 2.0         # Image stays on screen for exactly 2.0 seconds
ITI_TIME = 1.0          # Fixed ITI crosshair for exactly 1.0 seconds
TRIAL_DUR = STIM_TIME + ITI_TIME # 3.0 seconds per total trial slot

LEAD_IN_TIME = 10.0     # Dummy scans before 1st trial
LEAD_OUT_TIME = 15.0    # Tail after last trial to catch final BOLD peak

# Null Trials act as the "Jitter" in a fixed-ITI design
NULL_TRIAL_PCT = 0.20   # 20% of the total timeline will be blank slots

QUIT_KEY = 'escape'

# =========================================================
# RESPONSE MAPPING
# =========================================================

OLD_BUTTON = 'a'
SIM_BUTTON = 'c'
NEW_BUTTON = 'd'
TRIGGER_BUTTON = 's'

# =========================================================
# SYNCBOX INITIALIZATION
# =========================================================

SERIAL_PORT = 'COM3'
BAUD_RATE = 57600

try:
    sync_box = Serial(port=SERIAL_PORT, baudrate=BAUD_RATE, timeout=1)
    time.sleep(0.1)
    sync_box.write(b'C')
    time.sleep(0.1)
    sync_box.read(1)
    sync_box.write(b'R')
    time.sleep(0.1)
    sync_box.read(1)
    print("SyncBox connected.")

    # MRI PARAMETERS (Adjusted for ~8.5 mins)
    sync_box.write(b'0000')   
    sync_box.write(b'0260')   # Volumes to cover longer run
    sync_box.write(b'0001')   
    sync_box.write(b'0000')   
    sync_box.write(b'1500')   
    sync_box.write(b'0001')   
    sync_box.write(b'0001')   
    sync_box.write(b'0000')   
    sync_box.write(b'0000')   
    sync_box.write(b'0000')   
    sync_box.write(b'0000')   
    sync_box.write(b'0001')   

    time.sleep(0.2)
    sync_box.read(48)
    sync_box.write(b'S')
    time.sleep(0.1)
    sync_box.read(1)
    print("MRI parameters loaded.")
    SYNC_ACTIVE = True
except:
    print("WARNING: SyncBox not found. Using keyboard for testing.")
    SYNC_ACTIVE = False

# =========================================================
# LOAD BINS & BUILD RECOGNITION TRIALS (120 Images)
# =========================================================

bins = []
with open(BIN_FILE, "r") as f:
    for line in f:
        if line.strip():
            bins.append(int(line.strip().split()[-1]))

objects = {}
for obj_id in range(1, len(bins) + 1):
    objects[obj_id] = {"id": obj_id, "bin": bins[obj_id - 1]}

pool_old = [obj for obj in objects.values() if obj["bin"] == 2]
pool_sim = [obj for obj in objects.values() if obj["bin"] in [3, 4, 5]]

random.shuffle(pool_old)
random.shuffle(pool_sim)

# fMRI Target: 120 images per run
# 20 OLD pairs (40 trials) + 20 SIM pairs (40 trials) + 40 FOILS (40 trials) = 120 trials
selected_old = pool_old[:20]
selected_sim = pool_sim[:20]

# Gather remaining unused objects to serve as the 40 Foils
leftovers = pool_old[20:] + pool_sim[20:]
random.shuffle(leftovers)
selected_foils = leftovers[:40]

raw_trials = []

# 1. Build OLD pairs
for obj in selected_old:
    variant = random.choice(['a', 'b'])
    raw_trials.append({"object": obj["id"], "phase": "1st", "variant": variant, "condition": "NEW", "bin": obj["bin"], "type": "Stimulus"})
    raw_trials.append({"object": obj["id"], "phase": "2nd", "variant": variant, "condition": "OLD", "bin": obj["bin"], "type": "Stimulus"})

# 2. Build SIMILAR pairs
for obj in selected_sim:
    v1 = random.choice(['a', 'b'])
    v2 = 'b' if v1 == 'a' else 'a'
    raw_trials.append({"object": obj["id"], "phase": "1st", "variant": v1, "condition": "NEW", "bin": obj["bin"], "type": "Stimulus"})
    raw_trials.append({"object": obj["id"], "phase": "2nd", "variant": v2, "condition": "SIM", "bin": obj["bin"], "type": "Stimulus"})

# 3. Build FOILS (Presented only once)
for obj in selected_foils:
    variant = random.choice(['a', 'b'])
    raw_trials.append({"object": obj["id"], "phase": "1st", "variant": variant, "condition": "FOIL", "bin": obj["bin"], "type": "Stimulus"})

random.shuffle(raw_trials)

# Ensure 1st precedes 2nd for pairs AND enforce lag constraints
# Step 1: Guarantee 1st is always before 2nd
for i in range(len(raw_trials)):
    if raw_trials[i]["phase"] == "2nd":
        obj_id = raw_trials[i]["object"]
        for j in range(i, len(raw_trials)):
            if raw_trials[j]["object"] == obj_id and raw_trials[j]["phase"] == "1st":
                raw_trials[i], raw_trials[j] = raw_trials[j], raw_trials[i]
                break

# Step 2: Enforce maximum (30) and minimum (3) distance between pairs
MAX_LAG = 30
MIN_LAG = 3

for _ in range(2000):  # Maximum iterations to prevent infinite loop
    violations = 0
    for i in range(len(raw_trials)):
        if raw_trials[i]["phase"] == "1st" and raw_trials[i].get("condition") != "FOIL":
            obj_id = raw_trials[i]["object"]
            idx_2nd = -1
            
            # Find the 2nd presentation
            for j in range(i + 1, len(raw_trials)):
                if raw_trials[j]["object"] == obj_id and raw_trials[j]["phase"] == "2nd":
                    idx_2nd = j
                    break
            
            if idx_2nd != -1:
                lag = idx_2nd - i
                # If the distance is too far or too close, fix it
                if lag > MAX_LAG or lag < MIN_LAG:
                    violations += 1
                    # Pop the 2nd item out of its bad spot
                    item_2nd = raw_trials.pop(idx_2nd)
                    
                    # Calculate safe insertion bounds
                    insert_min = min(len(raw_trials), i + MIN_LAG)
                    insert_max = min(len(raw_trials), i + MAX_LAG)
                    
                    if insert_min >= insert_max:
                        insert_pos = insert_max
                    else:
                        insert_pos = random.randint(insert_min, insert_max)
                        
                    # Re-insert the 2nd item within the valid 3-30 window
                    raw_trials.insert(insert_pos, item_2nd)
                    break  # List changed, restart the validation loop
                    
    if violations == 0:
        break  # All pairs are now perfectly spaced!

# Inject 1 Null trial after every 10 image trials
final_trials = []
image_count = 0
num_nulls = 0

for trial in raw_trials:
    final_trials.append(trial)
    image_count += 1
    
    # After every 10th image, insert a Null trial
    if image_count % 10 == 0:
        final_trials.append({
            "object": "NULL", "phase": "NA", "variant": "NA", 
            "condition": "NULL", "bin": "NA", "type": "Null"
        })
        num_nulls += 1

trials = final_trials
print(f"Built Recognition Run {run_num} (Set {stim_set}): {len(trials)} total events ({len(trials)-num_nulls} Images, {num_nulls} Null slots).")

# =========================================================
# WINDOW & STIMULI
# =========================================================

win = visual.Window(fullscr=True, color="grey", units="height")
fixation = visual.TextStim(win, text="+", height=0.05, color="black")
stimulus = visual.ImageStim(win, size=0.6)
question_text = visual.TextStim(win, text="Old, Similar, or New?", pos=(0, 0.42), height=0.04, color="black")
response_text = visual.TextStim(win, text="Left Thumb = OLD     Right Index = SIMILAR     Right Thumb = NEW", pos=(0, -0.42), height=0.03, color="black")

results = []

# =========================================================
# WAIT FOR MRI TRIGGER
# =========================================================

instructions = visual.TextStim(
    win, 
    text="OLD = Left Thumb\nSIMILAR = Right Index\nNEW = Right Thumb\n\nFor each image decide:\n\nOld, Similar, or New?\n\nRespond while the image is on screen.\n\nWaiting for MRI trigger...", 
    height=0.04, 
    color="black"
)
instructions.draw()
win.flip()

event.clearEvents()
trigger_received = False

while not trigger_received:
    keys = event.getKeys()
    if QUIT_KEY in keys:
        core.quit()  # Quit if escape is pressed before it even starts
        
    if SYNC_ACTIVE:
        if sync_box.in_waiting > 0:
            buffer = sync_box.read(1).decode("utf-8")
            if TRIGGER_BUTTON in buffer:
                trigger_received = True
    else:
        if TRIGGER_BUTTON in keys:
            trigger_received = True
            
    core.wait(0.001)  # CPU throttle

run_clock = core.Clock()  # THIS IS TIME ZERO
print("Trigger received. Starting Lead-in.")

try:
    # =========================================================
    # THE fMRI SEQUENCE (Rapid Event-Related)
    # =========================================================

    # 1. LEAD-IN (Dummy Scans)
    fixation.draw()
    win.flip()
    while run_clock.getTime() < LEAD_IN_TIME:
        if QUIT_KEY in event.getKeys():
            raise KeyboardInterrupt("Escape key pressed.")
        core.wait(0.001)  # CPU throttle

    # 2. TRIAL LOOP
    for t, trial in enumerate(trials, start=1):
        
        trial_onset = run_clock.getTime()
        
        if trial["type"] == "Null":
            # Blank slot: Just show fixation for the full 3.0 seconds
            fixation.draw()
            win.flip()
            
            while run_clock.getTime() < (trial_onset + TRIAL_DUR):
                if QUIT_KEY in event.getKeys():
                    raise KeyboardInterrupt("Escape key pressed.")
                core.wait(0.001)  # CPU throttle
                
            results.append([run_num, stim_set, t, "NULL", "NA", "NA", "NA", round(trial_onset, 3), TRIAL_DUR, "NA", "NA"])
            continue

        # --- NORMAL IMAGE TRIAL ---
        
        img_file = IMG_DIR / f"{trial['object']:03d}{trial['variant']}.jpg"
        stimulus.image = str(img_file)

        stimulus.draw()
        question_text.draw()
        response_text.draw()
        win.flip()

        if SYNC_ACTIVE: sync_box.reset_input_buffer()
        event.clearEvents()
        
        response = "NoResponse"
        rt = "NA"
        has_responded = False

        # Image phase (exactly 2.0s)
        while run_clock.getTime() < (trial_onset + STIM_TIME):
            keys = event.getKeys()
            if QUIT_KEY in keys:
                raise KeyboardInterrupt("Escape key pressed.")
                
            if not has_responded:
                if SYNC_ACTIVE and sync_box.in_waiting > 0:
                    buffer = sync_box.read(sync_box.in_waiting).decode("utf-8", errors='ignore')
                    if OLD_BUTTON in buffer: response, rt, has_responded = "OLD", round(run_clock.getTime() - trial_onset, 4), True
                    elif SIM_BUTTON in buffer: response, rt, has_responded = "SIM", round(run_clock.getTime() - trial_onset, 4), True
                    elif NEW_BUTTON in buffer: response, rt, has_responded = "NEW", round(run_clock.getTime() - trial_onset, 4), True
                else:
                    if OLD_BUTTON in keys: response, rt, has_responded = "OLD", round(run_clock.getTime() - trial_onset, 4), True
                    elif SIM_BUTTON in keys: response, rt, has_responded = "SIM", round(run_clock.getTime() - trial_onset, 4), True
                    elif NEW_BUTTON in keys: response, rt, has_responded = "NEW", round(run_clock.getTime() - trial_onset, 4), True
            
            core.wait(0.001)  # CPU throttle
        
        # ITI phase (exactly 1.0s)
        fixation.draw()
        win.flip()
        
        # Using trial_onset + TRIAL_DUR strictly prevents drift across the run
        while run_clock.getTime() < (trial_onset + TRIAL_DUR):
            keys = event.getKeys()
            if QUIT_KEY in keys:
                raise KeyboardInterrupt("Escape key pressed.")
                
            # Collect late responses during the 1-second fixation
            if not has_responded:
                if SYNC_ACTIVE and sync_box.in_waiting > 0:
                    buffer = sync_box.read(sync_box.in_waiting).decode("utf-8", errors='ignore')
                    if OLD_BUTTON in buffer: response, rt, has_responded = "OLD", round(run_clock.getTime() - trial_onset, 4), True
                    elif SIM_BUTTON in buffer: response, rt, has_responded = "SIM", round(run_clock.getTime() - trial_onset, 4), True
                    elif NEW_BUTTON in buffer: response, rt, has_responded = "NEW", round(run_clock.getTime() - trial_onset, 4), True
                else:
                    if OLD_BUTTON in keys: response, rt, has_responded = "OLD", round(run_clock.getTime() - trial_onset, 4), True
                    elif SIM_BUTTON in keys: response, rt, has_responded = "SIM", round(run_clock.getTime() - trial_onset, 4), True
                    elif NEW_BUTTON in keys: response, rt, has_responded = "NEW", round(run_clock.getTime() - trial_onset, 4), True
            
            core.wait(0.001)  # CPU throttle
            
        results.append([run_num, stim_set, t, trial['condition'], trial['object'], trial['phase'], trial['bin'], round(trial_onset, 3), STIM_TIME, response, rt])

    # 3. LEAD-OUT (The Tail)
    print("Trials complete. Displaying Lead-out fixation.")
    tail_onset = run_clock.getTime()
    fixation.draw()
    win.flip()

    while run_clock.getTime() < (tail_onset + LEAD_OUT_TIME):
        if QUIT_KEY in event.getKeys():
            raise KeyboardInterrupt("Escape key pressed.")
        core.wait(0.001)  # CPU throttle

    total_time = run_clock.getTime()
    print(f"Run {run_num} finished. Total Time: {total_time/60:.2f} minutes.")

except BaseException as e:  # Using BaseException to properly catch KeyboardInterrupt
    print(f"\nScan stopped midway! Reason: {e}")
    print("Saving partial data...")

finally:
    # =========================================================
    # CALCULATE PERFORMANCE SUMMARY
    # =========================================================
    metrics = {
        "OLD_total": 0, "OLD_hit": 0,
        "SIM_total": 0, "SIM_hit": 0,
        "FOIL_total": 0, "FOIL_old_FA": 0, "FOIL_sim_FA": 0
    }

    # Tally responses from the results array
    for row in results:
        cond = row[3]
        resp = row[9]
        
        if cond == "OLD":
            metrics["OLD_total"] += 1
            if resp == "OLD": metrics["OLD_hit"] += 1
        elif cond == "SIM":
            metrics["SIM_total"] += 1
            if resp == "SIM": metrics["SIM_hit"] += 1
        elif cond == "FOIL":
            metrics["FOIL_total"] += 1
            if resp == "OLD": metrics["FOIL_old_FA"] += 1
            elif resp == "SIM": metrics["FOIL_sim_FA"] += 1

    # Calculate probabilities (max(1, ...) prevents division by zero if aborted early)
    p_old_target = metrics["OLD_hit"] / max(1, metrics["OLD_total"])
    p_sim_lure = metrics["SIM_hit"] / max(1, metrics["SIM_total"])
    p_old_foil = metrics["FOIL_old_FA"] / max(1, metrics["FOIL_total"])
    p_sim_foil = metrics["FOIL_sim_FA"] / max(1, metrics["FOIL_total"])

    # Core MST Metrics
    rec_score = p_old_target - p_old_foil
    ldi_score = p_sim_lure - p_sim_foil

    # Append summary rows to the CSV data
    summary_rows = [
        [], # Blank row for spacing
        ["---", "PERFORMANCE SUMMARY", "---", "", "", "", "", "", "", "", ""],
        ["Metric", "Value", "", "", "", "", "", "", "", "", ""],
        ["P(Old | Target) [Hit Rate]", f"{p_old_target:.3f}", "", "", "", "", "", "", "", "", ""],
        ["P(Similar | Lure) [Lure Hit]", f"{p_sim_lure:.3f}", "", "", "", "", "", "", "", "", ""],
        ["P(Old | Foil) [FA Old]", f"{p_old_foil:.3f}", "", "", "", "", "", "", "", "", ""],
        ["P(Similar | Foil) [FA Sim]", f"{p_sim_foil:.3f}", "", "", "", "", "", "", "", "", ""],
        ["Recognition Score (REC)", f"{rec_score:.3f}", "", "", "", "", "", "", "", "", ""],
        ["Lure Discrimination Index (LDI)", f"{ldi_score:.3f}", "", "", "", "", "", "", "", "", ""]
    ]
    
    results.extend(summary_rows)

    # =========================================================
    # SAVE DATA
    # =========================================================
    headers = ["Run", "Stim_Set", "Trial", "Condition", "Object_ID", "Phase", "Bin", "Onset_Time", "Duration", "Response", "RT"]
    
    with open(DATA_FILE, "w", newline="") as f:
        writer = csv.writer(f)
        writer.writerow(headers)
        writer.writerows(results)

    print(f"Data successfully saved to: {DATA_FILE}")
    print(f"Quick Stats -> REC: {rec_score:.3f} | LDI: {ldi_score:.3f}")
    win.close()
    core.quit()