<!-- AI contribution: 50% or more AI-generated -->

# Instructions for AI coding assistants

## Keep assistant working notes out of the repository

- Never commit AI session plans, specs, scratch notes, local test logs or failure
  investigations, including anything under `docs/superpowers/`.
- Keep those artifacts in ignored local scratch space or temporary directories,
  even when a skill asks for a committed plan or spec.
- Put durable project decisions in the existing project documentation. Before
  handing off commit commands, check that the diff contains no session artifacts.

## Recording AI usage

- Start every source file you write or change with its AI contribution line, one of
  `No substantial AI-generated code`, `Below 50% AI-generated` or `50% or more AI-generated`.
- The team's AI usage record is in the GitHub wiki
  ([AI Usage](https://github.com/B-A-D-R-SL/iris/wiki/AI-Usage)), one page per iteration.
  `AI_USAGE.md` only points there and lists the AI tools the team uses (the course rubric reads the
  tools from that file); it holds no entries.
- Never add entries to `AI_USAGE.md` and never create another AI usage file in the repository
  (for example under `docs/`). The PR policy check fails a pull request that does.
- When asked to record AI usage, follow "For AI assistants" in `AI_USAGE.md`: write the entry in its
  format and show it to the developer. Push it to the wiki repository only after the developer has
  reviewed it and approved the push; otherwise give it to them to paste..
