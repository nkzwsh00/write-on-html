# write-on-html

Write on the HTML your agent made. It reads your notes, fixes the file, and replies on the page.

[日本語](README.ja.md)

- **Small**: two source files, Python standard library only. Read it all before you run it.
- **Yours only**: opens on localhost, or on your own [Tailscale](https://tailscale.com) devices. Nobody else's.
- **HTML only**: no Markdown, no video, no editor. Your file is never modified; the comment layer is added as it is served.

It suits an agent that runs on another machine: open the page on the laptop in front of you, write on it, and the agent over there picks it up.

## Install

Linux or macOS, Python 3.9 or later.

```bash
git clone https://github.com/nkzwsh00/write-on-html ~/write-on-html
mkdir -p ~/.local/bin ~/.claude/skills ~/.codex/skills
ln -s ~/write-on-html/write_on_html.py ~/.local/bin/write-on-html      # must be on your PATH
ln -s ~/write-on-html/skills/write-on-html ~/.claude/skills/           # Claude Code
ln -s ~/write-on-html/skills/write-on-html ~/.codex/skills/            # Codex
```

`uv tool install git+https://github.com/nkzwsh00/write-on-html` also installs the command, without the skill.

## Use

Ask your agent for a page, or say "I want to comment on this HTML". It replies with a URL.

1. Press the round **✎** button in the corner and click anything on the page, or select some text. If the button is in the way, drag it to another corner.
2. Write what should change and press **Add**. Add as many as you like.
3. Press **Send**. Nothing reaches the agent before that.

The agent answers under each comment, and **Show update** appears when the page has changed.

Other agents can use the commands directly:

```bash
write-on-html open report.html          # print the URL
write-on-html wait report.html          # block until comments are sent, then print them (--json)
write-on-html done ID "what I changed"
write-on-html reply ID "a question"
```

## Open it from your other devices

By default only the same computer can connect. To use your own Tailscale devices, pass `--network tailscale`, or make it the default in `~/.config/write-on-html/config.json`:

```json
{ "network": "tailscale" }
```

The server then listens on this machine's Tailscale address only, and checks every request against the devices signed in as the same Tailscale user. Other people in your tailnet, shared devices and tagged devices are refused. Without Tailscale, `ssh -L` to the port works with the default setting.

See [SECURITY.md](SECURITY.md) for what is and is not protected.

## Limits

- Everything in the page's folder can be read at the URL, except names starting with `.`.
- Comments are kept in `~/.local/share/write-on-html/comments.json` by the file's absolute path. Moving or renaming the file leaves them behind.
- You cannot comment inside an iframe or a `showModal` dialog, or on a page whose CSP forbids scripts. Pages must be in UTF-8 or another ASCII-compatible encoding, not UTF-16.
- A server started by `open` exits after 12 hours without a visitor. `serve` runs until you stop it.

If you want direct editing, Markdown or video, see [human-review](https://github.com/petergyang/human-review). To review with other people, see [fusen](https://github.com/souvikinator/fusen).

## Test

```bash
python3 -m unittest discover -s tests   # browser tests run if Playwright is installed
```

## License

MIT
