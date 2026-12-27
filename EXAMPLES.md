# Examples

## Video

```bash
pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ" "/downloads"
pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ" -f
```

## Audio

```bash
pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ" -a
```

## Playlist

```bash
pyutube "https://www.youtube.com/playlist?list=PLAYLIST_ID"
```

## Extra yt-dlp Flags
```bash
pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ" -- --ignore-errors --write-info-json
```

> [!IMPORTANT]
> **Facing `Sign in to confirm you’re not a bot`, `HTTP Error 403: Forbidden`, or `The page needs to be reloaded`?**
>
> Pass the cookies of your browser:
>
> ```bash
> pyutube "https://www.youtube.com/watch?v=dQw4w9WgXcQ" --cookies-from-browser chrome
> ```
>
> - Replace `chrome` with the browser where you are logged into YouTube. Supported browsers: `brave`, `chrome`, `chromium`, `edge`, `firefox`, `opera`, `safari`, `vivaldi`, `whale`.
> - Update yt-dlp if the error stays: `pip install --upgrade "yt-dlp[default,secretstorage]"`.
> - Install a JavaScript runtime (Deno, Node.js 22+, Bun, or QuickJS) to get all formats. Pyutube finds it automatically.
> - Remove any private playlist query parameters (e.g. `?list=LL`) from single video links.
