# FlatCAM: 2D Computer-Aided PCB Manufacturing

(c) 2014-2016 Juan Pablo Caram

FlatCAM prepares CNC jobs for making circuit boards on a CNC router. It takes
the Gerber and drill files from your PCB design program and makes the G-code
that mills around the copper tracks, drills the holes and cuts out the board.

This version runs on Python 3.14 with current libraries, and adds a cutting
tool library, numbered G-code files for a whole board, and dry runs. It is set
up for small GRBL machines such as the Genmitsu Cubiko. [CHANGELOG.md](CHANGELOG.md)
describes every feature in detail.

- [Installation](#installation)
- [First-time setup](#first-time-setup)
- [Making a single-sided board](#making-a-single-sided-board)
- [Making a double-sided board](#making-a-double-sided-board)
- [Cutting out the board](#cutting-out-the-board)
- [Dry run](#dry-run)
- [If something looks wrong](#if-something-looks-wrong)
- [Running the tests](#running-the-tests)

## Installation

You need **Python 3.10 or newer** (3.14 is the most tested).

### Install the package

One file, `flatcam-8.5-py3-none-any.whl`, installs on Windows, macOS and Linux.
It needs Python, and an internet connection to fetch the libraries FlatCAM uses.
Open a terminal in the folder the file is in.

**Windows** (Python from [python.org](https://www.python.org/downloads/)):

    py -m pip install flatcam-8.5-py3-none-any.whl
    py -m FlatCAM

**macOS** (Python from python.org, not Homebrew's, which doesn't allow this):

    python3 -m pip install flatcam-8.5-py3-none-any.whl
    python3 -m FlatCAM

**Linux** (Ubuntu and Debian shown):

    sudo apt install pipx python3-tk \
        libegl1 libgl1 libsm6 libx11-xcb1 libxcb-cursor0 \
        libxcb-icccm4 libxcb-image0 libxcb-keysyms1 libxcb-randr0 \
        libxcb-render-util0 libxcb-shape0 libxcb-xinerama0 libxcb-xkb1 \
        libxkbcommon-x11-0
    pipx install ./flatcam-8.5-py3-none-any.whl
    flatcam

The last line of each starts FlatCAM. Mind the capitals in `-m FlatCAM`.

FlatCAM prints nothing in the terminal while it runs. To see what it is doing,
or the details of an error, add `--debug` to the line that starts it:
`py -m FlatCAM --debug`, or `python FlatCAM.py --debug` from the source folder.
On Windows the `flatcam` command has no terminal to print to, so use one of
those there.

Every change on GitHub is checked automatically: the package is installed on
Windows, macOS and Ubuntu, all tests are run and FlatCAM is started. See the
[Actions page](https://github.com/gdfujii/Flatcam/actions).

Without the file, install straight from GitHub by giving this address in its
place: `https://github.com/gdfujii/Flatcam/archive/refs/heads/master.zip`

To remove it: `pip uninstall flatcam` (or `pipx uninstall flatcam`), started the
same way as the install line.

### Or run it from the source folder

**Windows**

1. Install Python from [python.org](https://www.python.org/downloads/).
2. Get FlatCAM: on GitHub, choose **Code > Download ZIP** and unpack it, or
   with Git:

       git clone https://github.com/gdfujii/Flatcam.git

3. Open a terminal (PowerShell or Command Prompt) in the `Flatcam` folder, the
   one with `FlatCAM.py` in it, and install the libraries into a folder of
   their own, `.venv`:

       py -m venv .venv
       .venv\Scripts\python -m pip install -r requirements.txt

4. Start FlatCAM, from the same folder:

       .venv\Scripts\python FlatCAM.py

**Linux and macOS**

The steps are the same:

    git clone https://github.com/gdfujii/Flatcam.git
    cd Flatcam
    python3 -m venv .venv
    .venv/bin/python -m pip install -r requirements.txt
    .venv/bin/python FlatCAM.py

On Ubuntu and Debian, `./setup_ubuntu.sh` installs the system packages it
needs and then does the two `.venv` steps.

### Updating

Close FlatCAM first.

- **Package:** run the install line again with the new file, adding
  `--force-reinstall --no-deps` for pip or `--force` for pipx.
- **Source folder:** get the new files (`git pull`, or download the ZIP again)
  and run its `pip install` line again.

Your settings are kept, in `%APPDATA%\FlatCAM` on Windows and `~/.FlatCAM`
elsewhere.

### Building the package

In the source folder, this writes the `.whl` file to `dist`:

    py -m pip wheel . --no-deps -w dist

Use `python3` instead of `py` on macOS and Linux. The result is the same on
every system.

## First-time setup

Do this once. The settings are used for every new board.

1. **Millimetres.** New installations start in inches. On the **Options** tab,
   choose **PROJECT OPTIONS** in the list at the top, then **mm**, and confirm.
2. **Heights.** Further down the same tab, set **Travel Z**, the height for
   moving between cuts, for example 2 mm, under both Excellon Options and
   Geometry Options. Check **Tool change Z** under Excellon Options: the machine
   needs that much room above the board.
3. **Keep them.** Choose **Options > Transfer options > Project to
   Application**, then **File > Save Defaults**. Don't skip the first: values
   typed on the Options tab are not used until then.
4. **Tools.** On the **Tool** tab, list the V-bits, end mills and drill bits you
   have, with their feed, plunge rate and spindle speed. Everything on this tab
   is in mm. Under **Operations**, choose:
   - **Isolation routing:** the V-bit or end mill that mills around the copper,
     and its depth, for example 0.06 to 0.1 mm.
   - **Board outline:** the end mill that cuts the board out, and its depth: the
     board thickness plus about 0.2 mm.
   - **Drilling:** tick **Drill bits above**, and the depth: the board
     thickness plus about 0.2 mm.

These values are only starting points: test yours on scrap board.

## Making a single-sided board

### Which side is the copper on?

- **Top:** the tracks are on the side the parts sit on, as with surface mount
  parts. Everything is done from one side: follow the steps below.
- **Bottom:** the tracks are on the other side from the parts, as with most
  boards with through-hole parts only. The copper is milled with the board
  turned over, so it needs two alignment holes, like a double-sided board.
  Follow [Making a double-sided board](#making-a-double-sided-board), but open
  only the bottom copper. In step 3 there, **Top copper** stays at **(none)**,
  and there is no `2 Top` file to run. Start with the copper
  facing down, and set Z0 on the bare side for the drilling.

### 1. Open the files

From your PCB program, export the copper layer as a Gerber file and the holes
as Excellon drill files, all with the same origin.

1. **File > New project**.
2. **File > Open Gerber ...**: the top copper.
3. **File > Open Excellon ...**: each drill file.
4. Check that the holes sit on their pads, and see where 0, 0 is on the plot:
   it is where X0 Y0 will be on the board.
5. **File > Save Project As ...**

### 2. Make the G-code

1. **File > Generate and Export All G-Code...**
2. Check that **Top copper** is your copper layer, and **Bottom copper** is
   **(none)**. With several drill files, tick the ones to drill.
3. Choose the board name and the folder, and click **Generate and Export**.
   Read any warnings, for example a hole with no drill bit of its size.

| File | What it does |
|---|---|
| `Board - 1 Drill.nc` | Drills all holes, with a pause to fit each bit |
| `Board - 2 Top.nc` | Mills around the copper tracks |

The outline is not included: see [Cutting out the board](#cutting-out-the-board).

A [dry run](#dry-run) now shows whether everything is the right size and in
the right place, before anything is cut.

### 3. Run it

1. Fix the blank board flat on a spoilboard, copper up.
2. Move the bit to where X0 Y0 goes, with room for the whole board from there,
   and set **X0 Y0** on the machine. Leave it unchanged until the board is done.
3. Run `1 Drill`. At each pause, fit the bit it asks for, set **Z0** on the
   copper, and resume. If your machine doesn't show which bit, look at the
   list at the top of the file: they are used in that order.
4. Run `2 Top`. It starts with a pause too: fit the isolation bit, set **Z0** on
   the copper, and resume. If your machine has auto-leveling, use it for this
   file.
5. Cut out the board last.

## Making a double-sided board

The board is turned over between the sides. Pins in two **index (alignment)
holes** put it back in exactly the right place, and X0 Y0 is always at index
hole 1.

You need two pins, and a drill bit of the same size listed on the Tool tab.
Export the top copper, the bottom copper and the drill files, **all as seen
from the top, not mirrored**: FlatCAM mirrors the bottom itself.

### 1. Open the files

1. **File > New project**.
2. **File > Open Gerber ...**: the top copper, then the bottom copper.
3. **File > Open Excellon ...**: each drill file.
4. Check that the holes sit on the pads of both layers. If the bottom doesn't
   fit, it was exported mirrored: export it again.
5. **File > Save Project As ...**

### 2. Choose the index holes

1. Choose **Tool > Double-Sided PCB Tool**, and the bottom copper as **Bottom
   Layer**.
2. Leave **Set origin at first hole** and **Mirror axis from holes 1 and 2**
   ticked.
3. Click **Pick on Plot**, then click two holes of the board that fit your pins,
   far apart. **Take two on one horizontal line to turn the board over left to
   right**, or on one vertical line to turn it over top to bottom.
4. **Click Pick on Plot again to turn picking off.** This sets X0 Y0 at the
   first hole picked, and the line the board is turned over on.
5. Tick **Drill index holes deeper**, with a depth that reaches well into the
   spoilboard, so that the pins stand firmly.

No suitable holes in the board? Type two places beside it into **Alignment
Holes** instead, for example `(-5, 5), (-5, 28)`, with the pin size as **Drill
diam.** and the line to turn over on as **Mirror Axis** and **Point/Box**, with
**Mirror axis from holes 1 and 2** unticked. The mirror images of these holes
are drilled too, so the blank needs room on both sides. The change log's
[double-sided guide](CHANGELOG.md#making-a-double-sided-board) explains this.

### 3. Make the G-code

1. **File > Generate and Export All G-Code...**
2. Check **Top copper**, **Bottom copper** and, with several drill files, the
   ones to drill.
3. Choose the board name and the folder, and click **Generate and Export**.

| File | What it does |
|---|---|
| `Board - 0 Index Drill.nc` | Sets X0 Y0 and drills only the index holes |
| `Board - 1 Drill.nc` | Drills all other holes |
| `Board - 2 Top.nc` | Mills the top copper |
| `Board - 3 Bottom.nc` | Mills the bottom copper, already mirrored |

Try them with a [dry run](#dry-run) first.

### 4. Run it: first side

1. Fix the blank flat on a spoilboard, top side up.
2. Fit the index hole bit and move it over **where index hole 1 goes**, with room
   for the whole board from there. Set **Z0** on the copper.
3. Run `0 Index Drill`. **It sets X0 Y0 to where the bit is when it starts.**
   Don't change X0 Y0 after this. To run the file again, first send the machine
   to X0 Y0.
4. Run `1 Drill`. If the board has other holes the size of the index holes, it
   starts with the bit still fitted and no pause (the top of the file says so).
   At each pause, fit the bit it asks for, set **Z0** on the copper and resume.
5. Run `2 Top`: fit the isolation bit at the pause, set **Z0** and resume.

### 5. Run it: second side

1. Release the board and turn it over: left to right if the index holes are side
   by side, top to bottom if they are one above the other.
2. Put it on pins in the index holes in the spoilboard. Hole 2 is now on the pin
   where hole 1 was, at X0 Y0. Fix it down.
3. Run `3 Bottom`: at the pause, set **Z0** again on this side's copper and
   resume. Leave X0 Y0 as it is.
4. Cut out the board last.

## Cutting out the board

**Generate and Export All G-Code** doesn't make the outline. Make it
afterwards, in the same project, so that it has the same X0 Y0:

1. Double-click a copper Gerber in the Project tab: the side facing up when you
   cut it out, so the **bottom** copper if you have turned the board over.
2. On its **Selected** tab, under **Board cutout**, set the margin around the
   copper and the size and number of the gaps. The gaps leave small bridges that
   hold the board in place. Click **Generate Geometry**.
3. Double-click the new object ending in `_cutout`, and click **Generate** under
   **Create CNC Job**.
4. Double-click the new CNC job, and click **Export G-Code**.
5. Run it last, with the end mill set for **Board outline** on the Tool tab and
   Z0 set on the board. Then cut the bridges by hand.

The outline is a rectangle around the copper. It is not in the dry run files.

## Dry run

A dry run tries out the whole job without cutting: the same moves, with the
spindle never started. Tick **Motor off,** in the **Generate and Export All
G-Code** window and choose one:

| | Draw with the pen | Stay above the board |
|---|---|---|
| What it does | Draws every cut and hole on paper | Makes the moves in the air |
| Good for | Checking size, position and hole alignment | Checking the moves, and that nothing is in the way |
| Needs | The 3D printed pen holder | Nothing |
| Bit changes | No pauses | Pauses as in the real job |
| Files | `Board - 2 Top PEN DRY RUN.nc` ... | `Board - 2 Top DRY RUN.nc` ... |

The files are saved next to the real ones and don't replace them. With either,
the `0 Index Drill` file sets X0 Y0 like the real one.

**A dry run never goes higher than 5 mm above Z0**, not even for bit changes or
at the end, to stay off the upper limit switch. Leave at least 5 mm of upward
travel when you set Z0. Z moves in your own prepended or appended G-code whose
height above Z0 isn't known (`G28`, `G30`, `G53`, or after `G91`) are left out.
A homing command (`$H`) is kept.

### Staying above the board

1. Choose **stay above the board** and how far, 2 mm unless you change it: the
   lowest move is that far above Z0, and the highest 5 mm.
2. Set X0 Y0 as for the real job, and Z0 on the copper with the bit that is
   fitted.
3. Run the files in order. At a pause for a bit change, just resume without
   changing the bit: 5 mm leaves little room, and a longer bit would hang lower.

### Drawing it with a pen

The machine can draw the whole job on paper with an Ultra Fine Point Sharpie,
spindle off. The pen slides freely in a holder on the outside of the spindle
housing and presses down by its own weight. A
collar clamped on the pen rests on the top of the holder's tube: it is the
stop that lifts the pen off the paper when the machine goes up.

The holder and collar to 3D print are in `pen_holder/`, for three barrel
sizes: use the smallest bore the pen drops through freely.

#### Make the files

1. **File > Generate and Export All G-Code...**
2. Tick **Motor off,** and leave **draw with the pen** selected.
3. Leave **Press** at 0.5 mm and **Lift** at 2 mm to start with. Lift can't be set
   above 5 mm.
4. **Generate and Export** saves `Board - 0 Index Drill PEN DRY RUN.nc` and so
   on, next to the real files. Run only files named `PEN DRY RUN` with the pen,
   and never with a bit in the spindle: they go below Z0.

#### Fit the holder and the pen

1. Take the bit out of the spindle.
2. Screw the holder to the two slots in the side of the housing. The same part
   fits both sides. **Try the left side first** (seen from the front of the
   machine): turned that way up, the tube points down, which guides the pen
   closer to its tip and may hold it steadier. On the right side the tube
   points up, leaving more of the pen free below.
3. Move the machine by hand controls through the area to be drawn, with Z up,
   and check that nothing hits the frame. The pen is about 69 mm in front of
   the mounting screws, so the machine has to reach further back than for
   cutting.

#### Set the stop, Z0 and X0 Y0

1. Tape paper flat where the board goes.
2. Lower the machine until the lowest part of the holder, housing and collet
   is about 5 to 10 mm above the paper.
3. Drop the uncapped pen through the tube until its tip rests on the paper.
   Slide the collar down onto the top of the tube, with its screw pointing
   away from the housing, and tighten it. Raise the machine: the pen must lift
   with it, and still slide up freely when pushed.
4. **Z0:** lower the machine in small steps until the tip just touches the
   paper, with the collar still resting on the tube. Set Z0 there, by hand:
   automatic probing does not know about the pen.
5. **X0 Y0:** raise the pen a little, move it over where index hole 1 goes, and
   run step 0 first: it sets X0 Y0 to where the pen is. Without a step 0, set
   X0 Y0 yourself.

**Keep the pen's travel in the holder to 1 mm or less.** The barrel is slightly
tapered, so the further it slides, the more it wobbles. The travel is how far
the machine goes below the point where the tip touches: the **Press** setting,
which can't be set above 1 mm, plus or minus any unevenness of the paper. At
0.5 mm, that allows for paper 0.5 mm higher or lower than where Z0 was set.
While it draws, look at the gap under the collar: if it opens more than 1 mm,
set Z0 again or flatten the paper; if it closes, the pen may skip.

#### Draw

1. Run steps 0, 1 and 2, those the board has, on the same sheet. Every hole is
   a dot, drawn at the **Press** depth whatever the drill depth, and every
   isolation cut a line. There are no pauses for bit changes.
2. Check that the dots are in the middle of their pads, and that everything
   fits on the board.
3. Put down a fresh sheet for step 3, the bottom. It is drawn mirrored, as on
   the board turned over. Keep X0 Y0 and Z0.

The pen's line is wider than the cut, so narrow gaps run together. The drawing
shows positions, not widths.

#### Before cutting

**X0 Y0 and Z0 are the pen's, not the bit's.** Take the pen out, fit the bit,
then set both again: Z0 on the copper, and X0 Y0 with the bit (over index
hole 1 before running the real step 0, if there is one). Draw before drilling
the real index holes. After that, a pen run would lose the X0 Y0 they set.

## If something looks wrong

| Problem | Try |
|---|---|
| FlatCAM says it can't start, or a library is missing | Start it with the same Python it was installed with, as shown under [Installation](#installation). |
| The two sides don't line up | Both copper files must be exported as seen from the top. X0 Y0 must not change after `0 Index Drill`. |
| The bottom copper needs a mirror axis | Choose the index holes in the Double-Sided PCB Tool. |
| A warning about a drill bit that is not close in size | Add a bit of that size on the Tool tab, or accept the closest one. |
| Tracks are cut too shallow in places | Flatten the board or use auto-leveling. Set Z0 again. |
| The pen doesn't lift, or skips | Set Z0 again with the collar resting on the tube. |

More checks are in the change log, under
[Checking the G-code before cutting](CHANGELOG.md#checking-the-g-code-before-cutting).

## Running the tests

    .venv\Scripts\python -m pip install pytest
    .venv\Scripts\python -m pytest
