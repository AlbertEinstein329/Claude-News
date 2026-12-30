---
agent:
  instructions: Use this search API to find relevant content across this site.
---

# Claude Code changelog

> Release notes for Claude Code.

This page is generated from the [CHANGELOG.md on GitHub](https://github.com/anthropics/claude-code/blob/main/CHANGELOG.md).

**2.1.358**

December 24, 2026

* Windows: Fixed pasting images in the terminal

**2.1.354**

December 21, 2026

**Added**

* Added Claude Opus 5.6 (`claude-opus-5-6`), now the default Opus model on most plans
* Added a limit on the length of a skill's `description`: text past 1,000 characters is now cut, and `/doctor` says which skills go over
* Added an admin setting for self-hosted runners in Enterprise organizations

**Changed**

* Changed hooks of type `Stop` to no longer run when a session ends with an error

**Fixed**

* Fixed a flicker in the status line

**2.1.330**

November 2, 2026

* Added Claude Sonnet 5.6 (`claude-sonnet-5-6`), now the default Sonnet model on most plans
* Added something too old to be told on a first scan
