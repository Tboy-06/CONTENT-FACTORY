# Making videos from Antigravity or Claude

`backend/mcp_server.py` lets an AI assistant drive the studio. You talk to the assistant
("here's my script, make it moody, use real photos of the ship"), and it uses the studio's
own tools: it starts a video, waits for the 20-second sample, shows it to you, swaps
pictures and lines you want changed, and renders the full video when you say so.

It works with any assistant that supports MCP (Model Context Protocol), including
Antigravity, Claude Code and the Claude desktop app. The assistant can also use its own
browser to find pictures, then hand their addresses to the studio.

## What the assistant can do

| Tool | What it does |
|------|--------------|
| `start_studio` | Starts the studio's server on this computer if it is not running |
| `list_choices` | Voices, styles, looks and frame shapes the studio accepts |
| `create_video` | Starts a video from a topic, and your script if you have one; a 20-second sample first |
| `get_video` | Where a video is, its file, its numbered lines and shots, and what to do next |
| `change_shot` | New photo search words or picture description for one shot |
| `use_media_for_shot` | Puts a picture or clip (web address of the file, or a file on this computer) into one shot |
| `rewrite_line` | New words for one line of narration; the voiceover is re-recorded |
| `change_voice` | Re-records the whole narration with another narrator |
| `render_full_video` | Makes the full video from the sample you reviewed |
| `export_video` | Zips the video with its title, description, tags and thumbnails |
| `list_videos`, `cancel_video` | Recent videos; stop one that is still being made |

It cannot post to social accounts or delete videos: you do those in the studio.
`render_full_video` only works with the id of the sample the assistant showed you, and the
studio refuses it if the sample changed since.

## Setup

The commands below assume the project is at `D:\CONTENT-FACTORY` with its `.venv`.

### Antigravity

Add this entry under `"mcpServers"` in `~/.gemini/config/mcp_config.json`
(Antigravity's MCP settings), then restart Antigravity:

```json
"content-factory": {
  "command": "D:\\CONTENT-FACTORY\\.venv\\Scripts\\python.exe",
  "args": ["D:\\CONTENT-FACTORY\\backend\\mcp_server.py"]
}
```

Antigravity asks before each tool call unless you allow the tools in its settings.

### Claude Code

```powershell
claude mcp add content-factory -- D:\CONTENT-FACTORY\.venv\Scripts\python.exe D:\CONTENT-FACTORY\backend\mcp_server.py
```

### Claude desktop app

Add the same entry as for Antigravity under `"mcpServers"` in
`%APPDATA%\Claude\claude_desktop_config.json`, then restart the app.

## Settings

| Variable | Default | Meaning |
|----------|---------|---------|
| `CF_STUDIO_URL` | `http://127.0.0.1:8000` | Where the studio's server answers |
| `CF_STUDIO_PAGES_URL` | `http://localhost:3000` | Where the studio's pages open (for review links) |

`start_studio` writes the server's output to `studio_server.log` in the studio's temp folder,
replacing it at each start.

## Example

> **You:** Make a 45-second vertical video about Project Azorian from this script: ...
> Use real photos where you can.
>
> **Assistant:** *create_video, then get_video until the sample is ready.* The sample is
> at `output\instant_11.mp4`. Line 2 shows a stat card for "800 MILLION DOLLARS"; shot 3
> found no real photo, so it is a generated picture.
>
> **You:** Find a real photo of the Glomar Explorer for shot 3.
>
> **Assistant:** *searches the web in its browser, then use_media_for_shot with the image's
> address.* Done, shot 3 now shows the ship. Shall I make the full video?
>
> **You:** Yes.
>
> **Assistant:** *render_full_video with the sample's id, then get_video until done.*

## How it works

Each tool calls the same web API the studio's pages use (`/api/jobs/...`), so a change made
by the assistant is the same as one made by hand on the Review page, and it is learned from
in the same way. `tests/test_mcp_server.py` checks every route the server calls still exists.
