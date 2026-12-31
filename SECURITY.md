# Security

## What it does

- Listens on `127.0.0.1`, or with `--network tailscale` on the machine's Tailscale IPv4 address. Never on `0.0.0.0`.
- With Tailscale, accepts only addresses of devices signed in as the same user as this machine. The list is read from `tailscale status`, at most 60 seconds old. If it cannot be read, or the machine changes owner, nobody gets in. A tagged machine has no owner, so it refuses to start.
- Checks the `Host` header against DNS rebinding, requires JSON for writes so other websites cannot post, and forbids other websites from embedding pages or loading files.
- Serves only files inside the page's folder, without hidden files or symlinks that lead to them or outside. Refuses to serve your home folder or anything above it.
- Keeps comments in a folder only you can open, and never serves that folder.

## What it does not do

- There is no login. In local mode, any program or user on the same computer can connect.
- Traffic is plain HTTP. In Tailscale mode, Tailscale encrypts it between devices.
- Scripts in the page run as usual. They can read every file in the folder, and read, add, send and delete the comments of every page in it, so a comment can reach your agent without you writing it. Open only pages whose scripts you trust.
- Comments are instructions to your agent. Text taken from the page is labelled as such and kept to one line, but the agent still reads it.

## Reporting

Please use "Report a vulnerability" on the repository's Security tab rather than a public issue.
