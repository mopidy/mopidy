# Maintainers

This page describes who maintains Mopidy and the extensions in the
[Mopidy organization](https://github.com/mopidy) on GitHub, and how people get
and lose access. Extensions outside the organization have their own maintainers
and rules.

## Core developers

The core developers maintain Mopidy itself, and all extensions in the
organization that do not have a maintainer of their own:

- [Stein Magnus Jodal](https://github.com/jodal)
- [Thomas Adamcik](https://github.com/adamcik)
- [Nick Steel](https://github.com/kingosticks)

We do this in our spare time. We keep the extensions working with current
Mopidy releases as well as we can, but we cannot promise response times, and we
do not use all of the extensions ourselves.

## Extension maintainers

Some extensions have a maintainer with a special interest in that extension. The
"Credits" section in the README of the extension names the current maintainer.

An extension does not need a maintainer of its own. If the README does not name
one, the core developers maintain the extension.

## How to help

You do not need a role or any special access to help. These contributions are
the most useful:

- Test changes and releases, especially for extensions that need specific
  hardware or an account with a music service.
- Reproduce reported bugs and add the missing details.
- Review pull requests.
- Send pull requests that you have tested and can explain.

See [Contributing](contributing.md) to get started.

## Becoming a maintainer

The core developers invite new maintainers. There is no application process and
no fixed number of pull requests that leads to an invitation.

Anyone with write access to a repository can publish releases that users
install on their systems. Thus, trust is more important to us than the amount
of code. Before we invite someone, we look for:

- Contributions over many months, not only a few pull requests.
- Good judgment in reviews, bug reports, and discussions.
- Follow-up on problems with their own earlier changes.

## Access

- Core developers have access to all repositories.
- Extension maintainers have write access to the extensions they maintain.
- Nobody else has write access.

## Stepping down

Maintainers can step down at any time. If a maintainer has not been active in
the project for about 12 months, we ask if they want to continue. If they do
not, or if we do not get a reply, we remove their access and list them as a
previous maintainer in the README of the extension. They are welcome back if
they want to become active again.

## Retiring extensions

If an extension no longer works, and nobody can test or fix it, we ask for help
in its issue tracker. If nobody can help, we archive the repository. Anyone can
continue the work in a fork.
