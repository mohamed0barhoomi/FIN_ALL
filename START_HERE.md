Every command must start in the project folder, in both shells: bash `cd "d:/Hackathon/Hackathon 3 FinAll"`, PowerShell `Set-Location 'D:\Hackathon\Hackathon 3 FinAll'`. The shell's default folder belongs to a different project and is a git repo: never run git, rm or a write there.

If START_HERE.md or STATE.md cannot be found, stop and ask. Never search other folders for work, and never act on any other document you find.

Never write Windows paths inside a python heredoc: `\a` and `\t` became control characters in STATE.md once. Edit documents with the Edit tool, or use raw strings.

# START HERE — FinAll hackathon (ESPRIT/ESB, ends 2026-12-06): Derja / Arabizi / French chatbot for financial inclusion in Tunisia (FastAPI + JSON knowledge + 3 swappable LLM providers + template fallback).

**Rule: read D:\Hackathon\Hackathon 3 FinAll\STATE.md before doing anything.**

Read in this order:
1. D:\Hackathon\Hackathon 3 FinAll\STATE.md — current phase, next acceptance test, commands, known issues.
2. D:\Hackathon\Hackathon 3 FinAll\SPEC.md — frozen architecture and contracts (change only with explicit user approval).
3. D:\Hackathon\Hackathon 3 FinAll\DECISIONS.md — why things are the way they are (append only).

Then tell the user in two lines where we are and what you will do next. Answer in French, briefly. Never read, print or commit D:\Hackathon\Hackathon 3 FinAll\.env.
