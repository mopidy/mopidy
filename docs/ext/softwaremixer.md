# mopidy-softwaremixer

mopidy-softwaremixer is an extension for controlling audio volume in software
through GStreamer. It is the only mixer bundled with Mopidy and is enabled by
default.

The mixer adjusts the volume inside Mopidy's GStreamer pipeline. It does not
change the volume of the audio output, for example the application volume in
PulseAudio, and it does not follow changes made there.

The volume scale is cubic, because this is closer to how the human ear perceives
loudness than a linear scale. For example, a volume of 50% reduces the audio
level by 18 dB.

## Configuration

Multiple mixers can be installed and enabled at the same time, but only the
mixer pointed to by the [`audio/mixer`](../usage/config.md#audiomixer) config value will actually be used.

See [Configuration](../usage/config.md) for general help on configuring Mopidy.

```ini title="mopidy.conf"
[softwaremixer]
enabled = true
```

### softwaremixer/enabled

If the software mixer should be enabled or not. Usually you don't want to
change this, but instead change the [`audio/mixer`](../usage/config.md#audiomixer) config value to
decide which mixer is actually used.
