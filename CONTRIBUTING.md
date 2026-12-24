# Contributing to Turtle

Contributions are welcome: ideas, bug reports, better wording and code. Beginners too.

## Found a bug, or have an idea?

Open an [issue](https://github.com/unexpectedturtle/Turtle/issues) and write:

1. what you said or did,
2. what happened, and what you expected,
3. your Windows and Python version.

Please don't paste your whole `data/turtle.log`: it can contain things you said. Copy only the lines about the problem.

**A security problem?** Please don't put the details in a public issue. Open one that only says you found
something, and we'll agree on a private way to share it.

## Want to change the code?

1. Fork the repository and make a branch.
2. Install Turtle (see the [README](README.md#install)).
3. Make one change at a time.
4. Add a check for it in `tests/` (start the file with `import isolate`, so it can never touch your real laptop or data), and run
   the tests. GitHub runs them again for every pull request.
5. Add a line under **Unreleased** in [CHANGELOG.md](CHANGELOG.md).
6. Open a pull request that says what changed and why.

## The rules of the project

- **Free:** no paid services and no API keys.
- **Private:** sound and pictures stay on the laptop unless the user asks for them ("what is this?", "send me a screenshot", `/photo`, `/video` and `/sound` from their own phone). Messages the user receives never go to an AI.
- **Safe:** the AI can only do jobs from the fixed list in `tools.py`. It never gets a command line.
- **Simple:** plain Python with short explanations. A beginner should be able to read it.
- Never commit `data/`, `models/`, passwords or keys.

By contributing you agree that your work is shared under the [MIT license](LICENSE).
