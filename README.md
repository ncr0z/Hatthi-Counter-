Hatthi Counter

A creepy bobblehead that counts how many times you jerk off, judges you for it, and asks if you want to stop.

It's a small desktop app written in Python, with twelve characters, 180 strange lines and no dependencies. It runs offline, and your count never leaves your computer.

Crude humor, made for adults.

<!-- Add a screenshot: save it as screenshot.png next to this file, then remove this comment's arrows. ![Hatthi Counter](screenshot.png) -->
What it does
Counts. Total, today, last 7 days, time since the last one and your longest gap.
Asks. Every click brings up a pop-up asking if you want to stop. Say yes and come back later, and it tells you exactly how long you lasted.
Reacts. Characters gasp, smirk, grin, blink, follow your mouse and get dizzy when you drag them.
Dries out. The higher today's count, the more they shrivel. Give them water to bring them back, or one glass too many to get them jacked.
Talks. Poke them, spin them or ignore them for half a minute and they say something odd.
Hides. The panic button turns the window into a working calculator.
Characters
Name	What they are	Their problem
Hatthi	A fist	The original
Billu	A cat	Has seen what you do
Khopdi	A skull	Used to be like you
Aloo	A potato	Sprouts when neglected
Dadi	A grandma	Not angry, just disappointed
Jyotishi	A fortune teller	Saw this coming
Ullu	An owl	Never blinks
Bhoot	A ghost	Fades away
Robot	A robot	Rusts and glitches
Dimaag	Your brain	Shrinks
Chai	A glass of chai	Goes cold, then empty
Coach	A coach	Yells
Run it

You need Python 3.8 or newer. There is nothing to pip install.

Download this repo (Code > Download ZIP) and unzip it, or clone it.
Open a terminal in the folder and run:
python hatthi_counter.py

On Windows you can also double-click the file. Rename it to hatthi_counter.pyw to get rid of the console window.

If Python says No module named 'tkinter', install it:

Debian or Ubuntu: sudo apt install python3-tk
macOS with Homebrew: brew install python-tk
Controls
Do this	To
Click the side arrows, or press , and .	Change character
Click a character, or press Space or Enter	Poke it
Drag a character, or press the arrow keys	Make it wobble
Click Panic, or press Esc	Turn into a calculator
Type 69 then = on the calculator	Come back
Your data

Everything is saved after each click in hatthi_save.txt, next to the app. If that folder can't be written to, it goes in your home folder instead. The app makes no network connections.

Back up or move your count: copy hatthi_save.txt.
Start over: press Reset, or delete the file.

The save file is plain text that anyone using your computer can read. It's listed in .gitignore so you don't commit it by accident.

Add your own lines

Open hatthi_counter.py and find CHARACTERS. Every character has these two lists:

poke: said when you click them
odd: strange lines that turn up at random

Add a line in quotes with a comma after it. {n} becomes the total count and {t} becomes today's.

python
"odd": [
    "I used to have another hand. We do not talk about him.",
    "Your new line goes here. You are on number {n}.",
],

Lines under about 60 characters fit the speech bubble best.

Add a character

Copy one of the entries in CHARACTERS and change it. The drawings are small SVG snippets:

body: the main shape. Use fill="url(#ok)" for the part that should change color as it dries out.
jaw: the part that drops when the mouth opens
cracks: details that appear as it dries out
front: optional, drawn on top of the face (glasses, a whistle)

Draw on a 430 x 400 canvas. The eyes sit at (188, 108) and (242, 108), and the neck should reach y = 284. Only path, circle, ellipse, rect and g work, and paths can't use the A or S commands.

Contributing

New lines, new characters and bug fixes are all welcome. Open an issue or send a pull request.

Keep it to one file with no dependencies.
Weird and freaky is good. Drawings stay non-sexual, and jokes don't target real people or groups.
For a new character, include a screenshot.
For a bug, say which system and Python version you use.
License

MIT. Use it, change it, share it.
