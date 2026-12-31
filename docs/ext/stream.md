# mopidy-stream

mopidy-stream is an extension for playing streaming music. It is bundled with
Mopidy and enabled by default.

This backend does not provide a library or playlist storage. It simply accepts
any URI added to Mopidy's tracklist that matches any of the protocols in the
[`stream/protocols`](#streamprotocols) config value. It then tries to retrieve metadata
and play back the URI using GStreamer. For example, if you're using an MPD
client, you'll just have to find your clients "add URI" interface, and provide
it with the URI of a stream.

In addition to playing streams, the extension also understands how to extract
streams from a lot of playlist formats. This is convenient as most Internet
radio stations links to playlists instead of directly to the radio streams.

If a stream cannot seek and has no duration, the extension plays it as a live
stream. This is true for most Internet radio streams. GStreamer then does not
buffer the stream, which makes playback start faster and prevents pauses to
fill the buffer. When you pause a live stream, the audio that the station sends
during the pause is lost.

If you're having trouble playing back a stream, see [Troubleshooting](../usage/troubleshooting.md)
for how to check if you have all relevant GStreamer plugins installed.

## Configuration

See [Configuration](../usage/config.md) for general help on configuring Mopidy.

```ini title="mopidy.conf"
[stream]
enabled = true
protocols =
    http
    https
    mms
    rtmp
    rtmps
    rtsp
timeout = 5000
metadata_blacklist =
```

### stream/enabled

If the stream extension should be enabled or not.

### stream/protocols

Whitelist of URI schemas to allow streaming from. Values should be
separated by either comma or newline.

The [file extension](file.md) also uses this list for the streams in playlist
files.

### stream/timeout

The maximum number of milliseconds to find the URI to play and its metadata.
This is the total time for all playlist documents and streams that the
extension reads for one URI.

### stream/metadata_blacklist

List of URI globs to not fetch metadata from before playing. This feature
is typically needed for play once URIs provided by certain streaming
providers. Regular POSIX glob semantics apply, so `http://*.example.com/*`
would match all example.com sub-domains.
