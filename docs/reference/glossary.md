# Glossary

**backend**
: A part of Mopidy providing music library, playlist storage and/or playback
capability to the core. Mopidy has a backend for each music store or music
service it supports. See [Backend API](backend.md) for details.

**client**
: A program that controls Mopidy from outside the Mopidy process. Mopidy clients,
such as web clients, use the [HTTP JSON-RPC API](http.md). MPD clients and MPRIS
clients use other protocols, which frontends add to Mopidy.

**core**
: The part of Mopidy that makes multiple frontends capable of using multiple
backends. The core module is also the owner of the tracklist. To use the core
module, see [Core API](core.md).

**extension**
: A Python package that can extend Mopidy with one or more backends, frontends,
mixers, or web clients. See the [extension registry](https://mopidy.com/ext/)
for available Mopidy extensions. See
[Extension development](../guides/extensiondev.md) for how to make a new
extension.

**frontend**
: A part of Mopidy *using* the core API. Existing frontends include the MPD
server, the MPRIS/D-Bus integration, the Last.fm scrobbler, and the
[HTTP server](../ext/http.md). See [Frontend API](frontend.md) for details.

**mixer**
: A part of Mopidy that controls audio volume and muting.

**tracklist**
: Mopidy's name for the play queue or current playlist. The name is inspired by
the MPRIS specification.
