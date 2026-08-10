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

Made for people who are new to Linux Mint or Ubuntu.

---

## Install it

You need Linux Mint or Ubuntu, about 6GB of free disk space, and 4GB of memory
(8GB is more comfortable).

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

1. check you are on Mint or Ubuntu, and stop politely if you are not,
2. check you have enough disk space and memory,
3. install a few packages with `apt` (it asks for your password once),
4. download the helper model, about 3.3GB — this is the slow part, and you get
   a progress bar,
5. ask you one question: how much help do you want?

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
  model file from Hugging Face. After that it never connects to anything.
- Nothing you type is saved. There is no history file, no log of your questions,
  and no memory between sessions. The only thing Bambino writes down is which
  tier you picked and whether you paused it.
- The model runs on your processor, from a file on your disk. No API keys, no
  accounts, no sign-in.
- Bambino cannot be reached from outside your computer. There is no server, no
  port, and nothing listening.

---

## If something goes wrong

**`./install.sh` says "permission denied".**
The file needs to be marked as runnable: `chmod +x install.sh scripts/uninstall.sh`.
Or just run `bash install.sh`.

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
  state.py                  which tier, and is it paused
  safety/
    rules.py                reads safety_rules.conf
    checker.py              decides what runs. No AI in here at all.
tests/                      76 tests, most of them about the safety layer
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

### Not in version 1.0

Left out on purpose, with the hooks in place to add them later:

- chaining several commands into one request (v1 does exactly one command per
  request)
- distributions other than Mint and Ubuntu
- command history and undo
- remembering anything about you between sessions
- background health checks — planned for v1.1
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
