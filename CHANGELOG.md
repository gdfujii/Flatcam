# FlatCAM 8.5 — Python 3.14 update: change log and double-sided board guide

This version of FlatCAM 8.5 runs on Python 3.14 and current libraries. It
adds a cutting tool library and several G-code changes for desktop GRBL
machines such as the Genmitsu Cubiko.

- [Change log](#change-log)
- [Making a double-sided board](#making-a-double-sided-board)
- [Checking the G-code before cutting](#checking-the-g-code-before-cutting)

---

## Change log

### Running FlatCAM

- **Python 3.14**, with PyQt6, Shapely 2, NumPy 2, Matplotlib 3.8+ and
  svg.path 4+. PyQt4 and pywin32 are no longer needed, and SciPy has been
  dropped because nothing used it.
- Install the requirements with `pip install -r requirements.txt` and start
  the program with `python FlatCAM.py`.
- **Started by the wrong Python, FlatCAM finds the right one.** Git Bash
  may find another Python first, such as MSYS2's `python3`, which the
  `flatcam` launcher (`#!/usr/bin/env python3`) and `python3 FlatCAM.py`
  then use. Without FlatCAM's libraries, it restarts itself on Windows with
  Python 3.14 through the `py` launcher. If it can't, it says which Python it
  was started with and how to start it properly (`py -3.14 FlatCAM.py`).
- **Installable package.** One `.whl` file installs FlatCAM with pip or pipx
  on Windows, macOS and Linux, with its icons and a `flatcam` command. See
  Installation in the README.
- **Restart FlatCAM after updating its code.** A window that was already
  open keeps running the code it started with.
- Errors inside the program are shown in FlatCAM, which keeps running.
  Before, they closed the program.
- **No more crash while closing.** PyQt's own clean-up could crash on
  leftover parts of the window. It was only seen now and then in the tests,
  after they had passed. They are deleted before it runs.
- **Quiet console.** Nothing is printed to the console unless FlatCAM is
  started with `--debug`, which prints debug messages, warnings and the
  details of errors. If FlatCAM can't start, it still prints why.

### New: the Tool tab is a cutting tool library

The **Tool** tab lists the end mills, V-bits and drill bits you have, and
assigns them to operations. All values are in millimetres and converted
automatically for inch projects.

| Column | Meaning |
|---|---|
| Dia. | Cutter diameter. For a V-bit, the **tip** diameter. |
| Angle | V-bit included angle; for a drill bit, its point angle, filled in as 118° when a drill bit is added (or made a drill bit) and put back to 118° if cleared or set to 0. **Add** makes a tool of the selected tool's type. |
| Feed | Speed across the board (not used by drill bits). |
| Plunge | Speed moving down into the material. Drill bits drill at this speed. |
| Spindle | Spindle (motor) speed in RPM, written as `M03 S…`. Each job uses the speed of its cutter as set here when the G-code is generated, so a speed changed later is picked up by the next Generate. A cutter without one runs at the default speed (Spindle section, 10000 RPM) and a warning names it. |
| Depth/pass | Maximum depth per pass for cuts deeper than this (board outline). |

**Operations** section:

- **Isolation routing:** the end mill or V-bit used, and its cut depth.
  For a V-bit the cut width depends on depth, and is shown as "Cut width".
- **Board outline:** the end mill used, and its cut depth (board thickness
  plus a little).
- **Drilling:** when "Drill bits above" is ticked, each hole is drilled
  with the closest drill bit in the list, changing bits as needed. Hole
  sizes with no bit within 0.1 mm show in red on the Excellon object and
  produce a warning. Each bit runs at its own Spindle speed.
- **Add drill point length to depth** (default on): a drill bit is only its
  full diameter above its cone-shaped point, at the shoulder. Each hole is
  drilled deeper by the bit's point length, (dia ÷ 2) ÷ tan(angle ÷ 2),
  about 0.3 × the diameter for a 118° point, so large holes are full size
  all the way through the board: 1/8 in (3.175 mm) bit drills 0.95 mm
  deeper, a 0.8 mm bit 0.24 mm. With "Drill bits above" unticked, a 118°
  point the size of each hole is allowed for. The index holes of the
  Double-Sided PCB Tool get it too. The drill G-code header gives each
  bit's depth.
- Choosing **"(object settings)"** for an operation goes back to the old
  behaviour, where the tool is set on each Gerber or Excellon object.

**End of every job** section:

- **Lift to height** (default 15 mm, never lower than the travel height),
  then the spindle stops.
- **Then return to X0 Y0** (default on). On a double-sided board (a bottom
  copper chosen in the Double-Sided PCB Tool) it is ticked and greyed out:
  every job, top, bottom and drilling, ends at X0 Y0, the alignment pin the
  board is turned over on. Your setting comes back for one-sided boards.

**Spindle** section:

- **Speed if the tool has none** (default 10000 RPM), used with a warning,
  and **Then wait** (default 1 s, `G4 P1`) after each spindle start.

**Auto-leveling** section:

- **Split cuts longer than** (default on, 2 mm): how new isolation,
  outline and other geometry objects start out. See "Height-map friendly
  cuts" below.

Depths and heights are typed in and take effect when you press Enter or
leave the field. Either `0.06` or `-0.06` means 0.06 mm below the copper.

**Objects you already created keep the settings they were made with**,
except the spindle speed, which is read from the Tool tab when the CNC job
is generated. After changing other Tool tab settings, delete and
regenerate the isolation geometry, cutout and CNC jobs.

### New: G-code changes

- **Separate plunge feed.** Each plunge is now
  `F<plunge>` → `G01 Z<depth>` → `F<feed>`. Geometry objects have a new
  "Plunge rate" field; empty means plunge at the feed rate.
- **Safe job end.** Every job ends with `G00 Z<end height>` → `M05` →
  `G00 X0 Y0` (or no return). Before, jobs returned to X0 Y0 only 1–2 mm
  above the board.
- **Rapid drill retract.** Each hole is `G01 Z<depth>` → `G00 Z<travel>`.
  The slow `G01 Z0` climb out of every hole is gone.
- **Tool changes, as in earlier FlatCAM output.** Every job starts each tool
  with `M5` → lift to the tool-change height → `G00 X0 Y0` → `T<n>` → `M6`
  → `(MSG, Change to <tool>, Tool Dia = <dia>)` → `M0` pause → lift again
  (Z may have been re-zeroed) → spindle on → down to travel height.
  - Routing (isolation, outline): one change, to `T1`, at the job's end
    height. The diameter is the cut width.
  - Drilling with the Tool tab's bits: one change per bit (`T1`, `T2`, …
    smallest first), the first bit included, at the Excellon object's tool
    change Z.
  - The spindle only starts once the first tool is fitted.
  - The bit to fit is also named in a comment on the pause line itself,
    for example `M0 (Fit T2 Drill 0.6mm, zero Z, resume)`, for controllers
    that ignore `(MSG, …)` but show the line they are paused on.
  - The Genmitsu Cubiko shows none of these messages, only a "Hold"
    indicator. Tested formats: `(MSG, …)`, a comment on the `M0` line, a
    plain or `;` comment before it, `M0 ; …` and `M117`. Read the order of
    the bits from the comments at the top of the file before starting.
- **Spaced G-code.** Exported files always separate G-code words
  (`G01 X1.0000 Y2.0000`), including jobs generated or saved in a project
  with the old run-together format.
- **Saved jobs keep their settings.** A CNC job saved in a project keeps its
  plunge rate, spindle speed, end height, return to origin and max cut
  length, so the comments of an .nc file exported after reopening the
  project match its G-code.
- **Height-map friendly cuts.** A geometry object's Selected tab has
  **Split long cuts** and **Max cut length**. When ticked, Generate breaks
  cutting moves into pieces no longer than that. A controller applying an
  auto-level height map only corrects Z at the points in the G-code. On one
  long line, such as a 97 mm board edge, the tool drifts off the surface
  between the ends and then jumps when the next line starts. Keep the length
  below the map's probe spacing; shorter pieces run slower. New objects take
  the Tool tab's setting.
- **Comments in exported files, with a switch.** The CNC job's Selected tab
  has an **Add comments** checkbox (on by default; the last choice is
  remembered for new jobs). The Export G-Code dialog's file type ("NC file
  (*.nc)", "G-Code", "All files") only sets the extension.
  - Ticked, the file starts with comments describing the job: name, source object,
    units, date, tool and cut width, feed and plunge rates, Z cut/travel/end,
    end position, max cut length, the X and Y range of the cuts and the
    spindle speed. Drilling jobs list each drill bit with its size, hole
    count, plunge rate and speed. Unlike older FlatCAM output there is no
    "MACH3 preprocessor" comment, which never matched what was written.
  - Ticked, each command that sets up the job, changes the tool, runs the
    spindle, changes height, starts a cut or hole, or ends the job gets a
    comment after it saying what it does, for example `M5 (Spindle off)` or
    `G01 Z-1.8000 (Drill to Z-1.8)`. Moves along a cut are left bare.
    Comments are never nested, and no line exceeds 80 characters.
  - Unticked, the file has none of FlatCAM's comments (no header, no
    explanations, nothing on the `M0` pause) except the `(MSG, …)` message
    at each tool change. Text typed into Prepend or Append is written as
    typed.
  - Either way the G-code commands are the same.
- **One file per drill bit.** A drilling job with more than one bit has a
  **File per drill bit** checkbox on its Selected tab (off by default; the
  last choice is remembered). Ticked, Export G-Code writes one file per bit,
  named after the chosen file and the bit, for example
  `Axis - NC Drill - T2 Drill 0.6mm.nc`. Each file is complete: set-up, its
  tool change and pause, its holes and the job end. With comments, its header
  says which file of how many it is and lists only its bit. They need no
  messages, so without comments they have none at all. Unticked, the job is
  one file with a tool change, and a `(MSG, …)` message, for each bit.
- **Plain ASCII output.** Exported files contain only plain ASCII. A `°` in
  a tool name, written as a single non-ASCII byte, made the Cubiko hang. It
  is now written as `deg`, other accented or special characters are
  simplified or dropped, and parentheses inside a comment become brackets.
  The whole file is checked as it is written, including the drill-change
  `(MSG, …)` lines and G-code typed into "Prepend to G-Code" / "Append to
  G-Code" or passed to the shell's `write_gcode`. A warning names the file
  when typed text had to be changed. Joined drill files exported with File →
  Export Excellon are plain ASCII too.
- **Old coordinate format replaced.** Settings saved by earlier versions kept
  the run-together `X…Y…` coordinate format, which overrode the spaced one.
  It is now replaced when the settings load.
- **Spaced coordinates.** Moves are written `G01 X1.0000 Y2.0000` rather
  than `G01 X1.0000Y2.0000`, as most controllers and senders expect.

### New: drill files

- **Edit → Join Excellon** joins the drill files selected in the Project
  list (Ctrl+click) into one object, "Joined drills". Holes of the same
  size share one tool, tools are numbered by size, and a hole present in
  two files is kept once.
- **File → Export Excellon…** saves an Excellon object as a `.drl` file,
  holes grouped by tool.
- **File → Open G-Code** recognises an Excellon drill file and opens it as
  Excellon. Before, it produced an empty, invisible CNC job.

### New: screen

- **Scroll bars** on the plot pan across everything that is drawn.
- Tools from the **Tool** menu (Double-Sided PCB, Measurement) and
  **Edit → Object Transformation** open in their own tab, named after the
  tool.
- Editing the tool table keeps the row you edited in view.
- **Double-click** an object in the **Project** tab (or press Enter on it)
  to select just that object and switch to its **Selected** tab.
- **Open Gerber**, and **Open...** in the Double-Sided PCB Tool, list Gerber
  files (`.gbr`, `.ger`, `.gtl`, `.gbl`, `.cmp`, `.sol` and other usual
  ones), **Open Excellon** lists drill files (`.drl`, `.xln`, `.exc`, `.drd`,
  `.ncd`, `.txt`) and **Open G-Code** lists G-code files (`.nc`, `.gcode`,
  `.ngc`, `.cnc`, `.tap`, `.gc`, `.txt`). Choose "All files" for others.
- **Save Project As** offers `.fc` files and adds `.fc` to a name typed
  without an extension. **Open Project** lists `.fc` files. Cancelling
  the save dialog saves nothing.

### New: picking alignment holes on the plot

The Double-Sided PCB Tool has a **Pick on Plot** button under Alignment
Holes. While it is pressed, each left click on the plot takes the nearest
drill hole of a shown Excellon object (within 10 screen pixels, at any
zoom) and adds it to Alignment Holes, marked on the plot with a numbered red
ring. Clicking a picked hole again drops it. A note next to the button
counts the holes and asks for at least two; at most four can be picked.
Picking continues from holes already typed in, and stops when the button is
clicked again, the alignment drills are created or an object is mirrored.

**When the holes are picked, click Pick on Plot again to turn picking off.**
That is the step that sets X0 Y0 at the first hole picked (and the mirror
axis from holes 1 and 2). A reminder under the button says so, in bold while
picking is still on, and the note next to the button asks for it once two
holes are picked.

With **Set origin at first hole** (ticked by default), the first alignment
hole becomes X0 Y0 when picking is turned off or the alignment drills are
created: every Gerber, Excellon and Geometry object moves by the same
amount, along with the alignment holes and mirror point in the form. CNC
jobs can't be moved, so the tool names any that need generating again.
G-code generated afterwards uses the new origin.

With **Mirror axis from holes 1 and 2** (ticked by default), the holes
also set Mirror Axis and Point:

- **Holes 1 and 2 on one horizontal or vertical line** (within 0.02 mm):
  the axis is halfway between them, at right angles to the line, so the
  flipped board's hole 2 lands exactly where hole 1 was. Both sides use the
  same origin and the same pin: hole 1 places the top, hole 2 the bottom.
  Holes side by side flip the board left to right (Y); holes one above the
  other flip it top to bottom (X).
- **Otherwise:** the axis passes through hole 1 and is vertical (Y) unless
  hole 2 is further to the side of hole 1 than above or below it, when it
  is horizontal (X). Ties go to vertical. The tool warns that a pin for
  hole 2 then needs the Alignment Drill holes.

Untick it to set the axis yourself.

**Open...** next to Bottom Layer opens the bottom copper Gerber and chooses
it. Opened after the origin has moved, it is moved by the same amount.

**The bottom copper is no longer mirrored by hand.** Choose it in Bottom
Layer (or open it with **Open...**) and it stays as it is on the plot, lined
up with the top copper and the drill holes. When a CNC job is generated from
it, or from geometry made from it (isolation, cutout, painting), the G-code
is mirrored about the axis from alignment holes 1 and 2, as above, or about
the Mirror Axis and Point set in the tool when "Mirror axis from holes 1 and
2" is unticked. The status bar then says how the mirroring was decided, for
example "Bottom copper Axis - Bottom Copper.gbr_iso mirrored about the
vertical line X = 41.9100 (flip left to right), halfway between alignment
holes 1 (0.0000, 0.0000) and 2 (83.8200, 0.0000), which are in line…". The
G-code header notes it too, when comments are on. Each mirrored path is also
reversed, so the tool still goes around the copper the same way as on the
top. Without an axis, the bottom's CNC job is not generated and the tool
says what to set.

The bottom's CNC job is drawn mirrored back, as the board is seen from the
top, so it lies on the bottom copper and its isolation geometry instead of
appearing a second time, flipped, across the plot. Only the G-code is
mirrored. Its travel to and from X0 Y0 is drawn at the second alignment
hole, which is where the machine's origin is once the board is turned over.

- Bottom Layer is empty ("Choose the bottom copper") until one is chosen:
  with only the top copper open, the top is never taken for the bottom.
- The choice is saved with the project.
- **Mirror Object** is no longer needed. A bottom copper mirrored with it is
  not mirrored again when its G-code is generated.

**Drill index holes deeper** (with a depth, 6 mm by default, remembered
between sessions) drills the alignment holes deeper than the other holes
when a drill file's CNC job is generated, so the pins sit firmly in the
spoilboard. Any drill file hole on an alignment hole counts. A hole deeper
than 3 times its drill's diameter is peck drilled: one diameter deeper each
time, lifting to travel height to clear the chips and coming back down
quickly to 0.2 mm above the bottom. The pecks are written as plain moves,
since GRBL has no G83 cycle. Generate the drill job after picking the holes.

**Index holes first, and the drill file sets X0 Y0.** A drill file's CNC job
that has alignment holes drills them before all others, hole 1 first; their
drill bit is the first one fitted. If it drills alignment hole 1, and that is
the project's X0 Y0 (**Set origin at first hole**), the file starts with

    G54
    G10 L20 P1 X0 Y0

which makes the spot the bit is over X0 Y0. So **start the drill file with
the bit over where index hole 1 goes**; X and Y need no zeroing. Everything
after it, in the drill file and in the top and bottom milling files, is
relative to that X0 Y0, which the controller remembers. Z0 is not changed.

- **Before running the file again, send the machine back to X0 Y0.** The
  file ends there, but if it was stopped part way, starting it again where
  the bit happens to be would move X0 Y0 to that spot.
- Saved as one file per drill bit, only the first file sets X0 Y0.
- Index holes of different sizes take a bit each: each bit drills its
  index holes and then its other holes before the next bit.
- With "Set origin at first hole" unticked, the file does not set X0 Y0,
  and a warning says so.

**File → Generate and Export All G-Code…** makes every job of the board
with the default settings and the Tool tab's tools, and saves them as files
numbered in the order to run them:

| File | Makes |
|---|---|
| `Board - 0 Index Drill.nc` | The index (alignment) holes, and nothing else. Sets X0 Y0 at hole 1. |
| `Board - 1 Drill.nc` | All other holes. |
| `Board - 2 Top.nc` | Isolation of the top copper. |
| `Board - 3 Bottom.nc` | Isolation of the bottom copper, mirrored. |

A dialog shows which copper is which, the board name, the folder, and the
files, saying which ones replace an existing file. With more than one drill
file (Excellon object) in the project, tick the ones to drill: all are
ticked to start with, and a hole in more than one of them is drilled once.
"Alignment Drills" is not listed, since step 0 drills those holes.

- **Dry run**: tick "Motor off," for files that try the job out without
  ever starting the spindle. They are saved next to the real files.
  - **Draw with the pen** (the default): a pen in the holder from
    `pen_holder/` draws every cut as a line and every hole as a dot. It is
    pressed 0.5 mm below Z0, 1 mm at most, and lifted 2 mm in between.
    Holes too go down only that far, whatever the drill depth, and the
    notes at the top of the file leave out the real job's depths.
    There are no pauses for bit changes. Saved as `Board - 0 Index Drill
    PEN DRY RUN.nc` and so on. Set X0 Y0 and Z0 with the pen, and again with
    the bit afterwards. See "Dry run with a pen" in the README.
  - **Stay above the board**: the same moves in the air, raised so that the
    lowest is 2 mm (unless changed) above the board. Saved as `Board - 0
    Index Drill DRY RUN.nc` and so on. Z0 must still be set on the copper,
    and again after fitting another bit: a longer bit would otherwise hang
    lower. The pauses for bit changes are kept; resume without changing the
    bit to go on with the one fitted.
  - Either way, the index drill file sets X0 Y0 like the real one.
  - Either way, nothing goes higher than 5 mm above Z0, bit changes and the
    end of the job included, to stay off the upper limit switch. Typed-in Z
    moves with `G28`, `G30`, `G53` or after `G91` are left out, since their
    height above Z0 is not known.
- **The index holes are drilled in step 0 only**, with any mirror images a
  pin needs. They are left out of step 1.
- **No needless bit change.** If other holes take the same bit as the index
  holes, step 1 drills them first, without a pause: **leave the bit from
  step 0 in the spindle, and Z0 as it is**. The top of the file says so.
  Otherwise step 1 starts with a bit change as usual.
- An index hole that is a hole of the board is drilled that size; otherwise
  it is Drill diam. in the Double-Sided PCB Tool.
- Settings changed on an object's own Selected tab are not used. The jobs
  are added to the project; running it again replaces them, and nothing else.
- Nothing is saved unless every step could be made. The board outline is
  not included.

### Fixes

- **Double-sided boards: X0 Y0 always at alignment hole 1.** The origin
  only moved to hole 1 when picking was finished by clicking Pick on Plot
  off, so jobs made with picking still on (or with holes typed in) kept the
  board's own origin, its lower left corner, and the copper came out offset
  from the holes. Now the origin moves before any CNC job is generated;
  files opened later are moved too; and the move and the alignment holes
  are kept with the project.
- **Bottom geometry made before the bottom was chosen is mirrored.**
  Choosing the bottom copper now also marks the isolation and other
  geometry already made from it (and lists its CNC jobs to generate
  again), and generating from such geometry in an older project mirrors it.
- **The spindle always gets a speed.** A tool without a spindle speed gave
  `M03` with no `S`, which GRBL runs at speed 0, so the spindle did not
  start. Every `M03` now has a speed: the tool's, or the new **Spindle**
  setting on the Tool tab (default 10000 RPM), followed by a wait for the
  spindle to reach speed (`G4 P1`, default 1 s). The header says
  "10000 RPM (default)" when the default is used. The export's "Dwell"
  option no longer adds a second `G4`.

- Showing an object from code, as Mirror Object does, failed to tick its box
  in the Project list (a leftover of the PyQt6 port).
- Double-Sided PCB Tool:
  - "Bottom Layer" now shows the copper (a Gerber), when the tool opens and
    when one is opened. Before, it stayed on the first object opened, often
    the drill file, so Mirror Object flipped the drill file instead.
  - Mirror Object and Create Alignment Drill with an empty or unreadable
    Point say what to enter. Before, they did nothing.
  - Mirror Object says which object it flipped, which way, and about which
    line.
- Toolpaths are offset by the tool radius (checked down to the G-code).
  Tests now cover isolation, multi-pass isolation, board cutout, hole
  milling and painting.
- Joining drill files used each file's own tool numbers, so a `T1` of
  0.016″ from one file and a `T1` of 0.015″ from another were mixed up.
- `geocutout` (shell) left bridges twice the requested gap size.
- An empty object stopped "zoom to fit" (key 1) from working.
- SVG import lost the closing edge of closed shapes.
- Checkboxes that enable optional fields (for example "Tool change Z")
  had no effect.
- Paths joined during toolpath optimisation could take a segment from the
  wrong side.
- With two copies of FlatCAM open, saving the settings at the same moment
  could leave text after the end of `defaults.json`, and the next start
  reported "Failed to parse defaults file". Settings are now written to a
  temporary file that then replaces `defaults.json`, so the file is always
  whole. A file damaged this way is repaired when it is read, keeping its
  settings, and the damaged copy is saved as `defaults.json.bad`.

### Settings carried over

- Tools saved before this version get a Plunge equal to their Feed, so
  their G-code is unchanged until you edit them. **Lower the Plunge of
  end mills and V-bits** (around 60 mm/min).
- Your existing defaults (`%APPDATA%\FlatCAM\defaults.json`) are kept.

---

## Making a double-sided board

This example uses the Genmitsu Cubiko and DesignSpark exports, but the
process is the same for other machines.

### Before you start

**Export from your PCB program, all as seen from the top (not
mirrored):**

- top copper Gerber
- bottom copper Gerber
- the drill files (plated and unplated)

A bottom layer exported "as seen from the bottom" (mirrored) will not line
up with the drill files. If the holes don't sit on the bottom pads when
both are opened, export the bottom layer again without mirroring. Also
delete drill files from older exports.

**Have ready:**

- a blank larger than the board, with room for alignment pins along two
  opposite edges
- alignment pins (dowels) and a drill bit or end mill of the same size

### 1. Set up the Tool tab

1. Check every tool you will use: diameter, **Feed**, **Plunge** and
   **Spindle**.
2. Add a drill bit the size of your alignment pins, for example
   "Drill 3.0mm".
3. Under **Operations**:
   - Isolation routing: your V-bit, depth `0.06` (1 oz copper)
   - Board outline: your end mill, depth = board thickness + 0.2 mm,
     for example `1.8`
   - Drilling: tick "Drill bits above", depth `1.8`
4. Under **End of every job**: lift height `15`. Return to X0 Y0 is always
   on once the bottom copper is chosen in the Double-Sided PCB Tool. Under **Auto-leveling**, tick "Split cuts longer than" and set
   it below your height map's probe spacing (default `2`). Each isolation or
   outline object can change it on its Selected tab before Generate.
5. In **Options → Geometry**, set **Travel Z** to `2`. Do the same under
   **Options → Excellon**.

### 2. Open the files

1. **File → Open Gerber**: top copper and bottom copper. (Or open only
   the top copper here, and the bottom copper later with **Open...** in the
   Double-Sided PCB Tool. Use that button rather than the File menu once
   the origin has moved, so the bottom copper moves too.)
2. **File → Open Excellon**: each drill file.
3. Select the drill files in the Project list (Ctrl+click), then choose
   **Edit → Join Excellon**. Use "Joined drills" for drilling. You can also
   save it with **File → Export Excellon…**.
4. Check that the drill holes (small red circles) sit on the pads. If they
   don't, see "Before you start".

### 3. Mark the flip line

The board is turned over **left to right** for the second side, around a
vertical line through the middle of the board. A bounding box of the board
marks that line for the Double-Sided tool.

1. Select the top copper Gerber. On its Selected tab, under **Bounding
   Box**, leave the margin at `0` and click **Generate Geometry**. This
   creates "…_bbox", a rectangle around the board.
2. Alternatively, use a point on the line: X = (left edge + right edge) /
   2. For "Axis - Bottom.gbr", X runs from 0 to 97.282 mm, so the point is
   **(48.641, 0)**.

### 4. Make the alignment holes

1. Choose **Tool → Double-Sided PCB Tool**.
2. Fill in the form:
   - Mirror Axis: **Y** (flips left to right)
   - Axis Location: **Box**, and choose the "…_bbox" object. (Or **Point**
     with the point from step 3.)
   - Alignment Holes: two holes **to the left of the board**, for example
     `(-5, 5), (-5, 28)`. Or pick holes of the board's own drill file: click
     **Pick on Plot**, click two to four drill holes on the plot (each click
     takes the nearest hole of a shown drill file, marked with a numbered
     red ring; click a ring again to drop it), then **click Pick on Plot
     again to turn picking off. This sets X0 Y0 at the first hole picked:
     don't skip it.** Check the status bar for "Origin moved to the first
     alignment hole". **Pick holes 1 and 2 on one horizontal line** (side by side)
     to flip left to right, or on one vertical line to flip top to bottom.
   - **Mirror axis from holes 1 and 2** (ticked by default) fills in Mirror
     Axis and Point from the holes, as described above, so you can skip
     those two fields and step 3. With holes in line, the top side is
     placed by a pin through hole 1 at X0 Y0, and the bottom side by the
     same pin through hole 2.
   - Drill diam.: your pin diameter, for example `3.0`
   - **Set origin at first hole** (ticked by default): the first alignment
     hole becomes X0 Y0. When you turn picking off (click Pick on Plot
     again) or click Create Alignment Drill, every Gerber, drill and
     geometry object moves by the same amount, and so do the holes and the
     Point in the form. Turn picking off before generating any CNC job. If
     you forget, generating the first CNC job (drilling, top or bottom)
     turns it off and moves the origin first, so every job's X0 Y0 is still
     hole 1. A Gerber or drill file opened afterwards is moved the same
     way, and the move and the holes are saved with the project. CNC jobs
     made before can't be moved; the tool lists them to generate again.
3. Click **Create Alignment Drill**. "Alignment Drills" has your holes and
   their mirror images on the other side of the axis, the first hole at X0
   Y0. A hole whose mirror image is another picked hole is drilled once.

### 5. Side 1: top, copper facing up

1. Clamp the blank. Jog the bit over the spot where the first alignment
   hole goes, with room for the whole board from there. The drill file sets
   **X0 Y0** at that spot when it starts (with "Set origin at first hole",
   and picking turned off, step 4). Set **Z0** on the copper.
2. **Alignment holes:** select "Alignment Drills", tick all tools, and
   click **Generate** under Create CNC Job. They must go through the board
   into the spoilboard so the pins can sit in them: tick **Drill index
   holes deeper** in the Double-Sided PCB Tool before generating it. This
   also deepens index holes that are holes of the board's own drill file.
   Export the G-code and run it.
3. **Through holes:** select "Joined drills", tick all tools, generate,
   export and run. If its holes include alignment hole 1, it sets X0 Y0
   again when it starts, so start it from X0 Y0, where the last file ended:
   don't jog X or Y first. At each pause (`M0`), fit the bit the job asks for and
   **set Z0 on the copper again** before resuming.
4. **Top copper:** select the top Gerber and click **Generate Geometry**
   under Isolation Routing. Select the new "…_iso" object, click
   **Generate** for its CNC job, export and run.

**Leave X0 Y0 unchanged from here on.** The pins keep the second side in
register with it.

### 6. Side 2: bottom, board flipped left to right

1. Unclamp the board and turn it over left to right (top to bottom if the
   tool chose Mirror Axis X). Fit it onto pins in the alignment holes and
   clamp it. With holes 1 and 2 in line, hole 2 now sits on the pin at
   X0 Y0 where hole 1 was.
2. In the Double-Sided PCB Tool, make sure the **bottom copper Gerber** is
   chosen as Bottom Layer (it is, if you opened it with **Open...**). Don't
   click Mirror Object: the bottom stays lined up with the top on the plot,
   and its G-code is mirrored when generated.
3. **Set Z0 on the copper again**, since this is a new surface.
4. **Bottom copper:** isolate the bottom Gerber, generate its CNC job,
   export and run. The status bar says how the G-code was mirrored: check
   it names the axis you expect. (Isolation made before the origin moved
   does move, but its CNC job doesn't, so the simplest order is: origin
   first, then all isolation and CNC jobs.)

### 7. Board outline

1. On the bottom Gerber's Selected tab, under **Board cutout**,
   set the margin and gap size, then click **Generate Geometry**. The cutter
   and depth come from the Tool tab, and the cut is made in passes no
   deeper than the end mill's Depth/pass.
2. Select "…_cutout", generate its CNC job, export and run last. The gaps
   hold the board in the blank.

### Why mirror only the bottom

Gerber and drill files are drawn as seen from the top. Side 1 is cut as
seen from the top, so nothing is mirrored. Side 2 is cut with the board
upside down, so its copper must be flipped the same way the board was.
Holes drilled on side 1 go through the board, so they don't need drilling
again.

---

## Checking the G-code before cutting

Open the exported file in a text editor:

| Check | Expect |
|---|---|
| Units | `G21` (mm) near the top |
| Spindle | `M03 S10000` (your RPM), not a bare `M03` |
| Plunges (isolation, outline) | `F<plunge>` / `G01 Z-…` / `F<feed>` |
| Depth | `Z-0.0600` for isolation, `Z-1.8000` for drilling and outline |
| Travel height | `G00 Z2.0000` between cuts |
| Drill holes | `G01 Z-1.8000` followed by `G00 Z2.0000` |
| Drill bit changes | `T1`, `M6`, `M0` per bit, smallest bit first |
| End | `G00 Z15.0000`, then `M05`, then `G00 X0.0000Y0.0000` |

**Notes for GRBL (Cubiko):**

- `(MSG, …)` lines are Mach3 messages that GRBL ignores. A drill job
  pauses at each `M0` without saying which bit to fit, so note the order
  (smallest first).
- Tool changes lift to **Tool change Z** (default 20 mm). Make sure the
  machine has that much Z travel above your Z0, or lower it on the
  Excellon object.
- If cuts get shallower as a job runs, lower the **Plunge** rate: the Z
  motor may be skipping steps when plunging. Also check the board is
  flat.
