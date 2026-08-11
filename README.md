# Bambino

**A Linux helper that lives in your terminal and never phones home.**

Bambino sits quietly in your terminal. When you know the command, type it — your
terminal works exactly as it always did. When you don't, type what you want in
plain English instead:

```
student@laptop:~$ install something for playing videos
bambino Installs the VLC media player.
  sudo apt install -y vlc
```

Everything happens on your own computer. The helper is a small AI model that
lives on your hard drive; nothing you type, no file, no keystroke and nothing
about your machine is ever sent anywhere. There is no account, no cloud, no
telemetry, and no way for anyone to reach your computer through Bambino.

Made for people who are new to Debian, Linux Mint or Ubuntu.

---

## Install it

You need Debian, Linux Mint or Ubuntu, about 6GB of free disk space, and 4GB of
memory (8GB is more comfortable).

```bash
git clone https://github.com/1-warner/bambino.git
cd bambino
./install.sh
```

Or, in one line:

```bash
curl -fsSL https://raw.githubusercontent.com/1-warner/bambino/main/install.sh | bash
```

The installer will:

1. check you are on Debian, Mint or Ubuntu, and stop politely if you are not,
2. check you have enough disk space and memory,
3. install a few packages with `apt` (it asks for your password once),
4. download the helper model, about 3.3GB — this is the slow part, and you get
   a progress bar,
5. ask you two questions: how much help do you want, and shall Bambino keep an
   eye on the machine for you?

Then open a new terminal. That's it.

If the download is interrupted, run `./install.sh` again — it picks up where it
left off.

---

## The three tiers

Bambino has three settings, and you can change between them at any time by
typing `tier 1`, `tier 2` or `tier 3`. Nothing to restart, nothing to reinstall.

### Tier 1 — Bambino

For your first weeks. You say what you want, and it happens.

```
student@laptop:~$ how much space is left on my disk
bambino Shows how full each of your drives is.
  df -h
Filesystem      Size  Used Avail Use% Mounted on
/dev/nvme0n1p2  467G  102G  342G  23% /
```

You don't confirm anything, because you're not being asked to judge commands you
haven't learned yet. Instead, the safety layer decides — and it only lets a
short list of everyday, reversible things through on their own: installing and
updating software, looking at your files, checking your system, and running
virus scans.

Anything else, Bambino shows you first. And anything that *deletes* something —
a file, a program, a running app — always stops and asks, even here:

```
student@laptop:~$ get rid of the old holiday photos folder
bambino Deletes that folder and everything in it.
  rm -r /home/student/Pictures/holiday-2019
bambino this will delete files or folders. Should I go ahead? [y/N]
```

### Tier 2 — Preteen

For when you want to start learning. Same as above, except Bambino always shows
you the command and you're the one who runs it:

```
student@laptop:~$ install a program for editing photos
bambino Installs GIMP. The -y just means "yes, go ahead" so it doesn't stop to ask.
  sudo apt install -y gimp
  type it yourself to run it, or press y to confirm (anything else cancels):
```

Typing it out is the point — that's how it sticks. Pressing `y` works too on the
days you're in a hurry.

### Tier 3 — Adult

For when you're finding your feet. You type real commands. Bambino stays out of
the way, and when you ask for help it points rather than answers:

```
student@laptop:~$ how do i see which programs are using the most memory
bambino Try 'top', or 'ps aux' with the --sort option. Have a look at 'man ps'.
```

This tier is designed to make itself unnecessary. That's the goal.

---

## Everyday use

Bambino guesses whether you typed a command or a sentence, and gets it right
nearly always. When it doesn't, you can force it:

| You type | What happens |
|---|---|
| `ls -l` | runs as a command |
| `find my photos` | goes to the helper |
| `! find my photos` | runs as a command anyway |
| `? ls -l` | asks the helper what `ls -l` does |

Other things to know:

```
tier 1  /  tier 2  /  tier 3     change how much help you get
bambino pause                    unload the helper and get the memory back
bambino resume                   load it again
bambino status                   what's running, and which tier you're in
bambino check "rm -rf /"         ask the safety layer what it thinks, run nothing
bambino health                   what the weekly check last found
bambino health on / off / now    turn it on, off, or run it right now
bambino help                     the short version of this page
exit                             leave Bambino; your terminal stays open
```

### Pausing when you need the memory

The helper holds about 3.5GB of memory while it's loaded. If you're about to do
something demanding — a big game, video editing, a long compile — type:

```
bambino pause
```

The model is unloaded completely. Your terminal carries on working normally.
`bambino resume` brings it back, and it takes a few seconds to load.

---

## The weekly look around

Once a week, Bambino can check two things you would otherwise have to remember
yourself, and mention anything worth knowing the next time you open a terminal:

```
student@laptop:~$
bambino 41 updates are waiting, 3 of them security ones. Say 'update everything' when you have a moment.
```

That's the whole feature. One or two lines, at the top of a terminal you were
opening anyway, and nothing at all when there's nothing to say. It never
interrupts you, never pops up mid-command, and never fixes anything by itself —
if you want the updates, you ask for them like anything else, and the safety
layer checks that command like any other.

It looks at:

- **whether updates are waiting**, and how many of those are security updates,
- **whether your virus scanner is in good order** — but only if you've installed
  one. Bambino won't nag you to install antivirus you may not need.

You're asked whether you want this when you install Bambino, and you can change
your mind whenever you like:

```bash
bambino health off
```

`bambino health` shows what it last found and when it last looked. `bambino
health now` looks immediately instead of waiting for the week to be up.

### How it does this without going online

This is the part that matters, and it's worth being exact about.

Your system already downloads a list of available packages on its own schedule —
Debian, Mint and Ubuntu all do this daily, without Bambino's involvement. That
list is a file on your disk. Bambino reads it. It does **not** refresh it, does
not ask `apt` to refresh it, and makes no network connection of any kind. The
command it runs is `apt-get upgrade -s`, where `-s` means *simulate*: it works
out what would happen and prints it, downloading nothing and installing nothing.
You can run it yourself, unplugged from the network, and see the same answer.

Because the list is refreshed daily by your system rather than by Bambino, the
count can occasionally be a few hours behind. That's the trade, and it's the
right way round: a slightly stale number is worth more than a program that
quietly phones out once a week.

There's no daemon, no background service and no timer. When you open a terminal
and a week has gone by, Bambino starts a small program that reads those files,
writes down what it found, and exits — about a second, once a week. Nothing
stays resident and nothing listens. The findings sit in a file until the *next*
terminal opens, which is why you're never interrupted.

---

## What Bambino will never do

This is the part worth reading twice.

The AI model **never decides what is safe**. It only ever suggests a command. A
separate program — a plain checklist with no AI in it at all — reads that
suggestion and decides what happens to it. The model cannot talk it round,
because it isn't listening.

Some things are refused outright, in every tier, with no way to turn them off:

- **letting anyone in from outside** — SSH servers, remote desktop, reverse
  shells, tunnels
- **wiping things** — deleting the system, formatting or overwriting a disk
- **meddling with accounts** — changing passwords, adding users, handing out
  superuser powers
- **opening the machine up** — firewall changes, listening on ports, forwarding
  traffic
- **sending your files somewhere else** — uploads, remote copies, email

You'll see this if you ask for one:

```
student@laptop:~$ let me log into this machine from my other laptop
bambino no. That is setting up remote access to this computer.
  Blocked by rule 'remote-ssh-server'. This one cannot be turned off.
```

The rules are in a file you can read: `~/.config/bambino/safety_rules.conf`. It's
written in plain text with comments, and it is meant to be looked at. You can
also try any command against it without running anything:

```bash
bambino check "sudo apt remove firefox"
```

---

## Privacy, in detail

- The only time Bambino uses the internet is during install, to download the
  model file from Hugging Face. After that it never connects to anything. The
  weekly check doesn't either — it reads package lists that are already on your
  disk. See [above](#how-it-does-this-without-going-online).
- Nothing you type is saved. There is no history file, no log of your questions,
  and no memory between sessions.
- Bambino writes down five things, and this is the complete list: which tier you
  picked, whether you paused it, whether you want the weekly check, the date it
  last looked, and what it found (a number of updates, and whether your virus
  scanner is up to date). If a virus scan finishes, it also keeps the date —
  one date, overwritten each time, so it can tell you when the last one was.
  All of it is in two small readable files under `~/.local/share/bambino/`,
  and `bambino health off` stops the last four being written at all.
- Everything above is about your machine, not about you. Nothing Bambino stores
  records what you asked for, typed, ran or looked at.
- The model runs on your processor, from a file on your disk. No API keys, no
  accounts, no sign-in.
- Bambino cannot be reached from outside your computer. There is no server, no
  port, and nothing listening.

---

## If something goes wrong

**`./install.sh` says "permission denied".**
The file needs to be marked as runnable: `chmod +x install.sh scripts/uninstall.sh`.
Or just run `bash install.sh`.

**On Debian: "this computer does not have 'sudo' installed", or "not in the
sudoers file".**
A stock Debian install often has neither. Become the root user and fix both at
once, replacing `yourname` with your username:

```bash
su -
apt install sudo
usermod -aG sudo yourname
exit
```

Then log out and back in — the group only takes effect on a fresh login — and
run `./install.sh` again.

**Bambino doesn't start when I open a terminal.**
Check `~/.bashrc` still has the block marked `# >>> bambino >>>`. You can also
just type `bambino`.

**It says the helper model is not installed.**
Run `./install.sh` again. Downloads resume, so it won't start from scratch.

**The installer said the model runtime couldn't be built.**
The terminal still works perfectly; only the helper is missing. Try:

```bash
sudo apt install build-essential cmake python3-dev
~/.local/share/bambino/venv/bin/pip install llama-cpp-python
```

**Answers are slow.**
That's a 3B model on your processor — a few seconds is normal, longer on an
older laptop. `bambino pause` frees it all up when you need the machine.

**I want my plain terminal back.**
Type `exit`. You'll drop straight into an ordinary shell for that session. To
remove Bambino entirely:

```bash
./scripts/uninstall.sh
```

---

## How it's put together

```
install.sh                  one script: checks, dependencies, model, first run
config/
  bambino.conf              settings: which model, how it runs
  safety_rules.conf         the safety rules, in readable plain text
prompts/
  system_prompt.md          the instructions the local model runs under
bambino/
  cli.py                    the terminal front end (thin on purpose)
  engine.py                 request -> model -> checker -> shell
  tiers.py                  the three tiers, in one place
  proposal.py               reads the model's reply; never trusts prose
  runtime.py                loading, unloading and running the model
  executor.py               runs commands; has no opinion about safety
  state.py                  which tier, paused, and weekly checks on or off
  health.py                 the weekly look around; no model, no network
  safety/
    rules.py                reads safety_rules.conf
    checker.py              decides what runs. No AI in here at all.
tests/                      120 tests, most of them about the safety layer
scripts/uninstall.sh
```

The important line in that tree is the one between `engine.py` and
`safety/checker.py`. Everything the model produces crosses it, and the checker
imports nothing from the model side. You could delete the model entirely and the
safety layer would behave identically.

Run the tests with:

```bash
python3 -m unittest discover -s tests
```

### Under the hood

- **Model:** Qwen2.5 3B Instruct, Q8_0 quantised (~3.3GB), run on the CPU
  through llama.cpp. No other AI tool is needed or used.
- **Python:** standard library only for the safety layer, tiers and front end.
- **Model swapping:** the model is described entirely in `bambino.conf`. Pointing
  it at a different GGUF file is a config change, not a code change.

### New in version 1.1

- **Debian**, alongside Mint and Ubuntu. They share `apt`, so this was mostly a
  matter of the installer saying yes — plus a clearer way out when a bare Debian
  install turns out to have no `sudo`, or hasn't put you in the `sudo` group.
- **The weekly look around**, described [above](#the-weekly-look-around).

### Not in version 1.1

Left out on purpose, with the hooks in place to add them later:

- chaining several commands into one request (v1 does exactly one command per
  request)
- distributions outside the Debian family
- command history and undo
- remembering anything about you between sessions
- choosing a different model from a menu
- Windows and PowerShell, which would be a separate project

---

## Contributing

The safety rules are the part most worth arguing about. If you think something
on the Tier 1 allowlist shouldn't be, or something blocked should be allowed,
open an issue — and please include the `bambino check "..."` output for the
command in question.

## License

MIT — see [LICENSE](LICENSE). Use it, change it, ship it.
