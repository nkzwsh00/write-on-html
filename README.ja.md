# write-on-html

エージェントが作った HTML に、直接書き込む。エージェントは書き込みを読んでファイルを直し、ページ上で返事をする。

[English](README.md)

- **小さい**: ソースは2ファイル、Python の標準ライブラリだけ。全部読んでから使える。
- **自分だけ**: 開けるのは同じ PC か、自分の [Tailscale](https://tailscale.com) 端末だけ。
- **HTML だけ**: Markdown、動画、編集機能はない。元のファイルは書き換えず、表示するときだけコメント機能を差し込む。

エージェントが別のマシンで動いているときに向く。手元の PC でページを開いて書き込むと、向こうのエージェントに届く。

## 入れる

Linux か macOS、Python 3.9 以降。

```bash
git clone https://github.com/nkzwsh00/write-on-html ~/write-on-html
mkdir -p ~/.local/bin ~/.claude/skills ~/.codex/skills
ln -s ~/write-on-html/write_on_html.py ~/.local/bin/write-on-html      # PATH の通った場所に置く
ln -s ~/write-on-html/skills/write-on-html ~/.claude/skills/           # Claude Code
ln -s ~/write-on-html/skills/write-on-html ~/.codex/skills/            # Codex
```

`uv tool install git+https://github.com/nkzwsh00/write-on-html` でもコマンドは入る(スキルは入らない)。

## 使う

エージェントにページを頼むか、「この HTML に書き込みたい」と伝える。返事に URL が書かれる。

1. 角の丸い ✎ ボタンを押して場所をクリックする。文字を選択してもよい。ボタンが邪魔なときは、つかんで別の角へ動かす。
2. 直してほしいことを書いて「追加」を押す。続けて何か所でも付けられる。
3. 「○件を送る」を押す。押すまでエージェントには渡らない。

エージェントの返事は同じコメントに付き、ページが変わると「更新を表示」が出る。画面の言語はブラウザーに合わせて日本語か英語になる。

## ほかの端末から開く

最初は同じ PC からしか開けない。自分の Tailscale 端末から開くには `--network tailscale` を付けるか、`~/.config/write-on-html/config.json` で既定にする。

```json
{ "network": "tailscale" }
```

このマシンの Tailscale アドレスだけで待ち受け、同じ Tailscale ユーザーの端末かどうかを確かめる。同じ tailnet のほかの人、共有された端末、タグ付きの端末は断る。

守れる範囲は [SECURITY.md](SECURITY.md)、制限とコマンドは [README.md](README.md) を参照。

## ライセンス

MIT
