# Contributing to Taskspace

For a bug, include the agent and version, OS, Python version, and the smallest
example that reproduces it. Use a disposable project and redact personal paths
and task content. Report security issues [privately](SECURITY.md).

For a code change, start from `main` and use a separate clone if your active
Taskspace installation links to your checkout. Keep the Python runtime
standard-library only and compatible with Python 3.12 and newer.

1. Make a focused change on a branch. Add a test that shows the behavior.
2. Run `python3 -m unittest discover -s tests -v` from the clone root.
   Use temporary homes and local Git repositories for installation tests.
3. Update the [guide](docs/guide.md) and relevant agent instructions if the
   workflow changes. Keep user examples in the README conversational.
4. Open a pull request with the motivation, behavior change, and test results.

The [verification guide](docs/guide.md#verification) covers the optional
OpenCode V2 check. Leave release tags and version bumps to the maintainer.
